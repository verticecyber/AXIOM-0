"""
Incremental Step-by-Step Solver Check & Early UNSAT Branch Pruning (`axiomc/step_checker.py` — Phase 15 v1.3.0 AX-GRAPH, ADR-001.6).
"""
from dataclasses import dataclass, field
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import sympy as sp

from .ast_nodes import parse_queue_budget, parse_tasks_budget
from .gbnf_gen import generate_scoped_gbnf, infer_scope_types_and_taint, validate_line_against_scoped_gbnf
from .lexer_parser import SyntaxErrorAxiom, parse_l1
from .smt_verifier import (
    SMTUnknownError, _check_sat_with_disjunctions, _is_int_like_type,
    _parse_ineq, _split_top_level, _sym_parse,
)


@dataclass
class StepCheckResult:
    status: str
    node_name: str
    step_index: int
    path_feasible: bool
    elapsed_ms: float
    remaining_budget: Dict[str, Any] = field(default_factory=dict)
    defined_regs: List[str] = field(default_factory=list)
    tainted_regs: List[str] = field(default_factory=list)
    witness: Optional[Dict[str, int]] = None
    prune_reason: Optional[str] = None
    next_scoped_gbnf: str = ""
    receipt_text: str = ""


def _parse_int_budget(val_str: Optional[str]) -> Optional[int]:
    if not val_str:
        return None
    m = re.search(r"([0-9]+)", val_str)
    return int(m.group(1)) if m else None


def check_partial_step(
    source: str,
    candidate_line: Optional[str] = None,
    node_name: Optional[str] = None,
    include_next_gbnf: bool = False,
    policy=None,
) -> StepCheckResult:
    t0 = time.perf_counter()
    if candidate_line is not None and ("\n" in candidate_line or "\r" in candidate_line or "\x00" in candidate_line):
        dt = (time.perf_counter() - t0) * 1000.0
        msg = "Multi-line or NUL injection forbidden in candidate_line"
        return StepCheckResult(
            "PRUNE_SYNTAX", node_name or "?", 0, False, round(dt, 4),
            prune_reason=msg,
            receipt_text=f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: PRUNE_SYNTAX\nREASON: {msg}",
        )

    raw = source.rstrip()
    lines = raw.splitlines()
    # Locate the target @node block boundaries so multi-node files patch the exact requested capsule!
    node_start = 0
    node_end = len(lines)
    if node_name is not None:
        for i_ln, ln in enumerate(lines):
            if ln.strip() == f"@node {node_name}":
                node_start = i_ln
                for j_ln in range(i_ln + 1, len(lines)):
                    st_j = lines[j_ln].strip()
                    if st_j.startswith(("@node ", "@type ", "@cap ", "@infer ", "@extern ", "?hole ", "@fill ", "@equiv ")):
                        node_end = j_ln
                        break
                break
    else:
        for i_ln, ln in enumerate(lines):
            if ln.strip().startswith("@node "):
                node_start = i_ln
                for j_ln in range(i_ln + 1, len(lines)):
                    st_j = lines[j_ln].strip()
                    if st_j.startswith(("@node ", "@type ", "@cap ", "@infer ", "@extern ", "?hole ", "@fill ", "@equiv ")):
                        node_end = j_ln
                        break
                break

    ret_idx = None
    for k_ln in range(node_start, node_end):
        if lines[k_ln].strip().startswith("RET "):
            ret_idx = k_ln
            break

    if candidate_line and candidate_line.strip():
        cand_s = candidate_line.strip()
        if ret_idx is not None:
            lines.insert(ret_idx, f"    {cand_s}")
            ret_idx += 1
            node_end += 1
        else:
            lines.insert(node_end, f"    {cand_s}")
            node_end += 1
    if ret_idx is None:
        last_reg = "0"
        for k_ln in range(node_end - 1, node_start - 1, -1):
            mr = re.match(r"^\s*(%[A-Za-z0-9_]+)\s*=", lines[k_ln])
            if mr:
                last_reg = mr.group(1); break
        lines.insert(node_end, f"    RET {last_reg}")

    patched_src = "\n".join(lines) + "\n"
    try:
        prog = parse_l1(patched_src, validate_symbols=False)
    except SyntaxErrorAxiom as exc:
        dt = (time.perf_counter() - t0) * 1000.0
        return StepCheckResult(
            "PRUNE_SYNTAX", node_name or "?", 0, False, round(dt, 4),
            prune_reason=str(exc),
            receipt_text=f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: PRUNE_SYNTAX\nREASON: {exc}",
        )

    nd = prog.nodes[0] if node_name is None else next(n for n in prog.nodes if n.name == node_name)
    type_map = {t.name: t for t in prog.types}
    infer_map = {i.name: i for i in prog.infers}
    extern_map = {e.name: e for e in prog.externs}
    step_idx = len(nd.body)

    if candidate_line and candidate_line.strip() and not candidate_line.strip().startswith("RET "):
        prefix_regs = [ins.reg for ins in nd.body[:-1]]
        ok_g, reason_g = validate_line_against_scoped_gbnf(prog, candidate_line, target_name=nd.name, defined_regs=prefix_regs, policy=policy)
        if not ok_g:
            dt = (time.perf_counter() - t0) * 1000.0
            _status = "PRUNE_BUDGET_EXCEEDED" if ("BUDGET" in reason_g or "budget" in reason_g) else "PRUNE_TAINT_OR_CAP"
            if _status == "PRUNE_BUDGET_EXCEEDED" and nd.budget.get("Calls"):
                reason_g = f"{reason_g} (Calls<={nd.budget['Calls'].lstrip('<=')})"
            rec = f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: {_status}\nTARGET: @node {nd.name}\nSTEP: {step_idx}\nREASON: {reason_g}"
            return StepCheckResult(
                _status, nd.name, step_idx, False, round(dt, 4),
                defined_regs=prefix_regs, prune_reason=reason_g, receipt_text=rec,
            )

    calls_used, tasks_used, queue_used, latency_used = 0, 0, 0, 0
    for ins in nd.body:
        if ins.op == "CALL":
            tgt = ins.args.split()[0] if ins.args.split() else ""
            if tgt in extern_map:
                calls_used += 1
                latency_used += _parse_int_budget(extern_map[tgt].budget.get("Latency")) or 0
            elif not tgt.startswith("#"):
                calls_used += 1
        elif ins.op == "INFER":
            iname = ins.args.split()[0] if ins.args.split() else ""
            if iname in infer_map:
                latency_used += _parse_int_budget(infer_map[iname].budget.get("Latency")) or 0
        elif ins.op == "SPAWN":
            tasks_used += 1
        elif ins.op == "CHAN_NEW":
            try:
                queue_used += int(ins.args.strip("[]").strip(), 0)
            except ValueError:
                pass

    max_calls = _parse_int_budget(nd.budget.get("Calls"))
    max_tasks = parse_tasks_budget(nd.budget)
    max_queue = parse_queue_budget(nd.budget)
    max_lat = _parse_int_budget(nd.budget.get("Latency"))

    rem_budget: Dict[str, Any] = {}
    if max_calls is not None: rem_budget["Calls"] = max_calls - calls_used
    if max_tasks is not None: rem_budget["Tasks"] = max_tasks - tasks_used
    if max_queue is not None: rem_budget["Queue"] = max_queue - queue_used
    if max_lat is not None: rem_budget["Latency_ms"] = max_lat - latency_used

    breach_msg = None
    if max_calls is not None and calls_used > max_calls:
        breach_msg = f"Calls budget exceeded mid-body: {calls_used} > Calls<={max_calls}"
    elif max_tasks is not None and tasks_used > max_tasks:
        breach_msg = f"Tasks budget exceeded mid-body: {tasks_used} > Tasks<={max_tasks}"
    elif max_queue is not None and queue_used > max_queue:
        breach_msg = f"Queue budget exceeded mid-body: {queue_used} > Queue<={max_queue}"
    elif max_lat is not None and latency_used > max_lat:
        breach_msg = f"Latency budget exceeded mid-body: {latency_used}ms > Latency<={max_lat}ms"

    if breach_msg is not None:
        dt = (time.perf_counter() - t0) * 1000.0
        rec = f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: PRUNE_BUDGET_EXCEEDED\nTARGET: @node {nd.name}\nSTEP: {step_idx}\nREASON: {breach_msg}"
        return StepCheckResult(
            "PRUNE_BUDGET_EXCEEDED", nd.name, step_idx, False, round(dt, 4),
            remaining_budget=rem_budget, defined_regs=[i.reg for i in nd.body],
            prune_reason=breach_msg, receipt_text=rec,
        )

    int_vars = [pname for pname, ptype in nd.inputs if _is_int_like_type(ptype, type_map)]
    env: Dict[str, Any] = {v: sp.Symbol(v, integer=True) for v in int_vars}
    assum: List[Tuple[sp.Expr, str, sp.Expr]] = []

    all_pre = list(nd.spec.pre)
    for pname, ptype in nd.inputs:
        bt = ptype.split("<", 1)[0].strip()
        if bt in type_map:
            for rule in type_map[bt].rules:
                all_pre.append(re.sub(r"\bself\b", pname, rule))
    for pre in all_pre:
        for atom in _split_top_level(pre, "AND"):
            pi = _parse_ineq(atom)
            if pi:
                assum.append((_sym_parse(pi[0], env), pi[1], _sym_parse(pi[2], env)))

    for ins in nd.body:
        op, args = ins.op, ins.args.strip()
        try:
            if op == "GUARD":
                cond_s = args.split("ELSE", 1)[0].strip()
                for atom in _split_top_level(cond_s, "AND"):
                    pi = _parse_ineq(atom)
                    if pi is None:
                        raise SMTUnknownError(f"Compound or non-relational GUARD predicate '{atom}'")
                    assum.append((_sym_parse(pi[0], env), pi[1], _sym_parse(pi[2], env)))
                env[ins.reg] = sp.Integer(1)
            elif op == "GATE":
                src_r = args.split()[0] if args.split() else ""
                ss = env.get(src_r, sp.Symbol(f"_g_{ins.reg.lstrip('%')}", integer=True))
                env[ins.reg] = ss
                if "REQUIRE" in args and "ELSE" in args:
                    req_s = args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip()
                    ge = {**env, "val": ss, "OUT": ss, "risk": ss}
                    for atom in _split_top_level(req_s, "AND"):
                        if "Conf" in atom: continue
                        pi = _parse_ineq(atom)
                        if pi:
                            assum.append((_sym_parse(pi[0], ge), pi[1], _sym_parse(pi[2], ge)))
            elif op == "CONST":
                env[ins.reg] = sp.Integer(int(args, 0))
            elif op == "VAL":
                env[ins.reg] = _sym_parse(args, env)
            elif op in ("ADD", "SUB", "MUL"):
                ps = [x.strip() for x in args.strip("[]").split(",")]
                a, b = _sym_parse(ps[0], env), _sym_parse(ps[1], env)
                env[ins.reg] = (a + b) if op == "ADD" else ((a - b) if op == "SUB" else (a * b))
            elif op == "DIV":
                ps = [x.strip() for x in args.strip("[]").split(",")]
                den = _sym_parse(ps[1], env)
                w_div0 = _check_sat_with_disjunctions(assum + [(den, "==", sp.Integer(0))], int_vars)
                if w_div0 is not None:
                    dt = (time.perf_counter() - t0) * 1000.0
                    cw = {k: w_div0[k] for k in int_vars if k in w_div0}
                    msg = f"Unguarded DIV by zero reachable at {ins.reg} = DIV {args} (witness={cw})"
                    rec = f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: PRUNE_DIV_BY_ZERO\nTARGET: @node {nd.name}\nAT_REG: {ins.reg}\nWITNESS: {cw}\nREASON: {msg}"
                    return StepCheckResult(
                        "PRUNE_DIV_BY_ZERO", nd.name, step_idx, True, round(dt, 4),
                        remaining_budget=rem_budget, defined_regs=[i.reg for i in nd.body],
                        witness=cw, prune_reason=msg, receipt_text=rec,
                    )
                env[ins.reg] = sp.Symbol(f"_div_{ins.reg.lstrip('%')}", integer=True)
            else:
                env[ins.reg] = sp.Symbol(f"_op_{ins.reg.lstrip('%')}", integer=True)
        except (SMTUnknownError, ValueError) as exc:
            if ins.op in ("GUARD", "DIV"):
                dt = (time.perf_counter() - t0) * 1000.0
                msg = f"Undecidable {ins.op} constraint (fail-closed): {exc}"
                return StepCheckResult("STEP_UNKNOWN_FAIL_CLOSED", nd.name, step_idx, False, round(dt, 4), remaining_budget=rem_budget, prune_reason=msg, receipt_text=f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: STEP_UNKNOWN_FAIL_CLOSED\nREASON: {msg}")
            env[ins.reg] = sp.Symbol(f"_op_{ins.reg.lstrip('%')}", integer=True)

    witness = None
    unknown_err: Optional[str] = None
    try:
        witness = _check_sat_with_disjunctions(assum, int_vars)
        feasible = witness is not None
    except SMTUnknownError as exc:
        feasible = False
        unknown_err = str(exc)

    _, sym_tainted, _, regs_all = infer_scope_types_and_taint(prog, nd)
    tainted_list = [r for r in regs_all if sym_tainted.get(r, False)]
    dt = (time.perf_counter() - t0) * 1000.0

    if unknown_err is not None:
        msg = f"Solver returned UNKNOWN (fail-closed): {unknown_err}"
        rec_u = (
            f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: STEP_UNKNOWN_FAIL_CLOSED\n"
            f"TARGET: @node {nd.name}\nSTEP: {step_idx}\nREASON: {msg}"
        )
        return StepCheckResult(
            "STEP_UNKNOWN_FAIL_CLOSED", nd.name, step_idx, False, round(dt, 4),
            remaining_budget=rem_budget, defined_regs=regs_all, tainted_regs=tainted_list,
            prune_reason=msg, receipt_text=rec_u,
        )

    if not feasible:
        last_ins = f"{nd.body[-1].reg} = {nd.body[-1].op} {nd.body[-1].args}".strip() if nd.body else "PRE"
        msg = f"Path constraints became UNSAT (unreachable dead branch) after `{last_ins}`"
        rec = (
            f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: PRUNE_UNSAT_DEAD_BRANCH\n"
            f"TARGET: @node {nd.name}\nSTEP: {step_idx}\nAT: {last_ins}\nREASON: {msg}"
        )
        return StepCheckResult(
            "PRUNE_UNSAT_DEAD_BRANCH", nd.name, step_idx, False, round(dt, 4),
            remaining_budget=rem_budget, defined_regs=regs_all, tainted_regs=tainted_list,
            prune_reason=msg, receipt_text=rec,
        )

    next_gbnf = generate_scoped_gbnf(prog, target_name=nd.name, policy=policy, defined_regs=regs_all) if include_next_gbnf else ""
    cw_ok = {k: witness[k] for k in int_vars if witness and k in witness} if witness else None
    rec_ok = (
        f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: STEP_OK ✓\nTARGET: @node {nd.name}\n"
        f"STEP: {step_idx} | FEASIBLE: True | ELAPSED: {dt:.3f} ms\n"
        f"REMAINING_BUDGET: {rem_budget}"
    )
    return StepCheckResult(
        "STEP_OK", nd.name, step_idx, True, round(dt, 4),
        remaining_budget=rem_budget, defined_regs=regs_all, tainted_regs=tainted_list,
        witness=cw_ok, next_scoped_gbnf=next_gbnf, receipt_text=rec_ok,
    )
