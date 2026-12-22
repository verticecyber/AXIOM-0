"""Phase 5 Packaging, Out-of-Tree Wheel Install, OSS Governance & 100% English Audit Suite."""
import json, os, re, shutil, subprocess, sys, tempfile, unittest, zipfile
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

class TestAxiomPhase5Packaging(unittest.TestCase):
    def test_01_build_wheel_and_verify_bundled_runtime_and_grammar(self):
        tmp_build = tempfile.mkdtemp(prefix="axiom_whl_build_")
        dist_dir = os.path.join(tmp_build, "dist")
        try:
            subprocess.run([sys.executable, "-B", "setup.py", "bdist_wheel", "--dist-dir", dist_dir], cwd=REPO_ROOT, check=True, capture_output=True, text=True)
            wheels = [f for f in os.listdir(dist_dir) if f.endswith(".whl")]
            self.assertEqual(len(wheels), 1)
            with zipfile.ZipFile(os.path.join(dist_dir, wheels[0]), "r") as zf:
                names = zf.namelist()
                self.assertTrue(any(n.endswith("axiomc/data/axiom_rt.h") for n in names))
                self.assertTrue(any(n.endswith("axiomc/data/AXIOM_PRIMER.txt") for n in names))
                self.assertTrue(any(n.endswith("axiomc/data/axiom0_v0.1.gbnf") for n in names))
            print(f"\n  [WHEEL BUILD] Built {wheels[0]} with bundled C11 runtime + Primer + GBNF ✓")
        finally:
            shutil.rmtree(tmp_build, ignore_errors=True)
            shutil.rmtree(os.path.join(REPO_ROOT, "build"), ignore_errors=True)
            shutil.rmtree(os.path.join(REPO_ROOT, "axiom0.egg-info"), ignore_errors=True)

    def test_02_out_of_tree_wheel_install_and_cli_execution(self):
        tmp_ws = tempfile.mkdtemp(prefix="axiom_out_of_tree_")
        dist_dir, site_dir, work_dir = os.path.join(tmp_ws, "dist"), os.path.join(tmp_ws, "site_pkgs"), os.path.join(tmp_ws, "ext_dir")
        os.makedirs(site_dir, exist_ok=True); os.makedirs(work_dir, exist_ok=True)
        try:
            subprocess.run([sys.executable, "-B", "setup.py", "bdist_wheel", "--dist-dir", dist_dir], cwd=REPO_ROOT, check=True, capture_output=True, text=True)
            whl_path = os.path.join(dist_dir, [f for f in os.listdir(dist_dir) if f.endswith(".whl")][0])
            with zipfile.ZipFile(whl_path, "r") as zf: zf.extractall(site_dir)
            sample_ax = os.path.join(work_dir, "mini.ax")
            with open(sample_ax, "w", encoding="utf-8") as _sf:
                _sf.write("!AXIOM v0.1 @core\n@node #double_clamp\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms, Mem<=4KB]\n  SPEC:\n    PRE: x >= 0 AND x <= 500\n    POST: OUT >= 0 AND OUT <= 1000\n    TEST: [210] => 420\n  BODY:\n    %0 = GUARD (x >= 0 AND x <= 500) ELSE RET 0\n    %1 = MUL [x, 2]\n    RET %1\n")
            env_oot = {**os.environ, "PYTHONPATH": site_dir, "PYTHONDONTWRITEBYTECODE": "1"}
            self.assertEqual(json.loads(subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "check", sample_ax, "--json"], cwd=work_dir, env=env_oot, capture_output=True, text=True, check=True).stdout)["status"], "PROVED")
            self.assertIn("OK(value=420, raw=420, err=NONE)", subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "run", sample_ax, "--ints", "210"], cwd=work_dir, env=env_oot, capture_output=True, text=True, check=True).stdout)
            print("  [OUT-OF-TREE] Installed 0.9.0a0 `.whl` outside repo -> `check --json` & C11 `run` (value=420) ✓")
        finally:
            shutil.rmtree(tmp_ws, ignore_errors=True)
            shutil.rmtree(os.path.join(REPO_ROOT, "build"), ignore_errors=True)
            shutil.rmtree(os.path.join(REPO_ROOT, "axiom0.egg-info"), ignore_errors=True)

    def test_03_oss_governance_and_100pct_english_audit(self):
        pt_markers = re.compile(r"\b(PROVADO|FORMALMENTE|REQUER|NÃO|Relatório|Rascunho|Especificação)\b")
        scanned = 0
        for root, dirs, files in os.walk(REPO_ROOT):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "build", "dist", ".git")]
            # Phase 26 corrective BF26-02: only the ROOT generated mkdocs
            # staging (.docs-build/ at repo root, build output like
            # build/dist) is excluded — never a nested .docs-build.
            if os.path.relpath(root, REPO_ROOT) == ".":
                dirs[:] = [d for d in dirs if d != ".docs-build"]
            # Phase 20 r4: docs/project/ is the historical PT-BR project
            # archive (governance, audit trail, phase reports). The 100%
            # English audit scopes code + normative docs, not the archive.
            if os.path.relpath(root, REPO_ROOT).split(os.sep)[:2] == ["docs", "project"]:
                dirs[:] = []
                continue
            # F37 emits a multilingual Markdown mirror tree; language is
            # declared per entry in agent-index.json, so it is not source text
            # for the repository-wide English-source audit.
            if os.path.relpath(root, REPO_ROOT) == os.path.join("docs", "documentacao"):
                dirs[:] = []
                continue
            for fn in files:
                if fn == "llms-normative.txt":
                    continue
                if fn.endswith((".py", ".h", ".md", ".txt", ".yml", ".toml", ".gbnf")) and fn != "test_phase5_packaging_suite.py":
                    with open(os.path.join(root, fn), "r", encoding="utf-8") as _af:
                        self.assertIsNone(pt_markers.search(_af.read()), f"Non-English token in {fn}")
                    scanned += 1
        print(f"  [100% ENGLISH] Audited {scanned} repository files — 0 non-English strings found ✓")
