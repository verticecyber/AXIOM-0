"""
AXIOM-0 Phase 19 (`AX-SOUND-SMT`) Multi-Theory Formal Verification Engines.
Zero HiGHS / float-MILP fallbacks (`P1-01`, `P2-02`).
"""
import ast
from dataclasses import dataclass
from decimal import Decimal as PyDecimal, ROUND_DOWN
import math, re, time
from typing import Any, Dict, List, Optional, Tuple
import z3
from .tiers import VerdictStatus, _mint_evidence, _formal_verdict
from .ast_nodes import (
    NodeDecl, TypeDecl, is_decimal_type, is_systems_type, is_tensor_type,
    parse_decimal_scale, parse_loop_args, parse_steps_budget, systems_bitwidth,
)
from .ir import compute_node_merkle_hash
from .safe_expr import parse_safe_python_ast

Z3_OBLIGATION_TIMEOUT_MS = 5000
Z3_CAPSULE_TIMEOUT_MS = 5000

def decimal_literal_to_scaled_int(lit_str: str, scale: int) -> int:
    return int((PyDecimal(lit_str.strip()) * (PyDecimal(10) ** scale)).to_integral_value(rounding=ROUND_DOWN))
def get_node_decimal_scale(node: NodeDecl) -> int:
    for _, pt in node.inputs:
        sc = parse_decimal_scale(pt.split("<Origin:", 1)[0].strip())
        if sc is not None: return sc
    sc = parse_decimal_scale(node.out_type.split("<Origin:", 1)[0].strip())
    return sc if sc is not None else 4
def rewrite_decimal_literals_to_scaled_ints(expr: str, scale: int) -> str:
    return re.sub(r"(?<![A-Za-z0-9_])([0-9]+\.[0-9]+)(?![A-Za-z0-9_])", lambda m: str(decimal_literal_to_scaled_int(m.group(0), scale)), expr)
def _uext_to(bv: z3.BitVecRef, target_w: int) -> z3.BitVecRef:
    w = bv.size()
    return bv if w == target_w else (z3.ZeroExt(target_w - w, bv) if w < target_w else z3.Extract(target_w - 1, 0, bv))
def _z3_eval_unsigned_bv_expr(expr_str: str, env: Dict[str, z3.BitVecRef], default_w: int) -> z3.BitVecRef:
    tree = parse_safe_python_ast(expr_str, allow_qconst=False, context="@systems QF_BV expression")
    emap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
    def ev(nd: ast.AST, w_hint: int) -> z3.BitVecRef:
        if isinstance(nd, ast.Constant) and isinstance(nd.value, int) and not isinstance(nd.value, bool):
            if nd.value < 0 or nd.value >= (1 << 64): raise ValueError(f"Unsigned BV literal {nd.value} out of range")
            return z3.BitVecVal(nd.value & ((1 << w_hint) - 1), w_hint)
        if isinstance(nd, ast.Name):
            if nd.id not in emap: raise ValueError(f"Unknown BV symbol '{nd.id}'")
            return emap[nd.id]
        if isinstance(nd, ast.UnaryOp):
            inner = ev(nd.operand, w_hint)
            if isinstance(nd.op, ast.Invert): return ~inner
            if isinstance(nd.op, ast.UAdd): return inner
            raise ValueError(f"Unsupported unary op {type(nd.op).__name__}")
        if isinstance(nd, ast.BinOp):
            l = ev(nd.left, w_hint); r = ev(nd.right, l.size()); w = max(l.size(), r.size()); la, ra = _uext_to(l, w), _uext_to(r, w)
            if isinstance(nd.op, ast.Add): return la + ra
            if isinstance(nd.op, ast.Sub): return la - ra
            if isinstance(nd.op, ast.Mult): return la * ra
            if isinstance(nd.op, ast.BitAnd): return la & ra
            if isinstance(nd.op, ast.BitOr): return la | ra
            if isinstance(nd.op, ast.BitXor): return la ^ ra
            if isinstance(nd.op, ast.LShift): return la << ra
            if isinstance(nd.op, ast.RShift): return z3.LShR(la, ra)
        raise ValueError(f"Unsupported BV expression AST '{type(nd).__name__}'")
    return ev(tree, default_w)
def _z3_eval_unsigned_bv_bool(expr_str: str, env: Dict[str, z3.BitVecRef], default_w: int) -> z3.BoolRef:
    tree = parse_safe_python_ast(expr_str, allow_qconst=False, context="@systems QF_BV predicate")
    def ev_b(nd: ast.AST) -> z3.BoolRef:
        if isinstance(nd, ast.Constant) and isinstance(nd.value, bool): return z3.BoolVal(nd.value)
        if isinstance(nd, ast.Name) and nd.id in ("True", "False"): return z3.BoolVal(nd.id == "True")
        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not): return z3.Not(ev_b(nd.operand))
        if isinstance(nd, ast.BoolOp):
            vals = [ev_b(v) for v in nd.values]
            return z3.And(*vals) if isinstance(nd.op, ast.And) else z3.Or(*vals)
        if isinstance(nd, ast.Compare):
            conj = []; lv = _z3_eval_unsigned_bv_expr(ast.unparse(nd.left).replace("__AXR_", "%"), env, default_w)
            for op, comp in zip(nd.ops, nd.comparators):
                rv = _z3_eval_unsigned_bv_expr(ast.unparse(comp).replace("__AXR_", "%"), env, lv.size())
                w = max(lv.size(), rv.size()); la, ra = _uext_to(lv, w), _uext_to(rv, w)
                if isinstance(op, ast.Eq): conj.append(la == ra)
                elif isinstance(op, ast.NotEq): conj.append(la != ra)
                elif isinstance(op, ast.Lt): conj.append(z3.ULT(la, ra))
                elif isinstance(op, ast.LtE): conj.append(z3.ULE(la, ra))
                elif isinstance(op, ast.Gt): conj.append(z3.UGT(la, ra))
                elif isinstance(op, ast.GtE): conj.append(z3.UGE(la, ra))
                else: raise ValueError(f"Unsupported comparator {type(op).__name__}")
                lv = rv
            return z3.And(*conj) if len(conj) > 1 else conj[0]
        raise ValueError(f"Non-boolean atom '{type(nd).__name__}'")
    return ev_b(tree)
def export_qfbv_smtlib2(node: NodeDecl, default_w: int, solver: Optional[z3.Solver] = None) -> str:
    hdr = f"; AXIOM-0 Executable Z3 QF_BV Proof Obligation -- {node.name} ({compute_node_merkle_hash(node)})\n(set-logic QF_BV)\n"
    if solver is not None: return hdr + solver.to_smt2()
    lines = [hdr.rstrip()] + [f"(declare-const {pn} (_ BitVec {systems_bitwidth(pt) if is_systems_type(pt) else default_w}))" for pn, pt in node.inputs if "@cap" not in pt and "Bytes" not in pt] + ["(check-sat)"]
    return "\n".join(lines) + "\n"
def verify_systems_qfbv(node: NodeDecl, type_map: Dict[str, TypeDecl], target_kind: str = "@node") -> Tuple[str, int, Optional[str], str]:
    t0 = time.perf_counter(); out_w = systems_bitwidth(node.out_type) if is_systems_type(node.out_type) else 64
    var_widths = {pn: (systems_bitwidth(pt) if is_systems_type(pt) else out_w) for pn, pt in node.inputs if "@cap" not in pt and "Bytes" not in pt}
    default_w = max(list(var_widths.values()) + [out_w]); env: Dict[str, Any] = {pn: z3.BitVec(pn, w) for pn, w in var_widths.items()}
    pre_conds: List[z3.BoolRef] = []; all_pre = list(node.spec.pre)
    for pn, pt in node.inputs:
        bt = pt.split("<", 1)[0].strip()
        if bt in type_map: all_pre.extend(re.sub(r"\bself\b", pn, r) for r in type_map[bt].rules)
    try:
        for pre in all_pre: pre_conds.append(_z3_eval_unsigned_bv_bool(pre, env, default_w))
    except Exception as exc:
        return VerdictStatus.REJECTED, 0, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_QFBV_PRE_PARSE\nVIOLATED: {exc}", export_qfbv_smtlib2(node, default_w), None
    def _check_qfbv(hyps, extra):
        elapsed = int((time.perf_counter() - t0) * 1000.0)
        if elapsed >= Z3_CAPSULE_TIMEOUT_MS: return VerdictStatus.UNKNOWN_TIMEOUT, None, z3.SolverFor("QF_BV")
        s = z3.SolverFor("QF_BV"); s.set("timeout", min(Z3_OBLIGATION_TIMEOUT_MS, max(1, Z3_CAPSULE_TIMEOUT_MS - elapsed)))
        for h in hyps: s.add(h)
        s.add(extra); res = s.check()
        if res == z3.unsat: return "UNSAT", None, s
        if res == z3.sat: m = s.model(); return "SAT", {pn: int(m.eval(env[pn], model_completion=True).as_long()) for pn in var_widths}, s
        return VerdictStatus.UNKNOWN_TIMEOUT, None, s
    obligations = 1; st_pre, _, s_pre = _check_qfbv(pre_conds, z3.BoolVal(True))
    if st_pre == VerdictStatus.UNKNOWN_TIMEOUT: return VerdictStatus.UNKNOWN_TIMEOUT, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT", export_qfbv_smtlib2(node, default_w, s_pre), None
    if st_pre == "UNSAT": return VerdictStatus.REJECTED, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED", export_qfbv_smtlib2(node, default_w, s_pre), None
    path_conds = list(pre_conds); last_solver = s_pre
    try:
        for ins in node.body:
            op, args = ins.op, ins.args.strip()
            if op == "GUARD": path_conds.append(_z3_eval_unsigned_bv_bool(args.split("ELSE", 1)[0].strip(), env, default_w)); env[ins.reg] = z3.BitVecVal(1, default_w)
            elif op in ("CONST", "VAL"): env[ins.reg] = _z3_eval_unsigned_bv_expr(args, env, out_w)
            elif op in ("BAND", "BOR", "BXOR", "ADD", "SUB", "MUL"):
                ps = [p.strip() for p in args.strip("[]").split(",")]
                a_bv = _z3_eval_unsigned_bv_expr(ps[0], env, out_w); b_bv = _z3_eval_unsigned_bv_expr(ps[1], env, a_bv.size())
                w = max(a_bv.size(), b_bv.size()); la, rb = _uext_to(a_bv, w), _uext_to(b_bv, w)
                env[ins.reg] = (la & rb) if op == "BAND" else ((la | rb) if op == "BOR" else ((la ^ rb) if op == "BXOR" else ((la + rb) if op == "ADD" else ((la - rb) if op == "SUB" else (la * rb)))))
            elif op == "DIV":
                ps = [p.strip() for p in args.strip("[]").split(",")]
                a_bv = _z3_eval_unsigned_bv_expr(ps[0], env, out_w); b_bv = _z3_eval_unsigned_bv_expr(ps[1], env, a_bv.size())
                w = max(a_bv.size(), b_bv.size()); la, rb = _uext_to(a_bv, w), _uext_to(b_bv, w); obligations += 1
                st_d, wit_d, last_solver = _check_qfbv(path_conds, rb == z3.BitVecVal(0, w))
                if st_d == VerdictStatus.UNKNOWN_TIMEOUT: return VerdictStatus.UNKNOWN_TIMEOUT, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT", export_qfbv_smtlib2(node, default_w, last_solver), None
                if st_d == "SAT": return VerdictStatus.REJECTED, obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_TOTAL_DIV_CHECK\nWITNESS:  {wit_d}\nSUGGESTED_EDIT_OP: add_guard({node.name}, before={ins.reg}, cond=\"{ps[1]} != 0\", else_ret=\"Rejected(0)\")", export_qfbv_smtlib2(node, default_w, last_solver), None
                env[ins.reg] = z3.UDiv(la, rb)
            elif op == "BNOT": env[ins.reg] = ~_z3_eval_unsigned_bv_expr(args.strip("[]").strip(), env, out_w)
            elif op in ("SHL", "SHR"):
                ps = [p.strip() for p in args.strip("[]").split(",")]
                a_bv = _z3_eval_unsigned_bv_expr(ps[0], env, out_w); bw = a_bv.size(); k_al = _uext_to(_z3_eval_unsigned_bv_expr(ps[1], env, bw), bw); obligations += 1
                st_sh, wit_sh, last_solver = _check_qfbv(path_conds, z3.UGE(k_al, z3.BitVecVal(bw, bw)))
                if st_sh == VerdictStatus.UNKNOWN_TIMEOUT: return VerdictStatus.UNKNOWN_TIMEOUT, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT", export_qfbv_smtlib2(node, default_w, last_solver), None
                if st_sh == "SAT": return VerdictStatus.REJECTED, obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_QFBV_SHIFT_CHECK\nWITNESS:  {wit_sh}", export_qfbv_smtlib2(node, default_w, last_solver), None
                env[ins.reg] = (a_bv << k_al) if op == "SHL" else z3.LShR(a_bv, k_al)
            elif op in ("EQ", "LT", "GT"):
                ps = [p.strip() for p in args.strip("[]").split(",")]
                a_bv = _z3_eval_unsigned_bv_expr(ps[0], env, out_w); b_bv = _z3_eval_unsigned_bv_expr(ps[1], env, a_bv.size())
                w = max(a_bv.size(), b_bv.size()); la, rb = _uext_to(a_bv, w), _uext_to(b_bv, w)
                env[ins.reg] = z3.If((la == rb) if op == "EQ" else (z3.ULT(la, rb) if op == "LT" else z3.UGT(la, rb)), z3.BitVecVal(1, out_w), z3.BitVecVal(0, out_w))
            elif op == "CONSTRUCT" and args.startswith("Bytes["):
                elems = [e.strip() for e in args[args.find("[") + 1 : args.rfind("]")].split(",") if e.strip()]
                env[f"__bytes_{ins.reg}"] = [_z3_eval_unsigned_bv_expr(el, env, 8) for el in elems]; env[ins.reg] = z3.BitVecVal(len(elems), default_w)
            elif op == "PROJECT":
                ps = [p.strip() for p in args.strip("[]").split(",")]; blist = env.get(f"__bytes_{ps[0]}")
                if isinstance(blist, list) and ps[1].isdigit() and int(ps[1]) < len(blist): env[ins.reg] = blist[int(ps[1])]
                else: raise ValueError(f"Unbounded Bytes PROJECT '{args}'")
            else: raise ValueError(f"Unsupported opcode '{op}' in @systems QF_BV")
    except Exception as exc:
        return VerdictStatus.REJECTED, obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_QFBV_FAIL_CLOSED\nVIOLATED: {exc}", export_qfbv_smtlib2(node, default_w, last_solver), None
    rk = node.ret_expr.strip(); m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk)
    # Post-cycle audit AX-A-002: at least one feasible normal exit is
    # required before PROVED (single-path executor: PRE + GUARD conds).
    if rk.startswith(("Err(", "Rejected(", "Escalated(")):
        return VerdictStatus.REJECTED, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PATH_REJECTED (Z3-QF_BV)\nVIOLATED: RET is Err/Rejected/Escalated - no normal exit exists", export_qfbv_smtlib2(node, default_w, last_solver), None
    obligations += 1
    st_f, _wit_f, last_solver = _check_qfbv(path_conds, z3.BoolVal(True))
    if st_f == VerdictStatus.UNKNOWN_TIMEOUT: return VerdictStatus.UNKNOWN_TIMEOUT, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT", export_qfbv_smtlib2(node, default_w, last_solver), None
    if st_f == "UNSAT": return VerdictStatus.REJECTED, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PATH_REJECTED (Z3-QF_BV)\nVIOLATED: PRE/GUARD path conditions are unsatisfiable - no feasible normal exit", export_qfbv_smtlib2(node, default_w, last_solver), None
    ret_bv = _uext_to(_z3_eval_unsigned_bv_expr(m_ret.group(1).strip() if m_ret else rk, env, out_w), out_w)
    all_posts = [("POST", i, p) for i, p in enumerate(node.spec.post)] + [("INV", i, p) for i, p in enumerate(node.spec.inv)]
    out_bt = node.out_type.split("<", 1)[0].strip()
    if out_bt in type_map: all_posts.extend((f"TYPE_RULE({out_bt})", ri, re.sub(r"\bself\b", "OUT", r)) for ri, r in enumerate(type_map[out_bt].rules))
    for ck, ic, post in all_posts:
        out_v, prop_s = "OUT", post.strip()
        if "=>" in prop_s:
            lh, rh = prop_s.split("=>", 1); mb = re.search(r"\(([A-Za-z_][A-Za-z0-9_]*)\)", lh)
            if mb: out_v = mb.group(1)
            prop_s = rh.strip()
        obligations += 1
        st_p, wit_p, last_solver = _check_qfbv(path_conds, z3.Not(_z3_eval_unsigned_bv_bool(prop_s, {**env, "OUT": ret_bv, out_v: ret_bv}, out_w)))
        if st_p == VerdictStatus.UNKNOWN_TIMEOUT: return VerdictStatus.UNKNOWN_TIMEOUT, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT", export_qfbv_smtlib2(node, default_w, last_solver), None
        if st_p == "SAT" and wit_p is not None:
            return VerdictStatus.REJECTED, obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_QFBV_CHECK (Z3-QF_BV)\nVIOLATED: {ck}[{ic}] -> ({post})\nWITNESS:  {wit_p}", export_qfbv_smtlib2(node, default_w, last_solver), None
    _ev = _mint_evidence("z3-qfbv", obligations, proof_kind="node", subject_digest=compute_node_merkle_hash(node))
    return _formal_verdict(_ev, expected_subject=compute_node_merkle_hash(node)), obligations, None, export_qfbv_smtlib2(node, default_w, last_solver), _ev

@dataclass(frozen=True)
class Interval:
    lo: float; hi: float
    def is_finite(self) -> bool: return math.isfinite(self.lo) and math.isfinite(self.hi) and self.lo <= self.hi
def _rd_down(x: float) -> float: return math.nextafter(x, -math.inf) if math.isfinite(x) else x
def _rd_up(x: float) -> float: return math.nextafter(x, math.inf) if math.isfinite(x) else x
def iv_add(a: Interval, b: Interval) -> Interval: return Interval(_rd_down(a.lo + b.lo), _rd_up(a.hi + b.hi))
def iv_sub(a: Interval, b: Interval) -> Interval: return Interval(_rd_down(a.lo - b.hi), _rd_up(a.hi - b.lo))
def iv_mul(a: Interval, b: Interval) -> Interval:
    ps = [a.lo * b.lo, a.lo * b.hi, a.hi * b.lo, a.hi * b.hi]
    return Interval(math.nan, math.nan) if any(math.isnan(p) for p in ps) else Interval(_rd_down(min(ps)), _rd_up(max(ps)))
def iv_div(a: Interval, b: Interval) -> Optional[Interval]:
    if not (a.is_finite() and b.is_finite()) or (b.lo <= 0.0 <= b.hi): return None
    qs = [a.lo / b.lo, a.lo / b.hi, a.hi / b.lo, a.hi / b.hi]
    return None if any(not math.isfinite(q) for q in qs) else Interval(_rd_down(min(qs)), _rd_up(max(qs)))
def iv_clamp(x: Interval, lo_v: float, hi_v: float) -> Interval: return Interval(max(lo_v, min(hi_v, x.lo)), max(lo_v, min(hi_v, x.hi)))
def iv_abs(x: Interval) -> Interval: return Interval(0.0, max(abs(x.lo), abs(x.hi))) if x.lo <= 0.0 <= x.hi else Interval(min(abs(x.lo), abs(x.hi)), max(abs(x.lo), abs(x.hi)))
def _parse_simple_ineq(atom: str) -> Optional[Tuple[str, str, str]]:
    a = atom.strip().strip("()")
    for op in ("<=", ">=", "==", "!=", "<", ">"):
        if op in a: l, r = a.split(op, 1); return l.strip(), op, r.strip()
    return None
def _split_and(s: str) -> List[str]: return [p.strip().strip("()") for p in re.split(r"\bAND\b", s.strip().strip("()")) if p.strip()]
def _eval_iv_expr(expr: str, env: Dict[str, Interval]) -> Interval:
    tree = parse_safe_python_ast(expr.strip(), allow_qconst=False, context="interval expression")
    emap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
    def ev(nd: ast.AST) -> Interval:
        if isinstance(nd, ast.Constant) and isinstance(nd.value, (int, float)) and not isinstance(nd.value, bool): v = float(nd.value); return Interval(v, v)
        if isinstance(nd, ast.Name): return emap[nd.id]
        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.USub): iv = ev(nd.operand); return Interval(-iv.hi, -iv.lo)
        if isinstance(nd, ast.BinOp):
            l, r = ev(nd.left), ev(nd.right)
            return iv_add(l, r) if isinstance(nd.op, ast.Add) else (iv_sub(l, r) if isinstance(nd.op, ast.Sub) else iv_mul(l, r))
        raise ValueError(f"Unsupported interval expression '{expr}'")
    return ev(tree)
def _eval_concrete_float(node: NodeDecl, vals: Dict[str, float]) -> Tuple[str, float]:
    env: Dict[str, float] = dict(vals)
    for ins in node.body:
        op, args = ins.op, ins.args.strip()
        def ev_f(es: str) -> float:
            t = parse_safe_python_ast(es.strip(), allow_qconst=False, context="concrete float")
            cm = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
            def _e(nd):
                if isinstance(nd, ast.Constant): return float(nd.value)
                if isinstance(nd, ast.Name): return float(cm[nd.id])
                if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.USub): return -_e(nd.operand)
                if isinstance(nd, ast.BinOp):
                    l, r = _e(nd.left), _e(nd.right)
                    return (l + r) if isinstance(nd.op, ast.Add) else ((l - r) if isinstance(nd.op, ast.Sub) else (l * r))
                raise ValueError(es)
            return _e(t)
        if op == "GUARD":
            for atom in _split_and(args.split("ELSE", 1)[0].strip()):
                pi = _parse_simple_ineq(atom)
                if pi:
                    lv, rv = ev_f(pi[0]), ev_f(pi[2])
                    if not ((lv <= rv) if pi[1] == "<=" else (lv >= rv) if pi[1] == ">=" else (lv < rv) if pi[1] == "<" else (lv > rv) if pi[1] == ">" else (lv == rv) if pi[1] == "==" else (lv != rv)): return (VerdictStatus.REJECTED, 0.0)
            env[ins.reg] = 1.0
        elif op in ("CONST", "VAL"): env[ins.reg] = ev_f(args)
        elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
            ps = [p.strip() for p in args.strip("[]").split(",")]; a, b = ev_f(ps[0]), ev_f(ps[1])
            if op == "FDIV":
                if b == 0.0: return ("ERR_DIV_ZERO", math.nan)
                r = a / b
            else: r = (a + b) if op == "FADD" else ((a - b) if op == "FSUB" else (a * b))
            if not math.isfinite(r): return ("ERR_NONFINITE", r)
            env[ins.reg] = r
        elif op == "FCLAMP": ps = [p.strip() for p in args.strip("[]").split(",")]; env[ins.reg] = max(ev_f(ps[1]), min(ev_f(ps[2]), ev_f(ps[0])))
        elif op == "FABS": env[ins.reg] = abs(ev_f(args.strip("[]")))
    rk = node.ret_expr.strip(); m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk); rk = m_ret.group(1).strip() if m_ret else rk
    return ("OK", float(env[rk]) if rk in env else float(rk))
def export_tensor_smtlib2(
    node: NodeDecl, box: Dict[str, Interval],
    post_asserts: Optional[List[str]] = None,
    proof_query: Optional[str] = None,
) -> str:
    header = f"; AXIOM-0 tensor interval obligation -- {node.name} ({compute_node_merkle_hash(node)})\n"
    if proof_query is not None:
        return header + "; QF_LRA counterexample query; unsat discharges every output postcondition\n" + proof_query
    lines = [header.rstrip(), "(set-logic QF_NRA)"]
    for pn, iv in box.items():
        lines.append(f"(declare-const {pn} Real)")
        if math.isfinite(iv.lo): lines.append(f"(assert (>= {pn} {iv.lo}))")
        if math.isfinite(iv.hi): lines.append(f"(assert (<= {pn} {iv.hi}))")
    if post_asserts:
        if "OUT" not in box: lines.append("(declare-const OUT Real)")
        lines.extend(post_asserts)
    lines.append("(check-sat)")
    return "\n".join(lines) + "\n"
def verify_tensor_intervals(node: NodeDecl, type_map: Dict[str, TypeDecl], target_kind: str = "@node") -> Tuple[str, int, Optional[str], str]:
    float_vars = [pn for pn, pt in node.inputs if is_tensor_type(pt)]
    box: Dict[str, Interval] = {v: Interval(-math.inf, math.inf) for v in float_vars}; strict_viol = [False]
    def tighten(b_in, clauses, chk_v=False):
        b = dict(b_in)
        for cl in clauses:
            if "OR" in cl or "NOT" in cl: return None
            for atom in _split_and(cl):
                pi = _parse_simple_ineq(atom)
                if not pi: return None
                lhs, op, rhs = pi
                if lhs in b:
                    try: val = float(rhs)
                    except ValueError: return None
                    lo, hi = b[lhs].lo, b[lhs].hi
                    if op == ">=": lo = max(lo, val)
                    elif op == ">": lo = max(lo, _rd_up(val)); strict_viol[0] |= (chk_v and val >= hi)
                    elif op == "<=": hi = min(hi, val)
                    elif op == "<": hi = min(hi, _rd_down(val)); strict_viol[0] |= (chk_v and val <= lo)
                    elif op == "==": lo, hi = max(lo, val), min(hi, val)
                    else: return None
                    b[lhs] = Interval(lo, hi)
                elif rhs in b:
                    try: val = float(lhs)
                    except ValueError: return None
                    lo, hi = b[rhs].lo, b[rhs].hi
                    if op == "<=": lo = max(lo, val)
                    elif op == "<": lo = max(lo, _rd_up(val))
                    elif op == ">=": hi = min(hi, val)
                    elif op == ">": hi = min(hi, _rd_down(val))
                    elif op == "==": lo, hi = max(lo, val), min(hi, val)
                    else: return None
                    b[rhs] = Interval(lo, hi)
                else: return None
        return b
    t_pre = tighten(box, node.spec.pre, chk_v=True)
    if t_pre is None: return VerdictStatus.REJECTED, 1, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    UNKNOWN_TENSOR_INTERVAL", export_tensor_smtlib2(node, box), None
    box = t_pre
    if any(iv.lo > iv.hi for iv in box.values()) or strict_viol[0]: return VerdictStatus.REJECTED, 1, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED", export_tensor_smtlib2(node, box), None
    for ins in node.body:
        if ins.op == "GUARD":
            tb = tighten(box, [ins.args.split("ELSE", 1)[0].strip()])
            if tb is not None: box = tb
    if any(iv.lo > iv.hi for iv in box.values()):
        return VerdictStatus.REJECTED, 1, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PATH_REJECTED\nVIOLATED: PRE/GUARD interval box is empty - no feasible normal exit", export_tensor_smtlib2(node, box), None
    smt2 = export_tensor_smtlib2(node, box)
    for vn, iv in box.items():
        if not iv.is_finite(): return VerdictStatus.REJECTED, 1, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_FINITENESS_CHECK\nVIOLATED: Unbounded float '{vn}'", smt2, None
    def eval_box(sub_box):
        env = dict(sub_box)
        for ins in node.body:
            op, args = ins.op, ins.args.strip()
            if op == "GUARD": env[ins.reg] = Interval(1.0, 1.0)
            elif op in ("CONST", "VAL"):
                iv = _eval_iv_expr(args, env)
                if not iv.is_finite(): return None, f"Non-finite {iv}"
                env[ins.reg] = iv
            elif op in ("FADD", "FSUB", "FMUL"):
                ps = [p.strip() for p in args.strip("[]").split(",")]
                a_iv, b_iv = _eval_iv_expr(ps[0], env), _eval_iv_expr(ps[1], env)
                iv = iv_add(a_iv, b_iv) if op == "FADD" else (iv_sub(a_iv, b_iv) if op == "FSUB" else iv_mul(a_iv, b_iv))
                if not iv.is_finite(): return None, f"Non-finite {iv}"
                env[ins.reg] = iv
            elif op == "FDIV":
                ps = [p.strip() for p in args.strip("[]").split(",")]
                iv = iv_div(_eval_iv_expr(ps[0], env), _eval_iv_expr(ps[1], env))
                if iv is None: return None, f"TotalFlow FDIV safety violated on '{ps[1]}'"
                env[ins.reg] = iv
            elif op == "FCLAMP": ps = [p.strip() for p in args.strip("[]").split(",")]; env[ins.reg] = iv_clamp(_eval_iv_expr(ps[0], env), _eval_iv_expr(ps[1], env).lo, _eval_iv_expr(ps[2], env).hi)
            elif op == "FABS": env[ins.reg] = iv_abs(_eval_iv_expr(args.strip("[]"), env))
            else: return None, f"Unsupported '{op}'"
        rk = node.ret_expr.strip(); m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk)
        out_iv = _eval_iv_expr(m_ret.group(1).strip() if m_ret else rk, env)
        return (out_iv, None) if out_iv.is_finite() else (None, "Non-finite output")
    boxes = [box]
    for _ in range(5):
        nxt = []
        for bx in boxes:
            if not bx: nxt.append(bx); continue
            w = max(bx.keys(), key=lambda k: bx[k].hi - bx[k].lo); iv = bx[w]
            if iv.hi - iv.lo > 1e-9:
                mid = 0.5 * (iv.lo + iv.hi); b1, b2 = dict(bx), dict(bx); b1[w], b2[w] = Interval(iv.lo, mid), Interval(mid, iv.hi); nxt.extend([b1, b2])
            else: nxt.append(bx)
        boxes = nxt
    out_lo, out_hi = math.inf, -math.inf
    for bx in boxes:
        o_iv, err = eval_box(bx)
        if err is not None:
            wit = {k: (0.0 if v.lo <= 0.0 <= v.hi else round(0.5 * (v.lo + v.hi), 6)) for k, v in bx.items()}
            return VerdictStatus.REJECTED, 1, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_SAFETY_CHECK\nVIOLATED: {err}\nWITNESS:  {wit}", smt2, None
        out_lo, out_hi = min(out_lo, o_iv.lo), max(out_hi, o_iv.hi)
    obligations = 1
    if node.spec.inv:
        return VerdictStatus.REJECTED, obligations, (
            "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\n"
            "STAGE:    UNKNOWN_TENSOR_INVARIANT\n"
            "VIOLATED: tensor interval verifier does not model SPEC INV clauses"
        ), smt2, None
    _post_atoms = []
    _post_clauses = list(node.spec.post)
    _out_bt = node.out_type.split("<", 1)[0].strip()
    if _out_bt in type_map:
        _post_clauses.extend(
            re.sub(r"\bself\b", "OUT", _rule)
            for _rule in type_map[_out_bt].rules
        )
    for _post in _post_clauses:
        if "OR" in _post or "NOT" in _post:
            return VerdictStatus.REJECTED, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    UNKNOWN_TENSOR_INTERVAL", smt2, None
        for _atom in _split_and(_post):
            _pi = _parse_simple_ineq(_atom)
            if _pi is None or _pi[0] != "OUT" or _pi[1] not in {">=", ">", "<=", "<", "==", "!="}:
                return VerdictStatus.REJECTED, obligations, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    UNKNOWN_TENSOR_INTERVAL", smt2, None
            _post_atoms.append((_atom, _pi))
            obligations += 1
    if not _post_atoms:
        return VerdictStatus.REJECTED, obligations, (
            "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    MISSING_POST_CONDITION"
        ), smt2, None

    try:
        _out = z3.Real("AX_INTERVAL_OUT")
        _solver = z3.SolverFor("QF_LRA")
        _solver.set("timeout", Z3_OBLIGATION_TIMEOUT_MS)

        def _exact_real(_value):
            _num, _den = float(_value).as_integer_ratio()
            return z3.RealVal(_num) / z3.RealVal(_den)

        _solver.add(_out >= _exact_real(out_lo), _out <= _exact_real(out_hi))
        _violations = []
        for _atom, (_lhs, _op, _rhs) in _post_atoms:
            _bound = _exact_real(float(_rhs))
            _holds = {
                ">=": _out >= _bound,
                ">": _out > _bound,
                "<=": _out <= _bound,
                "<": _out < _bound,
                "==": _out == _bound,
                "!=": _out != _bound,
            }[_op]
            _violations.append(z3.Not(_holds))
        _solver.add(z3.Or(*_violations))
        _solver_status = _solver.check()
        _proof_query = (
            "(set-logic QF_LRA)\n" + _solver.sexpr() + "\n(check-sat)\n"
        )
    except Exception as exc:
        return VerdictStatus.REJECTED, obligations, (
            f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_FAIL_CLOSED\nVIOLATED: {exc}"
        ), smt2, None

    if _solver_status == z3.sat:
        _witness = _solver.model().eval(_out, model_completion=True)
        return VerdictStatus.REJECTED, obligations, (
            "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_POST_CHECK\n"
            "VIOLATED: a counterexample exists inside the computed output interval\n"
            f"WITNESS:  OUT={_witness}"
        ), export_tensor_smtlib2(node, box, proof_query=_proof_query), None
    if _solver_status != z3.unsat:
        _reason = _solver.reason_unknown()
        return VerdictStatus.UNKNOWN_TIMEOUT, obligations, (
            f"!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT\nSTAGE:    SMT_INTERVAL_TIMEOUT\nREASON:   {_reason}"
        ), export_tensor_smtlib2(node, box, proof_query=_proof_query), None

    _node_hash = compute_node_merkle_hash(node)
    _ev = _mint_evidence(
        "Z3-QF_LRA-INTERVAL-ENVELOPE", obligations,
        proof_kind="node", subject_digest=_node_hash)
    return (
        _formal_verdict(_ev, expected_subject=_node_hash),
        obligations, None, export_tensor_smtlib2(node, box, proof_query=_proof_query), _ev,
    )
