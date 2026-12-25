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


# This command replays the fixed Phase 39 corpus. The coverage contract
# must be independent of the manifest being checked.
REQUIRED_CASE_IDS = frozenset({
    "reserve_positive",
    "reconcile_positive",
    "soma_01_positive",
    "false_post_reserve",
    "vacuous_pre_soma",
    "reserve_inconclusive_rlimit",
})


def replay(corpus_dir: pathlib.Path) -> dict:
    def invalid(reason: str) -> dict:
        return {"schema": SCHEMA, "corpus": str(corpus_dir), "ok": False,
                "cases": [], "error": reason}

    try:
        manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return invalid("unable to read corpus manifest")
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        return invalid("invalid manifest schema")
    cases = manifest.get("cases")
    if not isinstance(cases, list) or any(
        not isinstance(case, dict)
        or not isinstance(case.get("id"), str)
        or not isinstance(case.get("source"), str)
        or not isinstance(case.get("expected"), dict)
        for case in cases
    ):
        return invalid("invalid corpus case shape")
    ids = [case["id"] for case in cases]
    if len(ids) != len(REQUIRED_CASE_IDS) or set(ids) != REQUIRED_CASE_IDS:
        return invalid("corpus must contain each of the six required F39 cases exactly once")

    results = []
    all_ok = True
    for case in cases:
        cid = case["id"]
        problems = []
        try:
            src_path = (corpus_dir / case["source"]).resolve()
            src_path.relative_to(corpus_dir.resolve())
            src = src_path.read_text(encoding="utf-8")
        except Exception as exc:
            results.append({"id": cid, "ok": False, "detail": f"source unreadable: {exc}"})
            all_ok = False
            continue
        expected = case["expected"]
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
        if "error" in report:
            print(report["error"], file=sys.stderr)
        for case in report["cases"]:
            print(f"{case['id']}: {'OK' if case['ok'] else 'FAIL'} {case['detail']}")
        print("REPLAY", "OK" if report["ok"] else "FAILED")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
