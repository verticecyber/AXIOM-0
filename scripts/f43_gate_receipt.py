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


_DOC_FIELDS = {"schema", "head", "tree", "environment", "result", "reason", "steps"}
_ENV_FIELDS = {"python", "platform", "evidence"}
_STEP_FIELDS = {"name", "classification", "expected_rc", "observed_rc", "log",
                "log_sha256", "command"}
# mandatory ordered steps of a PASS receipt; a FAIL receipt must be a
# non-empty prefix of this sequence ending in the failing step (the
# evidence-location refusal is a single-step FAIL of its own)
_MANDATORY = ["clean-tree", "dedicated-suite", "live-unavailable", "live-shape"]
_PASS_CLASS = {"clean-tree": "PASS", "dedicated-suite": "PASS",
               "live-unavailable": "UNAVAILABLE", "live-shape": "PASS"}
# rc fixed by the versioned gate entry for every mandatory step;
# a step whose declared expected_rc differs is not this gate's receipt
_STEP_RC = {"clean-tree": 0, "dedicated-suite": 0,
            "live-unavailable": 2, "live-shape": 0}


def validate(evidence: Path, head: str, tree: str) -> dict:
    doc = json.loads((evidence / "status.json").read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or set(doc) != _DOC_FIELDS:
        raise ValueError(f"document fields:{sorted(doc) if isinstance(doc, dict) else type(doc).__name__}")
    if doc.get("schema") != "axiom.phase43-gate.v1":
        raise ValueError(f"schema:{doc.get('schema')}")
    if doc.get("head") != head or doc.get("tree") != tree:
        raise ValueError("head/tree mismatch")
    if doc.get("result") not in ("PASS", "FAIL"):
        raise ValueError(f"result:{doc.get('result')}")
    env = doc.get("environment")
    if not isinstance(env, dict) or set(env) != _ENV_FIELDS:
        raise ValueError("environment fields")
    steps = doc.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps empty")
    names = []
    evidence_resolved = evidence.resolve()
    for step in steps:
        if not isinstance(step, dict) or set(step) != _STEP_FIELDS:
            raise ValueError(f"step fields:{step.get('name') if isinstance(step, dict) else '?'}")
        names.append(step["name"])
        if step.get("classification") not in ("PASS", "FAIL", "UNAVAILABLE"):
            raise ValueError(f"classification:{step.get('name')}")
        if type(step.get("expected_rc")) is not int or type(step.get("observed_rc")) is not int:
            raise ValueError(f"rc types:{step.get('name')}")
        fixed_rc = _STEP_RC.get(step.get("name"))
        if fixed_rc is not None and step["expected_rc"] != fixed_rc:
            raise ValueError(f"rc fixed mismatch:{step.get('name')}")
        if step.get("name") == "live-unavailable" \
                and step.get("classification") == "UNAVAILABLE":
            # the live JSON itself must prove zero attempts/no claim
            try:
                live_doc = json.loads(
                    (evidence / step["log"]).read_text(encoding="utf-8"))
            except Exception:
                raise ValueError("live log is not valid JSON") from None
            if live_doc.get("status") != "UNAVAILABLE" \
                    or live_doc.get("attempts") != 0 \
                    or live_doc.get("empirical_claim") is not False:
                raise ValueError("live log content not UNAVAILABLE/zero-claims")
        if not isinstance(step.get("command"), list) or not step["command"]:
            raise ValueError(f"command:{step.get('name')}")
        rel = step.get("log", "")
        if not isinstance(rel, str) or rel.startswith("/"):
            raise ValueError(f"log path:{rel}")
        target = (evidence / rel).resolve()
        if evidence_resolved not in target.parents and target != evidence_resolved:
            raise ValueError(f"log path escapes evidence:{rel}")
        if not target.is_file():
            raise ValueError(f"log missing:{rel}")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest != step.get("log_sha256"):
            raise ValueError(f"log sha mismatch:{rel}")
    if len(names) != len(set(names)):
        raise ValueError("duplicate step names")
    if doc["result"] == "PASS":
        if names != _MANDATORY:
            raise ValueError(f"PASS steps incomplete:{names}")
        if not isinstance(doc.get("reason"), (type(None), str)) or doc.get("reason"):
            raise ValueError("PASS reason must be empty")
        for step in steps:
            if step["classification"] != _PASS_CLASS[step["name"]]:
                raise ValueError(f"PASS classification:{step['name']}")
            if step["observed_rc"] != step["expected_rc"]:
                raise ValueError(f"PASS rc mismatch:{step['name']}")
    else:
        if not isinstance(doc.get("reason"), str) or not doc["reason"]:
            raise ValueError("FAIL reason missing")
        if names == ["evidence-location"]:
            if steps[0]["classification"] != "FAIL":
                raise ValueError("evidence-location step not FAIL")
        elif names != _MANDATORY[:len(names)]:
            raise ValueError(f"FAIL steps not a mandatory prefix:{names}")
        elif steps[-1]["classification"] != "FAIL" \
                or steps[-1]["observed_rc"] == steps[-1]["expected_rc"]:
            raise ValueError("FAIL must end in the failing step")
        for step in steps[:-1]:
            if step["observed_rc"] != step["expected_rc"]:
                raise ValueError(f"FAIL prefix step rc mismatch:{step['name']}")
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
