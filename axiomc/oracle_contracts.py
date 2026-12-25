"""Phase 39 (AX-LOCAL-ORACLE): closed contracts for the local oracle.

Namespace ``axiom.local-oracle.v1``. This module is dependency-light
(stdlib + lazy axiomc imports inside functions) so the worker, the
CLI/MCP adapters and the replay script share exactly one schema,
one limits table and one pilot-profile gate.
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict, List

SCHEMA = "axiom.local-oracle.v1"
ENCODING_REVISION = "axiom-bv128-spec-encoding-v1"

LIMITS: Dict[str, int] = {
    "source_bytes": 64 * 1024,
    "envelope_bytes": 128 * 1024,
    "result_bytes": 512 * 1024,
    "stderr_bytes": 16 * 1024,
    "wall_timeout_s": 10,
    "cpu_seconds": 6,
    "address_space_bytes": 1024 * 1024 * 1024,
}

SOLVER_CONFIG: Dict[str, Any] = {
    "logic": "QF_BV",
    "random_seed": 0,
    # Measured decision (2026-12-23): the prompt's initial rlimit of
    # 200000 makes reserve_budget obligation seq=8 return unknown
    # (reason "canceled", rlimit exhausted; also at timeout 5000ms).
    # 500000 still unknown; 1000000 is the smallest tested sufficient
    # round value (reconcile/soma pass already at 200000). Recorded
    # here for owner/peer ratification; see AX-PHASE39-001 report.
    "rlimit": 1000000,
    "timeout_ms": 3000,
    "lock_package": "z3-solver==4.13.4.0",
}

FLOW_STATUSES = [
    "VERIFIED", "REFUTED", "INCONCLUSIVE", "LIMIT_EXCEEDED",
    "UNSUPPORTED", "INVALID_REQUEST", "INFRA_ERROR",
    "PREVIEW_ACCEPTED", "SCOPE_VIOLATION", "REVISION_MISMATCH",
    "UPGRADE_REQUIRED",
]

# Effectful / infer / async opcodes are outside the pure pilot profile.
PROFILE_DENIED_OPS = {
    "INFER", "SPAWN", "AWAIT", "CHAN_NEW", "SEND", "RECV",
    "PERSIST_LOAD", "PERSIST_STORE", "PERSIST_DELTA",
}


class OracleRequestError(ValueError):
    """Closed-schema violation; message is a stable machine code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def grammar_digest() -> str:
    from .resources import get_gbnf_grammar_text
    return sha256_text(get_gbnf_grammar_text())


def build_descriptor() -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "kind": "descriptor",
        "version": "1.0",
        "profile": {
            "name": "axiom-pure-int64-core-v1",
            "modules": "exactly one @node, header @core",
            "types": "Int64 inputs/output only",
            "caps": "CAPS: [] on the node and no module caps",
            "excluded": "imports, types, externs, holes, fills, equivs, infer/async/persist ops",
        },
        "limits": dict(LIMITS),
        "solver": dict(SOLVER_CONFIG),
        "grammar": {
            "resource": "axiom://grammar",
            "sha256": grammar_digest(),
            "scoped": "axiom grammar --scoped / axiom_scoped_gbnf (existing generator)",
            "note": "no sampler is provided; advertised examples are corpus sources that must pass the real parser",
        },
        "operations": {
            "check": {"request": ["schema", "operation", "source"]},
            "preview": {"request": ["schema", "operation", "source", "task", "proposal"]},
        },
        "task_schema": {
            "target": "node name incl. leading #",
            "base_sha256": "sha256 hex of the original source text",
            "scope": "implementation_only | contract_change",
            "valid_cases": [{"input": "list[int]", "expected": "int", "note": "optional string"}],
            "regression_cases": [{"input": "list[int]", "expected": "int", "note": "optional string"}],
        },
        "proposal_schema": {"target": "must match task.target", "source": "complete candidate source text"},
        "statuses": list(FLOW_STATUSES),
        "repair": {
            "allowed_op": "replace_body (BODY/RET of the target node only)",
            "acceptance": "formal proof and non-empty valid_cases and regression_cases, all passing",
            "frozen": ["PRE", "POST", "TEST", "IN", "OUT", "CAPS", "BUDGET", "imports", "other nodes"],
        },
    }


def _closed_keys(obj: Any, allowed: set, required: set) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise OracleRequestError("INVALID_REQUEST:not_an_object")
    keys = set(obj)
    if not required.issubset(keys) or not keys.issubset(allowed):
        raise OracleRequestError("INVALID_REQUEST:closed_schema")
    return obj


def validate_check_request(payload: Any) -> Dict[str, Any]:
    req = _closed_keys(payload, {"schema", "operation", "source"}, {"schema", "operation", "source"})
    if req["schema"] != SCHEMA or req["operation"] != "check":
        raise OracleRequestError("INVALID_REQUEST:schema_or_operation")
    if not isinstance(req["source"], str):
        raise OracleRequestError("INVALID_REQUEST:source_not_text")
    return req


def _validate_cases(obj: Any) -> List[Dict[str, Any]]:
    if not isinstance(obj, list):
        raise OracleRequestError("INVALID_REQUEST:cases_not_list")
    out = []
    for case in obj:
        c = _closed_keys(case, {"input", "expected", "note"}, {"input", "expected"})
        if (not isinstance(c["input"], list)
                or any(type(v) is not int for v in c["input"])
                or type(c["expected"]) is not int):
            raise OracleRequestError("INVALID_REQUEST:case_shape")
        validated = {"input": list(c["input"]), "expected": c["expected"]}
        if "note" in c:
            if not isinstance(c["note"], str):
                raise OracleRequestError("INVALID_REQUEST:case_note_not_text")
            validated["note"] = c["note"]
        out.append(validated)
    return out


def validate_preview_request(payload: Any) -> Dict[str, Any]:
    req = _closed_keys(payload, {"schema", "operation", "source", "task", "proposal"},
                       {"schema", "operation", "source", "task", "proposal"})
    if req["schema"] != SCHEMA or req["operation"] != "preview":
        raise OracleRequestError("INVALID_REQUEST:schema_or_operation")
    if not isinstance(req["source"], str):
        raise OracleRequestError("INVALID_REQUEST:source_not_text")
    task = _closed_keys(req["task"],
                        {"target", "base_sha256", "scope", "valid_cases", "regression_cases"},
                        {"target", "base_sha256", "scope"})
    if not isinstance(task["target"], str) or not task["target"].startswith("#"):
        raise OracleRequestError("INVALID_REQUEST:target")
    if not isinstance(task["base_sha256"], str) or len(task["base_sha256"]) != 64:
        raise OracleRequestError("INVALID_REQUEST:base_sha256")
    if task["scope"] not in ("implementation_only", "contract_change"):
        raise OracleRequestError("INVALID_REQUEST:scope")
    task = dict(task)
    task["valid_cases"] = _validate_cases(task.get("valid_cases", []))
    task["regression_cases"] = _validate_cases(task.get("regression_cases", []))
    proposal = _closed_keys(req["proposal"], {"target", "source"}, {"target", "source"})
    if not isinstance(proposal["target"], str) or not proposal["target"].startswith("#"):
        raise OracleRequestError("INVALID_REQUEST:proposal_target")
    if proposal["target"] != task["target"]:
        raise OracleRequestError("INVALID_REQUEST:proposal_target_mismatch")
    if not isinstance(proposal["source"], str):
        raise OracleRequestError("INVALID_REQUEST:proposal_source_not_text")
    return {"schema": SCHEMA, "operation": "preview", "source": req["source"],
            "task": task, "proposal": dict(proposal)}


def profile_problems(prog: Any) -> List[str]:
    """Pilot-profile gate over a parsed program. Empty list == inside profile."""
    problems: List[str] = []
    if getattr(prog, "profile", None) != "@core":
        problems.append("profile_not_core")
    if getattr(prog, "imports", None):
        problems.append("imports_present")
    if getattr(prog, "types", None):
        problems.append("type_decls_present")
    if getattr(prog, "externs", None):
        problems.append("externs_present")
    if getattr(prog, "caps", None):
        problems.append("module_caps_present")
    if getattr(prog, "holes", None) or getattr(prog, "fills", None) or getattr(prog, "equivs", None):
        problems.append("holes_fills_equivs_present")
    nodes = list(getattr(prog, "nodes", []) or [])
    if len(nodes) != 1:
        problems.append("not_single_node")
        return problems
    node = nodes[0]
    if list(getattr(node, "caps", []) or []):
        problems.append("node_caps_present")
    for _name, ptype in getattr(node, "inputs", []) or []:
        if ptype != "Int64":
            problems.append("non_int64_input")
            break
    if getattr(node, "out_type", None) != "Int64":
        problems.append("non_int64_output")
    for instr in getattr(node, "body", []) or []:
        if instr.op in PROFILE_DENIED_OPS:
            problems.append(f"denied_op:{instr.op}")
            break
        if instr.op == "CALL":
            callee = (instr.args or "").strip().split(None, 1)[0] if (instr.args or "").strip() else ""
            if callee != node.name:
                problems.append("call_to_other_node")
                break
    return problems
