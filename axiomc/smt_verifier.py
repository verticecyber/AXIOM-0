"""
Bit-Precise Z3 QF_BV Formal Verifier (`axiomc/smt_verifier.py` — Phase 19 `AX-SOUND-SMT`).
"""
import ast
import contextvars
from dataclasses import dataclass
import hashlib, itertools, math, random, re, time
from typing import Any, Dict, List, Optional, Set, Tuple
import sympy as sp
import z3
from .tiers import ACCEPTED_VERDICTS, AssuranceKind, DeclaredTier, SmtEvidence, VerdictStatus, _mint_evidence, _derived_formal_status, _formal_equiv_verdict, _formal_verdict, require_smt_evidence
from .ast_nodes import (
    EquivDecl, FillDecl, HoleDecl, NodeDecl, ProgramAST, TypeDecl,
    effective_domain, is_decimal_type, is_systems_type, is_tensor_type,
    parse_decimal_scale, parse_loop_args, parse_steps_budget, systems_bitwidth,
)
from .ir import compute_node_merkle_hash
from .lexer_parser import FINANCE_OPCODES, SYSTEMS_OPCODES, TENSOR_OPCODES
from .multi_theory import (
    Z3_CAPSULE_TIMEOUT_MS, Z3_OBLIGATION_TIMEOUT_MS,
    _eval_concrete_float, decimal_literal_to_scaled_int, get_node_decimal_scale,
    rewrite_decimal_literals_to_scaled_ints, verify_systems_qfbv, verify_tensor_intervals,
)
from .safe_expr import (
    INT64_MAX, INT64_MIN, MAX_CONJUNCTS, SafeExprError,
    check_ast_complexity, parse_safe_python_ast, safe_sym_parse,
)
from .static_analyzer import parse_match_arms, synthesize_filled_hole_node
from .synth import auto_pin_witness_test, compute_fault_slice

MIN_FUZZ_VALID_SAMPLES = 1000

# F39 (AX-LOCAL-ORACLE): optional obligation sink. When a dict sink is
# installed via ORACLE_OBLIGATION_SINK.set(...), _CapsuleZ3Prover.check_sat
# records every real solver query (SMT2 digest, F39 solver params,
# result) into sink["records"] and applies the F39 solver config.
# With no sink installed (all legacy paths) behavior is unchanged.
ORACLE_OBLIGATION_SINK: contextvars.ContextVar = contextvars.ContextVar(
    "axiom_oracle_obligation_sink", default=None)
# F40: optional call-site sink. When installed, the CALL/HOLE/SPAWN block
# records one entry per callee PRE clause query it really submits (site
# identity, symbolic args, path-hypothesis digest, obligation seq/digest
# and result). With no sink installed, behavior is unchanged.
CALL_SITE_SINK: contextvars.ContextVar = contextvars.ContextVar(
    "axiom_call_site_sink", default=None)


def _canonical_assert_digest(script: str) -> str:
    """Digest over the sorted assertion set with auxiliary names normalized.

    Solver-emitted auxiliary constant names (``k!NN``) are assigned by
    Z3-internal counters whose order can vary between processes; the
    assertion set itself is the semantic content of the query.
    """
    asserts = sorted(ln.strip() for ln in (script or "").splitlines()
                     if ln.strip().startswith("(assert"))
    mapping = {}

    def _repl(m):
        tok = m.group(0)
        if tok not in mapping:
            mapping[tok] = f"k!{len(mapping)}"
        return mapping[tok]

    norm = [re.sub(r"[A-Za-z_][A-Za-z0-9_]*!\d+", _repl, ln) for ln in asserts]
    return hashlib.sha256("\n".join(norm).encode("utf-8")).hexdigest()
def is_accepted_verdict(status: str) -> bool: return status in ACCEPTED_VERDICTS

def assurance_kind_for_result(res) -> str:
    """Phase 26: closed assurance vocabulary per capsule/result."""
    tier = getattr(res, "proof_tier", "") or ""
    status = getattr(res, "status", "") or ""
    if tier in (DeclaredTier.FUZZ_BOUNDED, DeclaredTier.FUZZ_100K) or status == VerdictStatus.FUZZ_BOUNDED_5K_OK:
        return AssuranceKind.BOUNDED_SAMPLING
    if tier == DeclaredTier.RUNTIME_CHECKED or status == VerdictStatus.RUNTIME_CHECKED_ONLY:
        return AssuranceKind.RUNTIME_CHECK
    return AssuranceKind.FORMAL

def output_property_clauses(node, type_map) -> List[str]:
    """POST + INV + OUT type-rule clauses (the evaluated output property).

    Phase 26 counted-set declaration (per tier): SMT_PROVED and fuzz
    evaluate exactly this set; RUNTIME_CHECKED compiles only POST
    predicates as runtime assertions, so its properties_instrumented
    counts POST clauses (properties_checked stays 0 until an observed
    run evaluates them). MCP records mirror these fields verbatim.
    """
    type_map = type_map or {}
    clauses = list(node.spec.post) + list(node.spec.inv)
    obt = node.out_type.split("<", 1)[0].strip()
    if obt in type_map:
        clauses.extend(re.sub(r"\bself\b", "OUT", r) for r in type_map[obt].rules)
    return clauses

def aggregate_verdict(results) -> Tuple[str, str]:
    """Phase 26 batch semantics (V2-01): per-capsule status is always
    preserved by callers' records; the aggregate never hides a rejected
    or inconclusive item behind a success name. Returns
    (aggregate_status, aggregate_assurance_kind)."""
    results = list(results)
    if not results:
        return VerdictStatus.PARTIAL_REJECTED, AssuranceKind.FORMAL
    def _st(r): return r.get("status", "") if isinstance(r, dict) else getattr(r, "status", "")
    def _kind(r): return r.get("assurance_kind") if isinstance(r, dict) and r.get("assurance_kind") else assurance_kind_for_result(r)
    def _checked(r): return r.get("properties_checked", 0) if isinstance(r, dict) else getattr(r, "properties_checked", 0)
    if any(_st(r) in (VerdictStatus.REJECTED, VerdictStatus.NO_OUTPUT_PROPERTY) or (not is_accepted_verdict(_st(r)) and _st(r) != VerdictStatus.UNKNOWN_TIMEOUT) for r in results):
        return VerdictStatus.PARTIAL_REJECTED, AssuranceKind.MIXED
    if any(_st(r) == VerdictStatus.UNKNOWN_TIMEOUT for r in results):
        return VerdictStatus.INCONCLUSIVE_PARTIAL, AssuranceKind.MIXED
    kinds = {_kind(r) for r in results}
    if kinds == {AssuranceKind.FORMAL}:
        if results and all(_st(r) == VerdictStatus.PROVED for r in results):
            _evs = []
            try:
                for r in results:
                    _ev = r.get("evidence") if isinstance(r, dict) else getattr(r, "evidence", None)
                    _subject = r.get("node_hash") if isinstance(r, dict) else getattr(r, "node_hash", None)
                    if not _subject:
                        raise TypeError("formal aggregate item has no node hash")
                    require_smt_evidence(_ev, expected_kind="node", expected_subject=_subject)
                    _evs.append((_ev, _subject))
            except (TypeError, ValueError):
                return VerdictStatus.PARTIAL_REJECTED, AssuranceKind.MIXED
            return _derived_formal_status(
                VerdictStatus.PROVED, _evs[0][0], expected_kind="node",
                expected_subject=_evs[0][1]), AssuranceKind.FORMAL
        return VerdictStatus.PARTIAL_REJECTED, AssuranceKind.MIXED
    if kinds == {AssuranceKind.BOUNDED_SAMPLING}:
        return VerdictStatus.VERIFIED_FUZZ_BOUNDED, AssuranceKind.BOUNDED_SAMPLING
    if kinds == {AssuranceKind.RUNTIME_CHECK}:
        if all(_checked(r) > 0 for r in results):
            return VerdictStatus.VERIFIED_RUNTIME_CHECKED, AssuranceKind.RUNTIME_CHECK
        return VerdictStatus.RUNTIME_GUARDED, AssuranceKind.RUNTIME_CHECK
    return VerdictStatus.VERIFIED_MIXED_TIERS, AssuranceKind.MIXED
class SMTUnknownError(Exception): pass
class SMTTimeoutError(Exception): pass

@dataclass
class SMTProofResult:
    node_name: str; node_hash: str; engine: str; status: str; obligations_checked: int
    delta_report: Optional[str] = None; smtlib2_script: str = ""
    proof_tier: str = DeclaredTier.SMT_PROVED; tests_passed: int = 0
    properties_checked: int = 0; properties_instrumented: int = 0; samples_checked: int = 0
    evidence: Optional[SmtEvidence] = None

@dataclass
class EquivProofResult:
    node_a: str; node_b: str; status: str; engine: str
    witness: Optional[Dict[str, Any]] = None; delta_report: Optional[str] = None
    samples_checked: int = 0; properties_checked: int = 0
    evidence: Optional[SmtEvidence] = None

def _strip_outer_parens(expr: str) -> str:
    cleaned = expr.strip()
    while cleaned.startswith("(") and cleaned.endswith(")"):
        depth, matched = 0, True
        for i, ch in enumerate(cleaned):
            if ch == "(": depth += 1
            elif ch == ")": depth -= 1
            if depth == 0 and i < len(cleaned) - 1: matched = False; break
        if matched: cleaned = cleaned[1:-1].strip()
        else: break
    return cleaned

def _split_top_level(expr: str, kw: str) -> List[str]:
    s = _strip_outer_parens(expr); parts, buf, depth, i, n, klen = [], [], 0, 0, len(s), len(kw)
    while i < n:
        ch = s[i]
        if ch == "(": depth += 1; buf.append(ch); i += 1
        elif ch == ")": depth -= 1; buf.append(ch); i += 1
        elif depth == 0 and s[i : i + klen] == kw:
            if ((i == 0) or (not s[i - 1].isalnum() and s[i - 1] != "_")) and ((i + klen == n) or (not s[i + klen].isalnum() and s[i + klen] != "_")):
                parts.append(_strip_outer_parens("".join(buf))); buf = []; i += klen; continue
            buf.append(ch); i += 1
        else: buf.append(ch); i += 1
    if buf: parts.append(_strip_outer_parens("".join(buf)))
    out_parts = [p for p in parts if p]
    if len(out_parts) > MAX_CONJUNCTS: raise SMTUnknownError(f"Boolean clause count ({len(out_parts)}) exceeds MAX_CONJUNCTS")
    return out_parts

def _parse_ineq(atom: str) -> Optional[Tuple[str, str, str]]:
    a = _strip_outer_parens(atom)
    if re.search(r"\b(AND|OR|NOT)\b", a): return None
    for op in ("<=", ">=", "==", "!=", "<", ">"):
        if op in a: lhs, rhs = a.split(op, 1); return lhs.strip(), op, rhs.strip()
    return None

def _sym_parse(expr_str: str, env: Dict[str, Any]) -> sp.Expr:
    try: return safe_sym_parse(expr_str, env, allow_uint64=False, allow_qconst=False)
    except SafeExprError as exc: raise SMTUnknownError(f"Rejected symbolic expression '{expr_str}': {exc}")

def _is_int_like_type(ptype: str, type_map: Dict[str, TypeDecl]) -> bool:
    bt = ptype.split("<Origin:", 1)[0].strip()
    if is_decimal_type(bt) or is_systems_type(bt): return bt != "Bytes"
    bt0 = bt.split("<", 1)[0].strip()
    return ("Int" in bt0) or (bt0 in type_map and type_map[bt0].kind == "ALIAS" and "Int" in type_map[bt0].base)

def _node_theory_kind(node: NodeDecl, profile: str = "@core") -> str:
    # Phase 30 (v1.0): an explicit THEORY: declaration naming an
    # unambiguous fragment wins over profile inference.
    _theory = [str(t) for t in (getattr(node, "theory", None) or [])]
    if any(t.startswith("Decimal") for t in _theory):
        return "QF_BV_DECIMAL"
    if any(t.split("<", 1)[0].strip() in ("Float32", "Float64") for t in _theory):
        return "INTERVAL_FP"
    eff = effective_domain(node, profile)
    if eff == "@systems" or any(ins.op in SYSTEMS_OPCODES for ins in node.body) or any(is_systems_type(t) for _, t in node.inputs) or is_systems_type(node.out_type): return "QF_BV_SYSTEMS"
    if eff == "@tensor" or any(ins.op in TENSOR_OPCODES for ins in node.body) or any(is_tensor_type(t) for _, t in node.inputs) or is_tensor_type(node.out_type): return "INTERVAL_FP"
    if eff == "@finance" or any(ins.op in FINANCE_OPCODES for ins in node.body) or any(is_decimal_type(t) for _, t in node.inputs) or is_decimal_type(node.out_type): return "QF_BV_DECIMAL"
    return "QF_BV_INT64"

def _chk_i64(v: int) -> int:
    if v < INT64_MIN or v > INT64_MAX: raise OverflowError("Int64 overflow")
    return v

def _trunc_div(a: int, b: int) -> int:
    if b == 0: raise ZeroDivisionError("division by zero")
    q = abs(a) // abs(b); return -q if ((a < 0) ^ (b < 0)) else q

def _eval_concrete_expr(expr: str, env: Dict[str, Any], check_i64_overflow: bool = False) -> Any:
    tree = parse_safe_python_ast(expr.strip(), allow_qconst=False, context="concrete eval")
    cmap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
    def ev(nd: ast.AST) -> Any:
        if isinstance(nd, ast.Constant): return nd.value
        if isinstance(nd, ast.Name):
            if nd.id == "True": return True
            if nd.id == "False": return False
            return cmap[nd.id]
        if isinstance(nd, ast.UnaryOp):
            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
                v0 = -int(nd.operand.value); return _chk_i64(v0) if check_i64_overflow else v0
            v = ev(nd.operand)
            if isinstance(nd.op, ast.USub): return _chk_i64(-v) if check_i64_overflow else -v
            if isinstance(nd.op, ast.UAdd): return +v
            if isinstance(nd.op, ast.Not): return not bool(v)
            if isinstance(nd.op, ast.Invert): return ~v
        if isinstance(nd, ast.BinOp):
            l, r = ev(nd.left), ev(nd.right)
            if isinstance(nd.op, ast.Add): res = l + r
            elif isinstance(nd.op, ast.Sub): res = l - r
            elif isinstance(nd.op, ast.Mult): res = l * r
            elif isinstance(nd.op, ast.BitAnd): return l & r
            elif isinstance(nd.op, ast.BitOr): return l | r
            elif isinstance(nd.op, ast.BitXor): return l ^ r
            elif isinstance(nd.op, ast.LShift): return l << r
            elif isinstance(nd.op, ast.RShift): return l >> r
            else: raise ValueError(f"Unsupported concrete binop {type(nd.op)}")
            return _chk_i64(res) if (check_i64_overflow and isinstance(res, int)) else res
        if isinstance(nd, ast.BoolOp): return all(bool(ev(v)) for v in nd.values) if isinstance(nd.op, ast.And) else any(bool(ev(v)) for v in nd.values)
        if isinstance(nd, ast.Compare):
            lv = ev(nd.left)
            for op, comp in zip(nd.ops, nd.comparators):
                rv = ev(comp)
                if not ((lv == rv) if isinstance(op, ast.Eq) else (lv != rv) if isinstance(op, ast.NotEq) else (lv < rv) if isinstance(op, ast.Lt) else (lv <= rv) if isinstance(op, ast.LtE) else (lv > rv) if isinstance(op, ast.Gt) else (lv >= rv)): return False
                lv = rv
            return True
        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name):
            if nd.func.id == "max": return max(ev(nd.args[0]), ev(nd.args[1]))
            if nd.func.id == "min": return min(ev(nd.args[0]), ev(nd.args[1]))
        raise ValueError(f"Unsupported concrete eval AST: {ast.dump(nd)}")
    return ev(tree)

def eval_node_concrete(node: NodeDecl, int_args: List[Any], node_map=None, hole_map=None, fill_map=None, profile: str = "@core", _fuel_rem: Optional[int] = None) -> Tuple[str, Any]:
    node_map, hole_map, fill_map = node_map or {}, hole_map or {}, fill_map or {}
    theory = _node_theory_kind(node, profile)
    if theory == "INTERVAL_FP":
        fenv = {}; ai = 0
        for pname, ptype in node.inputs:
            if "@cap" in ptype or "Str" in ptype: continue
            fenv[pname] = float(int_args[ai]) if ai < len(int_args) else 0.0; ai += 1
        return _eval_concrete_float(node, fenv)
    is_sys = (theory == "QF_BV_SYSTEMS"); dec_scale = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
    dec_factor = 10 ** dec_scale if dec_scale > 0 else 1; out_mask = ((1 << systems_bitwidth(node.out_type)) - 1) if is_sys else None
    def prep_expr(e: str) -> str: return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if theory == "QF_BV_DECIMAL" else e
    env: Dict[str, Any] = {}; reg_bw: Dict[str, int] = {}; persist_tx: Dict[int, int] = {}; ai = 0
    for pname, ptype in node.inputs:
        if "@cap" in ptype or "Str" in ptype: env[pname] = ""
        else:
            raw_v = int_args[ai] if ai < len(int_args) else 0; ai += 1
            if theory == "QF_BV_DECIMAL" and isinstance(raw_v, float): env[pname] = decimal_literal_to_scaled_int(str(raw_v), dec_scale)
            elif is_sys: bw = systems_bitwidth(ptype); env[pname] = int(raw_v) & ((1 << bw) - 1); reg_bw[pname] = bw
            else: env[pname] = int(raw_v)
    fuel_budget = parse_steps_budget(node.budget); rem_fuel = _fuel_rem if _fuel_rem is not None else fuel_budget
    try:
        for ins in node.body:
            op, args = ins.op, ins.args.strip()
            if op in ("CONST", "VAL"):
                if args.startswith('"') and args.endswith('"'): env[ins.reg] = args[1:-1]
                else: v = int(_eval_concrete_expr(prep_expr(args), env, check_i64_overflow=(not is_sys))); env[ins.reg] = (v & out_mask) if out_mask is not None else _chk_i64(v)
            elif op in ("ADD", "SUB", "MUL"):
                p = [x.strip() for x in args.strip("[]").split(",")]
                a = int(_eval_concrete_expr(prep_expr(p[0]), env, check_i64_overflow=(not is_sys))); b = int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=(not is_sys)))
                v = a + b if op == "ADD" else (a - b if op == "SUB" else a * b); env[ins.reg] = (v & out_mask) if out_mask is not None else _chk_i64(v)
            elif op == "DIV":
                p = [x.strip() for x in args.strip("[]").split(",")]
                a = int(_eval_concrete_expr(prep_expr(p[0]), env, check_i64_overflow=(not is_sys))); b = int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=(not is_sys)))
                if b == 0: return ("ERR_DIV_ZERO", 0)
                if not is_sys and a == INT64_MIN and b == -1: return ("ERR_ARITH_OVERFLOW", 0)
                env[ins.reg] = (a // b) if is_sys else _chk_i64(_trunc_div(a, b))
            elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
                p = [x.strip() for x in args.strip("[]").split(",")]; a, b = int(_eval_concrete_expr(p[0], env)), int(_eval_concrete_expr(p[1], env))
                bw = reg_bw.get(p[0], systems_bitwidth(node.out_type))
                if op in ("SHL", "SHR") and (b < 0 or b >= bw): return ("ERR_SHIFT_OOB", 0)
                m = (1 << bw) - 1; env[ins.reg] = ((a & b) if op == "BAND" else ((a | b) if op == "BOR" else ((a ^ b) if op == "BXOR" else ((a << b) if op == "SHL" else ((a & m) >> b))))) & m; reg_bw[ins.reg] = bw
            elif op == "BNOT": a_s = args.strip("[]").strip(); bw = reg_bw.get(a_s, systems_bitwidth(node.out_type)); env[ins.reg] = (~int(_eval_concrete_expr(a_s, env))) & ((1 << bw) - 1); reg_bw[ins.reg] = bw
            elif op in ("DADD", "DSUB", "DMUL", "DDIV"):
                p = [x.strip() for x in args.strip("[]").split(",")]; a = int(_eval_concrete_expr(prep_expr(p[0]), env, check_i64_overflow=True)); b = int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=True))
                if op == "DADD": env[ins.reg] = _chk_i64(a + b)
                elif op == "DSUB": env[ins.reg] = _chk_i64(a - b)
                elif op == "DMUL": env[ins.reg] = _chk_i64(_trunc_div(a * b, dec_factor))
                else:
                    if b == 0: return ("ERR_DIV_ZERO", 0)
                    env[ins.reg] = _chk_i64(_trunc_div(a * dec_factor, b))
            elif op == "LOOP":
                lp = parse_loop_args(args)
                if lp is None or rem_fuel is None: return ("ERR_FUEL_EXHAUSTED", 0)
                st = {k: _chk_i64(int(_eval_concrete_expr(prep_expr(v), env, check_i64_overflow=True))) for k, v in lp.inits}; f_left = rem_fuel
                while True:
                    le = {**env, **st}
                    if not bool(_eval_concrete_expr(prep_expr(lp.cond), le, check_i64_overflow=True)): break
                    if f_left <= 0: return ("ERR_FUEL_EXHAUSTED", 0)
                    f_left -= 1; st = {sk: _chk_i64(int(_eval_concrete_expr(prep_expr(se), le, check_i64_overflow=True))) for sk, se in lp.steps}
                env[ins.reg] = _chk_i64(int(_eval_concrete_expr(prep_expr(lp.yield_expr), {**env, **st}, check_i64_overflow=True)))
            elif op in ("EQ", "LT", "GT"):
                p = [x.strip() for x in args.strip("[]").split(",")]; a, b = int(_eval_concrete_expr(prep_expr(p[0]), env)), int(_eval_concrete_expr(prep_expr(p[1]), env))
                env[ins.reg] = 1 if ((a == b) if op == "EQ" else ((a < b) if op == "LT" else (a > b))) else 0
            elif op == "GUARD":
                cond_raw, els_raw = args.split("ELSE", 1)
                if not bool(_eval_concrete_expr(prep_expr(cond_raw), env, check_i64_overflow=(not is_sys))):
                    et = els_raw.strip(); has_self_rec = any(i2.op == "CALL" and i2.args.split()[0] == node.name for i2 in node.body)
                    rt = et[4:].strip() if et.startswith("RET ") else et
                    try: rv = int(_eval_concrete_expr(prep_expr(rt), env)); return ("OK", rv) if (has_self_rec and not any(rt.startswith(kw) for kw in ("Err", "Rejected", "Escalated"))) else (VerdictStatus.REJECTED, rv)
                    except Exception: return (VerdictStatus.REJECTED, 0)
                env[ins.reg] = 1
            elif op == "CONSTRUCT":
                m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$", args)
                m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", args); m_fill = re.match(r"Fill\s*\[\s*([^,]+)\s*,\s*([^\]]+)\s*\]", args)
                if m_u: env[ins.reg] = ("__UNION__", m_u.group(2), int(_eval_concrete_expr(m_u.group(3), env)) if (m_u.group(3) and m_u.group(3).strip()) else 0)
                elif m_rec:
                    rd = {}
                    for kv in m_rec.group(2).split(","):
                        if ":" in kv:
                            fk, fv = kv.split(":", 1); fk, fv = fk.strip(), fv.strip()
                            if fv in env and isinstance(env[fv], (tuple, list, str, dict)): rd[fk] = env[fv]
                            elif fv.startswith('"') and fv.endswith('"'): rd[fk] = fv[1:-1]
                            else: rd[fk] = int(_eval_concrete_expr(fv, env))
                    env[ins.reg] = ("__RECORD__", rd)
                elif args.startswith("Map["): env[ins.reg] = ("__MAP__", {int(_eval_concrete_expr(kv.split(":", 1)[0].strip(), env)): int(_eval_concrete_expr(kv.split(":", 1)[1].strip(), env)) for kv in args[args.find("[") + 1 : args.rfind("]")].split(",") if ":" in kv})
                elif m_fill: env[ins.reg] = [int(_eval_concrete_expr(m_fill.group(2), env))] * max(0, int(_eval_concrete_expr(m_fill.group(1), env)))
                elif args.startswith("Bytes["): env[ins.reg] = [int(_eval_concrete_expr(e.strip(), env)) & 0xFF for e in args[args.find("[") + 1 : args.rfind("]")].split(",") if e.strip()]
                else: env[ins.reg] = [int(_eval_concrete_expr(e.strip(), env)) for e in (args[args.find("[") + 1 : args.rfind("]")] if "[" in args else args).split(",") if e.strip()]
            elif op == "PROJECT":
                p = [x.strip() for x in args.strip("[]").split(",")]; src = env[p[0]]
                env[ins.reg] = src[1][p[1]] if (isinstance(src, tuple) and src[0] == "__RECORD__") else (src[int(_eval_concrete_expr(p[1], env))] if 0 <= int(_eval_concrete_expr(p[1], env)) < len(src) else 0)
            elif op == "UPDATE_LINEAR":
                p = [x.strip() for x in args.strip("[]").split(",")]; src_u = env[p[0]]; iv, nv = int(_eval_concrete_expr(p[1], env)), int(_eval_concrete_expr(p[2], env))
                if isinstance(src_u, tuple) and src_u[0] == "__MAP__": md = dict(src_u[1]); md[iv] = nv; env[ins.reg] = ("__MAP__", md)
                else:
                    sl = list(src_u)
                    if 0 <= iv < len(sl): sl[iv] = nv
                    env[ins.reg] = sl
            elif op in ("MAP", "PAR_MAP"):
                p = [x.strip() for x in args.strip("[]").split(",")]
                if len(p) >= 2 and p[1].startswith("#") and p[1] in node_map:
                    fn_nd = node_map[p[1]]; res_l = []
                    for el in env[p[0]]:
                        st_e, rv_e = eval_node_concrete(fn_nd, [el], node_map, hole_map, fill_map, profile=profile)
                        if st_e != "OK": return (st_e, rv_e)
                        res_l.append(rv_e)
                    env[ins.reg] = res_l
                else: env[ins.reg] = [_chk_i64(x * (int(_eval_concrete_expr(p[1], env)) if len(p) > 1 else 1) + (int(_eval_concrete_expr(p[2], env)) if len(p) > 2 else 0)) for x in env[p[0]]]
            elif op == "FILTER":
                p = [x.strip() for x in args.strip("[]").split(",")]
                if len(p) >= 2 and p[1].startswith("#") and p[1] in node_map:
                    fn_nd = node_map[p[1]]; res_l = []
                    for el in env[p[0]]:
                        st_e, rv_e = eval_node_concrete(fn_nd, [el], node_map, hole_map, fill_map, profile=profile)
                        if st_e != "OK": return (st_e, rv_e)
                        if rv_e != 0: res_l.append(el)
                    env[ins.reg] = res_l
                else: env[ins.reg] = [x for x in env[p[0]] if x > int(_eval_concrete_expr(p[1], env))]
            elif op == "FOLD":
                p = [x.strip() for x in args.strip("[]").split(",")]; acc_v = int(_eval_concrete_expr(p[1], env)) if len(p) > 1 else 0
                if len(p) >= 3 and p[2].startswith("#") and p[2] in node_map:
                    fn_nd = node_map[p[2]]
                    for el in env[p[0]]:
                        st_e, acc_v = eval_node_concrete(fn_nd, [acc_v, el], node_map, hole_map, fill_map, profile=profile)
                        if st_e != "OK": return (st_e, acc_v)
                    env[ins.reg] = acc_v
                else: env[ins.reg] = _chk_i64(sum(env[p[0]], acc_v))
            elif op == "LEN":
                tgt_l = args.strip("[]").strip(); sv = tgt_l[1:-1] if (tgt_l.startswith('"') and tgt_l.endswith('"')) else env[tgt_l]
                env[ins.reg] = len(sv[1]) if (isinstance(sv, tuple) and sv[0] == "__MAP__") else (len(sv.encode("utf-8")) if isinstance(sv, str) else len(sv))
            elif op == "SLICE":
                p = [x.strip() for x in args.strip("[]").split(",")]; sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
                env[ins.reg] = sv[max(0, int(_eval_concrete_expr(p[1], env))):int(_eval_concrete_expr(p[2], env))]
            elif op == "CONCAT":
                p = [x.strip() for x in args.strip("[]").split(",")]
                env[ins.reg] = (p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]) + (p[1][1:-1] if (p[1].startswith('"') and p[1].endswith('"')) else env[p[1]])
            elif op == "FIND":
                p = [x.strip() for x in args.strip("[]").split(",")]; sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
                env[ins.reg] = sv[1].get(int(_eval_concrete_expr(p[1], env)), -1) if (isinstance(sv, tuple) and sv[0] == "__MAP__") else sv.find(p[1][1:-1] if (p[1].startswith('"') and p[1].endswith('"')) else str(env[p[1]]))
            elif op == "PARSE_INT":
                tgt_p = args.strip("[]").strip(); sv = tgt_p[1:-1] if (tgt_p.startswith('"') and tgt_p.endswith('"')) else str(env[tgt_p])
                try: iv = int(sv, 10); env[ins.reg] = ("__UNION__", "Err", 1005) if (iv < INT64_MIN or iv > INT64_MAX) else ("__UNION__", "Ok", iv)
                except ValueError: env[ins.reg] = ("__UNION__", "Err", 1020)
            elif op == "BYTES_VIEW":
                p = [x.strip() for x in args.strip("[]").split(",")]; sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
                b_arr = list(sv.encode("utf-8")) if isinstance(sv, str) else list(sv)
                env[ins.reg] = b_arr[max(0, int(_eval_concrete_expr(p[1], env))) : max(0, int(_eval_concrete_expr(p[1], env))) + max(0, int(_eval_concrete_expr(p[2], env)))] if len(p) >= 3 else b_arr
            elif op == "BV_TO_INT": env[ins.reg] = _chk_i64(int(_eval_concrete_expr(args.strip("[]").strip(), env)))
            elif op == "INT_TO_DEC":
                parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]; sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
                env[ins.reg] = _chk_i64(int(_eval_concrete_expr(parts_d[0], env, check_i64_overflow=True)) * (10 ** sc_d))
            elif op == "DEC_TO_FLOAT":
                parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]; sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
                env[ins.reg] = float(int(_eval_concrete_expr(parts_d[0], env))) / float(10 ** sc_d)
            elif op == "STATE_DELTA":
                p = [x.strip() for x in args.strip("[]").split(",")]
                env[ins.reg] = _chk_i64(int(_eval_concrete_expr(p[0], env, check_i64_overflow=True)) + int(_eval_concrete_expr(p[1], env, check_i64_overflow=True)))
            elif op == "MATCH":
                tgt_r, arms = parse_match_arms(args); val = env[tgt_r]
                if isinstance(val, tuple) and val[0] == "__UNION__":
                    _, vtag, vpay = val; mv = 0
                    for pat, bv, aexpr in arms:
                        if pat == vtag or pat == "_":
                            le = dict(env)
                            if bv: le[bv] = vpay
                            mv = int(_eval_concrete_expr(aexpr, le, check_i64_overflow=(not is_sys))); break
                    env[ins.reg] = mv
                else: env[ins.reg] = int(val)
            elif op == "CALL":
                tgt = args.split()[0]; inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
                cv = [int(_eval_concrete_expr(prep_expr(x.strip()), env, check_i64_overflow=(not is_sys))) for x in inner.split(",") if x.strip()]
                if tgt.startswith("#") and tgt in node_map:
                    if tgt == node.name:
                        if rem_fuel is None or rem_fuel <= 0: return ("ERR_FUEL_EXHAUSTED", 0)
                        st, rv = eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile, _fuel_rem=rem_fuel - 1)
                    else: st, rv = eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile)
                    if st != "OK": return (st, rv)
                    env[ins.reg] = rv
                else: env[ins.reg] = cv[0] if cv else 0
            elif op == "SPAWN":
                tgt = args.split()[0]; inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
                cv = [int(_eval_concrete_expr(prep_expr(x.strip()), env, check_i64_overflow=True)) for x in inner.split(",") if x.strip()]
                if tgt in node_map: env[ins.reg] = ("__TASK__", eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile))
                else: return ("ERR_SPAWN_UNKNOWN", 0)
            elif op == "AWAIT":
                tv = env.get(args.strip("[]").strip())
                if not (isinstance(tv, tuple) and tv[0] == "__TASK__"): return ("ERR_AWAIT_INVALID", 0)
                st_t, rv_t = tv[1]
                if st_t != "OK": return (st_t, rv_t)
                env[ins.reg] = rv_t
            elif op == "CHAN_NEW": env[ins.reg] = ("__STREAM__", int(_eval_concrete_expr(args.strip("[]").strip(), env)), [])
            elif op == "SEND":
                p = [x.strip() for x in args.strip("[]").split(",")]; st_obj = env[p[0]]
                if len(st_obj[2]) >= st_obj[1]: return ("ERR_BACKPRESSURE", len(st_obj[2]))
                st_obj[2].append(int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=True))); env[ins.reg] = len(st_obj[2])
            elif op == "RECV":
                st_obj = env[args.strip("[]").strip()]
                if not st_obj[2]: return ("ERR_STREAM_EMPTY", 0)
                env[ins.reg] = st_obj[2].pop(0)
            elif op == "PERSIST_LOAD": env[ins.reg] = persist_tx.get(int(_eval_concrete_expr(args.strip("[]").strip(), env)), 0)
            elif op == "PERSIST_STORE":
                p = [x.strip() for x in args.strip("[]").split(",")]; sl, vv = int(_eval_concrete_expr(p[0], env)), _chk_i64(int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=True)))
                persist_tx[sl] = vv; env[ins.reg] = vv
            elif op == "PERSIST_DELTA":
                p = [x.strip() for x in args.strip("[]").split(",")]; sl, dv = int(_eval_concrete_expr(p[0], env)), _chk_i64(int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=True)))
                nxt = _chk_i64(persist_tx.get(sl, 0) + dv); persist_tx[sl] = nxt; env[ins.reg] = nxt
            elif op == "HOLE":
                tgt = args.split()[0]; inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
                cv = [int(_eval_concrete_expr(x.strip(), env)) for x in inner.split(",") if x.strip()]
                if tgt in hole_map and tgt in fill_map:
                    st, rv = eval_node_concrete(synthesize_filled_hole_node(hole_map[tgt], fill_map[tgt]), cv, node_map, hole_map, fill_map, profile=profile)
                    if st != "OK": return (st, rv)
                    env[ins.reg] = rv
                else: env[ins.reg] = 0
            elif op == "INFER": env[ins.reg] = 10
            elif op == "GATE":
                src_r = args.split()[0] if args.split() else ""; sv = int(env.get(src_r, 10))
                if "REQUIRE" in args and "ELSE" in args:
                    req_clean = re.sub(r"\bConf\s*>=\s*[0-9.]+(\s+AND\s+)?", "", args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip()).strip()
                    if req_clean and req_clean != "()":
                        if not bool(_eval_concrete_expr(req_clean, {**env, "val": sv, "OUT": sv, "risk": sv})): return (VerdictStatus.REJECTED, sv)
                env[ins.reg] = sv
        rk_c = node.ret_expr.strip()
        if rk_c in env and isinstance(env[rk_c], (tuple, list, str)): return ("OK", env[rk_c])
        m_ret = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", rk_c)
        if m_ret and m_ret.group(1) in ("Err", "Rejected", "Escalated"): return (VerdictStatus.REJECTED, 0)
        rv_out = int(_eval_concrete_expr(prep_expr(m_ret.group(2).strip() if m_ret else rk_c), env, check_i64_overflow=(not is_sys)))
        return ("OK", (rv_out & out_mask) if out_mask is not None else _chk_i64(rv_out))
    except OverflowError: return ("ERR_ARITH_OVERFLOW", 0)

def _check_spec_test_vectors(node, node_hash, target_kind, node_map, hole_map, fill_map, profile="@core") -> Optional[str]:
    theory = _node_theory_kind(node, profile); dec_scale = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
    for idx_t, tv in enumerate(node.spec.tests):
        try: st, actual = eval_node_concrete(node, tv.inputs, node_map, hole_map, fill_map, profile=profile)
        except SafeExprError as exc: return f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SPEC_TEST_VECTOR_CHECK\nVIOLATED: {exc}"
        exp = tv.expected
        if theory == "INTERVAL_FP": ok = (st == "OK" and math.isfinite(actual) and abs(float(actual) - float(exp)) <= 1e-6)
        elif theory == "QF_BV_DECIMAL" and isinstance(exp, float): exp_scaled = decimal_literal_to_scaled_int(str(exp), dec_scale); ok = (st == "OK" and actual == exp_scaled); exp = exp_scaled
        else: ok = (st == "OK" and actual == exp)
        if not ok: return f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SPEC_TEST_VECTOR_CHECK\nVIOLATED: TEST[{idx_t}] -> ({tv.raw})\nACTUAL:   {st}(val={actual}) != expected({exp})"
    return None

def _validate_concrete_witness_satisfies_pre(witness: Dict[str, int], pre_clauses: List[str], dec_scale: int = 0) -> bool:
    for pc in pre_clauses:
        p_s = rewrite_decimal_literals_to_scaled_ints(pc, dec_scale) if dec_scale > 0 else pc
        try:
            if not bool(_eval_concrete_expr(p_s, witness, check_i64_overflow=False)): return False
        except Exception: continue
    return True

BV64_MIN_VAL = -(1 << 63); BV64_MAX_VAL = (1 << 63) - 1
BV128_I64_MIN = z3.BitVecVal(BV64_MIN_VAL, 128); BV128_I64_MAX = z3.BitVecVal(BV64_MAX_VAL, 128)
def _bv_as_signed_int(m: z3.ModelRef, bv: z3.BitVecRef) -> int:
    ev = m.eval(bv, model_completion=True)
    if hasattr(ev, "as_signed_long"): return int(ev.as_signed_long())
    u = int(ev.as_long()); w = bv.size(); return u - (1 << w) if (u & (1 << (w - 1))) else u
def _sext128(bv: z3.BitVecRef) -> z3.BitVecRef:
    w = bv.size(); return bv if w == 128 else (z3.SignExt(128 - w, bv) if w < 128 else z3.Extract(127, 0, bv))

def _bv64_checked_expr(expr_str: str, env: Dict[str, Any]) -> Tuple[z3.BitVecRef, List[Tuple[z3.BoolRef, str]]]:
    tree = parse_safe_python_ast(expr_str, allow_qconst=False, context="BitVec(64) expression")
    emap = {("__AXR_" + k[1:] if k.startswith("%") else k): (v if v.size() == 64 else z3.Extract(63, 0, v)) for k, v in env.items() if isinstance(v, z3.BitVecRef)}
    safety_obs: List[Tuple[z3.BoolRef, str]] = []
    def ev(nd: ast.AST) -> z3.BitVecRef:
        if isinstance(nd, ast.Constant):
            if isinstance(nd.value, bool): return z3.BitVecVal(1 if nd.value else 0, 64)
            if isinstance(nd.value, int):
                if nd.value < INT64_MIN or nd.value > INT64_MAX: raise SMTUnknownError(f"Int64 literal {nd.value} out of bounds")
                return z3.BitVecVal(nd.value, 64)
            raise SMTUnknownError(f"Unsupported literal {nd.value!r}")
        if isinstance(nd, ast.UnaryOp):
            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
                nv = -int(nd.operand.value)
                if nv < INT64_MIN or nv > INT64_MAX: raise SMTUnknownError(f"Int64 literal {nv} out of bounds")
                return z3.BitVecVal(nv, 64)
            inner = ev(nd.operand)
            if isinstance(nd.op, ast.UAdd): return inner
            if isinstance(nd.op, ast.USub): safety_obs.append((z3.BVSNegNoOverflow(inner), f"Int64 unary negation overflow in '{expr_str}'")); return -inner
            if isinstance(nd.op, ast.Invert): return ~inner
            if isinstance(nd.op, ast.Not): return z3.If(ev_bool(nd.operand), z3.BitVecVal(0, 64), z3.BitVecVal(1, 64))
            raise SMTUnknownError(f"Unsupported unary op {type(nd.op).__name__}")
        if isinstance(nd, ast.Name):
            if nd.id in ("True", "False"): return z3.BitVecVal(1 if nd.id == "True" else 0, 64)
            if nd.id not in emap: raise SMTUnknownError(f"Unbound QF_BV symbol '{nd.id}' in '{expr_str}'")
            return emap[nd.id]
        if isinstance(nd, ast.BinOp):
            l, r = ev(nd.left), ev(nd.right)
            if isinstance(nd.op, ast.Add): safety_obs.append((z3.And(z3.BVAddNoOverflow(l, r, True), z3.BVAddNoUnderflow(l, r)), f"Int64 ADD overflow in '{expr_str}'")); return l + r
            if isinstance(nd.op, ast.Sub): safety_obs.append((z3.And(z3.BVSubNoOverflow(l, r), z3.BVSubNoUnderflow(l, r, True)), f"Int64 SUB overflow in '{expr_str}'")); return l - r
            if isinstance(nd.op, ast.Mult): safety_obs.append((z3.And(z3.BVMulNoOverflow(l, r, True), z3.BVMulNoUnderflow(l, r)), f"Int64 MUL overflow in '{expr_str}'")); return l * r
            if isinstance(nd.op, ast.BitAnd): return l & r
            if isinstance(nd.op, ast.BitOr): return l | r
            if isinstance(nd.op, ast.BitXor): return l ^ r
            raise SMTUnknownError(f"Unsupported binary op {type(nd.op).__name__}")
        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("min", "max") and len(nd.args) == 2:
            a, b = ev(nd.args[0]), ev(nd.args[1]); return z3.If(a <= b, a, b) if nd.func.id == "min" else z3.If(a >= b, a, b)
        if isinstance(nd, (ast.Compare, ast.BoolOp)): return z3.If(ev_bool(nd), z3.BitVecVal(1, 64), z3.BitVecVal(0, 64))
        raise SMTUnknownError(f"Unsupported AST node {type(nd).__name__}")
    def ev_bool(nd: ast.AST) -> z3.BoolRef:
        if isinstance(nd, ast.Constant) and isinstance(nd.value, bool): return z3.BoolVal(nd.value)
        if isinstance(nd, ast.Name) and nd.id in ("True", "False"): return z3.BoolVal(nd.id == "True")
        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not): return z3.Not(ev_bool(nd.operand))
        if isinstance(nd, ast.BoolOp): vals = [ev_bool(v) for v in nd.values]; return z3.And(*vals) if isinstance(nd.op, ast.And) else z3.Or(*vals)
        if isinstance(nd, ast.Compare):
            conjs = []; lv = ev(nd.left)
            for op, comp in zip(nd.ops, nd.comparators):
                rv = ev(comp)
                if isinstance(op, ast.Eq): conjs.append(lv == rv)
                elif isinstance(op, ast.NotEq): conjs.append(lv != rv)
                elif isinstance(op, ast.Lt): conjs.append(lv < rv)
                elif isinstance(op, ast.LtE): conjs.append(lv <= rv)
                elif isinstance(op, ast.Gt): conjs.append(lv > rv)
                elif isinstance(op, ast.GtE): conjs.append(lv >= rv)
                else: raise SMTUnknownError(f"Unsupported comparator {type(op).__name__}")
                lv = rv
            return z3.And(*conjs) if len(conjs) > 1 else conjs[0]
        raise SMTUnknownError(f"Non-boolean atom '{type(nd).__name__}'")
    return ev(tree), safety_obs

def _bv64_checked_bool(expr_str: str, env: Dict[str, Any]) -> Tuple[z3.BoolRef, List[Tuple[z3.BoolRef, str]]]:
    tree = parse_safe_python_ast(expr_str, allow_qconst=False, context="BitVec(64) runtime condition")
    safety_obs: List[Tuple[z3.BoolRef, str]] = []
    def ev_b(nd: ast.AST) -> z3.BoolRef:
        if isinstance(nd, ast.Constant) and isinstance(nd.value, bool): return z3.BoolVal(nd.value)
        if isinstance(nd, ast.Name) and nd.id in ("True", "False"): return z3.BoolVal(nd.id == "True")
        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not): return z3.Not(ev_b(nd.operand))
        if isinstance(nd, ast.BoolOp): vals = [ev_b(v) for v in nd.values]; return z3.And(*vals) if isinstance(nd.op, ast.And) else z3.Or(*vals)
        if isinstance(nd, ast.Compare):
            conjs = []; lv, o1 = _bv64_checked_expr(ast.unparse(nd.left).replace("__AXR_", "%"), env); safety_obs.extend(o1)
            for op, comp in zip(nd.ops, nd.comparators):
                rv, o2 = _bv64_checked_expr(ast.unparse(comp).replace("__AXR_", "%"), env); safety_obs.extend(o2)
                if isinstance(op, ast.Eq): conjs.append(lv == rv)
                elif isinstance(op, ast.NotEq): conjs.append(lv != rv)
                elif isinstance(op, ast.Lt): conjs.append(lv < rv)
                elif isinstance(op, ast.LtE): conjs.append(lv <= rv)
                elif isinstance(op, ast.Gt): conjs.append(lv > rv)
                elif isinstance(op, ast.GtE): conjs.append(lv >= rv)
                else: raise SMTUnknownError(f"Unsupported comparator {type(op).__name__}")
                lv = rv
            return z3.And(*conjs) if len(conjs) > 1 else conjs[0]
        raise SMTUnknownError(f"Invalid non-relational boolean atom '{type(nd).__name__}'")
    return ev_b(tree), safety_obs

def _bv128_spec_term(expr_str: str, env: Dict[str, Any]) -> z3.BitVecRef:
    norm_s = re.sub(r"\bOUT\.([A-Za-z_][A-Za-z0-9_]*)\b", r"__AXOUTFIELD_\1", expr_str.strip())
    tree = parse_safe_python_ast(norm_s, allow_qconst=False, context="SPEC BitVec(128) term")
    emap = {("__AXR_" + k[1:] if k.startswith("%") else k): _sext128(v) for k, v in env.items() if isinstance(v, z3.BitVecRef)}
    out_rec = env.get("__rec_OUT")
    def ev128(nd: ast.AST) -> z3.BitVecRef:
        if isinstance(nd, ast.Constant) and isinstance(nd.value, int) and not isinstance(nd.value, bool): return z3.BitVecVal(nd.value, 128)
        if isinstance(nd, ast.UnaryOp):
            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool): return z3.BitVecVal(-int(nd.operand.value), 128)
            inner = ev128(nd.operand)
            if isinstance(nd.op, ast.UAdd): return inner
            if isinstance(nd.op, ast.USub): return -inner
            if isinstance(nd.op, ast.Invert): return ~inner
            raise SMTUnknownError(f"Unsupported SPEC unary op {type(nd.op).__name__}")
        if isinstance(nd, ast.Name):
            if nd.id.startswith("__AXOUTFIELD_"):
                fname = nd.id[len("__AXOUTFIELD_"):]
                if isinstance(out_rec, dict) and fname in out_rec and isinstance(out_rec[fname], z3.BitVecRef): return _sext128(out_rec[fname])
                raise SMTUnknownError(f"Unknown OUT field '{fname}'")
            if nd.id not in emap: raise SMTUnknownError(f"Unbound SPEC symbol '{nd.id}' in '{expr_str}'")
            return emap[nd.id]
        if isinstance(nd, ast.BinOp):
            l, r = ev128(nd.left), ev128(nd.right)
            if isinstance(nd.op, ast.Add): return l + r
            if isinstance(nd.op, ast.Sub): return l - r
            if isinstance(nd.op, ast.Mult): return l * r
            if isinstance(nd.op, ast.BitAnd): return l & r
            if isinstance(nd.op, ast.BitOr): return l | r
            if isinstance(nd.op, ast.BitXor): return l ^ r
            raise SMTUnknownError(f"Unsupported SPEC binary op {type(nd.op).__name__}")
        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("min", "max") and len(nd.args) == 2:
            a, b = ev128(nd.args[0]), ev128(nd.args[1]); return z3.If(a <= b, a, b) if nd.func.id == "min" else z3.If(a >= b, a, b)
        raise SMTUnknownError(f"Unsupported SPEC AST node {type(nd).__name__}")
    return ev128(tree)

def _bv128_spec_bool(expr_str: str, env: Dict[str, Any]) -> z3.BoolRef:
    s = expr_str.strip()
    if "=>" in s:
        lhs_imp, rhs_imp = s.split("=>", 1)
        m_is = re.fullmatch(r"\(?\s*OUT\s+is\s+([A-Za-z_][A-Za-z0-9_]*)\(([A-Za-z_][A-Za-z0-9_]*)\)\s*\)?", lhs_imp.strip())
        if m_is:
            vtag, bind_v = m_is.group(1), m_is.group(2); utag = env.get("__union_OUT_tag"); upay = env.get("__union_OUT_pay", env.get("OUT"))
            if utag is not None and utag != vtag: return z3.BoolVal(True)
            return _bv128_spec_bool(rhs_imp, {**env, bind_v: upay})
        return z3.Implies(_bv128_spec_bool(lhs_imp, env), _bv128_spec_bool(rhs_imp, env))
    norm_s = re.sub(r"\bOUT\.([A-Za-z_][A-Za-z0-9_]*)\b", r"__AXOUTFIELD_\1", s)
    tree = parse_safe_python_ast(norm_s, allow_qconst=False, context="SPEC boolean predicate")
    def ev_b(nd: ast.AST) -> z3.BoolRef:
        if isinstance(nd, ast.Constant) and isinstance(nd.value, bool): return z3.BoolVal(nd.value)
        if isinstance(nd, ast.Name) and nd.id in ("True", "False"): return z3.BoolVal(nd.id == "True")
        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not): return z3.Not(ev_b(nd.operand))
        if isinstance(nd, ast.BoolOp): vals = [ev_b(v) for v in nd.values]; return z3.And(*vals) if isinstance(nd.op, ast.And) else z3.Or(*vals)
        if isinstance(nd, ast.Compare):
            conjs = []; lv = _bv128_spec_term(ast.unparse(nd.left).replace("__AXR_", "%").replace("__AXOUTFIELD_", "OUT."), env)
            for op, comp in zip(nd.ops, nd.comparators):
                rv = _bv128_spec_term(ast.unparse(comp).replace("__AXR_", "%").replace("__AXOUTFIELD_", "OUT."), env)
                if isinstance(op, ast.Eq): conjs.append(lv == rv)
                elif isinstance(op, ast.NotEq): conjs.append(lv != rv)
                elif isinstance(op, ast.Lt): conjs.append(lv < rv)
                elif isinstance(op, ast.LtE): conjs.append(lv <= rv)
                elif isinstance(op, ast.Gt): conjs.append(lv > rv)
                elif isinstance(op, ast.GtE): conjs.append(lv >= rv)
                else: raise SMTUnknownError(f"Unsupported SPEC comparator {type(op).__name__}")
                lv = rv
            return z3.And(*conjs) if len(conjs) > 1 else conjs[0]
        raise SMTUnknownError(f"Non-relational or non-boolean atom '{type(nd).__name__}' rejected in SPEC")
    return ev_b(tree)

def export_smtlib2(node: NodeDecl, type_map: Optional[Dict[str, TypeDecl]] = None, solver: Optional[z3.Solver] = None) -> str:
    type_map = type_map or {}
    hdr = f"; AXIOM-0 Executable Bit-Precise Z3 QF_BV Proof Obligation -- {node.name} ({compute_node_merkle_hash(node)})\n(set-logic QF_BV)\n"
    if solver is not None: return hdr + solver.to_smt2()
    lines = [hdr.rstrip()] + [f"(declare-const {pname} (_ BitVec 64))" for pname, ptype in node.inputs if _is_int_like_type(ptype, type_map)] + ["(check-sat)"]
    return "\n".join(lines) + "\n"

def _check_sat_with_disjunctions(base_constraints: List[Tuple[sp.Expr, str, sp.Expr]], var_names: List[str]) -> Optional[Dict[str, int]]:
    s = z3.SolverFor("QF_BV"); s.set("timeout", Z3_OBLIGATION_TIMEOUT_MS)
    bv_vars = {v: z3.BitVec(v, 64) for v in var_names}
    def sym_to_bv128(e: sp.Expr) -> z3.BitVecRef:
        if e.is_Integer:
            val = int(e)
            if val < -(1 << 127) or val > (1 << 127) - 1: raise SMTUnknownError(f"Integer literal overflow: {val}")
            return z3.BitVecVal(val, 128)
        if e.is_Symbol:
            if e.name not in bv_vars: bv_vars[e.name] = z3.BitVec(e.name, 64)
            return z3.SignExt(64, bv_vars[e.name])
        if e.is_Add:
            acc = sym_to_bv128(e.args[0])
            for a in e.args[1:]: acc = acc + sym_to_bv128(a)
            return acc
        if e.is_Mul:
            if len([a for a in e.args if not a.is_Integer]) > 1: raise SMTUnknownError(f"Non-linear constraint '{e}'")
            acc = sym_to_bv128(e.args[0])
            for a in e.args[1:]: acc = acc * sym_to_bv128(a)
            return acc
        raise SMTUnknownError(f"Unsupported step-check term: {e}")
    for lhs, op, rhs in base_constraints:
        diff = sp.expand(lhs - rhs)
        if diff.free_symbols:
            try:
                if sp.Poly(diff, *sorted(diff.free_symbols, key=lambda x: x.name)).total_degree() > 1: raise SMTUnknownError(f"Non-linear: {diff}")
            except SMTUnknownError: raise
            except Exception as exc: raise SMTUnknownError(f"Non-polynomial: {exc}")
        lz, rz = sym_to_bv128(sp.expand(lhs)), sym_to_bv128(sp.expand(rhs))
        if op == "<=": s.add(lz <= rz)
        elif op == "<": s.add(lz < rz)
        elif op == ">=": s.add(lz >= rz)
        elif op == ">": s.add(lz > rz)
        elif op == "==": s.add(lz == rz)
        elif op == "!=": s.add(lz != rz)
        else: raise SMTUnknownError(f"Unsupported op '{op}'")
    st = s.check()
    if st == z3.unsat: return None
    if st == z3.sat: m = s.model(); return {nm: _bv_as_signed_int(m, zv) for nm, zv in bv_vars.items()}
    raise SMTUnknownError(f"Z3 QF_BV unknown/timeout: {s.reason_unknown()}")

class _CapsuleZ3Prover:
    def __init__(self, int_vars: List[str], pre_clauses: List[str], dec_scale: int = 0):
        self.t0 = time.perf_counter(); self.int_vars = list(int_vars)
        self.param_bvs = {v: z3.BitVec(v, 64) for v in int_vars}
        self.pre_clauses = list(pre_clauses); self.dec_scale = dec_scale
        self.obligations = 0; self.last_solver: Optional[z3.Solver] = None; self._fresh_id = 0
        self._oracle_seq = 0
    def fresh_bv64(self, prefix: str) -> z3.BitVecRef:
        self._fresh_id += 1; return z3.BitVec(f"{prefix}_{self._fresh_id}", 64)
    def _remaining_timeout_ms(self) -> int:
        rem_cap = Z3_CAPSULE_TIMEOUT_MS - int((time.perf_counter() - self.t0) * 1000.0)
        if rem_cap <= 0: raise SMTTimeoutError(f"Exceeded capsule Z3 timeout ceiling ({Z3_CAPSULE_TIMEOUT_MS} ms)")
        return min(Z3_OBLIGATION_TIMEOUT_MS, max(1, rem_cap))
    def check_sat(self, hyps: List[z3.BoolRef], extra: Optional[z3.BoolRef] = None, extra_vars: Optional[Dict[str, z3.BitVecRef]] = None) -> Optional[Tuple[Dict[str, int], z3.ModelRef]]:
        sink = ORACLE_OBLIGATION_SINK.get()
        t_ms = self._remaining_timeout_ms(); s = z3.SolverFor("QF_BV")
        if sink is not None:
            cfg = sink.get("config") or {}
            rem_cap = Z3_CAPSULE_TIMEOUT_MS - int((time.perf_counter() - self.t0) * 1000.0)
            if rem_cap <= 0: raise SMTTimeoutError(f"Exceeded capsule Z3 timeout ceiling ({Z3_CAPSULE_TIMEOUT_MS} ms)")
            t_ms = min(int(cfg.get("timeout_ms", 3000)), rem_cap)
            s.set("random_seed", int(cfg.get("random_seed", 0)))
            s.set("rlimit", int(cfg.get("rlimit", 200000)))
        s.set("timeout", t_ms)
        for h in hyps: s.add(h)
        if extra is not None: s.add(extra)
        _smt2_sha = None
        if sink is not None:
            _cfg = sink.get("config") or {}
            _script = re.sub(r"\(set-option :timeout \d+\)",
                             f"(set-option :timeout {int(_cfg.get('timeout_ms', 3000))})",
                             s.to_smt2())
            _script = re.sub(r"\(set-option :rlimit \d+\)",
                             f"(set-option :rlimit {int(_cfg.get('rlimit', 200000))})",
                             _script)
            _smt2_sha = hashlib.sha256(_script.encode("utf-8")).hexdigest()
        self.obligations += 1; self.last_solver = s; st = s.check()
        if sink is not None:
            _res = "sat" if st == z3.sat else ("unsat" if st == z3.unsat else "unknown")
            sink["records"].append({
                "seq": self._oracle_seq,
                "node": sink.get("node"),
                "kind": "pre_sat" if self._oracle_seq == 0 else "query",
                "smt2_sha256": _smt2_sha,
                "params": {"timeout_ms": int((sink.get("config") or {}).get("timeout_ms", 3000)),
                           "rlimit": int((sink.get("config") or {}).get("rlimit", 200000)),
                           "random_seed": int((sink.get("config") or {}).get("random_seed", 0)),
                           "logic": "QF_BV"},
                "result": _res,
                "reason": (s.reason_unknown() or None) if _res == "unknown" else None,
            })
            self._oracle_seq += 1
        if (time.perf_counter() - self.t0) * 1000.0 > Z3_CAPSULE_TIMEOUT_MS: raise SMTTimeoutError(f"Exceeded capsule Z3 timeout ceiling ({Z3_CAPSULE_TIMEOUT_MS} ms)")
        if st == z3.unsat: return None
        if st == z3.sat:
            m = s.model(); wit = {nm: _bv_as_signed_int(m, self.param_bvs[nm]) for nm in self.int_vars}
            if not _validate_concrete_witness_satisfies_pre(wit, self.pre_clauses, self.dec_scale): raise SMTUnknownError(f"Z3 model witness {wit} failed concrete PRE validation")
            if extra_vars:
                for k, bv in extra_vars.items(): wit[k] = _bv_as_signed_int(m, bv)
            return wit, m
        raise SMTTimeoutError(f"Z3 QF_BV returned unknown ({s.reason_unknown()}) within {t_ms} ms")

def _execute_qfbv_capsule(node, prover, type_map, hole_map, node_map, proved_nodes, target_kind, engine_name, node_hash, profile):
    theory = _node_theory_kind(node, profile); dec_scale = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
    dec_factor = 10 ** dec_scale if dec_scale > 0 else 1
    has_self_rec = any(i2.op == "CALL" and i2.args.split()[0] == node.name for i2 in node.body)
    def prep(e: str) -> str: return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if dec_scale > 0 else e

    base_env: Dict[str, Any] = dict(prover.param_bvs)
    pre_hyps = [_bv128_spec_bool(prep(p), base_env) for p in prover.pre_clauses]
    if prover.check_sat(pre_hyps) is None:
        return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED ({engine_name})\nVIOLATED: PRE: is unsatisfiable", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), False

    rec_rank_str = None; fuel_max = parse_steps_budget(node.budget)
    if has_self_rec:
        if fuel_max is None or fuel_max < 1: raise SMTUnknownError("Self-recursive capsule requires BUDGET: [Steps<=N]")
        if not node.spec.decreases: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_TERMINATION_DECREASES_REQUIRED ({engine_name})", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), False
        rec_rank_str = prep(node.spec.decreases[0])
        bad_bound = prover.check_sat(pre_hyps, z3.UGT(_bv128_spec_term(rec_rank_str, base_env), z3.BitVecVal(fuel_max, 128)))
        if bad_bound is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_RECURSION_FUEL_BOUND_CHECK ({engine_name})\nWITNESS:  {bad_bound[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), False

    paths = [(dict(base_env), list(pre_hyps))]; exit_paths = []; inv_consumed_by_loop = False
    def _fail_safety(stage, msg, reg_desc, wit, reg_id=None):
        cw = {k: wit[k] for k in prover.int_vars if k in wit}
        return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    {stage} ({engine_name})\nVIOLATED: {msg}\nAT_REG:   {reg_desc}\nWITNESS:  {cw}\nFAULT_SLICE: {compute_fault_slice(node, reg_id)}\nPINNED_TEST: {auto_pin_witness_test(node, cw, stage)}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED)
    def _verify_safety_obs(hyps, obs, reg_desc, reg_id=None):
        for ok_cond, reason in obs:
            hit = prover.check_sat(hyps, z3.Not(ok_cond))
            if hit is not None: return _fail_safety("SMT_ARITH_OVERFLOW_CHECK", reason, reg_desc, hit[0], reg_id)
        return None

    for instr in node.body:
        op, args = instr.op, instr.args.strip(); reg_desc = f"{instr.reg} = {op} {args}"; new_paths = []
        for env, hyps in paths:
            if op == "GUARD":
                cond_raw, else_raw = args.split("ELSE", 1)
                c_bool, c_obs = _bv64_checked_bool(prep(cond_raw.strip()), env)
                err_r = _verify_safety_obs(hyps, c_obs, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                et = else_raw.strip(); rt = et[4:].strip() if et.startswith("RET ") else et
                if has_self_rec and not any(rt.startswith(kw) for kw in ("Err", "Rejected", "Escalated")):
                    neg_hyps = hyps + [z3.Not(c_bool)]
                    if prover.check_sat(neg_hyps) is not None:
                        eb_val, eb_obs = _bv64_checked_expr(prep(rt), env)
                        err_eb = _verify_safety_obs(neg_hyps, eb_obs, reg_desc, instr.reg)
                        if err_eb is not None: return [], err_eb, inv_consumed_by_loop
                        exit_paths.append((dict(env), neg_hyps, eb_val))
                env2 = dict(env); env2[instr.reg] = z3.BitVecVal(1, 64); new_paths.append((env2, hyps + [c_bool]))
            elif op == "CONST":
                env2 = dict(env); p_a = prep(args)
                if p_a.startswith('"') and p_a.endswith('"'): sval = p_a[1:-1]; env2[f"__str_{instr.reg}"] = sval; env2[instr.reg] = z3.BitVecVal(len(sval.encode("utf-8")), 64)
                else:
                    bv_c, c_obs = _bv64_checked_expr(p_a, env)
                    err_r = _verify_safety_obs(hyps, c_obs, reg_desc, instr.reg)
                    if err_r is not None: return [], err_r, inv_consumed_by_loop
                    env2[instr.reg] = bv_c
                new_paths.append((env2, hyps))
            elif op == "VAL":
                bv_v, v_obs = _bv64_checked_expr(prep(args), env)
                err_r = _verify_safety_obs(hyps, v_obs, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                env2 = dict(env); env2[instr.reg] = bv_v; new_paths.append((env2, hyps))
            elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB", "STATE_DELTA"):
                toks = [t.strip() for t in args.strip("[]").split(",")]
                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                if op in ("ADD", "DADD", "STATE_DELTA"): ok_op = z3.And(z3.BVAddNoOverflow(a, b, True), z3.BVAddNoUnderflow(a, b)); res_bv = a + b
                elif op in ("SUB", "DSUB"): ok_op = z3.And(z3.BVSubNoOverflow(a, b), z3.BVSubNoUnderflow(a, b, True)); res_bv = a - b
                else: ok_op = z3.And(z3.BVMulNoOverflow(a, b, True), z3.BVMulNoUnderflow(a, b)); res_bv = a * b
                hit = prover.check_sat(hyps, z3.Not(ok_op))
                if hit is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", f"Int64 {op} overflow reachable (trap 1005)", reg_desc, hit[0], instr.reg), inv_consumed_by_loop
                env2 = dict(env); env2[instr.reg] = res_bv; new_paths.append((env2, hyps))
            elif op == "DIV":
                toks = [t.strip() for t in args.strip("[]").split(",")]
                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                hit_d0 = prover.check_sat(hyps, b == z3.BitVecVal(0, 64))
                if hit_d0 is not None:
                    cw = {k: hit_d0[0][k] for k in prover.int_vars if k in hit_d0[0]}
                    return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_TOTAL_DIV_CHECK ({engine_name})\nVIOLATED: TotalFlow DIV safety -> ({toks[1]} != 0)\nAT_REG:   {reg_desc}\nWITNESS:  {cw}\nFAULT_SLICE: {compute_fault_slice(node, instr.reg)}\nSUGGESTED_EDIT_OP: add_guard({node.name}, before={instr.reg}, cond=\"{toks[1]} != 0\", else_ret=\"Rejected(0)\")\nPINNED_TEST: {auto_pin_witness_test(node, cw, 'DIV_BY_ZERO')}\nREPAIR_HOLE:\n  ?hole #guard_nonzero_{instr.reg.lstrip('%')}\n    IN:   [{toks[1]}: Int64]\n    MUST: GUARD ({toks[1]} != 0) ELSE RET Rejected(0)", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                hit_ov = prover.check_sat(hyps, z3.Not(z3.BVSDivNoOverflow(a, b)))
                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", "Int64 DIV overflow (INT64_MIN / -1, trap 1005)", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
                env2 = dict(env); env2[instr.reg] = a / b; new_paths.append((env2, hyps))
            elif op == "DMUL":
                toks = [t.strip() for t in args.strip("[]").split(",")]
                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                prod128 = z3.SignExt(64, a) * z3.SignExt(64, b)
                lo_prod = z3.BitVecVal(BV64_MIN_VAL * dec_factor - (dec_factor - 1), 128); hi_prod = z3.BitVecVal(BV64_MAX_VAL * dec_factor + (dec_factor - 1), 128)
                hit_ov = prover.check_sat(hyps, z3.Or(prod128 < lo_prod, prod128 > hi_prod))
                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", f"Decimal<{dec_scale}> DMUL quotient overflows Int64", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
                q64 = prover.fresh_bv64(f"dmul_{instr.reg.lstrip('%')}"); d128 = z3.BitVecVal(dec_factor, 128); r128 = prod128 - z3.SignExt(64, q64) * d128
                div_ax = z3.And(z3.Implies(prod128 >= 0, z3.And(r128 >= 0, r128 < d128)), z3.Implies(prod128 < 0, z3.And(r128 <= 0, r128 > -d128)))
                env2 = dict(env); env2[instr.reg] = q64; new_paths.append((env2, hyps + [div_ax]))
            elif op == "DDIV":
                toks = [t.strip() for t in args.strip("[]").split(",")]
                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                hit_d0 = prover.check_sat(hyps, b == z3.BitVecVal(0, 64))
                if hit_d0 is not None: return [], _fail_safety("SMT_TOTAL_DIV_CHECK", f"Decimal<{dec_scale}> DDIV by zero", reg_desc, hit_d0[0], instr.reg), inv_consumed_by_loop
                num128 = z3.SignExt(64, a) * z3.BitVecVal(dec_factor, 128); b128 = z3.SignExt(64, b)
                abs_b = z3.If(b128 >= 0, b128, -b128); b_sh63 = b128 << 63; min_b = -b_sh63; max_b = b_sh63 - b128
                ov_pos = z3.And(b128 > 0, z3.Or(num128 < min_b - (b128 - 1), num128 > max_b + (b128 - 1)))
                ov_neg = z3.And(b128 < 0, z3.Or(num128 > min_b + (abs_b - 1), num128 < max_b - (abs_b - 1)))
                hit_ov = prover.check_sat(hyps, z3.Or(ov_pos, ov_neg))
                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", f"Decimal<{dec_scale}> DDIV quotient overflows Int64", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
                q64 = prover.fresh_bv64(f"ddiv_{instr.reg.lstrip('%')}"); q128_s = z3.SignExt(64, q64)
                if z3.is_bv_value(b):
                    r128 = num128 - q128_s * b128
                    div_ax = z3.And(z3.Implies(num128 >= 0, z3.And(r128 >= 0, r128 < abs_b)), z3.Implies(num128 < 0, z3.And(r128 <= 0, r128 > -abs_b)))
                else:
                    div_ax = z3.And(z3.Implies(z3.And(num128 >= 0, b128 > 0), z3.And(q128_s >= 0, q128_s <= num128)), z3.Implies(z3.And(num128 <= 0, b128 < 0), z3.And(q128_s >= 0, q128_s <= -num128)), z3.Implies(z3.And(num128 >= 0, b128 < 0), z3.And(q128_s <= 0, q128_s >= -num128)), z3.Implies(z3.And(num128 <= 0, b128 > 0), z3.And(q128_s <= 0, q128_s >= num128)))
                env2 = dict(env); env2[instr.reg] = q64; new_paths.append((env2, hyps + [div_ax]))
            elif op in ("EQ", "LT", "GT"):
                toks = [t.strip() for t in args.strip("[]").split(",")]; a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                env2 = dict(env); env2[instr.reg] = z3.If((a == b) if op == "EQ" else ((a < b) if op == "LT" else (a > b)), z3.BitVecVal(1, 64), z3.BitVecVal(0, 64)); new_paths.append((env2, hyps))
            elif op == "BV_TO_INT":
                a, oa = _bv64_checked_expr(prep(args.strip("[]").strip()), env)
                err_r = _verify_safety_obs(hyps, oa, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                env2 = dict(env); env2[instr.reg] = a; new_paths.append((env2, hyps))
            elif op == "INT_TO_DEC":
                parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]; sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
                a, oa = _bv64_checked_expr(parts_d[0], env)
                err_r = _verify_safety_obs(hyps, oa, reg_desc, instr.reg)
                if err_r is not None: return [], err_r, inv_consumed_by_loop
                scaled128 = z3.SignExt(64, a) * z3.BitVecVal(10 ** sc_d, 128)
                hit_ov = prover.check_sat(hyps, z3.Or(scaled128 < BV128_I64_MIN, scaled128 > BV128_I64_MAX))
                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", f"INT_TO_DEC scale {sc_d} overflows Int64", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
                env2 = dict(env); env2[instr.reg] = z3.Extract(63, 0, scaled128); new_paths.append((env2, hyps))
            elif op == "LOOP":
                lp = parse_loop_args(args)
                if lp is None or fuel_max is None or fuel_max < 1: raise SMTUnknownError("LOOP missing valid BUDGET: [Steps<=N]")
                state_names = [k for k, _ in lp.inits]
                inv_for_loop = [c for c in node.spec.inv if any(re.search(rf"\b{re.escape(sn)}\b", c) for sn in state_names)]
                if fuel_max > 32 and (not inv_for_loop or not node.spec.decreases):
                    return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_DECREASES_REQUIRED ({engine_name})", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                if inv_for_loop and (node.spec.decreases or fuel_max > 32):
                    inv_consumed_by_loop = True; init_env = dict(env)
                    for sn, sinit in lp.inits:
                        ibv, iobs = _bv64_checked_expr(prep(sinit), env)
                        err_i = _verify_safety_obs(hyps, iobs, reg_desc, instr.reg)
                        if err_i is not None: return [], err_i, True
                        init_env[sn] = ibv
                    for ic, inv_raw in enumerate(inv_for_loop):
                        hit_b = prover.check_sat(hyps, z3.Not(_bv128_spec_bool(prep(inv_raw), init_env)))
                        if hit_b is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_INV_BASE_CHECK\nWITNESS:  {hit_b[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), True
                    dec_expr_s = prep(node.spec.decreases[0]); d_init = _bv128_spec_term(dec_expr_s, init_env)
                    c_init, c_init_obs = _bv64_checked_bool(prep(lp.cond), init_env)
                    err_ci = _verify_safety_obs(hyps, c_init_obs, reg_desc, instr.reg)
                    if err_ci is not None: return [], err_ci, True
                    hit_db = prover.check_sat(hyps + [c_init], z3.Or(d_init < z3.BitVecVal(0, 128), d_init > z3.BitVecVal(fuel_max, 128)))
                    if hit_db is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_DECREASES_BOUND_CHECK\nWITNESS:  {hit_db[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), True
                    sym_state = {sn: prover.fresh_bv64(f"lp_{sn}") for sn in state_names}; loop_env = {**env, **sym_state}
                    inv_hyps = [_bv128_spec_bool(prep(ir), loop_env) for ir in inv_for_loop]
                    cond_b, cond_obs = _bv64_checked_bool(prep(lp.cond), loop_env)
                    err_co = _verify_safety_obs(hyps + inv_hyps, cond_obs, reg_desc, instr.reg)
                    if err_co is not None: return [], err_co, True
                    step_hyps = hyps + inv_hyps + [cond_b]; step_env = dict(loop_env)
                    for sn, snext in lp.steps:
                        nbv, nobs = _bv64_checked_expr(prep(snext), loop_env)
                        err_no = _verify_safety_obs(step_hyps, nobs, reg_desc, instr.reg)
                        if err_no is not None: return [], err_no, True
                        step_env[sn] = nbv
                    for ic, inv_raw in enumerate(inv_for_loop):
                        hit_s = prover.check_sat(step_hyps, z3.Not(_bv128_spec_bool(prep(inv_raw), step_env)), extra_vars=sym_state)
                        if hit_s is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_INV_STEP_CHECK\nWITNESS:  {hit_s[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), True
                    d_cur = _bv128_spec_term(dec_expr_s, loop_env); d_nxt = _bv128_spec_term(dec_expr_s, step_env)
                    hit_dec = prover.check_sat(step_hyps, z3.Not(z3.And(d_cur > z3.BitVecVal(0, 128), d_nxt >= z3.BitVecVal(0, 128), d_nxt < d_cur)), extra_vars=sym_state)
                    if hit_dec is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_DECREASES_STEP_CHECK\nWITNESS:  {hit_dec[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), True
                    exit_hyps = hyps + inv_hyps + [z3.Not(cond_b)]
                    ybv, yobs = _bv64_checked_expr(prep(lp.yield_expr), loop_env)
                    err_yo = _verify_safety_obs(exit_hyps, yobs, reg_desc, instr.reg)
                    if err_yo is not None: return [], err_yo, True
                    env2 = dict(env); env2[instr.reg] = ybv; new_paths.append((env2, exit_hyps))
                else:
                    if inv_for_loop: inv_consumed_by_loop = True
                    cur_state = {}
                    for sn, sinit in lp.inits:
                        ibv, iobs = _bv64_checked_expr(prep(sinit), env)
                        err_i = _verify_safety_obs(hyps, iobs, reg_desc, instr.reg)
                        if err_i is not None: return [], err_i, inv_consumed_by_loop
                        cur_state[sn] = ibv
                    cur_hyps = list(hyps)
                    for step_i in range(fuel_max + 1):
                        le = {**env, **cur_state}
                        for ic, inv_raw in enumerate(inv_for_loop):
                            hit_ui = prover.check_sat(cur_hyps, z3.Not(_bv128_spec_bool(prep(inv_raw), le)))
                            if hit_ui is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_INV_UNROLL_CHECK\nWITNESS:  {hit_ui[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), True
                        cb, cobs = _bv64_checked_bool(prep(lp.cond), le)
                        err_c = _verify_safety_obs(cur_hyps, cobs, reg_desc, instr.reg)
                        if err_c is not None: return [], err_c, inv_consumed_by_loop
                        ex_hyps = cur_hyps + [z3.Not(cb)]
                        if prover.check_sat(ex_hyps) is not None:
                            ybv, yobs = _bv64_checked_expr(prep(lp.yield_expr), le)
                            err_y = _verify_safety_obs(ex_hyps, yobs, reg_desc, instr.reg)
                            if err_y is not None: return [], err_y, inv_consumed_by_loop
                            env_ex = dict(env); env_ex[instr.reg] = ybv; new_paths.append((env_ex, ex_hyps))
                        cont_hyps = cur_hyps + [cb]; hit_cont = prover.check_sat(cont_hyps)
                        if hit_cont is None: break
                        if step_i == fuel_max:
                            cw = {k: hit_cont[0][k] for k in prover.int_vars if k in hit_cont[0]}
                            return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_FUEL_EXHAUSTION_CHECK ({engine_name})\nWITNESS:  {cw}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                        nxt_state = {}
                        for sn, snext in lp.steps:
                            nbv, nobs = _bv64_checked_expr(prep(snext), le)
                            err_n = _verify_safety_obs(cont_hyps, nobs, reg_desc, instr.reg)
                            if err_n is not None: return [], err_n, inv_consumed_by_loop
                            nxt_state[sn] = nbv
                        cur_state = nxt_state; cur_hyps = cont_hyps
            elif op == "CONSTRUCT":
                m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$", args)
                m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", args); env2 = dict(env)
                if m_u:
                    if m_u.group(3) and m_u.group(3).strip():
                        pay, pobs = _bv64_checked_expr(prep(m_u.group(3)), env)
                        err_p = _verify_safety_obs(hyps, pobs, reg_desc, instr.reg)
                        if err_p is not None: return [], err_p, inv_consumed_by_loop
                    else: pay = z3.BitVecVal(0, 64)
                    env2[f"__union_{instr.reg}"] = (m_u.group(2), pay); env2[instr.reg] = pay
                elif m_rec:
                    rmap = {}
                    for kv in m_rec.group(2).split(","):
                        if ":" in kv:
                            fk, fv = kv.split(":", 1); fk, fv = fk.strip(), fv.strip()
                            if f"__rec_{fv}" in env: rmap[fk] = env[f"__rec_{fv}"]
                            elif fv.startswith('"') and fv.endswith('"'): rmap[fk] = ("__STR__", fv[1:-1])
                            else:
                                try:
                                    fbv, fobs = _bv64_checked_expr(prep(fv), env)
                                    err_f = _verify_safety_obs(hyps, fobs, reg_desc, instr.reg)
                                    if err_f is not None: return [], err_f, inv_consumed_by_loop
                                    rmap[fk] = fbv
                                except SMTUnknownError: rmap[fk] = prover.fresh_bv64(f"fld_{fk}")
                    env2[f"__rec_{instr.reg}"] = rmap
                    env2[instr.reg] = next((v for v in rmap.values() if isinstance(v, z3.BitVecRef)), prover.fresh_bv64("rec"))
                elif args.startswith("Map["):
                    inner = args[args.find("[") + 1 : args.rfind("]")]; md = {}
                    for kv in inner.split(","):
                        if ":" in kv:
                            mk, mv = kv.split(":", 1); vbv, vobs = _bv64_checked_expr(prep(mv.strip()), env)
                            err_m = _verify_safety_obs(hyps, vobs, reg_desc, instr.reg)
                            if err_m is not None: return [], err_m, inv_consumed_by_loop
                            md[mk.strip()] = vbv
                    env2[f"__map_{instr.reg}"] = md; env2[instr.reg] = z3.BitVecVal(len(md), 64)
                elif not args.startswith("Fill"):
                    inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else args; sl_items = []
                    for e_it in inner.split(","):
                        if e_it.strip():
                            ebv, eobs = _bv64_checked_expr(prep(e_it.strip()), env)
                            err_e = _verify_safety_obs(hyps, eobs, reg_desc, instr.reg)
                            if err_e is not None: return [], err_e, inv_consumed_by_loop
                            sl_items.append(ebv)
                    env2[f"__slice_{instr.reg}"] = sl_items; env2[instr.reg] = z3.BitVecVal(len(sl_items), 64)
                else: env2[instr.reg] = prover.fresh_bv64("fill")
                new_paths.append((env2, hyps))
            elif op == "PROJECT":
                toks = [t.strip() for t in args.strip("[]").split(",")]; env2 = dict(env)
                rec, sl = env.get(f"__rec_{toks[0]}"), env.get(f"__slice_{toks[0]}")
                if isinstance(rec, dict) and toks[1] in rec:
                    val_f = rec[toks[1]]
                    if isinstance(val_f, dict): env2[f"__rec_{instr.reg}"] = val_f; env2[instr.reg] = next((v for v in val_f.values() if isinstance(v, z3.BitVecRef)), prover.fresh_bv64("rec"))
                    elif isinstance(val_f, tuple) and val_f[0] == "__STR__": env2[f"__str_{instr.reg}"] = val_f[1]; env2[instr.reg] = z3.BitVecVal(len(val_f[1].encode("utf-8")), 64)
                    else: env2[instr.reg] = val_f
                elif isinstance(sl, list) and toks[1].isdigit() and int(toks[1]) < len(sl): env2[instr.reg] = sl[int(toks[1])]
                else: env2[instr.reg] = prover.fresh_bv64("proj")
                new_paths.append((env2, hyps))
            elif op == "MATCH":
                tgt_r, arms = parse_match_arms(args); u_val = env.get(f"__union_{tgt_r}")
                if isinstance(u_val, tuple) and arms:
                    vtag, vpay = u_val; matched = False
                    for pat, bv, aexpr in arms:
                        if pat == vtag or pat == "_":
                            le = dict(env)
                            if bv: le[bv] = vpay
                            abv, aobs = _bv64_checked_expr(prep(aexpr), le)
                            err_a = _verify_safety_obs(hyps, aobs, reg_desc, instr.reg)
                            if err_a is not None: return [], err_a, inv_consumed_by_loop
                            env2 = dict(env); env2[instr.reg] = abv; new_paths.append((env2, hyps)); matched = True; break
                    if not matched: env2 = dict(env); env2[instr.reg] = prover.fresh_bv64("match"); new_paths.append((env2, hyps))
                elif arms:
                    for pat, bv, aexpr in arms:
                        le = dict(env)
                        if bv: le[bv] = prover.fresh_bv64(f"arm_{bv}")
                        abv, aobs = _bv64_checked_expr(prep(aexpr), le)
                        err_a = _verify_safety_obs(hyps, aobs, reg_desc, instr.reg)
                        if err_a is not None: return [], err_a, inv_consumed_by_loop
                        env2 = dict(env); env2[instr.reg] = abv; new_paths.append((env2, list(hyps)))
                else: env2 = dict(env); env2[instr.reg] = prover.fresh_bv64("match"); new_paths.append((env2, hyps))
            elif op in ("HOLE", "CALL", "SPAWN") and args.split()[0].startswith("#"):
                parts_c = args.split(None, 1); c_name = parts_c[0].strip()
                raw_args = parts_c[1].strip() if len(parts_c) > 1 else "[]"
                inner_c = raw_args[raw_args.find("[") + 1 : raw_args.rfind("]")] if "[" in raw_args else raw_args
                call_exprs = []
                for x in inner_c.split(","):
                    if x.strip():
                        cbv, cobs = _bv64_checked_expr(prep(x.strip()), env)
                        err_c = _verify_safety_obs(hyps, cobs, reg_desc, instr.reg)
                        if err_c is not None: return [], err_c, inv_consumed_by_loop
                        call_exprs.append(cbv)
                c_sym = prover.fresh_bv64(f"{op.lower()}_{instr.reg.lstrip('%')}")
                env2 = dict(env); hyps2 = list(hyps); env2[instr.reg] = c_sym
                callee = hole_map.get(c_name) if op == "HOLE" else node_map.get(c_name)
                if callee is not None:
                    if callee.proof_tier != DeclaredTier.SMT_PROVED or (op != "HOLE" and c_name != node.name and proved_nodes is not None and c_name not in proved_nodes):
                        return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_ASSUME_GUARANTEE_TIER_CHECK ({engine_name})", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                    scalar_c_params = [(hp, ht) for hp, ht in callee.inputs if not ht.startswith("@cap#") and "Str" not in ht]
                    c_env = {hp: call_exprs[i] for i, (hp, _) in enumerate(scalar_c_params) if i < len(call_exprs)}
                    c_pres = list(callee.spec.pre)
                    for hp, ht in callee.inputs:
                        hbt = ht.split("<", 1)[0].strip()
                        if hbt in type_map: c_pres.extend(re.sub(r"\bself\b", hp, r) for r in type_map[hbt].rules)
                    c_dec_sc = get_node_decimal_scale(callee) if effective_domain(callee, profile) == "@finance" else 0
                    c_prep = (lambda e, _s=c_dec_sc: rewrite_decimal_literals_to_scaled_ints(e, _s)) if c_dec_sc > 0 else prep
                    stg_pre = "SMT_SPAWN_PRE_CHECK" if op == "SPAWN" else ("SMT_HOLE_PRE_CHECK" if op == "HOLE" else "SMT_NODE_CALL_PRE_CHECK")
                    _site_sink = CALL_SITE_SINK.get()
                    _ob_sink = ORACLE_OBLIGATION_SINK.get()
                    _site_meta = None
                    if _site_sink is not None:
                        _body_idx = next((_i for _i, _ins in enumerate(node.body) if _ins.reg == instr.reg), -1)
                        _call_idx = sum(1 for _ins in node.body[:_body_idx] if _ins.op == op) if _body_idx >= 0 else 0
                        _arg_texts = [x.strip() for x in inner_c.split(",") if x.strip()]
                        try:
                            _hyps_sexpr = z3.And(*hyps).sexpr() if hyps else "true"
                        except Exception:
                            _hyps_sexpr = ""
                        _site_meta = {
                            "op": op, "caller": node.name, "caller_node_hash": node_hash,
                            "callee": c_name,
                            "callee_node_hash": compute_node_merkle_hash(callee),
                            "reg": instr.reg, "body_index": _body_idx, "call_index": _call_idx,
                            "args": [{"param": (scalar_c_params[_i][0] if _i < len(scalar_c_params) else None),
                                      "type": (scalar_c_params[_i][1] if _i < len(scalar_c_params) else None),
                                      "expr": (_arg_texts[_i] if _i < len(_arg_texts) else None),
                                      "term_sha256": hashlib.sha256(call_exprs[_i].sexpr().encode()).hexdigest() if _i < len(call_exprs) else None}
                                     for _i in range(max(len(call_exprs), len(scalar_c_params)))],
                            "hyps_count": len(hyps),
                            "hyps_sha256": hashlib.sha256(_hyps_sexpr.encode()).hexdigest(),
                        }
                        _site_sink["records"].append({**_site_meta, "clause": None, "result": "visited", "seq": None, "smt2_sha256": None, "params": {}, "reason": None, "witness": None})
                    for h_pre in c_pres:
                        try:
                            hit_pre = prover.check_sat(hyps, z3.Not(_bv128_spec_bool(c_prep(h_pre), c_env)))
                        except Exception:
                            if _site_sink is not None and _site_meta is not None:
                                _site_sink["records"].append({**_site_meta, "clause": h_pre, "result": "unknown", "seq": None, "smt2_sha256": None, "params": dict((_ob_sink.get("config") or {})) if _ob_sink else {}, "reason": "exception", "witness": None})
                            raise
                        if _site_sink is not None and _site_meta is not None:
                            _rec = _ob_sink["records"][-1] if _ob_sink is not None and _ob_sink["records"] else {}
                            _canon = _canonical_assert_digest(prover.last_solver.to_smt2()) if prover.last_solver is not None else None
                            _site_sink["records"].append({**_site_meta, "clause": h_pre, "result": ("sat" if hit_pre is not None else "unsat"), "seq": _rec.get("seq"), "smt2_sha256": _rec.get("smt2_sha256"), "smt2_canonical_sha256": _canon, "params": _rec.get("params") or {}, "reason": _rec.get("reason"), "witness": hit_pre[0] if hit_pre is not None else None})
                        if hit_pre is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    {stg_pre} ({engine_name})\nWITNESS:  {hit_pre[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                    if c_name == node.name and rec_rank_str is not None:
                        r_caller = _bv128_spec_term(rec_rank_str, env); r_callee = _bv128_spec_term(rec_rank_str, c_env)
                        hit_rd = prover.check_sat(hyps, z3.Not(z3.And(r_caller > z3.BitVecVal(0, 128), r_callee >= z3.BitVecVal(0, 128), r_callee < r_caller)))
                        if hit_rd is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_RECURSION_DECREASES_CHECK\nWITNESS:  {hit_rd[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                    c_posts = list(callee.spec.post); c_obt = callee.out_type.split("<", 1)[0].strip()
                    if c_obt in type_map: c_posts.extend(re.sub(r"\bself\b", "OUT", r) for r in type_map[c_obt].rules)
                    t_post_bools = []
                    for h_post in c_posts:
                        out_v, prop_s = "OUT", c_prep(h_post)
                        if "=>" in prop_s:
                            lh, rh = prop_s.split("=>", 1); mb = re.search(r"\(([A-Za-z_][A-Za-z0-9_]*)\)", lh)
                            if mb: out_v = mb.group(1)
                            prop_s = rh.strip()
                        t_post_bools.append(_bv128_spec_bool(prop_s, {**c_env, "OUT": c_sym, out_v: c_sym}))
                    if op == "SPAWN": env2[f"__task_posts_{instr.reg}"] = t_post_bools
                    else: hyps2.extend(t_post_bools)
                new_paths.append((env2, hyps2))
            elif op == "AWAIT":
                t_ref = args.strip("[]").strip(); env2 = dict(env); env2[instr.reg] = env.get(t_ref, prover.fresh_bv64("await"))
                new_paths.append((env2, hyps + list(env.get(f"__task_posts_{t_ref}", []))))
            elif op == "CHAN_NEW":
                cap_v = int(args.strip("[]").strip(), 0); env2 = dict(env); env2[f"__stream_{instr.reg}"] = (cap_v, []); env2[instr.reg] = z3.BitVecVal(cap_v, 64); new_paths.append((env2, hyps))
            elif op == "SEND":
                toks = [t.strip() for t in args.strip("[]").split(",")]; ch_r = toks[0]
                val_e, vobs = _bv64_checked_expr(prep(toks[1]), env)
                err_v = _verify_safety_obs(hyps, vobs, reg_desc, instr.reg)
                if err_v is not None: return [], err_v, inv_consumed_by_loop
                st_info = env.get(f"__stream_{ch_r}")
                if isinstance(st_info, tuple):
                    cap_v, buf = st_info; prover.obligations += 1
                    if len(buf) >= cap_v: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_STREAM_BACKPRESSURE_CHECK", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                    env2 = dict(env); buf2 = list(buf) + [val_e]; env2[f"__stream_{ch_r}"] = (cap_v, buf2); env2[instr.reg] = z3.BitVecVal(len(buf2), 64); new_paths.append((env2, hyps))
                else: env2 = dict(env); env2[instr.reg] = prover.fresh_bv64("send"); new_paths.append((env2, hyps))
            elif op == "RECV":
                ch_r = args.strip("[]").strip(); st_info = env.get(f"__stream_{ch_r}")
                if isinstance(st_info, tuple):
                    cap_v, buf = st_info; prover.obligations += 1
                    if not buf: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_STREAM_EMPTY_CHECK", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                    env2 = dict(env); env2[f"__stream_{ch_r}"] = (cap_v, list(buf[1:])); env2[instr.reg] = buf[0]; new_paths.append((env2, hyps))
                else: env2 = dict(env); env2[instr.reg] = prover.fresh_bv64("recv"); new_paths.append((env2, hyps))
            elif op == "PERSIST_LOAD":
                sl_s = args.strip("[]").strip(); pkey = f"__pslot_{sl_s}"; env2 = dict(env)
                if pkey in env: env2[instr.reg] = env[pkey]
                else: psym = prover.fresh_bv64("persist0"); env2[pkey] = psym; env2[instr.reg] = psym
                new_paths.append((env2, hyps))
            elif op == "PERSIST_STORE":
                toks = [t.strip() for t in args.strip("[]").split(",")]
                val_e, vobs = _bv64_checked_expr(prep(toks[1]), env)
                err_v = _verify_safety_obs(hyps, vobs, reg_desc, instr.reg)
                if err_v is not None: return [], err_v, inv_consumed_by_loop
                env2 = dict(env); env2[f"__pslot_{toks[0]}"] = val_e; env2[instr.reg] = val_e; new_paths.append((env2, hyps))
            elif op == "PERSIST_DELTA":
                toks = [t.strip() for t in args.strip("[]").split(",")]; pkey = f"__pslot_{toks[0]}"
                dv_e, dobs = _bv64_checked_expr(prep(toks[1]), env)
                err_d = _verify_safety_obs(hyps, dobs, reg_desc, instr.reg)
                if err_d is not None: return [], err_d, inv_consumed_by_loop
                cur = env.get(pkey, z3.BitVecVal(0, 64))
                hit_ov = prover.check_sat(hyps, z3.Not(z3.And(z3.BVAddNoOverflow(cur, dv_e, True), z3.BVAddNoUnderflow(cur, dv_e))))
                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", "PERSIST_DELTA Int64 overflow", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
                nxt = cur + dv_e; env2 = dict(env); env2[pkey] = nxt; env2[instr.reg] = nxt; new_paths.append((env2, hyps))
            elif op == "UPDATE_LINEAR":
                toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}"); mp = env.get(f"__map_{toks[0]}"); env2 = dict(env)
                vbv, vobs = _bv64_checked_expr(prep(toks[2]), env)
                err_v = _verify_safety_obs(hyps, vobs, reg_desc, instr.reg)
                if err_v is not None: return [], err_v, inv_consumed_by_loop
                if isinstance(mp, dict) and len(toks) == 3: mp2 = dict(mp); mp2[toks[1]] = vbv; env2[f"__map_{instr.reg}"] = mp2; env2[instr.reg] = z3.BitVecVal(len(mp2), 64)
                elif isinstance(sl, list) and toks[1].isdigit() and int(toks[1]) < len(sl): sl2 = list(sl); sl2[int(toks[1])] = vbv; env2[f"__slice_{instr.reg}"] = sl2; env2[instr.reg] = z3.BitVecVal(len(sl2), 64)
                else: env2[instr.reg] = prover.fresh_bv64("upd")
                new_paths.append((env2, hyps))
            elif op in ("MAP", "PAR_MAP"):
                toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}"); env2 = dict(env); hyps2 = list(hyps)
                if isinstance(sl, list):
                    if len(toks) >= 2 and toks[1].startswith("#") and toks[1] in node_map:
                        fn_nd = node_map[toks[1]]
                        if fn_nd.proof_tier != DeclaredTier.SMT_PROVED or (proved_nodes is not None and fn_nd.name not in proved_nodes):
                            return [], _fail_safety("SMT_ASSUME_GUARANTEE_TIER_CHECK", f"{op} higher-order callee {fn_nd.name} is not {VerdictStatus.PROVED}", reg_desc, {}, instr.reg), inv_consumed_by_loop
                        p_name = fn_nd.inputs[0][0]; mapped = []
                        for ei, el in enumerate(sl):
                            for h_pre in fn_nd.spec.pre:
                                hit_hp = prover.check_sat(hyps2, z3.Not(_bv128_spec_bool(prep(h_pre), {p_name: el})))
                                if hit_hp is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_HIGHER_ORDER_PRE_CHECK\nWITNESS:  {hit_hp[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                            o_sym = prover.fresh_bv64(f"ho_{ei}")
                            for h_post in fn_nd.spec.post: hyps2.append(_bv128_spec_bool(prep(h_post), {p_name: el, "OUT": o_sym}))
                            mapped.append(o_sym)
                        env2[f"__slice_{instr.reg}"] = mapped; env2[instr.reg] = z3.BitVecVal(len(mapped), 64)
                    else:
                        sc, os1 = _bv64_checked_expr(prep(toks[1]), env) if len(toks) > 1 else (z3.BitVecVal(1, 64), [])
                        bi, os2 = _bv64_checked_expr(prep(toks[2]), env) if len(toks) > 2 else (z3.BitVecVal(0, 64), [])
                        err_s = _verify_safety_obs(hyps, os1 + os2, reg_desc, instr.reg)
                        if err_s is not None: return [], err_s, inv_consumed_by_loop
                        mapped_l = []
                        for el in sl:
                            p_bv = el * sc
                            err_el = _verify_safety_obs(hyps, [(z3.And(z3.BVMulNoOverflow(el, sc, True), z3.BVMulNoUnderflow(el, sc)), "MAP scale overflow"), (z3.And(z3.BVAddNoOverflow(p_bv, bi, True), z3.BVAddNoUnderflow(p_bv, bi)), "MAP bias overflow")], reg_desc, instr.reg)
                            if err_el is not None: return [], err_el, inv_consumed_by_loop
                            mapped_l.append(p_bv + bi)
                        env2[f"__slice_{instr.reg}"] = mapped_l; env2[instr.reg] = z3.BitVecVal(len(mapped_l), 64)
                else: env2[instr.reg] = prover.fresh_bv64("map")
                new_paths.append((env2, hyps2))
            elif op == "FILTER":
                toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}"); env2 = dict(env)
                if isinstance(sl, list):
                    if len(toks) >= 2 and toks[1].startswith("#") and toks[1] in node_map:
                        fn_nd = node_map[toks[1]]; p_name = fn_nd.inputs[0][0]; kept = []
                        for el in sl:
                            for h_pre in fn_nd.spec.pre:
                                hit_hp = prover.check_sat(hyps, z3.Not(_bv128_spec_bool(prep(h_pre), {p_name: el})))
                                if hit_hp is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_HIGHER_ORDER_PRE_CHECK\nWITNESS:  {hit_hp[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                            o_sym = prover.fresh_bv64("flt"); kept.append(z3.If(o_sym != z3.BitVecVal(0, 64), el, z3.BitVecVal(0, 64)))
                        env2[f"__slice_{instr.reg}"] = kept
                    else:
                        th, tobs = _bv64_checked_expr(prep(toks[1]), env)
                        err_t = _verify_safety_obs(hyps, tobs, reg_desc, instr.reg)
                        if err_t is not None: return [], err_t, inv_consumed_by_loop
                        env2[f"__slice_{instr.reg}"] = [z3.If(el > th, el, z3.BitVecVal(0, 64)) for el in sl]
                env2[instr.reg] = prover.fresh_bv64("filter"); new_paths.append((env2, hyps))
            elif op == "FOLD":
                toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}")
                init_e, iobs = _bv64_checked_expr(prep(toks[1]), env) if len(toks) > 1 else (z3.BitVecVal(0, 64), [])
                err_i = _verify_safety_obs(hyps, iobs, reg_desc, instr.reg)
                if err_i is not None: return [], err_i, inv_consumed_by_loop
                env2 = dict(env); hyps2 = list(hyps)
                if isinstance(sl, list) and len(toks) >= 3 and toks[2].startswith("#") and toks[2] in node_map:
                    fn_nd = node_map[toks[2]]
                    if fn_nd.proof_tier != DeclaredTier.SMT_PROVED or (proved_nodes is not None and fn_nd.name not in proved_nodes):
                        return [], _fail_safety("SMT_ASSUME_GUARANTEE_TIER_CHECK", f"FOLD reducer {fn_nd.name} is not {VerdictStatus.PROVED}", reg_desc, {}, instr.reg), inv_consumed_by_loop
                    p0, p1 = fn_nd.inputs[0][0], fn_nd.inputs[1][0]; acc_s = init_e
                    for ei, el in enumerate(sl):
                        for h_pre in fn_nd.spec.pre:
                            hit_hp = prover.check_sat(hyps2, z3.Not(_bv128_spec_bool(prep(h_pre), {p0: acc_s, p1: el})))
                            if hit_hp is not None: return [], SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_HIGHER_ORDER_PRE_CHECK\nWITNESS:  {hit_hp[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED), inv_consumed_by_loop
                        next_s = prover.fresh_bv64(f"fold_{ei}")
                        for h_post in fn_nd.spec.post: hyps2.append(_bv128_spec_bool(prep(h_post), {p0: acc_s, p1: el, "OUT": next_s}))
                        acc_s = next_s
                    env2[instr.reg] = acc_s
                elif isinstance(sl, list):
                    acc_s = init_e
                    for el in sl:
                        err_a = _verify_safety_obs(hyps2, [(z3.And(z3.BVAddNoOverflow(acc_s, el, True), z3.BVAddNoUnderflow(acc_s, el)), "FOLD sum overflow")], reg_desc, instr.reg)
                        if err_a is not None: return [], err_a, inv_consumed_by_loop
                        acc_s = acc_s + el
                    env2[instr.reg] = acc_s
                else: env2[instr.reg] = prover.fresh_bv64("fold")
                new_paths.append((env2, hyps2))
            elif op == "LEN":
                tgt_l = args.strip("[]").strip(); env2 = dict(env); hyps2 = list(hyps)
                if f"__slice_{tgt_l}" in env: env2[instr.reg] = z3.BitVecVal(len(env[f"__slice_{tgt_l}"]), 64)
                elif f"__map_{tgt_l}" in env: env2[instr.reg] = z3.BitVecVal(len(env[f"__map_{tgt_l}"]), 64)
                elif f"__str_{tgt_l}" in env: env2[instr.reg] = z3.BitVecVal(len(env[f"__str_{tgt_l}"].encode("utf-8")), 64)
                elif tgt_l.startswith('"') and tgt_l.endswith('"'): env2[instr.reg] = z3.BitVecVal(len(tgt_l[1:-1].encode("utf-8")), 64)
                else: ls = prover.fresh_bv64("len"); env2[instr.reg] = ls; hyps2.append(ls >= z3.BitVecVal(0, 64))
                new_paths.append((env2, hyps2))
            elif op == "FIND":
                toks = [t.strip() for t in args.strip("[]").split(",")]; env2 = dict(env); hyps2 = list(hyps)
                mp = env.get(f"__map_{toks[0]}")
                if isinstance(mp, dict) and toks[1] in mp: env2[instr.reg] = mp[toks[1]]
                else: fs = prover.fresh_bv64("find"); env2[instr.reg] = fs; hyps2.append(fs >= z3.BitVecVal(-1, 64))
                new_paths.append((env2, hyps2))
            elif op in ("SLICE", "CONCAT", "BYTES_VIEW", "DEC_TO_FLOAT"):
                env2 = dict(env)
                if op == "CONCAT":
                    toks = [t.strip() for t in args.strip("[]").split(",")]
                    sa_v = toks[0][1:-1] if toks[0].startswith('"') else env.get(f"__str_{toks[0]}")
                    sb_v = toks[1][1:-1] if toks[1].startswith('"') else env.get(f"__str_{toks[1]}")
                    if isinstance(sa_v, str) and isinstance(sb_v, str): env2[f"__str_{instr.reg}"] = sa_v + sb_v
                env2[instr.reg] = prover.fresh_bv64(op.lower()); new_paths.append((env2, hyps))
            elif op == "PARSE_INT":
                env2 = dict(env); ps = prover.fresh_bv64("parsed"); env2[f"__union_{instr.reg}"] = ("Ok", ps); env2[instr.reg] = ps; new_paths.append((env2, hyps))
            elif op == "GATE":
                src_reg = args.split()[0] if args.split() else ""; src_sym = env.get(src_reg)
                if not isinstance(src_sym, z3.BitVecRef): src_sym = prover.fresh_bv64("gate")
                env2 = dict(env); env2[instr.reg] = src_sym; hyps2 = list(hyps)
                if "REQUIRE" in args and "ELSE" in args:
                    req_clean = re.sub(r"\bConf\s*>=\s*[0-9.]+(\s+AND\s+)?", "", args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip()).strip()
                    if req_clean and req_clean != "()":
                        ge = {**env, "val": src_sym, "OUT": src_sym, "risk": src_sym}; rec_fields = {}
                        for tok_id in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", req_clean):
                            if tok_id not in ge and tok_id not in ("AND", "OR", "NOT", "True", "False", "max", "min"):
                                fs = prover.fresh_bv64(f"gf_{tok_id}"); ge[tok_id] = fs; rec_fields[tok_id] = fs
                        hyps2.append(_bv128_spec_bool(prep(req_clean), ge))
                        if rec_fields: env2[f"__rec_{instr.reg}"] = rec_fields
                new_paths.append((env2, hyps2))
            elif op in ("INFER", "CALL", "HOLE"):
                env2 = dict(env); env2[instr.reg] = prover.fresh_bv64(op.lower()); new_paths.append((env2, hyps))
            else: raise SMTUnknownError(f"Unsupported opcode '{op}' under TIER: {DeclaredTier.SMT_PROVED}")
        paths = new_paths

    final_exits = [({**env_e, "__RET_BV__": bv_e}, hyps_e) for env_e, hyps_e, bv_e in exit_paths]
    rk = node.ret_expr.strip(); m_ret = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", rk)
    is_err_ret = bool(m_ret and m_ret.group(1) in ("Err", "Rejected", "Escalated"))
    ret_inner = prep(m_ret.group(2).strip() if m_ret else rk)
    for env, hyps in paths:
        if is_err_ret: continue
        e_out = dict(env)
        if rk in env and isinstance(env[rk], z3.BitVecRef):
            e_out["__RET_BV__"] = env[rk]
            if f"__rec_{rk}" in env: e_out["__rec_OUT"] = env[f"__rec_{rk}"]
            if f"__union_{rk}" in env: e_out["__union_OUT_tag"], e_out["__union_OUT_pay"] = env[f"__union_{rk}"]
        elif rk.startswith('"') and rk.endswith('"'): e_out["__RET_BV__"] = z3.BitVecVal(len(rk[1:-1].encode("utf-8")), 64)
        else:
            rbv, robs = _bv64_checked_expr(ret_inner, env)
            err_ret = _verify_safety_obs(hyps, robs, f"RET {node.ret_expr}")
            if err_ret is not None: return [], err_ret, inv_consumed_by_loop
            e_out["__RET_BV__"] = rbv
            if m_ret: e_out["__union_OUT_tag"] = m_ret.group(1); e_out["__union_OUT_pay"] = rbv
        final_exits.append((e_out, hyps))
    return final_exits, None, inv_consumed_by_loop

def _run_fuzz_tier_verification(node, node_hash, target_kind, type_map, node_map, hole_map, fill_map, num_samples=5000, profile="@core") -> SMTProofResult:
    tier_label = node.proof_tier; int_params = [p for p, t in node.inputs if _is_int_like_type(t, type_map)]
    pre_clauses = list(node.spec.pre)
    for p, t in node.inputs:
        bt = t.split("<", 1)[0].strip()
        if bt in type_map: pre_clauses.extend(re.sub(r"\bself\b", p, r) for r in type_map[bt].rules)
    rng = random.Random(20261211); boundary = [-1000, -100, -10, -2, -1, 0, 1, 2, 5, 10, 50, 100, 500, 1000, 10000]
    post_clauses = list(node.spec.post) + list(node.spec.inv); obt = node.out_type.split("<", 1)[0].strip()
    if obt in type_map: post_clauses.extend(re.sub(r"\bself\b", "OUT", r) for r in type_map[obt].rules)
    # Phase 26 (B-01/V2-01), Phase 27 (F-02 precedence): fuzz without any
    # output property is refused at the source, before sampling and
    # before the vacuous-PRE check — never an accepted verdict, and
    # obligations_checked counts only real property obligations (0 here).
    if not post_clauses:
        return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", VerdictStatus.NO_OUTPUT_PROPERTY, 0,
                              "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    FUZZ_NO_OUTPUT_PROPERTY\nVIOLATED: FUZZ_BOUNDED tier has no output property to evaluate (no POST/INV/OUT type rule)",
                              "", proof_tier=tier_label, properties_checked=0, properties_instrumented=0, samples_checked=0)
    prover = _CapsuleZ3Prover(int_params, pre_clauses)
    try:
        if prover.check_sat([_bv128_spec_bool(pc, prover.param_bvs) for pc in pre_clauses]) is None:
            return SMTProofResult(node.name, node_hash, "Z3-QF_BV+FUZZ_5K", VerdictStatus.REJECTED, len(post_clauses), "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED", "", proof_tier=tier_label, properties_checked=0, properties_instrumented=len(post_clauses))
    except (SMTUnknownError, SMTTimeoutError): pass
    checked = 0; evaluated: set = set()
    for trial in range(num_samples):
        vec = [rng.choice(boundary) if trial < 500 else rng.randint(-10000, 10000) for _ in int_params]
        env_pre = {p: vec[i] for i, p in enumerate(int_params)}
        ok_pre = True
        for pc in pre_clauses:
            try:
                if not bool(_eval_concrete_expr(pc, env_pre)): ok_pre = False; break
            except Exception: ok_pre = False; break
        if not ok_pre: continue
        checked += 1; st, out_val = eval_node_concrete(node, vec, node_map, hole_map, fill_map, profile=profile)
        if st in ("ERR_DIV_ZERO", "ERR_ARITH_OVERFLOW", "ERR_FUEL_EXHAUSTED", "ERR_SHIFT_OOB"):
            return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", VerdictStatus.REJECTED, len(post_clauses), f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    FUZZ_BOUNDED_CHECK\nVIOLATED: {st}", "", proof_tier=tier_label, properties_checked=len(evaluated), properties_instrumented=len(post_clauses), samples_checked=checked)
        if st != "OK": continue
        for _ic, raw_p in enumerate(post_clauses):
            out_v, prop = "OUT", raw_p
            if "=>" in raw_p:
                lh, rh = raw_p.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
                if mb: out_v = mb.group(1)
                prop = rh.strip()
            evaluated.add(_ic)
            if not bool(_eval_concrete_expr(prop, {**env_pre, "OUT": out_val, out_v: out_val})):
                return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", VerdictStatus.REJECTED, len(post_clauses), f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    FUZZ_BOUNDED_CHECK\nVIOLATED: ({prop})", "", proof_tier=tier_label, properties_checked=len(evaluated), properties_instrumented=len(post_clauses), samples_checked=checked)
    if checked < MIN_FUZZ_VALID_SAMPLES:
        return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", VerdictStatus.REJECTED, len(post_clauses), f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    FUZZ_INSUFFICIENT_SAMPLES", "", proof_tier=tier_label, properties_checked=len(evaluated), properties_instrumented=len(post_clauses), samples_checked=checked)
    return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", VerdictStatus.FUZZ_BOUNDED_5K_OK, len(post_clauses), None, "", proof_tier=tier_label, tests_passed=len(node.spec.tests), properties_checked=len(post_clauses), properties_instrumented=len(post_clauses), samples_checked=checked)

def _concrete_post_counterexample(node, prover, node_map, hole_map, fill_map, profile):
    """Post-cycle audit AX-H-002: fast concrete falsification of POST.

    A boundary-sampled input satisfying PRE whose concrete execution
    reaches a normal exit violating POST is a sound REJECTED witness,
    found without an SMT call (the nonlinear-MUL obligation in
    test_adversarial_redteam.test_03 could otherwise consume the whole
    2s obligation timeout under suite load and surface as a flaky
    UNKNOWN_TIMEOUT). Only simple bodies are sampled; anything else
    falls through to the symbolic check unchanged.
    """
    heavy = {"LOOP", "CALL", "INFER", "HOLE", "SPAWN", "AWAIT", "MAP", "PAR_MAP",
             "FILTER", "FOLD", "SEND", "RECV", "CHAN_NEW", "PERSIST_LOAD",
             "PERSIST_STORE", "PERSIST_DELTA", "UPDATE_LINEAR"}
    if any(i.op in heavy for i in node.body) or not node.spec.post:
        return None
    n = len(prover.int_vars)
    if n == 0 or n > 3:
        return None
    boundary = ([-1000, -100, -10, -2, -1, 0, 1, 2, 5, 10, 50, 100, 500, 1000]
                if n <= 2 else [-100, -10, -1, 0, 1, 10, 100])
    for combo in itertools.product(boundary, repeat=n):
        env_pre = {p: combo[i] for i, p in enumerate(prover.int_vars)}
        ok_pre = True
        for pc in prover.pre_clauses:
            try:
                if not bool(_eval_concrete_expr(pc, env_pre)):
                    ok_pre = False; break
            except Exception:
                ok_pre = False; break
        if not ok_pre:
            continue
        try:
            st, out_val = eval_node_concrete(node, list(combo), node_map, hole_map, fill_map, profile=profile)
        except Exception:
            continue
        if st != "OK":
            continue
        for ic, raw_p in enumerate(node.spec.post):
            out_v, prop = "OUT", raw_p
            if "=>" in raw_p:
                lh, rh = raw_p.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
                if mb: out_v = mb.group(1)
                prop = rh.strip()
            try:
                if not bool(_eval_concrete_expr(prop, {**env_pre, "OUT": out_val, out_v: out_val})):
                    return env_pre, out_val, ic, raw_p.strip()
            except Exception:
                continue
    return None

def verify_node_smt(node, holes_by_name=None, types_by_name=None, nodes_by_name=None, fills_by_name=None, target_kind="@node", profile="@core", proved_nodes=None) -> SMTProofResult:
    hole_map, type_map, node_map, fill_map = holes_by_name or {}, types_by_name or {}, nodes_by_name or {}, fills_by_name or {}
    node_hash = compute_node_merkle_hash(node); eff_dom = effective_domain(node, profile); theory = _node_theory_kind(node, profile)
    engine_name = "Z3-QF_BV" if theory == "QF_BV_INT64" else ("Z3-QF_BV-Systems" if theory == "QF_BV_SYSTEMS" else ("Z3-QF_BV-Decimal128" if theory == "QF_BV_DECIMAL" else "Z3-QF_LRA-Interval-IEEE754"))
    out_bt = node.out_type.split("<", 1)[0].strip()
    if (profile == "@verified" or eff_dom == "@verified") and not node.spec.post and not (out_bt in type_map and type_map[out_bt].rules):
        return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, 0, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    MISSING_POST_IN_VERIFIED_CAPSULE", "", proof_tier=node.proof_tier)
    if node.spec.tests:
        test_err = _check_spec_test_vectors(node, node_hash, target_kind, node_map, hole_map, fill_map, profile=profile)
        if test_err is not None: return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, len(node.spec.tests), test_err, "", proof_tier=node.proof_tier)
    if node.proof_tier in (DeclaredTier.FUZZ_BOUNDED, DeclaredTier.FUZZ_100K): return _run_fuzz_tier_verification(node, node_hash, target_kind, type_map, node_map, hole_map, fill_map, profile=profile)
    if node.proof_tier == DeclaredTier.RUNTIME_CHECKED:
        int_vars_rt = [pn for pn, pt in node.inputs if _is_int_like_type(pt, type_map)]
        if node.spec.pre and theory in ("QF_BV_INT64", "QF_BV_DECIMAL"):
            dec_s = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
            p_rt = _CapsuleZ3Prover(int_vars_rt, node.spec.pre, dec_s)
            try:
                if p_rt.check_sat([_bv128_spec_bool(rewrite_decimal_literals_to_scaled_ints(p, dec_s) if dec_s > 0 else p, p_rt.param_bvs) for p in node.spec.pre]) is None:
                    return SMTProofResult(node.name, node_hash, DeclaredTier.RUNTIME_CHECKED, VerdictStatus.REJECTED, 0, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED", "", proof_tier=DeclaredTier.RUNTIME_CHECKED)
            except (SMTUnknownError, SMTTimeoutError): pass
        return SMTProofResult(node.name, node_hash, DeclaredTier.RUNTIME_CHECKED, VerdictStatus.RUNTIME_CHECKED_ONLY, 0, None, "", proof_tier=DeclaredTier.RUNTIME_CHECKED, tests_passed=len(node.spec.tests), properties_checked=0, properties_instrumented=len(node.spec.post))
    # Post-cycle audit AX-A-001: PROVED is only emitted on the SMT_PROVED
    # dispatch below, and only with a real postcondition obligation (SPEC
    # POST, or OUT type rules standing in for it). A capsule with neither
    # has nothing to prove — REJECTED, never a vacuous PROVED stamp.
    if not node.spec.post and not (out_bt in type_map and type_map[out_bt].rules):
        return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, 0, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    MISSING_POST_SMT_PROVED ({engine_name})\nVIOLATED: capsule has no POST obligation (and no OUT type rules) - PROVED requires a real postcondition", "", proof_tier=node.proof_tier)
    if theory == "QF_BV_SYSTEMS":
        st, obs, delta, smt2, _ev = verify_systems_qfbv(node, type_map, target_kind=target_kind)
        _nprops = (len(node.spec.post) + len(node.spec.inv) + (len(type_map[out_bt].rules) if out_bt in type_map else 0)) if st == VerdictStatus.PROVED else 0
        return SMTProofResult(node.name, node_hash, engine_name, st, obs, delta, smt2, proof_tier=DeclaredTier.SMT_PROVED, tests_passed=len(node.spec.tests), properties_checked=_nprops, properties_instrumented=_nprops, evidence=_ev)
    if theory == "INTERVAL_FP":
        st, obs, delta, smt2, _ev = verify_tensor_intervals(node, type_map, target_kind=target_kind)
        _nprops = (len(node.spec.post) + (len(type_map[out_bt].rules) if out_bt in type_map else 0)) if st == VerdictStatus.PROVED else 0
        return SMTProofResult(node.name, node_hash, engine_name, st, obs, delta, smt2, proof_tier=DeclaredTier.SMT_PROVED, tests_passed=len(node.spec.tests), properties_checked=_nprops, properties_instrumented=_nprops, evidence=_ev)
    dec_scale = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
    def prep(e: str) -> str: return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if dec_scale > 0 else e
    int_vars = [pname for pname, ptype in node.inputs if _is_int_like_type(ptype, type_map)]
    all_pre = list(node.spec.pre)
    for pname, ptype in node.inputs:
        bt = ptype.split("<", 1)[0].strip()
        if bt in type_map: all_pre.extend(re.sub(r"\bself\b", pname, r) for r in type_map[bt].rules)
    prover = _CapsuleZ3Prover(int_vars, all_pre, dec_scale)
    if dec_scale == 0 and node.spec.post:
        _cw = _concrete_post_counterexample(node, prover, node_map, hole_map, fill_map, profile)
        if _cw is not None:
            _env_c, _actual_c, _ic_c, _prop_c = _cw
            return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, 0, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_SPEC_CHECK ({engine_name})\nVIOLATED: POST[{_ic_c}] -> ({_prop_c})\nWITNESS:  {_env_c}\nACTUAL:   OUT = {_actual_c}\nFAULT_SLICE: {compute_fault_slice(node)}\nPINNED_TEST: {auto_pin_witness_test(node, _env_c, _actual_c)}\nREPAIR_HOLE:\n  ?hole #patch_{node.name.lstrip('#')}_{_ic_c}\n    IN:   [{', '.join(f'{k}: {t}' for k, t in node.inputs if _is_int_like_type(t, type_map))}]\n    OUT:  {node.out_type}\n    MUST: {_prop_c}", "", proof_tier=DeclaredTier.SMT_PROVED)
    try:
        exits, early_fail, inv_consumed = _execute_qfbv_capsule(node, prover, type_map, hole_map, node_map, proved_nodes, target_kind, engine_name, node_hash, profile=profile)
        if early_fail is not None: return early_fail
        # Post-cycle audit AX-A-002: PROVED also requires at least one
        # feasible normal exit under PRE + path (GUARD) conditions.
        # Contradictory guards leave only UNSAT exits — vacuous proof
        # refused. (Timeout here still surfaces as UNKNOWN_TIMEOUT.)
        _feasible = False
        for _env_ex, _hyps_ex in exits:
            if prover.check_sat(_hyps_ex) is not None:
                _feasible = True; break
        if not _feasible:
            return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    VACUOUS_PATH_REJECTED ({engine_name})\nVIOLATED: no feasible normal exit under PRE/GUARD path conditions - POST would hold only vacuously", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED)
        all_obs = [("POST", i, p) for i, p in enumerate(node.spec.post)]
        if not inv_consumed: all_obs += [("INV", i, p) for i, p in enumerate(node.spec.inv)]
        if out_bt in type_map: all_obs.extend((f"TYPE_RULE({out_bt})", r_idx, re.sub(r"\bself\b", "OUT", r)) for r_idx, r in enumerate(type_map[out_bt].rules))
        for ck, ic, rc in all_obs:
            prop_raw = prep(rc.strip())
            for env_ex, hyps_ex in exits:
                ret_bv = env_ex["__RET_BV__"]
                hit = prover.check_sat(hyps_ex, z3.Not(_bv128_spec_bool(prop_raw, {**env_ex, "OUT": ret_bv})))
                if hit is not None:
                    wit, model = hit; actual_val = _bv_as_signed_int(model, ret_bv); cw = {k: wit[k] for k in int_vars if k in wit}
                    return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_SPEC_CHECK ({engine_name})\nVIOLATED: {ck}[{ic}] -> ({rc.strip()})\nWITNESS:  {cw}\nACTUAL:   OUT = {actual_val}\nFAULT_SLICE: {compute_fault_slice(node)}\nPINNED_TEST: {auto_pin_witness_test(node, cw, actual_val)}\nREPAIR_HOLE:\n  ?hole #patch_{node.name.lstrip('#')}_{ic}\n    IN:   [{', '.join(f'{k}: {t}' for k, t in node.inputs if _is_int_like_type(t, type_map))}]\n    OUT:  {node.out_type}\n    MUST: {rc.strip()}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED)
        _nprops = len(node.spec.post) + (0 if inv_consumed else len(node.spec.inv)) + (len(type_map[out_bt].rules) if out_bt in type_map else 0)
        _ev = _mint_evidence(engine_name, _nprops, proof_kind="node", subject_digest=node_hash)
        return SMTProofResult(node.name, node_hash, engine_name, _formal_verdict(_ev, expected_subject=node_hash), prover.obligations, None, export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED, tests_passed=len(node.spec.tests), properties_checked=_nprops, properties_instrumented=_nprops, evidence=_ev)
    except SMTTimeoutError as tout:
        return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.UNKNOWN_TIMEOUT, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT\nSTAGE:    SMT_TIMEOUT_FAIL_CLOSED ({engine_name})\nVIOLATED: {tout}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED)
    except (SMTUnknownError, Exception) as unk:
        return SMTProofResult(node.name, node_hash, engine_name, VerdictStatus.REJECTED, prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_UNKNOWN_FAIL_CLOSED ({engine_name})\nVIOLATED: {unk}", export_smtlib2(node, type_map, prover.last_solver), proof_tier=DeclaredTier.SMT_PROVED)

def verify_equivalence(prog: ProgramAST, name_a: str, name_b: str) -> EquivProofResult:
    """Equivalence = equality of outputs over PRE. Nodes declared
    RUNTIME_CHECKED are still SMT-proved *for the equivalence relation*
    (engine Z3-QF_BV ⇒ EQUIV_PROVED refers to that proof, not to the
    nodes' declared tier); fuzz-tier nodes use bounded sampling
    (⇒ EQUIV_FUZZ_BOUNDED). Documented per Phase 26 corrective round."""
    type_map, hole_map, node_map, fill_map = {t.name: t for t in prog.types}, {h.name: h for h in prog.holes}, {n.name: n for n in prog.nodes}, {fl.hole_name: fl for fl in prog.fills}
    if name_a not in node_map or name_b not in node_map: return EquivProofResult(name_a, name_b, VerdictStatus.REJECTED, "Z3-QF_BV", None, "Unknown @equiv target")
    na, nb = node_map[name_a], node_map[name_b]; engine = "Z3-QF_BV"
    if na.proof_tier in (DeclaredTier.FUZZ_BOUNDED, DeclaredTier.FUZZ_100K) or nb.proof_tier in (DeclaredTier.FUZZ_BOUNDED, DeclaredTier.FUZZ_100K):
        if not output_property_clauses(na, type_map) or not output_property_clauses(nb, type_map):
            return EquivProofResult(name_a, name_b, VerdictStatus.REJECTED, "FUZZ_BOUNDED_5K", None,
                                    "NO_OUTPUT_PROPERTY: fuzz equivalence requires an output property on both nodes")
        rng = random.Random(20261211); ip = [p for p, t in na.inputs if _is_int_like_type(t, type_map)]; checked = 0
        for _ in range(5000):
            vec = [rng.randint(-500, 500) for _ in ip]; ep = {p: vec[k] for k, p in enumerate(ip)}
            if not all(bool(_eval_concrete_expr(pc, ep)) for pc in na.spec.pre): continue
            checked += 1
            if eval_node_concrete(na, vec, node_map, hole_map, fill_map, profile=prog.profile) != eval_node_concrete(nb, vec, node_map, hole_map, fill_map, profile=prog.profile):
                return EquivProofResult(name_a, name_b, "NOT_EQUIVALENT", "FUZZ_BOUNDED_5K", ep, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    EQUIV_DIFF_FUZZ\nWITNESS:  {ep}")
        if checked < MIN_FUZZ_VALID_SAMPLES: return EquivProofResult(name_a, name_b, VerdictStatus.REJECTED, "FUZZ_BOUNDED_5K", None, f"Insufficient fuzz samples ({checked})", samples_checked=checked)
        return EquivProofResult(name_a, name_b, VerdictStatus.EQUIV_FUZZ_BOUNDED, "FUZZ_BOUNDED_5K", None,
                                f"Equivalence by bounded sampling only (not an SMT proof): samples_checked={checked} properties_checked={len(output_property_clauses(na, type_map))}",
                                samples_checked=checked, properties_checked=len(output_property_clauses(na, type_map)))
    try:
        iva = [p for p, t in na.inputs if _is_int_like_type(t, type_map)]; ivb = [p for p, t in nb.inputs if _is_int_like_type(t, type_map)]
        if len(iva) != len(ivb): return EquivProofResult(name_a, name_b, VerdictStatus.REJECTED, engine, None, "Arity mismatch")
        prover = _CapsuleZ3Prover(iva, list(na.spec.pre))
        exits_a, fa, _ = _execute_qfbv_capsule(na, prover, type_map, hole_map, node_map, None, "@node", engine, compute_node_merkle_hash(na), prog.profile)
        if fa is not None: return EquivProofResult(name_a, name_b, VerdictStatus.REJECTED, engine, None, fa.delta_report)
        prover_b = _CapsuleZ3Prover(iva, list(na.spec.pre)); prover_b.param_bvs = dict(prover.param_bvs); nb_pre = list(nb.spec.pre)
        for va, vb in zip(iva, ivb):
            if va != vb: prover_b.param_bvs[vb] = prover.param_bvs[va]; nb_pre = [re.sub(rf"\b{re.escape(vb)}\b", va, cl) for cl in nb_pre]
        prover_b.pre_clauses = list(na.spec.pre) + nb_pre
        exits_b, fb, _ = _execute_qfbv_capsule(nb, prover_b, type_map, hole_map, node_map, None, "@node", engine, compute_node_merkle_hash(nb), prog.profile)
        if fb is not None: return EquivProofResult(name_a, name_b, VerdictStatus.REJECTED, engine, None, fb.delta_report)
        if not any(prover.check_sat(h) is not None for _e, h in exits_a) or not any(prover_b.check_sat(h) is not None for _e, h in exits_b):
            return EquivProofResult(name_a, name_b, VerdictStatus.REJECTED, engine, None, "No feasible normal exit on one side - vacuous equivalence refused")
        for env_a, hyps_a in exits_a:
            out_a = env_a["__RET_BV__"]
            for env_b, hyps_b in exits_b:
                out_b = env_b["__RET_BV__"]; hit = prover.check_sat(hyps_a + hyps_b, out_a != out_b)
                if hit is not None:
                    wit, m = hit; cw = {k: wit[k] for k in iva if k in wit}
                    return EquivProofResult(name_a, name_b, "NOT_EQUIVALENT", engine, cw, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    EQUIV_SMT_CHECK ({engine})\nWITNESS:  {cw}\nACTUAL:   {name_a}={_bv_as_signed_int(m, out_a)} != {name_b}={_bv_as_signed_int(m, out_b)}")
        _equiv_subject = hashlib.sha256((compute_node_merkle_hash(na) + "\\0" + compute_node_merkle_hash(nb)).encode("utf-8")).hexdigest()
        _ev = _mint_evidence(engine, len(exits_a) * len(exits_b), proof_kind="equivalence", subject_digest=_equiv_subject)
        return EquivProofResult(name_a, name_b, _formal_equiv_verdict(_ev, expected_subject=_equiv_subject), engine, properties_checked=len(output_property_clauses(na, type_map)), evidence=_ev)
    except SMTTimeoutError as tout: return EquivProofResult(name_a, name_b, VerdictStatus.UNKNOWN_TIMEOUT, engine, None, f"EQUIV_TIMEOUT_FAIL_CLOSED: {tout}")
    except (SMTUnknownError, Exception) as unk: return EquivProofResult(name_a, name_b, VerdictStatus.REJECTED, engine, None, f"EQUIV_UNKNOWN_FAIL_CLOSED: {unk}")

def _topological_node_order(nodes: List[NodeDecl]) -> List[NodeDecl]:
    by_name = {n.name: n for n in nodes}; visited: Set[str] = set(); ordered: List[NodeDecl] = []
    def dfs(nm: str) -> None:
        if nm in visited or nm not in by_name: return
        visited.add(nm); nd = by_name[nm]
        for ins in nd.body:
            if ins.op in ("CALL", "SPAWN"):
                tgt = ins.args.split()[0] if ins.args.split() else ""
                if tgt in by_name and tgt != nm: dfs(tgt)
            elif ins.op in ("MAP", "PAR_MAP", "FILTER", "FOLD"):
                for tok in re.findall(r"#[A-Za-z_][A-Za-z0-9_]*", ins.args):
                    if tok in by_name and tok != nm: dfs(tok)
        ordered.append(nd)
    for n in nodes: dfs(n.name)
    return ordered

def verify_program_smt(prog: ProgramAST) -> List[SMTProofResult]:
    if not prog.nodes and not (prog.holes and prog.fills):
        return [SMTProofResult("<empty_module>", "#h_000000000000", "Z3-QF_BV", VerdictStatus.REJECTED, 0, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   <module>\nSTAGE:    EMPTY_MODULE_REJECTED\nVIOLATED: Module contains 0 executable @node capsules")]
    tm, hm, nm, fm = {t.name: t for t in prog.types}, {h.name: h for h in prog.holes}, {n.name: n for n in prog.nodes}, {fl.hole_name: fl for fl in prog.fills}
    proved_set: Set[str] = set(); res_by_name: Dict[str, SMTProofResult] = {}
    for n in _topological_node_order(prog.nodes):
        sr = verify_node_smt(n, hm, tm, nm, fm, "@node", profile=prog.profile, proved_nodes=proved_set)
        res_by_name[n.name] = sr
        if sr.status == VerdictStatus.PROVED: proved_set.add(n.name)
    res = [res_by_name[n.name] for n in prog.nodes]
    for fl in prog.fills:
        if fl.hole_name in hm: res.append(verify_node_smt(synthesize_filled_hole_node(hm[fl.hole_name], fl), hm, tm, nm, fm, f"@fill({fl.agent_meta})", profile=prog.profile, proved_nodes=proved_set))
    for eq in prog.equivs:
        er = verify_equivalence(prog, eq.node_a, eq.node_b)
        if er.status != VerdictStatus.EQUIV_PROVED: res.append(SMTProofResult(f"@equiv({eq.node_a},{eq.node_b})", "#equiv", er.engine, VerdictStatus.UNKNOWN_TIMEOUT if er.status == VerdictStatus.UNKNOWN_TIMEOUT else VerdictStatus.REJECTED, 1, er.delta_report))
    return res
