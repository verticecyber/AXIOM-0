"""Phase 20 round 4: one regression test per round-3 re-audit bypass.

External verdict (2026-12-13, local validation from the public clone):
REJECTED round 3 -- 3 structural bypasses with 0 analyzer errors, plus
the scoped-GBNF policy ressalva and the max_declassify_width default.

Structural fixes under test:
  1. GATE declassification width is proved by Z3 per declassified name
     (scalar val and every tainted Record field), all operators
     (<, <=, >, >=), literal and symbolic bounds alike. No regex-only
     literal check, no max_width=None path for records.
  2. MAP/PAR_MAP/FILTER/FOLD JOIN origin/conf_floor/type of the callee
     summary with consumed taint; consumed External data never erases
     Origin:Model or its confidence floor.
  3. _tool_scoped_gbnf forwards the operator policy, and scoped grammar
     generation fails closed without one for @cap/GATE programs.
  4. Default max_declassify_width tightened 1e9 -> 1_000_000.
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.gbnf_gen import generate_scoped_gbnf
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.policy import policy_from_dict
from axiomc.static_analyzer import analyze_program_static
from tests.operator_fixture import operator_policy


def errs(src, policy=None):
    return analyze_program_static(parse_l1(src), policy=policy or operator_policy())


REC = """!AXIOM v0.1 @core
@type #Req
  BASE: Record[amount: Int64<Origin:External>, fee: Int64<Origin:External>]
@cap #Vault
  ALLOW: [Pay]
  DENY: []
@node #pay_rec
  IN: [r: #Req, a: Int64, b: Int64, v: @cap#Vault]
  OUT: Int64
  CAPS: [#Vault]
  BUDGET: [Latency<=2ms, Calls<=1]
  SPEC:
    PRE: {pre}
    POST: OUT == OUT
  BODY:
    %0 = GATE r REQUIRE ({pred}) ELSE RET Rejected(0)
    %1 = PROJECT [%0, amount]
    %2 = CALL v.Pay [%1]
    RET %2
"""


def rec(pred, pre="1 == 1"):
    return REC.format(pred=pred, pre=pre)


HO = """!AXIOM v0.1 @stochastic
@infer #m
  IN: [x: Int64]
  OUT: Int64<Origin:Model, Conf>=0.99>
  MODEL: Capability[Risk] & Latency<=25ms
  BUDGET: [Latency<=25ms, Tokens<=128]
  PROMPT: "p"
  VERIFY: OUT >= 0 AND OUT <= 100
  FALLBACK: Return(Err.HighRisk)
@node #score
  IN: [x: Int64]
  OUT: Int64<Origin:Model, Conf>=0.99>
  CAPS: []
  BUDGET: [Latency<=30ms, Calls<=0]
  SPEC:
    PRE: 1 == 1
    POST: OUT == OUT
  BODY:
    %0 = INFER #m [x]
    %1 = ADD [%0, x]
    RET %1
@node #acc
  IN: [acc: Int64, x: Int64]
  OUT: Int64<Origin:Model, Conf>=0.99>
  CAPS: []
  BUDGET: [Latency<=30ms, Calls<=0]
  SPEC:
    PRE: 1 == 1
    POST: OUT == OUT
  BODY:
    %0 = INFER #m [x]
    %1 = ADD [%0, acc]
    RET %1
@node #main
  IN: [xs: Slice<Origin:External>]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=50ms, Calls<=0]
  SPEC:
    PRE: 1 == 1
    POST: OUT == OUT
  BODY:
    %0 = {op}
    %1 = GATE %0 REQUIRE ({gate}) ELSE RET Rejected(0)
    RET %1
"""


def ho(op_line, gate="val >= 0 AND val <= 100"):
    return HO.format(op=op_line, gate=gate)


class TestPhase20Round4(unittest.TestCase):
    # Bypass 1/2: Record GATE width ------------------------------------
    def test_record_gate_strict_ops_wide_interval_rejected(self):
        # Verbatim bypass 1 shape (fee also bounded so only width fails).
        src = rec("amount > -9999999999999999 AND amount < 9999999999999999"
                  " AND fee >= 0 AND fee <= 10")
        self.assertTrue(any("max_declassify_width" in e for e in errs(src)))

    def test_record_gate_symbolic_bounds_rejected(self):
        # Verbatim bypass 2 shape.
        src = rec("amount >= a AND amount <= b AND fee >= 0 AND fee <= 10")
        self.assertTrue(any("max_declassify_width" in e for e in errs(src)))

    def test_record_gate_symbolic_partial_bound_rejected(self):
        src = rec("amount >= a AND amount <= 100 AND fee >= 0 AND fee <= 10")
        self.assertTrue(errs(src))
        src2 = rec("amount >= 0 AND amount <= b AND fee >= 0 AND fee <= 10")
        self.assertTrue(errs(src2))

    def test_record_gate_symbolic_proved_under_pre_accepted(self):
        src = rec("amount >= a AND amount <= b AND fee >= 0 AND fee <= 10",
                  pre="a >= 0 AND b <= 100 AND a <= b")
        self.assertEqual(errs(src), [])

    def test_record_gate_unbounded_tainted_field_rejected(self):
        # Bounding only amount must not declassify fee.
        src = rec("amount >= 0 AND amount <= 100")
        self.assertTrue(any("fee" in e for e in errs(src)))

    def test_record_gate_retained_str_field_stays_tainted(self):
        # Non-numeric External field: numeric bound declassifies amount,
        # vendor keeps its taint through PROJECT into the effectful CALL.
        src = """!AXIOM v0.1 @core
@type #Req
  BASE: Record[amount: Int64<Origin:External>, vendor: Str<Origin:External>]
@cap #Vault
  ALLOW: [Pay]
  DENY: []
@node #pay_rec
  IN: [r: #Req, v: @cap#Vault]
  OUT: Int64
  CAPS: [#Vault]
  BUDGET: [Latency<=2ms, Calls<=1]
  SPEC:
    PRE: 1 == 1
    POST: OUT == OUT
  BODY:
    %0 = GATE r REQUIRE (amount >= 0 AND amount <= 100) ELSE RET Rejected(0)
    %1 = PROJECT [%0, vendor]
    %2 = CALL v.Pay [%1]
    RET %2
"""
        self.assertTrue(errs(src))
        ok = src.replace("PROJECT [%0, vendor]", "PROJECT [%0, amount]")
        self.assertEqual(errs(ok), [])

    def test_record_gate_narrow_all_fields_accepted(self):
        src = rec("amount > 0 AND amount < 100 AND fee >= 0 AND fee <= 10")
        self.assertEqual(errs(src), [])

    def test_record_gate_reversed_bounds_width_checked(self):
        src = rec("0 <= amount AND 9999999999 >= amount AND fee >= 0 AND fee <= 10")
        self.assertTrue(errs(src))
        ok = rec("0 <= amount AND 100 >= amount AND fee >= 0 AND fee <= 10")
        self.assertEqual(errs(ok), [])

    def test_default_max_declassify_width_is_one_million(self):
        self.assertEqual(operator_policy().max_declassify_width, 1_000_000)
        # Boundary: width exactly 1_000_000 accepted, 1_000_001 rejected,
        # scalar and record alike, under the unconfigured default.
        self.assertEqual(errs(rec("amount >= 0 AND amount <= 1000000"
                                  " AND fee >= 0 AND fee <= 10")), [])
        self.assertTrue(errs(rec("amount >= 0 AND amount <= 1000001"
                                 " AND fee >= 0 AND fee <= 10")))
        # Operator may still widen explicitly in policy.
        pol = policy_from_dict(
            {"version": 1, "caps": {"#Vault": {"allow": ["Pay"]}},
             "gate": {"min_confidence_bps": 9500,
                      "max_declassify_width": 2_000_000}},
            allow_unsigned_policy=True)
        self.assertEqual(errs(rec("amount >= 0 AND amount <= 2000000"
                                  " AND fee >= 0 AND fee <= 10"), policy=pol), [])

    # Bypass 3: higher-order metadata join ------------------------------
    def test_ho_map_preserves_model_origin_and_conf(self):
        for op in ("MAP [#score, xs]", "PAR_MAP [#score, xs]",
                   "FILTER [#score, xs]"):
            with self.subTest(op=op):
                self.assertTrue(any("Conf" in e for e in errs(ho(op))))
                # Positive control: Conf at the callee floor passes.
                self.assertEqual(
                    errs(ho(op, gate="Conf>=0.99 AND val >= 0 AND val <= 100")), [])
                # Below the floor still rejected (floor not laundered).
                self.assertTrue(errs(
                    ho(op, gate="Conf>=0.50 AND val >= 0 AND val <= 100")))

    def test_ho_fold_preserves_model_origin_and_conf(self):
        self.assertTrue(any("Conf" in e for e in errs(ho("FOLD [xs, 0, #acc]"))))
        self.assertEqual(
            errs(ho("FOLD [xs, 0, #acc]",
                    gate="Conf>=0.99 AND val >= 0 AND val <= 100")), [])

    def test_ho_clean_input_model_callee_still_gated(self):
        # No consumed taint at all: callee Model origin alone governs.
        src = ho("MAP [#score, xs]").replace("Slice<Origin:External>", "Slice")
        self.assertTrue(any("Conf" in e for e in errs(src)))

    # Scoped GBNF policy -------------------------------------------------
    def test_scoped_gbnf_requires_operator_policy(self):
        src = rec("amount >= 0 AND amount <= 100 AND fee >= 0 AND fee <= 10")
        with self.assertRaises(ValueError):
            generate_scoped_gbnf(parse_l1(src), target_name="#pay_rec")
        gbnf = generate_scoped_gbnf(parse_l1(src), target_name="#pay_rec",
                                    policy=operator_policy())
        self.assertIn("v.Pay", gbnf)

    def test_mcp_scoped_gbnf_forwards_operator_policy(self):
        src = rec("amount >= 0 AND amount <= 100 AND fee >= 0 AND fee <= 10")
        no_policy = AxiomMCPServer()
        res = no_policy._tool_scoped_gbnf({"source": src, "target": "#pay_rec"})
        self.assertEqual(res.get("status"), "REJECTED")
        self.assertEqual(res.get("stage"), "POLICY_REQUIRED")
        with_policy = AxiomMCPServer(policy=operator_policy())
        res2 = with_policy._tool_scoped_gbnf({"source": src, "target": "#pay_rec"})
        self.assertIn("gbnf", res2)


if __name__ == "__main__":
    unittest.main()
