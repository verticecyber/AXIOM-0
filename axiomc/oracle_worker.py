"""Phase 39 (AX-LOCAL-ORACLE): disposable oracle worker.

One request per process, JSON in on stdin, one JSON result line on
stdout, then exit. Runs only the existing pipeline (parse, static
analysis, SMT verifier) over the pilot profile; starts no capsule
runtime subprocess and touches no project paths. The parent adapter
(local_oracle) owns spawning, deadlines and reaping.
"""
from __future__ import annotations

import hashlib
import json
import sys


def _set_rlimits() -> None:
    try:
        import resource
        from .oracle_contracts import LIMITS
        cpu = int(LIMITS["cpu_seconds"])
        addr = int(LIMITS["address_space_bytes"])
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        resource.setrlimit(resource.RLIMIT_AS, (addr, addr))
    except Exception:
        pass  # best effort on the supported Linux profile


def _z3_artifact_digest() -> str | None:
    try:
        import pathlib
        import z3
        pkg = pathlib.Path(z3.__file__).resolve().parent
        candidates = sorted(
            (p for p in pkg.rglob("libz3*") if p.is_file() and not p.is_symlink()),
            key=lambda p: (len(p.name), p.name))
        for cand in candidates:
            data = cand.read_bytes()
            return hashlib.sha256(data).hexdigest()
    except Exception:
        return None
    return None


def _diag(code, stage, source_sha, target, reason, delta=None, witness=None,
          actual=None, span=None, obligation_id=None, hint=None):
    return {
        "code": code, "stage": stage, "source_sha256": source_sha,
        "target": target, "obligation_id": obligation_id, "span": span,
        "observed_reason": reason, "witness": witness, "actual": actual,
        "delta": delta, "hint": hint,
    }


def _parse_delta(delta_text: str):
    stage = violated = witness = actual = None
    for line in (delta_text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("STAGE:"):
            stage = stripped[len("STAGE:"):].strip()
        elif stripped.startswith("VIOLATED:"):
            violated = stripped[len("VIOLATED:"):].strip()
        elif stripped.startswith("WITNESS:"):
            witness = stripped[len("WITNESS:"):].strip()
        elif stripped.startswith("ACTUAL:"):
            actual = stripped[len("ACTUAL:"):].strip()
    return stage, violated, witness, actual


def run_check_envelope(envelope: dict) -> dict:
    from . import __version__
    from .ir import compute_node_merkle_hash
    from .lexer_parser import SyntaxErrorAxiom, parse_l1
    from .oracle_contracts import (
        ENCODING_REVISION, SCHEMA, SOLVER_CONFIG, profile_problems, sha256_text,
    )
    from .smt_verifier import (
        ORACLE_OBLIGATION_SINK, SMTTimeoutError, SMTUnknownError,
        aggregate_verdict, assurance_kind_for_result, verify_program_smt,
    )
    from .static_analyzer import analyze_program_static

    source = envelope["source"]
    cfg_in = envelope.get("config") or {}
    config = {
        "random_seed": int(cfg_in.get("random_seed", SOLVER_CONFIG["random_seed"])),
        "rlimit": int(cfg_in.get("rlimit", SOLVER_CONFIG["rlimit"])),
        "timeout_ms": int(cfg_in.get("timeout_ms", SOLVER_CONFIG["timeout_ms"])),
        "logic": "QF_BV",
    }
    subject_sha = sha256_text(source)
    base = {
        "schema": SCHEMA, "operation": "check", "status": "INFRA_ERROR",
        "verification_status": None, "assurance_kind": None,
        "subject_sha256": subject_sha, "target": None,
        "diagnostic": None, "receipt": None, "preview": None,
    }

    try:
        prog = parse_l1(source)
    except SyntaxErrorAxiom as exc:
        base.update(status="REFUTED", verification_status="REJECTED")
        base["diagnostic"] = _diag(
            "PARSE_ERROR", "LL1_SYNTAX", subject_sha, None, str(exc),
            span={"line": getattr(exc, "line", None), "col": getattr(exc, "col", None)})
        return base

    problems = profile_problems(prog)
    node = prog.nodes[0] if getattr(prog, "nodes", None) else None
    if node is not None:
        base["target"] = node.name
    if problems:
        base["status"] = "UNSUPPORTED"
        base["diagnostic"] = _diag(
            "PROFILE_UNSUPPORTED", "PROFILE", subject_sha, base["target"],
            ";".join(problems))
        return base

    # Pure pilot profile has CAPS: []; operator policy is irrelevant to
    # the verdict but the legacy pipeline is kept identical.
    try:
        from examples.operator_policy import operator_policy
        policy = operator_policy()
    except Exception:
        policy = None
    try:
        st_errs = analyze_program_static(prog, policy=policy)
    except Exception as exc:  # analyzer crash is infra, never a verdict
        base["diagnostic"] = _diag("INFRA_ERROR", "STATIC", subject_sha, base["target"], str(exc))
        return base
    if st_errs:
        base.update(status="REFUTED", verification_status="REJECTED")
        base["diagnostic"] = _diag(
            "STATIC_REJECTED", "STATIC_BOUNDARY", subject_sha, base["target"],
            "; ".join(str(e) for e in st_errs)[:2000],
            delta="; ".join(str(e) for e in st_errs)[:2000])
        return base

    sink = {"records": [], "node": node.name, "config": config}
    token = ORACLE_OBLIGATION_SINK.set(sink)
    results = None
    solver_exc = None
    try:
        results = verify_program_smt(prog)
    except (SMTTimeoutError, SMTUnknownError) as exc:
        solver_exc = exc
    except Exception as exc:
        ORACLE_OBLIGATION_SINK.reset(token)
        base["diagnostic"] = _diag("INFRA_ERROR", "SMT", subject_sha, base["target"], str(exc))
        return base
    ORACLE_OBLIGATION_SINK.reset(token)

    records = sink["records"]
    for rec in records:
        rec["property"] = ("PRE satisfiable" if rec["kind"] == "pre_sat"
                           else f"capsule verification query for {node.name}")
    pre_sat = None
    for rec in records:
        if rec["kind"] == "pre_sat":
            pre_sat = rec["result"] == "sat"
            break

    assoc_kind = None
    verification_status = None
    if results:
        agg_status, assoc_kind = aggregate_verdict(results)
        verification_status = str(agg_status)
        result0 = results[0]
        tier = str(getattr(result0, "proof_tier", "") or "")
        base["assurance_kind"] = assurance_kind_for_result(result0)
        delta_text = getattr(result0, "delta_report", None) or ""
    else:
        tier = ""
        delta_text = ""

    receipt = {
        "schema_version": 1,
        "source_sha256": subject_sha,
        "node_hash": compute_node_merkle_hash(node),
        "cli_version": __version__,
        "encoding_revision": ENCODING_REVISION,
        "z3": {
            "lock_package": SOLVER_CONFIG["lock_package"],
            "loaded_version": _z3_version(),
            "artifact_sha256": _z3_artifact_digest(),
        },
        "config": config,
        "obligations": records,
        "pre_satisfiable": pre_sat,
        "verdict": verification_status,
    }
    base["receipt"] = receipt
    base["verification_status"] = verification_status

    if solver_exc is not None:
        base.update(status="INCONCLUSIVE", verification_status="UNKNOWN_TIMEOUT")
        base["diagnostic"] = _diag(
            "SOLVER_UNKNOWN", "SMT", subject_sha, base["target"], str(solver_exc))
        return base

    if verification_status == "PROVED" and tier == "SMT_PROVED" and records and pre_sat:
        base.update(status="VERIFIED", verification_status="PROVED")
        base["diagnostic"] = _diag("OK", "SMT", subject_sha, base["target"], None)
        return base
    if verification_status == "PROVED":
        base.update(status="INCONCLUSIVE", verification_status="PROVED")
        base["diagnostic"] = _diag(
            "NO_FORMAL_RECEIPT", "SMT", subject_sha, base["target"],
            "core verdict PROVED without formal SMT receipt in the pilot profile")
        return base
    if verification_status in ("UNKNOWN_TIMEOUT", "INCONCLUSIVE_PARTIAL"):
        base.update(status="INCONCLUSIVE")
        stage, violated, witness, actual = _parse_delta(delta_text)
        base["diagnostic"] = _diag(
            "SOLVER_UNKNOWN", stage or "SMT", subject_sha, base["target"],
            violated or "solver inconclusive", delta=delta_text or None,
            witness=witness, actual=actual)
        return base
    # REJECTED / PARTIAL_REJECTED and any other definite core rejection.
    base.update(status="REFUTED")
    stage, violated, witness, actual = _parse_delta(delta_text)
    base["diagnostic"] = _diag(
        "VERIFIER_REJECTED", stage or "SMT", subject_sha, base["target"],
        violated, delta=delta_text or None, witness=witness, actual=actual)
    return base


def _z3_version() -> str:
    try:
        import z3
        return str(z3.get_version_string())
    except Exception:
        return "unavailable"


def main() -> int:
    _set_rlimits()
    raw = sys.stdin.buffer.read()
    try:
        envelope = json.loads(raw.decode("utf-8"))
        result = run_check_envelope(envelope)
    except Exception as exc:  # worker crash -> parent classifies INFRA_ERROR
        print(f"oracle worker failure: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(json.dumps(result, sort_keys=True, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
