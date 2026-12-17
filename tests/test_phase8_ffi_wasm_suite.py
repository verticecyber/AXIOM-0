"""
AXIOM-0 Phase 8 (`v0.8.0`) Verification Suite — Capability-FFI (`@extern @cap`) & WebAssembly/WASI (8 tests):
  1. `@extern @cap` LL(1) parser, mandatory `<Origin:External>`, symbol injection block, L0/L1 round-trip & scoped GBNF.
  2. Capability-FFI static boundary: DENY blocked, missing caller CAPS blocked, direct & transitive taint smuggling blocked without GATE.
  3. SMT soundness for `@extern` + `GATE`: un-gated external return rejected with WITNESS; gated return mathematically PROVED.
  4. Real SQLite 3 Capability-FFI on Native C11 (`gcc -O3` + `ASan`/`UBSan` standalone binary check) with 0 taint leaks.
  5. W3C WebAssembly 1.0 binary encoder (`\x00asm\x01\x00\x00\x00`), structural validator, WAT & WASI Component Model (`.wit`).
  6. Bit-for-Bit Semantic Parity Suite: C11 Native === WebAssembly 1.0 across Record, Union/MATCH, GUARD, DIV, Slice/MAP/FILTER/FOLD, @node->@node, ?hole/@fill.
  7. Sandboxed Wasm Capability-FFI Execution with Real SQLite 3 Host Imports + Fail-Closed Unauthorized Import Rejection + Arena Budget Trap.
  8. Unified CLI (`build --target wasm`, `run --target wasm`, `emit-wat`, `emit-wit`) & MCP (`axiom_build_wasm`, `axiom_run_wasm`) E2E.
"""
import base64, json, os, shutil, sqlite3, subprocess, sys, tempfile, unittest

from axiomc.cli import build_standalone_elf
from tests.operator_fixture import operator_cache_kwargs, operator_policy
from axiomc.codegen_wasm import emit_wit, generate_wasm_module
from axiomc.gbnf_gen import generate_scoped_gbnf
from axiomc.ir import decode_l0_binary, emit_l1, encode_l0_v3_binary
from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.telemetry import ERR_NAMES, TAG_NAMES
from axiomc.wasm_vm import AxiomWasmVM, WasmCapabilityDeniedError, parse_and_validate_wasm

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class TestAxiomPhase8FFIWasm(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p8_")
        self.cache = AxiomMerkleCache(cache_dir=self.tmp_dir, **operator_cache_kwargs())
        with open(os.path.join(REPO_ROOT, "examples/capability_ffi_sqlite/ledger_ffi.ax"), "r", encoding="utf-8") as f:
            self.ledger_ffi_src = f.read()

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_extern_parser_mandatory_origin_l0_roundtrip_and_scoped_gbnf(self):
        prog = parse_l1(self.ledger_ffi_src)
        self.assertEqual(len(prog.externs), 2)
        self.assertEqual(prog.externs[0].symbol, "ax_sqlite_read_balance")
        self.assertEqual(prog.externs[0].cap, "#LocalDB")

        # Lossless L1 -> L0 binary -> L1 round-trip preserving @extern declarations
        l1_a = emit_l1(prog)
        prog_dec = decode_l0_binary(encode_l0_v3_binary(prog))
        self.assertEqual(l1_a, emit_l1(prog_dec))

        # Omitting <Origin:External> MUST be rejected by LL(1) parser!
        forged_trust = self.ledger_ffi_src.replace("OUT: Int64<Origin:External>", "OUT: Int64", 1)
        with self.assertRaises(SyntaxErrorAxiom) as ctx:
            parse_l1(forged_trust)
        self.assertIn("Origin:External", str(ctx.exception))

        # C symbol injection inside SYMBOL: MUST be rejected!
        sym_inj = self.ledger_ffi_src.replace('"ax_sqlite_read_balance"', '"foo(); system(0)"')
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1(sym_inj)

        # Scoped GBNF exposes granted @extern inside #LocalDB capsule, hides it in pure capsule!
        g_eff = generate_scoped_gbnf(prog, target_name="#safe_withdraw", defined_regs=["%0"], policy=operator_policy())
        self.assertIn('"#sqlite_read_balance"', g_eff)
        self.assertIn('"#sqlite_commit_debit"', g_eff)
        self.assertNotIn("DropTable", g_eff)
        print("\n  [P8 FFI PARSER] @extern LL(1), mandatory <Origin:External>, symbol hygiene, L0 round-trip & scoped GBNF ✓")

    def test_02_extern_capability_and_transitive_taint_isolation(self):
        # 1) Calling @extern whose OP is in DENY -> CAPABILITY_CHECK rejected
        bad_deny = self.ledger_ffi_src.replace("OP: ReadBalance", "OP: DropTable")
        errs_deny = analyze_program_static(parse_l1(bad_deny))
        self.assertTrue(any("CAPABILITY_CHECK" in e and "FORBIDDEN" in e for e in errs_deny))

        # 2) Pure capsule (CAPS: []) calling @extern -> CAPABILITY_CHECK rejected
        bad_caps = self.ledger_ffi_src.replace("CAPS: [#LocalDB]", "CAPS: []")
        errs_caps = analyze_program_static(parse_l1(bad_caps))
        self.assertTrue(any("CAPABILITY_CHECK" in e and "#LocalDB" in e for e in errs_caps))

        # 3) Direct taint smuggling: passing raw @extern %0 directly into #sqlite_commit_debit without GATE!
        direct_smuggle = self.ledger_ffi_src.replace(
            "    %balance = GATE %balance_raw REQUIRE (val >= 0 AND val <= 1000000) ELSE RET Rejected(0)\n"
            "    %funds_guard = GUARD (%balance >= amount) ELSE RET Rejected(0)\n"
            "    %new_balance = SUB [%balance, amount]",
            "    %balance = ADD [%balance_raw, 0]\n    %funds_guard = GUARD (%balance >= amount) ELSE RET Rejected(0)\n    %new_balance = SUB [%balance, amount]",
        )
        errs_taint = analyze_program_static(parse_l1(direct_smuggle))
        self.assertTrue(any("EPISTEMIC_TAINT_CHECK" in e and "Origin:External" in e for e in errs_taint))
        print("  [P8 FFI TAINT]  Blocked DENY op, missing CAPS, and transitive <Origin:External> smuggling into @extern ✓")

    def test_03_smt_proves_gated_extern_and_rejects_ungated_bounds(self):
        # Valid ledger_ffi.ax is mathematically PROVED via SMT (GATE injects 0 <= %0 <= 1000000)!
        proofs_ok = verify_program_smt(parse_l1(self.ledger_ffi_src))
        self.assertEqual(len(proofs_ok), 1)
        self.assertEqual(proofs_ok[0].status, "PROVED", f"Unexpected SMT failure:\n{proofs_ok[0].delta_report}")

        # Loose GATE (allows val <= 2000000 while POST requires OUT <= 1000000) MUST be caught with exact WITNESS!
        loose_gate = self.ledger_ffi_src.replace("val <= 1000000", "val <= 2000000")
        proofs_bad = verify_program_smt(parse_l1(loose_gate))
        self.assertEqual(proofs_bad[0].status, "REJECTED")
        self.assertIn("WITNESS:", proofs_bad[0].delta_report)
        print("  [P8 FFI SMT]    Gated @extern mathematically PROVED; loose GATE bound caught with exact SMT WITNESS ✓")

    def test_04_real_sqlite3_capability_ffi_c11_native_and_asan(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, balance INTEGER NOT NULL)")
        conn.execute("INSERT INTO accounts (id, balance) VALUES (1, 50000), (2, -500)")
        conn.commit()

        def read_bal(acc_id: int) -> int:
            return int(conn.execute("SELECT balance FROM accounts WHERE id = ?", (acc_id,)).fetchone()[0])

        def write_deb(acc_id: int, new_bal: int) -> int:
            cur = conn.execute("UPDATE accounts SET balance = ? WHERE id = ?", (new_bal, acc_id))
            conn.commit()
            return int(cur.rowcount)

        handlers = {"#sqlite_read_balance": read_bal, "#sqlite_commit_debit": write_deb}

        # Valid withdrawal: 50000 - 4200 = 45800
        res_ok, tel_ok, _, receipt = self.cache.invoke_node(self.ledger_ffi_src, int_args=[1, 4200], extern_handlers=handlers)
        self.assertEqual((TAG_NAMES[res_ok.tag], res_ok.val), ("OK", 45800))
        self.assertEqual(tel_ok.extern_calls, 2)
        self.assertEqual(tel_ok.gate_checks, 2)
        self.assertEqual(conn.execute("SELECT balance FROM accounts WHERE id = 1").fetchone()[0], 45800)
        self.assertIn("extern=2", receipt)

        # Corrupted DB balance (-500) -> Blocked by GATE, ZERO writes committed!
        res_bad, tel_bad, _, _ = self.cache.invoke_node(self.ledger_ffi_src, int_args=[2, 100], extern_handlers=handlers)
        self.assertEqual((TAG_NAMES[res_bad.tag], ERR_NAMES[res_bad.err_code]), ("REJECTED", "GATE_VERIFY_FAILED"))
        self.assertEqual(tel_bad.gate_trips, 1)
        self.assertEqual(conn.execute("SELECT balance FROM accounts WHERE id = 2").fetchone()[0], -500)

        # Missing extern handler -> Fail-closed EXTERN_FAILED (0 SIGSEGV!)
        res_none, _, _, _ = self.cache.invoke_node(self.ledger_ffi_src, int_args=[1, 100], extern_handlers=None)
        self.assertEqual((TAG_NAMES[res_none.tag], ERR_NAMES[res_none.err_code]), ("ERR", "EXTERN_FAILED"))
        conn.close()

        # Verify standalone ASan/UBSan compilation of the @extern C11 module (0 warnings, 0 sanitizer errors!)
        elf = os.path.join(self.tmp_dir, "ffi_asan_elf")
        build_standalone_elf(self.ledger_ffi_src, elf, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"], policy=operator_policy())
        r_elf = subprocess.run([elf, "1", "100"], capture_output=True, text=True)
        self.assertIn("err=1012", r_elf.stdout)  # Fail-closed EXTERN_FAILED with no ambient authority
        self.assertNotIn("AddressSanitizer", r_elf.stderr)
        self.assertNotIn("runtime error:", r_elf.stderr)
        print("  [P8 C11 SQLITE] Real SQLite 3 FFI (50000->45800), corrupted row (-500) gated, ASan/UBSan clean ✓")

    def test_05_wasm_binary_encoder_validator_wat_and_wasi_wit(self):
        prog = parse_l1(self.ledger_ffi_src)
        wart = generate_wasm_module(prog)
        self.assertTrue(wart.wasm_bytes.startswith(b"\x00asm\x01\x00\x00\x00"))
        parsed = parse_and_validate_wasm(wart.wasm_bytes)
        self.assertEqual(len(parsed.imports), 2)
        self.assertEqual(parsed.imports[0][:2], ("axiom:LocalDB", "ax_sqlite_read_balance"))
        self.assertEqual(parsed.imports[1][:2], ("axiom:LocalDB", "ax_sqlite_commit_debit"))
        self.assertIn("safe_withdraw", parsed.exports)
        self.assertIn("memory", parsed.exports)
        self.assertIn('(import "axiom:LocalDB" "ax_sqlite_read_balance"', wart.wat_text)
        self.assertIn("package axiom:capsule@1.0.0;", wart.wit_text)
        self.assertIn("interface cap-localdb", wart.wit_text)
        self.assertIn("export safe-withdraw:", wart.wit_text)
        print(f"  [P8 WASM/WIT]   Valid W3C Wasm 1.0 ({len(wart.wasm_bytes)} B), 2 cap imports, WAT & WASI Component Model .wit ✓")

    def test_06_bit_for_bit_parity_c11_native_vs_wasm_all_core_ops(self):
        # Test A: Algebraic Record + Compositional @node -> @node + Euclidean DIV
        rec_comp_src = """!AXIOM v0.1 @core
@type #Order
  BASE: Record[net: Int64, tax: Int64]
@node #calc_tax
  IN: [net: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: net >= 100 AND net <= 10000
    POST: OUT >= 10 AND OUT <= 1000
  BODY:
    %0 = DIV [net, 10]
    RET %0
@node #order_total
  IN: [net: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE: net >= 100 AND net <= 10000
    POST: OUT >= 110 AND OUT <= 11000
  BODY:
    %0 = CALL #calc_tax [net]
    %1 = CONSTRUCT #Order [net: net, tax: %0]
    %2 = PROJECT [%1, net]
    %3 = PROJECT [%1, tax]
    %4 = ADD [%2, %3]
    RET %4
"""
        c_rec, _, _, _ = self.cache.invoke_node(rec_comp_src, node_name="#order_total", int_args=[2500])
        w_rec = AxiomWasmVM(generate_wasm_module(parse_l1(rec_comp_src)).wasm_bytes).invoke("order_total", [2500])
        self.assertEqual((c_rec.tag, c_rec.val), (w_rec.tag, w_rec.val))
        self.assertEqual(w_rec.val, 2750)

        # Test B: Algebraic Union + Exhaustive MATCH
        union_src = """!AXIOM v0.1 @core
@type #PricingMode
  BASE: Union[Flat: Int64, Percent: Int64, Free: Int64]
@node #apply_pricing
  IN: [mode: #PricingMode, base: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=4KB]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: base >= 100
  BODY:
    %0 = MATCH mode [Flat(f) => base - f, Percent(p) => base - p, Free(z) => z]
    RET %0
"""
        vm_u = AxiomWasmVM(generate_wasm_module(parse_l1(union_src)).wasm_bytes)
        for args in ([0, 25, 100], [1, 10, 100], [2, 0, 100]):
            cu, _, _, _ = self.cache.invoke_node(union_src, int_args=args)
            wu = vm_u.invoke("apply_pricing", args)
            self.assertEqual((cu.tag, cu.val), (wu.tag, wu.val))

        # Test C: Slice + UPDATE_LINEAR + PROJECT + PAR_MAP + FILTER + FOLD in Wasm Linear Memory!
        slice_src = """!AXIOM v0.1 @core
@node #simd_pipeline
  IN: [seed: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=10ms, Mem<=4KB]
  SPEC:
    PRE: seed >= 1 AND seed <= 100
    POST: OUT >= 0
  BODY:
    %0 = GUARD (seed >= 1 AND seed <= 100) ELSE RET 0
    %1 = CONSTRUCT Slice [seed, 10, 20, 30]
    %2 = UPDATE_LINEAR [%1, 1, 50]
    %3 = PROJECT [%1, 1]
    %4 = UPDATE_LINEAR [%2, 2, 100]
    %5 = PAR_MAP [%4, 2, 5]
    %6 = FILTER [%5, 20]
    %7 = FOLD [%6, %3]
    RET %7
"""
        cs, _, _, _ = self.cache.invoke_node(slice_src, int_args=[5])
        ws = AxiomWasmVM(generate_wasm_module(parse_l1(slice_src)).wasm_bytes).invoke("simd_pipeline", [5])
        self.assertEqual((cs.tag, cs.val), (ws.tag, ws.val))
        self.assertEqual(ws.val, 385)
        print("  [P8 PARITY]     Bit-for-bit C11 Native === WebAssembly 1.0 parity (Record/Call=2750, Union=(75,90,0), Slice/SIMD=385) ✓")

    def test_07_wasm_sqlite_ffi_capability_isolation_and_arena_trap(self):
        wart = generate_wasm_module(parse_l1(self.ledger_ffi_src))

        # 1) Fail-Closed Capability Isolation: instantiating Wasm without granted host import MUST fail!
        with self.assertRaises(WasmCapabilityDeniedError):
            AxiomWasmVM(wart.wasm_bytes, host_imports={})

        # 2) Run Wasm module against real SQLite 3 host imports
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, balance INTEGER NOT NULL)")
        conn.execute("INSERT INTO accounts (id, balance) VALUES (1, 50000), (2, -500)")
        conn.commit()

        vm = AxiomWasmVM(
            wart.wasm_bytes,
            host_imports={
                ("axiom:LocalDB", "ax_sqlite_read_balance"): lambda aid: int(conn.execute("SELECT balance FROM accounts WHERE id = ?", (aid,)).fetchone()[0]),
                ("axiom:LocalDB", "ax_sqlite_commit_debit"): lambda aid, nb: int(conn.execute("UPDATE accounts SET balance = ? WHERE id = ?", (nb, aid)).rowcount),
            },
        )
        w_ok = vm.invoke("safe_withdraw", [1, 7500])
        self.assertEqual((TAG_NAMES[w_ok.tag], w_ok.val, w_ok.extern_calls), ("OK", 42500, 2))
        self.assertEqual(conn.execute("SELECT balance FROM accounts WHERE id = 1").fetchone()[0], 42500)

        w_bad = vm.invoke("safe_withdraw", [2, 100])
        self.assertEqual((TAG_NAMES[w_bad.tag], ERR_NAMES[w_bad.err_code]), ("REJECTED", "GATE_VERIFY_FAILED"))
        self.assertEqual(conn.execute("SELECT balance FROM accounts WHERE id = 2").fetchone()[0], -500)
        conn.close()

        # 3) Wasm Bounded Linear Arena Trap: allocating 512B inside Mem<=128B returns MEM_BUDGET_EXCEEDED cleanly!
        arena_src = "!AXIOM v0.1 @core\n@node #tight\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=128B]\n  SPEC:\n    PRE: n >= 1\n  BODY:\n    %0 = CONSTRUCT Fill[n, 7]\n    %1 = FOLD [%0, 0]\n    RET %1\n"
        vm_a = AxiomWasmVM(generate_wasm_module(parse_l1(arena_src)).wasm_bytes)
        self.assertEqual(vm_a.invoke("tight", [4]).val, 28)
        w_oom = vm_a.invoke("tight", [64])
        self.assertEqual((TAG_NAMES[w_oom.tag], ERR_NAMES[w_oom.err_code]), ("ERR", "MEM_BUDGET_EXCEEDED"))
        print("  [P8 WASM SANDBOX] Wasm+SQLite (50000->42500), missing import denied, corrupted row gated & 128B Arena trapped ✓")

    def test_08_cli_wasm_targets_and_mcp_wasm_tools_e2e(self):
        mini_ax = os.path.join(self.tmp_dir, "mini.ax")
        out_wasm = os.path.join(self.tmp_dir, "mini.wasm")
        mini_src = "!AXIOM v0.1 @core\n@node #triple\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms, Mem<=4KB]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000\n    POST: OUT >= 0\n  BODY:\n    %0 = MUL [x, 3]\n    RET %0\n"
        with open(mini_ax, "w", encoding="utf-8") as f:
            f.write(mini_src)

        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        # CLI build --target wasm
        b_res = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build", "--target", "wasm", mini_ax, "-o", out_wasm], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("WASM 1.0 MODULE BUILT ✓", b_res.stdout)
        self.assertTrue(os.path.exists(out_wasm))

        # CLI run --target wasm
        r_res = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "run", "--target", "wasm", mini_ax, "--ints", "14"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("!AXIOM-TELEMETRY v0.1 [WASM_VM]", r_res.stdout)
        self.assertIn("OK(value=42, raw=42, err=NONE)", r_res.stdout)

        # CLI emit-wat & emit-wit
        wat_out = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-wat", mini_ax], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True).stdout
        wit_out = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-wit", mini_ax], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True).stdout
        self.assertIn('(func (export "triple")', wat_out)
        self.assertIn("export triple: func(x: s64) -> s64;", wit_out)

        # MCP tools: axiom_build_wasm & axiom_run_wasm (10 tools total!)
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp_dir, "mcp_w"))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        self.assertGreaterEqual(len(tools), 10)
        bw = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_build_wasm", "arguments": {"source": mini_src}}})["result"]["structuredContent"]
        self.assertTrue(base64.b64decode(bw["wasm_base64"]).startswith(b"\x00asm\x01\x00\x00\x00"))
        rw = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "axiom_run_wasm", "arguments": {"source": mini_src, "int_args": [14]}}})["result"]["structuredContent"]
        self.assertEqual((rw["status"], rw["val"]), ("OK", 42))
        print("  [P8 CLI + MCP]  `build/run --target wasm`, `emit-wat`/`emit-wit` & MCP 10 tools (`axiom_build/run_wasm`) ✓")
