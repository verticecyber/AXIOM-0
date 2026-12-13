"""
Whitelisted Symbolic Arithmetic & Predicate Parser (`axiomc/safe_expr.py` — Phase 18 `AX-PARSE-SAFE`).

Eliminates 100% of dynamic Python string evaluation (`RT-01` / `P2-01` RCE & `P1-06` DoS):
  - Enforces normative resource ceilings (`MAX_SOURCE_BYTES`, `MAX_LINE_BYTES`, `MAX_AST_DEPTH`,
    `MAX_AST_NODES`, `MAX_CONJUNCTS`) from `spec/SPEC_v0.9_Semantic_Draft.md` Section 5.3.
  - Enforces strict `Int64` (`[-2^63, 2^63 - 1]`) and `@systems` `UInt64` (`[0, 2^64 - 1]`) literal bounds (`P1-03`).
  - Parses arithmetic terms ONLY via Python `ast.parse(..., mode="eval")` over an explicit AST node whitelist
    (`Constant[int]`, `Name` in declared `env`, `UnaryOp[UAdd|USub]`, `BinOp[Add|Sub|Mult]`, and bounded
    `Call[min|max]` where explicitly enabled), rejecting `Attribute`, `Subscript`, `Pow`, `Lambda`,
    `ListComp`, `DictComp`, arbitrary `Call`, and undeclared symbols (`P1-04`).
"""
import ast
import re
from typing import Any, Dict, Optional, Set, Tuple
import sympy as sp

MAX_SOURCE_BYTES = 262_144   # 256 KB
MAX_LINE_BYTES = 4_096       # 4 KB per line
MAX_AST_DEPTH = 32           # max expression nesting depth
MAX_AST_NODES = 256          # max AST nodes per expression
MAX_CONJUNCTS = 128          # max boolean atoms per PRE/POST/INV/GUARD

INT64_MIN = -(1 << 63)       # -9223372036854775808
INT64_MAX = (1 << 63) - 1    #  9223372036854775807
UINT64_MAX = (1 << 64) - 1   # 18446744073709551615

RE_QCONST_IDENT = re.compile(r"\?c_([A-Za-z0-9_]+)")
RE_SSA_REG = re.compile(r"%([A-Za-z0-9_]+)")


class SafeExprError(ValueError):
    """Raised when an expression violates AST whitelist, symbol scope, literal bounds, or DoS ceilings."""


def check_int_literal_range(val: int, allow_uint64: bool = False, context: str = "literal") -> int:
    hi = UINT64_MAX if allow_uint64 else INT64_MAX
    if val < INT64_MIN or val > hi:
        dom = "[0, 2^64-1] / Int64" if allow_uint64 else "Int64 [-2^63, 2^63-1]"
        raise SafeExprError(f"Integer literal {val} out of {dom} range in {context}")
    return val


def check_ast_complexity(tree: ast.AST, context: str = "expression") -> Tuple[int, int]:
    """Enforces MAX_AST_DEPTH (32) and MAX_AST_NODES (256) iteratively (never hits Python RecursionError!)."""
    total_nodes = 0
    max_depth = 0
    stack = [(tree, 1)]
    while stack:
        nd, depth = stack.pop()
        total_nodes += 1
        if depth > max_depth:
            max_depth = depth
        if max_depth > MAX_AST_DEPTH:
            raise SafeExprError(f"AST depth exceeds MAX_AST_DEPTH ({MAX_AST_DEPTH}) in {context}")
        if total_nodes > MAX_AST_NODES:
            raise SafeExprError(f"AST node count exceeds MAX_AST_NODES ({MAX_AST_NODES}) in {context}")
        for child in ast.iter_child_nodes(nd):
            stack.append((child, depth + 1))
    return max_depth, total_nodes


def check_balanced_delimiters(s: str, context: str = "expression", enforce_depth: bool = True) -> None:
    """Verifies balanced `()`, `[]`, and `""` string quotes on a single line."""
    stack = []
    in_str = False
    for ch in s:
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch in ("(", "["):
            stack.append(")" if ch == "(" else "]")
            if enforce_depth and len(stack) > MAX_AST_DEPTH:
                raise SafeExprError(f"Delimiter nesting depth ({len(stack)}) exceeds MAX_AST_DEPTH ({MAX_AST_DEPTH}) in {context}")
        elif ch in (")", "]"):
            if not stack or stack[-1] != ch:
                raise SafeExprError(f"Unbalanced '{ch}' in {context}: '{s}'")
            stack.pop()
    if in_str:
        raise SafeExprError(f"Unterminated string literal in {context}: '{s}'")
    if stack:
        raise SafeExprError(f"Unclosed delimiter (expected '{stack[-1]}') in {context}: '{s}'")


def preprocess_axiom_expr_to_python(
    expr_str: str,
    allow_qconst: bool = False,
) -> str:
    """Rewrites `%reg` -> `__AXR_reg`, logical `AND/OR/NOT`, and optional `?c_x` -> `__AXQ_c_x`."""
    s = expr_str.strip()
    if not s:
        raise SafeExprError("Empty expression")
    if len(s.encode("utf-8")) > MAX_LINE_BYTES:
        raise SafeExprError(f"Expression exceeds MAX_LINE_BYTES ({MAX_LINE_BYTES})")
    check_balanced_delimiters(s)
    if allow_qconst:
        s = RE_QCONST_IDENT.sub(r"__AXQ_c_\1", s)
    elif "?c_" in s:
        raise SafeExprError(f"Unsynthesized symbolic constant hole in '{expr_str}'")
    s = RE_SSA_REG.sub(r"__AXR_\1", s)
    s = re.sub(r"\bAND\b", " and ", s)
    s = re.sub(r"\bOR\b", " or ", s)
    s = re.sub(r"\bNOT\b", " not ", s)
    return s.strip()


def parse_safe_python_ast(
    expr_str: str,
    allow_qconst: bool = False,
    context: str = "expression",
) -> ast.AST:
    """Parses an AXIOM-0 expression into a Python `ast.AST` enforcing balanced parens and DoS limits."""
    if len(expr_str) > MAX_LINE_BYTES:
        raise SafeExprError(f"Expression exceeds MAX_LINE_BYTES in {context}")
    py_s = preprocess_axiom_expr_to_python(expr_str, allow_qconst=allow_qconst)
    try:
        tree = ast.parse(py_s, mode="eval").body
    except (SyntaxError, RecursionError, MemoryError) as exc:
        raise SafeExprError(f"Malformed expression in {context} ('{expr_str}'): {exc}")
    check_ast_complexity(tree, context=context)
    return tree


def safe_sym_parse(
    expr_str: str,
    env: Dict[str, Any],
    allow_uint64: bool = False,
    allow_qconst: bool = False,
) -> sp.Expr:
    """
    Zero-RCE symbolic builder: constructs a `sympy.Expr` strictly from whitelisted
    arithmetic AST nodes (`Constant[int]`, `Name` in `env`, unary `+/-`, binary `+/-/*`).
    """
    tree = parse_safe_python_ast(expr_str, allow_qconst=allow_qconst, context="symbolic expression")
    sym_map: Dict[str, sp.Expr] = {}
    for k, v in env.items():
        if isinstance(v, (int, sp.Expr)):
            sv = sp.Integer(v) if isinstance(v, int) else v
            if k.startswith("%"):
                sym_map["__AXR_" + k[1:]] = sv
            elif k.startswith("?c_"):
                sym_map["__AXQ_" + k[1:]] = sv
            else:
                sym_map[k] = sv

    def build(nd: ast.AST) -> sp.Expr:
        if isinstance(nd, ast.Constant):
            if isinstance(nd.value, bool) or not isinstance(nd.value, int):
                raise SafeExprError(f"Non-integer literal {nd.value!r} in integer symbolic expression '{expr_str}'")
            check_int_literal_range(nd.value, allow_uint64=allow_uint64, context=expr_str)
            return sp.Integer(nd.value)
        if isinstance(nd, ast.UnaryOp):
            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
                neg_v = -int(nd.operand.value)
                check_int_literal_range(neg_v, allow_uint64=allow_uint64, context=expr_str)
                return sp.Integer(neg_v)
            inner = build(nd.operand)
            if isinstance(nd.op, ast.UAdd):
                return inner
            if isinstance(nd.op, ast.USub):
                return -inner
            raise SafeExprError(f"Forbidden unary operator {type(nd.op).__name__} in '{expr_str}'")
        if isinstance(nd, ast.Name):
            if nd.id not in sym_map:
                orig = ("%" + nd.id[6:]) if nd.id.startswith("__AXR_") else (("?" + nd.id[6:]) if nd.id.startswith("__AXQ_") else nd.id)
                raise SafeExprError(f"Undeclared identifier '{orig}' in '{expr_str}'")
            return sym_map[nd.id]
        if isinstance(nd, ast.BinOp):
            lhs = build(nd.left)
            rhs = build(nd.right)
            if isinstance(nd.op, ast.Add):
                return lhs + rhs
            if isinstance(nd.op, ast.Sub):
                return lhs - rhs
            if isinstance(nd.op, ast.Mult):
                return lhs * rhs
            raise SafeExprError(f"Forbidden binary operator {type(nd.op).__name__} in '{expr_str}' (no Pow/Div/FloorDiv)")
        raise SafeExprError(f"Forbidden AST construct '{type(nd).__name__}' in symbolic expression '{expr_str}'")

    return build(tree)


def validate_general_expr_ast(
    expr_str: str,
    allowed_symbols: Set[str],
    allow_float: bool = False,
    allow_str: bool = False,
    allow_uint64: bool = False,
    allow_qconst: bool = False,
    allow_minmax: bool = True,
    allow_Constructors: Optional[Set[str]] = None,
    context: str = "expression",
) -> Set[str]:
    """
    Validates any AXIOM-0 expression (PRE, POST, INV, GUARD, GATE, VAL, RET, MATCH arm)
    against AST whitelist, literal range bounds (`Int64`/`UInt64`), and complete symbol table (`allowed_symbols`).
    """
    s = expr_str.strip()
    if "=>" in s and context.startswith("POST"):
        lhs_imp, rhs_imp = s.split("=>", 1)
        m_is = re.fullmatch(r"\(?\s*OUT\s+is\s+([A-Za-z_][A-Za-z0-9_]*)\(([A-Za-z_][A-Za-z0-9_]*)\)\s*\)?", lhs_imp.strip())
        extra = set(allowed_symbols) | {"OUT"}
        if m_is:
            extra.add(m_is.group(2))
        else:
            validate_general_expr_ast(lhs_imp, extra, allow_float, allow_str, allow_uint64, allow_qconst, allow_minmax, allow_Constructors, context)
        return validate_general_expr_ast(rhs_imp, extra, allow_float, allow_str, allow_uint64, allow_qconst, allow_minmax, allow_Constructors, context)

    norm_s = re.sub(r"\bOUT\.([A-Za-z_][A-Za-z0-9_]*)\b", r"__AXOUTFIELD_\1", s)
    # Support dotted Union/Enum constructor expressions like `#Decision.Approved(%0)` or `Rejected.Limit`
    m_hash_union = re.fullmatch(r"(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?", norm_s)
    if m_hash_union:
        pay_s = m_hash_union.group(3)
        if pay_s is not None and pay_s.strip():
            return validate_general_expr_ast(pay_s.strip(), allowed_symbols, allow_float, allow_str, allow_uint64, allow_qconst, allow_minmax, allow_Constructors, context)
        return set()
    m_enum_tag = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)", norm_s)
    if m_enum_tag and context in ("RET", "GUARD_RET", "GATE_RET", "FALLBACK", "MATCH arm"):
        return set()

    tree = parse_safe_python_ast(norm_s, allow_qconst=allow_qconst, context=context)

    py_to_orig: Dict[str, str] = {}
    for sym in allowed_symbols:
        if sym.startswith("%"):
            py_to_orig["__AXR_" + sym[1:]] = sym
        elif sym.startswith("?c_"):
            py_to_orig["__AXQ_" + sym[1:]] = sym
        else:
            py_to_orig[sym] = sym

    ctors = set(allow_Constructors or set()) | {"Approved", "Rejected", "Err", "Ok", "Escalated", "Return"}
    used: Set[str] = set()
    conjunct_count = [0]

    def walk(nd: ast.AST) -> None:
        if isinstance(nd, ast.Constant):
            if isinstance(nd.value, bool):
                return
            if isinstance(nd.value, int):
                check_int_literal_range(nd.value, allow_uint64=allow_uint64, context=context)
                return
            if isinstance(nd.value, float):
                if not allow_float:
                    raise SafeExprError(f"Floating-point literal {nd.value} not allowed in {context}")
                return
            if isinstance(nd.value, str):
                if not allow_str:
                    raise SafeExprError(f"String literal not allowed in {context}")
                return
            raise SafeExprError(f"Unsupported literal {nd.value!r} in {context}")

        if isinstance(nd, ast.UnaryOp):
            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
                check_int_literal_range(-int(nd.operand.value), allow_uint64=allow_uint64, context=context)
                return
            if not isinstance(nd.op, (ast.UAdd, ast.USub, ast.Not, ast.Invert)):
                raise SafeExprError(f"Forbidden unary op {type(nd.op).__name__} in {context}")
            walk(nd.operand)
            return

        if isinstance(nd, ast.Name):
            if nd.id in ("True", "False"):
                return
            if nd.id.startswith("__AXOUTFIELD_"):
                if "OUT" not in allowed_symbols:
                    raise SafeExprError(f"'OUT' field projection forbidden in {context}")
                used.add("OUT")
                return
            if allow_qconst and nd.id.startswith("__AXQ_c_"):
                used.add("?" + nd.id[6:])
                return
            if nd.id in ctors and context in ("RET", "GUARD_RET", "GATE_RET", "FALLBACK", "MATCH arm"):
                return
            if nd.id not in py_to_orig:
                orig = ("%" + nd.id[6:]) if nd.id.startswith("__AXR_") else nd.id
                raise SafeExprError(f"Undeclared symbol '{orig}' in {context}: '{expr_str}'")
            used.add(py_to_orig[nd.id])
            return

        if isinstance(nd, ast.BinOp):
            if not isinstance(nd.op, (ast.Add, ast.Sub, ast.Mult, ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift, ast.RShift)):
                raise SafeExprError(f"Forbidden binary operator {type(nd.op).__name__} in {context}")
            walk(nd.left)
            walk(nd.right)
            return

        if isinstance(nd, ast.BoolOp):
            conjunct_count[0] += len(nd.values) - 1
            if conjunct_count[0] > MAX_CONJUNCTS:
                raise SafeExprError(f"Boolean conjunction count exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS}) in {context}")
            for v in nd.values:
                walk(v)
            return

        if isinstance(nd, ast.Compare):
            conjunct_count[0] += len(nd.ops)
            if conjunct_count[0] > MAX_CONJUNCTS:
                raise SafeExprError(f"Comparison count exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS}) in {context}")
            for op in nd.ops:
                if not isinstance(op, (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                    raise SafeExprError(f"Forbidden comparison operator {type(op).__name__} in {context}")
            walk(nd.left)
            for c in nd.comparators:
                walk(c)
            return

        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name):
            fn = nd.func.id
            if nd.keywords:
                raise SafeExprError(f"Keyword arguments forbidden in {context}")
            if allow_minmax and fn in ("min", "max") and len(nd.args) == 2:
                walk(nd.args[0]); walk(nd.args[1]); return
            if fn in ctors and len(nd.args) <= 1:
                if nd.args:
                    arg0 = nd.args[0]
                    if isinstance(arg0, ast.Attribute) and isinstance(arg0.value, ast.Name) and arg0.value.id in ("Err", "Rejected"):
                        return
                    walk(arg0)
                return
            raise SafeExprError(f"Forbidden function call '{fn}' in {context}")

        raise SafeExprError(f"Forbidden AST construct '{type(nd).__name__}' in {context}: '{expr_str}'")

    walk(tree)
    return used
