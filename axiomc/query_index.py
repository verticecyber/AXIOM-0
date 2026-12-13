"""Semantic Merkle Index & Low-Token Agent Discovery Engine (`axiom query`)."""
from dataclasses import asdict, dataclass, field
import os
from typing import Dict, List, Optional
from .ast_nodes import NodeDecl
from .ir import compute_node_merkle_hash
from .lexer_parser import SyntaxErrorAxiom, parse_l1


@dataclass
class CapsuleIndexEntry:
    merkle_hash: str
    kind: str
    name: str
    input_types: List[str]
    out_type: str
    caps: List[str]
    proof_tier: str
    pre: List[str]
    post: List[str]
    tests_count: int
    budget: Dict[str, str]
    source_files: List[str] = field(default_factory=list)
    aliases: List[str] = field(default_factory=list)

    def format_compact_card(self) -> str:
        in_s = ",".join(self.input_types) if self.input_types else "none"
        caps_s = ",".join(self.caps) if self.caps else "none"
        spec_bits = ([f"PRE:{self.pre[0]}"] if self.pre else []) + ([f"POST:{self.post[0]}"] if self.post else [])
        spec_s = " ".join(spec_bits) if spec_bits else "SPEC:none"
        if len(spec_s) > 48: spec_s = spec_s[:45] + "..."
        return f"{self.merkle_hash} | {self.kind} {self.name} | IN:[{in_s}] -> {self.out_type} | CAPS:[{caps_s}] | TIER:{self.proof_tier} | {spec_s}"


def index_workspace(root_dir: str) -> List[CapsuleIndexEntry]:
    by_hash: Dict[str, CapsuleIndexEntry] = {}
    ax_files = [root_dir] if os.path.isfile(root_dir) else []
    if os.path.isdir(root_dir):
        for r, dirs, files in os.walk(root_dir):
            dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", "build", "dist", ".axiom_cache"))
            for fn in sorted(files):
                if fn.endswith(".ax"): ax_files.append(os.path.join(r, fn))
    for fp in ax_files:
        rel_fp = os.path.relpath(fp, root_dir) if os.path.isdir(root_dir) else os.path.basename(fp)
        try:
            with open(fp, "r", encoding="utf-8") as f: prog = parse_l1(f.read())
        except (SyntaxErrorAxiom, OSError):
            continue
        for nd in prog.nodes:
            h = compute_node_merkle_hash(nd)
            in_types = [t.split("<", 1)[0].strip() for _, t in nd.inputs if "@cap" not in t]
            if h in by_hash:
                e = by_hash[h]
                if rel_fp not in e.source_files: e.source_files.append(rel_fp)
                if nd.name != e.name and nd.name not in e.aliases: e.aliases.append(nd.name)
            else:
                by_hash[h] = CapsuleIndexEntry(h, "@node", nd.name, in_types, nd.out_type, list(nd.caps), nd.proof_tier, list(nd.spec.pre), list(nd.spec.post), len(nd.spec.tests), dict(nd.budget), [rel_fp])
        for hl in prog.holes:
            h = compute_node_merkle_hash(NodeDecl(hl.name, hl.inputs, hl.out_type, hl.caps, hl.budget, hl.proof_tier, hl.spec, [], "0"))
            if h not in by_hash:
                in_types = [t.split("<", 1)[0].strip() for _, t in hl.inputs if "@cap" not in t]
                by_hash[h] = CapsuleIndexEntry(h, "?hole", hl.name, in_types, hl.out_type, list(hl.caps), hl.proof_tier, list(hl.spec.pre), list(hl.spec.post), len(hl.spec.tests), dict(hl.budget), [rel_fp])
    return sorted(by_hash.values(), key=lambda e: (e.kind, e.name, e.merkle_hash))


def query_capsules(entries: List[CapsuleIndexEntry], in_filter=None, out_filter=None, caps_filter=None, tier_filter=None, spec_filter=None, hash_filter=None) -> List[CapsuleIndexEntry]:
    out = []
    req_ins = [x.strip() for x in in_filter.split(",") if x.strip()] if in_filter else None
    for e in entries:
        if hash_filter and not e.merkle_hash.startswith(hash_filter.strip()): continue
        if req_ins is not None and (len(e.input_types) != len(req_ins) or any(r.lower() not in a.lower() for r, a in zip(req_ins, e.input_types))): continue
        if out_filter and out_filter.strip().lower() not in e.out_type.lower(): continue
        if caps_filter is not None:
            cf = caps_filter.strip().lower()
            if cf in ("none", "pure", "[]", ""):
                if e.caps: continue
            elif not all(rc in e.caps for rc in [c.strip() for c in caps_filter.split(",") if c.strip()]): continue
        if tier_filter and e.proof_tier.upper() != tier_filter.strip().upper(): continue
        if spec_filter and spec_filter.replace(" ", "").lower() not in " ".join(e.pre + e.post).replace(" ", "").lower(): continue
        out.append(e)
    return out


def entries_to_json_dicts(entries: List[CapsuleIndexEntry]) -> List[Dict]:
    return [asdict(e) for e in entries]
