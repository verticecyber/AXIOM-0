"""Phase 27 (AX-FUZZ-PROPERTY): fuzz requires an output property (F-02).

Locks PLAN item 11 acceptance over the inherited Phase 26 guard:
property-less FUZZ_BOUNDED is refused at the source as
NO_OUTPUT_PROPERTY (obligations_checked=0, properties_checked=0,
samples_checked=0) on API/CLI/MCP/graph/registry; fuzz with POST, INV
or an OUT type rule is accepted as FUZZ_BOUNDED_5K_OK with
properties_checked > 0 and samples_checked >= 1000; insufficient
sampling is REJECTED; registry refuses property-less fuzz and
publishes fuzz-with-property as PUBLISHED_FUZZ_BOUNDED.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.graph_workspace import AxiomGraphWorkspace
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.registry import AxiomMerkleRegistry, RegistryVerificationError
from axiomc.smt_verifier import is_accepted_verdict, verify_program_smt


def _node(tier="FUZZ_BOUNDED", pre="x >= -100000 AND x <= 100000", post=None,
          inv=None, out_type="Int64", body="%0 = VAL x", ret="%0", type_prelude=""):
    spec = f"    PRE: {pre}\n"
    if post:
        spec += f"    POST: {post}\n"
    if inv:
        spec += f"    INV: {inv}\n"
    if post or inv:
        spec += "    TEST: [1] => 1\n"
    return (f"!AXIOM v0.1 @core\n{type_prelude}@node #n\n  IN: [x: Int64]\n"
            f"  OUT: {out_type}\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n"
            f"  TIER: {tier}\n  SPEC:\n{spec}  BODY:\n    {body}\n    RET {ret}\n")


NOPROP = _node()
NOPROP_VACUOUS = _node(pre="x >= 5 AND x <= 3")
WITH_POST = _node(post="OUT >= -100000 AND OUT <= 100000")
WITH_INV = _node(inv="x >= -100000 AND x <= 100000")
WITH_TYPE_RULE = _node(
    out_type="#Nonneg", body="%0 = ADD [x, 100000]",
    type_prelude="@type #Nonneg\n  BASE: Int64\n  RULE: self >= 0\n")
INSUFFICIENT = _node(pre="x == 10000", post="OUT >= 0")
VIOLATED = _node(post="OUT > 999999")


class TestPhase27FuzzProperty(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p27_")
        self.srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp"), policy=None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _check_mcp(self, source):
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "axiom_check", "arguments": {"source": source}}}
        return self.srv.handle_request(req)["result"]["structuredContent"]

    # ---- source (API) ---------------------------------------------------
    def test_f02_no_property_refused_at_source(self):
        r = verify_program_smt(parse_l1(NOPROP))[0]
        self.assertEqual(r.status, "NO_OUTPUT_PROPERTY")
        self.assertEqual(r.obligations_checked, 0)
        self.assertEqual(r.properties_checked, 0)
        self.assertEqual(r.properties_instrumented, 0)
        self.assertEqual(r.samples_checked, 0)
        self.assertFalse(is_accepted_verdict(r.status))
        self.assertIn("FUZZ_NO_OUTPUT_PROPERTY", r.delta_report)

    def test_f02_no_property_precedes_vacuous_pre(self):
        # The guard fires before the vacuous-PRE check: property-less
        # fuzz is NO_OUTPUT_PROPERTY with zero obligations even when
        # PRE is also unsatisfiable.
        r = verify_program_smt(parse_l1(NOPROP_VACUOUS))[0]
        self.assertEqual(r.status, "NO_OUTPUT_PROPERTY")
        self.assertEqual(r.obligations_checked, 0)
        self.assertEqual(r.properties_checked, 0)
        self.assertEqual(r.samples_checked, 0)

    def test_fuzz_100k_no_property_also_refused(self):
        r = verify_program_smt(parse_l1(_node(tier="FUZZ_100K")))[0]
        self.assertEqual(r.status, "NO_OUTPUT_PROPERTY")
        self.assertEqual(r.obligations_checked, 0)
        self.assertEqual(r.properties_checked, 0)

    def test_fuzz_with_each_property_form_accepted(self):
        for label, src in (("POST", WITH_POST), ("INV", WITH_INV),
                           ("OUT type rule", WITH_TYPE_RULE)):
            with self.subTest(form=label):
                r = verify_program_smt(parse_l1(src))[0]
                self.assertEqual(r.status, "FUZZ_BOUNDED_5K_OK", r.delta_report)
                self.assertGreater(r.properties_checked, 0)
                self.assertGreaterEqual(r.samples_checked, 1000)
                self.assertGreater(r.obligations_checked, 0)

    def test_insufficient_samples_rejected(self):
        r = verify_program_smt(parse_l1(INSUFFICIENT))[0]
        self.assertEqual(r.status, "REJECTED")
        self.assertIn("FUZZ_INSUFFICIENT_SAMPLES", r.delta_report)
        self.assertLess(r.samples_checked, 1000)
        self.assertFalse(is_accepted_verdict(r.status))

    def test_property_violated_rejected(self):
        r = verify_program_smt(parse_l1(VIOLATED))[0]
        self.assertEqual(r.status, "REJECTED")
        self.assertIn("FUZZ_BOUNDED_CHECK", r.delta_report)
        self.assertGreaterEqual(r.properties_checked, 1)

    # ---- CLI -------------------------------------------------------------
    def test_f02_cli_json(self):
        path = os.path.join(self.tmp, "noprop.ax")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(NOPROP)
        r = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "check", path, "--json"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertNotEqual(r.returncode, 0)
        cj = json.loads(r.stdout)
        self.assertEqual(cj["status"], "PARTIAL_REJECTED")
        self.assertIn("FUZZ_NO_OUTPUT_PROPERTY", cj["delta"] or "")
        cap = cj["capsules"][0]
        self.assertEqual(cap["status"], "NO_OUTPUT_PROPERTY")
        self.assertEqual(cap["properties_checked"], 0)
        self.assertEqual(cap["samples_checked"], 0)
        self.assertEqual(cap["obligations"], 0)

    # ---- MCP -------------------------------------------------------------
    def test_f02_mcp_check(self):
        out = self._check_mcp(NOPROP)
        self.assertEqual(out["status"], "PARTIAL_REJECTED")
        cap = out["capsules"][0]
        self.assertEqual(str(cap["status"]), "NO_OUTPUT_PROPERTY")
        self.assertEqual(cap["properties_checked"], 0)
        self.assertEqual(cap["samples_checked"], 0)

    def test_mcp_with_property_aggregate(self):
        out = self._check_mcp(WITH_POST)
        self.assertEqual(out["status"], "VERIFIED_FUZZ_BOUNDED")
        cap = out["capsules"][0]
        self.assertEqual(str(cap["status"]), "FUZZ_BOUNDED_5K_OK")
        self.assertGreater(cap["properties_checked"], 0)
        self.assertGreaterEqual(cap["samples_checked"], 1000)

    # ---- graph / registry -------------------------------------------------
    def test_graph_no_property_not_open_proved(self):
        ws = AxiomGraphWorkspace("ws_p27", policy=None)
        opened = ws.load_program(NOPROP)
        self.assertNotIn(str(opened["status"]), ("OPEN_PROVED", "PROVED"))
        self.assertEqual(opened["status"], "OPEN_WITH_ERRORS")

    def test_registry_refuses_property_less_fuzz(self):
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(NOPROP)

    def test_registry_publishes_fuzz_with_property(self):
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg2"), policy=None)
        meta, caps = reg.publish(WITH_POST)
        self.assertEqual(meta.publish_status, "PUBLISHED_FUZZ_BOUNDED")
        self.assertEqual(meta.assurance_kind, "bounded_sampling")
        self.assertEqual(caps[0].assurance_kind, "bounded_sampling")
        self.assertGreater(caps[0].properties_checked, 0)

    def test_phase27_status_claims_describe_published_state(self):
        # Status surfaces describe Phase 27 CLOSED_VERIFIED (promoted
        # state), Phase 26 CLOSED_VERIFIED inherited, Phase 28 PLANNED;
        # the README Phase 26 row must not end with a stale Phase 27
        # planning claim (peer mandatory correction, R1 promotion).
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f27", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 27 · AX-FUZZ-PROPERTY |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _readme26 = [ln for ln in read("README.md").splitlines()
                     if "| 26 · AX-TIER-FIDELITY |" in ln]
        self.assertEqual(len(_readme26), 1)
        self.assertNotIn("Phase 27 remains PLANNED", _readme26[0])
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [x] **Phase 27 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 27 closure (independent peer re-audit)", 1)[1]
        _plan_rows = [ln for ln in read(
            "docs/project/01_Planejamento_e_Roadmap/"
            "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md"
        ).splitlines() if ln.startswith("- 11. Fase 27 ")]
        self.assertEqual(len(_plan_rows), 1)
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Encerramento da Fase 27", 1)[1]
        _verdict = read("docs/project/auditoria-fase27/AX-PHASE27-002_VEREDITO_PEER_R1.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_rows[0],
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "awaiting owner approval", "aguardando aprovação",
                   "Fase 27 PLANNED.", "Phase 27 remains PLANNED")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("NO_OUTPUT_PROPERTY", _text, _name)
            self.assertIn("24abd7e", _text, _name)
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["GOV"])
        # The archived verdict quotes the stale README phrase as the
        # mandatory correction it imposed; it is evidence, not a claim.
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("24abd7e95567764ebd880d17c78b354cded1df7a", _verdict)
        self.assertIn("NO_OUTPUT_PROPERTY", _verdict)


if __name__ == "__main__":
    unittest.main()
