"""Structural fidelity checks for F38 agent-facing documentation."""
from html.parser import HTMLParser
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, unquote
import markdown

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class Content(HTMLParser):
    """Capture ordered headings, list items, inline code, blocks and table cells."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.active = []
        self.items = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"):
            return
        attrs = dict(attrs)
        classes = set(attrs.get("class", "").split())
        ignore = bool(self.ignored or tag in ("nav", "script", "style", "button") or
                      classes.intersection({"headerlink", "ax-status-bar"}))
        self.stack.append((tag, ignore))
        if ignore:
            self.ignored += 1
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "th", "td", "pre") or (
                tag == "code" and not any(item[0] == "pre" for item in self.active)):
            item = [tag, [], len(self.items)]
            self.items.append(item)
            self.active.append(item)

    def handle_startendtag(self, tag, attrs):
        if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"):
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        matches = [i for i, (name, _) in enumerate(self.stack) if name == tag]
        if not matches:
            return
        while len(self.stack) > matches[-1]:
            name, ignored = self.stack.pop()
            if ignored:
                self.ignored -= 1
                continue
            for item in reversed(self.active):
                if item[0] == name:
                    self.active.remove(item)
                    break

    def handle_data(self, data):
        if not self.ignored:
            for item in self.active:
                item[1].append(data)

    def result(self):
        output = []
        for tag, pieces, _ in self.items:
            value = "".join(pieces)
            if tag == "tr":
                value = ""
            elif tag == "pre":
                # HTML and Markdown both end fenced blocks with one newline.
                value = value.removesuffix("\n")
            else:
                value = re.sub(r"\s+", " ", value).strip()
            output.append((tag, value))
        return output


def parse(fragment):
    parser = Content()
    parser.feed(fragment)
    return parser.result()


def extract_html(entry, html):
    path = entry["html_path"]
    if path.startswith("study/"):
        title = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
        body = re.search(r'<div class="body">(.*?)<nav class="pager">', html, re.S)
        if not title or not body:
            raise ValueError("missing study content: " + path)
        return "<h1>" + title.group(1) + "</h1>" + body.group(1)
    if path == "index.html":
        match = re.search(r"<main[^>]*>(.*?)</main>", html, re.S)
    elif path == "documentacao/agent-mode/index.html":
        match = re.search(r"<main[^>]*>(.*?)</main>", html, re.S)
    else:
        match = re.search(r'<article[^>]*class="md-content__inner md-typeset"[^>]*>(.*?)</article>', html, re.S)
    if not match:
        raise ValueError("missing article: " + path)
    return match.group(1)


def compare(entry, docs=DOCS):
    html = (docs / entry["html_path"]).read_text(encoding="utf-8")
    md = (docs / entry["md_path"]).read_text(encoding="utf-8")
    if not md.startswith("---\n"):
        raise ValueError("missing front matter: " + entry["md_path"])
    body = md.split("---", 2)[2]
    try:
        left = parse(extract_html(entry, html))
    except ValueError as exc:
        raise ValueError("HTML: " + str(exc)) from exc
    try:
        right = parse(markdown.markdown(body, extensions=["tables", "fenced_code"]))
    except ValueError as exc:
        raise ValueError("MD: " + str(exc)) from exc
    return left, right


def missing_routes(text, docs):
    base = "https://verticecyber.github.io/AXIOM-0/"
    urls = re.findall(r"https://verticecyber\.github\.io/AXIOM-0/[^\s;]+", text)
    if not urls:
        raise ValueError("router has no Pages URLs")
    missing = []
    for raw in urls:
        url = raw.rstrip(".,)")
        rel = unquote(urlsplit(url).path.removeprefix("/AXIOM-0/"))
        dest = (docs / rel).resolve()
        if not dest.is_relative_to(docs.resolve()) or not (dest.is_file() or (dest / "index.html").is_file()):
            missing.append(url)
    return missing

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--docs", type=Path, default=DOCS)
    parser.add_argument("--router", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.docs / "agent-index.json").read_text(encoding="utf-8"))
    entries = [entry for entry in manifest["documents"] if entry["tier"] == "normative" or entry["surface"] == "study"]
    studies = [e for e in entries if e["surface"] == "study"]
    if len(studies) != 13:
        raise ValueError("expected 13 study chapters")
    failures = []
    cases = 0
    for entry in entries:
        try:
            source, target = compare(entry, args.docs)
        except (ValueError, OSError) as error:
            failures.append({"id": entry["id"], "error": str(error)})
            continue
        cases += len(source)
        if source != target:
            first = next((i for i, pair in enumerate(zip(source, target)) if pair[0] != pair[1]), min(len(source), len(target)))
            failures.append({"id": entry["id"], "at": first,
                             "html": source[first:first+1], "md": target[first:first+1],
                             "counts": [len(source), len(target)]})
    router_path = args.router or args.docs / "llms.txt"
    for url in missing_routes(router_path.read_text(encoding="utf-8"), args.docs):
        failures.append({"id": "router", "missing": url})
    bundle = (args.docs / "llms-normative.txt").read_text(encoding="utf-8")
    contracts = next(e for e in entries if e["id"] == "study-contracts")
    contract_text = (args.docs / contracts["md_path"]).read_text(encoding="utf-8")
    if "x > 0 AND x < 0" not in contract_text or any(token not in contract_text for token in ("PRE", "POST", "INV", "TEST")):
        failures.append({"id": "study-contracts", "error": "missing clauses or comparator"})
    if contract_text not in bundle:
        failures.append({"id": "study-contracts", "error": "complete chapter absent from bundle"})
    print(json.dumps({"documents": len(entries), "study": len(studies), "cases": cases,
                      "ignored": ["navigation", "buttons", "scripts", "style", "status bar", "heading permalinks", "landing playground controls"],
                      "failures": failures}, ensure_ascii=False))
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
