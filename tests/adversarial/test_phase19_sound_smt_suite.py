"""
Phase 19 (`AX-SOUND-SMT`) Dedicated Soundness & Verification Suite (`tests/adversarial/test_phase19_sound_smt_suite.py`).
"""
import os, shutil, subprocess, sys, tempfile, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import z3
from axiomc.codegen_x86_64 import generate_x86_64_elf
from axiomc.ir import decode_l0_binary, encode_l0_v3_binary
from axiomc.lexer_parser import parse_l1
from axiomc.smt_verifier import is_accepted_verdict, verify_program_smt
import axiomc.smt_verifier as smt_mod


class TestPhase19SoundSMTSuite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p19_test_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_01_mandatory_z3_lockfile_and_zero_milp_fallback(self):
        self.assertEqual(z3.get_version_string(), "4.13.4")
        with open(os.path.join(REPO_ROOT, "pyproject.toml"), encoding="utf-8") as _f:
            self.assertIn("z3-solver==4.13.4.0", _f.read())  # exact pin (r4): >= let z3 5.5.0 into the public clone
        lock_p = os.path.join(REPO_ROOT, "requirements.lock")
        self.assertTrue(os.path.exists(lock_p))
        with open(lock_p, encoding="utf-8") as _f:
            lock_txt = _f.read()
        self.assertIn("z3-solver==4.13.4.0", lock_txt)
        self.assertIn("--hash=sha256:", lock_txt)
        for mod_rel in ("axiomc/smt_verifier.py", "axiomc/multi_theory.py", "axiomc/synth.py"):
            with open(os.path.join(REPO_ROOT, mod_rel), encoding="utf-8") as _f:
                src = _f.read()
            self.assertNotIn("scipy.optimize", src, f"Forbidden scipy.optimize fallback in {mod_rel}")
            self.assertNotIn("HAS_Z3 = False", src, f"Forbidden HAS_Z3=False fallback in {mod_rel}")

    def test_02_bit_precise_int64_overflow_and_div_min_neg1_rejected(self):
        for nm, pre, line in [
            ("add_ovf", "PRE: x >= 0", "%0 = ADD [x, 1]"),
            ("sub_ovf", "PRE: x <= 0", "%0 = SUB [x, 1]"),
            ("mul_ovf", "PRE: x >= 0", "%0 = MUL [x, 2]"),
            ("div_min", "PRE: b != 0", "%0 = DIV [a, b]"),
            ("neg_min", "PRE: x <= 0", "%0 = VAL -x"),
        ]:
            params = "[a: Int64, b: Int64]" if nm == "div_min" else "[x: Int64]"
            src = f"!AXIOM v0.1 @verified\n@node #{nm}\n  IN: {params}\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    {pre}\n    POST: OUT == OUT\n  BODY:\n    {line}\n    RET %0\n"
            r = verify_program_smt(parse_l1(src))[0]
            self.assertEqual(r.status, "REJECTED")
            self.assertIn("SMT_ARITH_OVERFLOW_CHECK", r.delta_report or "")
        safe_src = "!AXIOM v0.1 @verified\n@node #safe_add\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT > x\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        r_ok = verify_program_smt(parse_l1(safe_src))[0]
        self.assertEqual(r_ok.status, "PROVED", r_ok.delta_report)
        self.assertIn("(set-logic QF_BV)", r_ok.smtlib2_script)

    def test_03_finance_bitvec128_exact_dmul_ddiv(self):
        fin_ok = "!AXIOM v0.1 @finance\n@node #vat_ok\n  IN: [net: Decimal<2>]\n  OUT: Decimal<2>\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: net >= 0.00 AND net <= 100000.00\n    POST: OUT >= 0.00 AND OUT <= 115000.00\n    TEST: [10000] => 11500\n  BODY:\n    %0 = DMUL [net, 1.15]\n    RET %0\n"
        r_ok = verify_program_smt(parse_l1(fin_ok))[0]
        self.assertEqual(r_ok.status, "PROVED", r_ok.delta_report)
        self.assertEqual(r_ok.engine, "Z3-QF_BV-Decimal128")
        fin_ovf = "!AXIOM v0.1 @finance\n@node #vat_ovf\n  IN: [net: Decimal<2>]\n  OUT: Decimal<2>\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: net >= 0.00\n    POST: OUT >= 0.00\n  BODY:\n    %0 = DMUL [net, 2.00]\n    RET %0\n"
        self.assertEqual(verify_program_smt(parse_l1(fin_ovf))[0].status, "REJECTED")

    def test_04_full_boolean_logic_and_non_vacuity_and_completeness(self):
        bool_ok = "!AXIOM v0.1 @verified\n@node #or_not\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: (x >= 10 AND x <= 20) OR (x >= 50 AND x <= 60)\n    POST: NOT (x < 10) AND (OUT >= 11 OR OUT <= 61)\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        self.assertEqual(verify_program_smt(parse_l1(bool_ok))[0].status, "PROVED")
        r_emp = verify_program_smt(parse_l1("!AXIOM v0.1 @core\n@type #T\n  BASE: Int64\n"))[0]
        self.assertEqual(r_emp.status, "REJECTED")
        self.assertIn("EMPTY_MODULE_REJECTED", r_emp.delta_report or "")
        no_post = "!AXIOM v0.1 @verified\n@node #nopost\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n  BODY:\n    %0 = VAL x\n    RET %0\n"
        r_np = verify_program_smt(parse_l1(no_post))[0]
        self.assertEqual(r_np.status, "REJECTED")
        self.assertIn("MISSING_POST_IN_VERIFIED_CAPSULE", r_np.delta_report or "")

    def test_05_honest_disjoint_verdicts_and_x86_64_runtime_post_trap_1010(self):
        fz_ok = "!AXIOM v0.1 @core\n@node #area_fz\n  IN: [w: Int64, h: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  TIER: FUZZ_BOUNDED\n  SPEC:\n    PRE: w >= 0 AND h >= 0\n    POST: OUT >= 0\n    TEST: [6, 7] => 42\n  BODY:\n    %0 = MUL [w, h]\n    RET %0\n"
        r_fz = verify_program_smt(parse_l1(fz_ok))[0]
        self.assertEqual(r_fz.status, "FUZZ_BOUNDED_5K_OK")
        self.assertTrue(is_accepted_verdict(r_fz.status))
        # Phase 26 migration: obligations_checked now counts property
        # clauses only; evaluated samples live in samples_checked.
        self.assertGreaterEqual(r_fz.samples_checked, 1000)
        self.assertEqual(r_fz.obligations_checked, 1)
        rt_src = "!AXIOM v0.1 @core\n@node #rt_x86\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 100\n  BODY:\n    %0 = VAL x\n    RET %0\n"
        prog_rt = parse_l1(rt_src)
        r_rt = verify_program_smt(prog_rt)[0]
        self.assertEqual((r_rt.status, r_rt.obligations_checked), ("RUNTIME_CHECKED_ONLY", 0))
        elf_p = os.path.join(self.tmp, "rt_post_x86")
        with open(elf_p, "wb") as f: f.write(generate_x86_64_elf(prog_rt).elf_bytes)
        os.chmod(elf_p, 0o755)
        ok_run = subprocess.run([elf_p, "150"], capture_output=True, text=True)
        bad_run = subprocess.run([elf_p, "42"], capture_output=True, text=True)
        self.assertEqual((ok_run.returncode, ok_run.stdout.strip()), (0, "OK(val=150, err=0)"))
        self.assertEqual((bad_run.returncode, bad_run.stdout.strip()), (1, "ERR(val=42, err=1010)"))

    def test_06_decreases_termination_for_inductive_loop_and_self_recursion_and_l0v2_roundtrip(self):
        lp_no_dec = "!AXIOM v0.1 @verified\n@node #lp_nd\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=50, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 50\n    INV: acc >= 0 AND acc <= i * 50 AND i >= 0 AND i <= n\n    POST: OUT >= 0\n  BODY:\n    %0 = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + i + 1] YIELD acc\n    RET %0\n"
        self.assertEqual(verify_program_smt(parse_l1(lp_no_dec))[0].status, "REJECTED")
        prog_dec = parse_l1(lp_no_dec.replace("POST: OUT >= 0", "POST: OUT >= 0\n    DECREASES: n - i"))
        self.assertEqual(verify_program_smt(prog_dec)[0].status, "PROVED")
        self.assertEqual(decode_l0_binary(encode_l0_v3_binary(prog_dec)).nodes[0].spec.decreases, ["n - i"])
        rec_exact = "!AXIOM v0.1 @verified\n@node #tri\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=15, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 15\n    POST: OUT >= 0 AND OUT <= n * 15\n    DECREASES: n\n  BODY:\n    %0 = GUARD (n > 0) ELSE RET 0\n    %1 = SUB [n, 1]\n    %2 = CALL #tri [%1]\n    %3 = ADD [n, %2]\n    RET %3\n"
        self.assertEqual(verify_program_smt(parse_l1(rec_exact))[0].status, "PROVED")
        self.assertEqual(verify_program_smt(parse_l1(rec_exact.replace("DECREASES: n", "DECREASES: n + 100")))[0].status, "REJECTED")

    def test_07_assume_guarantee_rejects_smt_proved_calling_runtime_checked_callee(self):
        src = (
            "!AXIOM v0.1 @core\n"
            "@node #weak_callee\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 100\n  BODY:\n    %0 = VAL x\n    RET %0\n"
            "@node #strong_caller\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  TIER: SMT_PROVED\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 100\n  BODY:\n    %0 = CALL #weak_callee [x]\n    RET %0\n"
        )
        res = verify_program_smt(parse_l1(src))
        self.assertEqual((res[0].status, res[1].status), ("RUNTIME_CHECKED_ONLY", "REJECTED"))
        self.assertIn("SMT_ASSUME_GUARANTEE_TIER_CHECK", res[1].delta_report or "")

    def test_08_emit_gates_block_unverified_program_across_all_emitters(self):
        bad = os.path.join(self.tmp, "bad_emit.ax")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("!AXIOM v0.1 @verified\n@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 999\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
        for cmd in (["emit-c", bad], ["emit-wat", bad], ["emit-wit", bad], ["emit-wgsl", "--experimental-target", bad], ["emit-cuda", "--experimental-target", bad]):
            self.assertNotEqual(subprocess.run([sys.executable, "-B", "-m", "axiomc.cli"] + cmd, cwd=REPO_ROOT, capture_output=True, text=True).returncode, 0)

    def test_09_timeout_returns_unknown_timeout_fail_closed(self):
        orig_cap = smt_mod.Z3_CAPSULE_TIMEOUT_MS
        try:
            smt_mod.Z3_CAPSULE_TIMEOUT_MS = 0
            r = verify_program_smt(parse_l1("!AXIOM v0.1 @verified\n@node #t\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 1\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"))[0]
            self.assertEqual(r.status, "UNKNOWN_TIMEOUT")
            self.assertFalse(is_accepted_verdict(r.status))
        finally:
            smt_mod.Z3_CAPSULE_TIMEOUT_MS = orig_cap


if __name__ == "__main__":
    unittest.main()
