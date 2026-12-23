#!/usr/bin/env python3
"""Phase 39 corpus replay: re-run fixed corpus cases through the local
oracle and compare subject hashes, obligations and verdicts against
the locked manifest. Tampering with subject, SMT2 digests or the
obligation list fails before acceptance. timeout_ms is not compared
(it is the remaining capsule budget at query time); rlimit/seed are.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from axiomc.local_oracle import run_check
from axiomc.oracle_contracts import SCHEMA, sha256_text


def replay(corpus_dir: pathlib.Path) -> dict:
    manifest_path = corpus_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != SCHEMA or not isinstance(manifest.get("cases"), list):
        return {"schema": SCHEMA, "corpus": str(corpus_dir), "ok": False,
                "cases": [], "error": "invalid manifest schema"}
    results = []
    all_ok = True
    for case in manifest["cases"]:
        cid = case.get("id", "?")
        problems = []
        rel = case.get("source", "")
        src_path = (corpus_dir / rel).resolve()
        try:
            src_path.relative_to(corpus_dir.resolve())
            src = src_path.read_text(encoding="utf-8")
        except Exception as exc:
            results.append({"id": cid, "ok": False, "detail": f"source unreadable: {exc}"})
            all_ok = False
            continue
        expected = case.get("expected") or {}
        if sha256_text(src) != expected.get("subject_sha256"):
            problems.append("subject_sha256 mismatch (tampered source or manifest)")
            results.append({"id": cid, "ok": False, "detail": "; ".join(problems)})
            all_ok = False
            continue
        res = run_check({"schema": SCHEMA, "operation": "check", "source": src},
                        config=case.get("config"))
        if res.get("status") != expected.get("status"):
            problems.append(f"status {res.get('status')} != expected {expected.get('status')}")
        if res.get("verification_status") != expected.get("verification_status"):
            problems.append("verification_status mismatch")
        receipt = res.get("receipt") or {}
        if receipt.get("pre_satisfiable") != expected.get("pre_satisfiable"):
            problems.append("pre_satisfiable mismatch")
        got = [{"seq": o["seq"], "kind": o["kind"], "smt2_sha256": o["smt2_sha256"],
                "result": o["result"], "rlimit": o["params"]["rlimit"],
                "random_seed": o["params"]["random_seed"]}
               for o in receipt.get("obligations", [])]
        if got != expected.get("obligations"):
            problems.append("obligations mismatch (count/digest/result/params)")
        ok = not problems
        all_ok = all_ok and ok
        results.append({"id": cid, "ok": ok,
                        "detail": "; ".join(problems) if problems else "match"})
    return {"schema": SCHEMA, "corpus": str(corpus_dir), "ok": all_ok, "cases": results}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    report = replay(pathlib.Path(args.corpus))
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        for case in report["cases"]:
            print(f"{case['id']}: {'OK' if case['ok'] else 'FAIL'} {case['detail']}")
        print("REPLAY", "OK" if report["ok"] else "FAILED")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
