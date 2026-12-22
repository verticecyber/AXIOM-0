"""Phase 31 (AX-EDIT-ALGEBRA): verified surgical edit algebra + shadow execution.

Locks PLAN §12 Fase 31 acceptance: the six typed operators over the AST
(replace_instr, add_guard, replace_body, swap_callee, tighten_post,
weaken_pre) with the Z3 semantic-diff engine (!AXIOM-SEMANTIC-DIFF),
SUGGESTED_EDIT_OP on div-by-zero deltas, worker/architect authorization
for tighten/weaken, and deterministic shadow execution
(!AXIOM-SHADOW-EFFECTS) with session invariants and a signed
shadow_clearance bound to target hash + policy digest.
"""
import base64
import os
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.edit_algebra import (
    EditAuthorizationError, EditRejectedError, add_guard, replace_body,
    replace_instr, sign_edit_token, swap_callee, tighten_post, weaken_pre,
)
from axiomc.lexer_parser import parse_l1
from axiomc.shadow_sim import simulate, verify_shadow_clearance
from axiomc.smt_verifier import verify_program_smt
from axiomc.trust_store import TrustRoot, TrustStore

DIVZERO = """!AXIOM v0.1 @core
@node #avg
  IN: [total: Int64, count: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: total >= 0 AND count >= 0
    POST: OUT >= 0
  BODY:
    %quot = DIV [total, count]
    RET %quot
"""

DBL = """!AXIOM v0.1 @core
@node #dbl
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 0
  BODY:
    %result = MUL [x, 2]
    RET %result
"""

SWAP = """!AXIOM v0.1 @core
@node #callee_a
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 0
  BODY:
    %result = MUL [x, 2]
    RET %result
@node #callee_b
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 0
  BODY:
    %result = ADD [x, x]
    RET %result
@node #callee_wide
  IN: [x: Int64, y: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND y >= 0
    POST: OUT >= 0
  BODY:
    %result = ADD [x, y]
    RET %result
@node #caller
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 0
  BODY:
    %call_result = CALL #callee_a [x]
    RET %call_result
"""

TIGHTEN = """!AXIOM v0.1 @core
@node #inc
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 0
  BODY:
    %result = ADD [x, 1]
    RET %result
"""

WEAKEN = """!AXIOM v0.1 @core
@node #shifted
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 5
  BODY:
    %result = ADD [x, 10]
    RET %result
@node #caller
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 5
  BODY:
    %call_result = CALL #shifted [x]
    RET %call_result
"""


class TestPhase31EditAlgebra(unittest.TestCase):
    def test_divzero_delta_suggests_add_guard(self):
        r = verify_program_smt(parse_l1(DIVZERO))[0]
        self.assertEqual(r.status, "REJECTED")
        self.assertIn("SMT_TOTAL_DIV_CHECK", r.delta_report)
        self.assertIn('SUGGESTED_EDIT_OP: add_guard(#avg, before=%quot, cond="count != 0", else_ret="Rejected(0)")',
                      r.delta_report)

    def test_add_guard_fixes_divzero_with_semantic_diff(self):
        prog = parse_l1(DIVZERO)
        res = add_guard(prog, "#avg", "%quot", "count > 0")
        self.assertIn("!AXIOM-SEMANTIC-DIFF v0.1", res.diff_text)
        self.assertIn("RESTRICTED_BY_GUARD", res.diff_text)
        self.assertIn("BUDGET_DELTA: IDENTICAL", res.diff_text)
        # Original program untouched (deep-copy semantics).
        self.assertEqual([i.op for i in prog.nodes[0].body], ["DIV"])
        self.assertEqual(verify_program_smt(res.program)[0].status, "PROVED")
        guard = res.program.nodes[0].body[0]
        self.assertEqual(guard.op, "GUARD")
        self.assertIn("count > 0", guard.args)

    def test_replace_instr_divergent_output_detected(self):
        prog = parse_l1(DBL)
        res = replace_instr(prog, "#dbl", "%result", "MUL", "[x, 3]")
        self.assertIn("DIVERGENT", res.diff_text)
        self.assertEqual(verify_program_smt(res.program)[0].status, "PROVED")

    def test_replace_instr_invalid_opcode_rejected(self):
        with self.assertRaises(EditRejectedError):
            replace_instr(parse_l1(DBL), "#dbl", "%result", "ADDX", "[x, 1]")

    def test_replace_body_freezes_contract(self):
        prog = parse_l1(DBL)
        before = prog.nodes[0]
        res = replace_body(prog, "#dbl", ["%doubled = ADD [x, x]"], "%doubled")
        node = res.program.nodes[0]
        self.assertEqual(node.inputs, before.inputs)
        self.assertEqual(node.out_type, before.out_type)
        self.assertEqual(node.caps, before.caps)
        self.assertEqual(node.budget, before.budget)
        self.assertEqual(node.spec.post, before.spec.post)
        self.assertEqual(node.spec.tests, before.spec.tests)
        self.assertEqual(verify_program_smt(res.program)[0].status, "PROVED")

    def test_swap_callee_by_name_and_hash_and_arity_reject(self):
        prog = parse_l1(SWAP)
        res = swap_callee(prog, "#caller", "%call_result", "#callee_b")
        self.assertIn("#callee_b", res.program.nodes[3].body[0].args)
        self.assertEqual(verify_program_smt(res.program)[-1].status, "PROVED")
        from axiomc.ir import compute_program_hashes_v3
        h_b = compute_program_hashes_v3(prog)["#callee_b"]
        res2 = swap_callee(prog, "#caller", "%call_result", h_b)
        self.assertIn("#callee_b", res2.program.nodes[3].body[0].args)
        with self.assertRaises(EditRejectedError) as cm:
            swap_callee(prog, "#caller", "%call_result", "#callee_wide")
        self.assertEqual(cm.exception.stage, "CALLEE_ARITY")

    def test_tighten_post_worker_strictness(self):
        prog = parse_l1(TIGHTEN)
        # Already-implied clause: worker cannot claim strengthening.
        with self.assertRaises(EditAuthorizationError):
            tighten_post(prog, "#inc", "OUT >= 0", role="worker")
        # Strictly stronger: worker allowed, strength classified STRONGER.
        res = tighten_post(prog, "#inc", "OUT >= 1", role="worker")
        self.assertIn("STRONGER", res.diff_text)
        self.assertEqual(verify_program_smt(res.program)[0].status, "PROVED")
        # Architect may add an implied clause.
        res2 = tighten_post(prog, "#inc", "OUT >= 0", role="architect")
        self.assertIn("OUT >= 0", res2.program.nodes[0].spec.post)

    def test_weaken_pre_requires_architect_token_and_rechecks_cone(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        prog = parse_l1(WEAKEN)
        new_pre = ["x >= -5 AND x <= 1000"]
        with self.assertRaises(EditAuthorizationError):
            weaken_pre(prog, "#shifted", new_pre)
        key = Ed25519PrivateKey.generate()
        pub_b64 = base64.b64encode(key.public_key().public_bytes_raw()).decode()
        store = TrustStore(roots={"did:ax:root": TrustRoot("did:ax:root", pub_b64, roles=["architect"])})
        payload = {"op": "weaken_pre", "target": "#shifted", "new_pre": new_pre}
        token = sign_edit_token(key, "did:ax:root", payload)
        res = weaken_pre(prog, "#shifted", new_pre, role_token=token, trust_store=store)
        self.assertIn("EXPANDED", res.diff_text)
        statuses = {r.node_name: r.status for r in verify_program_smt(res.program)}
        self.assertEqual(statuses["#shifted"], "PROVED")
        self.assertEqual(statuses["#caller"], "PROVED")
        # Non-architect root cannot weaken.
        store_w = TrustStore(roots={"did:ax:root": TrustRoot("did:ax:root", pub_b64, roles=["worker"])})
        with self.assertRaises(EditAuthorizationError):
            weaken_pre(prog, "#shifted", new_pre, role_token=token, trust_store=store_w)


class TestPhase31ShadowSim(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p31_")
        from examples.operator_policy import operator_policy
        self.policy = operator_policy()
        with open(os.path.join(REPO_ROOT, "examples/capability_ffi_sqlite/ledger_ffi.ax"),
                  encoding="utf-8") as fh:
            self.ledger = fh.read()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_shadow_effects_and_signed_clearance(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.generate()
        pub_b64 = base64.b64encode(key.public_key().public_bytes_raw()).decode()
        res = simulate(self.ledger, node_name="#safe_withdraw", int_args=[100, 5],
                       policy=self.policy,
                       signing_key=key, signer_did="did:ax:host")
        self.assertEqual(res.violations, [])
        self.assertEqual(res.val, 95)
        self.assertEqual([e["op"] for e in res.effects], ["ReadBalance", "WriteDebit"])
        self.assertIn("!AXIOM-SHADOW-EFFECTS v0.1", res.receipt)
        self.assertIsNotNone(res.clearance)
        self.assertTrue(verify_shadow_clearance(res.clearance, trusted={"did:ax:host": pub_b64}))
        self.assertFalse(verify_shadow_clearance(res.clearance, trusted={"did:ax:host": pub_b64[:-4] + "AAAA"}))

    def test_shadow_clearance_rejects_unknown_envelope_keys(self):
        # Peer R1 mandatory correction: unknown top-level envelope keys
        # (outside the signed payload) must be rejected even when the
        # signature itself is valid.
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.generate()
        pub_b64 = base64.b64encode(key.public_key().public_bytes_raw()).decode()
        res = simulate(self.ledger, node_name="#safe_withdraw", int_args=[100, 5],
                       policy=self.policy, signing_key=key, signer_did="did:ax:host")
        self.assertIsNotNone(res.clearance)
        self.assertTrue(verify_shadow_clearance(res.clearance, trusted={"did:ax:host": pub_b64}))
        forged = dict(res.clearance)
        forged["unexpected_field"] = {"evil": True}
        self.assertFalse(verify_shadow_clearance(forged, trusted={"did:ax:host": pub_b64}))

    def test_shadow_order_invariant(self):
        bad = simulate(self.ledger, node_name="#safe_withdraw", int_args=[100, 5],
                       policy=self.policy,
                       scenario={"required_order": ["WriteDebit", "ReadBalance"]})
        self.assertTrue(any("ORDER_VIOLATION" in v for v in bad.violations))
        self.assertIsNone(bad.clearance)

    def test_shadow_unverified_never_executes(self):
        res = simulate(DIVZERO, int_args=[10, 0])
        self.assertEqual(res.effects, [])
        self.assertIsNone(res.clearance)
        self.assertTrue(any("NOT_VERIFIED" in v for v in res.violations))

    def test_shadow_calls_ceiling(self):
        res = simulate(self.ledger, node_name="#safe_withdraw", int_args=[100, 5],
                       policy=self.policy, scenario={"max_calls": 1})
        self.assertTrue(any("CALLS_CEILING" in v for v in res.violations))
        self.assertIsNone(res.clearance)


    def test_phase31_status_claims_describe_delivered_state(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f31", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 31 · AX-EDIT-ALGEBRA |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [x] **Phase 31 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 31 closure (independent peer re-audit)", 1)[1]
        _plan = read("docs/project/01_Planejamento_e_Roadmap/"
                     "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md")
        _plan_section = _plan.split("## Fase 31:", 1)[1].split("## Fase 32:", 1)[0]
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Encerramento da Fase 31", 1)[1]
        _report = read("docs/project/auditoria-fase31/AX-PHASE31-001_RELATORIO.md")
        _verdict = read("docs/project/auditoria-fase31/AX-PHASE31-002_VEREDITO_PEER_R1.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_section,
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 31 remains PLANNED", "Fase 31 PLANNED")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("SUGGESTED_EDIT_OP", _text, _name)
            self.assertIn("6164fcd", _text, _name)
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["GOV"])
        self.assertIn("shadow_clearance", _report)
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("6164fcd74b519910e2fab93360af87148f65d949", _verdict)


if __name__ == "__main__":
    unittest.main()
