"""Phase 36 (AX-SITE-TRUTH-AND-AI-FIRST): the generated site tells one
truth — no broken raw/master links, no releases/latest fetch, a
compact status bar instead of the 6KB banner, working search tokens,
highlighted .ax blocks with byte-identical text, badges, one <h1>
per page, and the generated AI-only llms.txt index.
"""
import html as _html
import json
import os
import re
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

SITE_DIR = os.path.join(REPO_ROOT, "docs", "documentacao")
from pathlib import Path as _Path
SITE_DIR_PATH = _Path(SITE_DIR)
EXAMPLES_DIR = os.path.join(REPO_ROOT, "examples", "casos_de_uso")


def _html_pages():
    out = []
    for dirpath, _dirs, files in os.walk(SITE_DIR):
        for name in files:
            if name.endswith(".html"):
                out.append(os.path.join(dirpath, name))
    return sorted(out)


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class TestPhase36SiteTruth(unittest.TestCase):
    def test_no_broken_master_links_or_github_api_fetch(self):
        pages = _html_pages()
        self.assertGreater(len(pages), 200)
        for page in pages:
            text = _read(page)
            # No broken LINK to the nonexistent master branch escapes;
            # a historical mention in prose (PLAN describing the fix)
            # is text, not an href, and stays.
            self.assertNotIn('href="https://github.com/verticecyber/AXIOM-0/raw/master', text, page)
            self.assertNotIn('href="https://raw.githubusercontent.com/verticecyber/AXIOM-0/master', text, page)
            # Real artifacts only: a prose mention in the PLAN (code
            # element describing the fix) is not the attribute/fetch.
            self.assertNotIn('<div data-md-component="source">', text, page)
            self.assertNotIn('data-md-component="source" data-md-state=', text, page)
            self.assertNotIn("api.github.com/repos/verticecyber/AXIOM-0/releases", text, page)

    def test_compact_status_bar_everywhere_and_small(self):
        for page in _html_pages():
            text = _read(page)
            self.assertIn('class="ax-status-bar"', text, page)
            m = re.search(r'<div class="ax-status-bar".*?</div>', text, re.S)
            self.assertIsNotNone(m, page)
            self.assertLess(len(m.group(0)), 800, page)
            self.assertIn("comece/status/", text, page)
            self.assertIn("llms.txt", text, page)
            # The old injected banner ("Status atual do projeto: <6KB
            # ledger>") must never ride along; authored references to
            # the same verdict in historical content are legitimate.
            self.assertNotIn("Status atual do projeto: Fases 17", text, page)

    def test_llms_txt_generated_with_all_cases(self):
        path = os.path.join(SITE_DIR, "llms.txt")
        self.assertTrue(os.path.isfile(path))
        text = _read(path)
        self.assertGreater(len(text), 1000)
        self.assertIn("Fases 17–44 CLOSED_VERIFIED", text)
        self.assertNotIn("Fases 17–36 CLOSED_VERIFIED · Fase 37 READY_FOR_REAUDIT", text)
        with open(os.path.join(EXAMPLES_DIR, "manifest.json"), encoding="utf-8") as fh:
            cases = json.load(fh)["cases"]
        self.assertEqual(len(cases), 30)
        for c in cases:
            self.assertIn(f"examples/casos_de_uso/{c['file']}", text, c["id"])
            self.assertIn(
                f"https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/"
                f"examples/casos_de_uso/{c['file']}", text, c["id"])

    def test_ax_blocks_highlighted_with_exact_text_parity(self):
        with open(os.path.join(EXAMPLES_DIR, "manifest.json"), encoding="utf-8") as fh:
            cases = json.load(fh)["cases"]
        sources = {}
        for c in cases:
            with open(os.path.join(EXAMPLES_DIR, c["file"]), encoding="utf-8") as fh:
                sources[fh.read().rstrip("\n")] = c["file"]
        found = {}
        for page in _html_pages():
            if "/exemplos/" not in page.replace(os.sep, "/"):
                continue
            text = _read(page)
            for m in re.finditer(r"<pre>(?:<span></span>)?<code>(.*?)</code></pre>", text, re.S):
                inner = re.sub(r'<a id="__codelineno-[^"]*"[^>]*></a>', "", m.group(1))
                plain = _html.unescape(re.sub(r"</?[A-Za-z][^>]*>", "", inner)).strip()
                if plain.replace("\r\n", "\n") in sources:
                    found[plain.replace("\r\n", "\n")] = (page, "<span" in inner)
        self.assertEqual(len(found), 30,
                         f"highlighted .ax blocks found: {len(found)}/30")
        for src, (page, has_span) in found.items():
            self.assertTrue(has_span, f"{sources[src]} in {page} has no highlight spans")

    def test_badges_and_exactly_one_h1(self):
        exemplos = [p for p in _html_pages()
                    if "/exemplos/" in p.replace(os.sep, "/")]
        joined = "\n".join(_read(p) for p in exemplos)
        self.assertIn('class="ax-badge ax-badge--proved"', joined)
        self.assertIn('class="ax-badge ax-badge--rejected"', joined)
        for page in _html_pages():
            text = _read(page)
            self.assertEqual(text.count("<h1"), 1,
                             f"{page}: h1_count={text.count('<h1')}")

    def test_every_internal_href_resolves_against_filesystem(self):
        # BF36-PEER-01 permanent counterproof: EVERY internal href in
        # the generated site is resolved against the committed tree.
        # Declared exclusions (counted, named): external http(s),
        # mailto:, javascript:, pure anchors (#...). Site-absolute
        # hrefs (/AXIOM-0/documentacao/...) resolve under that prefix;
        # path anchors (page/#id) resolve the path AND the id.
        import urllib.parse

        excluded = {"external": 0, "anchor_only": 0}
        checked = 0
        broken = []
        site_prefix = "/AXIOM-0/documentacao"
        for page in _html_pages():
            text = _read(page)
            # Real anchors only: href="..." quoted inside code/prose
            # (e.g. the R1 verdict quoting the broken example) is text,
            # not a link — the peer's resolver resolves anchors.
            for href in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', text):
                if href.startswith(("http://", "https://")):
                    excluded["external"] += 1
                    continue
                if href.startswith(("mailto:", "javascript:")):
                    excluded["external"] += 1
                    continue
                if href.startswith("#"):
                    excluded["anchor_only"] += 1
                    continue
                parsed = urllib.parse.urlparse(href)
                target = parsed.path
                checked += 1
                if target.startswith(site_prefix):
                    rel = target[len(site_prefix):].lstrip("/")
                    cand = SITE_DIR_PATH / rel
                elif target.startswith("/"):
                    broken.append((page, href, "foreign absolute"))
                    continue
                else:
                    # Resolve against the SERVED url: dir/page/index.html
                    # serves from dir/page/, so ../ climbs from page/.
                    served_dir = _Path(page).parent
                    resolved = (served_dir / target).resolve()
                    try:
                        resolved.relative_to(SITE_DIR_PATH.resolve())
                    except ValueError:
                        broken.append((page, href, "escapes site root"))
                        continue
                    cand = SITE_DIR_PATH / resolved.relative_to(
                        SITE_DIR_PATH.resolve())
                dest_file = cand if cand.is_file() else cand / "index.html"
                if not dest_file.is_file():
                    broken.append((page, href, f"missing {cand}"))
                    continue
                if parsed.fragment:
                    dest_text = _read(dest_file)
                    if f'id="{parsed.fragment}"' not in dest_text \
                            and f'name="{parsed.fragment}"' not in dest_text:
                        broken.append((page, href, "anchor id missing"))
        self.assertGreater(checked, 10000)
        self.assertGreater(excluded["external"], 0)
        self.assertEqual(broken, [],
                         f"{len(broken)} broken internal hrefs; first: {broken[:3]}")

    def test_search_index_small_and_tokenized(self):
        path = os.path.join(SITE_DIR, "search", "search_index.json")
        size = os.path.getsize(path)
        # F41 R1: the builder now emits the index compactly serialized
        # (same JSON object, fewer bytes), restoring the historical cap.
        self.assertLess(size, 2800000, f"search_index.json is {size} bytes")
        sitemap_pages = _read(os.path.join(SITE_DIR, "sitemap.xml")).count("<loc>")
        self.assertIn(f"({sitemap_pages} páginas)", _read(os.path.join(SITE_DIR, "index.html")))
        index = _read(path)
        for token in ("casos_de_uso", "journal_exemplo", "#h3_",
                      "DECREASES", "PARTIAL_REJECTED", "TRUNCATED"):
            self.assertIn(token, index, token)

    def test_study_and_llms_surfaces_synced(self):
        status = _read(os.path.join(REPO_ROOT, "docs", "study", "status.html"))
        for needle in ("35 · AX-DOC-EXAMPLES", "36 · AX-SITE-TRUTH-AND-AI-FIRST",
                       "Closed (Verified)", ">37 · AX-AGENT-MODE</td>"):
            self.assertIn(needle, status)
        for stale in ("corrective round 8 in progress", "may lag"):
            self.assertNotIn(stale, status)
        self.assertIn('placeholder="Search"', status)
        live = _read(os.path.join(REPO_ROOT, "docs", "llms.txt"))
        self.assertIn("Status: Fases 17–44 CLOSED_VERIFIED", live)
        self.assertNotRegex(live, r"(?i)(?:Phase|Fase) 44 PLANNED")
        self.assertNotIn("Phase 36 READY_FOR_REAUDIT", live)
        self.assertNotIn("may lag", live)
        root_llms = _read(os.path.join(REPO_ROOT, "llms.txt"))
        self.assertIn("axiom negotiate", root_llms)
        self.assertIn("examples/casos_de_uso/", root_llms)


    def test_phase36_status_claims_describe_delivered_state(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f36", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 36 · AX-SITE-TRUTH-AND-AI-FIRST |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [x] **Phase 36 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 36 delivery (AX-SITE-TRUTH-AND-AI-FIRST)", 1)[1]
        _plan = read("docs/project/01_Planejamento_e_Roadmap/"
                     "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md")
        _plan_section = _plan.split("## Fase 36:", 1)[1]
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Fechamento da Fase 36", 1)[1]
        _report = read("docs/project/auditoria-fase36/AX-PHASE36-001_RELATORIO.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_section,
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE,
                     "REPORT": _report}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 36 remains PLANNED", "Fase 36 PLANNED",
                   "Fase 36 permanece READY_FOR_REAUDIT",
                   "Phase 36 remains READY_FOR_REAUDIT",
                   "CLOSED_VERIFIED` barred", "CLOSED_VERIFIED` vedado",
                   "F36 READY_FOR_REAUDIT", "Fase 36 READY_FOR_REAUDIT")
        for _name, _text in _surfaces.items():
            if _name == "REPORT":
                continue  # historical delivery record, never rewritten
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("87422bc9f3132019be34397a1f5dee6047ceef29", _text, _name)
            self.assertIn("llms.txt", _text, _name)
        self.assertIn("Fase 37 CLOSED_VERIFIED", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 36 CLOSED_VERIFIED", _surfaces["GOV"])
        self.assertIn("search_index", _surfaces["REPORT"])
        _verdict = read("docs/project/auditoria-fase36/AX-PHASE36-002_VEREDITO_PEER_R2.md")
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("87422bc9f3132019be34397a1f5dee6047ceef29", _verdict)


if __name__ == "__main__":
    unittest.main()
