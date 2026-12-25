"""Phase 39 (AX-LOCAL-ORACLE): parent-side oracle adapter.

Owns transport and policy orchestration: closed-schema validation,
size gates before spawn, disposable-worker supervision (deadline,
reaping, temp cleanup), CLI/MCP envelope parity, and the preview
(scope/revision) gate. The worker (oracle_worker) owns verification;
this module never decides a verdict from advisory inference.
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional

from .oracle_contracts import (
    LIMITS, SCHEMA, OracleRequestError, build_descriptor, profile_problems,
    sha256_text, validate_check_request, validate_preview_request,
)

_SENSITIVE_MARKERS = ("TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "PRIVATE_KEY")


_WORKER_CHECK_STATUSES = {
    "VERIFIED", "REFUTED", "INCONCLUSIVE", "LIMIT_EXCEEDED",
    "UNSUPPORTED", "INVALID_REQUEST", "INFRA_ERROR",
}


def _validate_worker_result(result: Any, subject_sha: str) -> bool:
    """Peer R2 mandatory correction: the parent never trusts a worker
    payload beyond envelope schema. Operation, subject binding, closed
    status set and — for VERIFIED — a receipt with linked non-empty
    obligations are all required; any divergence is INFRA_ERROR."""
    if not isinstance(result, dict):
        return False
    if result.get("schema") != SCHEMA or result.get("operation") != "check":
        return False
    if result.get("subject_sha256") != subject_sha:
        return False
    if result.get("status") not in _WORKER_CHECK_STATUSES:
        return False
    receipt = result.get("receipt")
    if receipt is not None:
        if not isinstance(receipt, dict) or receipt.get("source_sha256") != subject_sha:
            return False
    if result.get("status") == "VERIFIED":
        if result.get("verification_status") != "PROVED":
            return False
        if not isinstance(receipt, dict):
            return False
        obligations = receipt.get("obligations")
        if not isinstance(obligations, list) or not obligations:
            return False
        if receipt.get("pre_satisfiable") is not True:
            return False
        for ob in obligations:
            if not isinstance(ob, dict):
                return False
            if ob.get("result") not in ("sat", "unsat", "unknown"):
                return False
            digest = ob.get("smt2_sha256")
            if not (isinstance(digest, str) and len(digest) == 64
                    and all(c in "0123456789abcdef" for c in digest)):
                return False
            if type(ob.get("seq")) is not int:
                return False
    return True


def _canonical_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


def _sanitized_env(extra_pythonpath: Optional[str] = None) -> Dict[str, str]:
    env: Dict[str, str] = {}
    for key in ("PATH", "LANG", "LC_ALL", "HOME", "TMPDIR", "SystemRoot"):
        if key in os.environ:
            env[key] = os.environ[key]
    if "PYTHONPATH" in os.environ:
        env["PYTHONPATH"] = os.environ["PYTHONPATH"]
    if extra_pythonpath:
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = extra_pythonpath + (os.pathsep + existing if existing else "")
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _base_result(operation: str, status: str, subject_sha: Optional[str] = None,
                 target: Optional[str] = None) -> Dict[str, Any]:
    return {
        "schema": SCHEMA, "operation": operation, "status": status,
        "verification_status": None, "assurance_kind": None,
        "subject_sha256": subject_sha, "target": target,
        "diagnostic": None, "receipt": None, "preview": None,
    }


def _diag(code, stage, source_sha, target, reason, **kw):
    diag = {
        "code": code, "stage": stage, "source_sha256": source_sha,
        "target": target, "obligation_id": None, "span": None,
        "observed_reason": reason, "witness": None, "actual": None,
        "delta": None, "hint": None,
    }
    diag.update(kw)
    return diag


def describe() -> Dict[str, Any]:
    return build_descriptor()


def run_check(payload: Any, *, config: Optional[Dict[str, Any]] = None,
              _worker_module: str = "axiomc.oracle_worker",
              _extra_pythonpath: Optional[str] = None,
              _wall_timeout_s: Optional[float] = None) -> Dict[str, Any]:
    """Parent-side check: validate, size-gate, spawn one worker, reap it."""
    try:
        req = validate_check_request(payload)
    except OracleRequestError as exc:
        result = _base_result("check", "INVALID_REQUEST")
        result["diagnostic"] = _diag(exc.code, "SCHEMA", None, None, exc.code)
        return result
    source: str = req["source"]
    subject_sha = sha256_text(source)
    if len(source.encode("utf-8")) > LIMITS["source_bytes"]:
        result = _base_result("check", "LIMIT_EXCEEDED", subject_sha)
        result["diagnostic"] = _diag(
            "SOURCE_TOO_LARGE", "LIMIT", subject_sha, None,
            f"source exceeds {LIMITS['source_bytes']} bytes (rejected before spawn)")
        return result
    envelope: Dict[str, Any] = {"schema": SCHEMA, "operation": "check", "source": source}
    if config:
        envelope["config"] = dict(config)
    env_bytes = _canonical_bytes(envelope)
    if len(env_bytes) > LIMITS["envelope_bytes"]:
        result = _base_result("check", "LIMIT_EXCEEDED", subject_sha)
        result["diagnostic"] = _diag(
            "ENVELOPE_TOO_LARGE", "LIMIT", subject_sha, None,
            f"envelope exceeds {LIMITS['envelope_bytes']} bytes (rejected before spawn)")
        return result

    wall = float(_wall_timeout_s if _wall_timeout_s is not None else LIMITS["wall_timeout_s"])
    argv = [sys.executable, "-B", "-m", _worker_module]
    env = _sanitized_env(_extra_pythonpath)
    try:
        with tempfile.TemporaryDirectory(prefix="axiom_oracle_") as td:
            env["TMPDIR"] = td
            proc = subprocess.Popen(
                argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, cwd=td, env=env)
            try:
                out, err = proc.communicate(input=env_bytes, timeout=wall)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.communicate(timeout=2)
                except Exception:
                    pass
                result = _base_result("check", "LIMIT_EXCEEDED", subject_sha)
                result["diagnostic"] = _diag(
                    "WORKER_TIMEOUT", "LIMIT", subject_sha, None,
                    f"worker exceeded wall deadline {wall}s and was killed")
                return result
    except OSError as exc:
        result = _base_result("check", "INFRA_ERROR", subject_sha)
        result["diagnostic"] = _diag("WORKER_SPAWN_FAILED", "INFRA", subject_sha, None, str(exc))
        return result

    _ = (err or b"")[: LIMITS["stderr_bytes"]]  # captured, capped, not in payload
    if len(out or b"") > LIMITS["result_bytes"]:
        result = _base_result("check", "LIMIT_EXCEEDED", subject_sha)
        result["diagnostic"] = _diag(
            "RESULT_TOO_LARGE", "LIMIT", subject_sha, None,
            f"worker result exceeds {LIMITS['result_bytes']} bytes")
        return result
    if proc.returncode != 0:
        result = _base_result("check", "INFRA_ERROR", subject_sha)
        result["diagnostic"] = _diag(
            "WORKER_FAILED", "INFRA", subject_sha, None,
            f"worker exited rc={proc.returncode}")
        return result
    try:
        result = json.loads((out or b"").decode("utf-8"))
    except Exception:
        result = _base_result("check", "INFRA_ERROR", subject_sha)
        result["diagnostic"] = _diag("WORKER_BAD_JSON", "INFRA", subject_sha, None,
                                     "worker stdout was not one JSON result")
        return result
    if not _validate_worker_result(result, subject_sha):
        infra = _base_result("check", "INFRA_ERROR", subject_sha)
        infra["diagnostic"] = _diag("WORKER_BAD_RESULT", "INFRA", subject_sha, None,
                                    "worker result failed subject/status/receipt binding validation")
        return infra
    return result


def cli_rc(result: Dict[str, Any]) -> int:
    status = str(result.get("status", ""))
    if status in ("VERIFIED", "PREVIEW_ACCEPTED"):
        return 0
    if status in ("INVALID_REQUEST", "INFRA_ERROR"):
        return 2
    return 1


# ---------------------------------------------------------------- preview

def _node_fields(node) -> Dict[str, Any]:
    body = [f"{i.reg} = {i.op} {i.args}".rstrip() for i in (node.body or [])]
    return {
        "IN": [list(p) for p in (node.inputs or [])],
        "OUT": getattr(node, "out_type", None),
        "CAPS": list(getattr(node, "caps", []) or []),
        "BUDGET": list(getattr(node, "budget", []) or []),
        "domain": getattr(node, "domain", None),
        "PRE": list(node.spec.pre or []),
        "POST": list(node.spec.post or []),
        "INV": list(getattr(node.spec, "inv", []) or []),
        "DECREASES": list(getattr(node.spec, "decreases", []) or []),
        "TEST": [[list(getattr(t, "inputs", []) or []), getattr(t, "expected", None)]
                 for t in (getattr(node.spec, "tests", []) or [])],
        "BODY": body,
        "RET": getattr(node, "ret_expr", None),
    }


def _module_fields(prog) -> Dict[str, Any]:
    return {
        "profile": getattr(prog, "profile", None),
        "version": getattr(prog, "version", None),
        "imports": [str(x) for x in (getattr(prog, "imports", []) or [])],
        "caps": [str(x) for x in (getattr(prog, "caps", []) or [])],
        "externs": [str(x) for x in (getattr(prog, "externs", []) or [])],
        "types": [getattr(t, "name", str(t)) for t in (getattr(prog, "types", []) or [])],
        "holes": [getattr(h, "name", str(h)) for h in (getattr(prog, "holes", []) or [])],
        "fills": [getattr(f, "hole_name", str(f)) for f in (getattr(prog, "fills", []) or [])],
        "equivs": [[getattr(e, "node_a", None), getattr(e, "node_b", None)] for e in (getattr(prog, "equivs", []) or [])],
    }


def _changed_fields(orig_prog, cand_prog, target: str) -> List[str]:
    changed: List[str] = []
    mf_o, mf_c = _module_fields(orig_prog), _module_fields(cand_prog)
    for key in mf_o:
        if mf_o[key] != mf_c[key]:
            changed.append(f"module.{key}")
    nodes_o = {n.name: n for n in orig_prog.nodes}
    nodes_c = {n.name: n for n in cand_prog.nodes}
    if set(nodes_o) != set(nodes_c):
        changed.append("nodes.set")
    for name in sorted(set(nodes_o) & set(nodes_c)):
        fo, fc = _node_fields(nodes_o[name]), _node_fields(nodes_c[name])
        for key in fo:
            if fo[key] != fc[key]:
                label = "BODY" if key == "RET" else key
                if name == target:
                    if f"target.{label}" not in changed:
                        changed.append(f"target.{label}")
                elif "other_nodes" not in changed:
                    changed.append("other_nodes")
    return changed


def _excluded_inputs(orig_node, cand_node, task: Dict[str, Any]) -> List[Dict[str, Any]]:
    from .smt_verifier import _validate_concrete_witness_satisfies_pre
    names = [p[0] for p in (orig_node.inputs or [])]
    excluded: List[Dict[str, Any]] = []
    for origin, cases in (("task.valid_cases", task.get("valid_cases", [])),
                          ("task.regression_cases", task.get("regression_cases", []))):
        for case in cases:
            if len(case["input"]) != len(names):
                continue
            wit = dict(zip(names, case["input"]))
            old_ok = _validate_concrete_witness_satisfies_pre(wit, list(orig_node.spec.pre or []), 0)
            new_ok = _validate_concrete_witness_satisfies_pre(wit, list(cand_node.spec.pre or []), 0)
            if old_ok and not new_ok:
                excluded.append({"input": case["input"], "expected": case["expected"],
                                 "source": origin})
    return excluded


def run_preview(payload: Any, *, config: Optional[Dict[str, Any]] = None,
                _worker_module: str = "axiomc.oracle_worker",
                _extra_pythonpath: Optional[str] = None) -> Dict[str, Any]:
    try:
        req = validate_preview_request(payload)
    except OracleRequestError as exc:
        result = _base_result("preview", "INVALID_REQUEST")
        result["diagnostic"] = _diag(exc.code, "SCHEMA", None, None, exc.code)
        return result
    source: str = req["source"]
    task: Dict[str, Any] = req["task"]
    proposal: Dict[str, Any] = req["proposal"]
    target: str = task["target"]
    subject_sha = sha256_text(source)
    result = _base_result("preview", "SCOPE_VIOLATION", subject_sha, target)

    def refuse(status: str, diag: Dict[str, Any], preview: Optional[Dict[str, Any]] = None):
        result["status"] = status
        result["diagnostic"] = diag
        result["preview"] = preview
        return result

    if len(source.encode("utf-8")) > LIMITS["source_bytes"] or \
            len(proposal["source"].encode("utf-8")) > LIMITS["source_bytes"]:
        return refuse("LIMIT_EXCEEDED", _diag(
            "SOURCE_TOO_LARGE", "LIMIT", subject_sha, target,
            "source or proposal exceeds the pilot source limit"))

    # 1. Revision gate (before any parse/apply).
    if task["base_sha256"] != subject_sha:
        return refuse("REVISION_MISMATCH", _diag(
            "REVISION_MISMATCH", "REVISION", subject_sha, target,
            "task base_sha256 does not match the received original",
            hint=f"expected_base={task['base_sha256']} actual={subject_sha}"))

    from .lexer_parser import SyntaxErrorAxiom, parse_l1

    try:
        orig_prog = parse_l1(source)
    except SyntaxErrorAxiom as exc:
        return refuse("SCOPE_VIOLATION", _diag(
            "PARSE_ERROR", "LL1_SYNTAX", subject_sha, target, str(exc),
            span={"line": getattr(exc, "line", None), "col": getattr(exc, "col", None)}))
    try:
        cand_prog = parse_l1(proposal["source"])
    except SyntaxErrorAxiom as exc:
        return refuse("SCOPE_VIOLATION", _diag(
            "PARSE_ERROR", "LL1_SYNTAX", subject_sha, target, str(exc),
            span={"line": getattr(exc, "line", None), "col": getattr(exc, "col", None)}))

    # Profile gate on both sides.
    problems = profile_problems(orig_prog) + profile_problems(cand_prog)
    orig_names = [n.name for n in orig_prog.nodes]
    cand_names = [n.name for n in cand_prog.nodes]
    if target not in orig_names or target not in cand_names:
        problems.append("target_not_found")
    if problems:
        return refuse("UNSUPPORTED", _diag(
            "PROFILE_UNSUPPORTED", "PROFILE", subject_sha, target,
            ";".join(dict.fromkeys(problems))))

    changed = _changed_fields(orig_prog, cand_prog, target)
    cand_sha = sha256_text(proposal["source"])
    orig_node = next(n for n in orig_prog.nodes if n.name == target)
    cand_node = next(n for n in cand_prog.nodes if n.name == target)
    excluded = _excluded_inputs(orig_node, cand_node, task)

    boundary_changed = [c for c in changed if c != "target.BODY"]
    if task["scope"] == "contract_change" and boundary_changed:
        return refuse("UPGRADE_REQUIRED", _diag(
            "UPGRADE_REQUIRED", "SCOPE", subject_sha, target,
            "contract boundary changed; route to F40 upgrade flow",
            hint=";".join(boundary_changed)),
            preview={"changed_fields": changed, "candidate_sha256": cand_sha,
                     "excluded_inputs": excluded})
    if task["scope"] == "implementation_only" and boundary_changed:
        reason = "frozen field changed under implementation_only: " + ";".join(boundary_changed)
        hint = None
        if excluded:
            hint = "excluded_inputs=" + json.dumps(excluded, sort_keys=True)
        return refuse("SCOPE_VIOLATION", _diag(
            "SCOPE_VIOLATION", "SCOPE", subject_sha, target, reason,
            hint=hint, delta="PRE" if any(c == "target.PRE" for c in changed) else None),
            preview={"changed_fields": changed, "candidate_sha256": cand_sha,
                     "excluded_inputs": excluded})

    # Scope refusals above keep their own diagnostics. An eligible repair
    # needs both sets of execution evidence before we run the solver.
    missing_cases = [key for key in ("valid_cases", "regression_cases") if not task[key]]
    if missing_cases:
        return refuse("INVALID_REQUEST", _diag(
            "INVALID_REQUEST:repair_cases_required", "SCHEMA", subject_sha, target,
            "repair acceptance requires both reference and regression cases",
            hint="missing or empty: " + ", ".join(missing_cases)))

    # 2. Derive exactly one replace_body op and compare ASTs.
    from .edit_algebra import _find_node, _parse_body_lines
    from .ir import emit_l1
    try:
        derived = copy.deepcopy(orig_prog)
        d_node = _find_node(derived, target)
        body_lines = [f"{i.reg} = {i.op} {i.args}".rstrip() for i in cand_node.body]
        new_body, new_ret = _parse_body_lines(d_node, body_lines, cand_node.ret_expr)
        d_node.body, d_node.ret_expr = new_body, new_ret
    except Exception as exc:
        return refuse("SCOPE_VIOLATION", _diag(
            "OP_DERIVATION_FAILED", "EDIT", subject_sha, target, str(exc)),
            preview={"changed_fields": changed, "candidate_sha256": cand_sha,
                     "excluded_inputs": excluded})
    if emit_l1(derived) != emit_l1(cand_prog):
        return refuse("SCOPE_VIOLATION", _diag(
            "ADDITIONAL_CHANGE", "EDIT", subject_sha, target,
            "candidate is not expressible as one replace_body on the target"),
            preview={"changed_fields": changed, "candidate_sha256": cand_sha,
                     "excluded_inputs": excluded})

    # 3. Verify the real candidate through the worker.
    check = run_check({"schema": SCHEMA, "operation": "check", "source": proposal["source"]},
                      config=config, _worker_module=_worker_module,
                      _extra_pythonpath=_extra_pythonpath)
    result["verification_status"] = check.get("verification_status")
    result["assurance_kind"] = check.get("assurance_kind")
    result["receipt"] = check.get("receipt")
    if check.get("status") != "VERIFIED":
        result["status"] = str(check.get("status") or "REFUTED")
        result["diagnostic"] = check.get("diagnostic")
        return result

    # 4. Execute reference + regression cases in the parent (trusted local).
    from .merkle_cache import AxiomMerkleCache
    from .replay import record_execution
    case_results: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="axiom_preview_") as td:
        cache = AxiomMerkleCache(cache_dir=td)
        for origin, cases in (("valid_cases", task.get("valid_cases", [])),
                              ("regression_cases", task.get("regression_cases", []))):
            for case in cases:
                try:
                    tape = record_execution(proposal["source"], node_name=target,
                                            int_args=list(case["input"]), cache=cache)
                    outcome = tape.expected_outcome or {}
                    value = outcome.get("val") if outcome.get("tag") == 0 else None
                except Exception as exc:
                    value = None
                    case_results.append({"origin": origin, "input": case["input"],
                                         "expected": case["expected"], "value": None,
                                         "ok": False, "error": str(exc)})
                    continue
                case_results.append({"origin": origin, "input": case["input"],
                                     "expected": case["expected"], "value": value,
                                     "ok": bool(value == case["expected"] and outcome.get("tag") == 0)})
    if any(not c["ok"] for c in case_results):
        result["status"] = "REFUTED"
        result["diagnostic"] = _diag(
            "CASE_MISMATCH", "EXECUTION", subject_sha, target,
            "candidate failed a reference/regression case",
            delta=json.dumps(case_results, sort_keys=True))
        result["preview"] = {"changed_fields": changed, "candidate_sha256": cand_sha,
                             "excluded_inputs": excluded, "case_results": case_results}
        return result

    result["status"] = "PREVIEW_ACCEPTED"
    result["diagnostic"] = _diag("OK", "PREVIEW", subject_sha, target, None)
    result["preview"] = {
        "changed_fields": changed,
        "candidate_sha256": cand_sha,
        "candidate_source": proposal["source"],
        "derived_op": {"op": "replace_body", "target": target},
        "excluded_inputs": excluded,
        "case_results": case_results,
    }
    return result
