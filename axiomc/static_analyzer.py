"""Hardened Static Boundary, Profile Isolation, Fuel-Budget & Compositional Analyzer (v0.9.0)."""
import re
from typing import Dict, List, Optional, Set, Tuple
from .ast_nodes import (
    ExternDecl, FillDecl, HoleDecl, NodeDecl, ProgramAST, TypeDecl,
    effective_domain, is_async_type, is_decimal_type, is_systems_type, is_tensor_type, parse_loop_args,
    parse_persist_budget_bytes, parse_queue_budget, parse_steps_budget, parse_tasks_budget, systems_bitwidth,
)
from .ir import compute_node_merkle_hash
from .policy import ArchitectPolicy, declassify_audit_record, program_requires_policy
from .lexer_parser import ASYNC_OPCODES, FINANCE_OPCODES, SYSTEMS_OPCODES, TENSOR_OPCODES

RE_REG_REF = re.compile(r"%[A-Za-z0-9_]+")

def _parse_int_limit(val_str: str) -> int:
    m = re.search(r"([0-9]+)", val_str)
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------------------------
# Phase 20 (AX-TAINT-CAP): structural epistemic-origin handling.
# Threat model (documented in spec/SPEC_v0.9_Semantic_Draft.md):
#   IN MODEL  - explicit data flow, interprocedural return taint, channel /
#               persist laundering, type-alias and record-field taint, and
#               implicit flows via GUARD/MATCH/LOOP-WHILE program counter,
#               persist slot index, slice/channel size, union variant tag
#               and @infer prompt interpolation (result stays Origin:Model).
#   OUT MODEL - timing / microarchitectural side channels, termination and
#               fuel/memory exhaustion observability, and the error code
#               returned to the host process that invoked the capsule.
# ---------------------------------------------------------------------------
_ORIGIN_ANN_RE = re.compile(r"<Origin:(External|Model)(?:\s*,\s*Conf>=([0-9]+(?:\.[0-9]+)?))?>")
_ORIGIN_LIKE_RE = re.compile(r"<\s*origin\s*:[^>]*?(?:>=\s*[0-9]+(?:\.[0-9]+)?)?\s*>", re.IGNORECASE)

def parse_origin_annotation(type_str: str):
    """Return (origin, conf_floor) for a well-formed annotation, else (None, None).

    Any origin-looking annotation that is not exactly
    ``<Origin:External>`` / ``<Origin:Model[, Conf>=X]>`` is malformed and
    reported by :func:`malformed_origin` so callers can fail closed instead
    of silently treating a case variant as clean data (P0-11).
    """
    m = _ORIGIN_ANN_RE.search(type_str or "")
    if not m:
        return None, None
    return m.group(1), (float(m.group(2)) if m.group(2) else None)

def malformed_origin(type_str: str) -> bool:
    t = type_str or ""
    if re.search(r"<\s*origin\s*:", t, re.IGNORECASE) and not _ORIGIN_ANN_RE.search(t):
        return True  # unclosed annotation, e.g. Int64<Origin:External
    for m in _ORIGIN_LIKE_RE.finditer(t):
        if not _ORIGIN_ANN_RE.fullmatch(m.group(0)):
            return True
    return False

def origin_of_type(type_str: str, type_map: Dict, _seen=None) -> Optional[str]:
    """Epistemic origin of a type, expanding @type aliases transitively."""
    origin, _ = parse_origin_annotation(type_str or "")
    if origin:
        return origin
    core = _full_base_type(type_str or "")
    _seen = _seen or set()
    if core in type_map and core not in _seen:
        _seen.add(core)
        td = type_map[core]
        if td.kind == "ALIAS":
            return origin_of_type(td.base, type_map, _seen)
        if td.kind == "RECORD":
            for _, ft in td.fields:
                o = origin_of_type(ft, type_map, _seen)
                if o:
                    return o
        if td.kind in ("UNION", "ENUM"):
            for _, vt in td.variants:
                if vt:
                    o = origin_of_type(vt, type_map, _seen)
                    if o:
                        return o
    m = re.match(r"^(?:List|Array|Stream)<(.+)>$", core)
    if m:
        return origin_of_type(m.group(1), type_map, _seen)
    return None

def record_field_origins(type_str: str, type_map: Dict) -> Dict[str, str]:
    core = _full_base_type(type_str or "")
    td = type_map.get(core)
    if td is None or td.kind != "RECORD":
        return {}
    out = {}
    for fn, ft in td.fields:
        o = origin_of_type(ft, type_map)
        if o:
            out[fn] = o
    return out


def _split_gate_atoms(pred: str) -> List[str]:
    atoms, buf, depth = [], [], 0
    i = 0
    while i < len(pred):
        if pred.startswith(" AND ", i) and depth == 0:
            atoms.append("".join(buf).strip()); buf = []; i += 5; continue
        ch = pred[i]
        if ch == "(": depth += 1
        elif ch == ")": depth -= 1
        buf.append(ch); i += 1
    if buf:
        atoms.append("".join(buf).strip())
    return [a.strip().strip("()").strip() for a in atoms if a.strip()]

_GATE_Z3_CACHE: Dict[tuple, object] = {}

def _gate_z3_check(pred_atoms: List[str], extra_atoms: Optional[List[str]] = None,
                   pre_atoms: Optional[List[str]] = None, max_width: Optional[int] = None,
                   width_names: Tuple[str, ...] = ("val",)):
    _key = (tuple(pred_atoms), tuple(extra_atoms or ()), tuple(pre_atoms or ()),
            max_width, tuple(width_names))
    if _key in _GATE_Z3_CACHE:
        return _GATE_Z3_CACHE[_key]
    _res = _gate_z3_check_uncached(pred_atoms, extra_atoms, pre_atoms, max_width,
                                   tuple(width_names))
    _GATE_Z3_CACHE[_key] = _res
    return _res

def _gate_z3_check_uncached(pred_atoms: List[str], extra_atoms: Optional[List[str]] = None,
                            pre_atoms: Optional[List[str]] = None, max_width: Optional[int] = None,
                            width_names: Tuple[str, ...] = ("val",)):
    """Return (sat, tautology, implies_extra, clause_taut, width_ok) or None.

    Phase 20 r3 / P0-08: an unparseable PRE atom fails closed (returns
    None) instead of discarding the whole PRE, which let PRE-masking turn
    a GATE interval into the full Int64 range. ``width_ok`` proves with
    Z3, for EVERY name in ``width_names`` (scalar ``val`` and/or each
    tainted Record field, Phase 20 r4), that any two values accepted
    under PRE + predicate + required_bounds differ by at most
    ``max_width`` (symbolic/degenerate intervals fail; all comparison
    operators are handled by Z3, never by regex).
    Identifiers are Int64-range integers; ``Conf`` is a real in [0, 1].
    Linear arithmetic terms (``x + 0``, ``2 * val - 1``) are supported.
    """
    try:
        import z3
    except Exception:
        return None
    vars_i, conf = {}, z3.Real("Conf")
    def var(name):
        if name not in vars_i:
            vars_i[name] = z3.Int(name)
        return vars_i[name]
    def term(tok, rename=None):
        tok = tok.strip()
        while tok.startswith("(") and tok.endswith(")") and len(tok) > 2:
            tok = tok[1:-1].strip()
        if not tok:
            return None
        # split top-level + / - (not leading sign, not exponent)
        depth = 0
        for i in range(len(tok) - 1, 0, -1):
            ch = tok[i]
            if ch == ")": depth += 1
            elif ch == "(": depth -= 1
            elif depth == 0 and ch in "+-" and tok[i-1] not in "+-*/(<>=!":
                lhs, rhs = term(tok[:i], rename), term(tok[i+1:], rename)
                if lhs is None or rhs is None:
                    return None
                return lhs + rhs if ch == "+" else lhs - rhs
        depth = 0
        for i in range(len(tok) - 1, 0, -1):
            ch = tok[i]
            if ch == ")": depth += 1
            elif ch == "(": depth -= 1
            elif depth == 0 and ch == "*":
                lhs, rhs = term(tok[:i], rename), term(tok[i+1:], rename)
                if lhs is None or rhs is None:
                    return None
                return lhs * rhs
        if tok.startswith("-"):
            inner = term(tok[1:], rename)
            return -inner if inner is not None else None
        if tok == "Conf":
            return conf
        if re.fullmatch(r"[0-9]+", tok):
            return z3.IntVal(int(tok))
        if re.fullmatch(r"[0-9]+\.[0-9]+", tok):
            return z3.RealVal(tok)
        if re.fullmatch(r"%?[A-Za-z_][A-Za-z0-9_]*", tok):
            name = tok.lstrip("%")
            if rename and name in rename:
                name = rename[name]
            return var(name)
        return None
    def atom_expr(a, rename=None):
        m = re.fullmatch(r"(.+?)\s*(<=|>=|==|!=|<|>)\s*(.+)", a.strip())
        if not m:
            return None
        lhs, op, rhs = term(m.group(1), rename), m.group(2), term(m.group(3), rename)
        if lhs is None or rhs is None:
            return None
        if isinstance(lhs, z3.ArithRef) and lhs.sort() != rhs.sort():
            if lhs.sort() == z3.RealSort() and rhs.sort() == z3.IntSort():
                rhs = z3.ToReal(rhs)
            elif lhs.sort() == z3.IntSort() and rhs.sort() == z3.RealSort():
                lhs = z3.ToReal(lhs)
        return {"<=": lhs <= rhs, ">=": lhs >= rhs, "==": lhs == rhs,
                "!=": lhs != rhs, "<": lhs < rhs, ">": lhs > rhs}[op]
    exprs = [atom_expr(a) for a in pred_atoms]
    if any(e is None for e in exprs) or not exprs:
        return None
    # PRE is part of the proof context; unparseable PRE fails closed.
    pre_exprs = [atom_expr(a) for a in (pre_atoms or [])]
    if any(e is None for e in pre_exprs):
        return None
    extra_exprs = [atom_expr(a) for a in (extra_atoms or [])]
    if any(e is None for e in extra_exprs):
        return None
    pred = z3.And(exprs) if len(exprs) > 1 else exprs[0]
    def bounds():
        b = [conf >= 0, conf <= 1]
        for v in vars_i.values():
            b += [v >= -(2**63), v <= 2**63 - 1]
        return b
    def check(*assertions):
        solver = z3.Solver()
        solver.set("timeout", 2000)
        solver.add(bounds())
        solver.add(list(assertions))
        return solver.check()
    sat = check(*(pre_exprs + [pred])) == z3.sat
    taut = check(*(pre_exprs + [z3.Not(pred)])) == z3.unsat
    clause_taut = [check(*(pre_exprs + [z3.Not(e)])) == z3.unsat for e in exprs]
    implies = None
    if extra_atoms:
        implies = all(check(*(pre_exprs + [pred, z3.Not(e)])) == z3.unsat for e in extra_exprs)
    width_ok = None
    if max_width is not None:
        # Phase 20 r4 / P0-08: width is proved per declassified name
        # (scalar val and/or each tainted Record field). The second copy
        # renames ONLY that name; every other symbol (symbolic bounds,
        # other fields) is shared, so a symbolic interval is accepted
        # only when PRE/policy actually prove it narrow. There is no
        # max_width=None declassification path.
        width_ok = True
        for _wn in width_names:
            _rename = {_wn: _wn + "__2"}
            exprs2 = [atom_expr(a, rename=_rename) for a in pred_atoms]
            extra2 = [atom_expr(a, rename=_rename) for a in (extra_atoms or [])]
            if any(e is None for e in exprs2 + extra2):
                return None
            v1, v2 = var(_wn), var(_wn + "__2")
            if check(*(pre_exprs + exprs + extra_exprs + exprs2 + extra2 +
                       [z3.Or(v1 - v2 > max_width, v2 - v1 > max_width)])) != z3.unsat:
                width_ok = False
                break
    return sat, taut, implies, clause_taut, width_ok

def synthesize_filled_hole_node(hole: HoleDecl, fill: FillDecl) -> NodeDecl:
    return NodeDecl(
        name=hole.name, inputs=list(hole.inputs), out_type=hole.out_type,
        caps=list(hole.caps), budget=dict(hole.budget), proof_tier=hole.proof_tier,
        spec=hole.spec, body=list(fill.body), ret_expr=fill.ret_expr, span=fill.span,
    )

def _references_symbol(expr: str, sym: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9_%]){re.escape(sym)}(?![A-Za-z0-9_])", expr) is not None

def _strip_type_origin(t: str) -> str:
    return t.split("<Origin:", 1)[0].split("<", 1)[0].strip() if "<Origin:" not in t else t.split("<Origin:", 1)[0].strip()

def _full_base_type(t: str) -> str:
    return t.split("<Origin:", 1)[0].strip()

def parse_match_arms(args: str) -> Tuple[str, List[Tuple[str, Optional[str], str]]]:
    if "[" not in args or not args.rstrip().endswith("]"):
        return args.strip().split()[0], []
    br_idx = args.find("[")
    target = args[:br_idx].strip()
    inner = args[br_idx + 1 : args.rfind("]")].strip()
    if not inner: return target, []
    raw_arms, buf, depth = [], [], 0
    for ch in inner:
        if ch == "(": depth += 1
        elif ch == ")": depth -= 1
        if ch == "," and depth == 0: raw_arms.append("".join(buf).strip()); buf = []
        else: buf.append(ch)
    if buf: raw_arms.append("".join(buf).strip())
    parsed_arms = []
    for arm in raw_arms:
        if "=>" not in arm: continue
        lhs, rhs = arm.split("=>", 1)
        lhs_s = lhs.strip()
        mb = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\(([A-Za-z_][A-Za-z0-9_]*)\)", lhs_s)
        parsed_arms.append((mb.group(1), mb.group(2), rhs.strip()) if mb else (lhs_s, None, rhs.strip()))
    return target, parsed_arms

def _detect_node_call_cycles(node_map: Dict[str, NodeDecl]) -> List[str]:
    adj = {name: [] for name in node_map}
    for name, nd in node_map.items():
        for ins in nd.body:
            if ins.op in ("CALL", "SPAWN"):
                tgt = ins.args.split()[0] if ins.args.split() else ""
                if tgt.startswith("#") and tgt in node_map: adj[name].append(tgt)
    visited, in_stack, errors = set(), set(), []
    def dfs(u: str, path: List[str]) -> None:
        visited.add(u); in_stack.add(u)
        for v in adj[u]:
            if v in in_stack:
                cyc_nodes = path[path.index(v):]
                # Bounded self-recursion is PERMITTED iff BUDGET: [Steps<=N] (N>=1) is declared!
                if len(cyc_nodes) == 1 and u == v:
                    steps = parse_steps_budget(node_map[u].budget)
                    if steps is not None and steps >= 1:
                        continue
                cyc = " -> ".join(cyc_nodes + [v])
                errors.append(
                    f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @node {u}\n"
                    f"STAGE:    CALL_GRAPH_CYCLE_CHECK\n"
                    f"VIOLATED: Unbounded cyclic @node recursion detected ({cyc}); declare BUDGET: [Steps<=N] for fuel-bounded self-recursion"
                )
            elif v not in visited: dfs(v, path + [v])
        in_stack.remove(u)
    for n in node_map:
        if n not in visited: dfs(n, [n])
    return errors

def analyze_node_static(
    node: NodeDecl, cap_map: Dict, infer_map: Dict,
    hole_map: Optional[Dict[str, HoleDecl]] = None, fill_map: Optional[Dict[str, FillDecl]] = None,
    type_map: Optional[Dict[str, TypeDecl]] = None, node_map: Optional[Dict[str, NodeDecl]] = None,
    extern_map: Optional[Dict[str, ExternDecl]] = None, target_kind: str = "@node",
    profile: str = "@core", policy: Optional[ArchitectPolicy] = None,
    audit_log: Optional[List[dict]] = None,
    return_taint: Optional[Dict[str, Optional[str]]] = None,
    hole_taint: Optional[Dict[str, Optional[str]]] = None,
    summary_out: Optional[Dict[str, Optional[str]]] = None,
    return_meta: Optional[Dict[str, dict]] = None,
    hole_meta: Optional[Dict[str, dict]] = None,
    summary_meta_out: Optional[Dict[str, dict]] = None,
) -> List[str]:
    errors, hole_map, fill_map, type_map, node_map, extern_map = [], hole_map or {}, fill_map or {}, type_map or {}, node_map or {}, extern_map or {}
    profile = effective_domain(node, profile)
    node_hash = compute_node_merkle_hash(node)
    allowed_ops, denied_ops, node_cap_set = set(), set(), set(node.caps)
    for cname in node.caps:
        if cname not in cap_map:
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: Undeclared capability '{cname}'")
        elif policy is not None:
            # Phase 20 / P0-12: a worker-declared @cap is only a request.
            # The Architect policy is the sole authority; anything the
            # policy does not grant is denied even if the capsule's own
            # @cap declaration ALLOWs it (no self-granting).
            if cname not in policy.caps:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_POLICY_CHECK\nVIOLATED: Capability '{cname}' is not authorized by the Architect policy (self-granted @cap rejected)")
            else:
                pol = policy.caps[cname]
                declared = cap_map[cname]
                extra = sorted(set(declared.allow) - set(pol["allow"]))
                if extra:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_POLICY_CHECK\nVIOLATED: @cap '{cname}' ALLOW {extra} exceeds Architect policy grant {sorted(pol['allow'])}")
                allowed_ops.update(pol["allow"]); denied_ops.update(pol["deny"]); denied_ops.update(declared.deny)
        else:
            allowed_ops.update(cap_map[cname].allow); denied_ops.update(cap_map[cname].deny)

    # Profile isolation check on declared input/output types
    for pname, ptype in list(node.inputs) + [("OUT", node.out_type)]:
        ft = _full_base_type(ptype)
        if is_systems_type(ft) and ft != "Bytes" and profile != "@systems":
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: @systems type '{ft}' ({pname}) is forbidden under profile '{profile}'")
        if is_tensor_type(ft) and profile != "@tensor":
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: @tensor type '{ft}' ({pname}) is forbidden under profile '{profile}'")
        if is_decimal_type(ft) and profile != "@finance":
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: @finance type '{ft}' ({pname}) is forbidden under profile '{profile}'")
        if is_async_type(ft) and profile != "@async":
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: @async type '{ft}' ({pname}) is forbidden under profile '{profile}'")

    steps_limit = parse_steps_budget(node.budget)
    if "Steps" in node.budget and (steps_limit is None or steps_limit < 1 or steps_limit > 1_000_000):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    FUEL_BUDGET_CHECK\nVIOLATED: Invalid Steps fuel budget '{node.budget['Steps']}' (must be Steps<=N with 1 <= N <= 1000000)")

    tainted: Dict[str, str] = {}
    field_tainted: Dict[str, Dict[str, str]] = {}
    for _pn, _pt in node.inputs:
        if malformed_origin(_pt):
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_ORIGIN_CHECK\nVIOLATED: Malformed epistemic origin annotation in type '{_pt}' for '{_pn}' (expected <Origin:External> or <Origin:Model, Conf>=X>)")
        _fo = record_field_origins(_pt, type_map)
        if _fo:
            field_tainted[_pn] = dict(_fo)
        _org, _ = parse_origin_annotation(_pt)
        if _org is None and not _fo:
            _org = origin_of_type(_pt, type_map)
        elif _org is None and _full_base_type(_pt) in type_map and type_map[_full_base_type(_pt)].kind == "ALIAS":
            _org = origin_of_type(_pt, type_map)
        if _org:
            tainted[_pn] = f"Origin:{_org}"
    if malformed_origin(node.out_type):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_ORIGIN_CHECK\nVIOLATED: Malformed epistemic origin annotation in OUT type '{node.out_type}'")
    reg_types = {p: _full_base_type(t) for p, t in node.inputs}
    channel_taint: Dict[str, str] = {}
    # Phase 20 r3: channels/tasks carry full register metadata
    # (origin, conf_floor, Union type), never just a taint bit.
    channel_meta: Dict[str, dict] = {}
    task_meta: Dict[str, dict] = {}
    return_meta = return_meta or {}
    hole_meta = hole_meta or {}
    def _join_origin(*origins):
        parts = [o for o in origins if o]
        if not parts:
            return None
        kinds = []
        if any("Model" in o for o in parts): kinds.append("Model")
        if any("External" in o for o in parts): kinds.append("External")
        label = "+".join(kinds) if kinds else "External"
        return f"Origin:{label}({';'.join(parts)})"
    def _is_union_type(t):
        return t == "__ParseResult" or t.startswith("Union[") or (t in type_map and type_map[t].kind in ("UNION", "ENUM"))
    def _declared_meta(out_type):
        org, cf = parse_origin_annotation(out_type or "")
        if org is None:
            org = origin_of_type(out_type or "", type_map)
        return {"taint": f"Origin:{org}" if org else None,
                "conf_floor": cf if org == "Model" else None,
                "type": _full_base_type(out_type or "")}
    conf_floor: Dict[str, float] = {}
    for _pn, _pt in node.inputs:
        _o, _cf = parse_origin_annotation(_pt)
        if _o == "Model":
            conf_floor[_pn] = _cf if _cf is not None else 0.95
    task_taint: Dict[str, str] = {}
    pc_tainted = False
    return_taint = return_taint or {}
    hole_taint = hole_taint or {}
    tasks_limit = parse_tasks_budget(node.budget)
    queue_limit = parse_queue_budget(node.budget)
    persist_bytes = parse_persist_budget_bytes(node.budget)
    persist_slots = (persist_bytes // 8) if (persist_bytes is not None and persist_bytes >= 8) else 0
    if "Tasks" in node.budget and (tasks_limit is None or tasks_limit < 1 or tasks_limit > 64):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STRUCTURED_CONCURRENCY_CHECK\nVIOLATED: Invalid Tasks budget '{node.budget['Tasks']}' (must be Tasks<=N with 1 <= N <= 64)")
    if "Queue" in node.budget and (queue_limit is None or queue_limit < 1 or queue_limit > 4096):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STREAM_BACKPRESSURE_CHECK\nVIOLATED: Invalid Queue budget '{node.budget['Queue']}' (must be Queue<=K with 1 <= K <= 4096)")
    if "Persist" in node.budget and (persist_bytes is None or persist_bytes < 8 or persist_bytes > 1048576):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PERSIST_REGION_CHECK\nVIOLATED: Invalid Persist budget '{node.budget['Persist']}' (must be 8B <= Persist <= 1MB)")
    defined_regs, call_count, total_latency_ms, spawn_count = set(), 0, 0, 0
    open_tasks: Dict[str, str] = {}
    awaited_tasks: Set[str] = set()

    for ins in node.body:
        if ins.reg in defined_regs:
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SSA_WELLFORMED_CHECK\nVIOLATED: Duplicate SSA definition of register '{ins.reg}'")
        for ref in RE_REG_REF.findall(ins.args):
            if ref not in defined_regs:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SSA_WELLFORMED_CHECK\nVIOLATED: Use-before-definition / SSA cycle referencing undefined register '{ref}'")
        defined_regs.add(ins.reg)
        consumed_taint = [(treg, origin) for treg, origin in tainted.items() if _references_symbol(ins.args, treg)]
        consumed_field_taint = [(treg, flds) for treg, flds in field_tainted.items() if _references_symbol(ins.args, treg)]
        # Phase 20 / P1-15: implicit flow. Once control flow depends on
        # tainted data, no effect may be performed on that path.
        if pc_tainted and ins.op in ("CALL", "SPAWN", "HOLE", "SEND", "PERSIST_STORE", "PERSIST_DELTA"):
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PC_TAINT_CHECK\nVIOLATED: Effectful {ins.op} under tainted program counter (GUARD/MATCH/LOOP predicate depended on unverified data)")
        if consumed_field_taint and ins.op in ("CALL", "SPAWN", "HOLE", "SEND", "PERSIST_STORE", "PERSIST_DELTA") and not consumed_taint:
            # Passing a whole record/union carrying a tainted field to an
            # effect is laundering unless the field was gated/projected.
            if ins.op != "SEND":
                consumed_taint = [(treg, f"Origin:{next(iter(flds.values()))}(field)") for treg, flds in consumed_field_taint]

        # Profile isolation check on opcodes
        if ins.op in SYSTEMS_OPCODES and profile != "@systems":
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: @systems opcode '{ins.op}' is forbidden under profile '{profile}'")
        elif ins.op in TENSOR_OPCODES and profile != "@tensor":
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: @tensor opcode '{ins.op}' is forbidden under profile '{profile}'")
        elif ins.op in FINANCE_OPCODES and profile != "@finance":
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: @finance opcode '{ins.op}' is forbidden under profile '{profile}'")
        elif ins.op in ASYNC_OPCODES and profile != "@async":
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: @async opcode '{ins.op}' is forbidden under profile '{profile}'")

        if ins.op == "LOOP":
            if steps_limit is None or steps_limit < 1:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    FUEL_BUDGET_CHECK\nVIOLATED: LOOP requires explicit BUDGET: [Steps<=N] (N >= 1) to guarantee termination by construction")
            lp = parse_loop_args(ins.args)
            if lp is None:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    LOOP_SYNTAX_CHECK\nVIOLATED: Malformed LOOP arguments '{ins.args}'")
            else:
                init_names = [k for k, _ in lp.inits]
                step_names = [k for k, _ in lp.steps]
                if len(set(init_names)) != len(init_names):
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    LOOP_SYNTAX_CHECK\nVIOLATED: Duplicate state variable in LOOP init {init_names}")
                if set(init_names) != set(step_names):
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    LOOP_SYNTAX_CHECK\nVIOLATED: LOOP STEP variables {step_names} must match init variables {init_names}")
            reg_types[ins.reg] = _full_base_type(node.out_type) if profile in ("@systems", "@tensor", "@finance") else "Int64"
            if consumed_taint:
                tainted[ins.reg] = f"DerivedViaLOOP({consumed_taint[0][0]}:{consumed_taint[0][1]})"
            if lp is not None and any(_references_symbol(lp.cond, t) for t in list(tainted) + list(field_tainted)):
                pc_tainted = True
        elif ins.op in SYSTEMS_OPCODES:
            parts = [p.strip() for p in ins.args.strip("[]").split(",") if p.strip()]
            lhs_t = reg_types.get(parts[0], _full_base_type(node.out_type)) if parts else "UInt64"
            bw = systems_bitwidth(lhs_t)
            if ins.op in ("SHL", "SHR") and len(parts) == 2:
                try:
                    k_val = int(parts[1], 0)
                    if k_val < 0 or k_val >= bw:
                        errors.append(
                            f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
                            f"STAGE:    BITVECTOR_SHIFT_CHECK\nVIOLATED: Shift amount {k_val} out of bounds for {bw}-bit type '{lhs_t}' (must satisfy 0 <= k < {bw})"
                        )
                except ValueError:
                    pass
            reg_types[ins.reg] = lhs_t if is_systems_type(lhs_t) else "UInt64"
            if consumed_taint:
                tainted[ins.reg] = f"DerivedVia{ins.op}({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op in TENSOR_OPCODES:
            parts = [p.strip() for p in ins.args.strip("[]").split(",") if p.strip()]
            lhs_t = reg_types.get(parts[0], _full_base_type(node.out_type)) if parts else "Float64"
            reg_types[ins.reg] = lhs_t if is_tensor_type(lhs_t) else "Float64"
            if consumed_taint:
                tainted[ins.reg] = f"DerivedVia{ins.op}({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op in FINANCE_OPCODES:
            parts = [p.strip() for p in ins.args.strip("[]").split(",") if p.strip()]
            lhs_t = reg_types.get(parts[0], _full_base_type(node.out_type)) if parts else "Decimal"
            reg_types[ins.reg] = lhs_t if is_decimal_type(lhs_t) else "Decimal"
            if consumed_taint:
                tainted[ins.reg] = f"DerivedVia{ins.op}({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op == "SPAWN":
            tgt = ins.args.split()[0] if ins.args.split() else ""
            spawn_count += 1
            if tasks_limit is None or tasks_limit < 1:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STRUCTURED_CONCURRENCY_CHECK\nVIOLATED: SPAWN requires explicit BUDGET: [Tasks<=N] (N >= 1)")
            elif spawn_count > tasks_limit:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STRUCTURED_CONCURRENCY_CHECK\nVIOLATED: SPAWN count ({spawn_count}) exceeds BUDGET [Tasks<={tasks_limit}]")
            if not tgt.startswith("#") or tgt not in node_map:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STRUCTURED_CONCURRENCY_CHECK\nVIOLATED: SPAWN target '{tgt}' must be a declared @node")
            else:
                callee = node_map[tgt]
                if tgt == node.name:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STRUCTURED_CONCURRENCY_CHECK\nVIOLATED: Recursive SPAWN of '{tgt}' is forbidden (risk of unbounded task tree)")
                for cc in callee.caps:
                    if cc not in node_cap_set:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: Spawned task '{tgt}' requires capability '{cc}' not granted in parent CAPS {node.caps}")
                total_latency_ms += _parse_int_limit(callee.budget.get("Latency", ""))
                c_calls = max(_parse_int_limit(callee.budget.get("Calls", "")), sum(1 for ci in callee.body if ci.op == "CALL" and not ci.args.strip().startswith("#")))
                call_count += c_calls
                if consumed_taint and callee.caps:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_TAINT_CHECK\nVIOLATED: Unverified tainted data passed to effectful SPAWN '{tgt}'")
                open_tasks[ins.reg] = tgt
            reg_types[ins.reg] = "Task"
            _sm = return_meta.get(tgt) or (_declared_meta(node_map[tgt].out_type) if tgt in node_map else {})
            _spawn_org = _join_origin(return_taint.get(tgt), _sm.get("taint"),
                                      *[o for _, o in consumed_taint])
            if _spawn_org:
                task_taint[ins.reg] = _spawn_org
                tainted[ins.reg] = f"TaintedViaSpawn({tgt}:{_spawn_org})"
            task_meta[ins.reg] = {"taint": _spawn_org, "conf_floor": _sm.get("conf_floor"),
                                  "type": _sm.get("type") or ( _full_base_type(node_map[tgt].out_type) if tgt in node_map else "Int64")}
            if _sm.get("conf_floor") is not None:
                conf_floor[ins.reg] = _sm["conf_floor"]
        elif ins.op == "AWAIT":
            t_ref = ins.args.strip("[]").strip()
            if t_ref in awaited_tasks:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STRUCTURED_CONCURRENCY_CHECK\nVIOLATED: Linear task handle '{t_ref}' already consumed by an earlier AWAIT (double-await forbidden)")
            elif t_ref not in open_tasks:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STRUCTURED_CONCURRENCY_CHECK\nVIOLATED: AWAIT operand '{t_ref}' is not an open Task handle from SPAWN")
            else:
                callee_name = open_tasks.pop(t_ref)
                awaited_tasks.add(t_ref)
                reg_types[ins.reg] = _full_base_type(node_map[callee_name].out_type) if callee_name in node_map else "Int64"
            _tm = task_meta.get(t_ref, {})
            _await_org = _join_origin(task_taint.get(t_ref), _tm.get("taint"),
                                      *[o for _, o in consumed_taint])
            if _await_org:
                tainted[ins.reg] = f"TaintedViaAwait({_await_org})"
            if _tm.get("type"):
                reg_types[ins.reg] = _tm["type"]
            if _tm.get("conf_floor") is not None:
                conf_floor[ins.reg] = _tm["conf_floor"]
        elif ins.op == "CHAN_NEW":
            cap_s = ins.args.strip("[]").strip()
            if consumed_taint or consumed_field_taint:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PC_TAINT_CHECK\nVIOLATED: Channel capacity must not depend on tainted data")
            if queue_limit is None or queue_limit < 1:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STREAM_BACKPRESSURE_CHECK\nVIOLATED: CHAN_NEW requires explicit BUDGET: [Queue<=K] (K >= 1) to enforce static backpressure")
            else:
                try:
                    cap_v = int(cap_s, 0)
                    if cap_v < 1 or cap_v > queue_limit:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STREAM_BACKPRESSURE_CHECK\nVIOLATED: Stream capacity {cap_v} violates backpressure envelope [1, {queue_limit}]")
                except ValueError:
                    pass
            reg_types[ins.reg] = "Stream"
        elif ins.op == "SEND":
            parts = [p.strip() for p in ins.args.strip("[]").split(",") if p.strip()]
            if len(parts) != 2 or reg_types.get(parts[0]) != "Stream":
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STREAM_BACKPRESSURE_CHECK\nVIOLATED: SEND requires [stream_reg, value] where first operand is a Stream")
            reg_types[ins.reg] = "Int64"
            if len(parts) == 2:
                _val_t = [(t, o) for t, o in consumed_taint if _references_symbol(parts[1], t)]
                _val_f = [(t, f) for t, f in consumed_field_taint if _references_symbol(parts[1], t)]
                _prev_cm = channel_meta.get(parts[0], {})
                _send_org = _join_origin(_prev_cm.get("taint"),
                                         *[o for _, o in _val_t],
                                         f"Origin:{next(iter(_val_f[0][1].values()))}(field)" if _val_f else None)
                if _send_org:
                    channel_taint[parts[0]] = _send_org
                _send_floors = [conf_floor[r] for r in [parts[1]] if r in conf_floor]
                if _prev_cm.get("conf_floor") is not None:
                    _send_floors.append(_prev_cm["conf_floor"])
                channel_meta[parts[0]] = {
                    "taint": _send_org,
                    "conf_floor": max(_send_floors) if _send_floors else None,
                    "type": reg_types.get(parts[1], _prev_cm.get("type", "Int64")),
                }
            if consumed_taint:
                tainted[ins.reg] = f"DerivedViaSEND({consumed_taint[0][0]})"
        elif ins.op == "RECV":
            ch_ref = ins.args.strip("[]").strip()
            if reg_types.get(ch_ref) != "Stream":
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STREAM_BACKPRESSURE_CHECK\nVIOLATED: RECV operand '{ch_ref}' must be a Stream")
            _cm = channel_meta.get(ch_ref, {})
            reg_types[ins.reg] = _cm.get("type") or "Int64"
            if ch_ref in channel_taint or _cm.get("taint"):
                tainted[ins.reg] = f"TaintedViaRecv({_join_origin(channel_taint.get(ch_ref), _cm.get('taint'))})"
            if _cm.get("conf_floor") is not None:
                conf_floor[ins.reg] = _cm["conf_floor"]
        elif ins.op in ("PERSIST_LOAD", "PERSIST_STORE", "PERSIST_DELTA"):
            parts = [p.strip() for p in ins.args.strip("[]").split(",") if p.strip()]
            exp_arity = 1 if ins.op == "PERSIST_LOAD" else 2
            if len(parts) != exp_arity:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PERSIST_REGION_CHECK\nVIOLATED: {ins.op} expects {exp_arity} operand(s), got {len(parts)}")
            if persist_bytes is None or persist_slots < 1:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PERSIST_REGION_CHECK\nVIOLATED: {ins.op} requires explicit BUDGET: [Persist<=NKB] (>= 8B)")
            elif parts:
                try:
                    slot_v = int(parts[0], 0)
                    if slot_v < 0 or slot_v >= persist_slots:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PERSIST_REGION_CHECK\nVIOLATED: Persist slot {slot_v} out of bounds [0, {persist_slots - 1}] for Persist<={persist_bytes}B")
                except ValueError:
                    pass
            if parts and any(_references_symbol(parts[0], t) for t in list(tainted) + list(field_tainted)):
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PC_TAINT_CHECK\nVIOLATED: Persist slot index must not depend on tainted data")
            if (consumed_taint or consumed_field_taint) and ins.op in ("PERSIST_STORE", "PERSIST_DELTA"):
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_TAINT_CHECK\nVIOLATED: Unverified tainted data cannot mutate Persistent region via {ins.op} without GATE")
            reg_types[ins.reg] = "Int64"
            if ins.op == "PERSIST_LOAD":
                # Persistent state is outside the capsule's proof boundary:
                # whatever a previous (possibly hostile) run stored is
                # untrusted until gated.
                tainted[ins.reg] = "Origin:External(PersistLoad)"
        elif ins.op == "INFER":
            tainted[ins.reg] = "Origin:Model(Unverified)"
            tgt = ins.args.split()[0] if ins.args.split() else ""
            if tgt not in infer_map:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    INFER_DECL_CHECK\nVIOLATED: Unknown @infer target '{tgt}'")
            else:
                total_latency_ms += _parse_int_limit(infer_map[tgt].budget.get("Latency", ""))
                reg_types[ins.reg] = _strip_type_origin(infer_map[tgt].out_type)
                conf_floor[ins.reg] = infer_map[tgt].min_conf
        elif ins.op in ("MAP", "PAR_MAP", "FILTER", "FOLD"):
            parts = [p.strip() for p in ins.args.strip("[]").split(",") if p.strip()]
            fn_ref = next((p for p in parts if p.startswith("#")), None)
            if fn_ref is not None:
                if fn_ref not in node_map:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    HIGHER_ORDER_NODE_CHECK\nVIOLATED: Higher-order {ins.op} references unknown @node '{fn_ref}'")
                else:
                    ho_callee = node_map[fn_ref]
                    if ho_callee.caps:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    HIGHER_ORDER_PURITY_CHECK\nVIOLATED: Higher-order {ins.op} requires a pure @node (CAPS: []), but '{fn_ref}' declares CAPS: {ho_callee.caps}")
                    non_cap_in = [p for p in ho_callee.inputs if "@cap" not in p[1]]
                    exp_arity = 2 if ins.op == "FOLD" else 1
                    if len(non_cap_in) != exp_arity:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    HIGHER_ORDER_ARITY_CHECK\nVIOLATED: Higher-order {ins.op} target '{fn_ref}' must accept {exp_arity} parameter(s), got {len(non_cap_in)}")
            reg_types[ins.reg] = "Int64" if ins.op == "FOLD" else "Slice"
            # Phase 20 r4 / P0-08b: JOIN, never overwrite. The r3 branch
            # let consumed External taint erase the callee's Origin:Model
            # and conf_floor (MAP [#score, xs:External] then GATE without
            # Conf). Origin, conf_floor (MAX) and type now union the
            # consumed operands with the callee summary, exactly like CALL.
            _ho_meta = {}
            if fn_ref is not None:
                _ho_meta = return_meta.get(fn_ref) or (
                    _declared_meta(node_map[fn_ref].out_type) if fn_ref in node_map else {})
            _ho_org = _join_origin(
                return_taint.get(fn_ref) if fn_ref is not None else None,
                _ho_meta.get("taint"),
                *[o for _, o in consumed_taint],
                *[f"Origin:{o}(field:{fn})" for _, flds in consumed_field_taint
                  for fn, o in sorted(flds.items())])
            if _ho_org:
                tainted[ins.reg] = f"DerivedVia{ins.op}({fn_ref}:{_ho_org})" if fn_ref else f"DerivedVia{ins.op}({_ho_org})"
            _ho_floors = [conf_floor[r] for r in
                          [t for t, _ in consumed_taint] + [t for t, _ in consumed_field_taint]
                          if r in conf_floor]
            if _ho_meta.get("conf_floor") is not None:
                _ho_floors.append(_ho_meta["conf_floor"])
            if _ho_floors:
                conf_floor[ins.reg] = max(_ho_floors)
            if ins.op == "FOLD" and _ho_meta.get("type"):
                reg_types[ins.reg] = _ho_meta["type"]
        elif ins.op == "LEN":
            reg_types[ins.reg] = "Int64"
            if consumed_taint: tainted[ins.reg] = f"DerivedViaLEN({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op in ("SLICE", "CONCAT"):
            parts = [p.strip() for p in ins.args.strip("[]").split(",") if p.strip()]
            if ins.op == "SLICE" and any(any(_references_symbol(parts[i], t) for t in list(tainted) + list(field_tainted)) for i in range(1, len(parts))):
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PC_TAINT_CHECK\nVIOLATED: Slice start/end index must not depend on tainted data")
            src_t = reg_types.get(parts[0], "Str") if parts else "Str"
            reg_types[ins.reg] = "Str" if (src_t == "Str" or (parts and parts[0].startswith('"'))) else src_t
            if consumed_taint: tainted[ins.reg] = f"DerivedVia{ins.op}({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op == "FIND":
            reg_types[ins.reg] = "Int64"
            if consumed_taint: tainted[ins.reg] = f"DerivedViaFIND({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op == "PARSE_INT":
            reg_types[ins.reg] = "__ParseResult"
            if consumed_taint: tainted[ins.reg] = f"DerivedViaPARSE_INT({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op == "BYTES_VIEW":
            _bv_parts = [x.strip() for x in ins.args.strip("[]").split(",") if x.strip()]
            if any(any(_references_symbol(_bv_parts[i], t) for t in list(tainted) + list(field_tainted)) for i in range(1, len(_bv_parts))):
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PC_TAINT_CHECK\nVIOLATED: BYTES_VIEW offset/length must not depend on tainted data")
            reg_types[ins.reg] = "Bytes"
            if consumed_taint: tainted[ins.reg] = f"DerivedViaBYTES_VIEW({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op == "BV_TO_INT":
            reg_types[ins.reg] = "Int64"
            if consumed_taint: tainted[ins.reg] = f"DerivedViaBV_TO_INT({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op == "INT_TO_DEC":
            reg_types[ins.reg] = "Decimal<2>"
            if consumed_taint: tainted[ins.reg] = f"DerivedViaINT_TO_DEC({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op == "DEC_TO_FLOAT":
            reg_types[ins.reg] = "Float64"
            if consumed_taint: tainted[ins.reg] = f"DerivedViaDEC_TO_FLOAT({consumed_taint[0][0]}:{consumed_taint[0][1]})"
        elif ins.op == "GATE":
            # Phase 20 / P0-08 (+P0-08b): GATE is the only declassification
            # point, so it is checked structurally and with Z3, never by
            # substring. A tautology, a Conf floor below the @infer/policy
            # threshold, a predicate that does not constrain the tainted
            # value itself, or a missing ELSE Rejected/Escalated all fail
            # closed and the result stays tainted.
            _gsrc = ins.args.split()[0] if ins.args.split() else ""
            _gate_errs = []
            _retained_fields = {}
            _m_gate = re.match(r"^(\S+)\s+REQUIRE\s+\((.*)\)\s+ELSE\s+RET\s+(.+)$", ins.args.strip())
            if not _m_gate:
                _gate_errs.append(f"Malformed GATE '{ins.args}' (expected 'GATE <src> REQUIRE (<pred>) ELSE RET Rejected(...)|Escalated(...)')")
                _pred = ""
            else:
                _pred = _m_gate.group(2).strip()
                _else_ret = _m_gate.group(3).strip()
                if not (_else_ret.startswith("Rejected") or _else_ret.startswith("Escalated")):
                    _gate_errs.append(f"GATE ELSE branch must be RET Rejected(...) or RET Escalated(...), got 'RET {_else_ret}'")
            _src_taint = tainted.get(_gsrc)
            if _gsrc in field_tainted:
                # Phase 20 r4: join every field origin; taking only the
                # first field let an Origin:Model field hide behind an
                # Origin:External one and skip the Conf floor.
                _ft = _join_origin(*[f"Origin:{o}(field:{fn})"
                                     for fn, o in sorted(field_tainted[_gsrc].items())])
                _src_taint = _join_origin(_src_taint, _ft) if _src_taint else _ft
            _atoms = _split_gate_atoms(_pred) if _pred else []
            _conf_atoms = [a for a in _atoms if re.match(r"^Conf\s*>=", a)]
            _val_atoms = [a for a in _atoms if not re.match(r"^Conf\s*(>=|<=|==|!=|<|>)", a)]
            if _src_taint:
                _field_names = set()
                _src_type = reg_types.get(_gsrc, "")
                if _src_type in type_map and type_map[_src_type].kind == "RECORD":
                    _field_names = {fn for fn, _ in type_map[_src_type].fields}
                _value_names = {"val", "OUT", "risk", _gsrc} | _field_names
                if not any(any(_references_symbol(a, vn) for vn in _value_names) for a in _val_atoms) and not _conf_atoms:
                    _gate_errs.append(f"GATE predicate '{_pred}' does not constrain the tainted value '{_gsrc}'")
                # Every clause must constrain the value or Conf; a side
                # clause about other variables/constants is disguise.
                for _a in _atoms:
                    if not re.match(r"^Conf\s*(>=|<=|==|!=|<|>)", _a) and not any(_references_symbol(_a, vn) for vn in _value_names):
                        _gate_errs.append(f"GATE clause '{_a}' does not constrain the tainted value or Conf (disguised tautology)")
                # Phase 20 r3 / P0-08: EVERY declassification (External or
                # Model) needs a real interval, not e.g. val != 123456789
                # or Conf alone. Policy required_bounds never substitute
                # for the GATE's own interval, and one-sided required
                # bounds are insufficient authority.
                _max_width = policy.max_declassify_width if policy is not None else 1_000_000
                def _interval_ok(atoms, name):
                    norm = [re.sub(rf"(?<![A-Za-z0-9_%]){re.escape(name)}(?![A-Za-z0-9_])", "val", _a) for _a in atoms]
                    lo = any(re.match(r"^val\s*(>=|>)", _a) or re.match(r"^.+\s*(<=|<)\s*val$", _a) for _a in norm)
                    hi = any(re.match(r"^val\s*(<=|<)", _a) or re.match(r"^.+\s*(>=|>)\s*val$", _a) for _a in norm)
                    eq = any(re.match(r"^val\s*==", _a) for _a in norm)
                    return eq or (lo and hi)
                _is_record = bool(_field_names)
                _width_names = ("val",)
                _retained_fields = {}
                if _is_record:
                    # Phase 20 r4 / P0-08: every tainted NUMERIC field
                    # must be bounded in an interval whose width Z3
                    # proves <= max_width -- all operators (<, <=, >,
                    # >=), literal or symbolic bounds alike. The r3
                    # regex-only >=/<= literal check plus
                    # max_width=None for records was the bypass.
                    # Non-numeric tainted fields have no interval: an
                    # Origin:Model field is declassified by a satisfied
                    # Conf floor, any other retained field keeps its
                    # taint on the GATE result (PROJECT of it stays
                    # tainted; it is never silently laundered).
                    _field_types = dict(type_map[_src_type].fields)
                    _field_origins = dict(field_tainted.get(_gsrc, {}))
                    for _fn, _fo in record_field_origins(_src_type, type_map).items():
                        _field_origins.setdefault(_fn, _fo)
                    if _gsrc in tainted and not _field_origins:
                        _whole = "Model" if "Model" in tainted[_gsrc] else "External"
                        _field_origins = {fn: _whole for fn in _field_names}
                    def _is_numeric_field(fn):
                        _ft = _full_base_type(_field_types.get(fn, ""))
                        return bool(re.match(r"(Int64|UInt[0-9]+|Decimal|Float(32|64))\b", _ft))
                    _numeric_tainted = sorted(fn for fn in _field_origins
                                              if _is_numeric_field(fn))
                    _ref_fields = [fn for fn in sorted(_field_names)
                                   if any(_references_symbol(_a, fn) for _a in _val_atoms)]
                    if not _ref_fields and not _interval_ok(_val_atoms, _gsrc):
                        _gate_errs.append(f"GATE predicate '{_pred}' does not bound any tainted record field in an interval")
                    for _fn in _numeric_tainted:
                        if _fn not in _ref_fields or not _interval_ok(_val_atoms, _fn):
                            _gate_errs.append(f"GATE predicate '{_pred}' does not bound tainted field '{_fn}' in an interval (lower+upper bound or equality required for every tainted numeric field)")
                    _width_names = tuple(_numeric_tainted) or ("val",)
                    _conf_ok = False
                    if "Model" in _src_taint:
                        _floor0 = conf_floor.get(_gsrc, 0.95)
                        if policy is not None:
                            _floor0 = max(_floor0, policy.min_confidence_bps / 10000.0)
                        _conf_ok = any(
                            (m := re.match(r"^Conf\s*>=\s*([0-9]+(?:\.[0-9]+)?)$", _ca))
                            and float(m.group(1)) >= _floor0 - 1e-12
                            for _ca in _conf_atoms)
                    _retained_fields = {
                        fn: fo for fn, fo in _field_origins.items()
                        if not _is_numeric_field(fn)
                        and not (fo == "Model" and _conf_ok)}
                elif not _interval_ok(_val_atoms, _gsrc) and not _interval_ok(_val_atoms, "val") and not _interval_ok(_val_atoms, "risk"):
                    _gate_errs.append(f"GATE predicate '{_pred}' does not bound the tainted value in an interval (lower+upper bound or equality required; Conf alone or a lone != declassifies almost everything)")
                if policy is not None and policy.required_bounds:
                    if not _interval_ok(list(policy.required_bounds), "val"):
                        _gate_errs.append(f"Architect policy required_bounds {policy.required_bounds} are one-sided; both lower and upper bounds (or equality) are required for declassification")
                if "Model" in _src_taint:
                    _floor = conf_floor.get(_gsrc, 0.95)
                    if policy is not None:
                        _floor = max(_floor, policy.min_confidence_bps / 10000.0)
                    _conf_vals = []
                    for _ca in _conf_atoms:
                        _cm = re.match(r"^Conf\s*>=\s*([0-9]+(?:\.[0-9]+)?)$", _ca)
                        if _cm:
                            _conf_vals.append(float(_cm.group(1)))
                    if not _conf_vals:
                        _gate_errs.append("GATE on Origin:Model data requires a Conf>=<floor> atom")
                    elif max(_conf_vals) < _floor - 1e-12:
                        _gate_errs.append(f"GATE Conf>={max(_conf_vals)} is below the required confidence floor {_floor} (@infer/policy threshold; P0-08b)")
                elif not _val_atoms:
                    _gate_errs.append("GATE on Origin:External data requires a value bound atom (e.g. val >= 0 AND val <= N)")
                if _atoms:
                    _extra = list(policy.required_bounds) if policy is not None else None
                    # Normalize the gated value's name to 'val' so policy
                    # required_bounds (written over val) alias correctly.
                    def _norm_atom(_a):
                        # Record fields keep their own names (each field is
                        # interval-checked above); scalar aliases fold to val.
                        _names = {_gsrc, "OUT"} if _is_record else _value_names
                        for _vn in sorted(_names, key=len, reverse=True):
                            if _vn in ("val",):
                                continue
                            _a = re.sub(rf"(?<![A-Za-z0-9_%]){re.escape(_vn)}(?![A-Za-z0-9_])", "val", _a)
                        return _a
                    _pre_atoms = []
                    for _pre in (node.spec.pre if node.spec else []):
                        _pre_atoms.extend(_split_gate_atoms(_pre))
                    _z = _gate_z3_check([_norm_atom(_a) for _a in _atoms], _extra, _pre_atoms,
                                        max_width=_max_width, width_names=_width_names)
                    if _z is None:
                        _gate_errs.append(f"GATE predicate '{_pred}' or PRE is not in the supported comparison fragment (fail-closed; unparseable PRE never discarded)")
                    else:
                        _sat, _taut, _implies, _clause_taut, _width_ok = _z
                        if _width_ok is False:
                            _gate_errs.append(f"GATE predicate '{_pred}' declassifies an interval wider than policy max_declassify_width {_max_width} (degenerate/symbolic interval rejected)")
                        if _taut:
                            _gate_errs.append(f"GATE predicate '{_pred}' is a tautology and declassifies nothing")
                        for _a, _ct in zip(_atoms, _clause_taut):
                            if _ct:
                                _gate_errs.append(f"GATE clause '{_a}' is tautological under PRE/Int64 bounds and restricts nothing")
                        if not _sat:
                            _gate_errs.append(f"GATE predicate '{_pred}' is unsatisfiable")
                        if _extra and not _implies:
                            _gate_errs.append(f"GATE predicate '{_pred}' does not imply Architect policy required_bounds {_extra}")
            for _ge in _gate_errs:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_GATE_CHECK\nVIOLATED: {_ge}")
            if _gate_errs and _src_taint:
                tainted[ins.reg] = f"UnverifiedGate({_gsrc}:{_src_taint})"
            elif _src_taint and _retained_fields:
                # Bounded numeric fields declassify; retained fields do not.
                field_tainted[ins.reg] = dict(_retained_fields)
            elif _src_taint and audit_log is not None:
                audit_log.append(declassify_audit_record(
                    capsule_hash=node_hash, node=node.name, reg=ins.reg,
                    taint_source=_src_taint, gate_predicate=_pred, policy=policy))
            reg_types[ins.reg] = reg_types.get(_gsrc, "Int64") if reg_types.get(_gsrc, "") in type_map else "Int64"
        elif ins.op == "CONSTRUCT":
            m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$", ins.args.strip())
            m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", ins.args.strip())
            if m_u:
                tname, vname = m_u.group(1), m_u.group(2)
                if tname not in type_map or type_map[tname].kind not in ("UNION", "ENUM"):
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    TYPE_CHECK\nVIOLATED: Unknown Union/Enum '{tname}'")
                else:
                    valid_vs = {vn for vn, _ in type_map[tname].variants}
                    if vname not in valid_vs:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    TYPE_CHECK\nVIOLATED: Variant '{vname}' not in {tname}")
                    reg_types[ins.reg] = tname
            elif m_rec:
                tname, body_f = m_rec.group(1), m_rec.group(2).strip()
                if tname not in type_map or type_map[tname].kind != "RECORD":
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    TYPE_CHECK\nVIOLATED: Unknown Record '{tname}'")
                else:
                    exp_f = {fn for fn, _ in type_map[tname].fields}
                    prov_f = {kv.split(":", 1)[0].strip() for kv in body_f.split(",") if ":" in kv} if body_f else set()
                    if prov_f != exp_f:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    TYPE_CHECK\nVIOLATED: Record {tname} fields mismatch")
                    reg_types[ins.reg] = tname
            elif ins.args.strip().startswith("Bytes["):
                reg_types[ins.reg] = "Bytes"
            elif ins.args.strip().startswith("Map["):
                reg_types[ins.reg] = "Map"
            else:
                reg_types[ins.reg] = "Slice"
            _fill_m = re.match(r"^Fill\[\s*([^,\]]+)\s*,", ins.args.strip())
            if _fill_m and any(_references_symbol(_fill_m.group(1), t) for t in list(tainted) + list(field_tainted)):
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PC_TAINT_CHECK\nVIOLATED: Fill size must not depend on tainted data")
            if m_rec and m_rec.group(1) in type_map and type_map[m_rec.group(1)].kind == "RECORD":
                _ft = {}
                for _kv in [x.strip() for x in m_rec.group(2).split(",") if ":" in x]:
                    _fn, _fv = _kv.split(":", 1)
                    for _t, _o in tainted.items():
                        if _references_symbol(_fv, _t):
                            _ft[_fn.strip()] = _o.replace("Origin:", "")
                    for _t, _flds in field_tainted.items():
                        if _references_symbol(_fv, _t):
                            _ft[_fn.strip()] = next(iter(_flds.values()))
                if _ft:
                    field_tainted[ins.reg] = _ft
                # whole-record taint only from declared field origins is
                # tracked per-field above; do not over-taint clean fields.
            elif consumed_taint or consumed_field_taint:
                taint_sources = consumed_taint or [
                    (t, 'Origin:{}(field)'.format(next(iter(f.values()))))
                    for t, f in consumed_field_taint
                ]
                tainted[ins.reg] = f"DerivedViaCONSTRUCT({taint_sources[0][1]})"
        elif ins.op == "PROJECT":
            parts = [p.strip() for p in ins.args.strip("[]").split(",")]
            if len(parts) == 2:
                src_r, fi = parts[0], parts[1]
                src_t = reg_types.get(src_r, "")
                if src_t == "Bytes":
                    reg_types[ins.reg] = "UInt8"
                elif src_t in type_map and type_map[src_t].kind == "RECORD":
                    fmap = dict(type_map[src_t].fields)
                    if fi not in fmap:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    TYPE_CHECK\nVIOLATED: Field '{fi}' does not exist in Record {src_t}")
                    else: reg_types[ins.reg] = _strip_type_origin(fmap[fi])
                else: reg_types[ins.reg] = "Int64"
            _proj_parts = [x.strip() for x in ins.args.strip("[]").split(",")]
            if len(_proj_parts) == 2 and _proj_parts[0] in field_tainted:
                if _proj_parts[1] in field_tainted[_proj_parts[0]]:
                    tainted[ins.reg] = f"Origin:{field_tainted[_proj_parts[0]][_proj_parts[1]]}(field:{_proj_parts[1]})"
                # projecting a clean field of a partly-tainted record is clean
            elif consumed_taint or consumed_field_taint:
                taint_sources = consumed_taint or [
                    (t, 'Origin:{}(field)'.format(next(iter(f.values()))))
                    for t, f in consumed_field_taint
                ]
                tainted[ins.reg] = f"DerivedViaPROJECT({taint_sources[0][1]})"
        elif ins.op == "MATCH":
            tgt_r, arms = parse_match_arms(ins.args)
            tgt_t = reg_types.get(tgt_r, "")
            if arms and tgt_t == "__ParseResult":
                exp_vs = {"Ok", "Err"}; cov = {tag for tag, _, _ in arms}
                if "_" not in cov and (exp_vs - cov):
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    MATCH_EXHAUSTIVENESS_CHECK\nVIOLATED: Non-exhaustive MATCH on PARSE_INT result ({tgt_r}): missing {sorted(exp_vs - cov)}")
            elif arms and tgt_t in type_map and type_map[tgt_t].kind in ("UNION", "ENUM"):
                exp_vs = {vn for vn, _ in type_map[tgt_t].variants}
                cov = {tag for tag, _, _ in arms}
                if "_" not in cov and (exp_vs - cov):
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    MATCH_EXHAUSTIVENESS_CHECK\nVIOLATED: Non-exhaustive MATCH on {tgt_t} ({tgt_r}): missing variant(s) {sorted(exp_vs - cov)}")
                unk = sorted((cov - {"_"}) - exp_vs)
                if unk:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    MATCH_EXHAUSTIVENESS_CHECK\nVIOLATED: Unknown variant(s) {unk} in MATCH on {tgt_t}")
            reg_types[ins.reg] = "Int64"
            if tgt_r in tainted or tgt_r in field_tainted:
                pc_tainted = True
            if consumed_taint or consumed_field_taint:
                taint_sources = consumed_taint or [
                    (t, 'Origin:{}(field)'.format(next(iter(f.values()))))
                    for t, f in consumed_field_taint
                ]
                tainted[ins.reg] = f"DerivedViaMATCH({taint_sources[0][1]})"
        elif ins.op == "HOLE":
            tgt = ins.args.split()[0] if ins.args.split() else ""
            if tgt not in hole_map:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SWARM_HOLE_CHECK\nVIOLATED: Unknown ?hole '{tgt}'")
            else:
                hd = hole_map[tgt]; reg_types[ins.reg] = _strip_type_origin(hd.out_type)
                for hc in hd.caps:
                    if hc not in node_cap_set:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: ?hole '{tgt}' requests '{hc}' not in parent")
                total_latency_ms += _parse_int_limit(hd.budget.get("Latency", ""))
                h_calls = _parse_int_limit(hd.budget.get("Calls", ""))
                if tgt in fill_map: h_calls = max(h_calls, sum(1 for fi in fill_map[tgt].body if fi.op == "CALL"))
                call_count += h_calls
                if (consumed_taint or consumed_field_taint) and hd.caps:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_TAINT_CHECK\nVIOLATED: Tainted data passed to effectful ?hole '{tgt}'")
                _hm = hole_meta.get(tgt) or _declared_meta(hd.out_type)
                _hole_org = _join_origin(hole_taint.get(tgt), _hm.get("taint"),
                                         *[o for _, o in consumed_taint],
                                         *['Origin:{}(field)'.format(next(iter(f.values()))) for _, f in consumed_field_taint])
                if _hole_org:
                    tainted[ins.reg] = f"TaintedViaHole({tgt}:{_hole_org})"
                if _hm.get("conf_floor") is not None:
                    conf_floor[ins.reg] = _hm["conf_floor"]
                if _hm.get("type"):
                    reg_types[ins.reg] = _hm["type"]
        elif ins.op in ("CALL", "SPAWN"):
            tgt = ins.args.split()[0] if ins.args.split() else ""
            if tgt.startswith("#"):
                if tgt in extern_map:
                    ext = extern_map[tgt]
                    call_count += 1
                    total_latency_ms += _parse_int_limit(ext.budget.get("Latency", ""))
                    reg_types[ins.reg] = _strip_type_origin(ext.out_type)
                    for treg, origin in consumed_taint:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_TAINT_CHECK\nVIOLATED: Unverified data '{treg}' ({origin}) flows directly into @extern CALL '{tgt}'")
                    if ext.cap not in node_cap_set:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: @extern '{tgt}' requires capability '{ext.cap}' not granted in CAPS {node.caps}")
                    elif ext.op in denied_ops:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: @extern '{tgt}' operation '{ext.op}' is FORBIDDEN in DENY list")
                    elif allowed_ops and ext.op not in allowed_ops:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: @extern '{tgt}' operation '{ext.op}' not granted in ALLOW list of {ext.cap}")
                    tainted[ins.reg] = f"Origin:External(Extern:{tgt})"
                elif tgt not in node_map:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    NODE_CALL_CHECK\nVIOLATED: Unknown @node or @extern '{tgt}'")
                else:
                    callee = node_map[tgt]; reg_types[ins.reg] = _full_base_type(callee.out_type)
                    if tgt == node.name:
                        if steps_limit is None or steps_limit < 1:
                            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    FUEL_BUDGET_CHECK\nVIOLATED: Recursive @node '{tgt}' requires BUDGET: [Steps<=N]")
                    else:
                        for cc in callee.caps:
                            if cc not in node_cap_set:
                                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: Callee @node '{tgt}' requires '{cc}' not in caller")
                        total_latency_ms += _parse_int_limit(callee.budget.get("Latency", ""))
                        c_calls = max(_parse_int_limit(callee.budget.get("Calls", "")), sum(1 for ci in callee.body if ci.op == "CALL" and not ci.args.strip().startswith("#")))
                        call_count += c_calls
                    if (consumed_taint or consumed_field_taint) and callee.caps:
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_TAINT_CHECK\nVIOLATED: Tainted data passed to effectful @node '{tgt}'")
                    # Phase 20 r3 / P0-08b: JOIN origins. An External
                    # argument must never overwrite the callee's Model
                    # origin/conf_floor (or vice versa).
                    _cm2 = return_meta.get(tgt) or _declared_meta(callee.out_type)
                    _call_org = _join_origin(return_taint.get(tgt), _cm2.get("taint"),
                                             *[o for _, o in consumed_taint],
                                             *['Origin:{}(field)'.format(next(iter(f.values()))) for _, f in consumed_field_taint])
                    if _call_org:
                        tainted[ins.reg] = f"TaintedViaNode({tgt}:{_call_org})"
                    if _cm2.get("conf_floor") is not None:
                        conf_floor[ins.reg] = _cm2["conf_floor"]
                    if _cm2.get("type"):
                        reg_types[ins.reg] = _cm2["type"]
            else:
                call_count += 1; reg_types[ins.reg] = "Int64"
                _call_args = [x.strip() for x in ins.args[ins.args.find("[") + 1:ins.args.rfind("]")].split(",") if x.strip()] if "[" in ins.args else []
                for _ca in _call_args:
                    _ct = reg_types.get(_ca, "")
                    if _ct == "__ParseResult" or (_ct in type_map and type_map[_ct].kind in ("UNION", "ENUM")) or _ct.startswith("Union["):
                        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    ABSTENTION_CHECK\nVIOLATED: Union value '{_ca}' ({_ct}) passed directly to effectful CALL without MATCH separating Ok from Uncertain")
                for treg, origin in consumed_taint:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_TAINT_CHECK\nVIOLATED: Unverified data '{treg}' ({origin}) flows directly into effectful CALL")
                op_name = tgt.split(".", 1)[1] if "." in tgt else tgt
                if not node.caps:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: Pure capsule attempted effectful CALL '{tgt}'")
                elif op_name in denied_ops:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: Operation '{op_name}' is FORBIDDEN in DENY list")
                elif allowed_ops and op_name not in allowed_ops:
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: Operation '{op_name}' not granted by CAPS {node.caps}")
        else:
            if ins.op in ("CONST", "VAL") and ins.args.strip().startswith('"'):
                reg_types[ins.reg] = "Str"
            elif ins.op == "UPDATE_LINEAR":
                _up0 = ins.args.strip("[]").split(",")[0].strip()
                reg_types[ins.reg] = reg_types.get(_up0, "Slice")
            else:
                reg_types[ins.reg] = _full_base_type(node.out_type) if (ins.op == "CONST" and profile in ("@systems", "@tensor", "@finance")) else "Int64"
            if ins.op == "UPDATE_LINEAR":
                _ul = [x.strip() for x in ins.args.strip("[]").split(",") if x.strip()]
                if len(_ul) > 1 and any(_references_symbol(_ul[1], t) for t in list(tainted) + list(field_tainted)):
                    errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    PC_TAINT_CHECK\nVIOLATED: UPDATE_LINEAR index must not depend on tainted data")
            if ins.op == "GUARD" and (consumed_taint or consumed_field_taint):
                pc_tainted = True
                tainted[ins.reg] = f"DerivedViaGUARD({(consumed_taint or [(t, 'Origin:{}(field)'.format(next(iter(f.values())))) for t, f in consumed_field_taint])[0][1]})"
            elif consumed_taint or consumed_field_taint:
                tainted[ins.reg] = f"DerivedVia{ins.op}({(consumed_taint or [(t, 'Origin:{}(field)'.format(next(iter(f.values())))) for t, f in consumed_field_taint])[0][1]})"

        # Phase 20 r3: uniform metadata propagation for EVERY instruction.
        # conf_floor combines by MAX (the strictest floor among operands
        # and the callee summary governs; min() let a weak @infer launder
        # a strong one). Union type propagates through VAL/arithmetic/
        # SEND/RECV/CALL/... and scalar use without MATCH is rejected.
        _ref_syms = [r for r in RE_REG_REF.findall(ins.args)]
        _ref_syms += [t for t in reg_types if not t.startswith("%") and _references_symbol(ins.args, t)]
        _union_refs = [r for r in dict.fromkeys(_ref_syms) if _is_union_type(reg_types.get(r, ""))]
        if _union_refs and ins.op not in ("MATCH", "VAL", "SEND", "GATE"):
            _tgt0 = ins.args.split()[0] if ins.args.split() else ""
            _union_ok = False
            if ins.op in ("CALL", "SPAWN") and _tgt0 in node_map:
                _in_types = [_full_base_type(t) for _, t in node_map[_tgt0].inputs]
                _union_ok = all(reg_types.get(r) in _in_types for r in _union_refs)
            if ins.op == "HOLE" and _tgt0 in hole_map:
                _in_types = [_full_base_type(t) for _, t in hole_map[_tgt0].inputs]
                _union_ok = all(reg_types.get(r) in _in_types for r in _union_refs)
            if not _union_ok:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    ABSTENTION_CHECK\nVIOLATED: Union value(s) {_union_refs} used as scalar in {ins.op} without MATCH separating Ok from Uncertain")
        if _union_refs and ins.op not in ("MATCH", "SEND", "GATE", "CONSTRUCT"):
            # Type is never laundered back to Int64 by derivation.
            if not _is_union_type(reg_types.get(ins.reg, "")):
                reg_types[ins.reg] = reg_types[_union_refs[0]]
        if ins.op == "GATE":
            if ins.reg not in tainted:
                conf_floor.pop(ins.reg, None)  # declassified: floor discharged
            else:
                _gf = [conf_floor[r] for r in _ref_syms if r in conf_floor]
                if _gf:
                    conf_floor[ins.reg] = max(_gf)
        elif ins.op != "INFER":
            _floors = [conf_floor[r] for r in _ref_syms if r in conf_floor]
            if ins.reg in conf_floor:
                _floors.append(conf_floor[ins.reg])
            if _floors and ins.op != "CONST":
                conf_floor[ins.reg] = max(_floors)

    if open_tasks:
        orphans = ", ".join(f"{r}({t})" for r, t in sorted(open_tasks.items()))
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    STRUCTURED_CONCURRENCY_CHECK\nVIOLATED: Orphan task(s) leaked without AWAIT before RET: {orphans}")
    for ref in RE_REG_REF.findall(node.ret_expr):
        if ref not in defined_regs:
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SSA_WELLFORMED_CHECK\nVIOLATED: RET references undefined register '{ref}'")
    _ret_org = None
    for _t, _o in list(tainted.items()):
        if _references_symbol(node.ret_expr, _t):
            _ret_org = _o
            break
    if _ret_org is None:
        for _t, _flds in field_tainted.items():
            if _references_symbol(node.ret_expr, _t):
                _ret_org = f"Origin:{next(iter(_flds.values()))}(field)"
                break
    _implicit = "Origin:External(ImplicitPC)" if pc_tainted else None
    _summary_org = _join_origin(_ret_org, _implicit,
                                f"Origin:{origin_of_type(node.out_type, type_map)}" if origin_of_type(node.out_type, type_map) else None)
    if summary_out is not None:
        summary_out[node.name] = _summary_org
    if summary_meta_out is not None:
        _ret_floors = [conf_floor[r] for r in RE_REG_REF.findall(node.ret_expr) if r in conf_floor]
        _ret_floors += [conf_floor[t] for t in conf_floor if not t.startswith("%") and _references_symbol(node.ret_expr, t)]
        _decl = _declared_meta(node.out_type)
        if _decl.get("conf_floor") is not None:
            _ret_floors.append(_decl["conf_floor"])
        _ret_type = _full_base_type(node.out_type)
        for _r in RE_REG_REF.findall(node.ret_expr):
            if _is_union_type(reg_types.get(_r, "")):
                _ret_type = reg_types[_r]
        summary_meta_out[node.name] = {
            "taint": _summary_org,
            "conf_floor": max(_ret_floors) if _ret_floors else None,
            "type": _ret_type,
        }
    # Phase 20 r3 / P0-09: implicit flow is an error in the node itself,
    # not only in callers' summaries. A standalone node whose RET is
    # reached under a tainted PC leaks the predicate through its clean
    # OUT unless the OUT declares the origin.
    if pc_tainted and not origin_of_type(node.out_type, type_map):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_TAINT_CHECK\nVIOLATED: RET reached under tainted program counter (implicit flow) but OUT type '{node.out_type}' declares no epistemic origin")
    # Phase 20 r3 / ADR-002.2: RET Escalated in ANY position (final RET,
    # GUARD ELSE, MATCH arm, GATE ELSE) with scalar OUT evades POST.
    _escalated_positions = []
    if node.ret_expr.strip().startswith("Escalated"):
        _escalated_positions.append("RET")
    for _ins in node.body:
        if re.search(r"\bRET\s+Escalated\b", _ins.args) or re.search(r"=>\s*Escalated\b", _ins.args):
            _escalated_positions.append(_ins.op)
    if _escalated_positions:
        _out_core = _full_base_type(node.out_type)
        _out_variants = set()
        if _out_core in type_map and type_map[_out_core].kind in ("UNION", "ENUM"):
            _out_variants = {vn for vn, _ in type_map[_out_core].variants}
        elif _out_core.startswith("Union["):
            _out_variants = {x.split(":")[0].strip() for x in _out_core[6:-1].split(",")}
        if not (_out_variants & {"Uncertain", "Escalated"}):
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    ABSTENTION_CHECK\nVIOLATED: RET Escalated(...) via {_escalated_positions} with scalar OUT '{node.out_type}' evades POST; abstention requires OUT Union with an Uncertain/Escalated variant")
    for _r in RE_REG_REF.findall(node.ret_expr):
        if _is_union_type(reg_types.get(_r, "")) and not _is_union_type(_full_base_type(node.out_type)):
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    ABSTENTION_CHECK\nVIOLATED: Union value '{_r}' returned through scalar OUT '{node.out_type}' without MATCH")
    if _ret_org and not origin_of_type(node.out_type, type_map):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    EPISTEMIC_TAINT_CHECK\nVIOLATED: Un-gated tainted data ({_ret_org}) returned through RET but OUT type '{node.out_type}' declares no epistemic origin (taint laundering through @node return)")
    if "Calls" in node.budget and call_count > _parse_int_limit(node.budget["Calls"]):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    BUDGET_ENVELOPE_CHECK\nVIOLATED: Transitive CALL count ({call_count}) exceeds BUDGET")
    if "Latency" in node.budget and total_latency_ms > 0 and total_latency_ms > _parse_int_limit(node.budget["Latency"]):
        errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    BUDGET_ENVELOPE_CHECK\nVIOLATED: Transitive accumulated latency ({total_latency_ms}ms) exceeds BUDGET")
    return errors

def analyze_program_static(prog: ProgramAST, policy: Optional[ArchitectPolicy] = None, audit_log: Optional[List[dict]] = None) -> List[str]:
    """Single source of truth for taint/conf/union/PC analysis.

    Phase 20 r3 / P0-12: policy has no permissive default. A program
    declaring @cap/@extern/GATE authority analyzed without an operator
    Architect policy is rejected here, so every entrypoint delegating to
    this function (CLI, MCP, graph, registry, GBNF, cache) fails closed.
    """
    errors = []
    if policy is None and program_requires_policy(prog):
        errors.append("!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   program\nSTAGE:    POLICY_REQUIRED\nVIOLATED: Architect policy required: program declares @cap/@extern/GATE authority and no operator policy was supplied (fail-closed, no self-granting)")
    for imp in prog.imports:
        errors.append(
            f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @import {imp.merkle_ref}\n"
            f"STAGE:    MERKLE_IMPORT_UNRESOLVED\n"
            f"VIOLATED: Unresolved content-addressed import '{imp.merkle_ref}'\n"
            f"FIX_HINT: Link against a verified Merkle Registry via AxiomMerkleRegistry.link_program() or `--registry <dir>`"
        )
    # Phase 20 / P0-12: duplicate declarations never override earlier ones.
    for _kind, _decls in (("@cap", prog.caps), ("@type", prog.types), ("@node", prog.nodes),
                          ("@extern", prog.externs), ("@infer", prog.infers), ("?hole", prog.holes)):
        _seen = set()
        for _d in _decls:
            if _d.name in _seen:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {_kind} {_d.name}\nSTAGE:    DUPLICATE_DECL_CHECK\nVIOLATED: Duplicate {_kind} declaration '{_d.name}' (later declaration must not override the earlier one)")
            _seen.add(_d.name)
    for _t in prog.types:
        if malformed_origin(_t.base) or any(malformed_origin(ft) for _, ft in _t.fields) or any(vt and malformed_origin(vt) for _, vt in _t.variants):
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @type {_t.name}\nSTAGE:    EPISTEMIC_ORIGIN_CHECK\nVIOLATED: Malformed epistemic origin annotation in @type declaration")
    cap_map = {}
    for _c in prog.caps:
        cap_map.setdefault(_c.name, _c)  # first declaration wins; duplicates already rejected above
        if set(_c.allow) & set(_c.deny):
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @cap {_c.name}\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: @cap '{_c.name}' lists {sorted(set(_c.allow) & set(_c.deny))} in both ALLOW and DENY")
    infer_map = {inf.name: inf for inf in prog.infers}
    hole_map = {h.name: h for h in prog.holes}
    fill_map = {fl.hole_name: fl for fl in prog.fills}
    type_map = {t.name: t for t in prog.types}
    node_map = {n.name: n for n in prog.nodes}
    extern_map = {e.name: e for e in prog.externs}
    for ext in prog.externs:
        if "Origin:External" not in ext.out_type:
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @extern {ext.name}\nSTAGE:    EXTERN_TAINT_MANDATORY\nVIOLATED: @extern OUT must declare <Origin:External>")
        if ext.cap not in cap_map:
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @extern {ext.name}\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: @extern references undeclared capability '{ext.cap}'")
        else:
            cd = cap_map[ext.cap]
            if ext.op in cd.deny:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @extern {ext.name}\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: @extern operation '{ext.op}' is FORBIDDEN in DENY list of {ext.cap}")
            elif cd.allow and ext.op not in cd.allow:
                errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @extern {ext.name}\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: @extern operation '{ext.op}' not in ALLOW list of {ext.cap}")
    errors.extend(_detect_node_call_cycles(node_map))
    # Interprocedural return-taint summaries by fixpoint (bounded: taint
    # only ever appears, never disappears, so this terminates quickly).
    return_taint, hole_taint, return_meta, hole_meta = _compute_summaries(
        prog, cap_map, infer_map, hole_map, fill_map, type_map, node_map, extern_map, policy)
    for node in prog.nodes:
        errors.extend(analyze_node_static(node, cap_map, infer_map, hole_map, fill_map, type_map, node_map, extern_map, target_kind="@node", profile=prog.profile, policy=policy, audit_log=audit_log, return_taint=return_taint, hole_taint=hole_taint, return_meta=return_meta, hole_meta=hole_meta))
    for fl in prog.fills:
        if fl.hole_name not in hole_map:
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @fill {fl.hole_name}\nSTAGE:    SWARM_HOLE_CHECK\nVIOLATED: @fill targets unknown ?hole '{fl.hole_name}'")
        else:
            errors.extend(analyze_node_static(synthesize_filled_hole_node(hole_map[fl.hole_name], fl), cap_map, infer_map, hole_map, fill_map, type_map, node_map, extern_map, target_kind=f"@fill({fl.agent_meta})", profile=prog.profile, policy=policy, audit_log=audit_log, return_taint=return_taint, hole_taint=hole_taint, return_meta=return_meta, hole_meta=hole_meta))
    for eq in prog.equivs:
        if eq.node_a not in node_map or eq.node_b not in node_map:
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @equiv {eq.node_a} {eq.node_b}\nSTAGE:    EQUIV_DECL_CHECK\nVIOLATED: Unknown @node")
        elif len(node_map[eq.node_a].inputs) != len(node_map[eq.node_b].inputs):
            errors.append(f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @equiv {eq.node_a} {eq.node_b}\nSTAGE:    EQUIV_DECL_CHECK\nVIOLATED: Input arity mismatch")
    return errors


def _compute_summaries(prog, cap_map, infer_map, hole_map, fill_map, type_map, node_map, extern_map, policy):
    """Interprocedural summaries (taint + conf_floor + Union type) by fixpoint."""
    return_taint: Dict[str, Optional[str]] = {}
    hole_taint: Dict[str, Optional[str]] = {}
    return_meta: Dict[str, dict] = {}
    hole_meta: Dict[str, dict] = {}
    def _merge(store_t, store_m, name, summ, meta):
        changed = False
        org = summ.get(name)
        if org and not store_t.get(name):
            store_t[name] = org; changed = True
        m = meta.get(name)
        if m:
            prev = store_m.get(name, {})
            floors = [x for x in (prev.get("conf_floor"), m.get("conf_floor")) if x is not None]
            merged = {"taint": org or prev.get("taint"),
                      "conf_floor": max(floors) if floors else None,
                      "type": m.get("type") or prev.get("type")}
            if merged != prev:
                store_m[name] = merged; changed = True
        return changed
    for _ in range(len(prog.nodes) + len(prog.fills) + 3):
        _changed = False
        for node in prog.nodes:
            _summ, _meta = {}, {}
            analyze_node_static(node, cap_map, infer_map, hole_map, fill_map, type_map, node_map, extern_map,
                                target_kind="@node", profile=prog.profile, policy=policy,
                                return_taint=return_taint, hole_taint=hole_taint, summary_out=_summ,
                                return_meta=return_meta, hole_meta=hole_meta, summary_meta_out=_meta)
            _changed = _merge(return_taint, return_meta, node.name, _summ, _meta) or _changed
        for fl in prog.fills:
            if fl.hole_name in hole_map:
                _summ, _meta = {}, {}
                analyze_node_static(synthesize_filled_hole_node(hole_map[fl.hole_name], fl), cap_map, infer_map,
                                    hole_map, fill_map, type_map, node_map, extern_map,
                                    target_kind=f"@fill({fl.agent_meta})", profile=prog.profile, policy=policy,
                                    return_taint=return_taint, hole_taint=hole_taint, summary_out=_summ,
                                    return_meta=return_meta, hole_meta=hole_meta, summary_meta_out=_meta)
                _changed = _merge(hole_taint, hole_meta, fl.hole_name, _summ, _meta) or _changed
        if not _changed:
            break
    return return_taint, hole_taint, return_meta, hole_meta


def compute_taint_summaries(prog: ProgramAST, policy: Optional[ArchitectPolicy] = None):
    """Public summary accessor so GBNF/step-check delegate to this analyzer
    instead of reimplementing taint rules (Phase 20 r3)."""
    cap_map = {}
    for _c in prog.caps:
        cap_map.setdefault(_c.name, _c)
    return _compute_summaries(
        prog, cap_map, {i.name: i for i in prog.infers}, {h.name: h for h in prog.holes},
        {fl.hole_name: fl for fl in prog.fills}, {t.name: t for t in prog.types},
        {n.name: n for n in prog.nodes}, {e.name: e for e in prog.externs}, policy)
