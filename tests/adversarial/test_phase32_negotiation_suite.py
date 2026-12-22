"""Phase 32 (AX-NEGOTIATE): typed negotiation state machine over the
authenticated channel, zero-trust CHALLENGE_SPEC re-verification in the
architect's own Z3 (anti-bluff quota), counter-budget fills proven
PRE=>POST, structured escalation, signed accept-policy revisions
recorded in the journal, and the deterministic negotiation benchmark.
"""
import base64
import hashlib
import os
import socket
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from axiomc.journal import canonical_json, verify_journal
from axiomc.lexer_parser import parse_l1
from axiomc.negotiation import (
    InvalidChallengeProof, NegotiationError, NegotiationSession,
    encode_negotiation_frame, verify_frame,
)
from axiomc.net_swarm import recv_axiom_msg
from axiomc.trust_store import TrustRoot, TrustStore

ARCH = "did:ax:architect"
WORKER = "did:ax:worker"

CONTRA = """!AXIOM v0.1 @core
?hole #target
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0
    POST: OUT >= 10
    POST: OUT <= 5
"""

OVERFLOW = """!AXIOM v0.1 @core
?hole #target
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 10000000000
    POST: OUT == x * x
"""

LOOPBUDGET = """!AXIOM v0.1 @core
?hole #target
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Steps<=2]
  SPEC:
    PRE: x >= 0
    POST: OUT >= 0
    DECREASES: x
"""

GOOD = """!AXIOM v0.1 @core
?hole #target
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Steps<=4]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 0
"""

FILL_GOOD = """!AXIOM v0.1 @core
@fill #target BY Worker[test]
  BODY:
    %result = ADD [x, 1]
    RET %result
"""

FILL_BAD = """!AXIOM v0.1 @core
@fill #target BY Worker[test]
  BODY:
    %result = SUB [x, 5000]
    RET %result
"""


class TestPhase32Negotiation(unittest.TestCase):
    def setUp(self):
        self.arch_key = Ed25519PrivateKey.generate()
        self.worker_key = Ed25519PrivateKey.generate()
        self.store = TrustStore(roots={
            ARCH: TrustRoot(ARCH, base64.b64encode(
                self.arch_key.public_key().public_bytes_raw()).decode(), roles=["architect"]),
            WORKER: TrustRoot(WORKER, base64.b64encode(
                self.worker_key.public_key().public_bytes_raw()).decode(), roles=["worker"]),
        })

    def _session(self, src):
        return NegotiationSession(parse_l1(src), "#target", ARCH, WORKER,
                                  trust_store=self.store, authenticated_channel=True)

    def test_requires_authenticated_channel(self):
        with self.assertRaises(NegotiationError):
            NegotiationSession(parse_l1(GOOD), "#target", ARCH, WORKER,
                               trust_store=self.store, authenticated_channel=False)

    def test_propose_and_frame_wire_roundtrip(self):
        s = self._session(GOOD)
        frame = s.propose_spec(self.arch_key)
        self.assertEqual(s.state, "PROPOSED")
        self.assertTrue(verify_frame(frame, self.store))
        wire = encode_negotiation_frame(frame)
        a, b = socket.socketpair()
        try:
            a.sendall(wire)
            mtype, _sid, payload = recv_axiom_msg(b)
        finally:
            a.close(); b.close()
        self.assertEqual(mtype, 0x30)
        self.assertEqual(payload["kind"], "MSG_PROPOSE_SPEC")
        self.assertTrue(verify_frame(payload, self.store))

    def test_challenge_contradiction_accepted_and_journalised(self):
        s = self._session(CONTRA)
        s.propose_spec(self.arch_key)
        frame = s.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION", witness={"x": 1})
        self.assertEqual(s.state, "CHALLENGED")
        self.assertTrue(verify_frame(frame, self.store))
        s.accept_policy(self.arch_key, "accept", revised_post=["OUT >= 0"])
        self.assertEqual(s.state, "PROPOSED")
        self.assertEqual(s._hole().spec.post, ["OUT >= 0"])
        journal = s.export_journal(signing_key=self.arch_key)
        self.assertTrue(verify_journal(journal, trusted={
            ARCH: base64.b64encode(self.arch_key.public_key().public_bytes_raw()).decode()}))
        self.assertEqual(journal["rejected_attempts"][0]["delta_stage"], "PRE_POST_CONTRADICTION")

    def test_invalid_challenge_costs_quota_and_blocks(self):
        s = self._session(GOOD)
        s.propose_spec(self.arch_key)
        for _ in range(3):
            with self.assertRaises(InvalidChallengeProof) as cm:
                s.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION", witness={"x": 1})
            self.assertEqual(cm.exception.code, "ERR_INVALID_CHALLENGE_PROOF")
        self.assertEqual(s.state, "BLOCKED")
        self.assertEqual(s.strikes, 3)

    def test_overflow_challenge_requires_out_of_range_bound(self):
        s = self._session(OVERFLOW)
        s.propose_spec(self.arch_key)
        s.challenge_spec(self.worker_key, "WITNESS_OVERFLOW_REQUIRED",
                         witness={"x": 3037000500})
        self.assertEqual(s.state, "CHALLENGED")
        s2 = self._session(GOOD)
        s2.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s2.challenge_spec(self.worker_key, "WITNESS_OVERFLOW_REQUIRED", witness={"x": 1})

    def test_budget_lower_bound_challenge(self):
        s = self._session(LOOPBUDGET)
        s.propose_spec(self.arch_key)
        s.challenge_spec(self.worker_key, "BUDGET_LOWER_BOUND_UNSAT",
                         witness={"x": 10}, required_steps=10)
        self.assertEqual(s.state, "CHALLENGED")
        s.accept_policy(self.arch_key, "accept", budget_override={"Steps": "16"})
        self.assertEqual(s._hole().budget["Steps"], "16")
        # Claimed lower bound that does not recompute is bluff: rejected.
        s2 = self._session(LOOPBUDGET)
        s2.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s2.challenge_spec(self.worker_key, "BUDGET_LOWER_BOUND_UNSAT",
                              witness={"x": 10}, required_steps=3)

    def test_counter_budget_requires_proved_fill(self):
        s = self._session(GOOD)
        s.propose_spec(self.arch_key)
        frame = s.counter_budget(self.worker_key, FILL_GOOD, {"Steps": "64"},
                                 telemetry={"min_steps": 1})
        self.assertEqual(s.state, "COUNTERED")
        self.assertTrue(verify_frame(frame, self.store))
        s.accept_policy(self.arch_key, "accept", budget_override={"Steps": "64"})
        self.assertEqual(s.state, "ACCEPTED_COUNTER")
        s2 = self._session(GOOD)
        s2.propose_spec(self.arch_key)
        with self.assertRaises(NegotiationError):
            s2.counter_budget(self.worker_key, FILL_BAD, {"Steps": "64"})

    def test_escalate_and_answer(self):
        s = self._session(GOOD)
        s.propose_spec(self.arch_key)
        s.escalate_uncertain(self.worker_key, {"question": "parity?"},
                              ["even", "odd"], "parity unspecified")
        self.assertEqual(s.state, "ESCALATED")
        s.answer_escalation(self.arch_key, "OUT must be even")
        self.assertEqual(s.state, "PROPOSED")

    def test_wrong_actor_signature_rejected(self):
        s = self._session(GOOD)
        with self.assertRaises(NegotiationError):
            s.propose_spec(self.worker_key)  # worker key under architect DID
        s.propose_spec(self.arch_key)
        with self.assertRaises(NegotiationError):
            s.challenge_spec(self.arch_key, "PRE_POST_CONTRADICTION", witness={"x": 1})

    def test_reject_closes_session(self):
        s = self._session(GOOD)
        s.propose_spec(self.arch_key)
        s.accept_policy(self.arch_key, "reject")
        self.assertEqual(s.state, "CLOSED_REJECTED")
        with self.assertRaises(Exception):
            s.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION", witness={"x": 1})

    def test_smt2_bluff_artifacts_rejected_with_strike(self):
        # BF32-PEER-01: a worker .smt2 artifact is never trusted; the
        # architect always re-executes the spec-derived obligation.
        for bluff in ("(assert false)\n(check-sat)\n",
                      "(declare-const q Int)\n(assert (> q 5))\n(assert (< q 3))\n(check-sat)\n"):
            s = self._session(GOOD)
            s.propose_spec(self.arch_key)
            with self.assertRaises(InvalidChallengeProof):
                s.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION",
                                 witness={"x": 1}, smt2=bluff)
            self.assertEqual(s.strikes, 1)
            self.assertEqual(s.state, "PROPOSED")

    def test_budget_lower_bound_subtrahend_recomputed(self):
        # BF32-PEER-02: DECREASES x - y needs witness[x] - witness[y].
        src = LOOPBUDGET.replace("DECREASES: x", "DECREASES: x - y").replace(
            "IN: [x: Int64]", "IN: [x: Int64, y: Int64]").replace(
            "PRE: x >= 0", "PRE: x >= 0 AND y >= 0 AND y <= x")
        s = self._session(src)
        s.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s.challenge_spec(self.worker_key, "BUDGET_LOWER_BOUND_UNSAT",
                             witness={"x": 10, "y": 9}, required_steps=10)
        self.assertEqual(s.strikes, 1)
        s2 = self._session(src)
        s2.propose_spec(self.arch_key)
        s2.challenge_spec(self.worker_key, "BUDGET_LOWER_BOUND_UNSAT",
                          witness={"x": 10, "y": 0}, required_steps=10)
        self.assertEqual(s2.state, "CHALLENGED")

    def test_unknown_challenge_kind_consumes_quota(self):
        s = self._session(GOOD)
        s.propose_spec(self.arch_key)
        for _ in range(3):
            with self.assertRaises(InvalidChallengeProof):
                s.challenge_spec(self.worker_key, "BOGUS_KIND", witness={"x": 1})
        self.assertEqual(s.strikes, 3)
        self.assertEqual(s.state, "BLOCKED")

    def test_smt2_garbage_never_persisted_in_accepted_record(self):
        # Complement hygiene: a worker .smt2 artifact is never trusted
        # and never persisted into the accepted record/journal.
        s = self._session(CONTRA)
        s.propose_spec(self.arch_key)
        frame = s.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION",
                                 witness={"x": 1}, smt2="GARBAGE_MARKER_12345")
        self.assertEqual(s.state, "CHALLENGED")
        self.assertIsNone(frame["payload"]["smt2"])
        blob = (canonical_json(s.challenge_record) + canonical_json(s.export_journal())
                + canonical_json(frame))
        self.assertNotIn("GARBAGE_MARKER_12345", blob)
        # Oversized/non-string artifacts are rejected with a strike even
        # on a genuinely contradictory spec.
        s2 = self._session(CONTRA)
        s2.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s2.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION",
                              witness={"x": 1}, smt2="A" * 70000)
        self.assertEqual(s2.strikes, 1)
        s3 = self._session(CONTRA)
        s3.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s3.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION",
                              witness={"x": 1}, smt2=123)
        self.assertEqual(s3.strikes, 1)

    def test_challenge_type_validation_strikes_clean(self):
        for bad_kind in (123, True, [], {}):
            s = self._session(GOOD)
            s.propose_spec(self.arch_key)
            with self.assertRaises(InvalidChallengeProof):
                s.challenge_spec(self.worker_key, bad_kind, witness={"x": 1})
            self.assertEqual(s.strikes, 1)
        s = self._session(GOOD)
        s.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION", witness="junk")
        s = self._session(LOOPBUDGET)
        s.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s.challenge_spec(self.worker_key, "BUDGET_LOWER_BOUND_UNSAT",
                             witness={"x": 10}, required_steps=True)

    def test_verify_frame_rejects_unknown_payload_keys(self):
        from axiomc.negotiation import _sign
        payload = {"target": "#target", "challenge_kind": "PRE_POST_CONTRADICTION",
                   "witness": {"x": 1}, "smt2": None, "required_steps": None,
                   "evil_extra": 1}
        frame = _sign(self.worker_key, WORKER, "MSG_CHALLENGE_SPEC", payload)
        self.assertFalse(verify_frame(frame, self.store))

    def test_budget_witness_pre_adherence_and_wrap_fail_closed(self):
        src = LOOPBUDGET.replace("PRE: x >= 0\n", "PRE: x >= 0 AND x <= 100\n")
        s = self._session(src)
        s.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s.challenge_spec(self.worker_key, "BUDGET_LOWER_BOUND_UNSAT",
                             witness={"x": 10000000}, required_steps=10000000)
        self.assertEqual(s.strikes, 1)
        s2 = self._session(LOOPBUDGET)
        s2.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s2.challenge_spec(self.worker_key, "BUDGET_LOWER_BOUND_UNSAT",
                              witness={"x": 2**63}, required_steps=2**63)
        # Unsupported DECREASES shapes fail closed with a strike.
        s4 = self._session(LOOPBUDGET.replace("DECREASES: x", "DECREASES: x * 2"))
        s4.propose_spec(self.arch_key)
        with self.assertRaises(InvalidChallengeProof):
            s4.challenge_spec(self.worker_key, "BUDGET_LOWER_BOUND_UNSAT",
                              witness={"x": 10}, required_steps=20)
        self.assertEqual(s4.strikes, 1)

    def test_architect_z3_timeout_fails_closed_with_strike(self):
        from unittest.mock import patch
        import axiomc.negotiation as neg
        from axiomc.smt_verifier import SMTTimeoutError
        s = self._session(CONTRA)
        s.propose_spec(self.arch_key)
        with patch.object(neg._CapsuleZ3Prover, "check_sat",
                          side_effect=SMTTimeoutError("simulated timeout")):
            with self.assertRaises(InvalidChallengeProof):
                s.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION", witness={"x": 1})
        self.assertEqual(s.strikes, 1)
        self.assertEqual(s.state, "PROPOSED")

    def test_negotiation_evals_benchmark(self):
        from evals.run_negotiation_evals import run_negotiation_evals
        summary = run_negotiation_evals()
        self.assertEqual(summary["total_tasks"], 4)
        self.assertEqual(summary["detection_rate"], 1.0)
        self.assertFalse(summary["empirical_claim"])
        self.assertGreater(summary["blind_tokens"], summary["negotiation_tokens"])


    def test_phase32_status_claims_describe_delivered_state(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f32", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 32 · AX-NEGOTIATE |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [x] **Phase 32 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 32 delivery (AX-NEGOTIATE)", 1)[1]
        _plan = read("docs/project/01_Planejamento_e_Roadmap/"
                     "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md")
        _plan_section = _plan.split("## Fase 32:", 1)[1].split("## Fase 33:", 1)[0] \
            if "## Fase 33:" in _plan else _plan.split("## Fase 32:", 1)[1]
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Entrega e Fechamento da Fase 32", 1)[1]
        _report = read("docs/project/auditoria-fase32/AX-PHASE32-001_RELATORIO.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_section,
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE,
                     "REPORT": _report}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 32 remains PLANNED", "Fase 32 PLANNED",
                   "over the authenticated mTLS", "sobre o canal autenticado mTLS",
                   "CLOSED_VERIFIED` barred", "CLOSED_VERIFIED` vedado",
                   "not promoted", "Fase 32 permanece READY_FOR_REAUDIT",
                   "Phase 32 remains READY_FOR_REAUDIT")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("ERR_INVALID_CHALLENGE_PROOF", _text, _name)
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2", _text, _name)
            # R2 claims precision: in-process session with modelled
            # authenticated channel; real mTLS transport out of scope.
            self.assertIn("in-process", _text, _name)
            self.assertIn("authenticated_channel=True", _text, _name)
            self.assertTrue("out of scope" in _text or "fora do escopo" in _text, _name)
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["GOV"])
        self.assertIn("MSG_CHALLENGE_SPEC", _surfaces["REPORT"])
        _verdict = read("docs/project/auditoria-fase32/AX-PHASE32-002_VEREDITO_PEER_R2.md")
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2", _verdict)


if __name__ == "__main__":
    unittest.main()
