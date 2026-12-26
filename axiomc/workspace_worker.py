"""Phase 40 workspace verification worker: one request per process.

JSON envelope in on stdin, one JSON result on stdout, then exit. The
parent (axiomc.workspace) owns spawning, the cumulative wall deadline
and all size caps (mirroring the F39 oracle supervision); this worker
only runs the existing verifier pipeline and serializes its records.
"""
from __future__ import annotations

import json
import os
import sys


def _set_rlimits():
    try:
        import resource
        from .oracle_contracts import LIMITS
        cpu = int(LIMITS["cpu_seconds"])
        addr = int(LIMITS["address_space_bytes"])
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        resource.setrlimit(resource.RLIMIT_AS, (addr, addr))
    except Exception:
        pass


def _err_dict(exc):
    return {"status": getattr(exc, "status", "INFRA_ERROR"),
            "code": getattr(exc, "code", "WORKER_FAILED"),
            "cause": getattr(exc, "cause", str(exc))[:400],
            "symbol": getattr(exc, "symbol", None),
            "edge": getattr(exc, "edge", None),
            "witness": getattr(exc, "witness", None)}


def main() -> int:
    _set_rlimits()
    os.environ["AXIOM_WORKSPACE_WORKER"] = "1"
    kind = "unknown"
    _req_digest = None
    try:
        envelope = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        from .workspace import obj_sha256 as _obj_sha
        if isinstance(envelope, dict):
            _req_digest = _obj_sha({k: v for k, v in envelope.items() if k != "_request_sha256"})
        kind = str(envelope.get("kind") or "unknown")
        if kind == "verify":
            from .policy import policy_from_dict
            from .workspace import _evidence_record, _verify_linked_inprocess
            pol_json = envelope.get("policy")
            policy = policy_from_dict(pol_json, allow_unsigned_policy=True) \
                if isinstance(pol_json, dict) else None
            reuse_map = envelope.get("reuse_map") or {}
            _prog, results, solver_calls, records = _verify_linked_inprocess(
                envelope["source"], policy, reuse_map=reuse_map,
                sites=envelope.get("sites") or [])
            out_results = {}
            for scoped, res in results.items():
                if getattr(res, "_carried", False):
                    ev = res.carried_record.get("evidence") or {}
                else:
                    ev = _evidence_record(res)
                out_results[scoped] = {
                    "status": str(res.status), "node_hash": res.node_hash,
                    "engine": res.engine, "obligations_checked": int(res.obligations_checked),
                    "evidence": ev, "smtlib2_script": getattr(res, "smtlib2_script", "") or "",
                    "carried": bool(getattr(res, "_carried", False))}
            response = {"schema": "axiom.workspace.worker.v1", "kind": kind, "ok": True,
                        "results": out_results, "solver_calls": solver_calls,
                        "call_records": records}
        elif kind == "compat":
            from .lexer_parser import parse_l1
            from .workspace import _upgrade_compatibility_local
            old_node = next(n for n in parse_l1(envelope["old_source"]).nodes
                            if n.name == envelope["node_name"])
            new_node = next(n for n in parse_l1(envelope["new_source"]).nodes
                            if n.name == envelope["node_name"])
            report, err = _upgrade_compatibility_local(
                old_node, new_node, config=envelope.get("config"))
            response = {"schema": "axiom.workspace.worker.v1", "kind": kind, "ok": True,
                        "report": report,
                        "error": _err_dict(err) if err is not None else None}
        else:
            response = {"schema": "axiom.workspace.worker.v1", "kind": kind, "ok": False,
                        "error": {"status": "INVALID_REQUEST", "code": "WORKER_BAD_KIND",
                                  "cause": f"unknown worker kind {kind!r}",
                                  "symbol": None, "edge": None, "witness": None}}
    except Exception as exc:  # typed refusal travels back; parent re-validates
        from .workspace import WorkspaceError
        if isinstance(exc, WorkspaceError):
            err = _err_dict(exc)
        else:
            err = {"status": "INFRA_ERROR", "code": "WORKER_FAILED",
                   "cause": str(exc)[:400], "symbol": None, "edge": None, "witness": None}
        response = {"schema": "axiom.workspace.worker.v1", "kind": kind,
                    "ok": False, "error": err}
    response["request_sha256"] = _req_digest
    sys.stdout.write(json.dumps(response, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
