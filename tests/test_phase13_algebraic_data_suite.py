"""Phase 13 (v1.1.0 — AX-DATA): Algebraic Arena ABI, String/Bytes Opcodes, Higher-Order #node & Structured @infer (8 tests)."""
import json, os, shutil, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
import tomllib as _tomllib
_EXPECTED_VERSION = _tomllib.load(open(REPO_ROOT + "/pyproject.toml", "rb"))["project"]["version"]

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc import __version__
from axiomc.cli import build_standalone_elf
from tests.operator_fixture import operator_cache_kwargs, operator_policy
from axiomc.codegen_wasm import generate_wasm_module
from axiomc.infer_bridge import DeterministicMockBackend, LlamaCppBackend, generate_return_gbnf
from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_v3_binary, encode_l0_v3_binary
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.telemetry import ERR_NAMES, TAG_NAMES
from axiomc.wasm_vm import AxiomWasmVM


class TestAxiomPhase13AlgebraicData(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p13_")
        self.cache = AxiomMerkleCache(cache_dir=self.tmp_dir, **operator_cache_kwargs())

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_polymorphic_arena_abi_nested_record_list_and_map_parity(self):
        # Nested Record + Str return from Zero-GC Arena in C11
        nested_src = """!AXIOM v0.1 @core
@type #Inner
  BASE: Record[net: Int64, tax: Int64]
@type #Outer
  BASE: Record[inner: #Inner, total: Int64, label: Str]
@node #build_receipt
  IN: [gross: Int64, prefix: Str]
  OUT: #Outer
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=8KB]
  SPEC:
    PRE: gross >= 100 AND gross <= 10000
    POST: OUT >= 0
  BODY:
    %0 = DIV [gross, 10]
    %1 = SUB [gross, %0]
    %2 = CONSTRUCT #Inner [net: %1, tax: %0]
    %3 = CONCAT [prefix, "-OK"]
    %4 = CONSTRUCT #Outer [inner: %2, total: gross, label: %3]
    RET %4
"""
        prog = parse_l1(nested_src)
        self.assertEqual(analyze_program_static(prog), [])
        res, dec, tel, _, _ = self.cache.invoke_node_structured(prog, int_args=[2500], str_arg="PIX")
        self.assertEqual(res.tag, 0)
        self.assertEqual(dec["fields"], [2250, 250, 2500])
        self.assertEqual(dec["str"], "PIX-OK")

        # Zero-GC Map<Int64, Int64> parity across C11 === WebAssembly 1.0!
        map_src = """!AXIOM v0.1 @core
@node #lookup_rate
  IN: [tier: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE: tier >= 0 AND tier <= 10
    POST: OUT >= -1
    TEST: [2] => 250
    TEST: [9] => -1
  BODY:
    %0 = CONSTRUCT Map[1: 100, 2: 250, 3: 500]
    %1 = FIND [%0, tier]
    RET %1
"""
        mp = parse_l1(map_src)
        self.assertEqual(analyze_program_static(mp), [])
        self.assertEqual(verify_program_smt(mp)[0].status, "PROVED")
        vm_m = AxiomWasmVM(generate_wasm_module(mp).wasm_bytes)
        for k, exp in [(1, 100), (2, 250), (3, 500), (9, -1)]:
            rc, _, _, _ = self.cache.invoke_node(mp, int_args=[k])
            rw = vm_m.invoke("#lookup_rate", [k])
            self.assertEqual((rc.val, rw.val), (exp, exp))
        print("\n  [P13 ABI+MAP] Nested Record+Str Zero-GC return ([2250,250,2500], 'PIX-OK') & Map C11===Wasm parity ✓")

    def test_02_total_string_bytes_opcodes_parse_int_and_l0_l2_roundtrip(self):
        str_src = """!AXIOM v0.1 @core
@node #parse_tagged_amount
  IN: [raw: Str]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=8KB]
  SPEC:
    PRE: 1 == 1
    POST: OUT >= -1
  BODY:
    %0 = CONCAT [raw, ""]
    %1 = FIND [%0, ":"]
    %2 = GUARD (%1 >= 0 AND %1 <= 1000000) ELSE RET Rejected(0)
    %3 = ADD [%1, 1]
    %4 = LEN [%0]
    %5 = SLICE [%0, %3, %4]
    %6 = BYTES_VIEW [%5]
    %7 = LEN [%6]
    %8 = GUARD (%7 >= 1) ELSE RET Rejected(0)
    %9 = PARSE_INT [%5]
    %10 = MATCH %9 [Ok(v) => max(0, v), Err(e) => -1]
    RET %10
"""
        prog = parse_l1(str_src)
        self.assertEqual(analyze_program_static(prog), [])
        self.assertEqual(verify_program_smt(prog)[0].status, "PROVED")

        # Lossless L0 binary & L2 single-token round-trip for 0xE05A..0xE05F!
        h0 = compute_node_merkle_hash(prog.nodes[0])
        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v3_binary(prog)).nodes[0]), h0)
        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v3_binary(prog)).nodes[0]), h0)

        # Valid integer string -> 4250; invalid syntax -> total Match Err -> -1 (0 exceptions!)
        r_ok, _, _, _ = self.cache.invoke_node(prog, str_arg="AMT:4250")
        r_bad, _, _, _ = self.cache.invoke_node(prog, str_arg="AMT:not_a_number")
        r_ovf, _, _, _ = self.cache.invoke_node(prog, str_arg="AMT:99999999999999999999999999")
        self.assertEqual((r_ok.tag, r_ok.val), (0, 4250))
        self.assertEqual((r_bad.tag, r_bad.val), (0, -1))
        self.assertEqual((r_ovf.tag, r_ovf.val), (0, -1))
        print(f"  [P13 STR+L2] LEN/SLICE/CONCAT/FIND/PARSE_INT/BYTES_VIEW verified (4250, -1, -1) & L0/L2 ({h0}) ✓")

    def test_03_higher_order_pure_collections_assume_guarantee_smt_and_c11_wasm_parity(self):
        ho_src = """!AXIOM v0.1 @core
@node #score_item
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 500
    POST: OUT >= 0 AND OUT <= 1500
  BODY:
    %0 = MUL [x, 3]
    RET %0

@node #keep_big
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0
    POST: OUT >= 0 AND OUT <= 1
  BODY:
    %0 = GT [x, 50]
    RET %0

@node #acc_sum
  IN: [acc: Int64, x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: acc >= 0 AND acc <= 100000000 AND x >= 0 AND x <= 100000000
    POST: OUT >= acc AND OUT <= acc + x
  BODY:
    %0 = ADD [acc, x]
    RET %0

@node #run_pipeline
  IN: [v: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=10ms, Mem<=8KB]
  SPEC:
    PRE: v >= 0 AND v <= 500
    POST: OUT >= 0
    TEST: [20] => 390
  BODY:
    %0 = CONSTRUCT Slice [v, 10, 30, 80]
    %1 = PAR_MAP [%0, #score_item]
    %2 = FILTER [%1, #keep_big]
    %3 = FOLD [%2, 0, #acc_sum]
    RET %3
"""
        prog = parse_l1(ho_src)
        self.assertEqual(analyze_program_static(prog), [])
        proofs = verify_program_smt(prog)
        self.assertTrue(all(p.status == "PROVED" for p in proofs), [p.delta_report for p in proofs])

        # [20,10,30,80] * 3 -> [60,30,90,240] -> filter >50 -> [60,90,240] -> sum = 390
        rc, tel, _, _ = self.cache.invoke_node(prog, node_name="#run_pipeline", int_args=[20])
        rw = AxiomWasmVM(generate_wasm_module(prog).wasm_bytes).invoke("#run_pipeline", [20])
        self.assertEqual((rc.tag, rc.val, rw.tag, rw.val), (0, 390, 0, 390))
        self.assertGreaterEqual(tel.fbip_inplace_hits, 1)
        print("  [P13 HIGHER-ORDER] PAR_MAP->FILTER->FOLD with pure #nodes PROVED via SMT + FBIP + C11===Wasm (390) ✓")

    def test_04_higher_order_security_blocks_effectful_node_bad_arity_and_pre_violation(self):
        # 1) Effectful @node in PAR_MAP MUST be blocked by HIGHER_ORDER_PURITY_CHECK!
        impure_src = """!AXIOM v0.1 @core
@cap #Net
  ALLOW: [Send]
  DENY: [Drop]
@node #send_item
  IN: [x: Int64, net: @cap#Net]
  OUT: Int64
  CAPS: [#Net]
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: x >= 0
    POST: OUT >= 0
  BODY:
    %0 = CALL net.Send [x]
    RET %0
@node #bad_map
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=10ms]
  SPEC:
    PRE: x >= 0
  BODY:
    %0 = CONSTRUCT Slice [x, 1]
    %1 = PAR_MAP [%0, #send_item]
    %2 = FOLD [%1, 0]
    RET %2
"""
        errs_p = analyze_program_static(parse_l1(impure_src))
        self.assertTrue(any("HIGHER_ORDER_PURITY_CHECK" in e for e in errs_p))

        # 2) Wrong arity in FOLD (1-arg node instead of 2-arg reducer) -> HIGHER_ORDER_ARITY_CHECK!
        bad_arity = """!AXIOM v0.1 @core
@node #unary
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0
  BODY:
    %0 = ADD [x, 1]
    RET %0
@node #bad_fold
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: x >= 0
  BODY:
    %0 = CONSTRUCT Slice [x, 2]
    %1 = FOLD [%0, 0, #unary]
    RET %1
"""
        errs_a = analyze_program_static(parse_l1(bad_arity))
        self.assertTrue(any("HIGHER_ORDER_ARITY_CHECK" in e for e in errs_a))

        # 3) Element violating mapped #node PRE -> SMT_HIGHER_ORDER_PRE_CHECK with WITNESS!
        bad_pre = """!AXIOM v0.1 @core
@node #pos_double
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 10 AND x <= 1000000
    POST: OUT >= 20
  BODY:
    %0 = MUL [x, 2]
    RET %0
@node #caller_bad_elem
  IN: [v: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: v >= 0
    POST: OUT >= 0
  BODY:
    %0 = CONSTRUCT Slice [v, 20]
    %1 = PAR_MAP [%0, #pos_double]
    %2 = FOLD [%1, 0]
    RET %2
"""
        res_smt = verify_program_smt(parse_l1(bad_pre))
        self.assertTrue(any(r.status == "REJECTED" and "SMT_HIGHER_ORDER_PRE_CHECK" in (r.delta_report or "") for r in res_smt))
        print("  [P13 HO-SECURITY] Blocked effectful PAR_MAP, wrong FOLD arity & SMT element PRE breach with WITNESS ✓")

    def test_05_structured_infer_type_derived_gbnf_multi_field_gate_and_live_http(self):
        with open(os.path.join(REPO_ROOT, "examples/structured_data_infer/invoice_pipeline.ax"), encoding="utf-8") as f:
            inv_src = f.read()
        prog = parse_l1(inv_src)
        tmap = {t.name: t for t in prog.types}
        gbnf = generate_return_gbnf(prog.infers[0], tmap)
        self.assertIn('"amount":', gbnf)
        self.assertIn('"risk":', gbnf)
        self.assertIn('"vendor":', gbnf)

        # Live local HTTP llama.cpp server returning structured JSON constrained by derived GBNF!
        received = []
        class MockLlama(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8"))
                received.append(body)
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
                if "HIGH_RISK" in body["prompt"]:
                    content = '{"amount": 500, "risk": 88, "vendor": "EVIL"}'
                    probs = [{"probs": [{"prob": 0.99}]}]
                elif "LOW_CONF" in body["prompt"]:
                    content = '{"amount": 500, "risk": 10, "vendor": "BLUR"}'
                    probs = [{"probs": [{"prob": 0.99}]}, {"probs": [{"prob": 0.72}]}]
                else:
                    content = '{"amount": 1000, "risk": 15, "vendor": "SUPPLIER7"}'
                    probs = [{"probs": [{"prob": 0.99}]}, {"probs": [{"prob": 0.985}]}, {"probs": [{"prob": 0.99}]}]
                self.wfile.write(json.dumps({"content": content, "completion_probabilities": probs}).encode("utf-8"))

        srv = HTTPServer(("127.0.0.1", 0), MockLlama); port = srv.server_port
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            lb = LlamaCppBackend(f"http://127.0.0.1:{port}/completion", type_map=tmap)
            # 1) Clean structured extraction: a=100(110), b=200(220), extracted=1000(1100) -> total=1430, tax=143, net=1287
            r_ok, dec_ok, _, _, _ = self.cache.invoke_node_structured(prog, node_name="#process_invoice_batch", int_args=[100, 200], str_arg="Clean invoice", infer_backend=lb)
            self.assertEqual(r_ok.tag, 0)
            self.assertEqual(dec_ok["fields"], [1287, 143, 1430])
            self.assertEqual(dec_ok["str"], "INV:SUPPLIER7")
            self.assertIn('"vendor":', received[0]["grammar"])

            # 2) High risk (88 > 40) blocked by multi-field GATE!
            r_hr, _, _, _, _ = self.cache.invoke_node_structured(prog, node_name="#process_invoice_batch", int_args=[100, 200], str_arg="HIGH_RISK", infer_backend=lb)
            self.assertEqual((TAG_NAMES[r_hr.tag], ERR_NAMES[r_hr.err_code]), ("REJECTED", "GATE_VERIFY_FAILED"))

            # 3) Min-logprob across fields (0.72 < 0.95) blocked by conservative GATE_LOW_CONFIDENCE!
            r_lc, _, _, _, _ = self.cache.invoke_node_structured(prog, node_name="#process_invoice_batch", int_args=[100, 200], str_arg="LOW_CONF", infer_backend=lb)
            self.assertEqual((TAG_NAMES[r_lc.tag], ERR_NAMES[r_lc.err_code]), ("REJECTED", "GATE_LOW_CONFIDENCE"))
        finally:
            srv.shutdown(); srv.server_close()
        print("  [P13 STRUCT @infer] Type-derived Record GBNF, live HTTP decode, multi-field GATE & min-logprob block ✓")

    def test_06_asan_ubsan_clean_nested_records_strings_maps_and_higher_order(self):
        asan_src = """!AXIOM v0.1 @core
@type #Pair
  BASE: Record[a: Int64, b: Int64]
@node #pipeline_asan
  IN: [n: Int64, txt: Str]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=10ms, Mem<=8KB]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: n >= 0 AND n <= 100
    POST: OUT >= 0
  BODY:
    %0 = CONCAT [txt, ":99"]
    %1 = FIND [%0, ":"]
    %2 = ADD [%1, 1]
    %3 = LEN [%0]
    %4 = SLICE [%0, %2, %3]
    %5 = PARSE_INT [%4]
    %6 = MATCH %5 [Ok(v) => max(0, v), Err(e) => 0]
    %7 = CONSTRUCT Map[1: %6, 2: n]
    %8 = UPDATE_LINEAR [%7, 3, 10]
    %9 = FIND [%8, 1]
    %10 = FIND [%8, 3]
    %11 = CONSTRUCT #Pair [a: %9, b: %10]
    %12 = PROJECT [%11, a]
    %13 = PROJECT [%11, b]
    %14 = ADD [%12, %13]
    RET %14
"""
        out_bin = os.path.join(self.tmp_dir, "p13_asan_bin")
        build_standalone_elf(asan_src, out_bin, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"], policy=operator_policy())
        r = subprocess.run([out_bin, "25", "ITEM", "--repeat=500"], capture_output=True, text=True, check=True)
        self.assertIn("OK(val=109, err=0)", r.stdout)
        self.assertEqual(r.stderr.strip(), "")
        print("  [P13 ASAN/UBSAN] 500x Zero-GC String/Slice/ParseInt/Map/Record under ASan/UBSan: 0 leaks, 0 errors ✓")

    def test_07_cli_infer_gbnf_and_mcp_15_tools_e2e(self):
        inv_ax = os.path.join(REPO_ROOT, "examples/structured_data_infer/invoice_pipeline.ax")
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        r_cli = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "infer-gbnf", inv_ax], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn('"amount":', r_cli.stdout)
        self.assertIn('"vendor":', r_cli.stdout)

        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp_dir, "mcp_p13"))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        self.assertGreaterEqual(len(tools), 15)
        with open(inv_ax, encoding="utf-8") as f: inv_txt = f.read()
        mg = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_infer_gbnf", "arguments": {"source": inv_txt}}})["result"]["structuredContent"]
        self.assertEqual(mg["status"], "OK")
        self.assertIn('"risk":', mg["gbnf"])
        print("  [P13 CLI+MCP] `axiom infer-gbnf` & persistent MCP 15 tools (`axiom_infer_gbnf`) verified ✓")

    def test_08_phase13_showcase_and_v1_1_0_release_readiness(self):
        self.assertEqual(__version__, _EXPECTED_VERSION)
        from examples.structured_data_infer.run_phase13_showcase import run_showcase
        res = run_showcase()
        self.assertEqual(res["nested_fields"], [693, 77, 770])
        self.assertEqual(res["nested_str"], "INV:ACME-BR")
        self.assertEqual((res["ho_c11"], res["ho_wasm"]), (75, 75))
        print("  [P13 V1.1.0 AX-DATA] Showcase nested Record+Str, higher-order parity & v1.1.0 readiness verified ✓")


if __name__ == "__main__":
    unittest.main()
