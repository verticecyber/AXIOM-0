import hashlib
import importlib.util
import json
import sys
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[2]
import tomllib as _tomllib_module
_EXPECTED_VERSION = _tomllib_module.load(open(ROOT / "pyproject.toml", "rb"))["project"]["version"]
from axiomc import __release_stage__ as _RELEASE_STAGE
_EXPECTED_STAGE_SUFFIX = " ".join(_RELEASE_STAGE.split()[1:])

DOCS = ROOT / "docs"
SITE = DOCS / "documentacao"
PAGE_BASE = "https://verticecyber.github.io/AXIOM-0"


class TestPhase37AgentMode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((DOCS / "agent-index.json").read_text(encoding="utf-8"))
        cls.entries = cls.index["documents"]

    def test_phase37_status_is_synchronized_across_live_surfaces(self):
        plan_files = list((ROOT / "docs" / "project").glob("01_Planejamento_e_Roadmap/AX-PLAN-001*.md"))
        self.assertEqual(len(plan_files), 1)
        plan = plan_files[0].read_text(encoding="utf-8")
        self.assertIn("## Fase 37: AX-AGENT-MODE", plan)
        plan_tail = plan.split("## Fase 37: AX-AGENT-MODE", 1)[1]
        self.assertIn("CLOSED_VERIFIED", plan_tail)
        surfaces = [
            ROOT / "README.md",
            ROOT / "REMEDIATION_STATUS_v0.9.0-alpha.md",
            ROOT / "AGENTS.md",
            ROOT / "docs" / "project" / "SITE_BLUEPRINT.md",
            ROOT / "docs" / "project" / "00_Governanca_e_Auditoria" / "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md",
            DOCS / "study" / "status.html",
            DOCS / "llms.txt",
            ROOT / "llms.txt",
        ]
        for path in surfaces:
            text = path.read_text(encoding="utf-8")
            self.assertIn("CLOSED_VERIFIED", text, str(path))
            if "AX-GOV-001" in path.name:
                # Historical delivery notes legitimately record the
                # F37 READY state at delivery time; the CLOSING note
                # (tail) must carry the promoted status instead.
                tail = text.split("Nota de Fechamento da Fase 37", 1)[-1]
                self.assertIn("CLOSED_VERIFIED", tail, str(path))
                continue
            self.assertNotIn("Fase 37 READY_FOR_REAUDIT", text, str(path))
            self.assertNotIn("Phase 37 `PLANNED`", text, str(path))
            self.assertNotIn("Phase 37 READY_FOR_REAUDIT", text, str(path))

    def test_manifest_schema_paths_hashes_and_counts(self):
        self.assertEqual(self.index["schema_version"], 1)
        self.assertEqual(self.index["metadata"]["project"], "AXIOM-0")
        self.assertEqual(self.index["metadata"]["phase_status"]["37"], "CLOSED_VERIFIED")
        self.assertEqual(len(self.entries), self.index["counts"]["total"])
        self.assertEqual(len([e for e in self.entries if e["surface"] == "examples"]), 30)
        self.assertEqual(len({e["md_path"] for e in self.entries if e["surface"] == "examples"}), 30)
        for entry in self.entries:
            for field in ("id", "title", "surface", "tier", "lang", "html_path",
                          "md_path", "source_repo_path", "bytes_md",
                          "approx_tokens_md", "sha256_md", "headings"):
                self.assertIn(field, entry, entry.get("id"))
            self.assertIn(entry["surface"], ("study", "documentacao", "examples"))
            self.assertIn(entry["tier"], ("normative", "reference", "example", "archive"))
            self.assertIn(entry["lang"], ("en", "pt"))
            self.assertFalse(entry["html_path"].startswith("/"), entry["id"])
            self.assertFalse(entry["md_path"].startswith("/"), entry["id"])
            md = DOCS / entry["md_path"]
            html = DOCS / entry["html_path"]
            self.assertTrue(md.is_file(), entry["id"])
            self.assertTrue(html.is_file(), entry["id"])
            self.assertTrue((ROOT / entry["source_repo_path"]).is_file(), entry["id"])
            data = md.read_bytes()
            self.assertEqual(len(data), entry["bytes_md"], entry["id"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256_md"], entry["id"])
            self.assertEqual(entry["approx_tokens_md"],
                             (len(data.decode("utf-8")) + 3) // 4, entry["id"])
        self.assertEqual(self.index["counts"]["examples"], 30)
        self.assertGreater(self.index["counts"]["archive"], 0)
        self.assertGreater(self.index["counts"]["reference"], 0)

    def test_every_content_page_has_a_resolving_markdown_alternate(self):
        pages = [DOCS / "index.html"]
        pages.extend(p for p in SITE.rglob("*.html") if p.name != "404.html")
        # study/index.html is a meta-refresh redirect to overview.html, not content.
        pages.extend(p for p in (DOCS / "study").glob("*.html")
                      if p.name != "index.html")
        checked = 0
        for page in sorted(pages):
            text = page.read_text(encoding="utf-8")
            match = re.search(
                r'<link rel="alternate" type="text/markdown" href="([^"]+)"',
                text)
            self.assertIsNotNone(match, str(page))
            self.assertIn('class="agent-mode', text, str(page))
            self.assertIn("aria-label=", text, str(page))
            self.assertIn("name=\"viewport\"", text, str(page))
            href = urllib.parse.urlparse(match.group(1))
            self.assertFalse(href.scheme or href.netloc, str(page))
            target = (page.parent / urllib.parse.unquote(href.path)).resolve()
            self.assertTrue(target.is_file(), f"{page}: alternate missing {target}")
            checked += 1
            for css_href in re.findall(r"<link rel=\"stylesheet\" href=\"([^\"]*agent-mode\.css)\"", text):
                css_url = urllib.parse.urlparse(css_href)
                self.assertFalse(css_url.scheme or css_url.netloc, str(page))
                css_target = (page.parent / urllib.parse.unquote(css_url.path)).resolve()
                self.assertTrue(css_target.is_file(), f"{page}: agent stylesheet missing {css_target}")
        self.assertEqual(checked, len(pages))
        self.assertGreaterEqual(checked, 250)

    def test_manifest_and_markdown_internal_links_resolve(self):
        checked = 0
        broken = []
        fence = chr(96) * 3
        for entry in self.entries:
            md = DOCS / entry["md_path"]
            in_fence = False
            for line in md.read_text(encoding="utf-8").splitlines():
                if line.lstrip().startswith(fence):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                line = re.sub(chr(96) + r"+.*?" + chr(96) + r"+", "", line)
                for match in re.finditer(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+[^)]*)?\)", line):
                    raw = match.group(1).strip("<>")
                    parsed = urllib.parse.urlsplit(raw)
                    if not parsed.path:
                        continue
                    if "/" not in parsed.path and not pathlib.PurePosixPath(parsed.path).suffix:
                        continue
                    if parsed.scheme or parsed.netloc:
                        if parsed.netloc == "verticecyber.github.io" and parsed.path.startswith("/AXIOM-0/"):
                            rel = urllib.parse.unquote(parsed.path[len("/AXIOM-0/"):])
                            target = DOCS / rel
                        else:
                            continue
                    else:
                        target = (md.parent / urllib.parse.unquote(parsed.path)).resolve()
                    checked += 1
                    candidates = [target]
                    if target.is_dir():
                        candidates.extend((target / "index.md", target / "index.html"))
                    elif not target.suffix:
                        candidates.extend((target.with_suffix(".md"), target.with_suffix(".html"),
                                           target / "index.md", target / "index.html"))
                    if not any(candidate.is_file() for candidate in candidates):
                        broken.append((str(md.relative_to(ROOT)), raw))
        # Floor counts genuine content links only: study-mirror pager
        # chrome (glued [Previous]/[Next] links) is stripped by the
        # round-2 mirror-quality fix and no longer inflates this.
        self.assertGreaterEqual(checked, 10)
        self.assertEqual(broken, [], f"broken Markdown links: {broken[:12]}")

    def test_router_copies_identical_and_all_pages_urls_exist(self):
        copies = [ROOT / "llms.txt", DOCS / "llms.txt", SITE / "llms.txt"]
        self.assertEqual(copies[0].read_bytes(), copies[1].read_bytes())
        self.assertEqual(copies[1].read_bytes(), copies[2].read_bytes())
        text = copies[0].read_text(encoding="utf-8")
        for target in ("agent-index.json", "llms-normative.txt",
                       "https://verticecyber.github.io/AXIOM-0/study/overview.md",
                       "documentacao/llms.txt", "axiom negotiate"):
            self.assertIn(target, text)
        page_urls = re.findall(
            r"https://verticecyber\.github\.io/AXIOM-0/[^\s;]+", text)
        checked = 0
        broken = []
        for url in page_urls:
            url = url.rstrip(".,")
            parsed = urllib.parse.urlsplit(url)
            rel = urllib.parse.unquote(parsed.path.removeprefix("/AXIOM-0/"))
            target = DOCS / rel
            if target.is_dir() or parsed.path.endswith("/"):
                exists = (target / "index.html").is_file() or (target / "index.md").is_file()
            else:
                exists = target.is_file()
            checked += 1
            if not exists:
                broken.append(url)
        self.assertGreaterEqual(checked, 36)
        self.assertEqual(broken, [], f"unserved Pages URLs: {broken[:10]}")

    def test_generated_text_has_no_html_chrome(self):
        # Real chrome tags only: historical verdicts QUOTE "<script"
        # in prose; that is text, not markup. Anchor the ban at tag
        # starts followed by space/GT so quoted mentions pass.
        banned = (b"<nav ", b"<nav>", b"<header", b"<footer",
                  b'<script src="', b"<script>", b"<style", b"md-sidebar",
                  b"md-search")
        files = [DOCS / entry["md_path"] for entry in self.entries]
        files += [DOCS / "llms-normative.txt", ROOT / "llms.txt"]
        for path in files:
            data = path.read_bytes().lower()
            for token in banned:
                self.assertNotIn(token.lower(), data, str(path))
        self.assertLess((ROOT / "llms.txt").stat().st_size, 12_000)

    def test_normative_bundle_contains_study_and_all_examples_without_archive(self):
        bundle_bytes = (DOCS / "llms-normative.txt").read_bytes()
        bundle = bundle_bytes.decode("utf-8")
        manifest = json.loads((ROOT / "examples/casos_de_uso/manifest.json").read_text(encoding="utf-8"))
        study = [entry for entry in self.entries if entry["surface"] == "study"]
        self.assertGreaterEqual(len(study), 13)
        for entry in study:
            source = (DOCS / entry["md_path"]).read_bytes()
            self.assertIn(source, bundle_bytes, entry["id"])
        for case in manifest["cases"]:
            source = (ROOT / "examples/casos_de_uso" / case["file"]).read_bytes()
            self.assertIn(source, bundle_bytes, case["file"])
        self.assertNotIn("=== DOC: arquivo-", bundle)
        self.assertLess(len(bundle_bytes), 2_000_000)

    def test_examples_match_source_byte_for_byte_in_each_markdown(self):
        fence = bytes([96]) * 3
        for entry in (e for e in self.entries if e["surface"] == "examples"):
            source = (ROOT / entry["source_repo_path"]).read_bytes()
            mirror = (DOCS / entry["md_path"]).read_bytes()
            prefix = fence + b"axiom\n"
            start = mirror.index(prefix) + len(prefix)
            end = mirror.index(fence + b"\n", start)
            self.assertEqual(mirror[start:end], source, entry["id"])

    def test_agent_controls_are_progressive_and_javascript_copies_real_text(self):
        js_path = DOCS / "agent-mode.js"
        css = (DOCS / "agent-mode.css").read_text(encoding="utf-8")
        self.assertIn("@media(max-width:600px)", css)
        self.assertIn("flex-wrap:wrap", css)
        page = (SITE / "agent-mode" / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-agent-copy-value=', page)
        self.assertIn('data-agent-copy="index.md"', page)
        self.assertIn('aria-live="polite"', page)
        self.assertIn("hidden>", page)
        node = shutil.which("node")
        self.assertTrue(node, "Node is required for the Phase 37 copy smoke test")
        harness = r"""
const fs = require("fs");
const assert = require("assert");
const handlers = {};
const copied = [];
let onNavigate;
const statusValue = {textContent: ""};
const statusMarkdown = {textContent: ""};
const valueButton = {hidden: true, dataset: {agentCopyValue: "INSTRUCTION"}, parentElement: {querySelector: () => statusValue}};
const markdownButton = {hidden: true, dataset: {agentCopy: "index.md"}, parentElement: {querySelector: () => statusMarkdown}};
global.document = {
  addEventListener: (name, handler) => { handlers[name] = handler; },
  querySelectorAll: () => [valueButton, markdownButton]
};
Object.defineProperty(globalThis, "navigator", {
  configurable: true,
  value: {clipboard: {writeText: async value => { copied.push(value); }}}
});
global.document$ = {subscribe: handler => { onNavigate = handler; }};
global.fetch = async path => ({
  ok: true, text: async () => path === "avancado.md" ? "# NEW CHAPTER" : "# CLEAN MARKDOWN"
});
eval(fs.readFileSync(process.argv[1], "utf8"));
(async () => {
  handlers.DOMContentLoaded();
  assert.strictEqual(valueButton.hidden, false);
  assert.strictEqual(markdownButton.hidden, false);
  await handlers.click({target: {closest: () => valueButton}});
  await handlers.click({target: {closest: () => markdownButton}});
  assert.deepStrictEqual(copied, ["INSTRUCTION", "# CLEAN MARKDOWN"]);
  assert.strictEqual(statusValue.textContent, "Copied.");
  assert.strictEqual(statusMarkdown.textContent, "Copied.");
  const nextButton = {
    hidden: true, dataset: {agentCopy: "avancado.md"}, parentElement: {querySelector: () => null}
  };
  global.document.querySelectorAll = () => [nextButton];
  onNavigate();
  assert.strictEqual(nextButton.hidden, false);
  await handlers.click({target: {closest: () => nextButton}});
  assert.deepStrictEqual(copied, ["INSTRUCTION", "# CLEAN MARKDOWN", "# NEW CHAPTER"]);
})().then(() => process.exit(0)).catch(error => { console.error(error); process.exit(1); });
"""
        result = subprocess.run([node, "-e", harness, str(js_path)],
                                capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_study_pages_carry_exactly_one_agent_injection(self):
        # BF37-PEER-01: the study mirror generator must be idempotent
        # — exactly one alternate link, one agent-mode.css link and
        # one agent-mode nav/script per study page, any number of runs.
        for page in sorted((DOCS / "study").glob("*.html")):
            if page.name == "index.html":
                continue
            text = page.read_text(encoding="utf-8")
            self.assertEqual(text.count("agent-mode.css"), 1, page.name)
            self.assertEqual(text.count('rel="alternate" type="text/markdown"'), 1, page.name)
            self.assertEqual(text.count('class="agent-mode '), 1, page.name)
            self.assertEqual(text.count("agent-mode.js"), 1, page.name)

    def test_builder_twice_leaves_tree_clean(self):
        # BF37-PEER-01/02: running the builder twice over the
        # committed tree must be a no-op (idempotent injections and
        # a sitemap already dated from the published base).
        import os

        def _snapshot():
            out = {}
            for root, dirs, files in os.walk(ROOT):
                rel_root = os.path.relpath(root, ROOT)
                dirs[:] = [d for d in dirs
                           if d not in (".git", ".docs-build", ".venv", "__pycache__")]
                for fn in files:
                    if fn.endswith((".html", ".md", ".txt", ".json", ".css", ".js", ".xml")):
                        p = os.path.join(root, fn)
                        with open(p, "rb") as fh:
                            out[os.path.relpath(p, ROOT)] = fh.read()
            return out

        before = _snapshot()
        builder = str(ROOT / "scripts" / "build_documentacao.py")
        env = dict(os.environ)
        proc = subprocess.run(
            [sys.executable, builder],
            capture_output=True, text=True, timeout=600, cwd=str(ROOT), env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        after = _snapshot()
        drift = sorted(k for k in set(before) | set(after)
                       if before.get(k) != after.get(k))
        self.assertEqual(drift, [], f"builder not idempotent; drifted: {drift[:10]}")
        proc = subprocess.run(
            [sys.executable, builder],
            capture_output=True, text=True, timeout=600, cwd=str(ROOT), env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertEqual(_snapshot(), after)

    # ---- Adoption-friction round (22 Dec evaluation) permanent gates

    def test_both_agent_index_copies_identical_and_resolve_from_pages_root(self):
        # The documentacao-mount copy must not use mount-relative
        # paths: both copies are byte-identical and every
        # html_path/md_path resolves under the Pages root (docs/).
        root_copy = (DOCS / "agent-index.json").read_bytes()
        doc_copy = (SITE / "agent-index.json").read_bytes()
        self.assertEqual(root_copy, doc_copy)
        doc = json.loads(doc_copy.decode("utf-8"))
        self.assertEqual(doc["metadata"]["paths_relative_to"],
                         "docs/ (GitHub Pages root /AXIOM-0/)")
        for entry in doc["documents"]:
            self.assertTrue((DOCS / entry["html_path"]).is_file(), entry["id"])
            self.assertTrue((DOCS / entry["md_path"]).is_file(), entry["id"])
            self.assertFalse(entry["md_path"].startswith("../"), entry["id"])

    def test_canonical_status_ledger_agrees_across_locked_surfaces(self):
        index = self.index
        canonical = index["metadata"]["canonical_status"]
        self.assertEqual(canonical["version"], f"{_EXPECTED_VERSION} ({_EXPECTED_STAGE_SUFFIX})")
        agents_heading = (ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()[0]
        self.assertNotIn("0.9.0-alpha (0.9.0a1)", agents_heading)
        for surface, obsolete in (
            (ROOT / "README.md", "Research preview — v0.9.0-alpha"),
            (DOCS / "index.html", "Research preview · v0.9.0-alpha"),
            (ROOT / "llms.txt", "0.9.0-alpha, do checkout"),
            (ROOT / "pyproject.toml", "0.9.0-alpha Research Preview"),
        ):
            self.assertNotIn(obsolete, surface.read_text(encoding="utf-8"))
        self.assertIn(f"Local release candidate · {_EXPECTED_VERSION}",
                      (DOCS / "index.html").read_text(encoding="utf-8"))
        self.assertNotIn("Fase 44 PLANNED", (ROOT / "llms.txt").read_text(encoding="utf-8"))
        remediation = (ROOT / "REMEDIATION_STATUS_v0.9.0-alpha.md").read_text(encoding="utf-8")
        study_status = (DOCS / "study" / "status.html").read_text(encoding="utf-8")

        def locked_ok(text):
            return ("CLOSED_VERIFIED" in text
                    and "Phase 37 READY_FOR_REAUDIT" not in text
                    and "Phase 37 `READY_FOR_REAUDIT`" not in text
                    and "Fase 37 READY_FOR_REAUDIT" not in text
                    and "Phase 37 `PLANNED`" not in text)

        # AGENTS.md is a locked surface, same as the others.
        surfaces = {
            "AGENTS.md": (ROOT / "AGENTS.md").read_text(encoding="utf-8"),
            "REMEDIATION": remediation,
            "study/status.html": study_status,
            "llms.txt root": (ROOT / "llms.txt").read_text(encoding="utf-8"),
        }
        for name, text in surfaces.items():
            self.assertTrue(locked_ok(text), name)
        # Mutation counterproof: the gate predicate must REJECT a
        # drifted AGENTS.md (the exact friction the evaluation found).
        mutated_agents = surfaces["AGENTS.md"].replace(
            "Phases 17-39 `CLOSED_VERIFIED`", "Phase 37 `READY_FOR_REAUDIT`")
        self.assertNotEqual(mutated_agents, surfaces["AGENTS.md"])
        self.assertFalse(locked_ok(mutated_agents))
        # Validate each table row, not just the summary under the table.
        study_md = (DOCS / "study" / "status.md").read_text(encoding="utf-8")
        study_rows = {
            int(match[1]): [cell.strip() for cell in match[0].split("|")[1:-1]]
            for match in re.finditer(r"(?m)^\| (\d+)\b[^\n]+ \|$", study_md)
        }
        for row in canonical["phases"]:
            _, _, commit, closed, state = study_rows[row["phase"]]
            if row["status"] == "CLOSED_VERIFIED":
                self.assertTrue(state.startswith("Closed (Verified)"), row)
            if row["commit"]:
                self.assertIn(row["commit"][:8], commit, row)
            if row["closed"]:
                self.assertEqual(row["closed"], closed, row)
            self.assertEqual(index["metadata"]["phase_status"][str(row["phase"])],
                             row["status"], row)
            if row["commit"]:
                self.assertIn(row["commit"], remediation, row)
                self.assertIn(row["commit"][:8], study_status, row)
            if row["closed"]:
                self.assertIn(row["closed"], remediation, row)
        self.assertEqual(index["metadata"]["phase_status"]["39"], "CLOSED_VERIFIED")
        self.assertEqual(index["metadata"]["phase_status"]["40"], "CLOSED_VERIFIED")
        self.assertEqual(index["metadata"]["phase_status"]["41"], "CLOSED_VERIFIED")
        self.assertEqual(index["metadata"]["phase_status"]["42"], "CLOSED_VERIFIED")
        self.assertEqual(index["metadata"]["phase_status"]["43"], "CLOSED_VERIFIED")
        self.assertEqual(index["metadata"]["phase_status"]["44"], "CLOSED_VERIFIED")
        phase44 = next(row for row in canonical["phases"] if row["phase"] == 44)
        agent_mirror = (SITE / "agentes" / "agents" / "index.md").read_text(encoding="utf-8")
        bundle = (DOCS / "llms-normative.txt").read_text(encoding="utf-8")
        for surface in (surfaces["AGENTS.md"], agent_mirror, bundle):
            opening = next(line for line in surface.splitlines() if line.startswith("Status: Phases 17-39"))
            self.assertIn("Phase 44 is " + chr(96) + phase44["status"] + chr(96), opening)
            self.assertIn(phase44["commit"], opening)
            self.assertIn(phase44["closed"], opening)
            self.assertNotRegex(opening, r"(?i)Phase 44[^.]*PLANNED")
        self.assertIn("125a3c0d", study_status)
        self.assertIn("59123bd4", study_status)
        self.assertIn("CLOSED_VERIFIED; Phase 40 is CLOSED_VERIFIED", study_status)
        self.assertIn("Phase 41 is CLOSED_VERIFIED.", study_status)
        self.assertIn("Phase 42 is CLOSED_VERIFIED.", study_status)
        self.assertIn("Phase 43 is CLOSED_VERIFIED", study_status)
        self.assertIn("Phase 44 is CLOSED_VERIFIED.", study_status)
        router = (DOCS / "llms.txt").read_text(encoding="utf-8")
        self.assertIn(f"Status: {index['status']}", router)
        self.assertNotRegex(router, r"(?i)(?:Phase|Fase) 44 PLANNED")
        self.assertIn("/study/quickstart.html#first-capsule", router)
        self.assertIn("/study/quickstart.html#documentation-gate", router)
        self.assertNotIn("Phase 37 (AX-AGENT-MODE) is READY_FOR_REAUDIT", study_status)
        # Embedded search corpus must not carry the stale status text.
        site_js = (DOCS / "study" / "site.js").read_text(encoding="utf-8")
        self.assertIn("Phase 42 is CLOSED_VERIFIED.", site_js)
        self.assertIn("Phase 43 is CLOSED_VERIFIED", site_js)
        self.assertIn("Phase 44 is CLOSED_VERIFIED.", site_js)
        index_line = site_js.splitlines()[0].removeprefix("const INDEX = ").removesuffix(";")
        search_status = next(entry for entry in json.loads(index_line) if entry["slug"] == "status")
        self.assertEqual(search_status["body"], " ".join(study_md.split("---", 2)[2].split()))
        self.assertNotIn("corrective round 3 in progress", site_js)
        self.assertNotIn("Fuzz requires an output property Planned", site_js)
        self.assertIn("59123bd4", site_js)

    def test_agent_mode_page_instruction_visible_and_surfaces_declared(self):
        page = (SITE / "agent-mode" / "index.html").read_text(encoding="utf-8")
        instruction = ("Base canônica: https://verticecyber.github.io/AXIOM-0/ "
                       "(llms.txt: https://verticecyber.github.io/AXIOM-0/llms.txt;")
        # The instruction is visible, selectable text — not only a
        # hidden copy-button payload.
        self.assertIn(f'<pre class="agent-mode-instruction"><code>{instruction}', page)
        self.assertIn("/study/", page)
        self.assertIn("/documentacao/", page)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        for needle in ("/study/quickstart.html", "/study/quickstart.md",
                       "Playground", _EXPECTED_VERSION, "@extern"):
            self.assertIn(needle, llms)
        # Dead route labels from the evaluation must never return.
        self.assertNotIn("agentes-quickstart", llms)
        self.assertNotIn("agent-manual", llms)
        self.assertNotIn("agentes-quickstart", page)
        self.assertNotIn("agent-manual", page)

    def test_quickstart_expected_outputs_match_executed_reality(self):
        def run_cli(*args):
            return subprocess.run(
                [sys.executable, "-m", "axiomc.cli", *args],
                cwd=str(ROOT), capture_output=True, text=True, timeout=120)

        pt_quick = (DOCS / "quickstart.md").read_text(encoding="utf-8")
        en_quick = (DOCS / "study" / "quickstart.html").read_text(encoding="utf-8")

        ok = run_cli("check", "examples/casos_de_uso/01_soma_limitada.ax", "--json")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn('"status": "PROVED"', ok.stdout)
        self.assertIn('"status": "PROVED"', pt_quick)
        self.assertIn("#h3_deeef012a7c114a003a5ecca2f64c2a1", pt_quick)

        bad = run_cli("check", "examples/casos_de_uso/08_soma_transbordante_rejeitada.ax", "--json")
        self.assertEqual(bad.returncode, 1, bad.stderr)
        self.assertIn('"status": "PARTIAL_REJECTED"', bad.stdout)
        self.assertIn("PARTIAL_REJECTED", pt_quick)
        self.assertIn("6899514627776313310", pt_quick)
        self.assertIn("REJECTED ✓  #soma_transbordante", en_quick)

        run = run_cli("run", "examples/casos_de_uso/01_soma_limitada.ax", "--ints", "40,2")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("OUTCOME:    OK(value=42, raw=42, err=NONE)", run.stdout)
        self.assertIn("OUTCOME:    OK(value=42, raw=42, err=NONE)", pt_quick)

        settle = run_cli("check", "examples/numeric_fuel_domains/finance_settlement.ax")
        self.assertEqual(settle.returncode, 0, settle.stderr)
        self.assertIn("#settle_vat_invoice", settle.stdout)
        self.assertIn("#settle_vat_invoice", en_quick)
        self.assertIn("OUTCOME:    OK(value=115.00", en_quick)

    def test_example_markdown_mirrors_have_no_sidebar_chrome(self):
        for entry in self.entries:
            if entry["surface"] != "examples":
                continue
            data = (DOCS / entry["md_path"]).read_bytes().lower()
            for token in (b"md-sidebar", b"<aside", b'class="side"',
                          b"what axiom-0 is", b"noscript-nav"):
                self.assertNotIn(token, data, entry["id"])

    # ---- Round 2 (adoption-friction) permanent gates

    def test_every_announced_link_resolves_and_mutation_fails_gate(self):
        from functools import lru_cache
        from html.parser import HTMLParser

        base = PAGE_BASE + "/"
        pages_origin = urllib.parse.urlsplit(base).netloc
        pages_prefix = urllib.parse.urlsplit(base).path

        @lru_cache(maxsize=None)
        def pages_url_ok(url):
            parsed = urllib.parse.urlsplit(url)
            if parsed.netloc != pages_origin or not parsed.path.startswith(pages_prefix):
                return True
            rel = urllib.parse.unquote(parsed.path.removeprefix(pages_prefix))
            target = DOCS / rel
            return target.is_file() or (target / "index.html").is_file()

        def href_ok(page_path, href):
            page_url = base + page_path.relative_to(DOCS).as_posix()
            resolved = urllib.parse.urljoin(page_url, href)
            return pages_url_ok(resolved.split("#", 1)[0])

        class PageHrefs(HTMLParser):
            def __init__(self):
                super().__init__()
                self.hrefs = []

            def handle_starttag(self, tag, attrs):
                self.hrefs.extend(value for key, value in attrs if key == "href" and value)

        def all_llms_urls_ok(text):
            urls = [u.rstrip(".,") for u in re.findall(
                r"https://verticecyber\.github\.io/AXIOM-0/[^\s;]+", text)]
            return urls, [u for u in urls if not pages_url_ok(u)]

        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        def assert_router_resolves(text):
            urls, broken = all_llms_urls_ok(text)
            self.assertGreaterEqual(len(urls), 36)
            self.assertEqual(broken, [], broken[:5])

        assert_router_resolves(llms)
        # Mutation counterproof: one mutated announced destination
        # must fail the same resolver (the /exemplos/ 404 class).
        mutated = llms.replace("exemplos/00-indice/", "exemplos/inexistente/")
        self.assertNotEqual(mutated, llms)
        with self.assertRaisesRegex(AssertionError, "exemplos/inexistente"):
            assert_router_resolves(mutated)

        # Agent-mode endpoints table (HTML + MD mirror) resolves.
        for page_rel in ("documentacao/agent-mode/index.html",
                         "documentacao/agent-mode/index.md"):
            page_path = DOCS / page_rel
            text = page_path.read_text(encoding="utf-8")
            hrefs = re.findall(r'href="([^"]+)"', text)
            hrefs += [m.group(1) for m in re.finditer(r"\]\(([^)]+)\)", text)]
            for href in hrefs:
                self.assertTrue(href_ok(page_path, href), f"{page_rel}: {href}")
        checked = 0
        for page_path in sorted(DOCS.rglob("*.html")):
            page = PageHrefs()
            page.feed(page_path.read_text(encoding="utf-8"))
            for href in page.hrefs:
                if href.startswith(("#", "mailto:", "tel:", "javascript:")):
                    continue
                checked += 1
                self.assertTrue(href_ok(page_path, href), f"{page_path}: {href}")
        self.assertGreater(checked, 80)
        # Section root that 404'd in the evaluation now resolves.
        self.assertTrue((SITE / "exemplos" / "index.html").is_file())
        self.assertTrue(pages_url_ok(
            "https://verticecyber.github.io/AXIOM-0/documentacao/exemplos/"))

    def test_canonical_endpoints_declared_and_mirrors_byte_identical(self):
        meta = self.index["metadata"]
        canon = meta["canonical_endpoints"]
        self.assertEqual(canon["llms_txt"],
                         "https://verticecyber.github.io/AXIOM-0/llms.txt")
        self.assertIn("byte-identical", canon["mirrors"])
        route = meta["agent_route"]
        self.assertEqual((route["canonical"], route["canonical_lang"]), ("/study/", "en"))
        self.assertEqual((route["archive"], route["archive_lang"]), ("/documentacao/", "pt"))
        self.assertIn("do not switch", route["language_switch"])
        # The same file comparison rejects a modified copy.
        def assert_mirror(canonical, mirror):
            self.assertTrue(canonical.read_bytes() == mirror.read_bytes(), mirror.name)

        with tempfile.TemporaryDirectory() as tmp:
            for name in ("llms.txt", "llms-normative.txt", "agent-index.json"):
                canonical, mirror = DOCS / name, SITE / name
                with self.subTest(endpoint=name):
                    assert_mirror(canonical, mirror)
                    mutated = pathlib.Path(tmp) / name
                    mutated.write_bytes(mirror.read_bytes() + b"\nMUTATED")
                    with self.assertRaisesRegex(AssertionError, re.escape(name)):
                        assert_mirror(canonical, mutated)
        # Copyable instruction carries the absolute base URL.
        page = (SITE / "agent-mode" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Base canônica: https://verticecyber.github.io/AXIOM-0/", page)
        self.assertIn("https://verticecyber.github.io/AXIOM-0/llms.txt", page)

    def test_index_metadata_names_token_estimator_and_counts_partition(self):
        meta = self.index["metadata"]
        est = meta["token_estimate"]
        self.assertIn("ceil(utf8_chars/4)", est["estimator"])
        self.assertIsNone(est["tokenizer"])
        self.assertIn("NOT a BPE tokenizer", est["note"])
        counts = self.index["counts"]
        total = counts["total"]
        self.assertEqual(counts["documentacao"] + counts["study"] + counts["examples"], total)
        self.assertEqual(counts["normative"] + counts["reference"] + counts["archive"] + counts["example"], total)
        self.assertIn("Two partitions", meta["counts_explained"])
        self.assertIn("Never sum surfaces+tiers", meta["counts_explained"])

    def test_markdown_mirrors_meet_minimum_quality_gate(self):
        fence = chr(96) * 3
        for entry in self.entries:
            data = (DOCS / entry["md_path"]).read_bytes()
            self.assertTrue(data.startswith(b"---\n"), entry["id"])
            for token in (b"[Previous", b"[Next", b"<nav", b"md-sidebar",
                          b"Normative3 min", b"noscript-nav"):
                self.assertNotIn(token, data, entry["id"])
            if entry["surface"] in ("study", "examples") or entry["id"] in ("landing", "agent-mode"):
                # Agent-facing mirrors must have balanced fences.
                # (Historical/documentacao corpus mirrors may quote
                # unbalanced fences from flattened legacy tables.)
                # Count fence LINES only: inline ``` is prose.
                fence_lines = [ln for ln in data.decode("utf-8").splitlines()
                               if ln.startswith(fence)]
                self.assertEqual(len(fence_lines) % 2, 0, entry["id"])
        # Study code blocks keep their line structure (no flattening).
        quick = (DOCS / "study" / "quickstart.md").read_text(encoding="utf-8")
        self.assertIn("\ngit clone --depth 1 https://github.com/verticecyber/AXIOM-0.git\n", quick)
        self.assertIn("# Quickstart\n", quick)

    def test_contract_mirror_and_bundle_keep_clauses_comparators_and_tables(self):
        md = (DOCS / "study" / "contracts.md").read_text(encoding="utf-8")
        for expected in (
            "`x > 0 AND x < 0`",
            "- POST ",
            "- INV ",
            "- TEST ",
            "| Tier | Means | May print PROVED |\n| --- | --- | --- |",
        ):
            self.assertIn(expected, md)
        bundle = (DOCS / "llms-normative.txt").read_text(encoding="utf-8")
        self.assertIn(md, bundle)
        self.assertIn("| Line | Role |\n| --- | --- |",
                      (DOCS / "study" / "capsule.md").read_text(encoding="utf-8"))
        self.assertIn("| Target | In 0.9.0-alpha | Do not assume |\n| --- | --- | --- |",
                      (DOCS / "study" / "backends.md").read_text(encoding="utf-8"))
        self.assertIn("| Phase | Scope | Audited commit | Closed | State |\n| --- | --- | --- | --- | --- |",
                      (DOCS / "study" / "status.md").read_text(encoding="utf-8"))
        agents = (DOCS / "study" / "agents.md").read_text(encoding="utf-8")
        for expected in ("accepted example (PT)", "Quickstart", "overflow example (PT)"):
            self.assertIn(f"[{expected}](", agents)

    def test_quickstart_measured_commit_venv_and_executed_primer_mcp(self):
        pin = "fc2d7e128b4e4f55d87d07bb8e231e7b2a772811"
        pt = (DOCS / "quickstart.md").read_text(encoding="utf-8")
        en = (DOCS / "study" / "quickstart.html").read_text(encoding="utf-8")
        for text in (pt, en):
            # The pin survives only as measured-at provenance:
            # no surface may instruct checking it out.
            self.assertIn(pin, text)
            self.assertNotIn("git checkout " + pin, text)
            self.assertIn("python3 -m venv .venv", text)
            self.assertIn("3.11", text)
            self.assertIn("requirements-f38-linux-x86_64-py311.lock", text)
            self.assertIn("Ran 23 tests", text)
        self.assertIn(">=3.11", pt)
        search_js = (DOCS / "study" / "site.js").read_bytes()
        index_line = search_js.decode("utf-8").splitlines()[0]
        prefix = "const INDEX = "
        self.assertTrue(index_line.startswith(prefix))
        index = json.loads(index_line[len(prefix):].removesuffix(";"))
        quickstart = next(item for item in index if item["slug"] == "quickstart")
        self.assertIn(pin, quickstart["body"])
        self.assertNotIn("git checkout " + pin, quickstart["body"])
        self.assertIn("Ran 23 tests", quickstart["body"])
        self.assertIn(f'"version": "{_EXPECTED_VERSION}"', quickstart["body"])
        self.assertNotIn('"version": "0.9.0a1"', quickstart["body"])
        status = next(item for item in index if item["slug"] == "status")
        self.assertIn(f"Status (v{_EXPECTED_VERSION})", status["body"])
        self.assertIn("44 · F44", status["body"])
        self.assertIn("`4b54b1c8` | 2026-12-30 | Closed (Verified)", status["body"])
        self.assertNotIn("Local dogfood and v1 technical decision — — Planned", status["body"])
        revision = hashlib.sha256(search_js).hexdigest()[:10]
        self.assertIn(f"site.js?v={revision}", en)

        # Execute the lesson as delivered to readers of both generated mirrors.
        mirrors = (DOCS / "study" / "quickstart.md",
                   DOCS / "documentacao" / "comece" / "quickstart" / "index.md")
        capsules = []
        for mirror in mirrors:
            lesson = mirror.read_text(encoding="utf-8")
            self.assertIn("bash scripts/check_documentacao.sh", lesson)
            self.assertIn("OK(value=408, raw=408, err=NONE)", lesson)
            capsules.append(lesson.split("cat > creditos.ax <<'AXIOM'\n", 1)[1].split("\nAXIOM\n", 1)[0])
        self.assertEqual(capsules[0], capsules[1])
        self.assertIn("creditos.ax", quickstart["body"])

        cli = [sys.executable, "-m", "axiomc.cli"]
        with tempfile.TemporaryDirectory() as temp:
            lesson = pathlib.Path(temp) / "creditos.ax"
            lesson.write_text(capsules[0] + "\n", encoding="utf-8")
            check = subprocess.run(cli + ["check", str(lesson), "--json"], cwd=ROOT,
                                   capture_output=True, text=True, timeout=60)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
            proof = json.loads(check.stdout)
            self.assertEqual((proof["status"], proof["assurance_kind"]), ("PROVED", "formal"))
            self.assertEqual(proof["capsules"][0]["tests_passed"], 3)
            self.assertEqual(proof["capsules"][0]["obligations"], 5)

            for arguments, value in (("2,3", 19), ("50,7", 407), ("51,0", 408)):
                run = subprocess.run(cli + ["run", str(lesson), "--ints", arguments], cwd=ROOT,
                                     capture_output=True, text=True, timeout=60)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertIn(f"OK(value={value}, raw={value}, err=NONE)", run.stdout)

            invalid = lesson.with_name("creditos-incorreto.ax")
            invalid.write_text(capsules[0].replace("OUT <= 407", "OUT <= 406") + "\n", encoding="utf-8")
            check = subprocess.run(cli + ["check", str(invalid)], cwd=ROOT,
                                   capture_output=True, text=True, timeout=60)
            self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
            for expected in ("STATUS:   REJECTED", "POST[0]", "{'lotes': 50, 'avulsos': 7}", "OUT = 407"):
                self.assertIn(expected, check.stdout)

        # Pinned commit stays an ancestor of HEAD (pin never dangles).
        anc = subprocess.run(
            ["git", "merge-base", "--is-ancestor", pin, "HEAD"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        self.assertEqual(anc.returncode, 0, anc.stderr)
        primer = subprocess.run(
            [sys.executable, "-m", "axiomc.cli", "primer"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(primer.returncode, 0, primer.stderr)
        first_line = primer.stdout.splitlines()[0]
        self.assertIn(first_line, pt)
        self.assertIn(first_line, en)
        mcp = subprocess.run(
            [sys.executable, "-m", "axiomc.cli", "mcp"],
            cwd=str(ROOT), input='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n',
            capture_output=True, text=True, timeout=120)
        self.assertEqual(mcp.returncode, 0, mcp.stderr)
        _server_info = f'"serverInfo": {{"name": "axiom-mcp", "version": "{_EXPECTED_VERSION}"}}'
        self.assertIn(_server_info, mcp.stdout)
        self.assertIn(_server_info, pt)
        self.assertIn(_server_info, en)

    def test_generator_is_deterministic_in_two_clean_project_trees(self):
        spec = importlib.util.spec_from_file_location(
            "phase37_agent_mode_determinism", ROOT / "scripts/agent_mode.py")
        agent_mode = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(agent_mode)
        snapshots = []
        original_root = agent_mode.ROOT
        try:
            with tempfile.TemporaryDirectory() as temp:
                temp_root = pathlib.Path(temp)
                for number in (1, 2):
                    project = temp_root / f"project-{number}"
                    docs = project / "docs"
                    study = docs / "study"
                    examples = project / "examples" / "casos_de_uso"
                    output = docs / "documentacao"
                    study.mkdir(parents=True)
                    (project / "pyproject.toml").write_bytes((original_root / "pyproject.toml").read_bytes())
                    examples.mkdir(parents=True)
                    output.mkdir(parents=True)
                    (study / "overview.html").write_text(
                        '<html><head></head><body><aside class="side"><p class="kicker">Start</p>'
                        '<a href="overview.html">Study</a></aside><main><h1>Study</h1>'
                        '<div class="body"><p>Manual.</p></div></main>'
                        '<script src="site.js?v=bad"></script></body></html>', encoding="utf-8")
                    (study / "site.js").write_text("const INDEX = [];\n", encoding="utf-8")
                    (examples / "one.ax").write_bytes(b"MODULE One\n")
                    (examples / "manifest.json").write_text(json.dumps({
                        "cases": [{"id": "01", "file": "one.ax", "title": "One",
                                   "expected": "PROVED", "group": "test", "points": ["one"]}]
                    }), encoding="utf-8")
                    (output / "index.html").write_text(
                        '<html><head></head><body><article class="md-content__inner md-typeset">'
                        '<h1>Guide</h1><p>Text.</p></article></body></html>', encoding="utf-8")
                    (docs / "guide.md").write_text("# Guide\n", encoding="utf-8")
                    agent_mode.ROOT = project
                    agent_mode.run(output, [{"dst": "index.html", "src": "docs/guide.md",
                                             "title": "Guide"}],
                                   "Fases 17-36 CLOSED_VERIFIED; Fase 37 READY_FOR_REAUDIT")
                    snapshot = {}
                    for path in sorted(project.rglob("*")):
                        if path.is_file() and "__pycache__" not in path.parts:
                            snapshot[path.relative_to(project).as_posix()] = path.read_bytes()
                    snapshots.append(snapshot)
        finally:
            agent_mode.ROOT = original_root
        self.assertEqual(snapshots[0].keys(), snapshots[1].keys())
        self.assertEqual(snapshots[0], snapshots[1])
        self.assertIn(b'"body":"Manual."', snapshots[0]["docs/study/site.js"])


if __name__ == "__main__":
    unittest.main()
