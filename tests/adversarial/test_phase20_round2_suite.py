"""Phase 20 round 2: one regression test per Carbon re-audit PoC."""
import base64, io, contextlib, os, shutil, sys, tempfile, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.cli import check_source
from axiomc.gbnf_gen import validate_line_against_scoped_gbnf
from axiomc.infer_bridge import AxiomInferRuntime, DeterministicMockBackend
from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.policy import PolicyError, _canonical_bytes, policy_from_dict
from axiomc.static_analyzer import analyze_program_static

CAP = "@cap #V\n  ALLOW: [Pay]\n  DENY: []\n"
INFER99 = """@infer #risk
  IN: [note: Str<Origin:External>]
  OUT: Int64<Origin:Model, Conf>=0.99>
  MODEL: Capability[Risk] & Latency<=25ms
  BUDGET: [Latency<=25ms, Tokens<=128]
  PROMPT: "score"
  VERIFY: OUT >= 0 AND OUT <= 100
  FALLBACK: Return(Err.HighRisk)
"""
POL = lambda: policy_from_dict({"version": 1, "caps": {"#V": {"allow": ["Pay"]}},
                                "gate": {"min_confidence_bps": 9500,
                                         "required_bounds": ["val >= 0", "val <= 100"]}},
                               allow_unsigned_policy=True)


def errs(src, **kw):
    # r3 fixture migration: operator policy supplied explicitly; the
    # analyzer itself has no permissive default.
    if "policy" not in kw:
        from tests.operator_fixture import operator_policy
        kw["policy"] = operator_policy()
    return analyze_program_static(parse_l1(src), **kw)


def gate_src(pred, pre="1 == 1"):
    return ("!AXIOM v0.1 @core\n" + CAP +
            "@node #g\n  IN: [u: Int64<Origin:External>, x: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
            f"  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: {pre}\n    POST: OUT == OUT\n  BODY:\n"
            f"    %0 = GATE u REQUIRE ({pred}) ELSE RET Rejected(0)\n    %1 = CALL v.Pay [%0]\n    RET %1\n")


class TestPhase20Round2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p20r2_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_p0_08_disguised_tautologies_rejected(self):
        for pred, pre in [("x == 0 AND val == val", "x == 0"),
                          ("x >= 0 AND val >= -9223372036854775808", "x >= 0"),
                          ("val != 123456789", "1 == 1"),
                          ("val >= 0 AND 1 == 1", "1 == 1")]:
            self.assertTrue(errs(gate_src(pred, pre)), pred)
        conf = ("!AXIOM v0.1 @stochastic\n" + CAP + INFER99.replace("0.99", "0.95") +
                "@node #g\n  IN: [note: Str<Origin:External>, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
                "  BUDGET: [Latency<=40ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
                "    %0 = INFER #risk [note]\n"
                "    %1 = GATE %0 REQUIRE (Conf>=0.95 AND val >= 0 AND val <= 100 AND 1 == 1) ELSE RET Rejected(0)\n"
                "    %2 = CALL v.Pay [%1]\n    RET %2\n")
        self.assertTrue(errs(conf))

    def test_p0_08_gate_var_aliasing_against_policy_bounds(self):
        # GATE written over u must satisfy required_bounds written over val.
        self.assertEqual(errs(gate_src("u >= 0 AND u <= 100"), policy=POL()), [])

    def test_p0_08b_conf_floor_propagates_through_derived_ops(self):
        src = ("!AXIOM v0.1 @stochastic\n" + CAP + INFER99 +
               "@node #g\n  IN: [note: Str<Origin:External>, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=40ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
               "    %0 = INFER #risk [note]\n    %1 = ADD [%0, 0]\n"
               "    %2 = GATE %1 REQUIRE (Conf>=CONF AND val >= 0 AND val <= 100) ELSE RET Rejected(0)\n"
               "    %3 = CALL v.Pay [%2]\n    RET %3\n")
        self.assertTrue(errs(src.replace("CONF", "0.95")))
        self.assertEqual(errs(src.replace("CONF", "0.99")), [])

    def test_p0_09_implicit_flow_interprocedural_summary(self):
        src = ("!AXIOM v0.1 @async\n" + CAP +
               "@node #leak\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
               "  BUDGET: [Latency<=2ms, Persist<=64B]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n"
               "    %0 = PERSIST_LOAD [0]\n    %1 = GUARD (%0 > 0) ELSE RET 0\n    %2 = CONST 1\n    RET %2\n"
               "@node #main\n  IN: [x: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=5ms, Calls<=1, Persist<=64B]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT == OUT\n  BODY:\n"
               "    %0 = CALL #leak [x]\n    %1 = CALL v.Pay [%0]\n    RET %1\n")
        self.assertTrue(any("EPISTEMIC_TAINT_CHECK" in e for e in errs(src)))

    def test_p0_10_11_gbnf_persist_and_alias_taint(self):
        src = ("!AXIOM v0.1 @async\n@type #Amt\n  BASE: Int64<Origin:External>\n" + CAP +
               "@node #m\n  IN: [a: #Amt, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=2ms, Calls<=1, Persist<=64B]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
               "    %0 = PERSIST_LOAD [0]\n    RET %0\n")
        prog = parse_l1(src)
        ok, _ = validate_line_against_scoped_gbnf(prog, "%1 = CALL v.Pay [%0]", "#m", ["%0"])
        self.assertFalse(ok)
        ok2, _ = validate_line_against_scoped_gbnf(prog, "%1 = CALL v.Pay [a]", "#m", ["%0"])
        self.assertFalse(ok2)

    def test_p0_11_unclosed_origin_is_syntax_error(self):
        src = ("!AXIOM v0.1 @core\n" + CAP +
               "@node #m\n  IN: [u: Int64<Origin:External, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=1ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
               "    %0 = CALL v.Pay [u]\n    RET %0\n")
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1(src)

    def test_p0_12_policy_mandatory_and_allow_deny_overlap(self):
        src = ("!AXIOM v0.1 @core\n@cap #R\n  ALLOW: [DeleteEverything]\n  DENY: []\n"
               "@node #m\n  IN: [x: Int64, r: @cap#R]\n  OUT: Int64\n  CAPS: [#R]\n"
               "  BUDGET: [Latency<=1ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n    POST: OUT == OUT\n  BODY:\n"
               "    %0 = CALL r.DeleteEverything [x]\n    RET %0\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_source(src), 1)  # no policy: fail-closed
        overlap = ("!AXIOM v0.1 @core\n@cap #V\n  ALLOW: [Transfer]\n  DENY: [Transfer]\n"
                   "@node #m\n  IN: [x: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
                   "  BUDGET: [Latency<=1ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
                   "    %0 = CONST 1\n    RET %0\n")
        self.assertTrue(any("both ALLOW and DENY" in e for e in errs(overlap)))

    def test_p0_12_self_signed_and_stripped_policy_rejected(self):
        body = {"version": 1, "caps": {"#V": {"allow": ["Pay"]}}}
        with self.assertRaises(PolicyError):  # unsigned / stripped
            policy_from_dict(body)
        try:
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        except Exception:
            self.skipTest("cryptography unavailable in this environment")
        evil = Ed25519PrivateKey.generate()
        evil_pub = base64.b64encode(evil.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        sig = base64.b64encode(evil.sign(_canonical_bytes(body))).decode()
        signed = {**body, "signature": sig, "architect_public_key": evil_pub}
        with self.assertRaises(PolicyError):  # no trusted keys
            policy_from_dict(signed)
        with self.assertRaises(PolicyError):  # embedded key not trusted
            policy_from_dict(signed, trusted_pubkeys=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="])
        ok = policy_from_dict(signed, trusted_pubkeys=[evil_pub])
        self.assertTrue(ok.signed)

    def test_p1_11_no_handler_denies_by_default(self):
        src = ("!AXIOM v0.1 @core\n" + CAP +
               "@node #m\n  IN: [x: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT == OUT\n  BODY:\n"
               "    %0 = CALL v.Pay [x]\n    RET %0\n")
        cache = AxiomMerkleCache(cache_dir=self.tmp)
        res, _, _, _ = cache.invoke_node(src, int_args=[42], policy=POL())
        self.assertEqual((res.tag, res.err_code), (1, 1007))
        with self.assertRaises(ValueError):  # build_verified without policy
            AxiomMerkleCache(cache_dir=self.tmp).build_verified(src)

    def test_p1_12_mock_backend_opt_in_only(self):
        prog = parse_l1("!AXIOM v0.1 @stochastic\n" + INFER99 +
                        "@node #m\n  IN: [note: Str<Origin:External>]\n  OUT: Int64<Origin:Model, Conf>=0.99>\n"
                        "  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
                        "    %0 = INFER #risk [note]\n    RET %0\n")
        rt = AxiomInferRuntime(prog.infers)
        self.assertIsNone(rt.backend)
        self.assertFalse(rt.is_mock)
        rt2 = AxiomInferRuntime(prog.infers, allow_mock=True)
        self.assertIsInstance(rt2.backend, DeterministicMockBackend)
        self.assertTrue(rt2.is_mock)

    def test_p1_15_slice_and_bytes_view_size_taint(self):
        for op in ('SLICE ["hello", 0, u]', 'SLICE ["hello", u, 3]', 'BYTES_VIEW ["hello", 0, u]'):
            src = ("!AXIOM v0.1 @core\n@node #m\n  IN: [u: Int64<Origin:External>]\n  OUT: Int64\n  CAPS: []\n"
                   "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: u >= 0 AND u <= 5\n    POST: OUT >= 0\n  BODY:\n"
                   f"    %0 = {op}\n    %1 = CONST 1\n    RET %1\n")
            self.assertTrue(any("PC_TAINT_CHECK" in e for e in errs(src)), op)

    def test_adr_abstention_cannot_evade_post_or_cap(self):
        scalar = ("!AXIOM v0.1 @core\n@node #m\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
                  "  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: 1 == 1\n    POST: OUT >= 999999\n  BODY:\n"
                  "    %0 = CONST 0\n    RET Escalated(0)\n")
        self.assertTrue(any("ABSTENTION_CHECK" in e for e in errs(scalar)))
        union = ("!AXIOM v0.1 @core\n@type #Outcome\n  BASE: Union[Ok: Int64, Uncertain: Int64]\n" + CAP +
                 "@node #decide\n  IN: [x: Int64]\n  OUT: #Outcome\n  CAPS: []\n"
                 "  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
                 "    %0 = CONSTRUCT #Outcome.Uncertain(x)\n    RET %0\n"
                 "@node #main\n  IN: [x: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
                 "  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
                 "    %0 = CALL #decide [x]\n    %1 = CALL v.Pay [%0]\n    RET %1\n")
        self.assertTrue(any("ABSTENTION_CHECK" in e for e in errs(union)))


if __name__ == "__main__":
    unittest.main()
