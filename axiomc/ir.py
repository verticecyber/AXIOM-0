"""
Dual-Layer Isomorphic IR Codec (L1 Canonical ASCII <-> L0 Binary Merkle-DAG, Phase 18 `AX-PARSE-SAFE`).
- L1: Universal ASCII LL(1) Stream with Semantic Named SSA Registers (`%net_payout`, `ADR-002.1`)
- L0: Binary Merkle-DAG (`AX0\x01` / `AX0\x02`, scheduled for 256-bit `AX0\x03` upgrade in Phase 21)
Note: The legacy ASCII `<AX_NODE>` L2 surface format was permanently retired in Phase 18 (`P0-27`).
"""
import ast, hashlib, re, struct
from typing import Any, Dict, List, Optional, Tuple
from .ast_nodes import FillDecl, HoleDecl, Instruction, NodeDecl, ProgramAST, SpecBlock, TestVector
from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast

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


def compute_node_merkle_hash(node: NodeDecl) -> str:
    canon_body = _desugar_val_to_canonical_ops(node.body)
    norm = {pname: f"$I{idx}" for idx, (pname, _) in enumerate(node.inputs)}
    for idx, instr in enumerate(canon_body): norm[instr.reg] = f"$R{idx}"

    def canon(expr: str) -> str:
        out = expr
        for k in sorted(norm.keys(), key=len, reverse=True):
            out = re.sub(rf"(?<![A-Za-z0-9_%]){re.escape(k)}(?![A-Za-z0-9_])", norm[k], out)
        return re.sub(r"\s+", "", out)

    canon_ops = []
    for ins in canon_body:
        c_args = canon(ins.args)
        if ins.op in COMMUTATIVE_OPS and c_args.startswith("[") and c_args.endswith("]"):
            parts = c_args[1:-1].split(",")
            if len(parts) == 2: parts.sort(); c_args = f"[{parts[0]},{parts[1]}]"
        canon_ops.append(f"{ins.op}({c_args})")

    bud_canon = ",".join(f"{k}{v}" for k, v in sorted(node.budget.items()))
    tests_canon = ";".join(f"[{','.join(map(str, tv.inputs))}]=>{tv.expected}" for tv in node.spec.tests)
    payload = "|".join([
        "NODE", "IN:" + ",".join(re.sub(r"\s+", "", t) for _, t in node.inputs),
        "OUT:" + re.sub(r"\s+", "", node.out_type), "CAPS:" + ",".join(sorted(node.caps)),
        "BUDGET:" + bud_canon, "DOMAIN:" + (node.domain or ""), "TIER:" + node.proof_tier,
        "PRE:" + ";".join(canon(x) for x in node.spec.pre),
        "POST:" + ";".join(canon(x) for x in node.spec.post),
        "INV:" + ";".join(canon(x) for x in node.spec.inv),
        "TEST:" + tests_canon, "BODY:" + ";".join(canon_ops), "RET:" + canon(node.ret_expr),
    ])
    return "#h_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def compute_fill_merkle_hash(hole: HoleDecl, fl: FillDecl) -> str:
    canon_body = _desugar_val_to_canonical_ops(fl.body)
    norm = {pname: f"$I{idx}" for idx, (pname, _) in enumerate(hole.inputs)}
    for idx, instr in enumerate(canon_body): norm[instr.reg] = f"$R{idx}"

    def canon(expr: str) -> str:
        out = expr
        for k in sorted(norm.keys(), key=len, reverse=True):
            out = re.sub(rf"(?<![A-Za-z0-9_%]){re.escape(k)}(?![A-Za-z0-9_])", norm[k], out)
        return re.sub(r"\s+", "", out)

    canon_ops = []
    for ins in canon_body:
        c_args = canon(ins.args)
        if ins.op in COMMUTATIVE_OPS and c_args.startswith("[") and c_args.endswith("]"):
            parts = c_args[1:-1].split(",")
            if len(parts) == 2: parts.sort(); c_args = f"[{parts[0]},{parts[1]}]"
        canon_ops.append(f"{ins.op}({c_args})")
    payload = "|".join(["FILL", f"TARGET:{fl.hole_name}", "BODY:" + ";".join(canon_ops), "RET:" + canon(fl.ret_expr)])
    return "#f_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def emit_l1(prog: ProgramAST) -> str:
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
        bud = ", ".join(f"{k}{v}" for k, v in ext.budget.items())
        lines.extend([
            f"@extern {ext.name}", f"  CAP: {ext.cap}", f"  OP: {ext.op}",
            f"  ABI: {ext.abi}", f'  SYMBOL: "{ext.symbol}"',
            f"  IN: [{params}]", f"  OUT: {ext.out_type}", f"  BUDGET: [{bud}]", "",
        ])
    for inf in prog.infers:
        params = ", ".join(f"{k}: {v}" for k, v in inf.inputs)
        bud = ", ".join(f"{k}{v}" for k, v in inf.budget.items())
        lines.extend([f"@infer {inf.name}", f"  IN: [{params}]", f"  OUT: {inf.out_type}", f"  MODEL: {inf.model_selector}", f"  BUDGET: [{bud}]", f"  PROMPT: {inf.prompt}", f"  VERIFY: {inf.verify}", f"  FALLBACK: {inf.fallback}", ""])
    for h in prog.holes:
        params = ", ".join(f"{k}: {v}" for k, v in h.inputs)
        bud = ", ".join(f"{k}{v}" for k, v in h.budget.items())
        lines.extend([f"?hole {h.name}", f"  IN: [{params}]", f"  OUT: {h.out_type}", f"  CAPS: [{', '.join(h.caps)}]", f"  BUDGET: [{bud}]"])
        if h.proof_tier != "SMT_PROVED": lines.append(f"  TIER: {h.proof_tier}")
        lines.extend(["  SPEC:"] + [f"    PRE: {p}" for p in h.spec.pre] + [f"    POST: {p}" for p in h.spec.post] + [f"    INV: {p}" for p in h.spec.inv] + [f"    DECREASES: {d}" for d in h.spec.decreases] + [f"    TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}" for tv in h.spec.tests] + [""])
    for n in prog.nodes:
        params = ", ".join(f"{k}: {v}" for k, v in n.inputs)
        bud = ", ".join(f"{k}{v}" for k, v in n.budget.items())
        lines.extend([f"@node {n.name}", f"  IN: [{params}]", f"  OUT: {n.out_type}", f"  CAPS: [{', '.join(n.caps)}]", f"  BUDGET: [{bud}]"])
        if n.domain: lines.append(f"  DOMAIN: {n.domain}")
        if n.proof_tier != "SMT_PROVED": lines.append(f"  TIER: {n.proof_tier}")
        lines.extend(["  SPEC:"] + [f"    PRE: {p}" for p in n.spec.pre] + [f"    POST: {p}" for p in n.spec.post] + [f"    INV: {p}" for p in n.spec.inv] + [f"    DECREASES: {d}" for d in n.spec.decreases] + [f"    TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}" for tv in n.spec.tests] + ["  BODY:"] + [f"    {ins.reg} = {ins.op} {ins.args}".rstrip() for ins in n.body] + [f"    RET {n.ret_expr}", ""])
    for fl in prog.fills:
        lines.extend([f"@fill {fl.hole_name} BY {fl.agent_meta}", "  BODY:"] + [f"    {ins.reg} = {ins.op} {ins.args}".rstrip() for ins in fl.body] + [f"    RET {fl.ret_expr}", ""])
    for eq in prog.equivs:
        lines.extend([f"@equiv {eq.node_a} {eq.node_b}", ""])
    return "\n".join(lines).strip() + "\n"


def encode_l0_binary(prog: ProgramAST) -> bytes:
    l1_canonical = emit_l1(prog).encode("utf-8")
    return L0_MAGIC + struct.pack(">I", len(l1_canonical)) + hashlib.sha256(l1_canonical).digest() + l1_canonical


def decode_l0_binary(blob: bytes) -> ProgramAST:
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 40: raise ValueError("Invalid L0 binary: truncated header")
    if blob.startswith(L0_V2_MAGIC): return decode_l0_v2_binary(blob)
    if not blob.startswith(L0_MAGIC): raise ValueError("Invalid L0 binary magic header")
    length = struct.unpack(">I", blob[4:8])[0]
    if 40 + length != len(blob): raise ValueError("Invalid L0 binary framing")
    payload = blob[40 : 40 + length]
    if hashlib.sha256(payload).digest() != blob[8:40]: raise ValueError("L0 Merkle SHA-256 mismatch")
    try: text = payload.decode("utf-8")
    except UnicodeDecodeError as exc: raise ValueError(f"L0 UTF-8 error: {exc}")
    try: return parse_l1(text)
    except SyntaxErrorAxiom as exc: raise ValueError(f"L0 LL(1) error: {exc}")



# =============================================================================
# Phase 16 (v2.0.0 GA — AX-V2): Pure Binary De Bruijn L0 v2 Format (`AX0\x02`)
# Zero embedded L1 ASCII text — compact ULEB128 sections + u16 L2 opcodes!
# =============================================================================
L0_V2_MAGIC = b"AX0\x02"
_L0V2_PROFILES = ["@core", "@edge", "@stochastic", "@verified", "@systems", "@tensor", "@finance", "@async", "@multitheory"]
_L0V2_TIERS = ["SMT_PROVED", "FUZZ_100K", "RUNTIME_CHECKED", "FUZZ_BOUNDED"]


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


def _uvar_dec(buf: bytes, pos: int) -> Tuple[int, int]:
    val, shift = 0, 0
    while True:
        if pos >= len(buf):
            raise ValueError("Truncated L0v2 varint")
        b = buf[pos]; pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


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
            kind = buf[pos]; pos += 1
            if kind == 1:
                v = struct.unpack_from("<d", buf, pos)[0]; pos += 8
            else:
                v = struct.unpack_from("<q", buf, pos)[0]; pos += 8
            in_vs.append(v)
        ek = buf[pos]; pos += 1
        if ek == 1:
            ev = struct.unpack_from("<d", buf, pos)[0]; pos += 8
        else:
            ev = struct.unpack_from("<q", buf, pos)[0]; pos += 8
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
        rk = buf[pos]; pos += 1
        if rk == 0:
            ri, pos = _uvar_dec(buf, pos); reg = f"%{ri}"
        else:
            reg, pos = _str_dec(buf, pos)
        op_hex = struct.unpack_from(">H", buf, pos)[0]; pos += 2
        op = _U16_TO_BIN_OP.get(op_hex)
        if not op:
            raise ValueError(f"Unknown L0v2 binary opcode 0x{op_hex:04x}")
        args, pos = _str_dec(buf, pos)
        body.append(Instruction(reg=reg, op=op, args=args))
    ret_expr, pos = _str_dec(buf, pos)
    return body, ret_expr, pos


def encode_l0_v2_binary(prog: ProgramAST) -> bytes:
    """
    Phase 16 (`AX0\x02`): Pure Binary Canonical Merkle-DAG Graph Encoding (Zero L1 ASCII text!).
    Uses u8 profile/tier/domain tags, ULEB128 framing, binary TEST vectors, and u16 L2 opcodes.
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
    # Nodes (with embedded 12-hex Merkle hash digest for fast O(1) verification!)
    p.extend(_uvar_enc(len(prog.nodes)))
    for n in prog.nodes:
        nh = compute_node_merkle_hash(n)
        p.extend(bytes.fromhex(nh[3:]))  # 6-byte binary Merkle ID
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
    return L0_V2_MAGIC + struct.pack(">I", len(payload)) + hashlib.sha256(payload).digest() + payload


def decode_l0_v2_binary(blob: bytes) -> ProgramAST:
    """Decodes and cryptographically verifies a pure binary `AX0\x02` L0 v2 Merkle-DAG graph."""
    from .ast_nodes import CapDecl, EquivDecl, ExternDecl, ImportDecl, InferDecl, TypeDecl
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 42:
        raise ValueError("Invalid L0v2 binary: truncated header")
    if not blob.startswith(L0_V2_MAGIC):
        raise ValueError("Invalid L0v2 magic header")
    length = struct.unpack(">I", blob[4:8])[0]
    if 40 + length != len(blob):
        raise ValueError("Invalid L0v2 binary framing")
    payload = blob[40 : 40 + length]
    if hashlib.sha256(payload).digest() != blob[8:40]:
        raise ValueError("L0v2 Merkle SHA-256 integrity mismatch")

    pos = 0
    ver_id = payload[pos]; pos += 1
    if ver_id != 1:
        raise ValueError(f"Unsupported L0v2 version id {ver_id}")
    prof_id = payload[pos]; pos += 1
    profile = _L0V2_PROFILES[prof_id] if prof_id < len(_L0V2_PROFILES) else "@core"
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
            raise ValueError(f"L0v2 @type hygiene error: {exc}")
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
        abi = "C" if payload[pos] == 0 else "WASI"; pos += 1
        sym, pos = _str_dec(payload, pos); ins, pos = _params_dec(payload, pos)
        ot, pos = _str_dec(payload, pos); bud, pos = _budget_dec(payload, pos)
        prog.externs.append(ExternDecl(name=nm, cap=cp, op=opn, abi=abi, symbol=sym, inputs=ins, out_type=ot, budget=bud))
    # Infers
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        nm, pos = _str_dec(payload, pos); ins, pos = _params_dec(payload, pos); ot, pos = _str_dec(payload, pos)
        mc = struct.unpack_from("<d", payload, pos)[0]; pos += 8
        msel, pos = _str_dec(payload, pos); bud, pos = _budget_dec(payload, pos)
        pr, pos = _str_dec(payload, pos); vr, pos = _str_dec(payload, pos); fb, pos = _str_dec(payload, pos)
        prog.infers.append(InferDecl(name=nm, inputs=ins, out_type=ot, min_conf=mc, model_selector=msel, budget=bud, prompt=pr, verify=vr, fallback=fb))
    # Holes
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        nm, pos = _str_dec(payload, pos); ins, pos = _params_dec(payload, pos); ot, pos = _str_dec(payload, pos)
        cps, pos = _str_list_dec(payload, pos); bud, pos = _budget_dec(payload, pos)
        did = payload[pos]; pos += 1; tid = payload[pos]; pos += 1
        sp_b, pos = _spec_dec(payload, pos)
        prog.holes.append(HoleDecl(name=nm, inputs=ins, out_type=ot, caps=cps, budget=bud, domain=(_L0V2_PROFILES[did - 1] if did > 0 else None), proof_tier=_L0V2_TIERS[tid], spec=sp_b))
    # Nodes
    cnt, pos = _uvar_dec(payload, pos)
    for _ in range(cnt):
        decl_h = "#h_" + payload[pos : pos + 6].hex(); pos += 6
        nm, pos = _str_dec(payload, pos); ins, pos = _params_dec(payload, pos); ot, pos = _str_dec(payload, pos)
        cps, pos = _str_list_dec(payload, pos); bud, pos = _budget_dec(payload, pos)
        did = payload[pos]; pos += 1; tid = payload[pos]; pos += 1
        sp_b, pos = _spec_dec(payload, pos); bdy, rex, pos = _body_dec(payload, pos)
        nd = NodeDecl(name=nm, inputs=ins, out_type=ot, caps=cps, budget=bud, domain=(_L0V2_PROFILES[did - 1] if did > 0 else None), proof_tier=_L0V2_TIERS[tid], spec=sp_b, body=bdy, ret_expr=rex)
        if compute_node_merkle_hash(nd) != decl_h:
            raise ValueError(f"L0v2 node Merkle mismatch for {nm}: declared {decl_h}, computed {compute_node_merkle_hash(nd)}")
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
        raise ValueError(f"L0v2 trailing garbage bytes ({len(payload) - pos} B)")
    try:
        return validate_wellformed_ast(prog)
    except SyntaxErrorAxiom as exc:
        raise ValueError(f"L0v2 AST well-formedness check failed: {exc}")
