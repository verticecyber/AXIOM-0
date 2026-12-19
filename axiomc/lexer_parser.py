"""Strict LL(1) Lexer, Recursive-Descent Parser & Complete AST Well-Formedness Validator for AXIOM-0 (Phase 18 `AX-PARSE-SAFE`)."""
from dataclasses import dataclass
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from .tiers import DeclaredTier
from .ast_nodes import (
    CapDecl, EquivDecl, ExternDecl, FillDecl, HoleDecl, ImportDecl, InferDecl, Instruction,
    NodeDecl, ProgramAST, SourceSpan, SpecBlock, TestVector, TypeDecl,
    effective_domain, infer_program_profile, is_decimal_type, is_systems_type, is_tensor_type, parse_decimal_scale, parse_loop_args,
)
from .safe_expr import (
    INT64_MAX, INT64_MIN, MAX_CONJUNCTS, MAX_LINE_BYTES, MAX_SOURCE_BYTES, UINT64_MAX,
    SafeExprError, check_balanced_delimiters, check_int_literal_range, validate_general_expr_ast,
)

VALID_PROFILES = {"@core", "@edge", "@stochastic", "@verified", "@systems", "@tensor", "@finance", "@async", "@multitheory"}
VALID_TIERS = {DeclaredTier.SMT_PROVED, DeclaredTier.FUZZ_BOUNDED, DeclaredTier.FUZZ_100K, DeclaredTier.RUNTIME_CHECKED}

CORE_OPCODES = {
    "CONST", "VAL", "CONSTRUCT", "PROJECT", "UPDATE_LINEAR",
    "GUARD", "MATCH", "RET",
    "MAP", "FILTER", "FOLD", "PAR_MAP",
    "CALL", "STATE_DELTA", "INFER", "GATE", "HOLE",
    "ADD", "SUB", "MUL", "DIV", "EQ", "LT", "GT",
    "LOOP",
    "LEN", "SLICE", "CONCAT", "FIND", "PARSE_INT", "BYTES_VIEW",
    "BV_TO_INT", "INT_TO_DEC", "DEC_TO_FLOAT",
}
SYSTEMS_OPCODES = {"BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"}
TENSOR_OPCODES = {"FADD", "FSUB", "FMUL", "FDIV", "FCLAMP", "FABS"}
FINANCE_OPCODES = {"DADD", "DSUB", "DMUL", "DDIV"}
ASYNC_OPCODES = {"SPAWN", "AWAIT", "CHAN_NEW", "SEND", "RECV", "PERSIST_LOAD", "PERSIST_STORE", "PERSIST_DELTA"}
VALID_OPCODES = CORE_OPCODES | SYSTEMS_OPCODES | TENSOR_OPCODES | FINANCE_OPCODES | ASYNC_OPCODES

UNARY_BRACKET_OPS = {"BNOT", "FABS", "AWAIT", "CHAN_NEW", "RECV", "PERSIST_LOAD", "LEN", "PARSE_INT", "BYTES_VIEW", "BV_TO_INT", "DEC_TO_FLOAT"}
BINARY_BRACKET_OPS = {
    "ADD", "SUB", "MUL", "DIV", "EQ", "LT", "GT", "STATE_DELTA",
    "BAND", "BOR", "BXOR", "SHL", "SHR",
    "FADD", "FSUB", "FMUL", "FDIV",
    "DADD", "DSUB", "DMUL", "DDIV",
    "SEND", "PERSIST_STORE", "PERSIST_DELTA",
    "CONCAT", "FIND", "INT_TO_DEC",
}
TERNARY_BRACKET_OPS = {"UPDATE_LINEAR", "FCLAMP", "SLICE"}

BUILTIN_PRIMITIVE_TYPES = {
    "Int64", "Bool", "Str", "Bytes", "UInt8", "UInt32", "UInt64",
    "Float32", "Float64", "Decimal", "Slice", "Map", "Stream", "Task", "Persist",
}

C_RESERVED_KEYWORDS = {
    "auto", "break", "case", "char", "const", "continue", "default", "do",
    "double", "else", "enum", "extern", "float", "for", "goto", "if",
    "inline", "int", "long", "register", "restrict", "return", "short",
    "signed", "sizeof", "static", "struct", "switch", "typedef", "union",
    "unsigned", "void", "volatile", "while", "_Alignas", "_Alignof",
    "_Atomic", "_Bool", "_Complex", "_Generic", "_Imaginary", "_Noreturn",
    "_Static_assert", "_Thread_local", "asm", "__asm", "__asm__", "typeof",
    "__typeof__", "system", "exec", "popen", "malloc", "free", "exit", "abort",
}

RE_HASH_ID = re.compile(r"^#[A-Za-z_][A-Za-z0-9_]{0,63}$")
RE_MERKLE_REF = re.compile(r"^#(h3_[0-9a-f]{32}|pkg3_[0-9a-f]{32})$")
RE_LEGACY_MERKLE_REF = re.compile(r"^#(h_[0-9a-f]{12}|pkg_[0-9a-f]{16})$")
RE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
# Phase 18 (`ADR-002.1`): Semantic Named SSA Registers (`%[a-z][a-z0-9_]{0,31}`) + positional `%0..%999`
RE_REG = re.compile(r"^%([a-z][a-z0-9_]{0,31}|[0-9]{1,4}[a-z]?|_c[0-9]{1,4})$")
RE_PREPROC_DIRECTIVE = re.compile(r"#\s*(include|define|undef|pragma|ifdef|ifndef|endif|line|error)\b")
RE_UNION_CONSTRUCT = re.compile(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$")


class SyntaxErrorAxiom(Exception):
    def __init__(self, msg: str, line: int = 1, col: int = 1):
        super().__init__(f"[LL(1) SyntaxError at L{line}:C{col}] {msg}")
        self.line = line
        self.col = col


@dataclass
class LineToken:
    lead: str; rest: str; line: int; col: int


def _validate_hash_id(val: str, kind: str, line: int) -> str:
    if not RE_HASH_ID.match(val):
        raise SyntaxErrorAxiom(f"Invalid {kind} hash ID '{val}'", line)
    if val[1:] in C_RESERVED_KEYWORDS:
        raise SyntaxErrorAxiom(f"Reserved C keyword '{val[1:]}' forbidden as {kind} ID", line)
    return val


def _validate_ident(val: str, role: str, line: int) -> str:
    if not RE_IDENT.match(val):
        raise SyntaxErrorAxiom(f"Invalid {role} identifier '{val}'", line)
    if val in C_RESERVED_KEYWORDS:
        raise SyntaxErrorAxiom(f"Reserved C keyword '{val}' forbidden as {role}", line)
    return val


def _validate_expr_hygiene(raw: str, context: str, line: int, allow_hash: bool = False, allow_str_lit: bool = False) -> str:
    if len(raw.encode("utf-8")) > MAX_LINE_BYTES:
        raise SyntaxErrorAxiom(f"{context} exceeds MAX_LINE_BYTES ({MAX_LINE_BYTES})", line)
    if "\n" in raw or "\r" in raw or "\x00" in raw:
        raise SyntaxErrorAxiom(f"Forbidden newline/NUL character in {context}", line)
    in_str = False
    for idx, ch in enumerate(raw):
        if ch == '"':
            if not allow_str_lit:
                raise SyntaxErrorAxiom(f"Unexpected '\"' in {context}: '{raw}'", line)
            in_str = not in_str
            continue
        if ch in ("\\", "'"):
            raise SyntaxErrorAxiom(f"Forbidden escape/quote token in {context}: '{raw}'", line)
        if not in_str:
            if ch == ";" or raw[idx : idx + 2] in ("/*", "*/"):
                raise SyntaxErrorAxiom(f"Forbidden C-escape or injection token in {context}: '{raw}'", line)
            if not allow_hash and ch == "#":
                raise SyntaxErrorAxiom(f"Unexpected '#' character in {context}: '{raw}'", line)
    if in_str:
        raise SyntaxErrorAxiom(f"Unterminated string literal in {context}: '{raw}'", line)
    if RE_PREPROC_DIRECTIVE.search(raw):
        raise SyntaxErrorAxiom(f"Forbidden C preprocessor directive in {context}: '{raw}'", line)
    if re.search(r"\b(__asm__|__asm|asm|__attribute__|system|popen|execve|__builtins__|__import__|eval|exec)\b", raw):
        raise SyntaxErrorAxiom(f"Forbidden native/host symbol in {context}: '{raw}'", line)
    return raw


def _parse_numeric_literal(s: str, allow_uint64: bool = True, line: int = 1) -> Any:
    st = s.strip()
    if st.lower().startswith("0x") or st.lower().startswith("-0x"):
        val = int(st, 16)
        check_int_literal_range(val, allow_uint64=allow_uint64, context="numeric literal")
        return val
    if "." in st:
        fv = float(st)
        if not (fv == fv and abs(fv) != float("inf")):
            raise ValueError("Non-finite float literal")
        return fv
    val = int(st, 10)
    check_int_literal_range(val, allow_uint64=allow_uint64, context="numeric literal")
    return val


class AxiomLexer:
    @staticmethod
    def tokenize(src: str) -> List[LineToken]:
        if not isinstance(src, str):
            raise SyntaxErrorAxiom("Source must be a UTF-8 string", 1, 1)
        try:
            src_bytes = src.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise SyntaxErrorAxiom(f"Invalid UTF-8 surrogate in source: {exc}", 1, 1)
        if len(src_bytes) > MAX_SOURCE_BYTES:
            raise SyntaxErrorAxiom(f"Source size ({len(src_bytes)} B) exceeds MAX_SOURCE_BYTES ({MAX_SOURCE_BYTES} B)", 1, 1)
        tokens: List[LineToken] = []
        for idx, raw_line in enumerate(src.splitlines(), start=1):
            if len(raw_line.encode("utf-8")) > MAX_LINE_BYTES:
                raise SyntaxErrorAxiom(f"Line {idx} exceeds MAX_LINE_BYTES ({MAX_LINE_BYTES} B)", idx, 1)
            for col_i, ch in enumerate(raw_line, start=1):
                code = ord(ch)
                if (code < 32 and ch not in ("\t", "\r")) or code == 127:
                    raise SyntaxErrorAxiom(f"Forbidden ASCII control character 0x{code:02x}", idx, col_i)
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("//") or stripped.startswith("# "):
                continue
            col = len(raw_line) - len(raw_line.lstrip()) + 1
            parts = stripped.split(None, 1)
            tokens.append(LineToken(lead=parts[0], rest=parts[1].strip() if len(parts) > 1 else "", line=idx, col=col))
        return tokens


class AxiomLL1Parser:
    def __init__(self, tokens: List[LineToken]):
        self.tokens = tokens; self.pos = 0

    def peek(self) -> Optional[LineToken]:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def advance(self) -> LineToken:
        tok = self.tokens[self.pos]; self.pos += 1; return tok

    def expect_lead(self, expected: str) -> LineToken:
        tok = self.peek()
        if tok is None:
            raise SyntaxErrorAxiom(f"Unexpected EOF; expected '{expected}'", 0, 1)
        if tok.lead != expected:
            raise SyntaxErrorAxiom(f"Expected '{expected}', got '{tok.lead}'", tok.line, tok.col)
        return self.advance()

    @staticmethod
    def _parse_bracket_list(raw: str, line: int) -> List[str]:
        s = raw.strip()
        if not (s.startswith("[") and s.endswith("]")):
            raise SyntaxErrorAxiom(f"Expected closed '[...]', got '{s}'", line)
        inner = s[1:-1].strip()
        if not inner:
            return []
        items, buf, depth_sq, depth_ang, depth_par = [], [], 0, 0, 0
        in_str = False
        for idx_c, ch in enumerate(inner):
            if ch == '"':
                in_str = not in_str
                buf.append(ch)
                continue
            if in_str:
                buf.append(ch)
                continue
            nxt = inner[idx_c + 1] if idx_c + 1 < len(inner) else ""
            prv = inner[idx_c - 1] if idx_c > 0 else ""
            if ch == "[":
                depth_sq += 1
            elif ch == "]":
                depth_sq -= 1
                if depth_sq < 0:
                    raise SyntaxErrorAxiom(f"Unbalanced ']' in '{s}'", line)
            elif ch == "(":
                depth_par += 1
            elif ch == ")":
                depth_par -= 1
                if depth_par < 0:
                    raise SyntaxErrorAxiom(f"Unbalanced ')' in '{s}'", line)
            elif ch == "<" and nxt != "=":
                depth_ang += 1
            elif ch == ">" and nxt != "=" and prv not in ("<", ">", "-", "="):
                if depth_ang > 0:
                    depth_ang -= 1
            if ch == "," and depth_sq == 0 and depth_ang == 0 and depth_par == 0:
                piece = "".join(buf).strip()
                if not piece:
                    raise SyntaxErrorAxiom(f"Empty operand in '{s}'", line)
                items.append(piece); buf = []
            else:
                buf.append(ch)
        if in_str or depth_sq != 0 or depth_par != 0:
            raise SyntaxErrorAxiom(f"Unbalanced brackets/parens/quotes in '{s}'", line)
        tail = "".join(buf).strip()
        if not tail:
            raise SyntaxErrorAxiom(f"Trailing comma in '{s}'", line)
        items.append(tail)
        return items

    def _parse_params(self, raw: str, line: int) -> List[Tuple[str, str]]:
        out, seen = [], set()
        for item in self._parse_bracket_list(raw, line):
            if ":" not in item:
                raise SyntaxErrorAxiom(f"Invalid parameter '{item}'", line)
            name, typ = item.split(":", 1)
            cname = _validate_ident(name.strip(), "parameter", line)
            if cname in seen:
                raise SyntaxErrorAxiom(f"Duplicate parameter '{cname}'", line)
            seen.add(cname)
            out.append((cname, _validate_expr_hygiene(typ.strip(), "type annotation", line, allow_hash=True)))
        return out

    def _parse_budget(self, raw: str, line: int) -> Dict[str, str]:
        budget: Dict[str, str] = {}
        for item in self._parse_bracket_list(raw, line):
            _validate_expr_hygiene(item, "BUDGET", line)
            for op in ("<=", ">=", "=="):
                if op in item:
                    k, v = item.split(op, 1)
                    budget[_validate_ident(k.strip(), "budget key", line)] = f"{op}{v.strip()}"
                    break
            else:
                raise SyntaxErrorAxiom(f"Invalid budget constraint '{item}'", line)
        return budget

    def _parse_test_vector(self, raw: str, line: int) -> TestVector:
        _validate_expr_hygiene(raw, "TEST", line)
        if "=>" not in raw:
            raise SyntaxErrorAxiom(f"Invalid TEST vector '{raw}'", line)
        lhs, rhs = raw.split("=>", 1)
        try:
            in_vals = [_parse_numeric_literal(x, allow_uint64=True, line=line) for x in self._parse_bracket_list(lhs.strip(), line)]
            exp_val = _parse_numeric_literal(rhs.strip(), allow_uint64=True, line=line)
            return TestVector(inputs=in_vals, expected=exp_val, raw=raw.strip())
        except (ValueError, SafeExprError) as exc:
            raise SyntaxErrorAxiom(f"TEST vector must use in-range numeric literals: {exc}", line)

    @classmethod
    def _validate_opcode_syntax(cls, op: str, args: str, line: int) -> None:
        """RT-02: Enforces balanced delimiters and strict operand structure per opcode."""
        try:
            check_balanced_delimiters(args, context=f"opcode {op}")
        except SafeExprError as exc:
            raise SyntaxErrorAxiom(str(exc), line)

        if op in UNARY_BRACKET_OPS:
            items = cls._parse_bracket_list(args, line)
            if op in ("BYTES_VIEW", "DEC_TO_FLOAT"):
                if len(items) not in (1, 2, 3):
                    raise SyntaxErrorAxiom(f"Opcode '{op}' arity mismatch, got {len(items)}", line)
            elif len(items) != 1:
                raise SyntaxErrorAxiom(f"Opcode '{op}' requires [arg] (1 operand), got {len(items)}", line)
        elif op in BINARY_BRACKET_OPS:
            items = cls._parse_bracket_list(args, line)
            if op == "INT_TO_DEC":
                if len(items) not in (1, 2):
                    raise SyntaxErrorAxiom(f"Opcode 'INT_TO_DEC' requires 1 or 2 operands, got {len(items)}", line)
            elif len(items) != 2:
                raise SyntaxErrorAxiom(f"Opcode '{op}' requires [a, b] (2 operands), got {len(items)}", line)
        elif op in TERNARY_BRACKET_OPS:
            items = cls._parse_bracket_list(args, line)
            if len(items) != 3:
                raise SyntaxErrorAxiom(f"Opcode '{op}' requires [a, b, c] (3 operands), got {len(items)}", line)
        elif op == "PROJECT":
            items = cls._parse_bracket_list(args, line)
            if len(items) != 2:
                raise SyntaxErrorAxiom(f"PROJECT requires [src, field_or_idx], got {len(items)}", line)
        elif op in ("MAP", "PAR_MAP", "FILTER", "FOLD"):
            items = cls._parse_bracket_list(args, line)
            if len(items) not in (2, 3):
                raise SyntaxErrorAxiom(f"Collection opcode '{op}' requires 2 or 3 bracketed operands, got {len(items)}", line)
        elif op in ("CALL", "HOLE", "INFER", "SPAWN"):
            idx_b = args.find("[")
            if idx_b <= 0 or not args.endswith("]"):
                raise SyntaxErrorAxiom(f"Opcode '{op}' requires '<target> [args...]', got '{args}'", line)
            tgt = args[:idx_b].strip()
            if not tgt or " " in tgt:
                raise SyntaxErrorAxiom(f"Malformed target '{tgt}' in '{op}'", line)
            cls._parse_bracket_list(args[idx_b:], line)
        elif op == "GUARD":
            if "ELSE" not in args:
                raise SyntaxErrorAxiom(f"GUARD requires '(cond) ELSE RET <expr>', got '{args}'", line)
            cond_s, else_s = args.split("ELSE", 1)
            cond_s, else_s = cond_s.strip(), else_s.strip()
            if not (cond_s.startswith("(") and cond_s.endswith(")")):
                raise SyntaxErrorAxiom(f"GUARD condition must be parenthesized '(...)', got '{cond_s}'", line)
            if not else_s.startswith("RET "):
                raise SyntaxErrorAxiom(f"GUARD ELSE branch must start with 'RET ', got '{else_s}'", line)
        elif op == "GATE":
            if "REQUIRE" not in args or "ELSE" not in args:
                raise SyntaxErrorAxiom(f"GATE requires '%reg REQUIRE (...) ELSE RET ...', got '{args}'", line)
            head_s, tail_s = args.split("REQUIRE", 1)
            req_s, else_s = tail_s.split("ELSE", 1)
            req_s, else_s = req_s.strip(), else_s.strip()
            if not head_s.strip():
                raise SyntaxErrorAxiom("GATE missing source operand", line)
            if not (req_s.startswith("(") and req_s.endswith(")")):
                raise SyntaxErrorAxiom(f"GATE REQUIRE clause must be parenthesized '(...)', got '{req_s}'", line)
            if not else_s.startswith("RET "):
                raise SyntaxErrorAxiom(f"GATE ELSE branch must start with 'RET ', got '{else_s}'", line)
        elif op == "MATCH":
            idx_b = args.find("[")
            if idx_b <= 0 or not args.endswith("]"):
                raise SyntaxErrorAxiom(f"MATCH requires '<scrutinee> [Variant(v) => expr, ...]', got '{args}'", line)
            cls._parse_bracket_list(args[idx_b:], line)
        elif op == "CONSTRUCT":
            if RE_UNION_CONSTRUCT.match(args):
                return
            idx_b = args.find("[")
            if idx_b <= 0 or not args.endswith("]"):
                raise SyntaxErrorAxiom(f"CONSTRUCT requires '<Kind> [...]' or '#Union.Variant(x)', got '{args}'", line)
            cls._parse_bracket_list(args[idx_b:], line)
        elif op in ("CONST", "VAL"):
            if not args or args.startswith("[") or args.endswith("]"):
                raise SyntaxErrorAxiom(f"Invalid '{op}' operand '{args}'", line)

    def parse_program(self) -> ProgramAST:
        hdr = self.expect_lead("!AXIOM")
        parts = hdr.rest.split()
        _v1_infer = False
        if len(parts) == 2 and parts[0] == "v0.1" and parts[1] in VALID_PROFILES:
            prog = ProgramAST(version=parts[0], profile=parts[1])
        elif parts and parts[0] == "v1.0" and (len(parts) == 1 or (len(parts) == 2 and parts[1] in VALID_PROFILES)):
            _v1_infer = len(parts) == 1
            prog = ProgramAST(version="v1.0", profile=parts[1] if len(parts) == 2 else "@multitheory")
        else:
            raise SyntaxErrorAxiom(f"Invalid header '!AXIOM {hdr.rest}'", hdr.line, hdr.col)
        while self.peek() is not None:
            la = self.peek().lead
            if la == "@import": prog.imports.append(self._parse_import())
            elif la == "@type": prog.types.append(self._parse_type())
            elif la == "@cap": prog.caps.append(self._parse_cap())
            elif la == "@extern": prog.externs.append(self._parse_extern())
            elif la == "@node": prog.nodes.append(self._parse_node())
            elif la == "@infer": prog.infers.append(self._parse_infer())
            elif la == "?hole": prog.holes.append(self._parse_hole())
            elif la == "@fill": prog.fills.append(self._parse_fill())
            elif la == "@equiv": prog.equivs.append(self._parse_equiv())
            else:
                tok = self.peek(); raise SyntaxErrorAxiom(f"Unexpected top-level token '{la}'", tok.line, tok.col)
        if _v1_infer:
            prog.profile = infer_program_profile(prog)
        return prog

    def _parse_type(self) -> TypeDecl:
        tok = self.expect_lead("@type")
        tid = _validate_hash_id(tok.rest, "@type", tok.line)
        base_tok = self.expect_lead("BASE:")
        base_v = _validate_expr_hygiene(base_tok.rest, "BASE", base_tok.line, allow_hash=True)
        rules = []
        while self.peek() and self.peek().lead == "RULE:":
            rt = self.advance(); rules.append(_validate_expr_hygiene(rt.rest, "RULE", rt.line))
        kind, fields, variants = "ALIAS", [], []
        if base_v.startswith("Record["):
            if not base_v.endswith("]"):
                raise SyntaxErrorAxiom(f"Unclosed Record[...] in BASE: '{base_v}'", base_tok.line)
            kind = "RECORD"; fields = self._parse_params(base_v[len("Record"):], base_tok.line)
        elif base_v.startswith("Union["):
            if not base_v.endswith("]"):
                raise SyntaxErrorAxiom(f"Unclosed Union[...] in BASE: '{base_v}'", base_tok.line)
            kind = "UNION"
            for item in self._parse_bracket_list(base_v[len("Union"):], base_tok.line):
                if ":" in item:
                    vn, vt = item.split(":", 1)
                    variants.append((_validate_ident(vn.strip(), "union variant", base_tok.line), vt.strip()))
                else:
                    variants.append((_validate_ident(item.strip(), "union variant", base_tok.line), None))
        elif base_v.startswith("Enum["):
            if not base_v.endswith("]"):
                raise SyntaxErrorAxiom(f"Unclosed Enum[...] in BASE: '{base_v}'", base_tok.line)
            kind = "ENUM"
            for item in self._parse_bracket_list(base_v[len("Enum"):], base_tok.line):
                variants.append((_validate_ident(item.strip(), "enum variant", base_tok.line), None))
        return TypeDecl(name=tid, base=base_v, rules=rules, kind=kind, fields=fields, variants=variants, span=SourceSpan(tok.line, tok.col))

    def _parse_cap(self) -> CapDecl:
        tok = self.expect_lead("@cap")
        cid = _validate_hash_id(tok.rest, "@cap", tok.line)
        allow_tok, deny_tok = self.expect_lead("ALLOW:"), self.expect_lead("DENY:")
        return CapDecl(
            name=cid,
            allow=[_validate_ident(x, "cap operation", allow_tok.line) for x in self._parse_bracket_list(allow_tok.rest, allow_tok.line)],
            deny=[_validate_ident(x, "cap operation", deny_tok.line) for x in self._parse_bracket_list(deny_tok.rest, deny_tok.line)],
            span=SourceSpan(tok.line, tok.col),
        )

    def _parse_spec(self) -> SpecBlock:
        self.expect_lead("SPEC:")
        spec = SpecBlock()
        while self.peek() and self.peek().lead in {"PRE:", "POST:", "INV:", "DECREASES:", "TEST:"}:
            t = self.advance()
            if t.lead == "TEST:":
                spec.tests.append(self._parse_test_vector(t.rest, t.line))
            else:
                _validate_expr_hygiene(t.rest, t.lead, t.line)
                if t.lead == "PRE:": spec.pre.append(t.rest)
                elif t.lead == "POST:": spec.post.append(t.rest)
                elif t.lead == "INV:": spec.inv.append(t.rest)
                elif t.lead == "DECREASES:": spec.decreases.append(t.rest)
                if len(spec.pre) + len(spec.post) + len(spec.inv) + len(spec.decreases) > MAX_CONJUNCTS:
                    raise SyntaxErrorAxiom(f"SPEC clause count exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS})", t.line)
        return spec

    def _parse_body(self) -> Tuple[List[Instruction], str]:
        self.expect_lead("BODY:")
        instrs: List[Instruction] = []
        seen_regs: Set[str] = set()
        while self.peek() and self.peek().lead.startswith("%"):
            t = self.advance()
            if not RE_REG.match(t.lead):
                raise SyntaxErrorAxiom(f"Invalid SSA register '{t.lead}'", t.line, t.col)
            if t.lead[1:] in C_RESERVED_KEYWORDS:
                raise SyntaxErrorAxiom(f"Reserved C keyword '{t.lead[1:]}' forbidden as SSA register name", t.line, t.col)
            if t.lead in seen_regs:
                raise SyntaxErrorAxiom(f"SSA violation: duplicate register definition '{t.lead}'", t.line, t.col)
            seen_regs.add(t.lead)
            if not t.rest.startswith("="):
                raise SyntaxErrorAxiom(f"Expected '=' after '{t.lead}'", t.line, t.col)
            rhs = t.rest[1:].strip(); parts = rhs.split(None, 1)
            if not parts:
                raise SyntaxErrorAxiom(f"Missing opcode for '{t.lead}'", t.line, t.col)
            op = parts[0]
            if op not in VALID_OPCODES:
                raise SyntaxErrorAxiom(f"Unknown opcode '{op}'", t.line, t.col)
            args = parts[1].strip() if len(parts) > 1 else ""
            _validate_expr_hygiene(
                args, f"opcode {op}", t.line,
                allow_hash=(op in ("INFER", "HOLE", "CALL", "CONSTRUCT", "MATCH", "SPAWN", "MAP", "PAR_MAP", "FILTER", "FOLD", "PROJECT", "LEN", "SLICE", "CONCAT", "FIND", "PARSE_INT", "BYTES_VIEW")),
                allow_str_lit=(op in ("CONST", "VAL", "CONSTRUCT", "CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW", "CALL")),
            )
            if op == "LOOP":
                try:
                    check_balanced_delimiters(args, context="LOOP")
                except SafeExprError as exc:
                    raise SyntaxErrorAxiom(str(exc), t.line, t.col)
                lp = parse_loop_args(args)
                if lp is None:
                    raise SyntaxErrorAxiom(
                        f"Malformed LOOP syntax: expected '[v: init, ...] WHILE (cond) STEP [v: next, ...] YIELD expr', got '{args}'",
                        t.line, t.col,
                    )
                for vn, _ in lp.inits:
                    _validate_ident(vn, "LOOP state variable", t.line)
                for vn, _ in lp.steps:
                    _validate_ident(vn, "LOOP step variable", t.line)
            else:
                self._validate_opcode_syntax(op, args, t.line)
            instrs.append(Instruction(reg=t.lead, op=op, args=args, span=SourceSpan(t.line, t.col)))
        ret_tok = self.expect_lead("RET")
        _validate_expr_hygiene(ret_tok.rest, "RET", ret_tok.line, allow_hash=True, allow_str_lit=True)
        try:
            check_balanced_delimiters(ret_tok.rest, context="RET")
        except SafeExprError as exc:
            raise SyntaxErrorAxiom(str(exc), ret_tok.line, ret_tok.col)
        return instrs, ret_tok.rest

    def _parse_optional_domain(self) -> Optional[str]:
        if self.peek() and self.peek().lead == "DOMAIN:":
            t = self.advance(); dom = t.rest.strip()
            if dom not in VALID_PROFILES or dom == "@multitheory":
                raise SyntaxErrorAxiom(f"Invalid capsule DOMAIN '{dom}'", t.line, t.col)
            return dom
        return None

    def _parse_optional_tier(self) -> str:
        if self.peek() and self.peek().lead == "TIER:":
            t = self.advance(); tier = t.rest.strip()
            if tier not in VALID_TIERS:
                raise SyntaxErrorAxiom(f"Invalid TIER '{tier}'", t.line, t.col)
            return tier
        return DeclaredTier.SMT_PROVED

    def _parse_optional_theory(self) -> List[str]:
        if self.peek() and self.peek().lead == "THEORY:":
            t = self.advance()
            toks = []
            for tok in self._parse_bracket_list(t.rest, t.line):
                tok = tok.strip()
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(<[^>]+>)?", tok):
                    raise SyntaxErrorAxiom(f"Invalid THEORY token '{tok}'", t.line, t.col)
                toks.append(tok)
            return toks
        return []

    def _parse_node(self) -> NodeDecl:
        tok = self.expect_lead("@node")
        nid = _validate_hash_id(tok.rest, "@node", tok.line)
        in_tok, out_tok, caps_tok, bud_tok = self.expect_lead("IN:"), self.expect_lead("OUT:"), self.expect_lead("CAPS:"), self.expect_lead("BUDGET:")
        dom = self._parse_optional_domain()
        tier = self._parse_optional_tier()
        theory = self._parse_optional_theory()
        if dom is None:
            dom = self._parse_optional_domain()
        if not theory:
            theory = self._parse_optional_theory()
        spec = self._parse_spec(); body, ret_expr = self._parse_body()
        return NodeDecl(
            name=nid, inputs=self._parse_params(in_tok.rest, in_tok.line),
            out_type=_validate_expr_hygiene(out_tok.rest, "OUT", out_tok.line, allow_hash=True),
            caps=[_validate_hash_id(c, "CAPS item", caps_tok.line) for c in self._parse_bracket_list(caps_tok.rest, caps_tok.line)],
            budget=self._parse_budget(bud_tok.rest, bud_tok.line), proof_tier=tier, domain=dom, theory=theory,
            spec=spec, body=body, ret_expr=ret_expr, span=SourceSpan(tok.line, tok.col),
        )

    def _parse_infer(self) -> InferDecl:
        tok = self.expect_lead("@infer")
        iid = _validate_hash_id(tok.rest, "@infer", tok.line)
        in_tok, out_tok = self.expect_lead("IN:"), self.expect_lead("OUT:")
        out_v = _validate_expr_hygiene(out_tok.rest, "@infer OUT", out_tok.line, allow_hash=True)
        if "Origin:Model" not in out_v or "Conf>=" not in out_v:
            raise SyntaxErrorAxiom(f"@infer OUT must declare '<Origin:Model, Conf>=X>': got '{out_v}'", out_tok.line)
        try:
            min_conf = float(out_v.split("Conf>=", 1)[1].split(">", 1)[0].strip())
        except (IndexError, ValueError) as exc:
            raise SyntaxErrorAxiom(f"Invalid @infer confidence: {exc}", out_tok.line)
        if not (0.0 <= min_conf <= 1.0):
            raise SyntaxErrorAxiom(f"@infer confidence {min_conf} out of range", out_tok.line)
        model_tok, bud_tok, prompt_tok, verify_tok, fb_tok = self.expect_lead("MODEL:"), self.expect_lead("BUDGET:"), self.expect_lead("PROMPT:"), self.expect_lead("VERIFY:"), self.expect_lead("FALLBACK:")
        if not (prompt_tok.rest.startswith('"') and prompt_tok.rest.endswith('"') and len(prompt_tok.rest) >= 2):
            raise SyntaxErrorAxiom("@infer PROMPT must be quoted", prompt_tok.line)
        _validate_expr_hygiene(prompt_tok.rest, "@infer PROMPT", prompt_tok.line, allow_hash=True, allow_str_lit=True)
        return InferDecl(
            name=iid, inputs=self._parse_params(in_tok.rest, in_tok.line), out_type=out_v, min_conf=min_conf,
            model_selector=_validate_expr_hygiene(model_tok.rest, "MODEL", model_tok.line),
            budget=self._parse_budget(bud_tok.rest, bud_tok.line), prompt=prompt_tok.rest,
            verify=_validate_expr_hygiene(verify_tok.rest, "VERIFY", verify_tok.line),
            fallback=_validate_expr_hygiene(fb_tok.rest, "FALLBACK", fb_tok.line), span=SourceSpan(tok.line, tok.col),
        )

    def _parse_hole(self) -> HoleDecl:
        tok = self.expect_lead("?hole")
        hid = _validate_hash_id(tok.rest, "?hole", tok.line)
        in_tok, out_tok, caps_tok, bud_tok = self.expect_lead("IN:"), self.expect_lead("OUT:"), self.expect_lead("CAPS:"), self.expect_lead("BUDGET:")
        dom = self._parse_optional_domain()
        tier = self._parse_optional_tier()
        theory = self._parse_optional_theory()
        if dom is None:
            dom = self._parse_optional_domain()
        if not theory:
            theory = self._parse_optional_theory()
        spec = self._parse_spec()
        return HoleDecl(
            name=hid, inputs=self._parse_params(in_tok.rest, in_tok.line),
            out_type=_validate_expr_hygiene(out_tok.rest, "OUT", out_tok.line, allow_hash=True),
            caps=[_validate_hash_id(c, "CAPS item", caps_tok.line) for c in self._parse_bracket_list(caps_tok.rest, caps_tok.line)],
            budget=self._parse_budget(bud_tok.rest, bud_tok.line), proof_tier=tier, domain=dom, theory=theory, spec=spec, span=SourceSpan(tok.line, tok.col),
        )

    def _parse_fill(self) -> FillDecl:
        tok = self.expect_lead("@fill")
        if " BY " not in tok.rest:
            raise SyntaxErrorAxiom(f"@fill requires 'BY Agent[...]': got '{tok.rest}'", tok.line)
        hole_name, agent_meta = tok.rest.split(" BY ", 1)
        body, ret_expr = self._parse_body()
        return FillDecl(
            hole_name=_validate_hash_id(hole_name.strip(), "@fill target", tok.line),
            agent_meta=_validate_expr_hygiene(agent_meta.strip(), "Agent metadata", tok.line),
            body=body, ret_expr=ret_expr, span=SourceSpan(tok.line, tok.col),
        )

    def _parse_extern(self) -> ExternDecl:
        tok = self.expect_lead("@extern")
        eid = _validate_hash_id(tok.rest, "@extern", tok.line)
        cap_tok = self.expect_lead("CAP:")
        cap_id = _validate_hash_id(cap_tok.rest, "@extern CAP", cap_tok.line)
        op_tok = self.expect_lead("OP:")
        op_name = _validate_ident(op_tok.rest, "@extern OP", op_tok.line)
        abi_tok = self.expect_lead("ABI:")
        abi_v = abi_tok.rest.strip()
        if abi_v not in ("C", "WASI"):
            raise SyntaxErrorAxiom(f"@extern ABI must be 'C' or 'WASI', got '{abi_v}'", abi_tok.line)
        sym_tok = self.expect_lead("SYMBOL:")
        raw_sym = sym_tok.rest.strip()
        if not (raw_sym.startswith('"') and raw_sym.endswith('"') and len(raw_sym) >= 3):
            raise SyntaxErrorAxiom(f"@extern SYMBOL must be a quoted identifier, got '{raw_sym}'", sym_tok.line)
        sym_name = _validate_ident(raw_sym[1:-1], "@extern SYMBOL", sym_tok.line)
        in_tok = self.expect_lead("IN:")
        out_tok = self.expect_lead("OUT:")
        out_v = _validate_expr_hygiene(out_tok.rest, "@extern OUT", out_tok.line, allow_hash=True)
        if "Origin:External" not in out_v:
            raise SyntaxErrorAxiom(
                f"@extern OUT MUST declare '<Origin:External>' epistemic taint: got '{out_v}'",
                out_tok.line,
            )
        bud_tok = self.expect_lead("BUDGET:")
        return ExternDecl(
            name=eid, cap=cap_id, op=op_name, abi=abi_v, symbol=sym_name,
            inputs=self._parse_params(in_tok.rest, in_tok.line),
            out_type=out_v,
            budget=self._parse_budget(bud_tok.rest, bud_tok.line),
            span=SourceSpan(tok.line, tok.col),
        )

    def _parse_import(self) -> ImportDecl:
        tok = self.expect_lead("@import")
        parts = tok.rest.split()
        if len(parts) == 1:
            mref, alias = parts[0], None
        elif len(parts) == 3 and parts[1] == "AS":
            mref = parts[0]
            alias = _validate_hash_id(parts[2], "@import alias", tok.line)
        else:
            raise SyntaxErrorAxiom(
                f"@import requires '#h3_<32hex> [AS #alias]' or '#pkg3_<32hex>': got '{tok.rest}'",
                tok.line, tok.col,
            )
        if RE_LEGACY_MERKLE_REF.match(mref):
            raise SyntaxErrorAxiom(
                f"@import legacy format '{mref}' rejected in Phase 21 (AX-MERKLE-SEC): "
                "use '#h3_<32hex>' / '#pkg3_<32hex>' (AX0x03)",
                tok.line, tok.col,
            )
        if not RE_MERKLE_REF.match(mref):
            raise SyntaxErrorAxiom(
                f"@import forbids mutable names/paths; must use canonical Merkle hash, got '{mref}'",
                tok.line, tok.col,
            )
        if mref.startswith(("#pkg_", "#pkg3_")) and alias is not None:
            raise SyntaxErrorAxiom("@import package cannot use 'AS #alias'", tok.line, tok.col)
        return ImportDecl(merkle_ref=mref, alias=alias, span=SourceSpan(tok.line, tok.col))

    def _parse_equiv(self) -> EquivDecl:
        tok = self.expect_lead("@equiv"); parts = tok.rest.split()
        if len(parts) != 2:
            raise SyntaxErrorAxiom(f"@equiv requires '#a #b': got '{tok.rest}'", tok.line)
        return EquivDecl(
            node_a=_validate_hash_id(parts[0], "@equiv node_a", tok.line),
            node_b=_validate_hash_id(parts[1], "@equiv node_b", tok.line), span=SourceSpan(tok.line, tok.col),
        )


def _validate_type_expr_wellformed(
    type_str: str,
    known_types: Set[str],
    line: int,
    allow_cap_param: bool = False,
) -> None:
    """P1-04: Rejects unknown types or garbage tokens in IN:, OUT:, and @type BASE:."""
    s = type_str.strip()
    if not s:
        raise SyntaxErrorAxiom("Empty type expression", line)
    if allow_cap_param and s.startswith("@cap#"):
        _validate_hash_id("#" + s[len("@cap#"):], "@cap parameter", line)
        return

    # Phase 20: epistemic origin is structural. Any origin-looking
    # annotation that is not exactly <Origin:External> or
    # <Origin:Model[, Conf>=X]> (case-sensitive) is a syntax error, never
    # silently clean data.
    import re as _re
    for _m in _re.finditer(r"<\s*origin\s*:[^>]*?(?:>=\s*[0-9]+(?:\.[0-9]+)?)?\s*>", s, _re.IGNORECASE):
        if not _re.fullmatch(r"<Origin:(External|Model)(?:\s*,\s*Conf>=[0-9]+(?:\.[0-9]+)?)?>", _m.group(0)):
            raise SyntaxErrorAxiom(f"Malformed epistemic annotation '{_m.group(0)}' in type '{s}'", line)
    # Phase 20 r2 / P0-11: unclosed origin annotation fails closed; the
    # annotation, when present at top level, must be the exact suffix.
    _oi = s.find("<Origin:")
    if _oi != -1 and not s.startswith(("Record[", "Union[", "List<", "Array<", "Stream<", "Map<")):
        _suffix = s[_oi:]
        if not _re.fullmatch(r"<Origin:(External|Model)(?:\s*,\s*Conf>=[0-9]+(?:\.[0-9]+)?)?>", _suffix):
            raise SyntaxErrorAxiom(f"Malformed/unclosed epistemic annotation '{_suffix}' in type '{s}'", line)
    elif _re.search(r"<\s*origin\s*:", s, _re.IGNORECASE) and not s.startswith(("Record[", "Union[", "List<", "Array<", "Stream<", "Map<")):
        raise SyntaxErrorAxiom(f"Malformed epistemic annotation in type '{s}'", line)
    # Composite types may carry origin annotations on inner fields/elements
    # (Phase 20 record-field taint); validate them structurally first.
    if s.startswith("Record[") and s.endswith("]"):
        for item in AxiomLL1Parser._parse_bracket_list(s[len("Record"):], line):
            if ":" not in item:
                raise SyntaxErrorAxiom(f"Malformed Record field '{item}'", line)
            fn, ft = item.split(":", 1)
            _validate_ident(fn.strip(), "Record field", line)
            _validate_type_expr_wellformed(ft.strip(), known_types, line)
        return
    if s.startswith("Union[") and s.endswith("]"):
        for item in AxiomLL1Parser._parse_bracket_list(s[len("Union"):], line):
            if ":" in item:
                vn, vt = item.split(":", 1)
                _validate_ident(vn.strip(), "Union variant", line)
                _validate_type_expr_wellformed(vt.strip(), known_types, line)
            else:
                _validate_ident(item.strip(), "Union variant", line)
        return
    origin_idx = s.find("<Origin:")
    core_t = s[:origin_idx].strip() if origin_idx != -1 else s

    if core_t in BUILTIN_PRIMITIVE_TYPES:
        return
    if core_t.startswith("Decimal<") and core_t.endswith(">"):
        if parse_decimal_scale(core_t) is None:
            raise SyntaxErrorAxiom(f"Invalid Decimal scale in '{core_t}' (must be 0..6)", line)
        return
    if core_t.startswith("#"):
        _validate_hash_id(core_t, "type reference", line)
        if core_t not in known_types:
            raise SyntaxErrorAxiom(f"Unknown @type '{core_t}'", line)
        return
    if core_t.startswith(("List<", "Array<", "Stream<")) and core_t.endswith(">"):
        inner_t = core_t[core_t.find("<") + 1 : -1].strip()
        _validate_type_expr_wellformed(inner_t, known_types, line)
        return
    if core_t.startswith("Map<") and core_t.endswith(">"):
        parts = AxiomLL1Parser._parse_bracket_list("[" + core_t[4:-1] + "]", line)
        if len(parts) != 2:
            raise SyntaxErrorAxiom(f"Map<K, V> requires 2 type arguments: got '{core_t}'", line)
        _validate_type_expr_wellformed(parts[0], known_types, line)
        _validate_type_expr_wellformed(parts[1], known_types, line)
        return
    if core_t.startswith("Record[") and core_t.endswith("]"):
        for item in AxiomLL1Parser._parse_bracket_list(core_t[len("Record"):], line):
            if ":" not in item:
                raise SyntaxErrorAxiom(f"Malformed Record field '{item}'", line)
            fn, ft = item.split(":", 1)
            _validate_ident(fn.strip(), "Record field", line)
            _validate_type_expr_wellformed(ft.strip(), known_types, line)
        return
    if core_t.startswith("Union[") and core_t.endswith("]"):
        for item in AxiomLL1Parser._parse_bracket_list(core_t[len("Union"):], line):
            if ":" in item:
                vn, vt = item.split(":", 1)
                _validate_ident(vn.strip(), "Union variant", line)
                _validate_type_expr_wellformed(vt.strip(), known_types, line)
            else:
                _validate_ident(item.strip(), "Union variant", line)
        return
    if core_t.startswith("Enum[") and core_t.endswith("]"):
        for item in AxiomLL1Parser._parse_bracket_list(core_t[len("Enum"):], line):
            _validate_ident(item.strip(), "Enum variant", line)
        return

    raise SyntaxErrorAxiom(f"Unknown or malformed type '{type_str}'", line)


def _collect_variant_ctors(prog: ProgramAST) -> Set[str]:
    ctors: Set[str] = {"Approved", "Rejected", "Ok", "Err", "Escalated", "Return"}
    for t in prog.types:
        for vn, _ in t.variants:
            ctors.add(vn)
    return ctors


def _validate_capsule_symbols(
    body: List[Instruction],
    ret_expr: str,
    param_names: Set[str],
    cap_handles: Set[str],
    spec: Optional[SpecBlock],
    allow_float: bool,
    allow_uint64: bool,
    known_types: Set[str],
    ctors: Set[str],
    line_base: int,
) -> None:
    """P1-03 & P1-04: Enforces complete symbol scope & literal bounds across SPEC, BODY, and RET."""
    if spec is not None:
        for pre in spec.pre:
            try:
                validate_general_expr_ast(pre, param_names, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="PRE")
            except SafeExprError as exc:
                raise SyntaxErrorAxiom(str(exc), line_base)
        for post in spec.post:
            try:
                validate_general_expr_ast(post, param_names | {"OUT"}, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="POST")
            except SafeExprError as exc:
                raise SyntaxErrorAxiom(str(exc), line_base)
        loop_vars: Set[str] = set()
        for ins in body:
            if ins.op == "LOOP":
                lp = parse_loop_args(ins.args)
                if lp:
                    loop_vars.update(k for k, _ in lp.inits)
        for inv in spec.inv:
            try:
                validate_general_expr_ast(inv, param_names | loop_vars, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="INV")
            except SafeExprError as exc:
                raise SyntaxErrorAxiom(str(exc), line_base)
        for dec in spec.decreases:
            try:
                validate_general_expr_ast(dec, param_names | loop_vars, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="DECREASES")
            except SafeExprError as exc:
                raise SyntaxErrorAxiom(str(exc), line_base)

    in_scope: Set[str] = set(param_names)
    defined_regs: Set[str] = set()
    for ins in body:
        ln = ins.span.line if ins.span else line_base
        if not RE_REG.match(ins.reg) or ins.reg[1:] in C_RESERVED_KEYWORDS:
            raise SyntaxErrorAxiom(f"Invalid SSA register '{ins.reg}'", ln)
        if ins.reg in defined_regs:
            raise SyntaxErrorAxiom(f"Duplicate SSA register '{ins.reg}'", ln)
        if ins.op not in VALID_OPCODES:
            raise SyntaxErrorAxiom(f"Unknown opcode '{ins.op}'", ln)
        _validate_expr_hygiene(
            ins.args, f"opcode {ins.op}", ln,
            allow_hash=(ins.op in ("INFER", "HOLE", "CALL", "CONSTRUCT", "MATCH", "SPAWN", "MAP", "PAR_MAP", "FILTER", "FOLD", "PROJECT", "LEN", "SLICE", "CONCAT", "FIND", "PARSE_INT", "BYTES_VIEW")),
            allow_str_lit=(ins.op in ("CONST", "VAL", "CONSTRUCT", "CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW", "CALL")),
        )
        op, args = ins.op, ins.args.strip()
        try:
            if op == "LOOP":
                lp = parse_loop_args(args)
                if lp is None:
                    raise SyntaxErrorAxiom(f"Malformed LOOP '{args}'", ln)
                lvars = {k for k, _ in lp.inits}
                if {k for k, _ in lp.steps} != lvars:
                    raise SyntaxErrorAxiom("LOOP STEP variables must match LOOP init variables", ln)
                for _, init_e in lp.inits:
                    validate_general_expr_ast(init_e, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="LOOP INIT")
                validate_general_expr_ast(lp.cond, in_scope | lvars, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="LOOP WHILE")
                for _, step_e in lp.steps:
                    validate_general_expr_ast(step_e, in_scope | lvars, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="LOOP STEP")
                validate_general_expr_ast(lp.yield_expr, in_scope | lvars, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="LOOP YIELD")
            else:
                AxiomLL1Parser._validate_opcode_syntax(op, args, ln)
                if op in ("CONST", "VAL"):
                    validate_general_expr_ast(args, in_scope if op == "VAL" else set(), allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=op)
                elif op in UNARY_BRACKET_OPS | BINARY_BRACKET_OPS | TERNARY_BRACKET_OPS:
                    for item in AxiomLL1Parser._parse_bracket_list(args, ln):
                        validate_general_expr_ast(item, in_scope, allow_float=allow_float, allow_str=(op in ("CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW")), allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=op)
                elif op == "PROJECT":
                    items = AxiomLL1Parser._parse_bracket_list(args, ln)
                    validate_general_expr_ast(items[0], in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="PROJECT src")
                elif op in ("MAP", "PAR_MAP", "FILTER", "FOLD"):
                    items = AxiomLL1Parser._parse_bracket_list(args, ln)
                    for it in items:
                        if it.startswith("#"):
                            _validate_hash_id(it, f"{op} target", ln)
                        else:
                            validate_general_expr_ast(it, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=op)
                elif op in ("CALL", "HOLE", "INFER", "SPAWN"):
                    idx_b = args.find("[")
                    tgt = args[:idx_b].strip()
                    if tgt.startswith("#"):
                        _validate_hash_id(tgt, f"{op} target", ln)
                    elif "." in tgt:
                        ch_name, op_nm = tgt.split(".", 1)
                        _validate_ident(ch_name, "capability handle", ln)
                        _validate_ident(op_nm, "capability op", ln)
                    for it in AxiomLL1Parser._parse_bracket_list(args[idx_b:], ln):
                        validate_general_expr_ast(it, in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=f"{op} arg")
                elif op == "GUARD":
                    cond_s, else_s = args.split("ELSE", 1)
                    validate_general_expr_ast(cond_s.strip(), in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="GUARD cond")
                    ret_s = else_s.strip()[4:].strip()
                    validate_general_expr_ast(ret_s, in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="GUARD_RET")
                elif op == "GATE":
                    head_s, tail_s = args.split("REQUIRE", 1)
                    req_s, else_s = tail_s.split("ELSE", 1)
                    src_tok = head_s.strip()
                    validate_general_expr_ast(src_tok, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="GATE src")
                    gate_syms = set(in_scope) | {"Conf", "val", "OUT", "risk", "amount", "vendor"}
                    validate_general_expr_ast(req_s.strip(), gate_syms, allow_float=True, allow_uint64=allow_uint64, allow_Constructors=ctors, context="GATE REQUIRE")
                    ret_s = else_s.strip()[4:].strip()
                    validate_general_expr_ast(ret_s, in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_Constructors=ctors, context="GATE_RET")
                elif op == "MATCH":
                    idx_b = args.find("[")
                    scrut = args[:idx_b].strip()
                    validate_general_expr_ast(scrut, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="MATCH scrutinee")
                    for arm in AxiomLL1Parser._parse_bracket_list(args[idx_b:], ln):
                        if "=>" not in arm:
                            raise SyntaxErrorAxiom(f"Malformed MATCH arm '{arm}'", ln)
                        pat, rhs_a = arm.split("=>", 1)
                        m_p = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)(?:\(([A-Za-z_][A-Za-z0-9_]*)\))?", pat.strip())
                        if not m_p:
                            raise SyntaxErrorAxiom(f"Malformed MATCH pattern '{pat.strip()}'", ln)
                        arm_scope = set(in_scope)
                        if m_p.group(2):
                            _validate_ident(m_p.group(2), "MATCH binding", ln)
                            arm_scope.add(m_p.group(2))
                        validate_general_expr_ast(rhs_a.strip(), arm_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="MATCH arm")
                elif op == "CONSTRUCT":
                    m_uc = RE_UNION_CONSTRUCT.match(args)
                    if m_uc:
                        u_tid, u_var, u_pay = m_uc.group(1), m_uc.group(2), m_uc.group(3)
                        _validate_hash_id(u_tid, "CONSTRUCT Union", ln)
                        _validate_ident(u_var, "CONSTRUCT Union variant", ln)
                        if u_tid not in known_types:
                            raise SyntaxErrorAxiom(f"CONSTRUCT references unknown @type '{u_tid}'", ln)
                        if u_pay is not None and u_pay.strip():
                            validate_general_expr_ast(u_pay.strip(), in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="CONSTRUCT Union payload")
                    else:
                        idx_b = args.find("[")
                        kind = args[:idx_b].strip()
                        items = AxiomLL1Parser._parse_bracket_list(args[idx_b:], ln)
                        if kind.startswith("#"):
                            _validate_hash_id(kind, "CONSTRUCT Record", ln)
                            if kind not in known_types:
                                raise SyntaxErrorAxiom(f"CONSTRUCT references unknown @type '{kind}'", ln)
                            for it in items:
                                if ":" not in it:
                                    raise SyntaxErrorAxiom(f"Record CONSTRUCT requires 'field: expr', got '{it}'", ln)
                                fn_s, fv_s = it.split(":", 1)
                                _validate_ident(fn_s.strip(), "Record field", ln)
                                validate_general_expr_ast(fv_s.strip(), in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="CONSTRUCT field")
                        elif kind == "Map":
                            for it in items:
                                if ":" not in it:
                                    raise SyntaxErrorAxiom(f"Map CONSTRUCT requires 'k: v', got '{it}'", ln)
                                ks, vs = it.split(":", 1)
                                validate_general_expr_ast(ks.strip(), in_scope, allow_uint64=allow_uint64, context="Map key")
                                validate_general_expr_ast(vs.strip(), in_scope, allow_uint64=allow_uint64, context="Map val")
                        elif kind in ("Slice", "Fill", "Bytes"):
                            for it in items:
                                validate_general_expr_ast(it, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=f"CONSTRUCT {kind}")
                        else:
                            raise SyntaxErrorAxiom(f"Unknown CONSTRUCT kind '{kind}'", ln)
        except SafeExprError as exc:
            raise SyntaxErrorAxiom(str(exc), ln)

        defined_regs.add(ins.reg)
        in_scope.add(ins.reg)

    _validate_expr_hygiene(ret_expr, "RET", line_base, allow_hash=True, allow_str_lit=True)
    try:
        validate_general_expr_ast(ret_expr, in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="RET")
    except SafeExprError as exc:
        raise SyntaxErrorAxiom(str(exc), line_base)


def validate_wellformed_ast(prog: ProgramAST) -> ProgramAST:
    """
    Phase 18 (`P1-03`, `P1-04`, `P2-06`): Complete post-L1 and post-L0 AST & Symbol-Table Validator.
    """
    if prog.version not in ("v0.1", "v1.0") or prog.profile not in VALID_PROFILES:
        raise SyntaxErrorAxiom(f"Invalid program version/profile: {prog.version} {prog.profile}", 1)

    seen_types: Set[str] = set()
    for t in prog.types:
        ln = t.span.line if t.span else 1
        _validate_hash_id(t.name, "@type", ln)
        if t.name in seen_types:
            raise SyntaxErrorAxiom(f"Duplicate @type declaration '{t.name}'", ln)
        seen_types.add(t.name)

    for t in prog.types:
        ln = t.span.line if t.span else 1
        _validate_expr_hygiene(t.base, "@type BASE", ln, allow_hash=True)
        _validate_type_expr_wellformed(t.base, seen_types, ln)
        for r in t.rules:
            _validate_expr_hygiene(r, "@type RULE", ln)
            try:
                validate_general_expr_ast(r, {"self"}, allow_float=True, allow_uint64=True, context="@type RULE")
            except SafeExprError as exc:
                raise SyntaxErrorAxiom(str(exc), ln)
        if t.kind == "RECORD":
            for fld_n, fld_t in t.fields:
                _validate_ident(fld_n, "Record field", ln)
                _validate_type_expr_wellformed(fld_t, seen_types, ln)

    for c in prog.caps:
        ln = c.span.line if c.span else 1
        _validate_hash_id(c.name, "@cap", ln)
        for op_a in c.allow:
            _validate_ident(op_a, "@cap ALLOW", ln)
        for op_d in c.deny:
            _validate_ident(op_d, "@cap DENY", ln)

    seen_externs: Set[str] = set()
    for e in prog.externs:
        ln = e.span.line if e.span else 1
        _validate_hash_id(e.name, "@extern", ln)
        if e.name in seen_externs:
            raise SyntaxErrorAxiom(f"Duplicate @extern declaration '{e.name}'", ln)
        seen_externs.add(e.name)
        _validate_hash_id(e.cap, "@extern CAP", ln)
        _validate_ident(e.op, "@extern OP", ln)
        _validate_ident(e.symbol, "@extern SYMBOL", ln)
        if e.abi not in ("C", "WASI"):
            raise SyntaxErrorAxiom(f"Invalid @extern ABI '{e.abi}'", ln)
        for pn, pt in e.inputs:
            _validate_ident(pn, "@extern param", ln)
            _validate_type_expr_wellformed(pt, seen_types, ln)
        if "Origin:External" not in e.out_type:
            raise SyntaxErrorAxiom(f"@extern '{e.name}' OUT must declare <Origin:External>", ln)
        _validate_type_expr_wellformed(e.out_type, seen_types, ln)

    seen_infers: Set[str] = set()
    ctors = _collect_variant_ctors(prog)
    for inf in prog.infers:
        ln = inf.span.line if inf.span else 1
        _validate_hash_id(inf.name, "@infer", ln)
        if inf.name in seen_infers:
            raise SyntaxErrorAxiom(f"Duplicate @infer declaration '{inf.name}'", ln)
        seen_infers.add(inf.name)
        for pn, pt in inf.inputs:
            _validate_ident(pn, "@infer param", ln)
            _validate_type_expr_wellformed(pt, seen_types, ln)
        base_inf_out = inf.out_type.split("<Origin:Model", 1)[0].strip()
        _validate_type_expr_wellformed(base_inf_out, seen_types, ln)
        _validate_expr_hygiene(inf.verify, "@infer VERIFY", ln)
        _validate_expr_hygiene(inf.fallback, "@infer FALLBACK", ln)
        try:
            validate_general_expr_ast(inf.verify, {"OUT"} | {pn for pn, _ in inf.inputs}, allow_float=True, allow_Constructors=ctors, context="@infer VERIFY")
        except SafeExprError as exc:
            raise SyntaxErrorAxiom(str(exc), ln)

    seen_holes: Dict[str, HoleDecl] = {}
    for h in prog.holes:
        ln = h.span.line if h.span else 1
        _validate_hash_id(h.name, "?hole", ln)
        if h.name in seen_holes:
            raise SyntaxErrorAxiom(f"Duplicate ?hole declaration '{h.name}'", ln)
        seen_holes[h.name] = h
        if h.proof_tier not in VALID_TIERS:
            raise SyntaxErrorAxiom(f"Invalid ?hole TIER '{h.proof_tier}'", ln)
        pnames: Set[str] = set()
        for pn, pt in h.inputs:
            _validate_ident(pn, "?hole param", ln)
            _validate_type_expr_wellformed(pt, seen_types, ln, allow_cap_param=True)
            if not pt.startswith("@cap#"):
                pnames.add(pn)
        _validate_type_expr_wellformed(h.out_type, seen_types, ln)
        eff = effective_domain(h, prog.profile)
        allow_fp = eff in ("@tensor", "@finance") or any(is_tensor_type(pt) or is_decimal_type(pt) for _, pt in h.inputs) or is_tensor_type(h.out_type) or is_decimal_type(h.out_type)
        allow_u64 = eff == "@systems" or any(is_systems_type(pt) for _, pt in h.inputs) or is_systems_type(h.out_type)
        _validate_capsule_symbols([], "0", pnames, set(), h.spec, allow_fp, allow_u64, seen_types, ctors, ln)

    seen_nodes: Set[str] = set()
    for n in prog.nodes:
        ln = n.span.line if n.span else 1
        _validate_hash_id(n.name, "@node", ln)
        if n.name in seen_nodes or n.name in seen_holes:
            raise SyntaxErrorAxiom(f"Duplicate capsule declaration '{n.name}'", ln)
        seen_nodes.add(n.name)
        if n.proof_tier not in VALID_TIERS:
            raise SyntaxErrorAxiom(f"Invalid @node TIER '{n.proof_tier}'", ln)
        if n.domain is not None and (n.domain not in VALID_PROFILES or n.domain == "@multitheory"):
            raise SyntaxErrorAxiom(f"Invalid @node DOMAIN '{n.domain}'", ln)
        for cid in n.caps:
            _validate_hash_id(cid, "@node CAPS", ln)
        pnames = set()
        cap_handles: Set[str] = set()
        for pn, pt in n.inputs:
            _validate_ident(pn, "@node param", ln)
            if pn in pnames or pn in cap_handles:
                raise SyntaxErrorAxiom(f"Duplicate parameter '{pn}' in {n.name}", ln)
            _validate_type_expr_wellformed(pt, seen_types, ln, allow_cap_param=True)
            if pt.startswith("@cap#"):
                cap_handles.add(pn)
            else:
                pnames.add(pn)
        _validate_type_expr_wellformed(n.out_type, seen_types, ln)
        for bk, bv in n.budget.items():
            _validate_ident(bk, "budget key", ln)
            _validate_expr_hygiene(bv, "budget value", ln)
        eff = effective_domain(n, prog.profile)
        allow_fp = eff in ("@tensor", "@finance") or any(is_tensor_type(pt) or is_decimal_type(pt) for _, pt in n.inputs) or is_tensor_type(n.out_type) or is_decimal_type(n.out_type)
        allow_u64 = eff == "@systems" or any(is_systems_type(pt) for _, pt in n.inputs) or is_systems_type(n.out_type)
        for tv in n.spec.tests:
            for iv in tv.inputs + [tv.expected]:
                if isinstance(iv, int) and not isinstance(iv, bool):
                    try:
                        check_int_literal_range(iv, allow_uint64=allow_u64, context=f"TEST in {n.name}")
                    except SafeExprError as exc:
                        raise SyntaxErrorAxiom(str(exc), ln)
        rec_fields = {fn for td in prog.types if td.kind == "RECORD" for fn, _ in td.fields}
        _validate_capsule_symbols(n.body, n.ret_expr, pnames | rec_fields if any(i.op == "GATE" for i in n.body) else pnames, cap_handles, n.spec, allow_fp, allow_u64, seen_types, ctors, ln)
        if rec_fields - pnames:
            _validate_non_gate_strict_params(n.body, n.ret_expr, pnames, n.spec, allow_fp, allow_u64, ctors, ln)

    seen_fills: Set[str] = set()
    for fl in prog.fills:
        ln = fl.span.line if fl.span else 1
        _validate_hash_id(fl.hole_name, "@fill target", ln)
        _validate_expr_hygiene(fl.agent_meta, "@fill BY", ln)
        if fl.hole_name in seen_fills:
            raise SyntaxErrorAxiom(f"Duplicate @fill for '{fl.hole_name}'", ln)
        seen_fills.add(fl.hole_name)
        if fl.hole_name in seen_holes:
            hd = seen_holes[fl.hole_name]
            hpnames = {pn for pn, pt in hd.inputs if not pt.startswith("@cap#")}
            hcaps = {pn for pn, pt in hd.inputs if pt.startswith("@cap#")}
            eff = effective_domain(hd, prog.profile)
            allow_fp = eff in ("@tensor", "@finance") or any(is_tensor_type(pt) or is_decimal_type(pt) for _, pt in hd.inputs)
            allow_u64 = eff == "@systems" or any(is_systems_type(pt) for _, pt in hd.inputs)
            _validate_capsule_symbols(fl.body, fl.ret_expr, hpnames, hcaps, None, allow_fp, allow_u64, seen_types, ctors, ln)

    for eq in prog.equivs:
        ln = eq.span.line if eq.span else 1
        _validate_hash_id(eq.node_a, "@equiv", ln)
        _validate_hash_id(eq.node_b, "@equiv", ln)

    return prog


def _validate_non_gate_strict_params(
    body: List[Instruction],
    ret_expr: str,
    strict_params: Set[str],
    spec: SpecBlock,
    allow_fp: bool,
    allow_u64: bool,
    ctors: Set[str],
    line_base: int,
) -> None:
    for pre in spec.pre:
        try:
            validate_general_expr_ast(pre, strict_params, allow_float=allow_fp, allow_uint64=allow_u64, allow_Constructors=ctors, context="PRE")
        except SafeExprError as exc:
            raise SyntaxErrorAxiom(str(exc), line_base)
    for post in spec.post:
        try:
            validate_general_expr_ast(post, strict_params | {"OUT"}, allow_float=allow_fp, allow_uint64=allow_u64, allow_Constructors=ctors, context="POST")
        except SafeExprError as exc:
            raise SyntaxErrorAxiom(str(exc), line_base)
    strict_loop_vars: Set[str] = set()
    for ins_l in body:
        if ins_l.op == "LOOP":
            lp_s = parse_loop_args(ins_l.args)
            if lp_s: strict_loop_vars.update(k for k, _ in lp_s.inits)
    for dec in spec.decreases:
        try:
            validate_general_expr_ast(dec, strict_params | strict_loop_vars, allow_float=allow_fp, allow_uint64=allow_u64, allow_Constructors=ctors, context="DECREASES")
        except SafeExprError as exc:
            raise SyntaxErrorAxiom(str(exc), line_base)
    in_scope = set(strict_params)
    for ins in body:
        ln = ins.span.line if ins.span else line_base
        op, args = ins.op, ins.args.strip()
        try:
            if op in ("CONST", "VAL"):
                validate_general_expr_ast(args, in_scope if op == "VAL" else set(), allow_float=allow_fp, allow_str=True, allow_uint64=allow_u64, allow_qconst=True, allow_Constructors=ctors, context=op)
            elif op in UNARY_BRACKET_OPS | BINARY_BRACKET_OPS | TERNARY_BRACKET_OPS:
                for it in AxiomLL1Parser._parse_bracket_list(args, ln):
                    validate_general_expr_ast(it, in_scope, allow_float=allow_fp, allow_str=(op in ("CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW")), allow_uint64=allow_u64, allow_qconst=True, allow_Constructors=ctors, context=op)
        except SafeExprError as exc:
            raise SyntaxErrorAxiom(str(exc), ln)
        in_scope.add(ins.reg)
    try:
        validate_general_expr_ast(ret_expr, in_scope, allow_float=allow_fp, allow_str=True, allow_uint64=allow_u64, allow_qconst=True, allow_Constructors=ctors, context="RET")
    except SafeExprError as exc:
        raise SyntaxErrorAxiom(str(exc), line_base)


def parse_l1(src: str, validate_symbols: bool = True) -> ProgramAST:
    prog = AxiomLL1Parser(AxiomLexer.tokenize(src)).parse_program()
    return validate_wellformed_ast(prog) if validate_symbols else prog
