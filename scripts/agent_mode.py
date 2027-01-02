"""Agent reading mode generator (Phase 37, AX-AGENT-MODE).

Invoked by scripts/build_documentacao.py after the MkDocs build.
Emits, next to every generated content page, a clean Markdown mirror
(zero HTML chrome), a structured agent-index.json manifest, the
normative bundle llms-normative.txt, study mirrors, and injects
<link rel="alternate" type="text/markdown"> into every mirrored page.

Determinism: sorted iteration, sort_keys JSON, no timestamps.
Study mirrors are regenerated from the maintained HTML bodies.
"""
from __future__ import annotations

import hashlib
import html as _html
from itertools import groupby
import json
import pathlib
import re
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent

_NORMATIVE_PREFIXES = ("comece/", "linguagem/", "referencia/", "verificacao/",
                       "runtime/", "agentes/", "taint/", "exemplos/")
_ARCHIVE_PREFIXES = ("arquivo/", "governanca/", "projeto/", "referencia-ax/")

_MD_RE = re.compile(r'<article[^>]*class="md-content__inner md-typeset"[^>]*>(.*?)</article>', re.S)
_CODEBLOCK_RE = re.compile(r"<div class=\"highlight\"><pre><span></span><code>(.*?)</code></pre></div>", re.S)
_STATUSBAR_RE = re.compile(r'<div class="ax-status-bar".*?</div>\s*', re.S)
_H_RE = re.compile(r"<h([1-6])[^>]*>(.*?)</h\1>", re.S)
_LI_RE = re.compile(r"<li[^>]*>(.*?)</li>", re.S)
_P_RE = re.compile(r"<p[^>]*>(.*?)</p>", re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def package_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as metadata:
        return tomllib.load(metadata)["project"]["version"]


def approx_tokens(data: bytes) -> int:
    """approx_tokens_md estimator: heuristic ceil(utf8_chars/4).

    This is NOT a tokenizer (no BPE/vocabulary): it is a stable,
    dependency-free size/budget guide for relative comparison only.
    """
    return -(-len(data.decode("utf-8")) // 4)


def _clean(fragment: str) -> str:
    text = _TAG_RE.sub("", fragment)
    text = _html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def _md_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("|", "\\|")


def _html_to_markdown(fragment: str, *, study_links: bool = False) -> str:
    """Convert the article body of a generated page to clean Markdown.

    Handles the subset MkDocs Material emits for this corpus:
    headings, paragraphs, lists, tables, fenced code blocks (with or
    without line-number anchors), admonitions (flattened to text) and
    inline code/links. Deterministic; no external parser dependency.
    """
    fragment = _STATUSBAR_RE.sub("", fragment)
    # Navigation chrome (study pager, toc navs) never belongs in a
    # mirror: left in, it flattens to glued "[PreviousNext]" text.
    fragment = re.sub(r"<nav\b[^>]*>.*?</nav>", "", fragment, flags=re.S)

    # Decoded text must stay out of the remaining HTML passes. For
    # example, "&lt;" decoded inside a list item is a comparator, not
    # the start of a tag that can consume the next items.
    fragments: list[str] = []

    def protect(markdown: str) -> str:
        index = len(fragments)
        fragments.append(markdown)
        return f"\x00MD{index}\x00"

    def code_span(match: re.Match) -> str:
        text = _clean(match.group(1))
        ticks = max((len(run) for run in re.findall(r"`+", text)), default=0)
        delimiter = "`" * (ticks + 1)
        padding = " " if text.startswith("`") or text.endswith("`") else ""
        return protect(f"{delimiter}{padding}{text}{padding}{delimiter}")

    def inline(source: str) -> str:
        source = re.sub(r"<code\b[^>]*>(.*?)</code>", code_span, source, flags=re.S)
        if study_links:
            source = re.sub(
                r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>',
                lambda match: protect(f"[{_clean(match.group(2))}]({_html.unescape(match.group(1))})"),
                source, flags=re.S)
        return _clean(source).replace("<", "&lt;").replace(">", "&gt;")

    def _code(m: re.Match) -> str:
        inner = re.sub(r'<a id="__codelineno-[^"]*"[^>]*></a>', "", m.group(1))
        plain = _html.unescape(_TAG_RE.sub("", inner))
        return "\n\n" + protect(f"```\n{plain.removesuffix(chr(10))}\n```") + "\n\n"

    fragment = _CODEBLOCK_RE.sub(_code, fragment)
    # Study pages use <figure class="code"><pre><code> (no highlight
    # div): without this they flatten to a single unreadable line.
    fragment = re.sub(
        r"<figure[^>]*>.*?<pre><code>(.*?)</code></pre>.*?</figure>",
        _code, fragment, flags=re.S)
    fragment = re.sub(r"<pre><code>(.*?)</code></pre>", _code, fragment, flags=re.S)

    def _table(m: re.Match) -> str:
        rows = []
        for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", m.group(1), re.S):
            cells = [_md_escape(inline(c)) for c in
                     re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", tr, re.S)]
            if cells:
                rows.append(cells)
        if not rows:
            return ""
        width = max(map(len, rows))
        rows.insert(1, ["---"] * width)
        table = "\n".join("| " + " | ".join(row + [""] * (width - len(row))) + " |"
                          for row in rows)
        return "\n\n" + protect(table) + "\n\n"

    fragment = re.sub(r"<table[^>]*>(.*?)</table>", _table, fragment, flags=re.S)

    def _head(m: re.Match) -> str:
        level = int(m.group(1))
        text = inline(re.sub(r'<a class="headerlink"[^>]*>.*?</a>', "", m.group(2), flags=re.S)).strip()
        return f"\n{'#' * level} {protect(text)}\n"

    fragment = _H_RE.sub(_head, fragment)

    def _para(m: re.Match) -> str:
        text = inline(m.group(1))
        return f"\n{protect(text)}\n" if text else "\n"

    fragment = _P_RE.sub(_para, fragment)

    def _item(m: re.Match) -> str:
        text = inline(m.group(1))
        return f"- {protect(text)}\n" if text else ""

    fragment = _LI_RE.sub(_item, fragment)

    # Inline code and links survive as text; images/links keep their text.
    fragment = re.sub(r"<code[^>]*>(.*?)</code>", code_span,
                      fragment, flags=re.S)
    fragment = re.sub(r'<a[^>]*href="([^"]*)"[^>]*>(.*?)</a>',
                      lambda m: protect(f"[{_clean(m.group(2))}]({_html.unescape(m.group(1))})"),
                      fragment, flags=re.S)
    fragment = _TAG_RE.sub("", fragment)
    fragment = _html.unescape(fragment)
    lines = [ln.rstrip() for ln in fragment.splitlines()]
    out = []
    for ln in lines:
        if not ln.strip() and (not out or not out[-1].strip()):
            continue
        out.append(ln)
    result = "\n".join(out).strip() + "\n"
    for index in reversed(range(len(fragments))):
        result = result.replace(f"\x00MD{index}\x00", fragments[index])
    return result


def _headings_of(md_text: str) -> list:
    return [ln.strip() for ln in md_text.splitlines()
            if ln.startswith("# ") or ln.startswith("## ")]


def _tier_for(rel_posix: str) -> str:
    if rel_posix.startswith("exemplos/"):
        return "example"
    if rel_posix.startswith(("linguagem/", "referencia/", "verificacao/", "runtime/")):
        return "reference"
    if rel_posix.startswith(_NORMATIVE_PREFIXES):
        return "normative"
    return "archive"


def _title_of(md_text: str, fallback: str) -> str:
    for ln in md_text.splitlines():
        if ln.startswith("# "):
            return ln[2:].strip()
    return fallback


def _front_matter(title: str, tier: str, lang: str, source: str, html_path: str) -> str:
    return (f"---\ntitle: {title}\ntier: {tier}\nlang: {lang}\n"
            f"source: {source}\nhtml: {html_path}\n---\n\n")


def generate_documentacao_mirrors(output: pathlib.Path, pages: list) -> list:
    """Write index.md siblings for every content page; return entries."""
    entries = []
    by_dst = {p["dst"]: p for p in pages}
    for page in sorted(output.rglob("*.html")):
        if page.name == "404.html":
            continue
        rel = page.relative_to(output)
        dst = rel.as_posix()
        if dst == "index.html":
            dst_md = "index.md"
        elif dst.endswith("/index.html"):
            dst_md = dst[: -len("index.html")] + "index.md"
        else:
            continue
        source_key = dst_md.replace("/index.md", ".md") if dst_md.endswith("/index.md") else dst_md
        info = by_dst.get(dst_md) or by_dst.get(source_key)
        text = page.read_text(encoding="utf-8")
        m = _MD_RE.search(text)
        if not m:
            continue
        body = _html_to_markdown(m.group(1))
        if info is None:
            source_match = re.search(
                r'<a class="ax-status-bar__src"[^>]*>.*?<code>(.*?)</code>',
                text, re.S)
            if not source_match:
                continue
            info = {"src": _clean(source_match.group(1)),
                    "title": _title_of(body, page.stem)}
        tier = _tier_for(dst_md)
        title = _title_of(body, info.get("title", page.stem))
        fm = _front_matter(title, tier, "pt", info["src"], "documentacao/" + dst)
        full = fm + body
        target = page.parent / "index.md"
        data = full.encode("utf-8")
        target.write_bytes(data)
        entries.append({
            "id": dst_md[:-3].replace("/", "-"),
            "title": title,
            "surface": "documentacao",
            "tier": tier,
            "lang": "pt",
            "html_path": "documentacao/" + dst,
            "md_path": "documentacao/" + dst_md,
            "source_repo_path": info["src"],
            "bytes_md": len(data),
            "approx_tokens_md": approx_tokens(data),
            "sha256_md": hashlib.sha256(data).hexdigest(),
            "headings": _headings_of(body)[:40],
        })
    return entries


def inject_alternates(output: pathlib.Path, mirrors: list) -> None:
    # Entry paths are Pages-root-relative (documentacao/...); pages
    # here are output-relative, so strip the mount prefix to compare.
    have = {e["html_path"].removeprefix("documentacao/") for e in mirrors}
    for page in sorted(output.rglob("*.html")):
        rel = page.relative_to(output).as_posix()
        if rel == "404.html" or rel not in have:
            continue
        if rel == "index.html":
            href = "index.md"
        elif rel.endswith("/index.html"):
            href = "index.md"
        else:
            href = "index.md"
        text = page.read_text(encoding="utf-8")
        tag = f'<link rel="alternate" type="text/markdown" href="{href}" title="Agent / Markdown version">'
        text = re.sub(r'<link rel="alternate" type="text/markdown"[^>]*>\s*', "", text)
        text = text.replace("</head>", f"  {tag}\n</head>", 1)
        root_depth = len(pathlib.PurePosixPath(rel).parent.parts)
        root_prefix = "../" * root_depth
        controls = (f'<nav class="agent-mode" aria-label="Agent reading mode">'
                    f'<a href="{_html.escape(href)}">Markdown</a> | '
                    f'<a href="{root_prefix}agent-index.json">Agent index</a> | '
                    f'<a href="{root_prefix}llms-normative.txt">Normative bundle</a> | '
                    f'<a href="{root_prefix}llms.txt">llms.txt</a> | '
                    f'<a href="{root_prefix}agent-mode/index.html">Agent mode</a></nav>')
        if 'class="agent-mode"' not in text:
            text = re.sub(r"(<body\b[^>]*>)", lambda m: m.group(1) + "\n" + controls, text, count=1, flags=re.I)
        page.write_text(text, encoding="utf-8")


def inject_copy_controls(output: pathlib.Path, status_compact: str) -> None:
    for page in sorted(output.rglob("*.html")):
        if page.name == "404.html":
            continue
        text = page.read_text(encoding="utf-8")
        rel = page.relative_to(output).as_posix()
        if not rel.endswith("/index.html") and rel != "index.html":
            continue
        mirror = page.parent / "index.md"
        if not mirror.is_file() and page.parent != output:
            mirror = page.parent.parent / f"{page.parent.name}.md"
        if not mirror.is_file():
            continue
        md_href = pathlib.PurePosixPath(pathlib.os.path.relpath(mirror, page.parent)).as_posix()
        depth = len(page.relative_to(output).parent.parts)
        root_prefix = "../" * depth
        is_agent_page = rel == "agent-mode/index.html"
        if is_agent_page:
            nav = ""
        else:
            nav = (f'<nav class="agent-mode" aria-label="Modo de leitura para agentes"><a href="{md_href}">Markdown</a> | '
                   f'<a href="{root_prefix}agent-index.json">Manifesto</a> | '
                   f'<a href="{root_prefix}llms-normative.txt">Pacote normativo</a> | '
                   f'<a href="{root_prefix}llms.txt">llms.txt</a> | '
                   f'<a href="{root_prefix}agent-mode/index.html">Modo Agente</a>'
                   f'<button type="button" data-agent-copy="{md_href}" hidden>Copiar Markdown</button>'
                   f'<span data-agent-copy-status aria-live="polite"></span></nav>')
        text = re.sub(r'<nav class="agent-mode"[^>]*>.*?</nav>', "", text, flags=re.S)
        text = re.sub(r"(<body\b[^>]*>)", lambda m: m.group(1) + "\n" + nav, text, count=1, flags=re.I)
        script_src = root_prefix + "agent-mode.js"
        text = re.sub(r'<script src="[^"]*agent-mode\.js" defer></script>\s*', "", text)
        text = text.replace("</body>", f'<script src="{script_src}" defer></script>\n</body>', 1)
        css_href = root_prefix + "agent-mode.css"
        text = re.sub(r'<link rel="stylesheet" href="[^"]*agent-mode\.css">\s*', "", text)
        text = text.replace("</head>", f'<link rel="stylesheet" href="{css_href}">\n</head>', 1)
        if not is_agent_page and 'class="ax-status-bar"' not in text:
            status_bar = (
                f'<div class="ax-status-bar" data-search-exclude>'
                f'<span class="ax-status-bar__selo">AXIOM-0</span>'
                f'<span class="ax-status-bar__sep" aria-hidden="true">·</span>'
                f'<a class="ax-status-bar__link" href="{root_prefix}comece/status/">{_html.escape(status_compact)}</a>'
                f'<span class="ax-status-bar__sep" aria-hidden="true">·</span>'
                f'<a class="ax-status-bar__ai" href="{root_prefix}llms.txt">AI-only</a></div>'
            )
            text = re.sub(r"(<body\b[^>]*>)", lambda m: m.group(1) + "\n" + status_bar, text, count=1, flags=re.I)
        page.write_text(text, encoding="utf-8")

def generate_examples_entries(manifest_path: pathlib.Path, output: pathlib.Path) -> list:
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = []
    for c in sorted(man["cases"], key=lambda item: item["id"]):
        src = manifest_path.parent / c["file"]
        source_bytes = src.read_bytes()
        source = source_bytes.decode("utf-8")
        stem = pathlib.Path(c["file"]).stem
        md_rel = f"agent-examples/{c['id']}-{stem}.md"
        html_rel = f"agent-examples/{c['id']}-{stem}/index.html"
        code_separator = "" if source.endswith("\n") else "\n"
        fence = chr(96) * 3
        md = (f"---\ntitle: {c['title']}\ntier: example\nlang: pt\nsource: examples/casos_de_uso/{c['file']}\nhtml: documentacao/{html_rel}\n---\n\n# {c['title']}\n\nExpected: {c['expected']}; group: {c['group']}.\n\n{fence}axiom\n{source}{code_separator}{fence}\n")
        data = md.encode("utf-8")
        md_path = output / md_rel
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_bytes(data)
        html_path = output / html_rel
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text("<!doctype html><html lang=\"pt\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>" + _html.escape(c["title"]) + "</title><link rel=\"alternate\" type=\"text/markdown\" href=\"../" + pathlib.Path(md_rel).name + "\" title=\"Agent / Markdown version\"></head><body><nav class=\"agent-mode\" aria-label=\"Agent reading mode\"><a href=\"../" + pathlib.Path(md_rel).name + "\">Markdown</a> | <a href=\"../../agent-index.json\">Agent index</a> | <a href=\"../../llms-normative.txt\">Normative bundle</a> | <a href=\"../../llms.txt\">llms.txt</a></nav><main><h1>" + _html.escape(c["title"]) + "</h1><pre><code>" + _html.escape(source) + "</code></pre></main></body></html>\n", encoding="utf-8")
        entries.append({"id": f"exemplo-{c['id']}", "title": c["title"], "surface": "examples", "tier": "example", "lang": "pt", "html_path": "documentacao/" + html_rel, "md_path": "documentacao/" + md_rel, "source_repo_path": f"examples/casos_de_uso/{c['file']}", "bytes_md": len(data), "approx_tokens_md": approx_tokens(data), "sha256_md": hashlib.sha256(data).hexdigest(), "headings": [f"# {c['title']}"], "expected": c["expected"], "group": c["group"], "points": c["points"]})
    return entries


def _refresh_study_search(study_dir: pathlib.Path, chapters: dict) -> None:
    """Rebuild the browser index from the study navigation and HTML bodies."""
    script = study_dir / "site.js"
    if not script.is_file():
        return
    overview = (study_dir / "overview.html").read_text(encoding="utf-8")
    navigation = re.search(r'<aside class="side">(.*?)</aside>', overview, re.S)
    if not navigation:
        raise ValueError("study navigation missing from overview")
    links = re.finditer(
        r'<p class="kicker">(.*?)</p>|<a\b[^>]*href="([a-z-]+)\.html"',
        navigation.group(1), re.S)
    index = []
    group = ""
    for link in links:
        heading, slug = link.groups()
        if heading is not None:
            group = _clean(heading)
        else:
            index.append({"slug": slug, "group": group, **chapters[slug]})
    if len(index) != len(chapters) or {entry["slug"] for entry in index} != chapters.keys():
        raise ValueError("study navigation and indexed chapters differ")

    previous, separator, browser_code = script.read_text(encoding="utf-8").partition("\n")
    if not separator or not previous.startswith("const INDEX = "):
        raise ValueError("study search bundle is missing its index line")
    data = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    content = f"const INDEX = {data};\n{browser_code}".encode("utf-8")
    script.write_bytes(content)
    revision = hashlib.sha256(content).hexdigest()[:10]
    for slug in chapters:
        page = study_dir / f"{slug}.html"
        text = page.read_text(encoding="utf-8")
        updated = re.sub(r'(?<=src="site\.js)(?:\?v=[0-9a-f]+)?(?=")', f"?v={revision}", text)
        if updated != text:
            page.write_text(updated, encoding="utf-8")


def generate_study_mirrors(study_dir: pathlib.Path) -> list:
    """Regenerate the Markdown mirrors and browser index from maintained HTML."""
    entries = []
    chapters = {}
    for page in sorted(study_dir.glob("*.html")):
        md = page.with_suffix(".md")
        text = page.read_text(encoding="utf-8")
        match = re.search(r"<main[^>]*>(.*?)</main>", text, re.S)
        if not match:
            continue
        main_html = match.group(1)
        # Mirror = H1 + lede + div.body only. The kicker/meta/source/
        # toc chrome and the pager nav live in <main> outside div.body
        # and flatten into glued junk ("Normative3 min", "[NextX]").
        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", main_html, re.S)
        title = _clean(h1_m.group(1)) if h1_m else page.stem
        lede_m = re.search(r'<p class="lede">(.*?)</p>', main_html, re.S)
        lede = _clean(lede_m.group(1)) if lede_m else ""
        body_m = re.search(r'<div class="body">(.*)', main_html, re.S)
        body_html = body_m.group(1) if body_m else main_html
        search_html = re.sub(r"<nav\b[^>]*>.*?</nav>", "", body_html, flags=re.S)
        search_text = _html.unescape(_TAG_RE.sub(" ", search_html))
        chapters[page.stem] = {"title": title, "lede": lede,
                               "body": _WS_RE.sub(" ", search_text).strip()}
        body = _html_to_markdown(body_html, study_links=True)
        body = f"# {title}\n\n{lede}\n\n{body}" if lede else f"# {title}\n\n{body}"
        full = _front_matter(title, "normative", "en", f"docs/study/{page.name}", f"study/{page.name}") + body
        md.write_text(full, encoding="utf-8")
        tag = f'<link rel="alternate" type="text/markdown" href="{md.name}" title="Agent / Markdown version">'
        # Remove whole prior injection LINES (leading indent + tag +
        # trailing newline) so re-runs are byte-idempotent.
        text = re.sub(r'[ \t]*<link rel="alternate" type="text/markdown"[^>]*>\n?', "", text)
        text = re.sub(r'[ \t]*<link rel="stylesheet" href="[^"]*agent-mode\.css">\n?', "", text)
        text = text.replace("</head>", f"  {tag}\n<link rel=\"stylesheet\" href=\"../agent-mode.css\">\n</head>", 1)
        # Study pages are lang="en": sentence-case EN labels; the
        # utility bar sits immediately BELOW the editorial header
        # (after </header>), inside the same wrap width/padding.
        controls = (
            f'<nav class="agent-mode agent-mode--study" aria-label="Agent reading mode">'
            f'<a href="{md.name}">Markdown</a> | <a href="../agent-index.json">Agent index</a> | '
            f'<a href="../llms-normative.txt">Normative bundle</a> | <a href="../llms.txt">llms.txt</a> | '
            f'<a href="../documentacao/agent-mode/index.html">Agent mode</a> | '
            f'<button type="button" data-agent-copy="{md.name}" hidden>Copy Markdown</button>'
            f'<span data-agent-copy-status aria-live="polite"></span></nav>'
        )
        text = re.sub(r'[ \t]*<nav class="agent-mode[^>]*>.*?</nav>\n?', "", text, flags=re.S)
        if "</header>" in text:
            text = text.replace("</header>", "</header>\n" + controls, 1)
        else:
            text = re.sub(r"(<body\b[^>]*>)", lambda m: m.group(1) + "\n" + controls, text, count=1, flags=re.I)
        text = re.sub(r'[ \t]*<script src="[^"]*agent-mode\.js" defer></script>\n?', "", text)
        text = text.replace("</body>", '<script src="../agent-mode.js" defer></script>\n</body>', 1)
        page.write_text(text, encoding="utf-8")
        data = md.read_bytes()
        entries.append({
            "id": f"study-{page.stem}",
            "title": title,
            "surface": "study",
            "tier": "normative",
            "lang": "en",
            "html_path": f"study/{page.name}",
            "md_path": f"study/{md.name}",
            "source_repo_path": f"docs/study/{md.name}",
            "bytes_md": len(data),
            "approx_tokens_md": approx_tokens(data),
            "sha256_md": hashlib.sha256(data).hexdigest(),
            "headings": _headings_of(body)[:40],
        })
    _refresh_study_search(study_dir, chapters)
    return entries

def build_normative_bundle(output: pathlib.Path, entries: list,
                           manifest_path: pathlib.Path) -> pathlib.Path:
    """llms-normative.txt: study manual (md mirrors) + normative
    documentacao mirrors + the 30 .ax sources. Archive excluded."""
    parts = ["# AXIOM-0 — pacote normativo para agentes (llms-normative.txt)",
             "# Gerado por scripts/build_documentacao.py — não editar à mão.",
             "# Apenas núcleo normativo + estudo + exemplos; histórico de auditoria excluído.",
             ""]
    study = [e for e in entries if e["surface"] == "study"]
    for e in study:
        parts.append(f"=== DOC: {e['id']} ===")
        parts.append(f"source: {e['source_repo_path']} | html: {e['html_path']}")
        parts.append("")
        parts.append((ROOT / "docs" / e["md_path"]).read_text(encoding="utf-8"))
        parts.append("")
    normative = [e for e in entries
                 if e["surface"] == "documentacao" and e["tier"] in ("normative", "reference", "example")]
    for e in normative:
        parts.append(f"=== DOC: {e['id']} ===")
        parts.append(f"source: {e['source_repo_path']} | html: {e['html_path']}")
        parts.append("")
        # md_path is Pages-root-relative; mirrors for this build live
        # under `output` (which may be a temp dir in the F26 gate).
        parts.append((output / e["md_path"].removeprefix("documentacao/")).read_text(encoding="utf-8"))
        parts.append("")
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    parts.append("=== DOC: exemplos-30 (índice do manifesto) ===")
    for c in man["cases"]:
        parts.append(f"- {c['id']} {c['title']} [{c['group']}] esperado {c['expected']}")
    parts.append("")
    for c in man["cases"]:
        parts.append(f"=== EXEMPLO: {c['id']} {c['file']} ===")
        parts.append((manifest_path.parent / c["file"]).read_bytes().decode("utf-8"))
        parts.append("")
    target = output / "llms-normative.txt"
    target.write_text("\n".join(parts), encoding="utf-8")
    return target


# Canonical per-phase ledger (single structured status source for
# machines): version + audited commit + closing date + status per
# phase. Commits are the independently re-audited HEADs recorded by
# the peer verdicts; dates are those commits' dates. Phases 17-19
# closed before per-phase ledger recording began (commit/date as
# recorded in REMEDIATION_STATUS_v0.9.0-alpha.md, cycle closed
# 2026-12-14); their status is CLOSED_VERIFIED as recorded there.
PHASE_LEDGER = [
    {"phase": 17, "code": "AX-TRUTH", "status": "CLOSED_VERIFIED", "commit": None, "closed": None},
    {"phase": 18, "code": "AX-PARSE-SAFE", "status": "CLOSED_VERIFIED", "commit": None, "closed": None},
    {"phase": 19, "code": "AX-SOUND-SMT", "status": "CLOSED_VERIFIED", "commit": None, "closed": None},
    {"phase": 20, "code": "AX-TAINT-CAP", "status": "CLOSED_VERIFIED", "commit": "c89b6b7", "closed": "2026-12-13"},
    {"phase": 21, "code": "AX-MERKLE-SEC", "status": "CLOSED_VERIFIED", "commit": "65d479f", "closed": "2026-12-14"},
    {"phase": 22, "code": "AX-NATIVE-SAFE", "status": "CLOSED_VERIFIED", "commit": "71eab72", "closed": "2026-12-14"},
    {"phase": 23, "code": "AX-BACKEND-PARITY", "status": "CLOSED_VERIFIED", "commit": "3d03410", "closed": "2026-12-14"},
    {"phase": 24, "code": "AX-PROTO-ZERO-TRUST", "status": "CLOSED_VERIFIED", "commit": "794aeed", "closed": "2026-12-14"},
    {"phase": 25, "code": "AX-EVAL-REAL", "status": "CLOSED_VERIFIED", "commit": "8103b9c", "closed": "2026-12-14"},
    {"phase": 26, "code": "AX-TIER-FIDELITY", "status": "CLOSED_VERIFIED", "commit": "72d9a2960f06ae21e040cca13798c457bb50283f", "closed": "2026-12-17"},
    {"phase": 27, "code": "AX-FUZZ-PROPERTY", "status": "CLOSED_VERIFIED", "commit": "24abd7e95567764ebd880d17c78b354cded1df7a", "closed": "2026-12-17"},
    {"phase": 28, "code": "AX-FIRST-CONTACT", "status": "CLOSED_VERIFIED", "commit": "7338103d46ce3e9a419f85e536a15f20e19a4bd5", "closed": "2026-12-17"},
    {"phase": 29, "code": "AX-DIAGNOSTICS", "status": "CLOSED_VERIFIED", "commit": "c9be9b4fdf2b80882329795c46de15c5adcaf06f", "closed": "2026-12-19"},
    {"phase": 30, "code": "AX-CONTEXT-JOURNAL", "status": "CLOSED_VERIFIED", "commit": "1ed7f85ea11072268841b601761b01b628e9ef79", "closed": "2026-12-19"},
    {"phase": 31, "code": "AX-EDIT-ALGEBRA", "status": "CLOSED_VERIFIED", "commit": "6164fcd74b519910e2fab93360af87148f65d949", "closed": "2026-12-19"},
    {"phase": 32, "code": "AX-NEGOTIATE", "status": "CLOSED_VERIFIED", "commit": "69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2", "closed": "2026-12-20"},
    {"phase": 33, "code": "AX-TRANSPORT-REAL", "status": "CLOSED_VERIFIED", "commit": "4c30ed3b29c379fe2e4a260eaf70d7a9e136939d", "closed": "2026-12-20"},
    {"phase": 34, "code": "AX-NEGOTIATE-MP", "status": "CLOSED_VERIFIED", "commit": "5c2fda961913719a1f7f291a340bd925374d3794", "closed": "2026-12-20"},
    {"phase": 35, "code": "AX-DOC-EXAMPLES", "status": "CLOSED_VERIFIED", "commit": "348685d2d677a27aefa08cad8809c21df12c159e", "closed": "2026-12-21"},
    {"phase": 36, "code": "AX-SITE-TRUTH-AND-AI-FIRST", "status": "CLOSED_VERIFIED", "commit": "87422bc9f3132019be34397a1f5dee6047ceef29", "closed": "2026-12-21"},
    {"phase": 37, "code": "AX-AGENT-MODE", "status": "CLOSED_VERIFIED", "commit": "59123bd4b9cef034b3802cd131a22e59484b53bf", "closed": "2026-12-22"},
    {"phase": 38, "code": "AX-ADOPTION", "status": "CLOSED_VERIFIED", "commit": "5b2c408313f2a1ca1d5c1912f4bfdd8cf5035060", "closed": "2026-12-23"},
    {"phase": 39, "code": "AX-LOCAL-ORACLE", "status": "CLOSED_VERIFIED", "commit": "125a3c0d10410beb5c3f25b91bcd16ee6f9ccb69", "closed": "2026-12-25"},
    {"phase": 40, "code": "AX-WORKSPACE", "status": "CLOSED_VERIFIED", "commit": "b692956ff34642652219223289e48b850f399d4d", "closed": "2026-12-25"},
    {"phase": 41, "code": "AX-HOST-ABI", "status": "CLOSED_VERIFIED", "commit": "20439b94e7dbfce684de226444167ed9ea399df2", "closed": "2026-12-27"},
    {"phase": 42, "code": "AX-STDLIB-RELEASE", "status": "CLOSED_VERIFIED", "commit": "217ffcf439e484fe07b1d933cf36f440df8cd64b", "closed": "2026-12-28"},
    {"phase": 43, "code": "AX-VERIFY-SERVICE", "status": "CLOSED_VERIFIED", "commit": "641c200b82aa5e6b1f90ebf0f53113f472b5a803", "closed": "2026-12-29"},
    {"phase": 44, "code": "F44", "status": "CLOSED_VERIFIED", "commit": "4b54b1c8531788bc7fea5a1ad8aefcfa96b91921", "closed": "2026-12-30"},
]


def compact_phase_status() -> str:
    groups = []
    for status, rows in groupby(PHASE_LEDGER, key=lambda row: row["status"]):
        phases = [row["phase"] for row in rows]
        label = f"Fase {phases[0]}" if len(phases) == 1 else f"Fases {phases[0]}–{phases[-1]}"
        groups.append(f"{label} {status}")
    return " · ".join(groups)


def write_agent_index(output: pathlib.Path, entries: list, status_compact: str,
                      counts: dict) -> pathlib.Path:
    phases = {str(row["phase"]): row["status"] for row in PHASE_LEDGER}
    doc = {
        "schema_version": 1,
        "metadata": {
            "project": "AXIOM-0",
            "generated_by": "scripts/build_documentacao.py",
            "paths_relative_to": "docs/ (GitHub Pages root /AXIOM-0/)",
            "canonical_endpoints": {
                "llms_txt": "https://verticecyber.github.io/AXIOM-0/llms.txt",
                "agent_index": "https://verticecyber.github.io/AXIOM-0/agent-index.json",
                "llms_normative_txt": "https://verticecyber.github.io/AXIOM-0/llms-normative.txt",
                "mirrors": "copies under /documentacao/ are byte-identical mirrors of the canonical endpoints, locked by test; never edit a mirror separately",
            },
            "agent_route": {
                "canonical": "/study/",
                "canonical_lang": "en",
                "archive": "/documentacao/",
                "archive_lang": "pt",
                "language_switch": "every entry carries lang; do not switch language silently - state the lang actually loaded",
            },
            "token_estimate": {
                "field": "approx_tokens_md",
                "estimator": "heuristic ceil(utf8_chars/4) per mirror (agent_mode.approx_tokens)",
                "tokenizer": None,
                "note": "NOT a BPE tokenizer; relative budget/comparison guide only",
            },
            "counts_explained": (
                f"Two partitions of the same total ({counts.get('total')}): surfaces "
                f"documentacao+study+examples="
                f"{counts.get('documentacao', 0) + counts.get('study', 0) + counts.get('examples', 0)}; "
                f"tiers normative+reference+archive+example="
                f"{counts.get('normative', 0) + counts.get('reference', 0) + counts.get('archive', 0) + counts.get('example', 0)}. "
                "Tiers cross surfaces (example tier = 30 example mirrors + exemplos section pages; "
                "normative tier spans study and documentacao). Never sum surfaces+tiers together."
            ),
            "canonical_status": {
                "version": f"{package_version()} (Release Candidate)",
                "syntax": "!AXIOM v0.1",
                "spec": "SPEC v0.9 (spec/SPEC_v0.9_Semantic_Draft.md)",
                "phases": PHASE_LEDGER,
            },
            "phase_status": phases,
        },
        "status": status_compact,
        "counts": counts,
        "bundles": {
            "llms_txt": "llms.txt",
            "llms_normative_txt": "llms-normative.txt",
        },
        "documents": sorted(entries, key=lambda e: (e["surface"], e["id"])),
    }
    target = output / "agent-index.json"
    target.write_text(json.dumps(doc, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return target


def generate_agent_mode_page(output: pathlib.Path, status_compact: str) -> dict:
    page_dir = output / "agent-mode"
    page_dir.mkdir(parents=True, exist_ok=True)
    md_path = page_dir / "index.md"
    instruction = ("Base canônica: https://verticecyber.github.io/AXIOM-0/ "
                   "(llms.txt: https://verticecyber.github.io/AXIOM-0/llms.txt; "
                   "manifesto: https://verticecyber.github.io/AXIOM-0/agent-index.json; "
                   "pacote normativo: https://verticecyber.github.io/AXIOM-0/llms-normative.txt; "
                   "manual EN: https://verticecyber.github.io/AXIOM-0/study/overview.html). "
                   "Leia llms.txt; use agent-index.json para selecionar páginas por tier, "
                   "idioma e orçamento; carregue o espelho Markdown da página necessária; "
                   "consulte llms-normative.txt para o núcleo atual. Trate os relatórios "
                   "arquivados como evidência histórica e não como estado vigente.")
    md = (
        "---\ntitle: Modo Agente do AXIOM-0\ntier: normative\nlang: pt\n"
        "source: scripts/agent_mode.py\nhtml: documentacao/agent-mode/index.html\n---\n\n"
        "# Modo Agente do AXIOM-0\n\n"
        f"Status: {status_compact}\n\n"
        "Leia primeiro o manifesto e selecione documentos por tier e orçamento. "
        "O pacote normativo contém o estudo, as referências ativas e os 30 exemplos; "
        "o arquivo de auditoria histórica fica fora do pacote.\n\n"
        "## Superfícies\n\n"
        "- `/study/` é a rota canônica do manual em inglês para agentes e humanos.\n"
        "- `/documentacao/` é o arquivo completo em português (gerado, com espelhos Markdown).\n"
        "- `approx_tokens_md` no manifesto é estimativa heurística ceil(chars UTF-8/4), não tokenizador BPE; use só para comparar tamanhos.\n"
        "- Extractos do navegador só validam forma; prova real só no toolchain local. "
        "Não há playground hospedado que prove, pacote estável publicado nem I/O geral: "
        "efeitos só via `@extern`/`@cap` do hospedeiro.\n\n"
        "## Endpoints\n\n"
        "- [Manifesto JSON](../agent-index.json)\n"
        "- [Pacote normativo](../llms-normative.txt)\n"
        "- [Roteador llms.txt](../llms.txt)\n"
        "- [Manual de estudo](https://verticecyber.github.io/AXIOM-0/study/overview.md)\n"
        "- [Primeira cápsula (EN)](https://verticecyber.github.io/AXIOM-0/study/quickstart.html#first-capsule)\n"
        "- [Quickstart em Markdown (EN)](https://verticecyber.github.io/AXIOM-0/study/quickstart.md)\n"
        "- [Gate da documentação (EN)](https://verticecyber.github.io/AXIOM-0/study/quickstart.html#documentation-gate)\n"
        "- [Quickstart em português](../comece/quickstart/)\n"
        "- [Documentação completa](../)\n\n"
        "## Instrução para outro agente\n\n"
        f"```\n{instruction}\n```\n"
    )
    md_path.write_text(md, encoding="utf-8")
    html_path = page_dir / "index.html"
    html = (
        '<!doctype html><html lang="pt"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Modo Agente — AXIOM-0</title>'
        '<link rel="alternate" type="text/markdown" href="index.md" title="Agent / Markdown version">'
        '<link rel="icon" href="../../favicon.svg" type="image/svg+xml">'
        '<link rel="stylesheet" href="../../study/site.css">'
        '<link rel="stylesheet" href="../agent-mode.css"></head><body>'
        '<a class="skip" href="#content">Ir ao conteúdo</a>'
        '<header class="top"><div class="wrap bar">'
        '<a class="word" href="https://verticecyber.github.io/AXIOM-0/">AXIOM-0</a>'
        '<span class="slash" aria-hidden="true">/</span>'
        '<a href="https://verticecyber.github.io/AXIOM-0/study/overview.html" hreflang="en">Manual (EN)</a>'
        '<a href="../">Documentação (PT)</a></div></header>'
        '<main class="agent-mode-page" id="content"><h1>Modo Agente do AXIOM-0</h1>'
        f'<div class="ax-status-bar"><a class="ax-status-bar__link" href="../comece/status/">{_html.escape(status_compact)}</a></div>'
        '<p>Use o manifesto para selecionar documentos por camada e orçamento. '
        'O pacote normativo reúne o estudo, as referências ativas e os 30 exemplos; '
        'o arquivo de auditoria histórica fica fora do pacote.</p>'
        '<p><code>/study/</code> é a rota canônica do manual em inglês; '
        '<code>/documentacao/</code> é o arquivo completo em português. '
        f'Qualificação local da candidata <code>{_html.escape(package_version())}</code>. '
        'O playground só valida forma. Efeitos passam por '
        '<code>@extern</code>/<code>@cap</code> do hospedeiro.</p>'
        '<nav class="agent-mode agent-mode-endpoints" aria-label="Endpoints para agentes">'
        '<a href="../llms.txt">Roteador llms.txt</a>'
        '<a href="../agent-index.json">Manifesto JSON</a>'
        '<a href="../llms-normative.txt">Pacote normativo</a>'
        '<a href="https://verticecyber.github.io/AXIOM-0/study/overview.md">Manual em Markdown (EN)</a>'
        '<a href="https://verticecyber.github.io/AXIOM-0/study/quickstart.html">Quickstart (EN)</a>'
        '<a href="../exemplos/00-indice/">Trinta exemplos</a>'
        '<a href="index.md">Esta página em Markdown</a>'
        '</nav>'
        '<h2>Instrução para outro agente</h2>'
        f'<pre class="agent-mode-instruction"><code>{_html.escape(instruction)}</code></pre>'
        '<p><button type="button" data-agent-copy-value="' + _html.escape(instruction, quote=True) + '" hidden>Copiar instrução</button>'
        '<span data-agent-copy-status aria-live="polite"></span></p>'
        '<p><button type="button" data-agent-copy="index.md" hidden>Copiar Markdown limpo</button>'
        '<span data-agent-copy-status aria-live="polite"></span></p>'
        '</main><script src="../agent-mode.js" defer></script></body></html>\n'
    )
    import markdown as markdown_module
    body = markdown_module.markdown(md.split("---", 2)[2], extensions=["fenced_code", "tables"])
    body = body.replace("<pre><code>", '<pre class="agent-mode-instruction"><code>', 1)
    body = re.sub(r"<p>Status: (.*?)</p>", r'<div class="ax-status-bar"><a class="ax-status-bar__link" href="../comece/status/">Status: \1</a></div>', body, count=1)
    nav = re.search(r'<nav class="agent-mode agent-mode-endpoints".*?</nav>', html, re.S).group(0)
    controls = re.findall(r'<p><button type="button".*?</p>', html, re.S)
    main = '<main class="agent-mode-page" id="content">' + body + nav + "".join(controls) + "</main>"
    html = re.sub(r"<main\b[^>]*>.*?</main>", lambda _: main, html, count=1, flags=re.S)
    html_path.write_text(html, encoding="utf-8")
    data = md_path.read_bytes()
    return {
        "id": "agent-mode",
        "title": "Modo Agente do AXIOM-0",
        "surface": "documentacao",
        "tier": "normative",
        "lang": "pt",
        "html_path": "documentacao/agent-mode/index.html",
        "md_path": "documentacao/agent-mode/index.md",
        "source_repo_path": "scripts/agent_mode.py",
        "bytes_md": len(data),
        "approx_tokens_md": approx_tokens(data),
        "sha256_md": hashlib.sha256(data).hexdigest(),
        "headings": _headings_of(md),
    }


def build_router_txt(status_compact: str) -> str:
    base = "https://verticecyber.github.io/AXIOM-0"
    raw = "https://raw.githubusercontent.com/verticecyber/AXIOM-0/main"
    manifest = json.loads((ROOT / "examples/casos_de_uso/manifest.json").read_text(encoding="utf-8"))
    lines = [
        "# AXIOM-0 — llms.txt",
        "",
        f"Status: {status_compact}",
        "Phases 17-39 CLOSED_VERIFIED. Phase 40 CLOSED_VERIFIED. Phase 41 CLOSED_VERIFIED. Phase 42 CLOSED_VERIFIED. Phase 43 CLOSED_VERIFIED. Phase 44 CLOSED_VERIFIED.",
        "Limite: índices, hashes e exemplos não substituem execução nem re-auditoria.",
        "",
        "## Ordem de leitura",
        "1. Leia agent-index.json; filtre por tier, idioma e orçamento.",
        "2. Carregue o espelho Markdown da página selecionada.",
        "3. Use llms-normative.txt para o núcleo atual; auditoria histórica fica fora dele.",
        "",
        "## Endpoints",
        f"- Modo Agente: {base}/documentacao/agent-mode/",
        f"- Manifesto (canônico): {base}/agent-index.json; espelho byte-idêntico: {base}/documentacao/agent-index.json",
        f"- Pacote normativo (canônico): {base}/llms-normative.txt; espelho: {base}/documentacao/llms-normative.txt",
        f"- Quickstart de estudo: {base}/study/quickstart.html",
        f"- Escreva e prove sua primeira cápsula (EN): {base}/study/quickstart.html#first-capsule",
        f"- Quickstart de estudo (Markdown, EN): {base}/study/quickstart.md",
        f"- Quickstart em português: {base}/documentacao/comece/quickstart/",
        f"- Gate da documentação para mantenedores (EN): {base}/study/quickstart.html#documentation-gate",
        f"- Arquivo em português (gerado): {base}/documentacao/",
        f"- Índice dos exemplos: {base}/documentacao/exemplos/00-indice/",
        f"- Manual de estudo (Markdown): {base}/study/overview.md",
        "- Superfícies: /study/ EN canônica (agentes); /documentacao/ PT arquivo; cada entrada tem lang — não troque de idioma silenciosamente. "
        "Status por fase: agent-index.json > metadata.canonical_status.",
        f"- Candidata local: {package_version()}. Playground só valida forma. "
        "Efeitos via @extern/@cap do hospedeiro.",
        "Comando de negociação do protocolo: axiom negotiate <proposal>.",
        f"- Roteador canônico: {base}/llms.txt; espelho byte-idêntico: {base}/documentacao/llms.txt (raiz do repo: llms.txt).",
        f"- Páginas Markdown: cada HTML anuncia seu espelho por rel=alternate.",
        "",
        "## Trinta exemplos executáveis",
    ]
    for case in manifest["cases"]:
        path = f"examples/casos_de_uso/{case['file']}"
        stem = pathlib.Path(case["file"]).stem
        mirror = f"{base}/documentacao/agent-examples/{case['id']}-{stem}.md"
        lines.append(
            f"- {case['id']} {case['title']} — esperado {case['expected']}; "
            f"Markdown: {mirror}; source: {raw}/{path}"
        )
    lines.extend([
        "",
        "## Limites de evidência",
        "- PROVED significa prova formal executada conforme o contrato da fase.",
        "- O manifesto informa tier e integridade; hash não prova correção semântica.",
        "- Fase 40 CLOSED_VERIFIED por reauditoria independente e aceite em sessão fria real.",
        "- Fase 41 CLOSED_VERIFIED no perfil local de capacidades e recuperação (fechamento local sobre o PASS R6 2f4030f3 + prontidão EOF 20439b94; ver AX-PHASE41-003_FECHAMENTO.md).",
        "- Fase 42 CLOSED_VERIFIED na entrega auditada 217ffcf4, com parecer independente PASS e aceite do operador. Fase 43 CLOSED_VERIFIED em 641c200b, com reauditoria final, aceite do operador e dispensa expressa da evidência live. Fase 44 CLOSED_VERIFIED.",
        "- A decisão de fechamento e seu commit constam no ledger canônico do manifesto. "
        "Leia a página de status para o escopo da evidência de cada fase.",
        "",
    ])
    return "\n".join(lines)


def run(output: pathlib.Path, pages: list, status_compact: str) -> dict:
    mirrors = generate_documentacao_mirrors(output, pages)
    inject_alternates(output, mirrors)
    manifest_path = ROOT / "examples" / "casos_de_uso" / "manifest.json"
    examples = generate_examples_entries(manifest_path, output)
    study = generate_study_mirrors(ROOT / "docs" / "study")
    agent_page = generate_agent_mode_page(output, status_compact)
    entries = mirrors + examples + study + [agent_page]
    inject_copy_controls(output, status_compact)
    counts = {
        "total": len(entries),
        "documentacao": len(mirrors) + 1,
        "study": len(study),
        "examples": len(examples),
        "normative": sum(1 for e in entries if e["tier"] == "normative"),
        "reference": sum(1 for e in entries if e["tier"] == "reference"),
        "archive": sum(1 for e in entries if e["tier"] == "archive"),
        "example": sum(1 for e in entries if e["tier"] == "example"),
    }
    write_agent_index(output, entries, status_compact, counts)
    docs_root = ROOT / "docs"
    # Feedback language follows the PAGE language (items B/E): EN
    # pages get English transient states, PT pages keep Portuguese.
    script = """const copyFeedback = new WeakMap();
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-agent-copy], [data-agent-copy-value]')
    .forEach(button => { button.hidden = false; });
});
document.addEventListener('click', async event => {
  const button = event.target.closest('[data-agent-copy], [data-agent-copy-value]');
  if (!button) return;
  const status = button.parentElement.querySelector('[data-agent-copy-status]');
  const pt = (document.documentElement?.lang ?? '').toLowerCase().startsWith('pt');
  const original = copyFeedback.get(button)?.original ?? button.textContent;
  const showFeedback = (state, label, message) => {
    clearTimeout(copyFeedback.get(button)?.timer);
    button.textContent = label;
    button.dataset.copyFeedback = state;
    if (status) status.textContent = message;
    const timer = setTimeout(() => {
      button.textContent = original;
      delete button.dataset.copyFeedback;
      if (status) status.textContent = '';
      copyFeedback.delete(button);
    }, 1500);
    copyFeedback.set(button, { original, timer });
  };
  try {
    let value = button.dataset.agentCopyValue;
    if (value === undefined) {
      const response = await fetch(button.dataset.agentCopy);
      if (!response.ok) throw new Error('fetch failed');
      value = await response.text();
    }
    await navigator.clipboard.writeText(value);
    showFeedback('success', pt ? 'Copiado' : 'Copied', pt ? 'Copiado.' : 'Copied.');
  } catch (_) {
    showFeedback('failure', pt ? 'Cópia falhou' : 'Copy failed',
      pt ? 'Cópia indisponível; use o link Markdown.' : 'Copy failed; use the Markdown link.');
  }
});
"""
    # Tokens reused literally from docs/study/site.css (editorial):
    # bg #f4f1ea/#fbfaf6, text #1c1915, muted #5f584e/#6e675d, border
    # #e3dcd0, focus #7c2f24, mono IBM Plex Mono, radius 3px, wrap
    # width min(72rem,100%) padding 0 1rem. No new hex values.
    css = (
        ".agent-mode{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .75rem;"
        "font-family:\"IBM Plex Mono\",ui-monospace,monospace;font-size:.75rem;line-height:1.5;color:#6e675d}"
        ".agent-mode a{color:inherit;text-decoration:none}"
        ".agent-mode a:hover{color:#1c1915;text-decoration:underline;text-underline-offset:3px}"
        ".agent-mode button,.agent-mode-page button{font-family:\"IBM Plex Mono\",ui-monospace,monospace;"
        "font-size:.75rem;line-height:1.5;border:1px solid #e3dcd0;border-radius:3px;padding:.15rem .45rem;"
        "background:transparent;color:#5f584e;cursor:pointer;min-width:7.5em}"
        ".agent-mode button:hover,.agent-mode-page button:hover{color:#1c1915}"
        ".agent-mode button:focus-visible,.agent-mode-page button:focus-visible,.agent-mode a:focus-visible,"
        ".agent-mode-page a:focus-visible{outline:2px solid #7c2f24;outline-offset:2px}"
        ".agent-mode [aria-live],.agent-mode-page [aria-live]{font-family:\"IBM Plex Mono\",ui-monospace,monospace;"
        "font-size:.75rem;color:#6e675d;display:inline-block;margin-left:.5rem;vertical-align:middle}"
        ".agent-mode--study{width:min(72rem,100%);margin:0 auto;padding:.45rem 1rem;border-bottom:1px solid #e3dcd0;background:#fbfaf6}"
        ".agent-mode--landing{width:min(72rem,100%);margin:0 auto;padding:.2rem 1rem;"
        "align-items:center;gap:.25rem 1rem;color:#5f584e}"
        ".agent-mode--landing .agent-markdown{display:inline-flex;position:relative;align-items:center;gap:.5rem}"
        ".agent-mode--landing button{width:16ch;min-height:1.65rem}"
        ".agent-mode--landing button[data-copy-feedback=success]{border-color:#5f584e}"
        ".agent-mode--landing [data-agent-copy-status]{position:absolute;width:1px;height:1px;"
        "margin:0;overflow:hidden;clip-path:inset(50%);white-space:nowrap}"
        ".agent-mode--docs{margin:0;padding:.45rem 0;border-bottom:1px solid #e3dcd0}"
        ".agent-mode-page{max-width:54rem;margin:clamp(1rem,4vw,3rem) auto;padding:clamp(1rem,4vw,2rem);"
        "line-height:1.6;color:#1c1915;background:#f4f1ea;font-family:\"IBM Plex Sans\",ui-sans-serif,system-ui,sans-serif}"
        ".agent-mode-page pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0ebe3;padding:.9rem 1rem;"
        "border-radius:3px;font-family:\"IBM Plex Mono\",ui-monospace,monospace}"
        ".agent-mode-page code{font-family:\"IBM Plex Mono\",ui-monospace,monospace;background:#f0ebe3;"
        "padding:.05em .3em;border-radius:3px}"
        ".agent-mode-endpoints{gap:.65rem 1rem;padding:.65rem 0;border-block:1px solid #e3dcd0}"
        ".agent-mode-page .agent-mode-endpoints a{color:#5f584e;text-decoration:underline;text-underline-offset:3px}"
        ".agent-mode-page .ax-status-bar{border-left:3px solid #e3dcd0;padding-left:.75rem;color:#5f584e}"
        "@media(max-width:600px){.agent-mode{align-items:flex-start}.agent-mode-page{margin:.5rem auto;padding:1rem}}\n"
    )
    (docs_root / "agent-mode.js").write_text(script, encoding="utf-8")
    (docs_root / "agent-mode.css").write_text(css, encoding="utf-8")
    (output / "agent-mode.js").write_text(script, encoding="utf-8")
    (output / "agent-mode.css").write_text(css, encoding="utf-8")
    bundle = build_normative_bundle(output, entries, manifest_path)
    (docs_root / "llms-normative.txt").write_bytes(bundle.read_bytes())
    router = build_router_txt(status_compact).encode("utf-8")
    (output / "llms.txt").write_bytes(router)
    (ROOT / "llms.txt").write_bytes(router)
    (docs_root / "llms.txt").write_bytes(router)
    return counts
