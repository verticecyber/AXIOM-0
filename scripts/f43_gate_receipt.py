"""Phase 43 gate receipt assembly/validation (used by check_phase43.sh).

Reads the NDJSON step records accumulated by the gate shell script,
assembles one JSON object with a JSON library, publishes it by
rename, and validates it on readback (schema, HEAD/tree, step
classifications, relative log paths and SHA-256 of every log).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
from pathlib import Path


def assemble(evidence: Path, head: str, tree: str, result: str, reason: str) -> Path:
    steps = []
    steps_file = evidence / ".steps.ndjson"
    if steps_file.exists():
        steps = [json.loads(line)
                 for line in steps_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    doc = {
        "schema": "axiom.phase43-gate.v1",
        "head": head,
        "tree": tree,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "evidence": str(evidence),
        },
        "result": result,
        "reason": reason or None,
        "steps": steps,
    }
    tmp = evidence / "status.json.tmp"
    tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, evidence / "status.json")
    return evidence / "status.json"


def validate(evidence: Path, head: str, tree: str) -> dict:
    doc = json.loads((evidence / "status.json").read_text(encoding="utf-8"))
    if doc.get("schema") != "axiom.phase43-gate.v1":
        raise ValueError(f"schema:{doc.get('schema')}")
    if doc.get("head") != head or doc.get("tree") != tree:
        raise ValueError("head/tree mismatch")
    if doc.get("result") not in ("PASS", "FAIL"):
        raise ValueError(f"result:{doc.get('result')}")
    for step in doc.get("steps", []):
        if step.get("classification") not in ("PASS", "FAIL", "UNAVAILABLE"):
            raise ValueError(f"classification:{step.get('name')}")
        rel = step.get("log", "")
        if rel.startswith("/") or ".." in Path(rel).parts:
            raise ValueError(f"log path:{rel}")
        target = evidence / rel
        if not target.is_file():
            raise ValueError(f"log missing:{rel}")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest != step.get("log_sha256"):
            raise ValueError(f"log sha mismatch:{rel}")
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="F43 gate receipt helper")
    sub = ap.add_subparsers(dest="op", required=True)
    p_a = sub.add_parser("assemble")
    p_a.add_argument("--evidence", required=True)
    p_a.add_argument("--head", required=True)
    p_a.add_argument("--tree", required=True)
    p_a.add_argument("--result", required=True, choices=["PASS", "FAIL"])
    p_a.add_argument("--reason", default="")
    p_v = sub.add_parser("validate")
    p_v.add_argument("--evidence", required=True)
    p_v.add_argument("--head", required=True)
    p_v.add_argument("--tree", required=True)
    args = ap.parse_args(argv)
    evidence = Path(args.evidence)
    if args.op == "assemble":
        print(assemble(evidence, args.head, args.tree, args.result, args.reason))
        return 0
    doc = validate(evidence, args.head, args.tree)
    print(f"gate receipt validated: {doc['result']} steps: {len(doc['steps'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
