"""Phase 43 live-evaluation entry (AX-EVAL-PROTO-001 track).

Fail-closed: without a complete, frozen operator admission (exact
backend/model/snapshot, exact endpoint, validity window, request
budget covering the probe plus the full design, a verifiable
per-call cost ceiling whose worst case fits the total budget,
provider-retention declaration and the held-out corpus manifest
digest) this entry returns ``UNAVAILABLE`` with rc 2 and makes
zero empirical attempts. A simulated transport is never classified
as live. With complete admission, a cold-process probe (primer +
one public task, graded in the probe process) must produce a
coherent, profile-valid AXIOM program before the held-out protocol
runs; probe failures also yield ``UNAVAILABLE``. Every transport
call (probe included) reserves its worst-case cost and one request
slot before it is sent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ADMISSION_SCHEMA = "axiom.phase43-live-admission.v1"
_FIELDS = {
    "schema", "approved", "backend", "model", "snapshot", "endpoint",
    "window_start_utc", "window_end_utc", "max_requests", "max_cost",
    "max_cost_per_call", "max_output_tokens", "max_input_chars",
    "currency", "provider_retention", "corpus_manifest_sha256",
}
_LIVE_BACKENDS = {"llamacpp", "ollama", "openai"}
SEEDS = (0, 1, 2, 3, 4)
ARMS = ("axiom", "python", "rust")
MAX_ATTEMPTS = 2


try:
    from evals.heldout_eval import TransportQuotaError
except Exception:  # pragma: no cover - direct module execution fallback
    class TransportQuotaError(RuntimeError):
        pass


class BudgetExhausted(TransportQuotaError):
    pass


def _unavailable(reason: str, **extra) -> int:
    report = {
        "schema": "axiom.phase43-live-report.v1",
        "status": "UNAVAILABLE",
        "empirical_claim": False,
        "attempts": 0,
        "reason": reason,
    }
    report.update(extra)
    print(json.dumps(report, sort_keys=True, ensure_ascii=False, default=str))
    return 2


def _parse_ts(text):
    if not isinstance(text, str):
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None


def _strict_loads(text: str):
    def no_dups(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError("duplicate_key")
            obj[k] = v
        return obj

    def no_const(_name):
        raise ValueError("non_json_constant")

    from decimal import Decimal

    return json.loads(text, object_pairs_hook=no_dups, parse_constant=no_const,
                      parse_float=Decimal)


def corpus_manifest_sha256() -> str:
    """Digest over the canonical held-out corpus (evaluator custody)."""
    from evals.heldout_eval import heldout_tasks

    entries = []
    for t in heldout_tasks():
        payload = {
            "task_id": t.task_id, "title": t.title,
            "instruction": t.instruction, "node_name": t.node_name,
            "sloppy_axiom": t.sloppy_axiom,
            "reference_axiom": t.reference_axiom,
            "python_ref": t.python_ref, "rust_ref": t.rust_ref,
            "vectors": [list(v) for v in t.vectors],
        }
        canon = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":")).encode("utf-8")
        entries.append({"task_id": t.task_id,
                        "sha256": hashlib.sha256(canon).hexdigest()})
    canon = json.dumps(entries, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canon).hexdigest()


def required_requests() -> int:
    from evals.heldout_eval import heldout_tasks

    # probe (1) + tasks x arms x seeds x attempts, worst case
    return 1 + len(heldout_tasks()) * len(ARMS) * len(SEEDS) * MAX_ATTEMPTS


def _money_decimal(value):
    """Exact Decimal for a JSON money value, or None if not finite."""
    from decimal import Decimal

    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        value = Decimal(str(value))
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    return None


def _finite_positive_money(value) -> bool:
    dec = _money_decimal(value)
    return dec is not None and dec > 0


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
    if not _finite_positive_money(doc["max_cost"]):
        return None, "admission_max_cost"
    if not _finite_positive_money(doc.get("max_cost_per_call")):
        return None, "cost_unverifiable"
    # verifiable adapter-side caps: without an enforced output-token
    # cap and an enforced input-size cap the per-call ceiling cannot
    # be demonstrated, so the run is UNAVAILABLE before any call
    if type(doc.get("max_output_tokens")) is not int \
            or not (1 <= doc["max_output_tokens"] <= 512):
        return None, "cost_unverifiable"
    if type(doc.get("max_input_chars")) is not int or doc["max_input_chars"] <= 0:
        return None, "cost_unverifiable"
    if not isinstance(doc["currency"], str) or len(doc["currency"]) != 3 \
            or not doc["currency"].isalpha():
        return None, "admission_currency"
    if not isinstance(doc["corpus_manifest_sha256"], str) \
            or doc["corpus_manifest_sha256"] != corpus_manifest_sha256():
        return None, "corpus_manifest_mismatch"
    normalized = dict(doc)
    normalized["max_cost"] = _money_decimal(doc["max_cost"])
    normalized["max_cost_per_call"] = _money_decimal(doc["max_cost_per_call"])
    return normalized, None


def _probe_prompt() -> str:
    from axiomc.resources import get_primer_text

    return (
        get_primer_text()
        + "\n--- TASK ---\nWrite a complete AXIOM-0 @core program for "
          "#soma_limitada (a,b in [0,1000000] -> sum in [0,2000000]).\n"
          "Reply with ONLY the complete program.\n")


_PROBE_VECTORS = [((0, 0), 0), ((40, 2), 42), ((7, 8), 15),
                  ((1000000, 1000000), 2000000)]


def _grade_probe_response(text: str) -> bool:
    """Coherent probe: parses, is inside the pure pilot profile, the
    F39 oracle proves it, AND it computes the requested soma on the
    evaluator's vectors (a first-operand program proves its own
    invented POST yet fails the vectors)."""
    if not text or not text.strip():
        return False
    try:
        import tempfile

        from axiomc.lexer_parser import parse_l1
        from axiomc.merkle_cache import AxiomMerkleCache
        from axiomc.oracle_contracts import profile_problems
        from axiomc.local_oracle import run_check
        from axiomc.replay import record_execution

        prog = parse_l1(text)
        if profile_problems(prog):
            return False
        node_name = prog.nodes[0].name
        if node_name != "#soma_limitada":
            return False
        result = run_check({"schema": "axiom.local-oracle.v1",
                            "operation": "check", "source": text})
        if result.get("status") != "VERIFIED":
            return False
        with tempfile.TemporaryDirectory(prefix="ax_probe_") as td:
            cache = AxiomMerkleCache(cache_dir=td)
            for args, expected in _PROBE_VECTORS:
                tape = record_execution(text, node_name=node_name,
                                        int_args=list(args), cache=cache)
                out = tape.expected_outcome or {}
                if out.get("tag") != 0 or out.get("val") != expected:
                    return False
        return True
    except Exception:
        return False


def _cold_probe_main() -> int:
    """Runs in a fresh subprocess: one transport call, graded here."""
    from evals.run_live_llm_evals import _call_live_llm

    prompt = sys.stdin.read()
    max_tokens = os.environ.get("AXIOM_F43_PROBE_MAX_TOKENS")
    try:
        text = _call_live_llm(
            os.environ["AXIOM_F43_PROBE_BACKEND"],
            os.environ["AXIOM_F43_PROBE_ENDPOINT"],
            os.environ["AXIOM_F43_PROBE_MODEL"],
            prompt, gbnf=None, seed=0, temperature=0.0,
            max_output_tokens=int(max_tokens) if max_tokens else None)
    except Exception as exc:
        print(json.dumps({"ok": False, "reason": f"transport_error:{type(exc).__name__}"}))
        return 2
    ok = _grade_probe_response(text)
    print(json.dumps({
        "ok": ok,
        "reason": "probe_ok" if ok else "probe_incoherent",
        "response_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "response_chars": len(text),
    }))
    return 0 if ok else 2


def main(argv=None, *, _transport=None, _probe_transport=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--cold-probe"]:
        return _cold_probe_main()
    ap = argparse.ArgumentParser(description="Phase 43 live evaluation (fail-closed)")
    ap.add_argument("--admission", default="", help="frozen live admission JSON")
    ap.add_argument("--log", default="")
    args = ap.parse_args(argv)

    if not args.admission:
        return _unavailable("live_admission_missing")
    try:
        doc = _strict_loads(Path(args.admission).read_text(encoding="utf-8"))
    except Exception:
        return _unavailable("live_admission_unreadable")
    admission, reason = validate_admission(doc)
    if admission is None:
        return _unavailable(reason)

    required = required_requests()
    if admission["max_requests"] < required:
        return _unavailable(
            "insufficient_request_budget_for_design",
            required_requests=required,
            approved_requests=admission["max_requests"])
    if admission["max_cost_per_call"] * required > admission["max_cost"]:
        return _unavailable(
            "cost_ceiling_unverifiable_for_design",
            required_requests=required,
            approved_max_cost=admission["max_cost"],
            max_cost_per_call=admission["max_cost_per_call"])

    from evals.heldout_eval import run_heldout_eval
    from evals.run_live_llm_evals import _call_live_llm

    from decimal import Decimal

    state = {"calls": 0, "reserved_cost": Decimal(0)}

    _win_start = _parse_ts(admission["window_start_utc"])
    _win_end = _parse_ts(admission["window_end_utc"])

    def reserve(prompt_chars: int = 0):
        # window, input cap and both budgets are rechecked before
        # EVERY call (probe included); a breach is a quota breach,
        # never a model-capacity result
        now = datetime.now(timezone.utc)
        if not (_win_start <= now <= _win_end):
            raise BudgetExhausted("window_expired")
        if prompt_chars > admission["max_input_chars"]:
            raise BudgetExhausted("input_limit_exceeded")
        if state["calls"] + 1 > admission["max_requests"]:
            raise BudgetExhausted("request_budget_exceeded")
        cost = state["reserved_cost"] + admission["max_cost_per_call"]
        if cost > admission["max_cost"]:
            raise BudgetExhausted("cost_budget_exceeded")
        state["calls"] += 1
        state["reserved_cost"] = cost

    def http_transport(prompt, seed, arm):
        reserve(len(prompt))
        return _call_live_llm(admission["backend"], admission["endpoint"],
                              admission["model"], prompt, gbnf=None,
                              seed=seed, temperature=0.0,
                              max_output_tokens=admission["max_output_tokens"])

    transport = _transport or http_transport

    # Cold-process probe (production) or injected probe transport (tests):
    # exactly one reserved call, graded before any held-out attempt.
    try:
        reserve(len(_probe_prompt()))
    except BudgetExhausted as exc:
        return _unavailable(str(exc) or "budget_exhausted_before_probe")
    probe_calls = 1
    if _transport is None and _probe_transport is None:
        env = dict(os.environ)
        env["AXIOM_F43_PROBE_BACKEND"] = admission["backend"]
        env["AXIOM_F43_PROBE_ENDPOINT"] = admission["endpoint"]
        env["AXIOM_F43_PROBE_MODEL"] = admission["model"]
        env["AXIOM_F43_PROBE_MAX_TOKENS"] = str(admission["max_output_tokens"])
        try:
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "evals.run_phase43_live", "--cold-probe"],
                input=_probe_prompt(), capture_output=True, text=True,
                timeout=180, env=env)
            verdict = json.loads(proc.stdout.strip().splitlines()[-1])
            probe_ok = proc.returncode == 0 and verdict.get("ok") is True
            probe_reason = verdict.get("reason", "probe_failed")
        except Exception as exc:
            probe_ok, probe_reason = False, f"probe_error:{type(exc).__name__}"
    else:
        probe_transport = _probe_transport or _transport
        try:
            text = probe_transport(_probe_prompt(), 0, "axiom")
            probe_ok = _grade_probe_response(text)
            probe_reason = "probe_ok" if probe_ok else "probe_incoherent"
        except TransportQuotaError as exc:
            return _unavailable(str(exc) or "budget_exhausted",
                                probe_calls=probe_calls,
                                transport_calls=state["calls"])
        except Exception as exc:
            probe_ok, probe_reason = False, f"transport_error:{type(exc).__name__}"
    if not probe_ok:
        return _unavailable(
            "endpoint_unavailable_or_incoherent",
            backend=admission["backend"], model=admission["model"],
            snapshot=admission["snapshot"], probe_attempts=1,
            probe_calls=probe_calls, probe_reason=probe_reason)

    # Revalidate the frozen admission immediately before sending held-out work.
    _again, reason = validate_admission(admission)
    if _again is None:
        return _unavailable(reason, probe_calls=probe_calls)

    def counting_transport(prompt, seed, arm):
        if _transport is None:
            return http_transport(prompt, seed, arm)
        reserve(len(prompt))
        return _transport(prompt, seed, arm)

    # an injected transport is never announced as the declared live
    # backend: its origin stays separate in every report row
    heldout_backend = "injected" if _transport is not None else admission["backend"]
    try:
        report = run_heldout_eval(
            counting_transport, seeds=SEEDS, arms=ARMS,
            log_path=args.log or None, max_attempts=MAX_ATTEMPTS,
            backend=heldout_backend, model=admission["model"])
    except TransportQuotaError as exc:
        return _unavailable(str(exc) or "budget_exhausted",
                            probe_calls=probe_calls,
                            transport_calls=state["calls"],
                            reserved_cost=str(state["reserved_cost"]))
    except Exception:
        return _unavailable("live_run_failed", probe_calls=probe_calls,
                            transport_calls=state["calls"])
    out = {
        "schema": "axiom.phase43-live-report.v1",
        "status": "COMPLETED" if report.get("empirical_claim") else "COMPLETED_NO_CLAIM",
        "empirical_claim": bool(report.get("empirical_claim")),
        "backend": admission["backend"],
        "transport_origin": "injected" if _transport is not None else "http_adapter",
        "model": admission["model"],
        "snapshot": admission["snapshot"],
        "probe_calls": probe_calls,
        "transport_calls": state["calls"],
        "planned_calls": required,
        "approved_max_requests": admission["max_requests"],
        "approved_max_cost": str(admission["max_cost"]),
        "max_cost_per_call": str(admission["max_cost_per_call"]),
        "reserved_cost_worst_case": str(state["reserved_cost"]),
        "currency": admission["currency"],
        "cost_observed": "UNAVAILABLE",
        "provider_retention": admission["provider_retention"],
        "corpus_manifest_sha256": admission["corpus_manifest_sha256"],
        "protocol_report": report,
    }
    print(json.dumps(out, sort_keys=True, ensure_ascii=False, default=str))
    return 0 if report.get("empirical_claim") else 2


if __name__ == "__main__":
    sys.exit(main())
