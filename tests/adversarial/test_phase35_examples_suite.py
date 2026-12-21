"""Phase 35 (AX-DOC-EXAMPLES): thirty real use-case capsules, one per
language point, each verified by the real SMT pipeline with the
status declared in the manifest (proved and intentional rejections),
plus drift-locked documentation pages generated from the sources.
"""
import json
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import parse_l1
from axiomc.smt_verifier import verify_program_smt

EXAMPLES_DIR = os.path.join(REPO_ROOT, "examples", "casos_de_uso")
PAGES_DIR = os.path.join(REPO_ROOT, "docs", "project", "04_Exemplos_e_Casos_de_Uso")


def _manifest():
    with open(os.path.join(EXAMPLES_DIR, "manifest.json"), encoding="utf-8") as fh:
        return json.load(fh)


class TestPhase35Examples(unittest.TestCase):
    def test_manifest_covers_dozens_of_cases(self):
        man = _manifest()
        cases = man["cases"]
        self.assertGreaterEqual(len(cases), 24)
        self.assertEqual(len(cases), 30)
        ids = [c["id"] for c in cases]
        self.assertEqual(len(ids), len(set(ids)))
        files = [c["file"] for c in cases]
        self.assertEqual(len(files), len(set(files)))
        groups = {c["group"] for c in cases}
        self.assertEqual(groups, {"fundamentos", "limites", "fluxo",
                                  "tipos", "composicao", "ferramentas"})
        for c in cases:
            self.assertTrue(c["points"], c["id"])
            self.assertIn(c["expected"], ("PROVED", "REJECTED"), c["id"])

    def test_every_example_verifies_with_declared_status(self):
        for c in _manifest()["cases"]:
            path = os.path.join(EXAMPLES_DIR, c["file"])
            self.assertTrue(os.path.isfile(path), c["file"])
            with open(path, encoding="utf-8") as fh:
                prog = parse_l1(fh.read())
            results = verify_program_smt(prog)
            self.assertTrue(results, c["id"])
            for r in results:
                self.assertEqual(str(r.status), c["expected"],
                                 f"{c['id']} {r.node_name}: {(r.delta_report or '')[:300]}")

    def test_docs_pages_carry_exact_sources(self):
        pages = ""
        for name in sorted(os.listdir(PAGES_DIR)):
            if name.endswith(".md"):
                with open(os.path.join(PAGES_DIR, name), encoding="utf-8") as fh:
                    pages += fh.read() + "\n"
        for c in _manifest()["cases"]:
            with open(os.path.join(EXAMPLES_DIR, c["file"]), encoding="utf-8") as fh:
                src = fh.read().rstrip("\n")
            self.assertIn(src, pages, f"docs drift for {c['file']}")
            self.assertIn(f"axiom check examples/casos_de_uso/{c['file']}", pages)
        with open(os.path.join(PAGES_DIR, "00_indice.md"), encoding="utf-8") as fh:
            index = fh.read()
        for c in _manifest()["cases"]:
            self.assertIn(c["id"], index)

    def test_phase35_status_claims_describe_delivered_state(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f35", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 35 · AX-DOC-EXAMPLES |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [ ] **Phase 35 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 35 delivery (AX-DOC-EXAMPLES)", 1)[1]
        _plan = read("docs/project/01_Planejamento_e_Roadmap/"
                     "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md")
        _plan_section = _plan.split("## Fase 35:", 1)[1]
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Entrega da Fase 35", 1)[1]
        _report = read("docs/project/auditoria-fase35/AX-PHASE35-001_RELATORIO.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_section,
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE,
                     "REPORT": _report}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 35 remains PLANNED", "Fase 35 PLANNED")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("READY_FOR_REAUDIT", _text, _name)
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("casos_de_uso", _text, _name)
        self.assertIn("Fase 36 PLANNED", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 36 PLANNED", _surfaces["GOV"])
        self.assertIn("manifest", _surfaces["REPORT"])


if __name__ == "__main__":
    unittest.main()
