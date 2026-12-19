"""Phase 30 (AX-CONTEXT-JOURNAL): deterministic v0.1 -> v1.0 migration.

The universal `!AXIOM v1.0` header carries no profile token;
per-capsule THEORY declarations record the fragments actually used
(default pure Int64 when omitted). Migration is lossless: node
payloads (and therefore #h3 identities and AX0x03 bytes) are unchanged
because the Merkle payload ignores the program profile token and the
THEORY declaration, while DOMAIN lines are preserved verbatim.
"""
import copy

from .ast_nodes import (
    is_async_type, is_decimal_type, is_systems_type, is_tensor_type,
    parse_decimal_scale,
)
from .ir import emit_l1
from .lexer_parser import parse_l1

_ASYNC_OPS = {"SPAWN", "AWAIT", "CHAN_NEW", "SEND", "RECV",
              "PERSIST_LOAD", "PERSIST_STORE", "PERSIST_DELTA"}
_SYSTEMS_OPS = {"BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"}
_TENSOR_OPS = {"FADD", "FSUB", "FMUL", "FDIV", "FCLAMP", "FABS"}
_FINANCE_OPS = {"DADD", "DSUB", "DMUL", "DDIV"}


def derive_theory(node) -> list:
    """Deterministic THEORY tokens for a capsule (empty = pure Int64 default)."""
    types = [t for _pn, t in getattr(node, "inputs", [])] + [getattr(node, "out_type", "")]
    ops = {ins.op for ins in getattr(node, "body", [])}
    bases = [t.split("<Origin:", 1)[0].strip() for t in types]
    toks = []
    if ops & _SYSTEMS_OPS or any(is_systems_type(b) for b in bases):
        toks.append("BV64")
    for b in bases:
        if is_decimal_type(b):
            scale = parse_decimal_scale(b)
            tok = f"Decimal<{scale}>" if scale is not None else "Decimal<4>"
            if tok not in toks and not any(t.startswith("Decimal<") for t in toks):
                toks.append(tok)
            break
    if ops & _FINANCE_OPS and not any(t.startswith("Decimal<") for t in toks):
        toks.append("Decimal<4>")
    if any(b.split("<", 1)[0].strip() == "Float32" for b in bases):
        toks.append("Float32")
    if ops & _TENSOR_OPS or any(is_tensor_type(b) for b in bases):
        if "Float32" not in toks:
            toks.append("Float64")
    if ops & _ASYNC_OPS or any(is_async_type(b) for b in bases):
        toks.append("Async")
    return toks


def migrate_program(prog):
    """Return a v1.0 copy of `prog` with derived THEORY declarations."""
    out = copy.deepcopy(prog)
    out.version = "v1.0"
    for decl in list(out.nodes) + list(out.holes):
        decl.theory = derive_theory(decl)
    return out


def migrate_source(src: str) -> str:
    """Parse v0.1 (or v1.0) source and emit its v1.0 canonical text."""
    return emit_l1(migrate_program(parse_l1(src)))
