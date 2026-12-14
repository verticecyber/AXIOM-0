"""Phase 2 Core Compiler & SMT Verifier Suite (7 tests)."""
import unittest
from tests.operator_fixture import operator_policy
from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, emit_l1, encode_l0_v3_binary, encode_l0_v3_binary
from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
from axiomc.smt_verifier import verify_node_smt
from axiomc.static_analyzer import analyze_program_static

VALID_PROGRAM = """!AXIOM v0.1 @stochastic
@type #MoneyBRL
  BASE: Int64
  RULE: self >= 0
@cap #Ledger
  ALLOW: [CommitPayout, ReadTier]
  DENY: [NetworkExternal, DeleteLedger]
@infer #fraud_slm
  IN: [note: Str<Origin:External>]
  OUT: Int64<Origin:Model, Conf>=0.95>
  MODEL: Capability[FraudScore] & Latency<=25ms
  BUDGET: [Latency<=25ms, Tokens<=128]
  PROMPT: "Score fraud risk 0..100 strictly from note"
  VERIFY: OUT >= 0 AND OUT <= 100
  FALLBACK: Return(Err.HighRisk)
?hole #audit_hook
  IN: [payout: Int64]
  OUT: Bool
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: payout >= 0
    POST: OUT == 1
@node #settle_tx
  IN: [amount: Int64, fee: Int64, discount: Int64, note: Str<Origin:External>, ledger: @cap#Ledger]
  OUT: Union[Approved: Int64, Rejected: Enum[Limit, Risk]]
  CAPS: [#Ledger]
  BUDGET: [Latency<=40ms, Calls<=2, Mem<=64KB]
  SPEC:
    PRE: amount > 0 AND amount <= 1000000 AND fee >= 0 AND fee <= 1000000 AND discount >= 0 AND discount <= 1000000
    POST: (OUT is Approved(v)) => (v >= 0 AND v <= 20000)
  BODY:
    %0 = GUARD (amount > 0 AND amount <= 20000) ELSE RET Rejected.Limit
    %1 = INFER #fraud_slm [note]
    %2 = GATE %1 REQUIRE (Conf>=0.95 AND val >= 0 AND val <= 100) ELSE RET Rejected.Risk
    %3 = VAL max(0, amount - fee - discount)
    %4 = CALL ledger.CommitPayout [%3]
    RET Approved(%3)
@fill #audit_hook BY Agent[SLM-7B]
  BODY:
    %0 = CONST 1
    RET %0
"""

class TestAxiomPhase2(unittest.TestCase):
    def test_01_ll1_parser_valid_and_invalid(self):
        prog = parse_l1(VALID_PROGRAM)
        self.assertEqual((prog.version, prog.profile, len(prog.nodes), len(prog.infers), len(prog.holes), len(prog.fills)), ("v0.1", "@stochastic", 1, 1, 1, 1))
        with self.assertRaises(SyntaxErrorAxiom): parse_l1(VALID_PROGRAM.replace("CONST 1", "GOTO 99"))
    def test_02_trilayer_isomorphic_roundtrip_and_l2(self):
        prog = parse_l1(VALID_PROGRAM)
        self.assertEqual(emit_l1(prog), emit_l1(decode_l0_binary(encode_l0_v3_binary(prog))))
        b_v2 = encode_l0_v3_binary(prog)
        self.assertEqual(compute_node_merkle_hash(prog.nodes[0]), compute_node_merkle_hash(decode_l0_binary(b_v2).nodes[0]))
    def test_03_alpha_equivalence_merkle_hash(self):
        pa = parse_l1(VALID_PROGRAM)
        pb = parse_l1(VALID_PROGRAM.replace("#settle_tx", "#other_tx").replace("amount", "valor_brl").replace("discount", "cupom").replace("%3", "%9"))
        self.assertEqual(compute_node_merkle_hash(pa.nodes[0]), compute_node_merkle_hash(pb.nodes[0]))
    def test_04_smt_proves_valid_settlement_over_Z(self):
        self.assertEqual(verify_node_smt(parse_l1(VALID_PROGRAM).nodes[0]).status, "PROVED")
    def test_05_smt_catches_negative_payout_bug_and_emits_witness(self):
        res = verify_node_smt(parse_l1(VALID_PROGRAM.replace("max(0, amount - fee - discount)", "amount - fee - discount")).nodes[0])
        self.assertEqual(res.status, "REJECTED"); self.assertIn("!AXIOM-DELTA", res.delta_report); self.assertIn("REPAIR_HOLE:", res.delta_report)
    def test_06_smt_total_div_safety_check(self):
        u = "!AXIOM v0.1 @verified\n@node #avg\n  IN: [total: Int64, count: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: total >= 0 AND count >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = DIV [total, count]\n    RET %0\n"
        self.assertEqual(verify_node_smt(parse_l1(u).nodes[0]).status, "REJECTED")
        s = u.replace("    %0 = DIV [total, count]", "    %0 = GUARD (count > 0) ELSE RET 0\n    %1 = DIV [total, count]").replace("RET %0", "RET %1")
        self.assertEqual(verify_node_smt(parse_l1(s).nodes[0]).status, "PROVED")
    def test_07_static_capability_budget_and_epistemic_guards(self):
        self.assertEqual(analyze_program_static(parse_l1(VALID_PROGRAM), policy=operator_policy()), [])
        self.assertTrue(any("CAPABILITY_CHECK" in e for e in analyze_program_static(parse_l1(VALID_PROGRAM.replace("ledger.CommitPayout", "ledger.NetworkExternal")), policy=operator_policy())))
        self.assertTrue(any("EPISTEMIC_TAINT_CHECK" in e for e in analyze_program_static(parse_l1(VALID_PROGRAM.replace("ledger.CommitPayout [%3]", "ledger.CommitPayout [%1]")), policy=operator_policy())))
        self.assertTrue(any("BUDGET_ENVELOPE_CHECK" in e for e in analyze_program_static(parse_l1(VALID_PROGRAM.replace("Latency<=40ms, Calls<=2", "Latency<=10ms, Calls<=2")), policy=operator_policy())))
