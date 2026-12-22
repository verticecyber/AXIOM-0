"""Agent reading mode generator (Phase 37, AX-AGENT-MODE).

Invoked by scripts/build_documentacao.py after the MkDocs build.
Emits, next to every generated content page, a clean Markdown mirror
(zero HTML chrome), a structured agent-index.json manifest, the
normative bundle llms-normative.txt, study mirrors, and injects
<link rel="alternate" type="text/markdown"> into every mirrored page.

Determinism: sorted iteration, sort_keys JSON, no timestamps.
Study mirrors are hand-maintained sources under docs/study/*.md
generated once from the study HTML (see docs/study/README-agent.md);
this module only regenerates/verifies them deterministically from
the study HTML bodies when invoked with --refresh-study.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import pathlib
import re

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


def approx_tokens(data: bytes) -> int:
    return -(-len(data.decode("utf-8")) // 4)


def _clean(fragment: str) -> str:
    text = _TAG_RE.sub("", fragment)
    text = _html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def _md_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("|", "\\|")


def _html_to_markdown(fragment: str) -> str:
    """Convert the article body of a generated page to clean Markdown.

    Handles the subset MkDocs Material emits for this corpus:
    headings, paragraphs, lists, tables, fenced code blocks (with or
    without line-number anchors), admonitions (flattened to text) and
    inline code/links. Deterministic; no external parser dependency.
    """
    fragment = _STATUSBAR_RE.sub("", fragment)

    def _code(m: re.Match) -> str:
        inner = re.sub(r'<a id="__codelineno-[^"]*"[^>]*></a>', "", m.group(1))
        plain = _html.unescape(_TAG_RE.sub("", inner))
        return f"\n\n```\n{plain.rstrip()}\n```\n\n"

    fragment = _CODEBLOCK_RE.sub(_code, fragment)

    # Tables: rows to pipe lines.
    def _table(m: re.Match) -> str:
        rows = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S):
            cells = [_clean(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)]
            if cells:
                rows.append("| " + " | ".join(_md_escape(c) for c in cells) + " |")
        return "\n" + "\n".join(rows) + "\n"

    fragment = re.sub(r"<table[^>]*>(.*?)</table>", _table, fragment, flags=re.S)

    def _head(m: re.Match) -> str:
        level = int(m.group(1))
        text = _clean(m.group(2)).replace("¶", "").strip()
        return f"\n{'#' * level} {text}\n"

    fragment = _H_RE.sub(_head, fragment)

    def _para(m: re.Match) -> str:
        text = _clean(m.group(1))
        return f"\n{text}\n" if text else "\n"

    fragment = _P_RE.sub(_para, fragment)

    def _item(m: re.Match) -> str:
        text = _clean(m.group(1))
        return f"- {text}\n" if text else ""

    fragment = _LI_RE.sub(_item, fragment)

    # Inline code and links survive as text; images/links keep their text.
    fragment = re.sub(r"<code[^>]*>(.*?)</code>", lambda m: f"`{_clean(m.group(1))}`",
                      fragment, flags=re.S)
    fragment = re.sub(r'<a[^>]*href="([^"]*)"[^>]*>(.*?)</a>',
                      lambda m: f"[{_clean(m.group(2))}]({m.group(1)})",
                      fragment, flags=re.S)
    fragment = _TAG_RE.sub("", fragment)
    fragment = _html.unescape(fragment)
    lines = [ln.rstrip() for ln in fragment.splitlines()]
    out = []
    for ln in lines:
        if not ln.strip() and (not out or not out[-1].strip()):
            continue
        out.append(ln)
    return "\n".join(out).strip() + "\n"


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
        fm = _front_matter(title, tier, "pt", info["src"], dst)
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
            "html_path": dst,
            "md_path": dst_md,
            "source_repo_path": info["src"],
            "bytes_md": len(data),
            "approx_tokens_md": approx_tokens(data),
            "sha256_md": hashlib.sha256(data).hexdigest(),
            "headings": _headings_of(body)[:40],
        })
    return entries


def inject_alternates(output: pathlib.Path, mirrors: list) -> None:
    have = {e["html_path"] for e in mirrors}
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
        nav = (f'<nav class="agent-mode" aria-label="Agent reading mode"><a href="{md_href}">Markdown</a> | '
               f'<a href="{root_prefix}agent-index.json">Agent index</a> | '
               f'<a href="{root_prefix}llms-normative.txt">Normative bundle</a> | '
               f'<a href="{root_prefix}llms.txt">llms.txt</a> | '
               f'<a href="{root_prefix}agent-mode/index.html">Agent mode</a>'
               f'<button type="button" data-agent-copy="{md_href}" hidden>Copy Markdown</button>'
               f'<span data-agent-copy-status aria-live="polite"></span></nav>')
        text = re.sub(r'<nav class="agent-mode"[^>]*>.*?</nav>', "", text, flags=re.S)
        text = re.sub(r"(<body\b[^>]*>)", lambda m: m.group(1) + "\n" + nav, text, count=1, flags=re.I)
        script_src = root_prefix + "agent-mode.js"
        text = re.sub(r'<script src="[^"]*agent-mode\.js" defer></script>\s*', "", text)
        text = text.replace("</body>", f'<script src="{script_src}" defer></script>\n</body>', 1)
        css_href = root_prefix + "agent-mode.css"
        text = re.sub(r'<link rel="stylesheet" href="[^"]*agent-mode\.css">\s*', "", text)
        text = text.replace("</head>", f'<link rel="stylesheet" href="{css_href}">\n</head>', 1)
        if 'class="ax-status-bar"' not in text:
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
        md = (f"---\ntitle: {c['title']}\ntier: example\nlang: pt\nsource: examples/casos_de_uso/{c['file']}\nhtml: {html_rel}\n---\n\n# {c['title']}\n\nExpected: {c['expected']}; group: {c['group']}.\n\n{fence}axiom\n{source}{code_separator}{fence}\n")
        data = md.encode("utf-8")
        md_path = output / md_rel
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_bytes(data)
        html_path = output / html_rel
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text("<!doctype html><html lang=\"pt\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>" + _html.escape(c["title"]) + "</title><link rel=\"alternate\" type=\"text/markdown\" href=\"../" + pathlib.Path(md_rel).name + "\" title=\"Agent / Markdown version\"></head><body><nav class=\"agent-mode\" aria-label=\"Agent reading mode\"><a href=\"../" + pathlib.Path(md_rel).name + "\">Markdown</a> | <a href=\"../../agent-index.json\">Agent index</a> | <a href=\"../../llms-normative.txt\">Normative bundle</a> | <a href=\"../../llms.txt\">llms.txt</a></nav><main><h1>" + _html.escape(c["title"]) + "</h1><pre><code>" + _html.escape(source) + "</code></pre></main></body></html>\n", encoding="utf-8")
        entries.append({"id": f"exemplo-{c['id']}", "title": c["title"], "surface": "examples", "tier": "example", "lang": "pt", "html_path": html_rel, "md_path": md_rel, "source_repo_path": f"examples/casos_de_uso/{c['file']}", "bytes_md": len(data), "approx_tokens_md": approx_tokens(data), "sha256_md": hashlib.sha256(data).hexdigest(), "headings": [f"# {c['title']}"], "expected": c["expected"], "group": c["group"], "points": c["points"]})
    return entries


def generate_study_mirrors(study_dir: pathlib.Path) -> list:
    """Regenerate Markdown mirrors from the maintained study HTML bodies."""
    entries = []
    for page in sorted(study_dir.glob("*.html")):
        md = page.with_suffix(".md")
        text = page.read_text(encoding="utf-8")
        match = re.search(r"<main[^>]*>(.*?)</main>", text, re.S)
        if not match:
            continue
        body = _html_to_markdown(match.group(1))
        title = _title_of(body, page.stem)
        full = _front_matter(title, "normative", "en", f"docs/study/{page.name}", page.name) + body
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
            "md_path": f"../study/{md.name}",
            "source_repo_path": f"docs/study/{md.name}",
            "bytes_md": len(data),
            "approx_tokens_md": approx_tokens(data),
            "sha256_md": hashlib.sha256(data).hexdigest(),
            "headings": _headings_of(body)[:40],
        })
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
        parts.append((ROOT / "docs" / e["md_path"].replace("../", "", 1)).read_text(encoding="utf-8"))
        parts.append("")
    normative = [e for e in entries
                 if e["surface"] == "documentacao" and e["tier"] in ("normative", "reference", "example")]
    for e in normative:
        parts.append(f"=== DOC: {e['id']} ===")
        parts.append(f"source: {e['source_repo_path']} | html: {e['html_path']}")
        parts.append("")
        parts.append((output / e["md_path"]).read_text(encoding="utf-8"))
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


def write_agent_index(output: pathlib.Path, entries: list, status_compact: str,
                      counts: dict) -> pathlib.Path:
    phases = {str(n): "CLOSED_VERIFIED" for n in range(26, 38)}
    doc = {
        "schema_version": 1,
        "metadata": {
            "project": "AXIOM-0",
            "generated_by": "scripts/build_documentacao.py",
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
    md = (
        "---\ntitle: Modo Agente do AXIOM-0\ntier: normative\nlang: pt\n"
        "source: scripts/agent_mode.py\nhtml: agent-mode/index.html\n---\n\n"
        "# Modo Agente do AXIOM-0\n\n"
        f"Status: {status_compact}\n\n"
        "Leia primeiro o manifesto e selecione documentos por tier e orçamento. "
        "O pacote normativo contém o estudo, as referências ativas e os 30 exemplos; "
        "o arquivo de auditoria histórica fica fora do pacote.\n\n"
        "## Endpoints\n\n"
        "- [Manifesto JSON](../agent-index.json)\n"
        "- [Pacote normativo](../llms-normative.txt)\n"
        "- [Roteador llms.txt](../llms.txt)\n"
        "- [Manual de estudo](https://verticecyber.github.io/AXIOM-0/study/overview.md)\n"
        "- [Documentação completa](../)\n\n"
        "## Instrução para outro agente\n\n"
        "Leia llms.txt; use agent-index.json para selecionar páginas por tier, "
        "idioma e orçamento; carregue o espelho Markdown da página necessária; "
        "consulte llms-normative.txt para o núcleo atual. Trate os relatórios "
        "arquivados como evidência histórica e não como estado vigente.\n"
    )
    md_path.write_text(md, encoding="utf-8")
    html_path = page_dir / "index.html"
    html = (
        '<!doctype html><html lang="pt"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Modo Agente — AXIOM-0</title>'
        '<link rel="alternate" type="text/markdown" href="index.md" title="Agent / Markdown version">'
        '<link rel="stylesheet" href="../agent-mode.css"></head><body>'
        '<main class="agent-mode-page"><h1>Modo Agente do AXIOM-0</h1>'
        f'<p class="agent-mode-status">{_html.escape(status_compact)}</p>'
        '<p>Use o manifesto para selecionar documentos por camada e orçamento. '
        'O pacote normativo reúne o estudo, as referências ativas e os 30 exemplos; '
        'o arquivo de auditoria histórica fica fora do pacote.</p>'
        '<nav class="agent-mode-endpoints" aria-label="Endpoints para agentes">'
        '<a href="../llms.txt">Roteador llms.txt</a>'
        '<a href="../agent-index.json">Manifesto JSON</a>'
        '<a href="../llms-normative.txt">Pacote normativo</a>'
        '<a href="https://verticecyber.github.io/AXIOM-0/study/overview.md">Manual de estudo Markdown</a>'
        '<a href="../exemplos/00-indice/">Trinta exemplos</a>'
        '<a href="index.md">Esta página em Markdown</a>'
        '</nav>'
        '<h2>Instrução para copiar</h2>'
        '<p><button type="button" data-agent-copy-value="Leia llms.txt; use agent-index.json para selecionar páginas por tier, idioma e orçamento; carregue o espelho Markdown da página necessária; consulte llms-normative.txt para o núcleo atual. Trate os relatórios arquivados como evidência histórica, não como estado vigente." hidden>Copiar instrução</button>'
        '<span data-agent-copy-status aria-live="polite"></span></p>'
        '<h2>Esta página</h2><p><button type="button" data-agent-copy="index.md" hidden>Copiar Markdown limpo</button>'
        '<span data-agent-copy-status aria-live="polite"></span></p>'
        '</main><script src="../agent-mode.js" defer></script></body></html>\n'
    )
    html_path.write_text(html, encoding="utf-8")
    data = md_path.read_bytes()
    return {
        "id": "agent-mode",
        "title": "Modo Agente do AXIOM-0",
        "surface": "documentacao",
        "tier": "normative",
        "lang": "pt",
        "html_path": "agent-mode/index.html",
        "md_path": "agent-mode/index.md",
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
        "Phases 17-37 CLOSED_VERIFIED; Phase 38 PLANNED.",
        "Limite: índices, hashes e exemplos não substituem execução nem re-auditoria.",
        "",
        "## Ordem de leitura",
        "1. Leia agent-index.json; filtre por tier, idioma e orçamento.",
        "2. Carregue o espelho Markdown da página selecionada.",
        "3. Use llms-normative.txt para o núcleo atual; auditoria histórica fica fora dele.",
        "",
        "## Endpoints",
        f"- Modo Agente: {base}/documentacao/agent-mode/",
        f"- Manifesto: {base}/agent-index.json",
        f"- Pacote normativo: {base}/llms-normative.txt",
        f"- Documentação completa: {base}/documentacao/",
        f"- Índice dos exemplos: {base}/documentacao/exemplos/00-indice/",
        f"- Manual de estudo: {base}/study/overview.md",
        "Comando de negociação do protocolo: axiom negotiate <proposal>.",
        f"- Cópias do roteador: {base}/documentacao/llms.txt e {base}/llms.txt; a cópia da raiz do repo é llms.txt.",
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
            f"Markdown: {mirror}; source path: {path}; source: {raw}/{path}"
        )
    lines.extend([
        "",
        "## Limites de evidência",
        "- PROVED significa prova formal executada conforme o contrato da fase.",
        "- O manifesto informa tier e integridade; hash não prova correção semântica.",
        "- Fase 38 PLANNED; nenhuma fase declara CLOSED_VERIFIED sem re-auditoria independente.",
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
    script = (
        "document.addEventListener('DOMContentLoaded', () => { "
        "document.querySelectorAll('[data-agent-copy], [data-agent-copy-value]').forEach(button => { button.hidden = false; }); });\n"
        "document.addEventListener('click', async (event) => { "
        "const button = event.target.closest('[data-agent-copy], [data-agent-copy-value]'); if (!button) return; "
        "const status = button.parentElement.querySelector('[data-agent-copy-status]'); "
        "const pt = (((document.documentElement || {}).lang) || '').toLowerCase().startsWith('pt'); "
        "const original = button.textContent; "
        "try { let value = button.dataset.agentCopyValue; if (value === undefined) { "
        "const response = await fetch(button.dataset.agentCopy); if (!response.ok) throw new Error('fetch failed'); "
        "value = await response.text(); } await navigator.clipboard.writeText(value); "
        "if (status) status.textContent = pt ? 'Copiado.' : 'Copied.'; "
        "button.textContent = pt ? 'Copiado' : 'Copied'; "
        "setTimeout(() => { button.textContent = original; }, 1600); } "
        "catch (_) { if (status) status.textContent = pt ? 'Cópia indisponível; use o link Markdown.' : 'Copy failed; use the Markdown link.'; "
        "button.textContent = pt ? 'Cópia falhou' : 'Copy failed'; "
        "setTimeout(() => { button.textContent = original; }, 1600); } });\n"
    )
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
        ".agent-mode--docs{margin:0;padding:.45rem 0;border-bottom:1px solid #e3dcd0}"
        ".agent-mode-page{max-width:54rem;margin:clamp(1rem,4vw,3rem) auto;padding:clamp(1rem,4vw,2rem);"
        "line-height:1.6;color:#1c1915;background:#f4f1ea;font-family:\"IBM Plex Sans\",ui-sans-serif,system-ui,sans-serif}"
        ".agent-mode-page pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0ebe3;padding:.9rem 1rem;"
        "border-radius:3px;font-family:\"IBM Plex Mono\",ui-monospace,monospace}"
        ".agent-mode-page code{font-family:\"IBM Plex Mono\",ui-monospace,monospace;background:#f0ebe3;"
        "padding:.05em .3em;border-radius:3px}"
        ".agent-mode-endpoints{display:flex;flex-wrap:wrap;gap:.65rem 1rem}"
        ".agent-mode-status{border-left:3px solid #e3dcd0;padding-left:.75rem;color:#5f584e}"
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
