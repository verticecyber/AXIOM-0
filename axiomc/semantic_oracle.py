"""Independent semantic oracle interpreter (Phase 23, AX-BACKEND-PARITY).

Evaluates @node bodies directly from ProgramAST following the normative
semantics in spec/SPEC_v0.9_Semantic_Draft.md, sharing only the parser
and AST with the production backends. It exists to give the 4-way
differential fuzz (Oracle === C11 === Wasm === x86_64) an independent
fourth leg: every arithmetic trap (overflow 1005, div-by-zero 1006,
shift OOB 1015, guard 1001, fuel/depth 1013) is decided here with exact
Python integer arithmetic, never by delegating to a backend.

Execution semantics mirror the observable runtime of the backends:
PRE/POST are proof obligations (not runtime checks); GUARD, DIV,
shifts, LOOP fuel and CALL fuel/depth trap at runtime. SHR is the
logical shift defined by Spec section 2.2. Effectful calls and
constructs outside the native subset (Phase 22) raise
OracleUnsupported instead of guessing.
"""
from __future__ import annotations

import ast
import re
from decimal import Decimal as PyDecimal
from decimal import ROUND_DOWN
from typing import Dict, List, Optional, Tuple

from .ast_nodes import ProgramAST, is_systems_type, parse_loop_args, systems_bitwidth
from .ir import _split_top_level_commas

INT64_MIN = -(1 << 63)
INT64_MAX = (1 << 63) - 1
UINT64_MASK = (1 << 64) - 1

TAG_OK = 0
TAG_ERR = 1
TAG_ESCALATED = 3

ERR_OVERFLOW = 1005
ERR_DIV_ZERO = 1006
ERR_INVALID_SIZE = 1009
ERR_GUARD = 1001
ERR_FUEL_EXHAUSTED = 1013
ERR_SHIFT_OOB = 1015


class OracleUnsupported(Exception):
    """Raised for constructs outside the oracle's executable subset."""


class _Trap(Exception):
    def __init__(self, code: int, tag: int = TAG_ERR, val: int = 0):
        super().__init__(f"oracle trap {code}")
        self.code = code
        self.tag = tag
        self.val = val


class _EarlyReturn(Exception):
    def __init__(self, result: Tuple[int, int, int]):
        super().__init__("early return")
        self.result = result


def _wrap64(v: int) -> int:
    v &= UINT64_MASK
    return v - (1 << 64) if v > INT64_MAX else v


def _check_i64(v: int) -> int:
    if v < INT64_MIN or v > INT64_MAX:
        raise _Trap(ERR_OVERFLOW)
    return v


def _parse_lit(text: str, dec_scale: int) -> int:
    """Strict literal: scaled decimals truncate toward zero (Spec 2.3),
    plain integers must fit Int64 (the Python parser already enforces
    this; the oracle re-checks so in-memory ASTs cannot smuggle)."""
    s = text.strip()
    if "." in s:
        if dec_scale <= 0:
            raise OracleUnsupported(f"decimal literal without scale: {text!r}")
        v = int((PyDecimal(s) * (PyDecimal(10) ** dec_scale)).to_integral_value(rounding=ROUND_DOWN))
    elif s.lower().startswith("0x") or s.lower().startswith("-0x"):
        v = int(s, 16)
    else:
        v = int(s, 10)
    return _check_i64(v)


def _base_type(type_str: str) -> str:
    return type_str.split("<", 1)[0].strip()


def _width_of(type_str: str) -> int:
    base = _base_type(type_str)
    if is_systems_type(type_str):
        return systems_bitwidth(type_str)
    return 64


def _mask_value(v: int, type_str: str) -> int:
    if is_systems_type(type_str):
        return v & ((1 << _width_of(type_str)) - 1)
    return _wrap64(v)


class _Oracle:
    def __init__(self, prog: ProgramAST):
        self.prog = prog
        self.nodes = {n.name: n for n in prog.nodes}

    # -- expression evaluation over a {name: (value, type)} environment --
    def eval_expr(self, expr: str, env: Dict[str, Tuple[int, str]], dec_scale: int) -> Tuple[int, str]:
        text = expr.strip()
        if text in env:
            return env[text]
        py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", text)
        try:
            tree = ast.parse(py_s, mode="eval").body
        except SyntaxError:
            raise OracleUnsupported(f"unparsable expression {expr!r}")
        return self._eval_ast(tree, env, dec_scale, text)

    def _eval_ast(self, nd, env, dec_scale, src_text) -> Tuple[int, str]:
        if isinstance(nd, ast.Constant):
            if isinstance(nd.value, bool):
                return (1 if nd.value else 0), "Int64"
            if isinstance(nd.value, int):
                return _check_i64(nd.value), "Int64"
            if isinstance(nd.value, float):
                # Decimal literal appearing as a float token after % mapping:
                # recover from source text shape via scaled conversion.
                return _check_i64(int((PyDecimal(repr(nd.value)) * (PyDecimal(10) ** dec_scale)).to_integral_value(rounding=ROUND_DOWN))), "Decimal"
            if isinstance(nd.value, str):
                raise OracleUnsupported("string literal in numeric expression")
            raise OracleUnsupported(f"unsupported constant {nd.value!r}")
        if isinstance(nd, ast.Name):
            key = ("%" + nd.id[6:]) if nd.id.startswith("__AXR_") else nd.id
            if key not in env:
                raise OracleUnsupported(f"unknown operand {key!r} in {src_text!r}")
            return env[key]
        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.USub):
            v, t = self._eval_ast(nd.operand, env, dec_scale, src_text)
            if isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int):
                return _check_i64(-nd.operand.value), t
            return _check_i64(-v) if not is_systems_type(t) else _mask_value(-v, t), t
        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not):
            v, _t = self._eval_ast(nd.operand, env, dec_scale, src_text)
            return (0 if v else 1), "Int64"
        if isinstance(nd, ast.BinOp) and isinstance(nd.op, (ast.Add, ast.Sub, ast.Mult)):
            lv, lt = self._eval_ast(nd.left, env, dec_scale, src_text)
            rv, _rt = self._eval_ast(nd.right, env, dec_scale, src_text)
            raw = lv + rv if isinstance(nd.op, ast.Add) else (lv - rv if isinstance(nd.op, ast.Sub) else lv * rv)
            if is_systems_type(lt):
                return _mask_value(raw, lt), lt
            return _check_i64(raw), lt
        if isinstance(nd, ast.BinOp) and isinstance(nd.op, (ast.BitAnd, ast.BitOr, ast.BitXor)):
            lv, lt = self._eval_ast(nd.left, env, dec_scale, src_text)
            rv, _rt = self._eval_ast(nd.right, env, dec_scale, src_text)
            raw = (lv & rv) if isinstance(nd.op, ast.BitAnd) else ((lv | rv) if isinstance(nd.op, ast.BitOr) else (lv ^ rv))
            return _mask_value(raw, lt) if is_systems_type(lt) else _wrap64(raw), lt
        if isinstance(nd, ast.BoolOp):
            vals = [self._eval_ast(v, env, dec_scale, src_text)[0] for v in nd.values]
            ok = all(vals) if isinstance(nd.op, ast.And) else any(vals)
            return (1 if ok else 0), "Int64"
        if isinstance(nd, ast.Compare) and len(nd.ops) == 1 and len(nd.comparators) == 1:
            lv, lt = self._eval_ast(nd.left, env, dec_scale, src_text)
            rv, _rt = self._eval_ast(nd.comparators[0], env, dec_scale, src_text)
            op = nd.ops[0]
            unsigned = is_systems_type(lt)
            a, b = (lv & UINT64_MASK, rv & UINT64_MASK) if unsigned else (lv, rv)
            res = {
                ast.Eq: a == b, ast.NotEq: a != b, ast.Lt: a < b,
                ast.LtE: a <= b, ast.Gt: a > b, ast.GtE: a >= b,
            }.get(type(op))
            if res is None:
                raise OracleUnsupported(f"unsupported comparison {op!r}")
            return (1 if res else 0), "Int64"
        raise OracleUnsupported(f"unsupported expression {src_text!r}")

    # -- typed helpers ------------------------------------------------------
    @staticmethod
    def _dec_scale(node) -> int:
        for _pn, pt in list(node.inputs) + [("?", node.out_type)]:
            if _base_type(pt) == "Decimal":
                m = re.search(r"Decimal<([0-9]+)>", pt)
                return int(m.group(1)) if m else 4
        return 0

    @staticmethod
    def _trunc_div(a: int, b: int) -> int:
        q = abs(a) // abs(b)
        return -q if (a < 0) ^ (b < 0) else q

    def _arith(self, op: str, a: int, b: int, at: str, dec_scale: int) -> int:
        if op in ("ADD", "DADD"):
            raw = a + b
            return _mask_value(raw, at) if is_systems_type(at) else _check_i64(raw)
        if op in ("SUB", "DSUB"):
            raw = a - b
            return _mask_value(raw, at) if is_systems_type(at) else _check_i64(raw)
        if op == "MUL":
            raw = a * b
            return _mask_value(raw, at) if is_systems_type(at) else _check_i64(raw)
        if op == "DMUL":
            return _check_i64(self._trunc_div(a * b, 10 ** dec_scale))
        if op == "DIV":
            if b == 0:
                raise _Trap(ERR_DIV_ZERO)
            if a == INT64_MIN and b == -1:
                raise _Trap(ERR_OVERFLOW)
            return _check_i64(self._trunc_div(a, b))
        if op == "DDIV":
            if b == 0:
                raise _Trap(ERR_DIV_ZERO)
            return _check_i64(self._trunc_div(a * (10 ** dec_scale), b))
        raise OracleUnsupported(f"unsupported arith op {op}")

    # -- node execution -----------------------------------------------------
    def run_node(self, node_name: str, args: List[int], str_arg: str,
                 fuel: List[int], depth: int) -> Tuple[int, int, int]:
        node = self.nodes.get(node_name)
        if node is None:
            raise OracleUnsupported(f"unknown node {node_name!r}")
        dec_scale = self._dec_scale(node)
        env: Dict[str, Tuple[int, str]] = {}
        scalar_params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt]
        if len(args) != len([1 for _pn, pt in scalar_params if pt.split("<", 1)[0].strip() not in ("Str",)]):
            # arity is validated by callers; oracle mirrors it here too
            expected = sum(1 for _pn, pt in scalar_params if _base_type(pt) != "Str")
            if len(args) != expected:
                raise ValueError(f"oracle arity: node {node_name} expects {expected} scalar args, got {len(args)}")
        ai = 0
        for pn, pt in scalar_params:
            base = _base_type(pt)
            if base == "Str":
                env[pn] = (str_arg, pt)  # type: ignore[assignment]
            else:
                env[pn] = (_check_i64(int(args[ai])) if not is_systems_type(pt) else _mask_value(int(args[ai]), pt), pt)
                ai += 1

        def ev(text: str, scope=None) -> Tuple[int, str]:
            return self.eval_expr(text, scope if scope is not None else env, dec_scale)

        def ev_val(text: str, scope=None) -> int:
            return ev(text, scope)[0]

        try:
            for ins_idx, ins in enumerate(node.body):
                op = ins.op
                args_txt = ins.args.strip()
                if op == "CONST":
                    t = node.out_type if is_systems_type(node.out_type) else ("Decimal" if dec_scale else "Int64")
                    v = _parse_lit(args_txt, dec_scale) if not args_txt.startswith('"') else 0
                    env[ins.reg] = (_mask_value(v, t) if is_systems_type(t) else v, t)
                    continue
                if op == "VAL":
                    # Decimal literals inside VAL exprs arrive scaled by the
                    # same convention as the backends (rewrite before eval).
                    env[ins.reg] = ev(self._rewrite_decimals(args_txt, dec_scale))
                    continue
                if op in ("ADD", "SUB", "MUL", "DADD", "DSUB", "DMUL", "DIV", "DDIV"):
                    parts = [p.strip() for p in _split_top_level_commas(args_txt.strip("[]"))]
                    if len(parts) != 2:
                        raise OracleUnsupported(f"{op} needs 2 operands: {args_txt!r}")
                    av, at = ev(parts[0])
                    bv, _bt = ev(parts[1])
                    rv = self._arith(op, av, bv, at, dec_scale)
                    env[ins.reg] = (rv, at)
                    continue
                if op in ("BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"):
                    parts = [p.strip() for p in _split_top_level_commas(args_txt.strip("[]")) if p.strip()]
                    if op == "BNOT":
                        av, at = ev(parts[0])
                        env[ins.reg] = (_mask_value(~av, at) if is_systems_type(at) else _wrap64(~av), at)
                        continue
                    av, at = ev(parts[0])
                    bv, _bt = ev(parts[1])
                    if op == "BAND":
                        rv = av & bv
                    elif op == "BOR":
                        rv = av | bv
                    elif op == "BXOR":
                        rv = av ^ bv
                    elif op == "SHL":
                        if bv < 0 or bv >= _width_of(at):
                            raise _Trap(ERR_SHIFT_OOB)
                        rv = av << bv
                    else:  # SHR: logical per Spec 2.2
                        if bv < 0 or bv >= _width_of(at):
                            raise _Trap(ERR_SHIFT_OOB)
                        rv = (av & ((1 << _width_of(at)) - 1)) >> bv
                    env[ins.reg] = (_mask_value(rv, at) if is_systems_type(at) else _wrap64(rv), at)
                    continue
                if op in ("EQ", "LT", "GT"):
                    parts = [p.strip() for p in _split_top_level_commas(args_txt.strip("[]"))]
                    av, at = ev(parts[0])
                    bv, _bt = ev(parts[1])
                    if is_systems_type(at):
                        av, bv = av & UINT64_MASK, bv & UINT64_MASK
                    rv = {"EQ": av == bv, "LT": av < bv, "GT": av > bv}[op]
                    env[ins.reg] = (1 if rv else 0, "Int64")
                    continue
                if op == "GUARD":
                    self._exec_guard(ins, env, dec_scale, ev, ins_idx)
                    continue
                if op == "LOOP":
                    env[ins.reg] = (self._exec_loop(ins, env, dec_scale, fuel, ev), node.out_type)
                    continue
                if op == "CALL":
                    env[ins.reg] = (self._exec_call(ins, env, dec_scale, fuel, depth, ev), node.out_type)
                    continue
                raise OracleUnsupported(f"unsupported opcode {op}")
        except _EarlyReturn as early:
            return early.result
        except _Trap as trap:
            return (trap.tag, trap.code, trap.val)

        ret_val, _rt = ev(node.ret_expr)
        return (TAG_OK, 0, ret_val)

    @staticmethod
    def _rewrite_decimals(text: str, dec_scale: int) -> str:
        if dec_scale <= 0:
            return text
        return re.sub(
            r"(?<![A-Za-z0-9_])([0-9]+\.[0-9]+)(?![A-Za-z0-9_])",
            lambda m: str(_parse_lit(m.group(0), dec_scale)),
            text,
        )

    def _exec_guard(self, ins, env, dec_scale, ev, ins_idx: int = 0) -> None:
        cond_txt, sep, else_txt = ins.args.partition("ELSE")
        if ev(cond_txt)[0]:
            env[ins.reg] = (1, "Int64")
            return
        else_txt = else_txt.strip()
        if not sep:
            raise _Trap(ERR_GUARD, tag=2, val=ins_idx)
        m = re.match(r"^RET\s+(.+)$", else_txt)
        if not m:
            raise _Trap(ERR_GUARD, tag=2, val=ins_idx)
        target = m.group(1).strip()
        m_rej = re.fullmatch(r"Rejected\((\d+)\)", target)
        if m_rej:
            # Spec 5.2: GUARD_FAILED is tag 2 (REJECTED); val carries the
            # guard instruction index, mirroring C11/Wasm trap detail.
            raise _Trap(ERR_GUARD, tag=2, val=ins_idx)
        m_esc = re.fullmatch(r"Escalated\((\d+)\)", target)
        if m_esc:
            raise _EarlyReturn((TAG_ESCALATED, int(m_esc.group(1)), 0))
        v, t = ev(target)
        raise _EarlyReturn((TAG_OK, 0, v))

    def _exec_loop(self, ins, env, dec_scale, fuel, ev) -> int:
        lp = parse_loop_args(ins.args)
        if lp is None:
            raise OracleUnsupported(f"malformed LOOP args {ins.args!r}")
        lenv = dict(env)

        def _set_loop_var(name, value):
            # Loop vars live under their bare names; a %-prefixed reference
            # (e.g. YIELD %acc) denotes the outer register, mirroring the
            # backends (fuel_accumulator yields bare `acc`).
            lenv[name] = value

        for vn, vinit in lp.inits:
            _set_loop_var(vn, ev(vinit, lenv))
        while True:
            if not ev(lp.cond, lenv)[0]:
                break
            if fuel[0] <= 0:
                raise _Trap(ERR_FUEL_EXHAUSTED)
            fuel[0] -= 1
            nxt = {}
            for vn, vstep in lp.steps:
                nxt[vn] = ev(vstep, lenv)
            for vn, vv in nxt.items():
                _set_loop_var(vn, vv)
        return ev(lp.yield_expr, lenv)[0]

    def _exec_call(self, ins, env, dec_scale, fuel, depth, ev) -> int:
        m = re.match(r"^(\S+)\s*\[(.*)\]\s*$", ins.args.strip(), re.DOTALL)
        if not m:
            raise OracleUnsupported(f"malformed CALL args {ins.args!r}")
        target = m.group(1)
        if not target.startswith("#"):
            raise OracleUnsupported(f"effectful CALL {target!r} outside oracle subset")
        if depth + 1 > 64:
            raise _Trap(ERR_FUEL_EXHAUSTED)
        if fuel[0] <= 0:
            raise _Trap(ERR_FUEL_EXHAUSTED)
        fuel[0] -= 1
        arg_txts = [p.strip() for p in _split_top_level_commas(m.group(2))] if m.group(2).strip() else []
        cargs = [ev(a)[0] for a in arg_txts]
        tag, err, val = self.run_node(target, cargs, "", fuel, depth + 1)
        if tag == TAG_ESCALATED:
            raise _EarlyReturn((tag, err, val))
        if tag != TAG_OK:
            raise _Trap(err)
        return val


def eval_node(prog: ProgramAST, node_name: str, int_args: Optional[List[int]] = None,
              str_arg: str = "", fuel_budget: Optional[int] = None) -> Tuple[int, int, int]:
    """Execute one @node on the oracle. Returns (tag, err_code, val).

    Arity: `int_args` must contain exactly the scalar (non-@cap,
    non-Str) parameters, in declaration order; a Str parameter takes
    `str_arg`. Frame fuel defaults to the node's Steps budget (0 when
    absent, mirroring the native evaluator) unless overridden.
    """
    oracle = _Oracle(prog)
    node = oracle.nodes.get(node_name)
    if node is None:
        raise OracleUnsupported(f"unknown node {node_name!r}")
    if fuel_budget is None:
        from .ast_nodes import parse_steps_budget
        fuel_budget = parse_steps_budget(node.budget) or 0
    return oracle.run_node(node_name, list(int_args or []), str_arg, [int(fuel_budget)], 0)
