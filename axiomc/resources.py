"""Package resource resolver for AXIOM-0 v1.0.0."""
import os
_PKG_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
def get_runtime_header_path() -> str:
    local_rt = os.path.abspath("runtime/axiom_rt.h")
    return local_rt if os.path.exists(local_rt) else os.path.join(_PKG_DATA_DIR, "axiom_rt.h")
def get_native_compiler_source_path() -> str:
    local_nc = os.path.abspath("native/axiom_native.c")
    return local_nc if os.path.exists(local_nc) else os.path.join(_PKG_DATA_DIR, "axiom_native.c")

def generate_primer_text() -> str:
    """Phase 25 (P0-29): primer AUTO-GENERATED from the compiler tables.

    Profiles and opcodes are read from `axiomc.lexer_parser` (the parser's
    source of truth) at call time; profile order follows the canonical L0v3
    table in `axiomc.ir`. `get_primer_text()` below returns this generated
    text, so the primer can never silently drift from the language the
    compiler actually accepts. The checked-in copies under `spec/` and
    `axiomc/data/` are regenerations of exactly this function.
    """
    from .lexer_parser import (
        ASYNC_OPCODES, CORE_OPCODES, FINANCE_OPCODES, SYSTEMS_OPCODES,
        TENSOR_OPCODES, VALID_OPCODES, VALID_PROFILES,
    )
    from .ir import _L0V2_PROFILES

    profiles = [p for p in _L0V2_PROFILES if p in VALID_PROFILES]
    profiles += sorted(VALID_PROFILES - set(profiles))
    if set(profiles) != set(VALID_PROFILES):
        raise RuntimeError(f"primer profile table drift: {profiles} vs {sorted(VALID_PROFILES)}")
    groups = [
        ("@core (core)", CORE_OPCODES),
        ("@systems", SYSTEMS_OPCODES),
        ("@tensor", TENSOR_OPCODES),
        ("@finance", FINANCE_OPCODES),
        ("@async", ASYNC_OPCODES),
    ]
    union = set().union(*(ops for _name, ops in groups))
    if union != set(VALID_OPCODES):
        raise RuntimeError(
            f"primer opcode table drift: groups={sorted(union)} valid={sorted(VALID_OPCODES)}")
    lines = [
        "!AXIOM-PRIMER v0.1 (Zero-Shot Cognitive Bootloader) — AUTO-GENERATED from compiler tables; spec/AXIOM_PRIMER.txt is a regeneration of axiomc.resources.generate_primer_text(), do not edit by hand.",
        "AXIOM-0 is a flat, total, capability-isolated SSA language (LL(1), no braces, no nulls, no exceptions, no hidden mutation outside CAPS).",
        f"HEADER: !AXIOM v0.1 {'|'.join(profiles)}  ({len(profiles)} profiles)",
        "DECLS: @import #mod | @type #Id | @cap #Id | @extern #Id | @node #Id | @infer #Id | ?hole #Id | @fill #Id BY Agent[...] | @equiv #a #b",
        "IMPORTS: @import brings capsule/module declarations into scope; imported capsules keep their own CAPS/BUDGET/SPEC and are verified under the importing program policy.",
        "NODE: IN:[k:T] OUT:T CAPS:[#C] BUDGET:[Latency<=Nms,Mem<=NKB] SPEC:(PRE:|POST:|INV:|TEST:|DECREASES:) BODY:(%i = OP args)+ RET v",
        f"OPCODES ({len(VALID_OPCODES)} total):",
    ]
    for name, ops in groups:
        lines.append(f"  {name} ({len(ops)}): {' '.join(sorted(ops))}")
    lines += [
        "RULES:",
        "1. Total flow: use GUARD (cond) ELSE RET Err and exhaustive MATCH.",
        "2. Epistemic safety: <Origin:External|Model> CANNOT enter CALL without GATE %r REQUIRE (Conf>=0.95) ELSE RET Err.",
        "3. Top-down: emit ?hole #id with SPEC, resolve later via @fill #id.",
        "4. Composition is explicit via @import; there is no mutation and no hidden side effect outside CAPS.",
        "5. Profiles gate opcode/type families per group above; @multitheory composes per-capsule DOMAIN selections.",
    ]
    return "\n".join(lines) + "\n"

def get_primer_text() -> str:
    # Phase 25 (P0-29): always the generated text (single source of truth =
    # compiler tables), never a possibly-stale checked-in copy.
    return generate_primer_text()
def get_gbnf_grammar_text() -> str:
    for c in (os.path.abspath("spec/axiom0_v0.1.gbnf"), os.path.join(_PKG_DATA_DIR, "axiom0_v0.1.gbnf")):
        if os.path.exists(c):
            with open(c, "r", encoding="utf-8") as _f: return _f.read()
    raise FileNotFoundError("axiom0_v0.1.gbnf not found")
