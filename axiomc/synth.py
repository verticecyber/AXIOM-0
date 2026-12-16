"""
Symbolic CEGIS Constant Synthesis (?c_<name>), Causal SSA Fault-Slicing & Auto-Regression Pinning
for AXIOM-0 v1.2.0 (Phase 14 — AX-SYNTH, ADR-001.4).
"""
import ast
import copy
from dataclasses import dataclass
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import sympy as sp
import z3

from .tiers import VerdictStatus, _derived_formal_status
from .ast_nodes import Instruction, NodeDecl, ProgramAST
from .ir import compute_node_merkle_hash, emit_l1
from .lexer_parser import parse_l1
from .safe_expr import SafeExprError, safe_sym_parse

RE_QCONST = re.compile(r"\?c_[A-Za-z0-9_]+")
RE_REG = re.compile(r"%[A-Za-z0-9_]+")


def find_const_holes(node: NodeDecl) -> List[str]:
    """Returns ordered unique symbolic constant holes (?c_<name>) in a capsule."""
    seen: List[str] = []
    for ins in node.body:
        for m in RE_QCONST.findall(ins.args):
            if m not in seen:
                seen.append(m)
    for m in RE_QCONST.findall(node.ret_expr):
        if m not in seen:
            seen.append(m)
    return seen


def compute_fault_slice(node: NodeDecl, seed_expr: Optional[str] = None) -> List[str]:
    """Computes the minimal backward SSA dependency slice (Unsat-Core causal chain) for !AXIOM-DELTA v0.2."""
    by_reg: Dict[str, Instruction] = {ins.reg: ins for ins in node.body}
    seed = seed_expr if seed_expr is not None else node.ret_expr
    work: List[str] = list(RE_REG.findall(seed))
    visited: Set[str] = set()
    while work:
        r = work.pop()
        if r in visited or r not in by_reg:
            continue
        visited.add(r)
        ins = by_reg[r]
        for dep in RE_REG.findall(ins.args):
            if dep not in visited:
                work.append(dep)
    out: List[str] = []
    for ins in node.body:
        if ins.reg in visited or (ins.op == "GUARD" and (not visited or any(d in visited for d in RE_REG.findall(ins.args)))):
            out.append(f"{ins.reg} = {ins.op} {ins.args}".strip())
    return out


def auto_pin_witness_test(node: NodeDecl, witness: Dict[str, Any], actual_val: Any = None) -> str:
    """Converts a counterexample WITNESS into a permanent regression TEST: vector suggestion."""
    in_vals = []
    for pname, ptype in node.inputs:
        if "@cap" in ptype or "Str" in ptype:
            continue
        in_vals.append(str(witness.get(pname, 0)))
    hint = f" /* observed failing OUT={actual_val}; replace with expected */" if actual_val is not None else ""
    return f"TEST: [{', '.join(in_vals)}] => <EXPECTED_OUT>{hint}"


def _substitute_qconsts_node(node: NodeDecl, bindings: Dict[str, int]) -> NodeDecl:
    cloned = copy.deepcopy(node)
    ordered = sorted(bindings.keys(), key=len, reverse=True)
    def sub_s(s: str) -> str:
        out = s
        for k in ordered:
            out = re.sub(rf"{re.escape(k)}(?![A-Za-z0-9_])", str(int(bindings[k])), out)
        return out
    for ins in cloned.body:
        ins.args = sub_s(ins.args)
    cloned.ret_expr = sub_s(cloned.ret_expr)
    return cloned


@dataclass
class SynthResult:
    status: str  # VerdictStatus.SYNTHESIZED_PROVED | VerdictStatus.UNSAT_NO_SOLUTION
    node_name: str
    bindings: Dict[str, int]
    cegis_rounds: int
    elapsed_ms: float
    synthesized_program: Optional[ProgramAST] = None
    synthesized_l1: str = ""
    merkle_hash: str = ""
    receipt_text: str = ""
    error_detail: Optional[str] = None


def _build_symbolic_output_with_holes(node: NodeDecl, holes: List[str]) -> Tuple[sp.Expr, Dict[str, sp.Symbol], List[sp.Symbol]]:
    hole_syms = {h: sp.Symbol("__Q_" + h[1:], integer=True) for h in holes}
    in_syms = {p: sp.Symbol(p, integer=True) for p, t in node.inputs if "@cap" not in t and "Str" not in t}
    env: Dict[str, sp.Expr] = dict(in_syms)

    def parse_e(s: str) -> sp.Expr:
        return safe_sym_parse(s.strip(), {**env, **hole_syms}, allow_uint64=False, allow_qconst=True)

    for ins in node.body:
        op, args = ins.op, ins.args.strip()
        if op in ("CONST", "VAL"):
            env[ins.reg] = parse_e(args)
        elif op in ("ADD", "SUB", "MUL"):
            ps = [x.strip() for x in args.strip("[]").split(",")]
            a, b = parse_e(ps[0]), parse_e(ps[1])
            env[ins.reg] = (a + b) if op == "ADD" else ((a - b) if op == "SUB" else (a * b))
        elif op == "DIV":
            ps = [x.strip() for x in args.strip("[]").split(",")]
            a, b = parse_e(ps[0]), parse_e(ps[1])
            env[ins.reg] = (a / b) if (b.is_Integer and int(b) != 0) else a
        elif op == "GUARD":
            env[ins.reg] = sp.Integer(1)
    m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", node.ret_expr.strip())
    ret_e = parse_e(m_ret.group(1) if m_ret else node.ret_expr)
    return sp.expand(ret_e), hole_syms, list(in_syms.values())


def _sympy_to_z3_int(expr: sp.Expr, zvars: Dict[str, z3.ArithRef]) -> z3.ArithRef:
    if expr.is_Integer: return z3.IntVal(int(expr))
    if expr.is_Symbol:
        if expr.name not in zvars: zvars[expr.name] = z3.Int(expr.name)
        return zvars[expr.name]
    if expr.is_Add:
        acc = _sympy_to_z3_int(expr.args[0], zvars)
        for a in expr.args[1:]: acc = acc + _sympy_to_z3_int(a, zvars)
        return acc
    if expr.is_Mul:
        acc = _sympy_to_z3_int(expr.args[0], zvars)
        for a in expr.args[1:]: acc = acc * _sympy_to_z3_int(a, zvars)
        return acc
    raise ValueError(f"Unsupported CEGIS term: {expr}")


def _solve_holes_z3(holes: List[str], hole_syms: Dict[str, sp.Symbol], eq_and_ineq: List[Tuple[sp.Expr, str, sp.Expr]]) -> Optional[Dict[str, int]]:
    opt = z3.Solver(); opt.set("timeout", 2000)
    zvars: Dict[str, z3.ArithRef] = {hole_syms[h].name: z3.Int(hole_syms[h].name) for h in holes}
    for zv in zvars.values(): opt.add(zv >= -(1 << 63), zv <= (1 << 63) - 1)
    for lhs, op, rhs in eq_and_ineq:
        try: lz, rz = _sympy_to_z3_int(sp.expand(lhs), zvars), _sympy_to_z3_int(sp.expand(rhs), zvars)
        except Exception: return None
        if op == "==": opt.add(lz == rz)
        elif op == "!=": opt.add(lz != rz)
        elif op == "<=": opt.add(lz <= rz)
        elif op == "<": opt.add(lz < rz)
        elif op == ">=": opt.add(lz >= rz)
        elif op == ">": opt.add(lz > rz)
        else: return None
    if not eq_and_ineq: return {h: 0 for h in holes}
    if opt.check() == z3.sat:
        m = opt.model()
        return {h: int(m.eval(zvars[hole_syms[h].name], model_completion=True).as_long()) for h in holes}
    return None


def synthesize_program_cegis(src_or_ast, node_name: Optional[str] = None, max_rounds: int = 12, policy=None) -> SynthResult:
    """
    Runs Counterexample-Guided Inductive Synthesis (CEGIS) to solve ?c_<name> constant holes:
      EXISTS ?c FORALL inputs: PRE(inputs) => POST(inputs, body(?c)) AND all TEST vectors.
    """
    from .smt_verifier import _parse_ineq, _split_top_level, verify_node_smt

    t0 = time.perf_counter()
    prog = parse_l1(src_or_ast) if isinstance(src_or_ast, str) else copy.deepcopy(src_or_ast)
    from .static_analyzer import analyze_program_static as _analyze
    _st = _analyze(prog, policy=policy)
    if _st:
        _nm = node_name or (prog.nodes[0].name if prog.nodes else "?")
        return SynthResult("REJECTED_STATIC", _nm, {}, 0, (time.perf_counter() - t0) * 1000.0,
                           None, "", "", "!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS: REJECTED_STATIC",
                           "\n".join(_st))
    tn_idx = 0 if node_name is None else next(i for i, n in enumerate(prog.nodes) if n.name == node_name)
    node = prog.nodes[tn_idx]
    holes = find_const_holes(node)
    if not holes:
        h = compute_node_merkle_hash(node)
        dt = (time.perf_counter() - t0) * 1000.0
        # Phase 26: ALREADY_CONCRETE with only static analysis behind it is
        # NOT a proof. SYNTHESIZED_PROVED requires the SMT verdict PROVED.
        _sr_nc = verify_node_smt(node, profile=prog.profile)
        if _sr_nc.status == VerdictStatus.PROVED:
            rec_nc = f"!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS: ALREADY_CONCRETE\nTARGET: @node {node.name} ({h})"
            return SynthResult(_derived_formal_status(VerdictStatus.SYNTHESIZED_PROVED, _sr_nc.evidence, expected_kind="node", expected_subject=_sr_nc.node_hash), node.name, {}, 0, dt, prog, emit_l1(prog), h, rec_nc)
        rec_nc = f"!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS: SYNTHESIZED_STATIC_ONLY\nTARGET: @node {node.name} ({h})\nNOTE: static analysis passed; no SMT proof obtained (verdict {_sr_nc.status})"
        return SynthResult(VerdictStatus.SYNTHESIZED_STATIC_ONLY, node.name, {}, 0, dt, prog, emit_l1(prog), h, rec_nc,
                           f"Static-only synthesis: SMT verdict {_sr_nc.status} (not a proof)")

    ret_expr, hole_syms, _ = _build_symbolic_output_with_holes(node, holes)
    in_names = [p for p, t in node.inputs if "@cap" not in t and "Str" not in t]
    type_map = {t.name: t for t in prog.types}
    hole_map = {h.name: h for h in prog.holes}
    node_map = {n.name: n for n in prog.nodes}
    fill_map = {fl.hole_name: fl for fl in prog.fills}

    constraints: List[Tuple[sp.Expr, str, sp.Expr]] = []
    for tv in node.spec.tests:
        sub_m = {sp.Symbol(in_names[i], integer=True): sp.Integer(int(tv.inputs[i])) for i in range(min(len(in_names), len(tv.inputs)))}
        out_at_tv = sp.expand(ret_expr.subs(sub_m))
        constraints.append((out_at_tv, "==", sp.Integer(int(tv.expected))))

    def _add_post_constraints_at_point(pt: Dict[str, int]) -> None:
        sub_m = {sp.Symbol(k, integer=True): sp.Integer(int(v)) for k, v in pt.items()}
        out_pt = sp.expand(ret_expr.subs(sub_m))
        for raw_p in node.spec.post:
            prop = raw_p.split("=>", 1)[1].strip() if "=>" in raw_p else raw_p.strip()
            for atom in _split_top_level(prop, "AND"):
                pi = _parse_ineq(atom)
                if not pi:
                    continue
                lhs_s, op_s, rhs_s = pi
                locs = {**{k: sp.Integer(int(v)) for k, v in pt.items()}, "OUT": out_pt, "v": out_pt}
                try:
                    constraints.append((sp.expand(safe_sym_parse(lhs_s, locs)), op_s, sp.expand(safe_sym_parse(rhs_s, locs))))
                except (SafeExprError, ValueError):
                    pass

    if not node.spec.tests and in_names:
        _add_post_constraints_at_point({k: 0 for k in in_names})

    for rnd in range(1, max_rounds + 1):
        cand = _solve_holes_z3(holes, hole_syms, constraints)
        if cand is None:
            dt = (time.perf_counter() - t0) * 1000.0
            rec_u = f"!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS: UNSAT_NO_SOLUTION\nTARGET: @node {node.name}\nROUNDS: {rnd}\nELAPSED_MS: {dt:.3f}"
            return SynthResult(VerdictStatus.UNSAT_NO_SOLUTION, node.name, {}, rnd, dt, None, "", "", rec_u, "No integer assignment for ?c_* holes satisfies SPEC + TEST vectors")
        cand_node = _substitute_qconsts_node(node, cand)
        smt_res = verify_node_smt(cand_node, holes_by_name=hole_map, types_by_name=type_map, nodes_by_name=node_map, fills_by_name=fill_map, profile=prog.profile)
        if smt_res.status == VerdictStatus.PROVED:
            out_prog = copy.deepcopy(prog)
            out_prog.nodes[tn_idx] = cand_node
            mh = compute_node_merkle_hash(cand_node)
            dt = (time.perf_counter() - t0) * 1000.0
            bind_s = ", ".join(f"{k}={v}" for k, v in cand.items())
            _synth_status = _derived_formal_status(VerdictStatus.SYNTHESIZED_PROVED, smt_res.evidence, expected_kind="node", expected_subject=smt_res.node_hash)
            rec = (
                f"!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS:     {_synth_status} ✓\n"
                f"TARGET:     @node {node.name} ({mh})\n"
                f"BINDINGS:   [{bind_s}]\n"
                f"CEGIS_LOOP: {rnd} round(s), {dt:.3f} ms\n"
                f"ENGINE:     {smt_res.engine}"
            )
            return SynthResult(_synth_status, node.name, cand, rnd, dt, out_prog, emit_l1(out_prog), mh, rec)
        m_w = re.search(r"WITNESS:\s*(\{[^}]+\})", smt_res.delta_report or "")
        if m_w:
            try:
                w_dict = ast.literal_eval(m_w.group(1))
                if isinstance(w_dict, dict):
                    _add_post_constraints_at_point({str(k): int(v) for k, v in w_dict.items()})
                    continue
            except Exception:
                pass
        break

    dt = (time.perf_counter() - t0) * 1000.0
    rec_f = f"!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS: UNSAT_NO_SOLUTION\nTARGET: @node {node.name}"
    return SynthResult(VerdictStatus.UNSAT_NO_SOLUTION, node.name, {}, max_rounds, dt, None, "", "", rec_f, "CEGIS did not converge within max_rounds")
