"""
Dual-Layer Isomorphic IR Codec (L1 Canonical ASCII <-> L0 Binary Merkle-DAG, Phase 18 `AX-PARSE-SAFE`).
- L1: Universal ASCII LL(1) Stream with Semantic Named SSA Registers (`%net_payout`, `ADR-002.1`)
- L0: Binary Merkle-DAG (`AX0\x03` since Phase 21 `AX-MERKLE-SEC`; legacy `AX0\x01`/`AX0\x02` artifacts are rejected with `LegacyFormatUnsupportedError`)
Note: The legacy ASCII `<AX_NODE>` L2 surface format was permanently retired in Phase 18 (`P0-27`).
"""
import ast, hashlib, re, struct
from typing import Any, Dict, List, Optional, Tuple
from .tiers import DeclaredTier
from .ast_nodes import FillDecl, HoleDecl, Instruction, NodeDecl, ProgramAST, SpecBlock, TestVector, infer_program_profile
from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast


class LegacyFormatUnsupportedError(ValueError):
    """Raised when a legacy L0 artifact (`AX0x01`/`AX0x02`, `#h_<12hex>`) is
    presented where the Phase 21 `AX0x03`/`#h3_` format is required.
    Subclasses `ValueError` so pre-existing `except ValueError` callers keep
    failing closed."""

_BIN_OP_TO_U16: Dict[str, int] = {
    "CONST": 0xE018, "VAL": 0xE019, "CONSTRUCT": 0xE01A, "PROJECT": 0xE01B, "UPDATE_LINEAR": 0xE01C,
    "MAP": 0xE01D, "FILTER": 0xE01E, "FOLD": 0xE01F, "GT": 0xE020, "GUARD": 0xE021, "GATE": 0xE022,
    "MATCH": 0xE023, "CALL": 0xE024, "PAR_MAP": 0xE025, "STATE_DELTA": 0xE026, "INFER": 0xE027,
    "HOLE": 0xE028, "ADD": 0xE029, "SUB": 0xE02A, "MUL": 0xE02B, "DIV": 0xE02C, "EQ": 0xE02D,
    "LT": 0xE02E, "RET": 0xE02F, "LOOP": 0xE040, "BAND": 0xE041, "BOR": 0xE042, "BXOR": 0xE043,
    "BNOT": 0xE044, "SHL": 0xE045, "SHR": 0xE046, "FADD": 0xE047, "FSUB": 0xE048, "FMUL": 0xE049,
    "FDIV": 0xE04A, "FCLAMP": 0xE04B, "FABS": 0xE04C, "DADD": 0xE04D, "DSUB": 0xE04E, "DMUL": 0xE04F,
    "DDIV": 0xE050, "SPAWN": 0xE051, "AWAIT": 0xE052, "CHAN_NEW": 0xE053, "SEND": 0xE054, "RECV": 0xE055,
    "PERSIST_LOAD": 0xE056, "PERSIST_STORE": 0xE057, "PERSIST_DELTA": 0xE058,
    "LEN": 0xE05A, "SLICE": 0xE05B, "CONCAT": 0xE05C, "FIND": 0xE05D, "PARSE_INT": 0xE05E, "BYTES_VIEW": 0xE05F,
    "BV_TO_INT": 0xE061, "INT_TO_DEC": 0xE062, "DEC_TO_FLOAT": 0xE063,
}
_U16_TO_BIN_OP: Dict[int, str] = {hx: op for op, hx in _BIN_OP_TO_U16.items()}
L0_MAGIC = b"AX0\x01"
COMMUTATIVE_OPS = {"ADD", "MUL", "BAND", "BOR", "BXOR", "FADD", "FMUL", "DADD", "DMUL"}


def _desugar_val_to_canonical_ops(body: List[Instruction]) -> List[Instruction]:
    out: List[Instruction] = []
    tmp_counter = 0
    for ins in body:
        if ins.op != "VAL":
            out.append(ins); continue
        raw = ins.args.strip()
        py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", raw)
        try: tree = ast.parse(py_s, mode="eval").body
        except SyntaxError: out.append(ins); continue

        def unmap(name: str) -> str:
            return ("%" + name[6:]) if name.startswith("__AXR_") else name

        def lower_expr(expr: ast.AST, target_reg: str) -> Tuple[Optional[str], bool]:
            nonlocal tmp_counter
            if isinstance(expr, ast.Constant) and isinstance(expr.value, int) and not isinstance(expr.value, bool):
                return str(expr.value), False
            if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.USub) and isinstance(expr.operand, ast.Constant) and isinstance(expr.operand.value, int):
                return str(-expr.operand.value), False
            if isinstance(expr, ast.Name): return unmap(expr.id), False
            if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub, ast.Mult)):
                op_name = "ADD" if isinstance(expr.op, ast.Add) else ("SUB" if isinstance(expr.op, ast.Sub) else "MUL")
                if isinstance(expr.left, ast.BinOp):
                    ltmp = f"%_c{tmp_counter}"; tmp_counter += 1; l_ref, _ = lower_expr(expr.left, ltmp)
                else: l_ref, _ = lower_expr(expr.left, "")
                if l_ref is None: return None, False
                if isinstance(expr.right, ast.BinOp):
                    rtmp = f"%_c{tmp_counter}"; tmp_counter += 1; r_ref, _ = lower_expr(expr.right, rtmp)
                else: r_ref, _ = lower_expr(expr.right, "")
                if r_ref is None: return None, False
                out.append(Instruction(reg=target_reg, op=op_name, args=f"[{l_ref}, {r_ref}]", span=ins.span))
                return target_reg, True
            return None, False

        if isinstance(tree, ast.Constant) and isinstance(tree.value, int) and not isinstance(tree.value, bool):
            out.append(Instruction(reg=ins.reg, op="CONST", args=str(tree.value), span=ins.span))
        elif isinstance(tree, ast.BinOp) and isinstance(tree.op, (ast.Add, ast.Sub, ast.Mult)):
            snap = len(out)
            res_ref, emitted = lower_expr(tree, ins.reg)
            if not emitted or res_ref is None:
                del out[snap:]; out.append(ins)
        else:
            out.append(ins)
    return out


_STR_LIT_RE = re.compile(r'"[^"]*"')
_REF_TOKEN_RE = re.compile(r"#[A-Za-z_][A-Za-z0-9_]*")
_CALLEE_OPS = ("CALL", "SPAWN", "MAP", "FILTER", "FOLD", "PAR_MAP")


def _budget_canon(budget: Dict[str, str]) -> str:
    """Canonical budget encoding. `Latency` is informative metadata outside
    SPEC (AX-PLAN-001 v5.3) and never enters any Merkle hash (Phase 21)."""
    return ",".join(f"{k}{v}" for k, v in sorted(budget.items()) if k != "Latency")


def _canon_expr(expr: str, norm: Dict[str, str]) -> str:
    """Alpha-normalizing canonical form (Phase 21, P0-14).

    String literals become `Q<len>:<content>` (byte length, content
    verbatim), so `"a b"` and `"ab"` can never collide. Register
    substitution and whitespace removal apply only outside literals.
    """
    def _canon_code(seg: str) -> str:
        out = seg
        for k in sorted(norm.keys(), key=len, reverse=True):
            out = re.sub(rf"(?<![A-Za-z0-9_%]){re.escape(k)}(?![A-Za-z0-9_])", norm[k], out)
        return re.sub(r"\s+", "", out)

    pieces: List[str] = []
    pos = 0
    for m in _STR_LIT_RE.finditer(expr):
        if m.start() > pos:
            pieces.append(_canon_code(expr[pos:m.start()]))
        content = m.group(0)[1:-1]
        pieces.append(f"Q{len(content.encode('utf-8'))}:{content}")
        pos = m.end()
    if pos < len(expr) or not pieces:
        pieces.append(_canon_code(expr[pos:]))
    return "".join(pieces)


def _split_top_level_commas(s: str) -> List[str]:
    """Split on commas outside brackets/parens and outside string literals."""
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    in_str = False
    for ch in s:
        if in_str:
            buf.append(ch)
            if ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            buf.append(ch)
            continue
        if ch in "[(":
            depth += 1
        elif ch in "])":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _canon_ops(canon_body: List[Instruction], norm: Dict[str, str]) -> List[str]:
    canon_ops: List[str] = []
    for ins in canon_body:
        c_args = _canon_expr(ins.args, norm)
        if ins.op in COMMUTATIVE_OPS:
            stripped = ins.args.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                raw_parts = _split_top_level_commas(stripped[1:-1])
                if len(raw_parts) == 2:
                    c_parts = sorted(_canon_expr(part, norm) for part in raw_parts)
                    c_args = "[" + ",".join(c_parts) + "]"
        canon_ops.append(f"{ins.op}({c_args})")
    return canon_ops


def _node_ref_names(node: NodeDecl) -> set:
    """All `#name` tokens a node depends on (types, caps, body, RET)."""
    refs = set()
    for _, pt in node.inputs:
        refs.update(_REF_TOKEN_RE.findall(pt))
    refs.update(_REF_TOKEN_RE.findall(node.out_type))
    refs.update(node.caps)
    for ins in node.body:
        refs.update(_REF_TOKEN_RE.findall(ins.args))
    refs.update(_REF_TOKEN_RE.findall(node.ret_expr))
    refs.discard(node.name)
    return refs


def _node_payload_parts(node: NodeDecl) -> List[str]:
    canon_body = _desugar_val_to_canonical_ops(node.body)
    norm = {pname: f"$I{idx}" for idx, (pname, _) in enumerate(node.inputs)}
    for idx, instr in enumerate(canon_body): norm[instr.reg] = f"$R{idx}"

    tests_canon = ";".join(f"[{','.join(map(str, tv.inputs))}]=>{tv.expected}" for tv in node.spec.tests)
    return [
        "NODE", "IN:" + ",".join(re.sub(r"\s+", "", t) for _, t in node.inputs),
        "OUT:" + re.sub(r"\s+", "", node.out_type), "CAPS:" + ",".join(sorted(node.caps)),
        "BUDGET:" + _budget_canon(node.budget), "DOMAIN:" + (node.domain or ""), "TIER:" + node.proof_tier,
        "PRE:" + ";".join(_canon_expr(x, norm) for x in node.spec.pre),
        "POST:" + ";".join(_canon_expr(x, norm) for x in node.spec.post),
        "INV:" + ";".join(_canon_expr(x, norm) for x in node.spec.inv),
        "DECREASES:" + ";".join(_canon_expr(x, norm) for x in node.spec.decreases),
        "TEST:" + tests_canon, "BODY:" + ";".join(_canon_ops(canon_body, norm)),
        "RET:" + _canon_expr(node.ret_expr, norm),
    ]


def compute_node_merkle_hash(node: NodeDecl) -> str:
    """Intrinsic (node-local) Merkle identity, `#h3_<32hex>` (128-bit
    published digest, Phase 21 P1-14). Reproduced bit-for-bit by the
    native C11 compiler (`axiom-native hash` parity, Phase 16)."""
    payload = "|".join(_node_payload_parts(node))
    return "#h3_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def compute_program_hashes_v3(prog: ProgramAST) -> Dict[str, str]:
    """Transitive program-level Merkle identities (`#h3_`) per node name.

    Binds, beyond the intrinsic node payload: the `@cap` definitions the
    node references (P0-17), the transitive `#h3_` of every callee
    (CALL/SPAWN/MAP/FILTER/FOLD/PAR_MAP, P0-13), fill hashes of HOLEs it
    uses, and the definitions of referenced `@extern`/`@infer`/`@type`
    decls. Cyclic call graphs use a deterministic `CYCLE:<name>`
    placeholder on the back-edge instead of recursing forever.
    """
    nodes_by_name = {n.name: n for n in prog.nodes}
    caps_by_name = {c.name: c for c in prog.caps}
    externs_by_name = {e.name: e for e in prog.externs}
    infers_by_name = {i.name: i for i in prog.infers}
    types_by_name = {t.name: t for t in prog.types}
    holes_by_name = {h.name: h for h in prog.holes}
    fills_by_hole = {f.hole_name: f for f in prog.fills}
    memo: Dict[str, str] = {}

    def _callees(node: NodeDecl) -> List[str]:
        found = set()
        for ins in node.body:
            if ins.op in _CALLEE_OPS:
                for tok in _REF_TOKEN_RE.findall(ins.args):
                    if tok in nodes_by_name:
                        found.add(tok)
        return sorted(found)

    def _hash_node(name: str, stack: Tuple[str, ...]) -> str:
        if name in memo:
            return memo[name]
        if name in stack:
            return f"CYCLE:{name}"
        node = nodes_by_name[name]
        parts = _node_payload_parts(node)

        cap_parts = []
        for cap_name in sorted(node.caps):
            c = caps_by_name.get(cap_name)
            cap_parts.append(
                f"{cap_name}={','.join(sorted(c.allow))}/{','.join(sorted(c.deny))}" if c else f"{cap_name}=UNDEFINED"
            )
        parts.append("CAPDEFS:" + ";".join(cap_parts))

        callee_parts = [f"{callee}={_hash_node(callee, stack + (name,))}" for callee in _callees(node)]
        parts.append("CALLEES:" + ";".join(callee_parts))

        refs = _node_ref_names(node)
        hole_parts = []
        for hole_name in sorted(refs & set(holes_by_name)):
            fl = fills_by_hole.get(hole_name)
            hole_parts.append(
                f"{hole_name}={compute_fill_merkle_hash(holes_by_name[hole_name], fl) if fl else 'UNFILLED'}"
            )
        parts.append("HOLES:" + ";".join(hole_parts))

        ext_parts = []
        for ext_name in sorted(refs & set(externs_by_name)):
            e = externs_by_name[ext_name]
            ext_parts.append("|".join([
                e.name, e.cap, e.op, e.abi, e.symbol,
                ",".join(f"{k}:{t}" for k, t in e.inputs), e.out_type, _budget_canon(e.budget),
            ]))
        parts.append("EXTDEFS:" + ";".join(ext_parts))

        inf_parts = []
        for inf_name in sorted(refs & set(infers_by_name)):
            inf = infers_by_name[inf_name]
            inf_parts.append("|".join([
                inf.name, ",".join(f"{k}:{t}" for k, t in inf.inputs), inf.out_type,
                repr(inf.min_conf), inf.model_selector, inf.prompt, inf.verify, inf.fallback,
                _budget_canon(inf.budget),
            ]))
        parts.append("INFDEFS:" + ";".join(inf_parts))

        type_parts = []
        for type_name in sorted(refs & set(types_by_name)):
            t = types_by_name[type_name]
            type_parts.append(f"{t.name}={t.base}/{';'.join(t.rules)}")
        parts.append("TYPEDEFS:" + ";".join(type_parts))

        result = "#h3_" + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32]
        memo[name] = result
        return result

    return {name: _hash_node(name, ()) for name in nodes_by_name}


def compute_fill_merkle_hash(hole: HoleDecl, fl: FillDecl) -> str:
    """Fill identity bound to the full hole contract (IN/OUT/CAPS/BUDGET,
    PRE/POST/INV/DECREASES/TEST), not only TARGET+BODY+RET (Phase 21
    v5.3). Agent identity stays out of the hash (ADR-002.4 journal)."""
    canon_body = _desugar_val_to_canonical_ops(fl.body)
    norm = {pname: f"$I{idx}" for idx, (pname, _) in enumerate(hole.inputs)}
    for idx, instr in enumerate(canon_body): norm[instr.reg] = f"$R{idx}"

    tests_canon = ";".join(f"[{','.join(map(str, tv.inputs))}]=>{tv.expected}" for tv in hole.spec.tests)
    payload = "|".join([
        "FILL", f"TARGET:{fl.hole_name}",
        "IN:" + ",".join(re.sub(r"\s+", "", t) for _, t in hole.inputs),
        "OUT:" + re.sub(r"\s+", "", hole.out_type), "CAPS:" + ",".join(sorted(hole.caps)),
        "BUDGET:" + _budget_canon(hole.budget), "DOMAIN:" + (hole.domain or ""), "TIER:" + hole.proof_tier,
        "PRE:" + ";".join(_canon_expr(x, norm) for x in hole.spec.pre),
        "POST:" + ";".join(_canon_expr(x, norm) for x in hole.spec.post),
        "INV:" + ";".join(_canon_expr(x, norm) for x in hole.spec.inv),
        "DECREASES:" + ";".join(_canon_expr(x, norm) for x in hole.spec.decreases),
        "TEST:" + tests_canon, "BODY:" + ";".join(_canon_ops(canon_body, norm)),
        "RET:" + _canon_expr(fl.ret_expr, norm),
    ])
    return "#f3_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def emit_l1(prog: ProgramAST) -> str:
    if prog.version == "v1.0":
        _hdr = "!AXIOM v1.0" + (f" {prog.profile}" if prog.profile != infer_program_profile(prog) else "")
        lines: List[str] = [_hdr, ""]
    else:
        lines: List[str] = [f"!AXIOM {prog.version} {prog.profile}", ""]
    for imp in prog.imports:
        lines.append(f"@import {imp.merkle_ref} AS {imp.alias}" if imp.alias else f"@import {imp.merkle_ref}")
    if prog.imports:
        lines.append("")
    for t in prog.types:
        lines.extend([f"@type {t.name}", f"  BASE: {t.base}"] + [f"  RULE: {r}" for r in t.rules] + [""])
    for c in prog.caps:
        lines.extend([f"@cap {c.name}", f"  ALLOW: [{', '.join(c.allow)}]", f"  DENY: [{', '.join(c.deny)}]", ""])
    for ext in prog.externs:
        params = ", ".join(f"{k}: {v}" for k, v in ext.inputs)
        bud = ", ".join(f"{k}{v}" for k, v in sorted(ext.budget.items()))
        lines.extend([
            f"@extern {ext.name}", f"  CAP: {ext.cap}", f"  OP: {ext.op}",
            f"  ABI: {ext.abi}", f'  SYMBOL: "{ext.symbol}"',
            f"  IN: [{params}]", f"  OUT: {ext.out_type}", f"  BUDGET: [{bud}]", "",
        ])
    for inf in prog.infers:
        params = ", ".join(f"{k}: {v}" for k, v in inf.inputs)
        bud = ", ".join(f"{k}{v}" for k, v in sorted(inf.budget.items()))
        lines.extend([f"@infer {inf.name}", f"  IN: [{params}]", f"  OUT: {inf.out_type}", f"  MODEL: {inf.model_selector}", f"  BUDGET: [{bud}]", f"  PROMPT: {inf.prompt}", f"  VERIFY: {inf.verify}", f"  FALLBACK: {inf.fallback}", ""])
    for h in prog.holes:
        params = ", ".join(f"{k}: {v}" for k, v in h.inputs)
        bud = ", ".join(f"{k}{v}" for k, v in sorted(h.budget.items()))
        lines.extend([f"?hole {h.name}", f"  IN: [{params}]", f"  OUT: {h.out_type}", f"  CAPS: [{', '.join(h.caps)}]", f"  BUDGET: [{bud}]"])
        if h.domain: lines.append(f"  DOMAIN: {h.domain}")
        if h.proof_tier != DeclaredTier.SMT_PROVED: lines.append(f"  TIER: {h.proof_tier}")
        if getattr(h, "theory", None): lines.append(f"  THEORY: [{', '.join(h.theory)}]")
        lines.extend(["  SPEC:"] + [f"    PRE: {p}" for p in h.spec.pre] + [f"    POST: {p}" for p in h.spec.post] + [f"    INV: {p}" for p in h.spec.inv] + [f"    DECREASES: {d}" for d in h.spec.decreases] + [f"    TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}" for tv in h.spec.tests] + [""])
    for n in prog.nodes:
        params = ", ".join(f"{k}: {v}" for k, v in n.inputs)
        bud = ", ".join(f"{k}{v}" for k, v in sorted(n.budget.items()))
        lines.extend([f"@node {n.name}", f"  IN: [{params}]", f"  OUT: {n.out_type}", f"  CAPS: [{', '.join(n.caps)}]", f"  BUDGET: [{bud}]"])
        if n.domain: lines.append(f"  DOMAIN: {n.domain}")
        if n.proof_tier != DeclaredTier.SMT_PROVED: lines.append(f"  TIER: {n.proof_tier}")
        if getattr(n, "theory", None): lines.append(f"  THEORY: [{', '.join(n.theory)}]")
        lines.extend(["  SPEC:"] + [f"    PRE: {p}" for p in n.spec.pre] + [f"    POST: {p}" for p in n.spec.post] + [f"    INV: {p}" for p in n.spec.inv] + [f"    DECREASES: {d}" for d in n.spec.decreases] + [f"    TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}" for tv in n.spec.tests] + ["  BODY:"] + [f"    {ins.reg} = {ins.op} {ins.args}".rstrip() for ins in n.body] + [f"    RET {n.ret_expr}", ""])
    for fl in prog.fills:
        lines.extend([f"@fill {fl.hole_name} BY {fl.agent_meta}", "  BODY:"] + [f"    {ins.reg} = {ins.op} {ins.args}".rstrip() for ins in fl.body] + [f"    RET {fl.ret_expr}", ""])
    for eq in prog.equivs:
        lines.extend([f"@equiv {eq.node_a} {eq.node_b}", ""])
    return "\n".join(lines).strip() + "\n"


def encode_l0_binary(prog: ProgramAST) -> bytes:
    raise LegacyFormatUnsupportedError(
        "legacy AX0x01 encoding retired in Phase 21 (AX-MERKLE-SEC); use encode_l0_v3_binary"
    )


def decode_l0_binary(blob: bytes) -> ProgramAST:
    """Public L0 entry point. Phase 21: only `AX0x03` (v3) is accepted;
    `AX0x01`/`AX0x02` artifacts raise `LegacyFormatUnsupportedError`."""
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 8:
        raise ValueError("Invalid L0 binary: truncated header")
    if blob.startswith(L0_V3_MAGIC):
        return decode_l0_v3_binary(blob)
    if blob.startswith(L0_MAGIC) or blob.startswith(L0_V2_MAGIC):
        raise LegacyFormatUnsupportedError(
            "legacy L0 artifact (AX0x01/AX0x02) rejected in Phase 21 (AX-MERKLE-SEC); "
            "re-encode as AX0x03 with encode_l0_v3_binary"
        )
    raise ValueError("Invalid L0 binary magic header")



# =============================================================================
# Phase 21 (AX-MERKLE-SEC): Pure Binary De Bruijn L0 v3 Format (`AX0\x03`)
# Zero embedded L1 ASCII text — compact ULEB128 sections + u16 opcodes.
# Layout inherited from Phase 16 v2; changes: 16-byte intrinsic node hash
# (`#h3_<32hex>`), strict hardened decoder (P1-09), legacy rejection above.
# =============================================================================
L0_V2_MAGIC = b"AX0\x02"
L0_V3_MAGIC = b"AX0\x03"
_L0V2_PROFILES = ["@core", "@edge", "@stochastic", "@verified", "@systems", "@tensor", "@finance", "@async", "@multitheory"]
_L0V2_TIERS = [DeclaredTier.SMT_PROVED, DeclaredTier.FUZZ_100K, DeclaredTier.RUNTIME_CHECKED, DeclaredTier.FUZZ_BOUNDED]


def _uvar_enc(v: int) -> bytes:
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _need(buf: bytes, pos: int, n: int) -> None:
    if pos < 0 or pos + n > len(buf):
        raise LegacyFormatUnsupportedError("Truncated L0v3 payload")


def _uvar_dec(buf: bytes, pos: int) -> Tuple[int, int]:
    """Bounded ULEB128 (Phase 21, P1-09): at most 10 bytes / 64 bits, so a
    hostile continuation stream fails fast instead of growing a
    quadratic-size integer."""
    val, shift = 0, 0
    for _ in range(10):
        if pos >= len(buf):
            raise LegacyFormatUnsupportedError("Truncated L0v3 varint")
        b = buf[pos]; pos += 1
        if shift == 63 and (b & 0x7E):
            raise LegacyFormatUnsupportedError("L0v3 varint overflow beyond 64 bits")
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7
    raise LegacyFormatUnsupportedError("L0v3 varint exceeds 10 bytes")


def _str_enc(s: str) -> bytes:
    raw = s.encode("utf-8")
    return _uvar_enc(len(raw)) + raw


def _str_dec(buf: bytes, pos: int) -> Tuple[str, int]:
    ln, pos = _uvar_dec(buf, pos)
    if pos + ln > len(buf):
        raise ValueError("Truncated L0v2 string")
    return buf[pos : pos + ln].decode("utf-8"), pos + ln


def _str_list_enc(items: List[str]) -> bytes:
    out = bytearray(_uvar_enc(len(items)))
    for it in items:
        out.extend(_str_enc(it))
    return bytes(out)


def _str_list_dec(buf: bytes, pos: int) -> Tuple[List[str], int]:
    cnt, pos = _uvar_dec(buf, pos)
    res = []
    for _ in range(cnt):
        s, pos = _str_dec(buf, pos)
        res.append(s)
    return res, pos


def _params_enc(params: List[Tuple[str, str]]) -> bytes:
    out = bytearray(_uvar_enc(len(params)))
    for k, v in params:
        out.extend(_str_enc(k)); out.extend(_str_enc(v))
    return bytes(out)


def _params_dec(buf: bytes, pos: int) -> Tuple[List[Tuple[str, str]], int]:
    cnt, pos = _uvar_dec(buf, pos)
    res = []
    for _ in range(cnt):
        k, pos = _str_dec(buf, pos); v, pos = _str_dec(buf, pos)
        res.append((k, v))
    return res, pos


def _budget_enc(bud: Dict[str, str]) -> bytes:
    items = sorted(bud.items())
    out = bytearray(_uvar_enc(len(items)))
    for k, v in items:
        out.extend(_str_enc(k)); out.extend(_str_enc(v))
    return bytes(out)


def _budget_dec(buf: bytes, pos: int) -> Tuple[Dict[str, str], int]:
    cnt, pos = _uvar_dec(buf, pos)
    res: Dict[str, str] = {}
    for _ in range(cnt):
        k, pos = _str_dec(buf, pos); v, pos = _str_dec(buf, pos)
        res[k] = v
    return res, pos


def _spec_enc(spec: SpecBlock) -> bytes:
    out = bytearray()
    out.extend(_str_list_enc(spec.pre))
    out.extend(_str_list_enc(spec.post))
    out.extend(_str_list_enc(list(spec.inv) + [f"__DECREASES__:{d}" for d in spec.decreases]))
    out.extend(_uvar_enc(len(spec.tests)))
    for tv in spec.tests:
        out.extend(_uvar_enc(len(tv.inputs)))
        for v in tv.inputs:
            if isinstance(v, float):
                out.append(1); out.extend(struct.pack("<d", v))
            else:
                out.append(0); out.extend(struct.pack("<q", int(v)))
        if isinstance(tv.expected, float):
            out.append(1); out.extend(struct.pack("<d", tv.expected))
        else:
            out.append(0); out.extend(struct.pack("<q", int(tv.expected)))
    return bytes(out)


def _spec_dec(buf: bytes, pos: int) -> Tuple[SpecBlock, int]:
    pre, pos = _str_list_dec(buf, pos)
    post, pos = _str_list_dec(buf, pos)
    raw_inv, pos = _str_list_dec(buf, pos)
    inv = [x for x in raw_inv if not x.startswith("__DECREASES__:")]
    decreases = [x[len("__DECREASES__:"):] for x in raw_inv if x.startswith("__DECREASES__:")]
    tc, pos = _uvar_dec(buf, pos)
    tests: List[TestVector] = []
    for _ in range(tc):
        ni, pos = _uvar_dec(buf, pos)
        in_vs: List[Any] = []
        for _ in range(ni):
            _need(buf, pos, 1)
            kind = buf[pos]; pos += 1
            if kind == 1:
                _need(buf, pos, 8)
                v = struct.unpack_from("<d", buf, pos)[0]; pos += 8
            elif kind == 0:
                _need(buf, pos, 8)
                v = struct.unpack_from("<q", buf, pos)[0]; pos += 8
            else:
                raise LegacyFormatUnsupportedError(f"Invalid L0v3 TEST input kind {kind}")
            in_vs.append(v)
        _need(buf, pos, 1)
        ek = buf[pos]; pos += 1
        if ek == 1:
            _need(buf, pos, 8)
            ev = struct.unpack_from("<d", buf, pos)[0]; pos += 8
        elif ek == 0:
            _need(buf, pos, 8)
            ev = struct.unpack_from("<q", buf, pos)[0]; pos += 8
        else:
            raise LegacyFormatUnsupportedError(f"Invalid L0v3 TEST expected kind {ek}")
        tests.append(TestVector(inputs=in_vs, expected=ev, raw=f"[{', '.join(map(str, in_vs))}] => {ev}"))
    return SpecBlock(pre=pre, post=post, inv=inv, decreases=decreases, tests=tests), pos


def _body_enc(body: List[Instruction], ret_expr: str) -> bytes:
    out = bytearray(_uvar_enc(len(body)))
    for ins in body:
        # Compact binary register index + u16 L2 opcode + raw args (no ASCII keyword bloat!)
        op_hex = _BIN_OP_TO_U16[ins.op]
        reg_s = ins.reg.lstrip("%")
        if reg_s.isdigit():
            out.append(0); out.extend(_uvar_enc(int(reg_s)))
        else:
            out.append(1); out.extend(_str_enc(ins.reg))
        out.extend(struct.pack(">H", op_hex))
        out.extend(_str_enc(ins.args))
    out.extend(_str_enc(ret_expr))
    return bytes(out)


def _body_dec(buf: bytes, pos: int) -> Tuple[List[Instruction], str, int]:
    cnt, pos = _uvar_dec(buf, pos)
    body: List[Instruction] = []
    for _ in range(cnt):
        _need(buf, pos, 1)
        rk = buf[pos]; pos += 1
        if rk == 0:
            ri, pos = _uvar_dec(buf, pos); reg = f"%{ri}"
        elif rk == 1:
            reg, pos = _str_dec(buf, pos)
        else:
            raise LegacyFormatUnsupportedError(f"Invalid L0v3 register kind {rk}")
        _need(buf, pos, 2)
        op_hex = struct.unpack_from(">H", buf, pos)[0]; pos += 2
        op = _U16_TO_BIN_OP.get(op_hex)
        if not op:
            raise LegacyFormatUnsupportedError(f"Unknown L0v3 binary opcode 0x{op_hex:04x}")
        args, pos = _str_dec(buf, pos)
        body.append(Instruction(reg=reg, op=op, args=args))
    ret_expr, pos = _str_dec(buf, pos)
    return body, ret_expr, pos


def encode_l0_v2_binary(prog: ProgramAST) -> bytes:
    raise LegacyFormatUnsupportedError(
        "legacy AX0x02 encoding retired in Phase 21 (AX-MERKLE-SEC); use encode_l0_v3_binary"
    )


def encode_l0_v3_binary(prog: ProgramAST) -> bytes:
    """
    Phase 21 (`AX0x03`): Pure Binary Canonical Merkle-DAG Graph Encoding (Zero L1 ASCII text!).
    Uses u8 profile/tier/domain tags, ULEB128 framing, binary TEST vectors, u16 opcodes,
    and a 16-byte intrinsic `#h3_` Merkle ID per node.
    """
    p = bytearray()
    p.append(1)  # version v0.1
    p.append(_L0V2_PROFILES.index(prog.profile) if prog.profile in _L0V2_PROFILES else 0)

    # Imports
    p.extend(_uvar_enc(len(prog.imports)))
    for imp in prog.imports:
        p.extend(_str_enc(imp.merkle_ref)); p.extend(_str_enc(imp.alias or ""))
    # Types
    p.extend(_uvar_enc(len(prog.types)))
    for t in prog.types:
        p.extend(_str_enc(t.name)); p.extend(_str_enc(t.base)); p.extend(_str_list_enc(t.rules))
    # Caps
    p.extend(_uvar_enc(len(prog.caps)))
    for c in prog.caps:
        p.extend(_str_enc(c.name)); p.extend(_str_list_enc(c.allow)); p.extend(_str_list_enc(c.deny))
    # Externs
    p.extend(_uvar_enc(len(prog.externs)))
    for e in prog.externs:
        p.extend(_str_enc(e.name)); p.extend(_str_enc(e.cap)); p.extend(_str_enc(e.op))
        p.append(0 if e.abi == "C" else 1); p.extend(_str_enc(e.symbol))
        p.extend(_params_enc(e.inputs)); p.extend(_str_enc(e.out_type)); p.extend(_budget_enc(e.budget))
    # Infers
    p.extend(_uvar_enc(len(prog.infers)))
    for inf in prog.infers:
        p.extend(_str_enc(inf.name)); p.extend(_params_enc(inf.inputs)); p.extend(_str_enc(inf.out_type))
        p.extend(struct.pack("<d", float(inf.min_conf))); p.extend(_str_enc(inf.model_selector))
        p.extend(_budget_enc(inf.budget)); p.extend(_str_enc(inf.prompt)); p.extend(_str_enc(inf.verify)); p.extend(_str_enc(inf.fallback))
    # Holes
    p.extend(_uvar_enc(len(prog.holes)))
    for h in prog.holes:
        p.extend(_str_enc(h.name)); p.extend(_params_enc(h.inputs)); p.extend(_str_enc(h.out_type))
        p.extend(_str_list_enc(h.caps)); p.extend(_budget_enc(h.budget))
        p.append(_L0V2_PROFILES.index(h.domain) + 1 if h.domain in _L0V2_PROFILES else 0)
        p.append(_L0V2_TIERS.index(h.proof_tier) if h.proof_tier in _L0V2_TIERS else 0)
        p.extend(_spec_enc(h.spec))
    # Nodes (with embedded 16-byte Merkle hash digest for fast O(1) verification!)
    p.extend(_uvar_enc(len(prog.nodes)))
    for n in prog.nodes:
        nh = compute_node_merkle_hash(n)
        p.extend(bytes.fromhex(nh[4:]))  # 16-byte binary Merkle ID (#h3_<32hex>)
        p.extend(_str_enc(n.name)); p.extend(_params_enc(n.inputs)); p.extend(_str_enc(n.out_type))
        p.extend(_str_list_enc(n.caps)); p.extend(_budget_enc(n.budget))
        p.append(_L0V2_PROFILES.index(n.domain) + 1 if n.domain in _L0V2_PROFILES else 0)
        p.append(_L0V2_TIERS.index(n.proof_tier) if n.proof_tier in _L0V2_TIERS else 0)
        p.extend(_spec_enc(n.spec))
        p.extend(_body_enc(n.body, n.ret_expr))
    # Fills
    p.extend(_uvar_enc(len(prog.fills)))
    for fl in prog.fills:
        p.extend(_str_enc(fl.hole_name)); p.extend(_str_enc(fl.agent_meta))
        p.extend(_body_enc(fl.body, fl.ret_expr))
    # Equivs
    p.extend(_uvar_enc(len(prog.equivs)))
    for eq in prog.equivs:
        p.extend(_str_enc(eq.node_a)); p.extend(_str_enc(eq.node_b))

    payload = bytes(p)
    return L0_V3_MAGIC + struct.pack(">I", len(payload)) + hashlib.sha256(payload).digest() + payload


def decode_l0_v2_binary(blob: bytes) -> ProgramAST:
    raise LegacyFormatUnsupportedError(
        "AX0x02 decoding retired in Phase 21 (AX-MERKLE-SEC); use decode_l0_v3_binary on AX0x03 artifacts"
    )


def decode_l0_v3_binary(blob: bytes) -> ProgramAST:
    """Decodes and cryptographically verifies a pure binary `AX0x03` L0 v3
    Merkle-DAG graph. Phase 21 hardened decoder (P1-09): strict
    profile/tier/domain/ABI ids, bounds-checked reads, no trailing bytes,
    and every failure surfaces as `LegacyFormatUnsupportedError`."""
    from .ast_nodes import CapDecl, EquivDecl, ExternDecl, ImportDecl, InferDecl, TypeDecl
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 40:
        raise LegacyFormatUnsupportedError("Invalid L0v3 binary: truncated header")
    if not blob.startswith(L0_V3_MAGIC):
        if blob.startswith(L0_MAGIC) or blob.startswith(L0_V2_MAGIC):
            raise LegacyFormatUnsupportedError(
                "legacy L0 artifact (AX0x01/AX0x02) rejected in Phase 21 (AX-MERKLE-SEC)"
            )
        raise LegacyFormatUnsupportedError("Invalid L0v3 magic header")
    length = struct.unpack(">I", blob[4:8])[0]
    if 40 + length != len(blob):
        raise LegacyFormatUnsupportedError("Invalid L0v3 binary framing")
    payload = blob[40 : 40 + length]
    if hashlib.sha256(payload).digest() != blob[8:40]:
        raise LegacyFormatUnsupportedError("L0v3 Merkle SHA-256 integrity mismatch")

    pos = 0
    _need(payload, pos, 2)
    ver_id = payload[pos]; pos += 1
    if ver_id != 1:
        raise LegacyFormatUnsupportedError(f"Unsupported L0v3 version id {ver_id}")
    prof_id = payload[pos]; pos += 1
    if prof_id >= len(_L0V2_PROFILES):
        raise LegacyFormatUnsupportedError(f"Unknown L0v3 profile id {prof_id}")
    profile = _L0V2_PROFILES[prof_id]

    def _domain_tier(did: int, tid: int) -> Tuple[Optional[str], str]:
        if did == 0:
            domain: Optional[str] = None
        elif 1 <= did <= len(_L0V2_PROFILES):
            domain = _L0V2_PROFILES[did - 1]
        else:
            raise LegacyFormatUnsupportedError(f"Unknown L0v3 domain id {did}")
        if tid >= len(_L0V2_TIERS):
            raise LegacyFormatUnsupportedError(f"Unknown L0v3 tier id {tid}")
        return domain, _L0V2_TIERS[tid]
    prog = ProgramAST(version="v0.1", profile=profile)

    # Imports
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        mref, pos = _str_dec(payload, pos); al, pos = _str_dec(payload, pos)
        prog.imports.append(ImportDecl(merkle_ref=mref, alias=(al or None)))
    # Types
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        nm, pos = _str_dec(payload, pos); base, pos = _str_dec(payload, pos); rules, pos = _str_list_dec(payload, pos)
        # Re-hydrate RECORD/UNION/ENUM metadata deterministically via parser helper
        try:
            t_tmp = parse_l1(f"!AXIOM v0.1 @core\n@type {nm}\n  BASE: {base}\n" + "".join(f"  RULE: {r}\n" for r in rules), validate_symbols=False).types[0]
        except SyntaxErrorAxiom as exc:
            raise LegacyFormatUnsupportedError(f"L0v3 @type hygiene error: {exc}")
        prog.types.append(t_tmp)
    # Caps
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        nm, pos = _str_dec(payload, pos); alw, pos = _str_list_dec(payload, pos); dny, pos = _str_list_dec(payload, pos)
        prog.caps.append(CapDecl(name=nm, allow=alw, deny=dny))
    # Externs
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        nm, pos = _str_dec(payload, pos); cp, pos = _str_dec(payload, pos); opn, pos = _str_dec(payload, pos)
        _need(payload, pos, 1)
        abi_b = payload[pos]; pos += 1
        if abi_b == 0:
            abi = "C"
        elif abi_b == 1:
            abi = "WASI"
        else:
            raise LegacyFormatUnsupportedError(f"Unknown L0v3 ABI id {abi_b}")
        sym, pos = _str_dec(payload, pos); ins, pos = _params_dec(payload, pos)
        ot, pos = _str_dec(payload, pos); bud, pos = _budget_dec(payload, pos)
        prog.externs.append(ExternDecl(name=nm, cap=cp, op=opn, abi=abi, symbol=sym, inputs=ins, out_type=ot, budget=bud))
    # Infers
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        nm, pos = _str_dec(payload, pos); ins, pos = _params_dec(payload, pos); ot, pos = _str_dec(payload, pos)
        _need(payload, pos, 8)
        mc = struct.unpack_from("<d", payload, pos)[0]; pos += 8
        msel, pos = _str_dec(payload, pos); bud, pos = _budget_dec(payload, pos)
        pr, pos = _str_dec(payload, pos); vr, pos = _str_dec(payload, pos); fb, pos = _str_dec(payload, pos)
        prog.infers.append(InferDecl(name=nm, inputs=ins, out_type=ot, min_conf=mc, model_selector=msel, budget=bud, prompt=pr, verify=vr, fallback=fb))
    # Holes
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        nm, pos = _str_dec(payload, pos); ins, pos = _params_dec(payload, pos); ot, pos = _str_dec(payload, pos)
        cps, pos = _str_list_dec(payload, pos); bud, pos = _budget_dec(payload, pos)
        _need(payload, pos, 2)
        did = payload[pos]; pos += 1; tid = payload[pos]; pos += 1
        dom_v, tier_v = _domain_tier(did, tid)
        sp_b, pos = _spec_dec(payload, pos)
        prog.holes.append(HoleDecl(name=nm, inputs=ins, out_type=ot, caps=cps, budget=bud, domain=dom_v, proof_tier=tier_v, spec=sp_b))
    # Nodes
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        _need(payload, pos, 16)
        decl_h = "#h3_" + payload[pos : pos + 16].hex(); pos += 16
        nm, pos = _str_dec(payload, pos); ins, pos = _params_dec(payload, pos); ot, pos = _str_dec(payload, pos)
        cps, pos = _str_list_dec(payload, pos); bud, pos = _budget_dec(payload, pos)
        _need(payload, pos, 2)
        did = payload[pos]; pos += 1; tid = payload[pos]; pos += 1
        dom_v, tier_v = _domain_tier(did, tid)
        sp_b, pos = _spec_dec(payload, pos); bdy, rex, pos = _body_dec(payload, pos)
        nd = NodeDecl(name=nm, inputs=ins, out_type=ot, caps=cps, budget=bud, domain=dom_v, proof_tier=tier_v, spec=sp_b, body=bdy, ret_expr=rex)
        if compute_node_merkle_hash(nd) != decl_h:
            raise LegacyFormatUnsupportedError(f"L0v3 node Merkle mismatch for {nm}: declared {decl_h}, computed {compute_node_merkle_hash(nd)}")
        prog.nodes.append(nd)
    # Fills
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        hn, pos = _str_dec(payload, pos); am, pos = _str_dec(payload, pos); bdy, rex, pos = _body_dec(payload, pos)
        prog.fills.append(FillDecl(hole_name=hn, agent_meta=am, body=bdy, ret_expr=rex))
    # Equivs
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        a, pos = _str_dec(payload, pos); b, pos = _str_dec(payload, pos)
        prog.equivs.append(EquivDecl(node_a=a, node_b=b))
    if pos != len(payload):
        raise LegacyFormatUnsupportedError(f"L0v3 trailing garbage bytes ({len(payload) - pos} B)")
    try:
        return validate_wellformed_ast(prog)
    except SyntaxErrorAxiom as exc:
        raise LegacyFormatUnsupportedError(f"L0v3 AST well-formedness check failed: {exc}")
