"""
Operand-Typed & Epistemic Taint-Aware Scoped GBNF Generator (`axiomc/gbnf_gen.py` — Phase 15 v1.3.0 AX-GRAPH, ADR-001.6).

Eliminates the `[^\n;]+` wildcard completely! Every emitted opcode rule strictly constrains:
  1. Operand arity (unary, binary, ternary, call-arity).
  2. Operand type compatibility (int, float, str, bytes, slice, map, stream, task, record, union).
  3. Epistemic Taint isolation at logit-mask time: registers with `<Origin:Model>` or `<Origin:External>`
     CANNOT appear inside effectful `CALL`, `SPAWN`, `SEND`, `PERSIST_STORE`, or `PERSIST_DELTA` operands
     until promoted through a `GATE` barrier!
  4. Capability & Profile scoping (`ALLOW` minus `DENY`, domain opcodes, `BUDGET: [Steps/Tasks/Queue/Persist]`).
"""
import copy
import re
from collections import Counter
from typing import Dict, List, Optional, Set, Tuple
from .ast_nodes import (
    CapDecl, HoleDecl, Instruction, NodeDecl, ProgramAST, TypeDecl,
    effective_domain, is_decimal_type, is_systems_type, is_tensor_type,
    parse_persist_budget_bytes, parse_queue_budget, parse_steps_budget, parse_tasks_budget,
)

from .policy import program_requires_policy
from .tiers import DeclaredTier
from .static_analyzer import analyze_program_static, compute_taint_summaries, origin_of_type as _origin_of_type, synthesize_filled_hole_node

RE_IDENT_OR_REG = re.compile(r"%[0-9A-Za-z_]+|[A-Za-z_][A-Za-z0-9_]*")


def tier_rule() -> str:
    """Single generated definition of the GBNF tier production, derived
    from the central DeclaredTier enum in declaration order. The static
    grammar files (spec/axiom0_v0.1.gbnf, axiomc/data/axiom0_v0.1.gbnf)
    are checked-in artifacts whose tier line must equal this generation
    (locked by the Phase 26 equality test; divergence fails the gate)."""
    return "tier ::= " + " | ".join(f'"{_t.value}"' for _t in DeclaredTier)


def _gbnf_alt(items: List[str]) -> str:
    if not items:
        return ""
    return " | ".join(f'"{it}"' for it in items)


def _classify_type_cat(type_str: str, type_map: Dict[str, TypeDecl]) -> str:
    bt = type_str.split("<Origin:", 1)[0].strip()
    if is_tensor_type(bt):
        return "float"
    if bt == "Bytes":
        return "bytes"
    if is_decimal_type(bt) or is_systems_type(bt):
        return "int"
    bt0 = bt.split("<", 1)[0].strip()
    if bt0 == "Str":
        return "str"
    if bt0 in ("List", "Array", "Slice"):
        return "slice"
    if bt0 == "Map":
        return "map"
    if bt0 == "Stream":
        return "stream"
    if bt0 == "Task":
        return "task"
    if bt0 in type_map:
        td = type_map[bt0]
        if td.kind == "RECORD":
            return f"record:{bt0}"
        if td.kind in ("UNION", "ENUM"):
            return f"union:{bt0}"
        if "Int" in td.base:
            return "int"
    return "int"


def infer_scope_types_and_taint(
    prog: ProgramAST,
    target_obj,
    defined_regs: Optional[List[str]] = None,
) -> Tuple[Dict[str, str], Dict[str, bool], Set[str], List[str]]:
    type_map = {t.name: t for t in prog.types}
    infer_map = {d.name: d for d in prog.infers}
    extern_map = {e.name: e for e in prog.externs}
    node_map = {n.name: n for n in prog.nodes}
    hole_map = {h.name: h for h in prog.holes}

    sym_types: Dict[str, str] = {}
    sym_tainted: Dict[str, bool] = {}
    # Phase 20 r3: interprocedural taint comes from the static analyzer's
    # summaries (single source of truth), covering multi-hop helpers,
    # SPAWN/AWAIT and MAP/FOLD closures.
    try:
        _ret_taint, _hole_taint, _ret_meta, _hole_meta = compute_taint_summaries(prog)
    except Exception:
        _ret_taint, _hole_taint, _ret_meta, _hole_meta = {}, {}, {}, {}
    _task_taint: Dict[str, bool] = {}
    live_tasks: Set[str] = set()
    ordered_regs: List[str] = []
    _channel_taint: Dict[str, bool] = {}

    if target_obj is None:
        return sym_types, sym_tainted, live_tasks, ordered_regs

    for pname, ptype in target_obj.inputs:
        if "@cap" in ptype:
            continue
        sym_types[pname] = _classify_type_cat(ptype, type_map)
        sym_tainted[pname] = _origin_of_type(ptype, type_map) is not None  # alias/record-field aware (P0-10/11)

    body_instrs: List[Instruction] = list(target_obj.body) if isinstance(target_obj, NodeDecl) else []
    allowed_reg_set = set(defined_regs) if defined_regs is not None else None

    for ins in body_instrs:
        if allowed_reg_set is not None and ins.reg not in allowed_reg_set:
            continue
        ordered_regs.append(ins.reg)
        op, args = ins.op, ins.args.strip()
        arg_refs = RE_IDENT_OR_REG.findall(args)
        any_tainted = any(sym_tainted.get(tok, False) for tok in arg_refs)

        if op == "INFER":
            iname = args.split()[0] if args.split() else ""
            idecl = infer_map.get(iname)
            sym_types[ins.reg] = _classify_type_cat(idecl.out_type, type_map) if idecl else "int"
            sym_tainted[ins.reg] = True
        elif op == "GATE":
            src_r = args.split()[0] if args.split() else ""
            sym_types[ins.reg] = sym_types.get(src_r, "int")
            sym_tainted[ins.reg] = False
        elif op == "CALL":
            tgt = args.split()[0] if args.split() else ""
            if tgt in extern_map:
                sym_types[ins.reg] = _classify_type_cat(extern_map[tgt].out_type, type_map)
                sym_tainted[ins.reg] = True
            elif tgt in node_map:
                sym_types[ins.reg] = _classify_type_cat(node_map[tgt].out_type, type_map)
                sym_tainted[ins.reg] = bool(any_tainted or _ret_taint.get(tgt)
                                            or (_ret_meta.get(tgt) or {}).get("taint")
                                            or _origin_of_type(node_map[tgt].out_type, type_map) is not None)
            else:
                sym_types[ins.reg] = "int"
                sym_tainted[ins.reg] = any_tainted
        elif op == "HOLE":
            tgt = args.split()[0] if args.split() else ""
            hdecl = hole_map.get(tgt)
            sym_types[ins.reg] = _classify_type_cat(hdecl.out_type, type_map) if hdecl else "int"
            sym_tainted[ins.reg] = bool(any_tainted or _hole_taint.get(tgt)
                                        or (_hole_meta.get(tgt) or {}).get("taint")
                                        or (hdecl is not None and _origin_of_type(hdecl.out_type, type_map) is not None))
        elif op == "SPAWN":
            sym_types[ins.reg] = "task"
            _stgt = args.split()[0] if args.split() else ""
            sym_tainted[ins.reg] = bool(any_tainted or _ret_taint.get(_stgt)
                                        or (_ret_meta.get(_stgt) or {}).get("taint"))
            _task_taint[ins.reg] = sym_tainted[ins.reg]
            live_tasks.add(ins.reg)
        elif op == "AWAIT":
            t_ref = args.strip("[]").strip()
            live_tasks.discard(t_ref)
            sym_types[ins.reg] = "int"
            sym_tainted[ins.reg] = bool(_task_taint.get(t_ref, False) or sym_tainted.get(t_ref, False))
        elif op == "CHAN_NEW":
            sym_types[ins.reg] = "stream"
            sym_tainted[ins.reg] = False
        elif op == "PERSIST_LOAD":
            sym_types[ins.reg] = "int"
            sym_tainted[ins.reg] = True  # persistent state is untrusted (P0-10)
        elif op == "SEND":
            _ps = [x.strip() for x in args.strip("[]").split(",") if x.strip()]
            if len(_ps) == 2 and sym_tainted.get(_ps[1], False):
                _channel_taint[_ps[0]] = True
            sym_types[ins.reg] = "int"
            sym_tainted[ins.reg] = any_tainted
        elif op == "RECV":
            _ch = args.strip("[]").strip()
            sym_types[ins.reg] = "int"
            sym_tainted[ins.reg] = bool(_channel_taint.get(_ch, False))
        elif op in ("PERSIST_STORE", "PERSIST_DELTA", "LEN", "FIND", "GUARD", "EQ", "LT", "GT", "BV_TO_INT", "INT_TO_DEC", "STATE_DELTA", "ADD", "SUB", "MUL", "DIV", "BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR", "DADD", "DSUB", "DMUL", "DDIV"):
            sym_types[ins.reg] = "int"
            sym_tainted[ins.reg] = any_tainted
        elif op in ("FADD", "FSUB", "FMUL", "FDIV", "FCLAMP", "FABS", "DEC_TO_FLOAT"):
            sym_types[ins.reg] = "float"
            sym_tainted[ins.reg] = any_tainted
        elif op == "PARSE_INT":
            sym_types[ins.reg] = "union:__ParseResult"
            sym_tainted[ins.reg] = any_tainted
        elif op == "BYTES_VIEW":
            sym_types[ins.reg] = "bytes"
            sym_tainted[ins.reg] = any_tainted
        elif op == "CONCAT":
            p0 = args.strip("[]").split(",")[0].strip()
            sym_types[ins.reg] = "str" if (p0.startswith('"') or sym_types.get(p0) == "str") else sym_types.get(p0, "slice")
            sym_tainted[ins.reg] = any_tainted
        elif op == "SLICE":
            p0 = args.strip("[]").split(",")[0].strip()
            sym_types[ins.reg] = "str" if (p0.startswith('"') or sym_types.get(p0) == "str") else "slice"
            sym_tainted[ins.reg] = any_tainted
        elif op == "CONSTRUCT":
            m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.", args)
            m_r = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[", args)
            if m_u: sym_types[ins.reg] = f"union:{m_u.group(1)}"
            elif m_r: sym_types[ins.reg] = f"record:{m_r.group(1)}"
            elif args.startswith("Map["): sym_types[ins.reg] = "map"
            elif args.startswith("Bytes["): sym_types[ins.reg] = "bytes"
            else: sym_types[ins.reg] = "slice"
            sym_tainted[ins.reg] = any_tainted
        elif op in ("MAP", "PAR_MAP", "FILTER", "FOLD", "UPDATE_LINEAR"):
            p0 = args.strip("[]").split(",")[0].strip()
            sym_types[ins.reg] = "int" if op == "FOLD" else sym_types.get(p0, "slice")
            _fn = next((x.strip() for x in args.strip("[]").split(",") if x.strip().startswith("#")), None)
            sym_tainted[ins.reg] = bool(any_tainted or (_fn and (_ret_taint.get(_fn)
                                        or (_ret_meta.get(_fn) or {}).get("taint"))))
        elif op == "PROJECT":
            ps = [x.strip() for x in args.strip("[]").split(",")]
            st = sym_types.get(ps[0], "")
            if st.startswith("record:") and len(ps) == 2:
                td = type_map.get(st.split(":", 1)[1])
                ft = dict(td.fields).get(ps[1], "Int64") if td else "Int64"
                sym_types[ins.reg] = _classify_type_cat(ft, type_map)
            else:
                sym_types[ins.reg] = "int"
            sym_tainted[ins.reg] = any_tainted
        elif op in ("CONST", "VAL"):
            if args.startswith('"') and args.endswith('"'):
                sym_types[ins.reg] = "str"
            elif effective_domain(target_obj, prog.profile) == "@tensor":
                sym_types[ins.reg] = "float"
            else:
                sym_types[ins.reg] = "int"
            sym_tainted[ins.reg] = any_tainted
        else:
            sym_types[ins.reg] = "int"
            sym_tainted[ins.reg] = any_tainted

    if defined_regs is not None:
        for r in defined_regs:
            if r not in ordered_regs:
                ordered_regs.append(r)
                sym_types.setdefault(r, "int")
                sym_tainted.setdefault(r, False)

    return sym_types, sym_tainted, live_tasks, ordered_regs


def generate_scoped_gbnf(
    prog: ProgramAST,
    target_name: Optional[str] = None,
    defined_regs: Optional[List[str]] = None,
    policy=None,
) -> str:
    # Phase 20 r4: scoped grammar generation for an authority-bearing
    # program (@cap/GATE) requires the operator policy, same boundary
    # as validate_line_against_scoped_gbnf. No policy, no grammar --
    # fail closed instead of silently generating without authority.
    if policy is None and program_requires_policy(prog):
        raise ValueError(
            "Architect policy required for @cap/GATE program (fail-closed; "
            "GBNF authority comes from the operator, not the candidate)")
    cap_map: Dict[str, CapDecl] = {c.name: c for c in prog.caps}
    target_obj = None
    target_label = target_name or "global"
    if target_name:
        for h in prog.holes:
            if h.name == target_name: target_obj = h; break
        if target_obj is None:
            for n in prog.nodes:
                if n.name == target_name: target_obj = n; break
    elif prog.holes:
        target_obj = prog.holes[0]; target_label = target_obj.name
    elif prog.nodes:
        target_obj = prog.nodes[0]; target_label = target_obj.name

    eff_prof = effective_domain(target_obj, prog.profile) if target_obj is not None else prog.profile
    target_caps = list(target_obj.caps) if target_obj is not None else []
    target_budget = dict(target_obj.budget) if target_obj is not None else {}

    cap_param_by_cap: Dict[str, str] = {}
    scalar_params: List[str] = []
    if target_obj is not None:
        for pname, ptype in target_obj.inputs:
            if "@cap" in ptype and "#" in ptype:
                cap_param_by_cap["#" + ptype.split("#", 1)[1].strip()] = pname
            else:
                scalar_params.append(pname)

    sym_types, sym_tainted, live_tasks, regs_in_scope = infer_scope_types_and_taint(prog, target_obj, defined_regs)
    next_reg = f"%{len(regs_in_scope)}"

    int_all = [k for k, t in sym_types.items() if t == "int"]
    int_ver = [k for k in int_all if not sym_tainted.get(k, False)]
    flt_all = [k for k, t in sym_types.items() if t == "float"]
    str_all = [k for k, t in sym_types.items() if t == "str"]
    bytes_all = [k for k, t in sym_types.items() if t == "bytes"]
    slice_all = [k for k, t in sym_types.items() if t == "slice"]
    map_all = [k for k, t in sym_types.items() if t == "map"]
    stream_all = [k for k, t in sym_types.items() if t == "stream"]
    task_live = sorted(live_tasks)
    tainted_regs = [r for r in regs_in_scope if sym_tainted.get(r, False)]
    ver_any = [k for k in sym_types if not sym_tainted.get(k, False)]

    allowed_calls: List[str] = []
    denied_ops: Set[str] = set()
    for cid in target_caps:
        if cid in cap_map: denied_ops.update(cap_map[cid].deny)
    for cid in target_caps:
        if cid in cap_map:
            cp = cap_param_by_cap.get(cid, cid.lstrip("#").lower())
            for op_name in cap_map[cid].allow:
                if op_name not in denied_ops:
                    allowed_calls.append(f"{cp}.{op_name}")

    target_cap_set = set(target_caps)
    for ext in prog.externs:
        if ext.cap in target_cap_set and ext.op not in denied_ops:
            if ext.cap in cap_map and ext.op in cap_map[ext.cap].allow:
                allowed_calls.append(ext.name)

    steps_limit = parse_steps_budget(target_budget)
    has_fuel = steps_limit is not None and steps_limit > 0
    for nd in prog.nodes:
        if nd.name == target_label:
            if has_fuel: allowed_calls.append(nd.name)
        elif set(nd.caps).issubset(target_cap_set):
            allowed_calls.append(nd.name)

    pure_alts: List[str] = []
    extra_rules: List[str] = []

    pure_alts.append('int-binop " [" int-atom ", " int-atom "]"')
    extra_rules.append('int-binop     ::= "ADD" | "SUB" | "MUL" | "DIV" | "EQ" | "LT" | "GT" | "STATE_DELTA"')
    pure_alts.append('"CONST " num-lit')
    pure_alts.append('"VAL " int-expr')
    pure_alts.append('"GUARD (" bool-cond ") ELSE RET " ret-err-atom')

    if eff_prof == "@systems":
        pure_alts.append('bv-binop " [" int-atom ", " int-atom "]"')
        pure_alts.append('"BNOT [" int-atom "]"')
        extra_rules.append('bv-binop      ::= "BAND" | "BOR" | "BXOR" | "SHL" | "SHR"')
    elif eff_prof == "@tensor":
        pure_alts.append('fp-binop " [" float-atom ", " float-atom "]"')
        pure_alts.append('"FABS [" float-atom "]"')
        pure_alts.append('"FCLAMP [" float-atom ", " float-atom ", " float-atom "]"')
        extra_rules.append('fp-binop      ::= "FADD" | "FSUB" | "FMUL" | "FDIV"')
    elif eff_prof == "@finance":
        pure_alts.append('dec-binop " [" int-atom ", " int-atom "]"')
        extra_rules.append('dec-binop     ::= "DADD" | "DSUB" | "DMUL" | "DDIV"')

    if prog.profile == "@multitheory":
        pure_alts.append('"BV_TO_INT [" int-atom "]"')
        pure_alts.append('"INT_TO_DEC [" int-atom ", " [0-6] "]"')
        pure_alts.append('"DEC_TO_FLOAT [" int-atom ", " [0-6] "]"')

    if has_fuel:
        pure_alts.append('"LOOP [" loop-init "] WHILE (" bool-cond ") STEP [" loop-init "] YIELD " int-atom')
        extra_rules.append('loop-init     ::= [a-z_][a-z0-9_]* ": " int-expr (", " [a-z_][a-z0-9_]* ": " int-expr)*')

    len_sources = str_all + bytes_all + slice_all + map_all
    if len_sources:
        pure_alts.append('"LEN [" len-atom "]"')
        extra_rules.append(f'len-atom      ::= {_gbnf_alt(len_sources)}')
    if str_all:
        pure_alts.append('"CONCAT [" str-atom ", " str-atom "]"')
        pure_alts.append('"FIND [" str-atom ", " str-atom "]"')
        pure_alts.append('"SLICE [" str-atom ", " int-atom ", " int-atom "]"')
        pure_alts.append('"PARSE_INT [" str-atom "]"')
        pure_alts.append('"BYTES_VIEW [" str-atom "]"')
    if map_all:
        pure_alts.append('"FIND [" map-atom ", " int-atom "]"')
        pure_alts.append('"UPDATE_LINEAR [" map-atom ", " int-atom ", " int-atom "]"')
        extra_rules.append(f'map-atom      ::= {_gbnf_alt(map_all)}')
    if slice_all:
        pure_alts.append('"FOLD [" slice-atom ", " int-atom "]"')
        pure_alts.append('"UPDATE_LINEAR [" slice-atom ", " int-atom ", " int-atom "]"')
        extra_rules.append(f'slice-atom    ::= {_gbnf_alt(slice_all)}')

    if eff_prof == "@async":
        if (parse_tasks_budget(target_budget) or 0) > 0:
            spawnable = [nd.name for nd in prog.nodes if nd.name != target_label and set(nd.caps).issubset(target_cap_set)]
            if spawnable:
                pure_alts.append('"SPAWN" " " spawn-target " [" verified-arg-list? "]"')
                extra_rules.append(f'spawn-target  ::= {_gbnf_alt(sorted(spawnable))}')
            if task_live:
                pure_alts.append('"AWAIT" " [" task-reg "]"')
                extra_rules.append(f'task-reg      ::= {_gbnf_alt(task_live)}')
            else:
                pure_alts.append('"AWAIT" " [" defined-reg "]"' if regs_in_scope else '"AWAIT" " [" num-lit "]"')
        if (parse_queue_budget(target_budget) or 0) > 0:
            pure_alts.append('"CHAN_NEW" " [" num-lit "]"')
            if stream_all:
                pure_alts.append('"SEND" " [" stream-reg ", " verified-int-atom "]"')
                pure_alts.append('"RECV" " [" stream-reg "]"')
                extra_rules.append(f'stream-reg    ::= {_gbnf_alt(stream_all)}')
            else:
                pure_alts.append('"SEND" " [" verified-int-atom ", " verified-int-atom "]"')
                pure_alts.append('"RECV" " [" verified-int-atom "]"')
        if (parse_persist_budget_bytes(target_budget) or 0) >= 8:
            pure_alts.append('"PERSIST_LOAD" " [" int-atom "]"')
            pure_alts.append('"PERSIST_STORE" " [" int-atom ", " verified-int-atom "]"')
            pure_alts.append('"PERSIST_DELTA" " [" int-atom ", " verified-int-atom "]"')

    if prog.infers:
        pure_alts.append('"INFER " infer-target " [" any-arg-list? "]"')
        extra_rules.append(f'infer-target  ::= {_gbnf_alt(sorted(d.name for d in prog.infers))}')
        gate_src = _gbnf_alt(tainted_regs) if tainted_regs else ("defined-reg" if regs_in_scope else "num-lit")
        pure_alts.append('"GATE " gate-src " REQUIRE (" gate-cond ") ELSE RET " ret-err-atom')
        extra_rules.append(f'gate-src      ::= {gate_src}')
        extra_rules.append('gate-cond     ::= ("Conf>=0." [0-9]+ (" AND " bool-cond)?) | bool-cond')

    if prog.holes:
        pure_alts.append('"HOLE " hole-target " [" verified-arg-list? "]"')
        extra_rules.append(f'hole-target   ::= {_gbnf_alt(sorted(h.name for h in prog.holes))}')

    int_atom_parts = ([_gbnf_alt(int_all)] if int_all else []) + ["num-lit"]
    ver_int_parts = ([_gbnf_alt(int_ver)] if int_ver else []) + ["num-lit"]
    flt_atom_parts = ([_gbnf_alt(flt_all)] if flt_all else []) + ["float-lit"]
    str_atom_parts = ([_gbnf_alt(str_all)] if str_all else []) + ['str-lit']
    ver_any_parts = ([_gbnf_alt(ver_any)] if ver_any else []) + ["num-lit"]
    any_atom_parts = ([_gbnf_alt(list(sym_types.keys()))] if sym_types else []) + ["num-lit"]

    value_atoms: List[str] = []
    if regs_in_scope: value_atoms.append("defined-reg")
    if scalar_params: value_atoms.append("in-param")
    value_atoms.append("num-lit")

    lines = [
        f"# AXIOM-0 Strictly Operand-Typed & Taint-Aware Scoped GBNF v1.3.0 (Profile: {eff_prof} | Target: {target_label})",
        f"# Granted CAPS: {target_caps} | Allowed CALLs: {allowed_calls} | Fuel Steps: {steps_limit}",
        f"# Defined Regs: {regs_in_scope} | Next SSA Reg: {next_reg} | Tainted Regs: {tainted_regs}",
        "",
        "root              ::= instr-line | ret-line",
        'reg-def           ::= "' + next_reg + '" | "%" [a-z] [a-z0-9_]*',
        'instr-line        ::= "    " reg-def " = " instr-rhs nl',
        'ret-line          ::= "    RET " value-atom nl',
        "",
    ]

    if allowed_calls:
        lines.append("instr-rhs         ::= pure-instr | call-instr")
        lines.append("# Epistemic Taint Lock: CALL accepts ONLY verified (non-tainted) operands!")
        lines.append('call-instr        ::= "CALL " allowed-call " [" verified-arg-list? "]"')
        lines.append(f"allowed-call      ::= {_gbnf_alt(sorted(set(allowed_calls)))}")
    else:
        lines.append("# Pure scope (CAPS: [] and no callable sub-nodes): CALL opcode is statically disabled!")
        lines.append("instr-rhs     ::= pure-instr")

    lines.extend([
        f"pure-instr        ::= {' | '.join(pure_alts)}",
        f"value-atom        ::= {' | '.join(value_atoms)}",
        f"int-atom          ::= {' | '.join(int_atom_parts)}",
        f"verified-int-atom ::= {' | '.join(ver_int_parts)}",
        f"float-atom        ::= {' | '.join(flt_atom_parts)}",
        f"str-atom          ::= {' | '.join(str_atom_parts)}",
        f"verified-atom     ::= {' | '.join(ver_any_parts)}",
        f"any-atom          ::= {' | '.join(any_atom_parts)}",
        'verified-arg-list ::= verified-atom (", " verified-atom)*',
        'any-arg-list      ::= any-atom (", " any-atom)*',
        'int-expr          ::= int-atom ((" + " | " - " | " * ") int-atom)* | ("max(" | "min(") int-atom ", " int-atom ")"',
        'rel-op            ::= " == " | " != " | " <= " | " >= " | " < " | " > "',
        'bool-atom         ::= int-atom rel-op int-atom',
        'bool-cond         ::= bool-atom ((" AND " | " OR ") bool-atom)*',
        'ret-err-atom      ::= "Rejected(" num-lit ")" | "Err." [A-Za-z_][A-Za-z0-9_]* | "Rejected." [A-Za-z_][A-Za-z0-9_]* | num-lit',
    ])
    lines.extend(extra_rules)

    if regs_in_scope:
        lines.append(f"defined-reg   ::= {_gbnf_alt(regs_in_scope)}")
    if scalar_params:
        lines.append(f"in-param          ::= {_gbnf_alt(scalar_params)}")

    if eff_prof in ("@tensor", "@finance"):
        lines.append('num-lit           ::= "-"? [0-9]+ ("." [0-9]+)?')
    elif eff_prof == "@systems":
        lines.append('num-lit           ::= "0x" [0-9a-fA-F]+ | [0-9]+')
    else:
        lines.append('num-lit           ::= "-"? [0-9]+')

    lines.extend([
        'float-lit         ::= "-"? [0-9]+ "." [0-9]+',
        'str-lit           ::= "\\"" [^"\\\\\\n]* "\\""',
        'nl                ::= "\\n"',
        "",
    ])
    return "\n".join(lines)


_KNOWN_OPS = {
    "ADD", "SUB", "MUL", "DIV", "EQ", "LT", "GT", "STATE_DELTA", "CONST", "VAL",
    "GUARD", "LOOP", "CALL", "HOLE", "INFER", "GATE", "CONSTRUCT", "PROJECT",
    "MATCH", "MAP", "PAR_MAP", "FILTER", "FOLD", "LEN", "SLICE", "CONCAT",
    "FIND", "PARSE_INT", "BYTES_VIEW", "BV_TO_INT", "INT_TO_DEC", "DEC_TO_FLOAT",
    "SPAWN", "AWAIT", "CHAN_NEW", "SEND", "RECV", "PERSIST_LOAD",
    "PERSIST_STORE", "PERSIST_DELTA", "UPDATE_LINEAR", "BAND", "BOR", "BXOR",
    "BNOT", "SHL", "SHR", "FADD", "FSUB", "FMUL", "FDIV", "FABS", "FCLAMP",
    "DADD", "DSUB", "DMUL", "DDIV",
}

def _delegate_to_analyzer(prog, target_obj, prefix_body, candidate_ins, ret_expr, policy):
    """Phase 20 r3: GBNF validation delegates to static_analyzer.

    Builds baseline (prefix) and candidate (prefix + line) programs and
    rejects iff the candidate introduces new analyzer errors. Partial-
    program artifacts a later line can fix (orphan task, RET-under-PC,
    tainted RET placeholder) are not attributed to the candidate line.
    """
    def build(body, ret):
        p2 = copy.deepcopy(prog)
        if isinstance(target_obj, HoleDecl):
            fill_map = {fl.hole_name: fl for fl in p2.fills}
            hole = next(h for h in p2.holes if h.name == target_obj.name)
            synth = synthesize_filled_hole_node(hole, fill_map[hole.name]) if hole.name in fill_map else NodeDecl(
                name=hole.name, inputs=list(hole.inputs), out_type=hole.out_type, caps=list(hole.caps),
                budget=dict(hole.budget), proof_tier=hole.proof_tier, spec=hole.spec, body=[], ret_expr="0")
            synth.body = list(body); synth.ret_expr = ret
            p2.nodes = [n for n in p2.nodes if n.name != synth.name] + [synth]
            p2.holes = [h for h in p2.holes if h.name != hole.name]
            p2.fills = [fl for fl in p2.fills if fl.hole_name != hole.name]
        else:
            for n in p2.nodes:
                if n.name == target_obj.name:
                    n.body = list(body); n.ret_expr = ret
        return p2
    def filtered(errs):
        out = []
        for e in errs:
            if "Orphan task" in e or "RET reached under tainted program counter" in e:
                continue
            if "returned through RET but OUT" in e or "returned through scalar OUT" in e:
                continue
            out.append(e)
        return Counter(out)
    base = filtered(analyze_program_static(build(prefix_body, "0"), policy=policy))
    cand = filtered(analyze_program_static(
        build(list(prefix_body) + ([candidate_ins] if candidate_ins else []), ret_expr), policy=policy))
    new_errs = list((cand - base).elements())
    return new_errs


def validate_line_against_scoped_gbnf(
    prog: ProgramAST,
    candidate_line: str,
    target_name: Optional[str] = None,
    defined_regs: Optional[List[str]] = None,
    policy=None,
) -> Tuple[bool, str]:
    """Fail-closed scoped validation delegating to the static analyzer.

    Unknown opcodes and authority-bearing programs without an operator
    policy are rejected; there is no default-True path (Phase 20 r3).
    """
    target_obj = None
    if target_name:
        target_obj = next((h for h in prog.holes if h.name == target_name), None) or next((n for n in prog.nodes if n.name == target_name), None)
    elif prog.holes:
        target_obj = prog.holes[0]
    elif prog.nodes:
        target_obj = prog.nodes[0]
    if target_obj is None:
        return False, "No target capsule in scope (fail-closed)"
    if policy is None and program_requires_policy(prog):
        return False, "Architect policy required for @cap/GATE program (fail-closed; GBNF authority comes from the operator, not the candidate)"

    sym_types, sym_tainted, _, regs_in_scope = infer_scope_types_and_taint(prog, target_obj, defined_regs)
    next_reg = f"%{len(regs_in_scope)}"
    eff_prof = effective_domain(target_obj, prog.profile) if target_obj else prog.profile
    body = list(target_obj.body) if isinstance(target_obj, NodeDecl) else []
    prefix = [ins for ins in body if defined_regs is None or ins.reg in defined_regs]

    s = candidate_line.strip()
    if s.startswith("RET "):
        rv = s[4:].strip()
        if rv not in sym_types and not re.fullmatch(r"-?[0-9]+", rv) and not rv.startswith(("Rejected", "Escalated", "Ok", "Err")):
            return False, f"RET operand '{rv}' not in scope"
        new_errs = _delegate_to_analyzer(prog, target_obj, prefix, None, rv, policy)
        # For a RET candidate, RET-attributed errors DO count.
        p2 = copy.deepcopy(prog)
        for n in p2.nodes:
            if n.name == target_obj.name:
                n.body = list(prefix); n.ret_expr = rv
        ret_errs = [e for e in analyze_program_static(p2, policy=policy)
                    if "ABSTENTION_CHECK" in e or "returned through" in e]
        if new_errs or ret_errs:
            return False, (new_errs + ret_errs)[0].splitlines()[-1]
        return True, "OK"

    m = re.fullmatch(r"(%(?:[a-z][a-z0-9_]{0,31}|[0-9]{1,4}))\s*=\s*([A-Z_]+)(?:\s+(.*))?", s)
    if not m:
        return False, f"Malformed SSA line syntax: '{s}'"
    reg, op, args = m.group(1), m.group(2), (m.group(3) or "").strip()
    if op not in _KNOWN_OPS:
        return False, f"Unknown opcode '{op}' rejected (fail-closed)"
    if reg in regs_in_scope:
        return False, f"SSA violation: register '{reg}' already defined"
    if reg[1:].isdigit() and reg != next_reg:
        return False, f"Expected next positional SSA register '{next_reg}', got '{reg}'"

    def is_int_lit(x: str) -> bool:
        return bool(re.fullmatch(r"(-?[0-9]+|0x[0-9a-fA-F]+|-?[0-9]+\.[0-9]+)", x))
    def is_str_lit(x: str) -> bool:
        return len(x) >= 2 and x[0] == '"' and x[-1] == '"'
    def is_int_atom(x: str) -> bool:
        return sym_types.get(x) == "int" or is_int_lit(x)
    def is_float_atom(x: str) -> bool:
        return sym_types.get(x) == "float" or bool(re.fullmatch(r"-?[0-9]+\.[0-9]+", x))
    def is_str_atom(x: str) -> bool:
        return sym_types.get(x) == "str" or is_str_lit(x)

    if op in ("ADD", "SUB", "MUL", "DIV", "EQ", "LT", "GT", "STATE_DELTA", "BAND", "BOR", "BXOR", "SHL", "SHR", "DADD", "DSUB", "DMUL", "DDIV"):
        if op in ("BAND", "BOR", "BXOR", "SHL", "SHR") and eff_prof != "@systems":
            return False, f"Opcode '{op}' forbidden outside @systems domain"
        if op in ("DADD", "DSUB", "DMUL", "DDIV") and eff_prof != "@finance":
            return False, f"Opcode '{op}' forbidden outside @finance domain"
        if not (args.startswith("[") and args.endswith("]")):
            return False, f"Binary opcode '{op}' requires bracketed operands [a, b]"
        ps = [x.strip() for x in args[1:-1].split(",") if x.strip()]
        if len(ps) != 2:
            return False, f"Arity mismatch for '{op}': expected 2 operands, got {len(ps)}"
        for p_ in ps:
            if not is_int_atom(p_):
                return False, f"Type mismatch for '{op}': operand '{p_}' has type '{sym_types.get(p_, 'UNKNOWN')}', expected int"
    elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
        if eff_prof != "@tensor":
            return False, f"Opcode '{op}' forbidden outside @tensor domain"
        ps = [x.strip() for x in args.strip("[]").split(",") if x.strip()]
        if len(ps) != 2 or not all(is_float_atom(p_) for p_ in ps):
            return False, f"Type/arity mismatch for '{op}': expected 2 float operands"
    elif op == "CONCAT":
        ps = [x.strip() for x in args.strip("[]").split(",") if x.strip()]
        if len(ps) != 2 or not all(is_str_atom(p_) for p_ in ps):
            return False, f"Type/arity mismatch for CONCAT: expected 2 Str operands, got {ps}"
    elif op == "SEND":
        ps = [x.strip() for x in args.strip("[]").split(",") if x.strip()]
        if len(ps) != 2:
            return False, "Arity mismatch for SEND: expected 2 operands"
        if sym_types.get(ps[0]) != "stream":
            return False, f"Type mismatch for SEND: operand 0 '{ps[0]}' is '{sym_types.get(ps[0], 'UNKNOWN')}', expected Stream"
    elif op == "CALL":
        m_c = re.fullmatch(r"([#A-Za-z_][A-Za-z0-9_.]*)\s*\[(.*)\]", args)
        if not m_c:
            return False, f"Malformed CALL syntax: '{args}'"
        tgt, raw_a = m_c.group(1), m_c.group(2).strip()
        gbnf_txt = generate_scoped_gbnf(prog, target_name=target_name, defined_regs=defined_regs, policy=policy)
        if f'"{tgt}"' not in gbnf_txt:
            return False, f"Capability/Scope violation: CALL target '{tgt}' is excluded from scoped GBNF"
        for ca in [x.strip() for x in raw_a.split(",") if x.strip()]:
            if sym_tainted.get(ca, False):
                return False, f"Epistemic Taint violation in GBNF mask: tainted register '{ca}' forbidden in CALL '{tgt}' before GATE"
            if ca not in sym_types and not is_int_lit(ca):
                return False, f"Out-of-scope operand '{ca}' in CALL"
    elif op == "GATE":
        src_r = args.split()[0] if args.split() else ""
        if src_r not in sym_types:
            return False, f"GATE source '{src_r}' not in scope"

    # Structural verdict: the analyzer decides (taint/conf/union/PC/caps).
    new_errs = _delegate_to_analyzer(prog, target_obj, prefix, Instruction(reg=reg, op=op, args=args), "0", policy)
    if new_errs:
        return False, new_errs[0].splitlines()[-1]
    return True, "OK"
