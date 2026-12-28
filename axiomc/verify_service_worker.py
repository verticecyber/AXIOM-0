"""Phase 43: disposable verify-service worker (one task per process).

Reads one JSON envelope on stdin until EOF, runs the F39 check logic
(``oracle_worker.run_check_envelope``) in this process, validates the
result binding locally, and writes one wrapper JSON line bound to the
task/request/config. The supervisor is the authority on deadlines,
process-group reaping and receipt issuance; this process never sees
supervisor secrets and holds no shared state between tasks.
"""
from __future__ import annotations

import json
import sys
import time

WORKER_SCHEMA = "axiom.verify-service.worker.v1"
WORKER_RESULT_SCHEMA = "axiom.verify-service.worker-result.v1"
_REQUIRED = {
    "schema", "task_id", "request_id", "principal_id", "project_id",
    "source", "source_sha256", "config_sha256", "deadline_monotonic",
}
_ALLOWED = _REQUIRED | {"test_barrier_dir"}


def _strict_loads(raw: bytes):
    def no_dups(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError("duplicate_key")
            obj[k] = v
        return obj

    return json.loads(raw.decode("utf-8"), object_pairs_hook=no_dups)


class RlimitError(RuntimeError):
    """Typed precondition failure: no proof runs without rlimits."""


def _set_rlimits() -> None:
    """Precondition for entering the oracle; failure is typed and fatal.

    CPU and address-space limits come from the F39 table and core
    dumps are disabled (RLIMIT_CORE 0). Any failure raises
    ``RlimitError`` and the caller must refuse without executing.
    """
    try:
        import resource

        from .oracle_contracts import LIMITS

        cpu = int(LIMITS["cpu_seconds"])
        addr = int(LIMITS["address_space_bytes"])
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        resource.setrlimit(resource.RLIMIT_AS, (addr, addr))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except Exception as exc:
        raise RlimitError(f"RLIMIT_FAILED:{type(exc).__name__}") from exc


def _barrier_wait(envelope) -> None:
    barrier_dir = envelope.get("test_barrier_dir")
    if not barrier_dir:
        return
    import os
    from pathlib import Path

    root = Path(barrier_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / f"{envelope['task_id']}.started").write_text(str(os.getpid()), encoding="utf-8")
    deadline = float(envelope.get("deadline_monotonic") or 0)
    while not (root / "release").exists():
        if deadline and time.monotonic() >= deadline:
            return
        time.sleep(0.01)


def run_envelope(envelope) -> dict:
    from .local_oracle import _base_result, _diag, _validate_worker_result
    from .oracle_contracts import LIMITS, SCHEMA, sha256_text, validate_check_request
    from .oracle_worker import run_check_envelope

    source = envelope.get("source")
    subject_sha = envelope.get("source_sha256")
    if (not isinstance(source, str) or not isinstance(subject_sha, str)
            or sha256_text(source) != subject_sha):
        result = _base_result("check", "INFRA_ERROR", subject_sha)
        result["diagnostic"] = _diag("WORKER_BINDING", "INFRA", subject_sha, None,
                                     "worker envelope source binding invalid")
        return result
    if len(source.encode("utf-8")) > LIMITS["source_bytes"]:
        result = _base_result("check", "LIMIT_EXCEEDED", subject_sha)
        result["diagnostic"] = _diag("SOURCE_TOO_LARGE", "LIMIT", subject_sha, None,
                                     "source exceeds the F39 limit")
        return result
    remaining = float(envelope.get("deadline_monotonic") or 0) - time.monotonic()
    if remaining <= 0:
        result = _base_result("check", "LIMIT_EXCEEDED", subject_sha)
        result["diagnostic"] = _diag("WORKER_TIMEOUT", "LIMIT", subject_sha, None,
                                     "deadline expired before worker execution")
        return result
    try:
        validate_check_request({"schema": SCHEMA, "operation": "check", "source": source})
    except Exception as exc:  # closed-schema refusal, never an effect
        result = _base_result("check", "INVALID_REQUEST", subject_sha)
        result["diagnostic"] = _diag(getattr(exc, "code", "INVALID_REQUEST"),
                                     "SCHEMA", subject_sha, None, "invalid check request")
        return result
    _barrier_wait(envelope)
    if float(envelope.get("deadline_monotonic") or 0) - time.monotonic() <= 0:
        result = _base_result("check", "LIMIT_EXCEEDED", subject_sha)
        result["diagnostic"] = _diag("WORKER_TIMEOUT", "LIMIT", subject_sha, None,
                                     "deadline expired before worker execution")
        return result
    result = run_check_envelope({"schema": SCHEMA, "operation": "check", "source": source})
    if not _validate_worker_result(result, subject_sha):
        infra = _base_result("check", "INFRA_ERROR", subject_sha)
        infra["diagnostic"] = _diag(
            "WORKER_BAD_RESULT", "INFRA", subject_sha, None,
            "worker result failed subject/status/receipt binding validation")
        return infra
    return result


def main() -> int:
    try:
        _set_rlimits()
    except RlimitError as exc:
        print(f"verify worker refused: {exc}", file=sys.stderr)
        return 4
    raw = sys.stdin.buffer.read()
    try:
        envelope = _strict_loads(raw)
        if not isinstance(envelope, dict) or not _REQUIRED.issubset(set(envelope)) \
                or not set(envelope).issubset(_ALLOWED) \
                or envelope.get("schema") != WORKER_SCHEMA:
            raise ValueError("worker_envelope_schema")
        result = run_envelope(envelope)
    except Exception as exc:
        print(f"verify worker failure: {exc}", file=sys.stderr)
        return 1
    wrapper = {
        "schema": WORKER_RESULT_SCHEMA,
        "task_id": envelope["task_id"],
        "request_id": envelope["request_id"],
        "principal_id": envelope["principal_id"],
        "project_id": envelope["project_id"],
        "source_sha256": envelope["source_sha256"],
        "config_sha256": envelope["config_sha256"],
        "result": result,
    }
    sys.stdout.write(json.dumps(wrapper, sort_keys=True, ensure_ascii=False,
                                allow_nan=False) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
