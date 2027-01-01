"""Phase 28 (AX-FIRST-CONTACT): executable quickstart, typed receipts,
semantic-SSA domain examples, first-page version map (F-04/F-05/F-07/F-08).

Acceptance locks: `./axiom` is mode 100755 in the git index and its
first README command runs in a faithful clean-copy simulation; execution
receipts are formatted by the declared out type (Decimal decoded at its
declared scale with the raw scaled integer separate, Float decoded from
IEEE-754 bits with raw bits separate, Int64 value == raw), `steps=` is
renamed to `fuel=<executed>/<budget>` and LATENCY is documented as
wall-clock invoke; the closed list of 11 domain examples teaches no
numeric `%<d>` registers (outside string literals); the README version
map sits after the badges and before the quickstart with exact labels
and resolving relative links.
"""
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
import tomllib as _tomllib
_EXPECTED_VERSION = _tomllib.load(open(REPO_ROOT + "/pyproject.toml", "rb"))["project"]["version"]
from axiomc import __release_stage__ as _RELEASE_STAGE
_EXPECTED_STAGE = _RELEASE_STAGE.split()[0]

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.telemetry import format_typed_value, pack_f64_bits

DOMAIN_EXAMPLES = [
    "examples/async_streams_persist/lru_counter_service.ax",
    "examples/async_streams_persist/stream_pipeline.ax",
    "examples/capability_ffi_sqlite/ledger_ffi.ax",
    "examples/distributed_swarm_replay/shared_fee_lib.ax",
    "examples/multitheory_synth/hybrid_pipeline.ax",
    "examples/numeric_fuel_domains/finance_settlement.ax",
    "examples/numeric_fuel_domains/fuel_accumulator.ax",
    "examples/numeric_fuel_domains/packet_header.ax",
    "examples/numeric_fuel_domains/tensor_norm.ax",
    "examples/structured_data_infer/invoice_pipeline.ax",
    "examples/zero_trust_swarm/escrow_architect.ax",
]


class TestPhase28FirstContact(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p28_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- F-04: executable quickstart ------------------------------------
    def test_axiom_executable_mode_in_git_index(self):
        r = subprocess.run(["git", "ls-files", "-s", "axiom"], cwd=REPO_ROOT,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("100755 "), r.stdout)
        mode = os.stat(os.path.join(REPO_ROOT, "axiom")).st_mode
        self.assertTrue(mode & stat.S_IXUSR, oct(mode))

    def test_axiom_first_command_in_clean_copy(self):
        sim = os.path.join(self.tmp, "clean")
        os.makedirs(sim)
        shutil.copy2(os.path.join(REPO_ROOT, "axiom"), os.path.join(sim, "axiom"))
        shutil.copytree(os.path.join(REPO_ROOT, "axiomc"), os.path.join(sim, "axiomc"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        os.makedirs(os.path.join(sim, "examples", "numeric_fuel_domains"))
        shutil.copy2(os.path.join(REPO_ROOT, "examples", "numeric_fuel_domains",
                                  "finance_settlement.ax"),
                     os.path.join(sim, "examples", "numeric_fuel_domains",
                                  "finance_settlement.ax"))
        # Faithful clone simulation: source tree copied fresh; the venv
        # interpreter first on PATH stands in for the README's
        # `pip install -e ".[smt,dev]"` step (deps such as sympy/z3).
        env = dict(os.environ)
        env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")
        r = subprocess.run(["./axiom", "check",
                            "examples/numeric_fuel_domains/finance_settlement.ax"],
                           cwd=sim, capture_output=True, text=True, timeout=300, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PROVED", r.stdout)

    # ---- F-05: typed receipts ---------------------------------------------
    def test_format_typed_value_unit(self):
        self.assertEqual(format_typed_value(1235, "Decimal<2>"), "value=12.35, raw=1235")
        self.assertEqual(format_typed_value(-505, "Decimal<2>"), "value=-5.05, raw=-505")
        self.assertEqual(format_typed_value(11500, "Decimal<2>"), "value=115.00, raw=11500")
        self.assertEqual(format_typed_value(pack_f64_bits(4.5), "Float64"),
                         f"value=4.5, raw={pack_f64_bits(4.5)}")
        self.assertEqual(format_typed_value(42, "Int64"), "value=42, raw=42")
        self.assertEqual(format_typed_value(-7, "UInt8"), "value=-7, raw=-7")

    def test_receipts_typed_by_profile(self):
        cases = [
            ("examples/numeric_fuel_domains/fuel_accumulator.ax", "10",
             "OK(value=55, raw=55, err=NONE)", "fuel=10/50"),
            ("examples/numeric_fuel_domains/packet_header.ax", "0x4500",
             "OK(value=20, raw=20, err=NONE)", None),
            ("examples/numeric_fuel_domains/finance_settlement.ax", "100.00",
             "OK(value=115.00, raw=11500, err=NONE)", None),
            ("examples/numeric_fuel_domains/tensor_norm.ax", "-2.5,5.0",
             "OK(value=0.5, raw=4602678819172646912, err=NONE)", None),
        ]
        for rel, ints, outcome, fuel in cases:
            with self.subTest(case=rel):
                r = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "run",
                                    os.path.join(REPO_ROOT, rel), f"--ints={ints}"],
                                   capture_output=True, text=True, cwd=REPO_ROOT, timeout=300)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(outcome, r.stdout)
                self.assertIn("wall-clock invoke", r.stdout)
                self.assertNotIn("steps=", r.stdout)
                self.assertNotIn("val=", r.stdout.split("OUTCOME:")[1].splitlines()[0])
                if fuel:
                    self.assertIn(fuel, r.stdout)

    # ---- F-07: semantic SSA closed list -----------------------------------
    def test_domain_examples_closed_list_semantic_ssa(self):
        self.assertEqual(len(DOMAIN_EXAMPLES), 11)
        from axiomc.lexer_parser import parse_l1
        for rel in DOMAIN_EXAMPLES:
            with self.subTest(example=rel):
                path = os.path.join(REPO_ROOT, rel)
                self.assertTrue(os.path.isfile(path), rel)
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
                stripped = re.sub(r'"(?:\\.|[^"\\])*"', '""', text)
                self.assertIsNone(re.search(r"%[0-9]", stripped),
                                  f"numeric register taught by {rel}")
                parse_l1(text)  # semantic names parse and validate

    # ---- F-08: version map on the first page -------------------------------
    def test_versions_at_a_glance_map(self):
        with open(os.path.join(REPO_ROOT, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        heading = "## Versions at a glance"
        self.assertIn(heading, readme)
        badges_end = readme.rindex("img.shields.io")
        quickstart = readme.index("## Quickstart")
        pos = readme.index(heading)
        self.assertGreater(pos, badges_end)
        self.assertLess(pos, quickstart)
        section = readme[pos:quickstart]
        self.assertIn("Syntax: !AXIOM v0.1", section)
        self.assertIn("Specification: SPEC v0.9", section)
        self.assertIn(f"Package: {_EXPECTED_STAGE}", section)
        self.assertIn(_EXPECTED_VERSION, section)
        self.assertIn("Write a capsule", section)
        self.assertIn("Ask for a check", section)
        self.assertIn("Interpret the result", section)
        for link in re.findall(r"\]\(([^)]+)\)", section):
            if "://" in link or link.startswith("#"):
                continue
            target = link.split("#", 1)[0]
            self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, target)),
                            f"unresolved relative link {link}")


    def test_phase28_status_claims_describe_delivered_state(self):
        # Promotion state: Phase 28 CLOSED_VERIFIED on every current
        # surface; no stale Phase 28 planning claim anywhere current.
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f28", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 28 · AX-FIRST-CONTACT |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [x] **Phase 28 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 28 closure (independent peer re-audit)", 1)[1]
        _plan_rows = [ln for ln in read(
            "docs/project/01_Planejamento_e_Roadmap/"
            "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md"
        ).splitlines() if ln.startswith("- 12. Fase 28 ")]
        self.assertEqual(len(_plan_rows), 1)
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Encerramento da Fase 28", 1)[1]
        _verdict = read("docs/project/auditoria-fase28/AX-PHASE28-002_VEREDITO_PEER_R1.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_rows[0],
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 28 remains PLANNED", "27–29 remain")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("7338103", _text, _name)
        self.assertTrue(_readme_rows[0].startswith(
            "| 28 · AX-FIRST-CONTACT | Executable quickstart, typed receipts, semantic-SSA examples | ✅ CLOSED_VERIFIED"))
        self.assertIn("Fase 40 CLOSED_VERIFIED", _surfaces["STATUS_LINE"])
        self.assertIn("CLOSED_VERIFIED", _surfaces["GOV"])
        # The archived verdict quotes the stale phrases it imposed as
        # mandatory corrections; it is evidence, not a current claim.
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("7338103d46ce3e9a419f85e536a15f20e19a4bd5", _verdict)
        self.assertIn("100755", _verdict)


if __name__ == "__main__":
    unittest.main()
