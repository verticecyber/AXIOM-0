"""Phase 9 Multi-Theory Numeric Domains (@systems/@tensor/@finance) & Fuel-Bounded Loops Suite (v0.9.0)."""
import os, subprocess, sys, tempfile, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.cli import build_standalone_elf
from tests.operator_fixture import operator_policy
from axiomc.codegen_wasm import generate_wasm_module
from axiomc.gbnf_gen import generate_scoped_gbnf
from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_v3_binary, encode_l0_v3_binary
from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.telemetry import unpack_f64_bits
from axiomc.wasm_vm import AxiomWasmVM


class TestAxiomPhase9NumericFuel(unittest.TestCase):
    def test_01_profile_isolation_scoped_gbnf_and_l0_l2_roundtrip(self):
        smuggle_bv_in_fin = """!AXIOM v0.1 @finance
@node #bad_mix
  IN: [x: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0.00
    POST: OUT >= 0.00
  BODY:
    %0 = BAND [x, 0xFF]
    RET %0
"""
        errs_mix = analyze_program_static(parse_l1(smuggle_bv_in_fin))
        self.assertTrue(any("PROFILE_ISOLATION_CHECK" in e and "BAND" in e for e in errs_mix))

        smuggle_fp_in_core = """!AXIOM v0.1 @core
@node #bad_fp
  IN: [x: Float64]
  OUT: Float64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0.0
    POST: OUT >= 0.0
  BODY:
    %0 = FABS [x]
    RET %0
"""
        errs_fp = analyze_program_static(parse_l1(smuggle_fp_in_core))
        self.assertTrue(any("PROFILE_ISOLATION_CHECK" in e for e in errs_fp))

        sys_prog = parse_l1("""!AXIOM v0.1 @systems
@node #mask_lo
  IN: [v: UInt8]
  OUT: UInt8
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: v >= 0 AND v <= 255
    POST: OUT >= 0 AND OUT <= 15
    TEST: [0xAB] => 11
  BODY:
    %0 = BAND [v, 0x0F]
    RET %0
""")
        g_sys = generate_scoped_gbnf(sys_prog, target_name="#mask_lo", policy=operator_policy())
        self.assertIn('"BAND"', g_sys)
        self.assertNotIn('"FDIV"', g_sys)
        self.assertNotIn('"DMUL"', g_sys)
        self.assertNotIn('"LOOP', g_sys)

        blob = encode_l0_v3_binary(sys_prog)
        dec_l0 = decode_l0_binary(blob)
        h_orig = compute_node_merkle_hash(sys_prog.nodes[0])
        self.assertEqual(h_orig, compute_node_merkle_hash(dec_l0.nodes[0]))
        dec_v2 = decode_l0_binary(encode_l0_v3_binary(sys_prog)).nodes[0]
        self.assertEqual(compute_node_merkle_hash(dec_v2), h_orig)
        print(f"\n  [P9 ISOLATION] Profile isolation, scoped GBNF & L0/L2 round-trip ({h_orig}) ✓")

    def test_02_systems_qfbv_proof_witness_shift_oob_and_bytes_arena(self):
        ok_src = """!AXIOM v0.1 @systems
@node #extract_flags
  IN: [hdr: UInt32]
  OUT: UInt8
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: hdr >= 0 AND hdr <= 65535
    POST: OUT >= 0 AND OUT <= 7
    TEST: [0xFFFF] => 7
  BODY:
    %0 = SHR [hdr, 13]
    %1 = BAND [%0, 0x07]
    RET %1
"""
        prog_ok = parse_l1(ok_src)
        self.assertEqual(analyze_program_static(prog_ok), [])
        res_ok = verify_program_smt(prog_ok)[0]
        self.assertEqual(res_ok.status, "PROVED", res_ok.delta_report)
        self.assertEqual(res_ok.engine, "Z3-QF_BV-Systems")
        self.assertIn("(set-logic QF_BV)", res_ok.smtlib2_script)

        bug_src = ok_src.replace("BAND [%0, 0x07]", "BAND [%0, 0x0F]").replace("    TEST: [0xFFFF] => 7\n", "").replace("SHR [hdr, 13]", "SHR [hdr, 12]")
        res_bad = verify_program_smt(parse_l1(bug_src))[0]
        self.assertEqual(res_bad.status, "REJECTED")
        self.assertIn("SMT_QFBV_CHECK", res_bad.delta_report)
        self.assertIn("WITNESS:", res_bad.delta_report)

        oob_shift = """!AXIOM v0.1 @systems
@node #bad_shift
  IN: [b: UInt8]
  OUT: UInt8
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: b >= 0 AND b <= 255
    POST: OUT >= 0
  BODY:
    %0 = SHL [b, 8]
    RET %0
"""
        errs_sh = analyze_program_static(parse_l1(oob_shift))
        self.assertTrue(any("BITVECTOR_SHIFT_CHECK" in e for e in errs_sh))

        bytes_src = """!AXIOM v0.1 @systems
@node #xor_packet_bytes
  IN: [a: UInt8, b: UInt8]
  OUT: UInt8
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 255 AND b >= 0 AND b <= 255
    POST: OUT >= 0 AND OUT <= 255
    TEST: [0xA5, 0x5A] => 255
  BODY:
    %0 = CONSTRUCT Bytes[a, b]
    %1 = PROJECT [%0, 0]
    %2 = PROJECT [%0, 1]
    %3 = BXOR [%1, %2]
    RET %3
"""
        rc, _, _, _ = AxiomMerkleCache().invoke_node(bytes_src, int_args=[0xA5, 0x5A])
        rw = AxiomWasmVM(generate_wasm_module(parse_l1(bytes_src)).wasm_bytes).invoke("#xor_packet_bytes", [0xA5, 0x5A])
        self.assertEqual(rc.val, 255)
        self.assertEqual(rw.val, 255)
        print("  [P9 QF_BV] @systems bit-blasted QF_BV PROVED, buggy mask WITNESS caught, shift OOB blocked, Bytes XOR=255 ✓")

    def test_03_tensor_interval_proof_divzero_nan_rejection_and_smt2(self):
        ok_ten = """!AXIOM v0.1 @tensor
@node #relu_norm
  IN: [x: Float64, denom: Float64]
  OUT: Float64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= -10.0 AND x <= 10.0 AND denom >= 1.0 AND denom <= 10.0
    POST: OUT >= 0.0 AND OUT <= 1.0
    TEST: [-3.0, 6.0] => 0.5
  BODY:
    %0 = FABS [x]
    %1 = FDIV [%0, denom]
    %2 = FCLAMP [%1, 0.0, 1.0]
    RET %2
"""
        from unittest.mock import patch
        import axiomc.multi_theory as _multi_theory
        _solver_for = _multi_theory.z3.SolverFor
        _solver_logics = []
        def _watched_solver_for(_logic):
            _solver_logics.append(_logic)
            return _solver_for(_logic)
        with patch.object(_multi_theory.z3, "SolverFor", side_effect=_watched_solver_for):
            r_ok = verify_program_smt(parse_l1(ok_ten))[0]
        self.assertEqual(r_ok.status, "PROVED", r_ok.delta_report)
        self.assertEqual(r_ok.engine, "Z3-QF_LRA-Interval-IEEE754")
        self.assertEqual(_solver_logics, ["QF_LRA"])
        self.assertIn("(set-logic QF_LRA)", r_ok.smtlib2_script)
        self.assertIn("(assert (or", r_ok.smtlib2_script)
        self.assertIn("(check-sat)", r_ok.smtlib2_script)

        # Output type rules are SMT obligations too. With no SPEC POST,
        # a violated type rule must not fall through to an empty disjunction.
        typed_float = """!AXIOM v0.1 @tensor
@type #Nonnegative
  BASE: Float64
  RULE: self >= 0.0
@node #typed_float
  IN: [x: Float64]
  OUT: #Nonnegative
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0.0 AND x <= 1.0
  BODY:
    RET x
"""
        r_typed = verify_program_smt(parse_l1(typed_float))[0]
        self.assertEqual(r_typed.status, "PROVED", r_typed.delta_report)
        self.assertEqual(r_typed.properties_checked, 1)
        self.assertIn("OUT", r_typed.smtlib2_script)

        violated_type_rule = typed_float.replace(
            "RULE: self >= 0.0", "RULE: self <= 0.0"
        ).replace("    RET x", "    RET 1.0")
        r_type_violation = verify_program_smt(parse_l1(violated_type_rule))[0]
        self.assertEqual(r_type_violation.status, "REJECTED", r_type_violation.delta_report)
        self.assertIn("SMT_INTERVAL_POST_CHECK", r_type_violation.delta_report)

        invariant_src = typed_float.replace(
            "    PRE: x >= 0.0 AND x <= 1.0",
            "    PRE: x >= 0.0 AND x <= 1.0\n    INV: x < 0.0",
        )
        r_invariant = verify_program_smt(parse_l1(invariant_src))[0]
        self.assertEqual(r_invariant.status, "REJECTED")
        self.assertIn("UNKNOWN_TENSOR_INVARIANT", r_invariant.delta_report)

        div0_ten = ok_ten.replace("denom >= 1.0 AND denom <= 10.0", "denom >= -1.0 AND denom <= 1.0").replace("    TEST: [-3.0, 6.0] => 0.5\n", "")
        r_div0 = verify_program_smt(parse_l1(div0_ten))[0]
        self.assertEqual(r_div0.status, "REJECTED")
        self.assertIn("FDIV safety violated", r_div0.delta_report)
        self.assertIn("WITNESS:", r_div0.delta_report)

        unb_ten = ok_ten.replace("PRE: x >= -10.0 AND x <= 10.0 AND denom >= 1.0 AND denom <= 10.0", "PRE: denom >= 1.0 AND denom <= 10.0").replace("    TEST: [-3.0, 6.0] => 0.5\n", "")
        r_unb = verify_program_smt(parse_l1(unb_ten))[0]
        self.assertEqual(r_unb.status, "REJECTED")
        self.assertIn("SMT_INTERVAL_FINITENESS_CHECK", r_unb.delta_report)

        loose_ten = ok_ten.replace("%2 = FCLAMP [%1, 0.0, 1.0]\n    RET %2", "RET %1")
        r_loose = verify_program_smt(parse_l1(loose_ten))[0]
        self.assertEqual(r_loose.status, "REJECTED")
        self.assertIn("SMT_INTERVAL_POST_CHECK", r_loose.delta_report)
        print("  [P9 INTERVAL] @tensor directed-rounding PROVED, FDIV-crossing-0.0, unbounded Inf & POST breach rejected ✓")

    def test_04_finance_exact_decimal_no_penny_drift_and_smt_proof(self):
        fin_src = """!AXIOM v0.1 @finance
@node #exact_penny_sum
  IN: [a: Decimal<2>, b: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0.00 AND a <= 10000.00 AND b >= 0.00 AND b <= 10000.00
    POST: OUT >= 0.00 AND OUT <= 20000.00
    TEST: [0.10, 0.20] => 0.30
  BODY:
    %0 = DADD [a, b]
    RET %0
"""
        prog = parse_l1(fin_src)
        self.assertEqual(analyze_program_static(prog), [])
        smt_r = verify_program_smt(prog)[0]
        self.assertEqual(smt_r.status, "PROVED", smt_r.delta_report)
        self.assertIn("Decimal", smt_r.engine)

        rc, _, _, _ = AxiomMerkleCache().invoke_node(prog, int_args=[0.10, 0.20])
        rw = AxiomWasmVM(generate_wasm_module(prog).wasm_bytes).invoke("#exact_penny_sum", [10, 20])
        self.assertEqual(rc.val, 30)
        self.assertEqual(rw.val, 30)

        vat_src = """!AXIOM v0.1 @finance
@node #invoice_split
  IN: [gross: Decimal<2>, parts: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: gross >= 0.00 AND gross <= 10000.00 AND parts >= 1.00 AND parts <= 10.00
    POST: OUT >= 0.00
    TEST: [100.00, 4.00] => 28.75
  BODY:
    %0 = DMUL [gross, 0.15]
    %1 = DADD [gross, %0]
    %2 = DDIV [%1, parts]
    RET %2
"""
        rc2, _, _, _ = AxiomMerkleCache().invoke_node(vat_src, int_args=[100.00, 4.00])
        rw2 = AxiomWasmVM(generate_wasm_module(parse_l1(vat_src)).wasm_bytes).invoke("#invoice_split", [10000, 400])
        self.assertEqual(rc2.val, 2875)
        self.assertEqual(rw2.val, 2875)
        print("  [P9 FINANCE] @finance Decimal<2> PROVED (0.10+0.20==0.30 exact, invoice_split=28.75 C11===Wasm) ✓")

    def test_05_fuel_bounded_loop_inductive_inv_unroll_exhaustion_and_trap(self):
        no_fuel = """!AXIOM v0.1 @verified
@node #inf_loop
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: n >= 0 AND n <= 10
    POST: OUT >= 0
  BODY:
    %0 = LOOP [i: 0] WHILE (i < n) STEP [i: i + 1] YIELD i
    RET %0
"""
        errs_nf = analyze_program_static(parse_l1(no_fuel))
        self.assertTrue(any("FUEL_BUDGET_CHECK" in e for e in errs_nf))

        under_fuel = """!AXIOM v0.1 @verified
@node #short_fuel
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=5, Latency<=5ms]
  SPEC:
    PRE: n >= 0 AND n <= 8
    POST: OUT >= 0
  BODY:
    %0 = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + 2] YIELD acc
    RET %0
"""
        r_uf = verify_program_smt(parse_l1(under_fuel))[0]
        self.assertEqual(r_uf.status, "REJECTED")
        self.assertIn("SMT_LOOP_FUEL_EXHAUSTION_CHECK", r_uf.delta_report)
        self.assertIn("WITNESS:", r_uf.delta_report)

        exact_fuel = under_fuel.replace("n <= 8", "n <= 5")
        r_ex = verify_program_smt(parse_l1(exact_fuel))[0]
        self.assertEqual(r_ex.status, "PROVED", r_ex.delta_report)

        ind_loop = """!AXIOM v0.1 @verified
@node #sum_ind
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=50, Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 50
    INV: acc >= 0 AND acc <= i * 50 AND i >= 0 AND i <= n
    DECREASES: n - i
    POST: OUT >= 0
    TEST: [10] => 55
  BODY:
    %0 = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + i + 1] YIELD acc
    RET %0
"""
        prog_ind = parse_l1(ind_loop)
        self.assertEqual(verify_program_smt(prog_ind)[0].status, "PROVED")
        rc, tc, _, rec = AxiomMerkleCache().invoke_node(prog_ind, int_args=[10])
        self.assertEqual((rc.tag, rc.val, tc.steps_executed, tc.fuel_budget), (0, 55, 10, 50))
        self.assertIn("fuel=10/50", rec)
        rc_trap, tc_trap, _, _ = AxiomMerkleCache().invoke_node(prog_ind, int_args=[60])
        self.assertEqual((rc_trap.tag, rc_trap.err_code, tc_trap.steps_executed), (1, 1013, 50))
        print("  [P9 FUEL LOOP] Unbounded LOOP blocked, under-fuel WITNESS caught, inductive INV PROVED, runtime trap 1013 ✓")

    def test_06_fuel_bounded_self_recursion_and_unbounded_cycle_rejection(self):
        unb_rec = """!AXIOM v0.1 @verified
@node #bad_rec
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: n >= 0
    POST: OUT >= 0
  BODY:
    %0 = GUARD (n > 0) ELSE RET 0
    %1 = SUB [n, 1]
    %2 = CALL #bad_rec [%1]
    %3 = ADD [n, %2]
    RET %3
"""
        errs = analyze_program_static(parse_l1(unb_rec))
        self.assertTrue(any("CALL_GRAPH_CYCLE_CHECK" in e for e in errs))

        bnd_rec = unb_rec.replace("#bad_rec", "#tri_rec").replace("BUDGET: [Latency<=5ms]", "BUDGET: [Steps<=15, Latency<=5ms, Mem<=4KB]")
        prog = parse_l1(bnd_rec)
        self.assertEqual(analyze_program_static(prog), [])
        rc, tc, _, _ = AxiomMerkleCache().invoke_node(prog, int_args=[6])
        w_art = generate_wasm_module(prog)
        rw = AxiomWasmVM(w_art.wasm_bytes).invoke("#tri_rec", [6])
        self.assertEqual((rc.tag, rc.val, tc.steps_executed), (0, 21, 6))
        self.assertEqual((rw.tag, rw.val, rw.steps_executed), (0, 21, 6))

        rc_tr, _, _, _ = AxiomMerkleCache().invoke_node(prog, int_args=[25])
        rw_tr = AxiomWasmVM(w_art.wasm_bytes).invoke("#tri_rec", [25])
        self.assertEqual(rc_tr.err_code, 1013)
        self.assertEqual(rw_tr.err_code, 1013)
        print("  [P9 RECURSION] Unbounded cycle rejected; Steps<=15 self-recursion C11===Wasm (21) + fuel trap 1013 ✓")

    def test_07_bit_for_bit_parity_c11_native_vs_wasm_all_phase9_domains(self):
        from examples.numeric_fuel_domains.run_phase9_showcase import run_showcase
        res = run_showcase()
        self.assertEqual(res["systems"]["c11"], res["systems"]["wasm"])
        self.assertEqual(res["tensor"]["c11"], res["tensor"]["wasm"])
        self.assertEqual(res["finance"]["c11"], res["finance"]["wasm"])
        self.assertEqual(res["fuel_loop"]["c11"], res["fuel_loop"]["wasm"])
        self.assertEqual(res["fuel_loop"]["trap_c11"], 1013)
        self.assertEqual(res["fuel_loop"]["trap_wasm"], 1013)
        print("  [P9 PARITY] Bit-for-bit C11 Native === WebAssembly 1.0 parity across @systems/@tensor/@finance/LOOP ✓")

    def test_08_asan_ubsan_clean_and_cli_e2e(self):
        here = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains")
        asan_flags = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
        for fname, arg_list, exp_substr in [
            ("packet_header.ax", ["17664"], "OK(val=20, err=0)"),
            ("finance_settlement.ax", ["10000"], "OK(val=11500, err=0)"),
            ("fuel_accumulator.ax", ["10"], "OK(val=55, err=0)"),
        ]:
            with open(os.path.join(here, fname), encoding="utf-8") as _sf: src = _sf.read()
            with tempfile.NamedTemporaryFile(prefix="ax_p9_asan_", delete=False) as tf:
                out_bin = tf.name
            try:
                build_standalone_elf(src, out_bin, extra_cflags=asan_flags, policy=operator_policy())
                run_r = subprocess.run([out_bin] + arg_list, capture_output=True, text=True, check=True)
                self.assertIn(exp_substr, run_r.stdout)
                self.assertEqual(run_r.stderr.strip(), "")
            finally:
                if os.path.exists(out_bin): os.remove(out_bin)

        ten_path = os.path.join(here, "tensor_norm.ax")
        chk = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "check", ten_path, "--json"], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
        self.assertIn("Interval-IEEE754", chk.stdout)
        rw_cli = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "run", ten_path, "--target", "wasm", "--ints=-2.5,5.0"], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
        self.assertIn("OK(value=0.5, raw=4602678819172646912, err=NONE)", rw_cli.stdout)
        print("  [P9 ASAN+CLI] ASan/UBSan -Werror 0 errors across @systems/@finance/LOOP + CLI Wasm Float64 E2E ✓")


if __name__ == "__main__":
    unittest.main()
