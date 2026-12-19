"""Typed AST definitions for AXIOM-0 v0.9.0 (Multi-Theory Numeric Domains & Fuel-Bounded Loops)."""
from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional, Tuple
from .tiers import DeclaredTier

SYSTEMS_TYPES = {"UInt8", "UInt32", "UInt64", "Bytes"}
TENSOR_TYPES = {"Float32", "Float64"}

ASYNC_TYPES = {"Stream", "Task", "Persist"}

def is_async_type(type_str: str) -> bool:
    bt = type_str.split("<", 1)[0].strip()
    return bt in ASYNC_TYPES

def parse_tasks_budget(budget: Dict[str, str]) -> Optional[int]:
    """Extract integer task concurrency limit from BUDGET: [Tasks<=N]."""
    raw = budget.get("Tasks")
    if raw is None:
        return None
    m = re.fullmatch(r"<=\s*([0-9]+)", raw.strip())
    return int(m.group(1)) if m else -1

def parse_queue_budget(budget: Dict[str, str]) -> Optional[int]:
    """Extract integer stream backpressure capacity from BUDGET: [Queue<=K]."""
    raw = budget.get("Queue")
    if raw is None:
        return None
    m = re.fullmatch(r"<=\s*([0-9]+)", raw.strip())
    return int(m.group(1)) if m else -1

def parse_persist_budget_bytes(budget: Dict[str, str]) -> Optional[int]:
    """Extract persistent transactional region size in bytes from BUDGET: [Persist<=N(B|KB|MB)]."""
    raw = budget.get("Persist")
    if raw is None:
        return None
    m = re.fullmatch(r"<=\s*([0-9]+)\s*(MB|KB|B)?", raw.strip(), re.IGNORECASE)
    if not m:
        return -1
    val, unit = int(m.group(1)), (m.group(2) or "B").upper()
    return val * (1024 * 1024 if unit == "MB" else (1024 if unit == "KB" else 1))


def parse_decimal_scale(type_str: str) -> Optional[int]:
    """Return scale S for Decimal or Decimal<S> (default S=4), else None."""
    bt = type_str.strip()
    if bt == "Decimal":
        return 4
    m = re.fullmatch(r"Decimal<([0-9]+)>", bt)
    if m:
        s = int(m.group(1))
        return s if 0 <= s <= 6 else None
    return None

def is_decimal_type(type_str: str) -> bool:
    return parse_decimal_scale(type_str.split("<Origin:", 1)[0].strip()) is not None

def is_systems_type(type_str: str) -> bool:
    bt = type_str.split("<", 1)[0].strip()
    return bt in SYSTEMS_TYPES

def is_tensor_type(type_str: str) -> bool:
    bt = type_str.split("<", 1)[0].strip()
    return bt in TENSOR_TYPES

def systems_bitwidth(type_str: str) -> int:
    bt = type_str.split("<", 1)[0].strip()
    if bt == "UInt8": return 8
    if bt == "UInt32": return 32
    if bt == "UInt64": return 64
    return 64

def parse_steps_budget(budget: Dict[str, str]) -> Optional[int]:
    """Extract integer step fuel limit from BUDGET: [Steps<=N]."""
    raw = budget.get("Steps")
    if raw is None:
        return None
    m = re.fullmatch(r"<=\s*([0-9]+)", raw.strip())
    if not m:
        return -1
    return int(m.group(1))

@dataclass
class LoopSpec:
    inits: List[Tuple[str, str]]
    cond: str
    steps: List[Tuple[str, str]]
    yield_expr: str

def _split_top_level_commas(s: str) -> List[str]:
    items, buf, d_par, d_sq = [], [], 0, 0
    for ch in s:
        if ch == "(": d_par += 1
        elif ch == ")": d_par -= 1
        elif ch == "[": d_sq += 1
        elif ch == "]": d_sq -= 1
        if ch == "," and d_par == 0 and d_sq == 0:
            items.append("".join(buf).strip()); buf = []
        else:
            buf.append(ch)
    if buf:
        items.append("".join(buf).strip())
    return [x for x in items if x]

def parse_loop_args(args: str) -> Optional[LoopSpec]:
    """Parse `[v: init, ...] WHILE (cond) STEP [v: next, ...] YIELD expr`."""
    m = re.fullmatch(
        r"\s*\[(.*?)\]\s+WHILE\s+\((.+?)\)\s+STEP\s+\[(.*?)\]\s+YIELD\s+(.+?)\s*",
        args.strip(),
    )
    if not m:
        return None
    init_raw, cond_raw, step_raw, yield_raw = m.group(1), m.group(2).strip(), m.group(3), m.group(4).strip()
    inits: List[Tuple[str, str]] = []
    for item in _split_top_level_commas(init_raw):
        if ":" not in item: return None
        k, v = item.split(":", 1)
        inits.append((k.strip(), v.strip()))
    steps: List[Tuple[str, str]] = []
    for item in _split_top_level_commas(step_raw):
        if ":" not in item: return None
        k, v = item.split(":", 1)
        steps.append((k.strip(), v.strip()))
    if not inits or not steps or not cond_raw or not yield_raw:
        return None
    return LoopSpec(inits=inits, cond=cond_raw, steps=steps, yield_expr=yield_raw)

@dataclass
class SourceSpan:
    line: int
    col: int

@dataclass
class TypeDecl:
    name: str
    base: str
    rules: List[str] = field(default_factory=list)
    kind: str = "ALIAS"
    fields: List[Tuple[str, str]] = field(default_factory=list)
    variants: List[Tuple[str, Optional[str]]] = field(default_factory=list)
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class CapDecl:
    name: str
    allow: List[str] = field(default_factory=list)
    deny: List[str] = field(default_factory=list)
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class ExternDecl:
    """Capability-isolated FFI declaration (`@extern @cap`, Phase 8)."""
    name: str
    cap: str
    op: str
    abi: str  # "C" | "WASI"
    symbol: str
    inputs: List[Tuple[str, str]] = field(default_factory=list)
    out_type: str = ""
    budget: Dict[str, str] = field(default_factory=dict)
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class Instruction:
    reg: str
    op: str
    args: str
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class TestVector:
    inputs: List[Any]
    expected: Any
    raw: str = ""

@dataclass
class SpecBlock:
    pre: List[str] = field(default_factory=list)
    post: List[str] = field(default_factory=list)
    inv: List[str] = field(default_factory=list)
    decreases: List[str] = field(default_factory=list)
    tests: List[TestVector] = field(default_factory=list)

@dataclass
class NodeDecl:
    name: str
    inputs: List[Tuple[str, str]] = field(default_factory=list)
    out_type: str = ""
    caps: List[str] = field(default_factory=list)
    budget: Dict[str, str] = field(default_factory=dict)
    proof_tier: str = DeclaredTier.SMT_PROVED
    domain: Optional[str] = None
    theory: List[str] = field(default_factory=list)
    spec: SpecBlock = field(default_factory=SpecBlock)
    body: List[Instruction] = field(default_factory=list)
    ret_expr: str = ""
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class InferDecl:
    name: str
    inputs: List[Tuple[str, str]] = field(default_factory=list)
    out_type: str = ""
    min_conf: float = 0.95
    model_selector: str = ""
    budget: Dict[str, str] = field(default_factory=dict)
    prompt: str = ""
    verify: str = ""
    fallback: str = ""
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class HoleDecl:
    name: str
    inputs: List[Tuple[str, str]] = field(default_factory=list)
    out_type: str = ""
    caps: List[str] = field(default_factory=list)
    budget: Dict[str, str] = field(default_factory=dict)
    proof_tier: str = DeclaredTier.SMT_PROVED
    domain: Optional[str] = None
    theory: List[str] = field(default_factory=list)
    spec: SpecBlock = field(default_factory=SpecBlock)
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class FillDecl:
    hole_name: str
    agent_meta: str
    body: List[Instruction] = field(default_factory=list)
    ret_expr: str = ""
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class ImportDecl:
    """Content-addressed Merkle L0 import (`@import #h3_<32hex> [AS #alias]`, Phase 11; v3 format since Phase 21)."""
    merkle_ref: str
    alias: Optional[str] = None
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class EquivDecl:
    node_a: str
    node_b: str
    span: SourceSpan = field(default_factory=lambda: SourceSpan(1, 1))

@dataclass
class ProgramAST:
    version: str
    profile: str
    imports: List[ImportDecl] = field(default_factory=list)
    types: List[TypeDecl] = field(default_factory=list)
    caps: List[CapDecl] = field(default_factory=list)
    externs: List[ExternDecl] = field(default_factory=list)
    nodes: List[NodeDecl] = field(default_factory=list)
    infers: List[InferDecl] = field(default_factory=list)
    holes: List[HoleDecl] = field(default_factory=list)
    fills: List[FillDecl] = field(default_factory=list)
    equivs: List[EquivDecl] = field(default_factory=list)


def _theory_domain(node) -> Optional[str]:
    """Domain implied by an explicit THEORY: declaration (v1.0), if any."""
    toks = [str(t).split("<", 1)[0].strip() for t in (getattr(node, "theory", None) or [])]
    if any(t == "Decimal" or str(t).startswith("Decimal") for t in (getattr(node, "theory", None) or [])):
        return "@finance"
    if any(t in ("Float32", "Float64") for t in toks):
        return "@tensor"
    if any(t == "BV64" or t.startswith("UInt") for t in toks):
        return "@systems"
    if any(t == "Async" for t in toks):
        return "@async"
    return None


def effective_domain(node, prog_profile: str) -> str:
    """Resolves the active domain profile for a capsule under @multitheory or single-profile modules (Gap 19)."""
    if getattr(node, "domain", None):
        return node.domain
    _td = _theory_domain(node)
    if _td is not None:
        return _td
    if prog_profile != "@multitheory":
        return prog_profile
    # Deterministic static inference from types & opcodes when DOMAIN: is omitted in @multitheory
    ops = {ins.op for ins in getattr(node, "body", [])}
    types = [t for _, t in getattr(node, "inputs", [])] + [getattr(node, "out_type", "")]
    if ops & {"SPAWN", "AWAIT", "CHAN_NEW", "SEND", "RECV", "PERSIST_LOAD", "PERSIST_STORE", "PERSIST_DELTA"} or any(is_async_type(t) for t in types):
        return "@async"
    if ops & {"BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"} or any(is_systems_type(t) and t.split("<", 1)[0].strip() != "Bytes" for t in types):
        return "@systems"
    if ops & {"FADD", "FSUB", "FMUL", "FDIV", "FCLAMP", "FABS"} or any(is_tensor_type(t) for t in types):
        return "@tensor"
    if ops & {"DADD", "DSUB", "DMUL", "DDIV"} or any(is_decimal_type(t) for t in types):
        return "@finance"
    if "INFER" in ops:
        return "@stochastic"
    return "@core"


def infer_program_profile(prog) -> str:
    """Profile implied by a v1.0 (profile-less header) program's capsules.

    Single-domain programs infer that domain (preserving the L0 profile
    byte); mixed programs stay @multitheory. Empty programs are @core.
    """
    domains = {effective_domain(n, "@multitheory")
               for n in list(getattr(prog, "nodes", []) or []) + list(getattr(prog, "holes", []) or [])}
    if len(domains) == 1:
        return next(iter(domains))
    return "@multitheory" if domains else "@core"
