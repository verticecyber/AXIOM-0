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

import subprocess

from axiomc.lexer_parser import parse_l1
from axiomc.smt_verifier import verify_program_smt

EXAMPLES_DIR = os.path.join(REPO_ROOT, "examples", "casos_de_uso")
PAGES_DIR = os.path.join(REPO_ROOT, "docs", "project", "04_Exemplos_e_Casos_de_Uso")
POLICY_PATH = os.path.join(EXAMPLES_DIR, "audit_policy.axpolicy.json")
AXIOM_BIN = os.path.join(REPO_ROOT, "axiom")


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
            self.assertIn(c["expected"], ("PROVED", "PARTIAL_REJECTED"), c["id"])

    def test_every_example_verifies_with_declared_status(self):
        # BF35-PEER-01: verification goes through the FULL CLI path
        # (static/policy/profile gates + SMT), exactly as the pages
        # instruct the reader to run — not the SMT pipeline alone.
        for c in _manifest()["cases"]:
            path = os.path.join(EXAMPLES_DIR, c["file"])
            self.assertTrue(os.path.isfile(path), c["file"])
            with open(path, encoding="utf-8") as fh:
                parse_l1(fh.read())  # the file parses (CLI re-checks below)
            argv = [sys.executable, AXIOM_BIN, "check", path, "--json"]
            if c.get("needs_policy"):
                argv += ["--policy", POLICY_PATH, "--allow-unsigned-policy"]
            proc = subprocess.run(argv, capture_output=True, text=True,
                                  timeout=180, cwd=REPO_ROOT)
            payload = json.loads(proc.stdout)
            self.assertEqual(str(payload["status"]), c["expected"],
                             f"{c['id']}: {payload.get('stage')} "
                             f"{str(payload.get('error') or payload.get('deltas') or '')[:300]}")
            if c["expected"] == "PROVED":
                self.assertEqual(proc.returncode, 0, c["id"])
            else:
                self.assertEqual(proc.returncode, 1, c["id"])

    def test_docs_pages_carry_exact_sources(self):
        pages = ""
        for name in sorted(os.listdir(PAGES_DIR)):
            if name.endswith(".md"):
                with open(os.path.join(PAGES_DIR, name), encoding="utf-8") as fh:
                    pages += fh.read() + "\n"
        cmd23 = ("axiom check examples/casos_de_uso/23_cap_auditoria.ax --json "
                 "--policy examples/casos_de_uso/audit_policy.axpolicy.json "
                 "--allow-unsigned-policy")
        for c in _manifest()["cases"]:
            with open(os.path.join(EXAMPLES_DIR, c["file"]), encoding="utf-8") as fh:
                src = fh.read().rstrip("\n")
            self.assertIn(src, pages, f"docs drift (source) for {c['file']}")
            # BF35 mandatory: every DISPLAYED manifest field is locked.
            for field in ("title", "problem", "guarantee", "try"):
                self.assertIn(c[field], pages,
                              f"docs drift ({field}) for case {c['id']}")
            for point in c["points"]:
                self.assertIn(f"`{point}`", pages,
                              f"docs drift (points) for case {c['id']}")
            self.assertIn(f"esperado `{c['expected']}`", pages,
                          f"docs drift (expected) for case {c['id']}")
            if c.get("needs_policy"):
                self.assertIn(cmd23, pages, "case 23 policy command missing")
            else:
                self.assertIn(f"axiom check examples/casos_de_uso/{c['file']} --json",
                              pages)
        # R2 mandatory: exact tool-flow commands are locked (mutating
        # --budget-tokens 1000 -> 9999 or a token must fail here).
        for token in (
                "axiom context examples/casos_de_uso/27_contexto_e_jornal.ax --target '#taxa_servico' --budget-tokens 1000 --journal examples/casos_de_uso/journal_exemplo.axjournal.json",
                "axiom context examples/casos_de_uso/27_contexto_e_jornal.ax --target '#taxa_servico' --budget-tokens 50 --journal examples/casos_de_uso/journal_exemplo.axjournal.json",
                "axiom edit examples/casos_de_uso/28_edicao_guard.ax",
                "--op add_guard --node '#divisao_base' --before '%quociente'",
                "--cond 'd != 0' --else-ret 'Rejected(0)'",
                "axiom negotiate --role server --source examples/casos_de_uso/29_negociacao_spec.ax",
                "axiom negotiate --role client --source examples/casos_de_uso/29_negociacao_spec.ax",
                "--action challenge --challenge-kind PRE_POST_CONTRADICTION",
                'axiom pkg publish examples/casos_de_uso/30_registro_publicacao.ax --registry "$REG_DIR"',
                'axiom pkg resolve "$PKG_HASH" --registry "$REG_DIR"'):
            self.assertIn(token, pages, f"tool flow command missing/drifted: {token}")
        # R2 mandatory: the index status line of every case is locked
        # against the manifest (PARTIAL_REJECTED -> PROVED must fail).
        with open(os.path.join(PAGES_DIR, "00_indice.md"), encoding="utf-8") as fh:
            index = fh.read()
        import re as _re
        for c in _manifest()["cases"]:
            self.assertRegex(
                index,
                _re.escape(f"[{c['id']}]") + r".*\|\s*"
                + _re.escape(c["group"]) + r"\s*\|\s*"
                + _re.escape(c["expected"]) + r"\s*\|",
                f"index status drift for case {c['id']}")

    def test_case27_context_flows_execute_as_documented(self):
        # R2 mandatory item 1: execute the exact commands the page
        # shows and assert the promised outputs.
        src = os.path.join(EXAMPLES_DIR, "27_contexto_e_jornal.ax")
        journal = os.path.join(EXAMPLES_DIR, "journal_exemplo.axjournal.json")
        base = [sys.executable, AXIOM_BIN, "context", src,
                "--target", "#taxa_servico",
                "--journal", journal]
        proc = subprocess.run(base + ["--budget-tokens", "1000"],
                              capture_output=True, text=True, timeout=120,
                              cwd=REPO_ROOT)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("TRUNCATED:", proc.stdout)
        self.assertIn("BUDGET_TOKENS: 932 / 1000", proc.stdout)
        proc = subprocess.run(base + ["--budget-tokens", "50"],
                              capture_output=True, text=True, timeout=120,
                              cwd=REPO_ROOT)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ERR_CONTEXT_BUDGET_TOO_SMALL", proc.stdout + proc.stderr)
        with open(os.path.join(PAGES_DIR, "00_indice.md"), encoding="utf-8") as fh:
            index = fh.read()
        for c in _manifest()["cases"]:
            self.assertIn(c["id"], index)

    def test_axiom_run_unproved_module_typed_error_no_traceback(self):
        # F36 item 4.1 (case 08): axiom run on an unproved module
        # emits a typed REJECTED receipt on stderr with rc=1.
        proc = subprocess.run(
            [sys.executable, AXIOM_BIN, "run",
             os.path.join(EXAMPLES_DIR, "08_soma_transbordante_rejeitada.ax"),
             "--ints", "1,2"],
            capture_output=True, text=True, timeout=300, cwd=REPO_ROOT)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("REJECTED:", proc.stderr)
        self.assertIn("SMT_ARITH_OVERFLOW_CHECK", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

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
                       if ln.startswith("- [x] **Phase 35 ")]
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
                   "Phase 35 remains PLANNED", "Fase 35 PLANNED",
                   "Fase 35 permanece READY_FOR_REAUDIT",
                   "Phase 35 remains READY_FOR_REAUDIT",
                   "CLOSED_VERIFIED` barred", "CLOSED_VERIFIED` vedado")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("348685d2d677a27aefa08cad8809c21df12c159e", _text, _name)
            self.assertIn("casos_de_uso", _text, _name)
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["GOV"])
        self.assertIn("manifest", _surfaces["REPORT"])
        _verdict = read("docs/project/auditoria-fase35/AX-PHASE35-002_VEREDITO_PEER_R2.md")
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("348685d2d677a27aefa08cad8809c21df12c159e", _verdict)


if __name__ == "__main__":
    unittest.main()
