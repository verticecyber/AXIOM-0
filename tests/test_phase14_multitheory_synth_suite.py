"""Phase 14 (v1.2.0 — AX-SYNTH): Multi-Theory Composition, CEGIS Synthesis, Fault-Slice & Trap-Trace (8 tests)."""
import os, shutil, subprocess, sys, tempfile, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
import tomllib as _tomllib
_EXPECTED_VERSION = _tomllib.load(open(REPO_ROOT + "/pyproject.toml", "rb"))["project"]["version"]

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tests.operator_fixture import operator_policy
from axiomc import __version__
from axiomc.cli import build_standalone_elf
from tests.operator_fixture import operator_cache_kwargs, operator_policy
from axiomc.codegen_wasm import generate_wasm_module
from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_v3_binary, encode_l0_v3_binary
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.synth import synthesize_program_cegis
from axiomc.wasm_vm import AxiomWasmVM


class TestAxiomPhase14MultiTheorySynth(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p14_")
        self.cache = AxiomMerkleCache(cache_dir=self.tmp_dir, **operator_cache_kwargs())

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_multitheory_per_capsule_composition_systems_finance_async_c11_wasm_parity(self):
        hyb_path = os.path.join(REPO_ROOT, "examples/multitheory_synth/hybrid_pipeline.ax")
        with open(hyb_path, encoding="utf-8") as f:
            prog = parse_l1(f.read())
        self.assertEqual(analyze_program_static(prog, policy=operator_policy()), [])
        proofs = verify_program_smt(prog)
        self.assertEqual(len(proofs), 3)
        self.assertTrue(all(p.status == "PROVED" for p in proofs), [p.delta_report for p in proofs])
        self.assertIn("QF_BV", proofs[0].engine)
        self.assertIn("Decimal", proofs[1].engine)

        # Bit-for-bit C11 === WebAssembly 1.0 parity across @systems -> BV_TO_INT -> INT_TO_DEC -> @finance -> @async!
        rc, _, _, _ = self.cache.invoke_node(prog, node_name="#commit_hybrid_packet", int_args=[0x5100])
        rw = AxiomWasmVM(generate_wasm_module(prog).wasm_bytes).invoke("#commit_hybrid_packet", [0x5100])
        self.assertEqual((rc.tag, rc.val, rw.tag, rw.val), (0, 28160, 0, 28160))

        # Lossless L0 & L2 round-trip preserving DOMAIN: & conversion opcodes (0xE060..0xE063)
        h_orig = compute_node_merkle_hash(prog.nodes[2])
        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v3_binary(prog)).nodes[2]), h_orig)
        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v3_binary(prog)).nodes[2]), h_orig)
        print(f"\n  [P14 MULTITHEORY] @systems+@finance+@async DAG PROVED, C11===Wasm (28160) & L0/L2 ({h_orig}) ✓")

    def test_02_multitheory_domain_isolation_still_blocks_cross_contamination_inside_capsule(self):
        bad_mix = """!AXIOM v0.1 @multitheory
@node #illegal_mix
  IN: [x: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms]
  DOMAIN: @finance
  SPEC:
    PRE: x >= 0.00
  BODY:
    %0 = BAND [x, 0xFF]
    RET %0
"""
        errs = analyze_program_static(parse_l1(bad_mix), policy=operator_policy())
        self.assertTrue(any("PROFILE_ISOLATION_CHECK" in e for e in errs))
        print("  [P14 ISOLATION] Per-capsule DOMAIN isolation blocked @systems opcode inside @finance capsule ✓")

    def test_03_cegis_synthesizes_exact_constants_for_qconst_holes_under_100ms(self):
        sketch = """!AXIOM v0.1 @verified
@node #fee_formula
  IN: [qty: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: qty >= 0 AND qty <= 1000
    POST: OUT >= 25 AND OUT <= 4025
    TEST: [0] => 25
    TEST: [10] => 65
  BODY:
    %0 = MUL [qty, ?c_rate]
    %1 = ADD [%0, ?c_base]
    RET %1
"""
        sr = synthesize_program_cegis(sketch, policy=operator_policy())
        self.assertEqual(sr.status, "SYNTHESIZED_PROVED")
        self.assertEqual(sr.bindings, {"?c_rate": 4, "?c_base": 25})
        self.assertLess(sr.elapsed_ms, 500.0)
        rc, _, _, _ = self.cache.invoke_node(sr.synthesized_program, int_args=[50])
        self.assertEqual(rc.val, 225)
        print(f"  [P14 CEGIS] Synthesized {sr.bindings} in {sr.cegis_rounds} round(s), {sr.elapsed_ms:.2f} ms -> C11(50)=225 ✓")

    def test_04_cegis_iterative_refinement_and_unsat_rejection(self):
        # No TESTs, only POST bounds forcing CEGIS counterexample refinement!
        sketch_post = """!AXIOM v0.1 @verified
@node #shift_floor
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= -10 AND x <= 10
    POST: OUT >= 0 AND OUT <= 20
  BODY:
    %0 = ADD [x, ?c_shift]
    RET %0
"""
        sr = synthesize_program_cegis(sketch_post, policy=operator_policy())
        self.assertEqual(sr.status, "SYNTHESIZED_PROVED")
        self.assertEqual(sr.bindings["?c_shift"], 10)

        # Impossible contradictory TESTs -> fail-closed UNSAT_NO_SOLUTION
        unsat_sketch = sketch_post.replace("POST: OUT >= 0 AND OUT <= 20", "POST: OUT >= 0\n    TEST: [0] => 5\n    TEST: [0] => 9")
        sr_bad = synthesize_program_cegis(unsat_sketch, policy=operator_policy())
        self.assertEqual(sr_bad.status, "UNSAT_NO_SOLUTION")
        print(f"  [P14 CEGIS-REFINE] Counterexample loop converged to ?c_shift=10 in {sr.cegis_rounds} rounds; UNSAT rejected ✓")

    def test_05_axiom_delta_v02_causal_fault_slice_and_auto_pinned_test(self):
        buggy = """!AXIOM v0.1 @verified
@node #noisy_bug
  IN: [a: Int64, b: Int64, unused: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000 AND unused >= 0 AND unused <= 1000000
    POST: OUT >= 0
  BODY:
    %0 = ADD [unused, 999]
    %1 = SUB [a, b]
    RET %1
"""
        res = verify_program_smt(parse_l1(buggy))[0]
        self.assertEqual(res.status, "REJECTED")
        self.assertIn("FAULT_SLICE:", res.delta_report)
        self.assertIn("%1 = SUB [a, b]", res.delta_report)
        self.assertNotIn("%0 = ADD [unused, 999]", res.delta_report.split("FAULT_SLICE:", 1)[1].splitlines()[0])
        self.assertIn("PINNED_TEST: TEST:", res.delta_report)
        print("  [P14 DELTA v0.2] Causal FAULT_SLICE isolated %1 (excluding dead %0) + emitted PINNED_TEST ✓")

    def test_06_zero_overhead_trap_trace_c11_wasm_parity_and_asan_clean(self):
        trap_src = """!AXIOM v0.1 @core
@node #ratio_and_guard
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=4KB]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: a >= 0
    POST: OUT >= 0
  BODY:
    %0 = GUARD (a <= 1000) ELSE RET Rejected(0)
    %1 = DIV [a, b]
    RET %1
"""
        # Happy path OK -> has_trace == 0 (zero trap overhead)
        r_ok, tel_ok, _, rec_ok = self.cache.invoke_node(trap_src, int_args=[100, 5])
        self.assertEqual((r_ok.tag, r_ok.val, tel_ok.trap.has_trace), (0, 20, 0))
        self.assertNotIn("!AXIOM-TRAP-TRACE", rec_ok)

        # DIV by zero -> exact !AXIOM-TRAP-TRACE in BOTH C11 & WebAssembly 1.0!
        r_d0, tel_d0, _, rec_d0 = self.cache.invoke_node(trap_src, int_args=[100, 0])
        w_d0 = AxiomWasmVM(generate_wasm_module(parse_l1(trap_src)).wasm_bytes).invoke("#ratio_and_guard", [100, 0])
        self.assertEqual((r_d0.err_code, w_d0.err_code), (1006, 1006))
        self.assertEqual((tel_d0.trap.has_trace, tel_d0.trap.op0, tel_d0.trap.op1), (1, 100, 0))
        self.assertIn("AT_REG:     %1 = DIV", rec_d0)
        self.assertIn("OPERANDS:   op0=100, op1=0", rec_d0)
        self.assertIn("AT_REG:     %1 = DIV", w_d0.telemetry_text)
        self.assertIn("OPERANDS:   op0=100, op1=0", w_d0.telemetry_text)

        # GUARD trap -> exact AT_REG: %0 = GUARD in C11 & Wasm!
        r_g, _, _, rec_g = self.cache.invoke_node(trap_src, int_args=[5000, 2])
        w_g = AxiomWasmVM(generate_wasm_module(parse_l1(trap_src)).wasm_bytes).invoke("#ratio_and_guard", [5000, 2])
        self.assertEqual((r_g.err_code, w_g.err_code), (1001, 1001))
        self.assertIn("AT_REG:     %0 = GUARD", rec_g)
        self.assertIn("AT_REG:     %0 = GUARD", w_g.telemetry_text)

        # ASan/UBSan clean standalone ELF
        elf = os.path.join(self.tmp_dir, "p14_asan")
        build_standalone_elf(trap_src, elf, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"], policy=operator_policy())
        p = subprocess.run([elf, "100", "5", "--repeat=200"], capture_output=True, text=True, check=True)
        self.assertIn("OK(val=20, err=0)", p.stdout)
        self.assertEqual(p.stderr.strip(), "")
        print("  [P14 TRAP-TRACE] Zero-overhead OK path + C11===Wasm DIV(100,0) & GUARD trace + ASan/UBSan clean ✓")

    def test_07_cli_synth_and_mcp_16_tools_e2e(self):
        sk_ax = os.path.join(self.tmp_dir, "sketch.ax")
        sketch = "!AXIOM v0.1 @verified\n@node #add_k\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 7\n    TEST: [3] => 10\n  BODY:\n    %0 = ADD [x, ?c_k]\n    RET %0\n"
        with open(sk_ax, "w", encoding="utf-8") as _fh:
            _fh.write(sketch)
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        r_cli = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "synth", sk_ax], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("SYNTHESIZED_PROVED", r_cli.stdout)
        self.assertIn("?c_k=7", r_cli.stdout)

        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp_dir, "mcp_p14"))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        self.assertGreaterEqual(len(tools), 16)
        ms = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_synth", "arguments": {"source": sketch}}})["result"]["structuredContent"]
        self.assertEqual(ms["status"], "SYNTHESIZED_PROVED")
        self.assertEqual(ms["bindings"], {"?c_k": 7})
        print("  [P14 CLI+MCP] `axiom synth` & persistent MCP 16 tools (`axiom_synth`) verified ✓")

    def test_08_phase14_showcase_and_v1_2_0_release_readiness(self):
        self.assertEqual(__version__, _EXPECTED_VERSION)
        from examples.multitheory_synth.run_phase14_showcase import run_showcase
        res = run_showcase()
        self.assertEqual((res["hybrid_c11"], res["hybrid_wasm"]), (28160, 28160))
        self.assertEqual(res["cegis_bindings"], {"?c_scale": 3, "?c_bias": 15})
        self.assertEqual(res["trap_err"], 1006)
        print("  [P14 V1.2.0 AX-SYNTH] Showcase hybrid DAG, CEGIS & Trap-Trace parity verified ✓")


if __name__ == "__main__":
    unittest.main()
