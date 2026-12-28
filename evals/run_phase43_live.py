"""Phase 43 live-evaluation entry (AX-EVAL-PROTO-001 track).

Fail-closed: without a complete, frozen operator admission (exact
backend/model/snapshot, exact endpoint, validity window, request
budget covering the full design, cost ceiling and provider-retention
declaration) this entry returns ``UNAVAILABLE`` with rc 2 and makes
zero empirical attempts. A simulated transport is never classified
as live. When admission is complete, one cold-process probe (primer
+ one public task, no canned answer) precedes the held-out protocol
run through the existing adapters; probe failures also yield
``UNAVAILABLE`` rather than any fallback.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ADMISSION_SCHEMA = "axiom.phase43-live-admission.v1"
_FIELDS = {
    "schema", "approved", "backend", "model", "snapshot", "endpoint",
    "window_start_utc", "window_end_utc", "max_requests", "max_cost",
    "currency", "provider_retention",
}
_LIVE_BACKENDS = {"llamacpp", "ollama", "openai"}


def _unavailable(reason: str, **extra) -> int:
    report = {
        "schema": "axiom.phase43-live-report.v1",
        "status": "UNAVAILABLE",
        "empirical_claim": False,
        "attempts": 0,
        "reason": reason,
    }
    report.update(extra)
    print(json.dumps(report, sort_keys=True, ensure_ascii=False))
    return 2


def _parse_ts(text):
    if not isinstance(text, str):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def validate_admission(doc):
    """Returns (admission, None) or (None, reason)."""
    if not isinstance(doc, dict) or set(doc) != _FIELDS:
        return None, "admission_schema"
    if doc["schema"] != ADMISSION_SCHEMA or doc["approved"] is not True:
        return None, "admission_not_approved"
    if doc["backend"] == "simulated":
        return None, "simulated_not_live"
    if doc["backend"] not in _LIVE_BACKENDS:
        return None, "admission_backend"
    for field in ("model", "snapshot", "provider_retention"):
        if not isinstance(doc[field], str) or not doc[field].strip():
            return None, f"admission_{field}"
    endpoint = doc["endpoint"]
    if not isinstance(endpoint, str) or not endpoint.strip():
        return None, "admission_endpoint_missing"
    parsed = urlparse(endpoint)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None, "admission_endpoint_invalid"
    start, end = _parse_ts(doc["window_start_utc"]), _parse_ts(doc["window_end_utc"])
    if start is None or end is None or not start < end:
        return None, "admission_window"
    now = datetime.now(timezone.utc)
    if not (start <= now <= end):
        return None, "admission_window_not_current"
    if type(doc["max_requests"]) is not int or doc["max_requests"] <= 0:
        return None, "admission_max_requests"
    if isinstance(doc["max_cost"], bool) or not isinstance(doc["max_cost"], (int, float)) \
            or not doc["max_cost"] > 0:
        return None, "admission_max_cost"
    if not isinstance(doc["currency"], str) or len(doc["currency"]) != 3 \
            or not doc["currency"].isalpha():
        return None, "admission_currency"
    return doc, None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Phase 43 live evaluation (fail-closed)")
    ap.add_argument("--admission", default="", help="frozen live admission JSON")
    ap.add_argument("--log", default="")
    args = ap.parse_args(argv)

    if not args.admission:
        return _unavailable("live_admission_missing")
    try:
        doc = json.loads(Path(args.admission).read_text(encoding="utf-8"))
    except Exception:
        return _unavailable("live_admission_unreadable")
    admission, reason = validate_admission(doc)
    if admission is None:
        return _unavailable(reason)

    from evals.heldout_eval import heldout_tasks, run_heldout_eval
    from evals.run_live_llm_evals import _call_live_llm

    required = len(heldout_tasks()) * 3 * 5 * 2  # tasks x arms x seeds x attempts
    if admission["max_requests"] < required:
        return _unavailable(
            "insufficient_request_budget_for_design",
            required_requests=required,
            approved_requests=admission["max_requests"])

    calls = {"count": 0}

    def transport(prompt, seed, arm):
        calls["count"] += 1
        if calls["count"] > admission["max_requests"]:
            raise RuntimeError("request_budget_exceeded")
        return _call_live_llm(admission["backend"], admission["endpoint"],
                              admission["model"], prompt, gbnf=None,
                              seed=seed, temperature=0.0)

    # Cold-process probe: primer + one public task, no canned answer.
    try:
        from axiomc.resources import get_primer_text

        probe_prompt = (
            get_primer_text()
            + "\n--- TASK ---\nWrite a complete AXIOM-0 @core program for "
              "#soma_limitada (a,b in [0,1000000] -> sum in [0,2000000]).\n"
              "Reply with ONLY the complete program.\n")
        transport(probe_prompt, 0, "axiom")
    except Exception:
        return _unavailable(
            "endpoint_unavailable_or_incoherent",
            backend=admission["backend"], model=admission["model"],
            snapshot=admission["snapshot"], probe_attempts=1)

    try:
        report = run_heldout_eval(
            transport, seeds=(0, 1, 2, 3, 4), arms=("axiom", "python", "rust"),
            log_path=args.log or None, max_attempts=2,
            backend=admission["backend"], model=admission["model"])
    except Exception:
        return _unavailable("live_run_failed", probe_attempts=1,
                            transport_calls=calls["count"])
    out = {
        "schema": "axiom.phase43-live-report.v1",
        "status": "COMPLETED" if report.get("empirical_claim") else "COMPLETED_NO_CLAIM",
        "empirical_claim": bool(report.get("empirical_claim")),
        "backend": admission["backend"],
        "model": admission["model"],
        "snapshot": admission["snapshot"],
        "transport_calls": calls["count"],
        "required_requests": required,
        "approved_max_requests": admission["max_requests"],
        "approved_max_cost": admission["max_cost"],
        "currency": admission["currency"],
        "cost_observed": "UNAVAILABLE",
        "provider_retention": admission["provider_retention"],
        "protocol_report": report,
    }
    print(json.dumps(out, sort_keys=True, ensure_ascii=False))
    return 0 if report.get("empirical_claim") else 2


if __name__ == "__main__":
    sys.exit(main())
