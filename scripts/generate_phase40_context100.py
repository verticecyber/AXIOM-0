#!/usr/bin/env python3
"""Deterministic generator for the G40-CONTEXTO fixture (exactly 100 capsules).

Writes only under examples/fubu_phase40/context100/ (or --output DIR):
capsules/<id>.ax for core/inc5, the five named callers, and 94 independent
identity capsules, plus manifest.json describing every capsule.
Re-running must leave the tree byte-identical.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "examples" / "fubu_phase40" / "context100"


def capsule(node, post, tests, body_lines, ret):
    lines = [
        "!AXIOM v0.1 @core",
        "",
        f"@node #{node}",
        "  IN: [x: Int64]",
        "  OUT: Int64",
        "  CAPS: []",
        "  BUDGET: [Steps<=32]",
        "  SPEC:",
        "    PRE: x >= 0 AND x <= 100",
        f"    POST: {post}",
    ]
    for inp, exp in tests:
        lines.append(f"    TEST: [{inp}] => {exp}")
    lines.append("  BODY:")
    for ln in body_lines:
        lines.append(f"    {ln}")
    lines.append(f"    RET {ret}")
    return "\n".join(lines) + "\n"


def build_entries():
    entries = []

    def add(cid, package, node, kind, text):
        entries.append({"id": cid, "path": f"capsules/{cid.replace('/', '_')}.ax",
                        "package": package, "version": "1.0.0",
                        "node": f"#{node}", "kind": kind, "text": text})

    add("core/inc5", "core", "inc5", "core",
        capsule("inc5", "OUT == x + 5", [(0, 5), (7, 12), (100, 105)],
                ["%r = ADD [x, 5]"], "%r"))
    for suffix in ("a", "b"):
        q = f"quote_{suffix}"
        add(q, f"quote{suffix}", q, "direct",
            capsule(q, "OUT == x + 6", [(0, 6), (7, 13), (100, 106)],
                    ["%a = CALL #inc5 [x]", "%r = ADD [%a, 1]"], "%r"))
    add("checkout_a", "checkouta", "checkout_a", "transitive",
        capsule("checkout_a", "OUT == x + 8", [(0, 8), (7, 15), (100, 108)],
                ["%a = CALL #quote_a [x]", "%r = ADD [%a, 2]"], "%r"))
    add("checkout_b", "checkoutb", "checkout_b", "transitive",
        capsule("checkout_b", "OUT == x + 8", [(0, 8), (7, 15), (100, 108)],
                ["%a = CALL #quote_b [x]", "%r = ADD [%a, 2]"], "%r"))
    add("row", "rowpkg", "row", "transitive",
        capsule("row", "OUT == x + 6", [(0, 6), (7, 13), (100, 106)],
                ["%a = CALL #quote_b [x]"], "%a"))
    for i in range(94):
        node = f"ind{i:02d}"
        add(node, node, node, "independent",
            capsule(node, "OUT == x", [(0, 0), (7, 7), (100, 100)],
                    ["%r = ADD [x, 0]"], "%r"))
    return entries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    out = Path(args.output).resolve()
    allowed = (ROOT / "examples" / "fubu_phase40" / "context100").resolve()
    if out != allowed and allowed not in out.parents:
        raise SystemExit(f"refusing to write outside {allowed}: {out}")
    entries = build_entries()
    assert len(entries) == 100
    (out / "capsules").mkdir(parents=True, exist_ok=True)
    manifest_entries = []
    for e in entries:
        (out / e["path"]).write_text(e["text"], encoding="utf-8")
        manifest_entries.append({k: e[k] for k in ("id", "path", "package", "version", "node", "kind")})
    manifest = {"schema": "axiom.f40.context100.v1", "total": len(entries),
                "capsules": manifest_entries}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    print(f"wrote {len(entries)} capsules to {out}")


if __name__ == "__main__":
    main()
