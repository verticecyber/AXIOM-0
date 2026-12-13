"""Phase 6 @core Complete & FUBU Anti-Slop Suite (10 tests)."""
import os, shutil, subprocess, tempfile, unittest
from axiomc.cli import build_standalone_elf
from tests.operator_fixture import operator_cache_kwargs, operator_policy
from axiomc.codegen_c import generate_c11_module
from axiomc.ir import compute_node_merkle_hash
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_equivalence, verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.swarm import CallableSwarmWorker, SwarmOrchestrator
from axiomc.telemetry import ERR_NAMES, TAG_NAMES

class TestAxiomPhase6CoreFUBU(unittest.TestCase):
    def setUp(self): self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p6_"); self.cache = AxiomMerkleCache(cache_dir=self.tmp_dir, **operator_cache_kwargs())
    def tearDown(self): shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_algebraic_record_struct_and_project_asan(self):
        s = "!AXIOM v0.1 @core\n@type #Order\n  BASE: Record[gross: Int64, tax: Int64]\n@node #order_total\n  IN: [g: Int64, t: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  SPEC:\n    PRE: g >= 0 AND g <= 1000000 AND t >= 0 AND t <= 1000000\n    POST: OUT >= 0\n    TEST: [1000, 150] => 1150\n    TEST: [0, 0] => 0\n  BODY:\n    %0 = CONSTRUCT #Order [gross: g, tax: t]\n    %1 = PROJECT [%0, gross]\n    %2 = PROJECT [%0, tax]\n    %3 = ADD [%1, %2]\n    RET %3\n"
        prog = parse_l1(s)
        self.assertEqual((prog.types[0].kind, analyze_program_static(prog)), ("RECORD", []))
        self.assertIn("ax_rec_Order_t;", generate_c11_module(prog))
        self.assertTrue(any("does not exist in Record #Order" in e for e in analyze_program_static(parse_l1(s.replace("PROJECT [%0, tax]", "PROJECT [%0, nonexistent]")))))
        elf = os.path.join(self.tmp_dir, "rec_asan")
        build_standalone_elf(s, elf, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"], policy=operator_policy())
        r = subprocess.run([elf, "1000", "150"], capture_output=True, text=True, check=True)
        self.assertIn("OK(val=1150, err=0)", r.stdout); self.assertNotIn("AddressSanitizer", r.stderr)

    def test_02_algebraic_union_and_exhaustive_match(self):
        s = "!AXIOM v0.1 @core\n@type #PricingMode\n  BASE: Union[Flat: Int64, Percent: Int64, Free: Int64]\n@node #apply_pricing\n  IN: [mode: #PricingMode, base: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: base >= 100\n  BODY:\n    %0 = MATCH mode [Flat(f) => base - f, Percent(p) => base - p, Free(z) => z]\n    RET %0\n"
        self.assertEqual(analyze_program_static(parse_l1(s)), [])
        self.assertTrue(any("MATCH_EXHAUSTIVENESS_CHECK" in e for e in analyze_program_static(parse_l1(s.replace(", Free(z) => z", "")))))
        self.assertEqual((self.cache.invoke_node(s, int_args=[0, 25, 100])[0].val, self.cache.invoke_node(s, int_args=[1, 10, 100])[0].val, self.cache.invoke_node(s, int_args=[2, 0, 100])[0].val), (75, 90, 0))

    def test_03_safe_utf8_ax_str_t_boundary(self):
        s = "!AXIOM v0.1 @core\n@node #echo_ok\n  IN: [x: Int64, msg: Str<Origin:External>]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = VAL x\n    RET %0\n"
        r_ok = self.cache.invoke_node(s, int_args=[42], raw_str_bytes="Hello AXIOM-0 ✓".encode("utf-8"))[0]
        r_bad = self.cache.invoke_node(s, int_args=[42], raw_str_bytes=b"\xc0\xaf")[0]
        self.assertEqual((TAG_NAMES[r_ok.tag], r_ok.val, TAG_NAMES[r_bad.tag], ERR_NAMES[r_bad.err_code]), ("OK", 42, "REJECTED", "INVALID_UTF8"))

    def test_04_type_rule_auto_injected_into_smt(self):
        s = "!AXIOM v0.1 @verified\n@type #PositiveBRL\n  BASE: Int64\n  RULE: self >= 1\n@node #add_bonus\n  IN: [amt: #PositiveBRL]\n  OUT: #PositiveBRL\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: amt <= 1000000000\n  BODY:\n    %0 = ADD [amt, 10]\n    RET %0\n"
        self.assertEqual(verify_program_smt(parse_l1(s))[0].status, "PROVED")
        rb = verify_program_smt(parse_l1(s.replace("ADD [amt, 10]", "SUB [amt, 10]")))[0]
        self.assertEqual(rb.status, "REJECTED"); self.assertIn("TYPE_RULE(#PositiveBRL)", rb.delta_report)

    def test_05_compositional_node_to_node_calls_and_cycle_rejection(self):
        s = "!AXIOM v0.1 @core\n@node #tax_calc\n  IN: [net: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms, Mem<=4KB]\n  SPEC:\n    PRE: net >= 100 AND net <= 10000\n    POST: OUT >= 10 AND OUT <= 1000\n    TEST: [1000] => 100\n  BODY:\n    %0 = DIV [net, 10]\n    RET %0\n@node #invoice_gross\n  IN: [net: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Mem<=4KB]\n  SPEC:\n    PRE: net >= 100 AND net <= 10000\n    POST: OUT >= 110 AND OUT <= 11000\n    TEST: [1000] => 1100\n  BODY:\n    %0 = CALL #tax_calc [net]\n    %1 = ADD [net, %0]\n    RET %1\n"
        self.assertTrue(all(p.status == "PROVED" for p in verify_program_smt(parse_l1(s))))
        self.assertEqual(self.cache.invoke_node(s, node_name="#invoice_gross", int_args=[2500])[0].val, 2750)
        cyc = "!AXIOM v0.1 @core\n@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CALL #b [x]\n    RET %0\n@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CALL #a [x]\n    RET %0\n"
        self.assertTrue(any("CALL_GRAPH_CYCLE_CHECK" in e for e in analyze_program_static(parse_l1(cyc))))

    def test_06_executable_smtlib2_export_and_z3_wiring(self):
        s = "!AXIOM v0.1 @verified\n@node #safe_sub\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: a >= 10 AND b >= 0 AND b <= 5\n    POST: OUT >= 5\n  BODY:\n    %0 = SUB [a, b]\n    RET %0\n"
        res = verify_program_smt(parse_l1(s))[0]
        self.assertEqual(res.status, "PROVED"); self.assertIn("(set-logic QF_BV)", res.smtlib2_script)

    def test_07_canonical_normal_form_l0_eliminates_val_duality(self):
        n1 = parse_l1("!AXIOM v0.1 @core\n@node #m1\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = SUB [a, b]\n    RET %0\n").nodes[0]
        n2 = parse_l1("!AXIOM v0.1 @core\n@node #m2\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000 AND y >= 0 AND y <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = VAL x - y\n    RET %0\n").nodes[0]
        self.assertEqual(compute_node_merkle_hash(n1), compute_node_merkle_hash(n2))

    def test_08_spec_test_vectors_block_lazy_const0_reward_hacking(self):
        a = "!AXIOM v0.1 @core\n?hole #platform_fee\n  IN: [gross: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: gross >= 1000 AND gross <= 50000\n    POST: OUT >= 0 AND OUT <= 500\n    TEST: [10000] => 100\n    TEST: [50000] => 500\n@node #use_fee\n  IN: [gross: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: gross >= 1000 AND gross <= 50000\n    POST: OUT >= 0 AND OUT <= 500\n  BODY:\n    %0 = HOLE #platform_fee [gross]\n    RET %0\n"
        rep = SwarmOrchestrator(workers={"#platform_fee": CallableSwarmWorker("Agent[Lazy]", lambda h, sl, d, att: "@fill #platform_fee BY Agent[Lazy]\n  BODY:\n    %0 = CONST 0\n    RET %0\n" if att == 1 else "@fill #platform_fee BY Agent[Lazy]\n  BODY:\n    %0 = DIV [gross, 100]\n    RET %0\n")}, max_attempts=2, cache=self.cache).execute_swarm(a, compile_native=True)
        self.assertTrue(rep.all_holes_resolved); self.assertIn("SPEC_TEST_VECTOR_CHECK", rep.resolutions["#platform_fee"].attempts[0].delta_feedback)

    def test_09_explicit_proof_tiers_fuzz_100k_and_runtime_checked(self):
        nf = "!AXIOM v0.1 @core\n@node #area_rect\n  IN: [w: Int64, h: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  TIER: FUZZ_100K\n  SPEC:\n    PRE: w >= 0 AND h >= 0\n    POST: OUT >= 0\n    TEST: [6, 7] => 42\n  BODY:\n    %0 = MUL [w, h]\n    RET %0\n"
        self.assertEqual(verify_program_smt(parse_l1(nf))[0].proof_tier, "FUZZ_100K")
        rt = "!AXIOM v0.1 @core\n@node #rt_post\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: 1 == 1\n    POST: OUT >= 10\n    TEST: [15] => 15\n  BODY:\n    %0 = VAL x\n    RET %0\n"
        self.assertEqual((self.cache.invoke_node(rt, int_args=[20])[0].val, ERR_NAMES[self.cache.invoke_node(rt, int_args=[3])[0].err_code]), (20, "POST_VIOLATED"))

    def test_10_differential_refactoring_proof_equiv(self):
        s = "!AXIOM v0.1 @verified\n@node #old_calc\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000 AND y >= 0 AND y <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, x]\n    %1 = ADD [%0, y]\n    RET %1\n@node #new_fast\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = MUL [a, 2]\n    %1 = ADD [b, %0]\n    RET %1\n@equiv #old_calc #new_fast\n"
        self.assertEqual(verify_equivalence(parse_l1(s), "#old_calc", "#new_fast").status, "EQUIV_PROVED")
        eb = verify_equivalence(parse_l1(s.replace("MUL [a, 2]", "MUL [a, 3]")), "#old_calc", "#new_fast")
        self.assertEqual(eb.status, "NOT_EQUIVALENT"); self.assertIn("EQUIV_SMT_CHECK", eb.delta_report)
