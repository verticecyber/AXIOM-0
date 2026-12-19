"""Phase 30 (AX-CONTEXT-JOURNAL): deterministic context briefing compiler.

Generates a structured `!AXIOM-CONTEXT v0.1` document for a target
capsule or ?hole from the live program graph, under a strict token
budget with four priority layers:

- P0 (non-negotiable): target signature, CAPS, BUDGET, THEORY and SPEC
  plus the applicable policy digest. If P0 alone (with the header and
  the truncation ledger) exceeds the budget, compilation fails closed
  with ERR_CONTEXT_BUDGET_TOO_SMALL instead of emitting a mutilated
  contract.
- P1: public signatures/contracts of direct callees and referenced
  types (no BODY).
- P2: existing TEST:/PINNED_TEST vectors of target and callees.
- P3: recent relevant .axjournal.json entries (rejected attempts).

Whenever a P1-P3 item is pruned to fit the budget, the document carries
a mandatory `TRUNCATED:` section listing exactly what was omitted
(zero silent truncation, for any --budget-tokens). Token counting uses
tiktoken (`cl100k_base`/`o200k_base`) when installed; without it a
deterministic estimator is used and labelled TOKENIZER_ESTIMATED in
the header. `hf_path` tokenizers require the `tokenizers` library and
fail closed when unavailable.
"""
import hashlib
import re

from .ast_nodes import effective_domain
from .ir import compute_node_merkle_hash, compute_program_hashes_v3
from .journal import canonical_json
from .migrate import derive_theory
from .policy import policy_hash


class ContextBudgetTooSmallError(ValueError):
    """P0 alone exceeds the token budget: fail closed, never mutilate."""
    code = "ERR_CONTEXT_BUDGET_TOO_SMALL"


def _tiktoken_encoding(name):
    try:
        import tiktoken
        return tiktoken.get_encoding(name)
    except Exception:
        return None


def count_tokens(text: str, tokenizer: str = "cl100k_base") -> int:
    if tokenizer in ("cl100k_base", "o200k_base"):
        enc = _tiktoken_encoding(tokenizer)
        if enc is not None:
            return len(enc.encode(text))
        # Deterministic declared-estimate fallback (labelled in header).
        return len(re.findall(r"[A-Za-z0-9]+|[^\sA-Za-z0-9]|\s+", text))
    # hf_path (or any path-like tokenizer spec): fail closed without lib.
    try:
        from tokenizers import Tokenizer
        return len(Tokenizer.from_file(tokenizer).encode(text).ids)
    except Exception as exc:
        raise ValueError(
            f"tokenizer {tokenizer!r} unavailable (install the `tokenizers` "
            f"library or use cl100k_base/o200k_base): {exc}") from exc


def tokenizer_label(tokenizer: str) -> str:
    if tokenizer in ("cl100k_base", "o200k_base"):
        return tokenizer if _tiktoken_encoding(tokenizer) is not None else f"{tokenizer}-estimated"
    return tokenizer


def _theory_tokens(decl) -> list:
    return list(getattr(decl, "theory", None) or derive_theory(decl) or ["Int64"])


def _signature_lines(decl, kind: str, with_body: bool = False) -> list:
    params = ", ".join(f"{k}: {v}" for k, v in decl.inputs)
    bud = ", ".join(f"{k}{v}" for k, v in sorted(decl.budget.items()))
    lines = [f"{kind} {decl.name} IN: [{params}] OUT: {decl.out_type} "
             f"CAPS: [{', '.join(decl.caps)}] BUDGET: [{bud}] THEORY: [{', '.join(_theory_tokens(decl))}]"]
    spec = decl.spec
    for label, clauses in (("PRE", spec.pre), ("POST", spec.post), ("INV", spec.inv),
                           ("DECREASES", spec.decreases)):
        if clauses:
            lines.append(f"  {label}: {'; '.join(clauses)}")
    return lines


def _checksums(prog) -> list:
    out = []
    try:
        hashes = compute_program_hashes_v3(prog)
    except Exception:
        hashes = {}
    for n in prog.nodes:
        out.append((n.name, hashes.get(n.name) or compute_node_merkle_hash(n)))
    for decl in list(prog.types) + list(prog.caps) + list(prog.externs) + list(prog.infers) + list(prog.holes):
        out.append((decl.name, hashlib.sha256(repr(decl).encode("utf-8")).hexdigest()))
    for fl in prog.fills:
        out.append((fl.hole_name, hashlib.sha256(repr(fl).encode("utf-8")).hexdigest()))
    return sorted(out)


def build_context_pack(prog, target=None, budget_tokens: int = 4000,
                       tokenizer: str = "cl100k_base", policy=None,
                       journal_entries=None) -> str:
    """Compile the deterministic !AXIOM-CONTEXT briefing for `target`."""
    if budget_tokens is None or int(budget_tokens) <= 0:
        raise ContextBudgetTooSmallError("budget-tokens must be positive")
    budget_tokens = int(budget_tokens)
    nodes = {n.name: n for n in prog.nodes}
    holes = {h.name: h for h in prog.holes}
    tname = target or (prog.nodes[0].name if prog.nodes else (prog.holes[0].name if prog.holes else None))
    if tname and not tname.startswith("#"):
        tname = "#" + tname
    target_node = nodes.get(tname)
    target_hole = holes.get(tname)
    if target_node is None and target_hole is None:
        raise ValueError(f"context target {target!r} not found in program")
    is_hole = target_node is None
    decl = target_hole if is_hole else target_node
    kind = "?hole" if is_hole else "@node"
    try:
        target_hash = compute_program_hashes_v3(prog)[decl.name]
    except Exception:
        target_hash = compute_node_merkle_hash(decl) if not is_hole else \
            "#h3_" + hashlib.sha256(repr(decl).encode("utf-8")).hexdigest()[:32]
    pol_digest = policy_hash(policy)

    # ---- P0 (non-negotiable) -------------------------------------------
    p0_lines = [f"TARGET: {kind} {decl.name}"]
    p0_lines.extend(_signature_lines(decl, kind))
    p0_lines.append(f"POLICY_DIGEST: {pol_digest}")
    p0_text = "P0:\n" + "\n".join(p0_lines)

    # ---- P1: direct callees + referenced types (no BODY) ----------------
    items = []  # (layer, label, text)
    body = getattr(decl, "body", []) or []
    refs = sorted({m for ins in body for m in re.findall(r"#[A-Za-z_][A-Za-z0-9_]*", ins.args or "")})
    callee_names = [r for r in refs if r in nodes and r != decl.name]
    for cn in callee_names:
        items.append((1, f"P1:{cn}", "\n".join(_signature_lines(nodes[cn], "@node"))))
    type_names = set()
    for t in [t for _pn, t in decl.inputs] + [decl.out_type]:
        base = re.split(r"[<\s\[]", t.strip().lstrip("#"))[0].strip("#")
        cand = "#" + base if base else ""
        if cand in {ty.name for ty in prog.types}:
            type_names.add(cand)
    for cn in callee_names:
        for t in [t for _pn, t in nodes[cn].inputs] + [nodes[cn].out_type]:
            base = re.split(r"[<\s\[]", t.strip().lstrip("#"))[0].strip("#")
            cand = "#" + base if base else ""
            if cand in {ty.name for ty in prog.types}:
                type_names.add(cand)
    for ty in prog.types:
        if ty.name in type_names:
            txt = f"@type {ty.name} BASE: {ty.base}" + "".join(f" RULE: {r}" for r in ty.rules)
            items.append((1, f"P1:{ty.name}", txt))

    # ---- P2: TEST vectors (target + callees) ----------------------------
    for owner in [decl] + [nodes[cn] for cn in callee_names]:
        for i, tv in enumerate(owner.spec.tests):
            items.append((2, f"P2:{owner.name}:TEST[{i}]",
                          f"TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}"))

    # ---- P3: journal entries (recent, as given) -------------------------
    entries = []
    if isinstance(journal_entries, dict):
        entries = list(journal_entries.get("rejected_attempts") or [])
    elif journal_entries:
        entries = list(journal_entries)
    for i, entry in enumerate(entries):
        items.append((3, f"P3:journal_entry_{i + 1}", canonical_json(entry)))

    checksums = ", ".join(f"{name}={chk}" for name, chk in _checksums(prog))
    tlabel = tokenizer_label(tokenizer)

    def assemble(included, dropped):
        def render(used):
            hdr = ["!AXIOM-CONTEXT v0.1",
                   f"BUDGET_TOKENS: {used} / {budget_tokens}",
                   f"TARGET_HASH: {target_hash}",
                   f"POLICY_DIGEST: {pol_digest}",
                   f"DECLARATION_CHECKSUMS: [{checksums}]",
                   f"TOKENIZER: {tlabel}", ""]
            parts = ["\n".join(hdr), p0_text]
            for layer in (1, 2, 3):
                texts = [f"{lab}\n{txt}" for (lay, lab, txt) in included if lay == layer]
                if texts:
                    parts.append(f"P{layer}:\n" + "\n".join(texts))
            if dropped:
                lines = ["TRUNCATED:"] + [f"  {lab} ({count_tokens(txt, tokenizer)} tok)"
                                           for (_lay, lab, txt) in dropped]
                parts.append("\n".join(lines))
            return "\n".join(parts) + "\n"
        used = count_tokens(render(0), tokenizer)
        text = render(used)
        used2 = count_tokens(text, tokenizer)
        if used2 != used:
            text = render(used2)
            used = count_tokens(text, tokenizer)
        return text, used

    included = list(items)
    dropped = []
    while True:
        text, used = assemble(included, dropped)
        if used <= budget_tokens:
            return text
        if not included:
            raise ContextBudgetTooSmallError(
                f"P0 plus header alone needs {used} tokens > budget {budget_tokens}")
        dropped.append(included.pop())
