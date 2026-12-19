"""
Live Transactional Semantic Graph Workspace (`axiomc/graph_workspace.py` — Phase 15 v1.3.0 AX-GRAPH, ADR-001.6).
"""
import copy
from dataclasses import dataclass
import hashlib
import os
import re
import time
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

from .tiers import AssuranceKind, VerdictStatus, _derived_formal_status
from .ast_nodes import (
    CapDecl, EquivDecl, ExternDecl, FillDecl, HoleDecl, InferDecl,
    NodeDecl, ProgramAST, TypeDecl,
)
from .ir import compute_fill_merkle_hash, compute_node_merkle_hash, compute_program_hashes_v3, emit_l1, encode_l0_v3_binary
from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast
from .smt_verifier import SMTProofResult, _topological_node_order, aggregate_verdict, assurance_kind_for_result, is_accepted_verdict, verify_equivalence, verify_node_smt
from .policy import policy_hash
from .static_analyzer import analyze_node_static, analyze_program_static, compute_taint_summaries, synthesize_filled_hole_node


RE_HASH_REF = re.compile(r"#[A-Za-z_][A-Za-z0-9_]*")


def compute_contract_fingerprint(decl: Any) -> str:
    """Computes a canonical hash of a declaration's external contract (excluding BODY/RET for @node)."""
    if isinstance(decl, NodeDecl):
        bud = ",".join(f"{k}{v}" for k, v in sorted(decl.budget.items()) if k != "Latency")
        payload = "|".join([
            "NODE_CONTRACT",
            decl.name,
            "IN:" + ",".join(k + ":" + re.sub(r'\s+', '', t) for k, t in decl.inputs),
            "OUT:" + re.sub(r"\s+", "", decl.out_type),
            "CAPS:" + ",".join(sorted(decl.caps)),
            "BUDGET:" + bud,
            "DOMAIN:" + (decl.domain or ""),
            "TIER:" + decl.proof_tier,
            "PRE:" + ";".join(re.sub(r"\s+", "", x) for x in decl.spec.pre),
            "POST:" + ";".join(re.sub(r"\s+", "", x) for x in decl.spec.post),
            "INV:" + ";".join(re.sub(r"\s+", "", x) for x in decl.spec.inv),
            "DECREASES:" + ";".join(re.sub(r"\s+", "", x) for x in decl.spec.decreases),
            "TEST:" + ";".join(f"[{','.join(map(str, tv.inputs))}]=>{tv.expected}" for tv in decl.spec.tests),
        ])
    elif isinstance(decl, HoleDecl):
        bud = ",".join(f"{k}{v}" for k, v in sorted(decl.budget.items()) if k != "Latency")
        payload = "|".join([
            "HOLE_CONTRACT", decl.name,
            "IN:" + ",".join(k + ":" + re.sub(r'\s+', '', t) for k, t in decl.inputs),
            "OUT:" + re.sub(r"\s+", "", decl.out_type),
            "CAPS:" + ",".join(sorted(decl.caps)),
            "BUDGET:" + bud,
            "PRE:" + ";".join(decl.spec.pre), "POST:" + ";".join(decl.spec.post),
            "DECREASES:" + ";".join(decl.spec.decreases),
            "TEST:" + ";".join(f"[{','.join(map(str, tv.inputs))}]=>{tv.expected}" for tv in decl.spec.tests),
        ])
    elif isinstance(decl, TypeDecl):
        payload = f"TYPE|{decl.name}|{decl.base}|{';'.join(decl.rules)}"
    elif isinstance(decl, CapDecl):
        payload = f"CAP|{decl.name}|{','.join(sorted(decl.allow))}|{','.join(sorted(decl.deny))}"
    elif isinstance(decl, ExternDecl):
        payload = f"EXT|{decl.name}|{decl.cap}|{decl.op}|{decl.abi}|{decl.symbol}|{decl.inputs}|{decl.out_type}|{sorted((k, v) for k, v in decl.budget.items() if k != 'Latency')}"
    elif isinstance(decl, InferDecl):
        # Phase 21 (P1-10): model/prompt/fallback are part of the contract;
        # changing them must change the fingerprint (and graph root).
        payload = f"INF|{decl.name}|{decl.inputs}|{decl.out_type}|{decl.min_conf}|{decl.model_selector}|{decl.prompt!r}|{decl.verify}|{decl.fallback}|{sorted((k, v) for k, v in decl.budget.items() if k != 'Latency')}"
    else:
        payload = repr(decl)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _extract_node_refs(node: NodeDecl) -> Set[str]:
    refs: Set[str] = set()
    for _, pt in node.inputs:
        refs.update(RE_HASH_REF.findall(pt))
    refs.update(RE_HASH_REF.findall(node.out_type))
    refs.update(node.caps)
    for ins in node.body:
        refs.update(RE_HASH_REF.findall(ins.args))
    refs.update(RE_HASH_REF.findall(node.ret_expr))
    refs.discard(node.name)
    return refs


def _extract_hole_refs(hole: HoleDecl) -> Set[str]:
    refs: Set[str] = set()
    for _, pt in hole.inputs:
        refs.update(RE_HASH_REF.findall(pt))
    refs.update(RE_HASH_REF.findall(hole.out_type))
    refs.update(hole.caps)
    refs.discard(hole.name)
    return refs


def _extract_type_refs(td: TypeDecl) -> Set[str]:
    refs = set(RE_HASH_REF.findall(td.base))
    refs.discard(td.name)
    return refs


def _extract_extern_refs(ext: ExternDecl) -> Set[str]:
    refs = {ext.cap}
    for _, pt in ext.inputs:
        refs.update(RE_HASH_REF.findall(pt))
    refs.update(RE_HASH_REF.findall(ext.out_type))
    refs.discard(ext.name)
    return refs


def _extract_infer_refs(inf: InferDecl) -> Set[str]:
    refs: Set[str] = set()
    for _, pt in inf.inputs:
        refs.update(RE_HASH_REF.findall(pt))
    refs.update(RE_HASH_REF.findall(inf.out_type))
    refs.discard(inf.name)
    return refs


@dataclass
class GraphImpactReport:
    target: str
    kind: str
    change_kind: str
    direct_dependents: List[str]
    transitive_dependents: List[str]
    nodes_to_reverify: List[str]
    nodes_unaffected: List[str]


@dataclass
class GraphUpsertResult:
    status: str
    workspace_id: str
    target: str
    kind: str
    change_kind: str
    merkle_hash: str
    reverified_nodes: List[str]
    skipped_cached_nodes: int
    total_nodes: int
    elapsed_ms: float
    delta_report: Optional[str] = None
    assurance_kind: str = ""
    properties_checked: int = 0
    properties_instrumented: int = 0


@dataclass
class GraphCommitResult:
    status: str
    workspace_id: str
    graph_merkle_root: str
    total_nodes: int
    l0_size_bytes: int
    out_ax_path: Optional[str] = None
    out_l0_path: Optional[str] = None
    error: Optional[str] = None
    assurances_present: Tuple[str, ...] = ()
    aggregate_status: str = ""


class AxiomGraphWorkspace:
    """Live in-memory transactional Merkle-DAG workspace for incremental AI synthesis."""

    def __init__(self, workspace_id: str, profile: str = "@core", version: str = "v0.1", policy=None):
        # Operator policy (Phase 20 r3): authority never comes from the
        # capsule source or the upsert caller.
        self.policy = policy
        self.workspace_id = workspace_id
        self.version = version
        self.profile = profile
        self.types: Dict[str, TypeDecl] = {}
        self.caps: Dict[str, CapDecl] = {}
        self.externs: Dict[str, ExternDecl] = {}
        self.infers: Dict[str, InferDecl] = {}
        self.holes: Dict[str, HoleDecl] = {}
        self.nodes: Dict[str, NodeDecl] = {}
        self.fills: Dict[str, FillDecl] = {}
        self.equivs: Dict[Tuple[str, str], EquivDecl] = {}
        self._proof_cache: Dict[str, Tuple[str, str, SMTProofResult]] = {}

    def to_program_ast(self) -> ProgramAST:
        return ProgramAST(
            version=self.version,
            profile=self.profile,
            types=list(self.types.values()),
            caps=list(self.caps.values()),
            externs=list(self.externs.values()),
            nodes=list(self.nodes.values()),
            infers=list(self.infers.values()),
            holes=list(self.holes.values()),
            fills=list(self.fills.values()),
            equivs=list(self.equivs.values()),
        )

    def _all_decls(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {}
        d.update(self.types); d.update(self.caps); d.update(self.externs)
        d.update(self.infers); d.update(self.holes); d.update(self.nodes)
        return d

    def build_reverse_deps(self) -> Dict[str, Set[str]]:
        rev: Dict[str, Set[str]] = {}
        for nm, td in self.types.items():
            for r in _extract_type_refs(td): rev.setdefault(r, set()).add(nm)
        for nm, ext in self.externs.items():
            for r in _extract_extern_refs(ext): rev.setdefault(r, set()).add(nm)
        for nm, inf in self.infers.items():
            for r in _extract_infer_refs(inf): rev.setdefault(r, set()).add(nm)
        for nm, hl in self.holes.items():
            for r in _extract_hole_refs(hl): rev.setdefault(r, set()).add(nm)
        for nm, nd in self.nodes.items():
            for r in _extract_node_refs(nd): rev.setdefault(r, set()).add(nm)
        return rev

    def _reverse_cone(self, root_name: str, rev_map: Optional[Dict[str, Set[str]]] = None) -> Tuple[List[str], List[str]]:
        rev = rev_map if rev_map is not None else self.build_reverse_deps()
        direct = sorted(rev.get(root_name, set()))
        visited: Set[str] = set()
        queue = list(direct)
        while queue:
            cur = queue.pop(0)
            if cur in visited: continue
            visited.add(cur)
            for nxt in rev.get(cur, set()):
                if nxt not in visited:
                    queue.append(nxt)
        return direct, sorted(visited)

    def _deps_contract_sig(self, node: NodeDecl) -> str:
        all_d = self._all_decls()
        refs = sorted(_extract_node_refs(node))
        parts = [f"{r}:{compute_contract_fingerprint(all_d[r])}" for r in refs if r in all_d]
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]

    def _parse_single_declaration(self, decl_l1: str) -> Tuple[str, str, Any]:
        txt = decl_l1.strip()
        if not txt.startswith("!AXIOM"):
            txt = f"!AXIOM {self.version} {self.profile}\n\n{txt}\n"
        prog = parse_l1(txt, validate_symbols=False)
        found: List[Tuple[str, str, Any]] = []
        for t in prog.types: found.append(("@type", t.name, t))
        for c in prog.caps: found.append(("@cap", c.name, c))
        for e in prog.externs: found.append(("@extern", e.name, e))
        for inf in prog.infers: found.append(("@infer", inf.name, inf))
        for h in prog.holes: found.append(("?hole", h.name, h))
        for n in prog.nodes: found.append(("@node", n.name, n))
        for fl in prog.fills: found.append(("@fill", fl.hole_name, fl))
        for eq in prog.equivs: found.append(("@equiv", f"{eq.node_a}::{eq.node_b}", eq))
        if len(found) != 1:
            raise ValueError(f"Expected exactly 1 declaration in upsert patch, found {len(found)}")
        return found[0]

    def compute_impact(self, target_name: str, proposed_decl_l1: Optional[str] = None) -> GraphImpactReport:
        rev = self.build_reverse_deps()
        direct, trans = self._reverse_cone(target_name, rev)
        existing_all = self._all_decls()
        kind = "@node" if target_name in self.nodes else ("@type" if target_name in self.types else ("@cap" if target_name in self.caps else ("?hole" if target_name in self.holes else "@decl")))
        change_kind = "CONTRACT_CHANGE"

        if proposed_decl_l1 is not None:
            p_kind, p_name, p_obj = self._parse_single_declaration(proposed_decl_l1)
            kind = p_kind
            target_name = p_name
            direct, trans = self._reverse_cone(target_name, rev)
            if p_kind == "@node":
                if p_name not in self.nodes:
                    change_kind = "NEW"
                else:
                    old_n = self.nodes[p_name]
                    if compute_node_merkle_hash(old_n) == compute_node_merkle_hash(p_obj):
                        change_kind = "UNCHANGED"
                    elif compute_contract_fingerprint(old_n) == compute_contract_fingerprint(p_obj):
                        change_kind = "BODY_ONLY_CHANGE"
                    else:
                        change_kind = "CONTRACT_CHANGE"
            elif p_kind == "@fill":
                change_kind = "BODY_ONLY_CHANGE"
            else:
                if p_name not in existing_all:
                    change_kind = "NEW"
                elif compute_contract_fingerprint(existing_all[p_name]) == compute_contract_fingerprint(p_obj):
                    change_kind = "UNCHANGED"
                else:
                    change_kind = "CONTRACT_CHANGE"

        if change_kind == "UNCHANGED":
            reverify: List[str] = []
        elif change_kind == "BODY_ONLY_CHANGE":
            reverify = [target_name] if kind == "@node" else []
        elif change_kind == "NEW":
            reverify = [target_name] if kind == "@node" else [d for d in trans if d in self.nodes]
        else:
            reverify_set = {d for d in trans if d in self.nodes}
            if kind == "@node":
                reverify_set.add(target_name)
            reverify = sorted(reverify_set)

        all_nodes = sorted(self.nodes.keys() | ({target_name} if kind == "@node" else set()))
        unaffected = [n for n in all_nodes if n not in set(reverify)]
        return GraphImpactReport(
            target=target_name, kind=kind, change_kind=change_kind,
            direct_dependents=direct, transitive_dependents=trans,
            nodes_to_reverify=reverify, nodes_unaffected=unaffected,
        )

    def _verify_node_set(self, node_names: List[str]) -> Tuple[bool, Optional[str], List[str]]:
        # Full-program static analysis under operator policy first
        # (summaries/policy gate); per-node SMT follows.
        _prog = self.to_program_ast()
        _st = analyze_program_static(_prog, policy=self.policy)
        if _st:
            return False, "\n".join(_st), []
        _rt, _ht, _rm, _hm = compute_taint_summaries(_prog, policy=self.policy)
        # Phase 21 (P1-10): proof-cache identity is the transitive program
        # hash, so a callee body/cap/infer change invalidates the caller.
        _prog_hashes = compute_program_hashes_v3(_prog)
        reverified: List[str] = []
        for nm in node_names:
            if nm not in self.nodes:
                continue
            nd = self.nodes[nm]
            nh = _prog_hashes[nm]
            dsig = self._deps_contract_sig(nd)
            cached = self._proof_cache.get(nm)
            if cached is not None and cached[0] == nh and cached[1] == dsig + policy_hash(self.policy) and is_accepted_verdict(cached[2].status):
                continue

            st_errs = analyze_node_static(
                nd, self.caps, self.infers, self.holes, self.fills,
                type_map=self.types, node_map=self.nodes, extern_map=self.externs,
                target_kind="@node", profile=self.profile, policy=self.policy,
                return_taint=_rt, hole_taint=_ht, return_meta=_rm, hole_meta=_hm,
            )
            if st_errs:
                return False, "\n".join(st_errs), reverified

            sr = verify_node_smt(
                nd, holes_by_name=self.holes, types_by_name=self.types,
                nodes_by_name=self.nodes, fills_by_name=self.fills,
                target_kind="@node", profile=self.profile,
            )
            reverified.append(nm)
            if not is_accepted_verdict(sr.status):
                return False, (sr.delta_report or f"SMT Proof Failed for {nm}"), reverified
            self._proof_cache[nm] = (nh, dsig + policy_hash(self.policy), sr)

        for start in node_names:
            if start not in self.nodes: continue
            stack, seen = [(start, [])], set()
            while stack:
                cur, path = stack.pop()
                if cur in path:
                    if len(path) == 1 and cur == start:
                        continue
                    return False, f"!AXIOM-DELTA v0.2\nSTATUS: REJECTED\nSTAGE: CALL_GRAPH_CYCLE_CHECK\nVIOLATED: Cyclic dependency {' -> '.join(path + [cur])}", reverified
                if cur in seen or cur not in self.nodes: continue
                seen.add(cur)
                for ins in self.nodes[cur].body:
                    if ins.op in ("CALL", "SPAWN"):
                        tgt = ins.args.split()[0]
                        if tgt in self.nodes and tgt != cur:
                            stack.append((tgt, path + [cur]))
        return True, None, reverified

    def _assurance_records(self) -> List[Dict[str, Any]]:
        """Phase 26: per-node verification records from the proof cache."""
        records = []
        for nm in sorted(self.nodes):
            cached = self._proof_cache.get(nm)
            if cached is None:
                continue
            sr = cached[2]
            records.append({
                "target": nm, "status": sr.status, "tier": sr.proof_tier,
                "engine": sr.engine, "assurance_kind": assurance_kind_for_result(sr),
                "properties_checked": sr.properties_checked,
                "properties_instrumented": sr.properties_instrumented,
                "samples_checked": sr.samples_checked,
                "obligations": sr.obligations_checked,
            })
        return records

    @staticmethod
    def _applied_status(sr) -> str:
        if sr is None: return VerdictStatus.APPLIED_VALIDATED
        if sr.status == VerdictStatus.PROVED: return _derived_formal_status(VerdictStatus.APPLIED_PROVED, getattr(sr, "evidence", None), expected_kind="node", expected_subject=getattr(sr, "node_hash", None))
        if sr.status == VerdictStatus.FUZZ_BOUNDED_5K_OK: return VerdictStatus.APPLIED_FUZZ_BOUNDED
        return VerdictStatus.APPLIED_RUNTIME_GUARDED

    def load_program(self, src_or_ast) -> Dict[str, Any]:
        t0 = time.perf_counter()
        prog = parse_l1(src_or_ast) if isinstance(src_or_ast, str) else copy.deepcopy(src_or_ast)
        self.version = prog.version
        self.profile = prog.profile
        self.types = {t.name: t for t in prog.types}
        self.caps = {c.name: c for c in prog.caps}
        self.externs = {e.name: e for e in prog.externs}
        self.infers = {i.name: i for i in prog.infers}
        self.holes = {h.name: h for h in prog.holes}
        self.nodes = {n.name: n for n in prog.nodes}
        self.fills = {fl.hole_name: fl for fl in prog.fills}
        self.equivs = {(eq.node_a, eq.node_b): eq for eq in prog.equivs}
        self._proof_cache.clear()

        ok, err, rev_list = self._verify_node_set(list(self.nodes.keys()))
        dt = (time.perf_counter() - t0) * 1000.0
        _records = self._assurance_records()
        _agg, _agg_kind = aggregate_verdict([self._proof_cache[nm][2] for nm in sorted(self.nodes) if nm in self._proof_cache]) if ok else (VerdictStatus.PARTIAL_REJECTED, AssuranceKind.MIXED)
        _open_map = {
            VerdictStatus.PROVED: VerdictStatus.OPEN_PROVED,
            VerdictStatus.VERIFIED_FUZZ_BOUNDED: VerdictStatus.OPEN_VERIFIED_FUZZ_BOUNDED,
            VerdictStatus.RUNTIME_GUARDED: VerdictStatus.OPEN_RUNTIME_GUARDED,
            VerdictStatus.VERIFIED_RUNTIME_CHECKED: VerdictStatus.OPEN_VERIFIED_RUNTIME_CHECKED,
            VerdictStatus.VERIFIED_MIXED_TIERS: VerdictStatus.OPEN_VERIFIED_MIXED_TIERS,
        }
        return {
            "status": _open_map.get(_agg, VerdictStatus.OPEN_WITH_ERRORS) if ok else VerdictStatus.OPEN_WITH_ERRORS,
            "aggregate_status": _agg if ok else VerdictStatus.PARTIAL_REJECTED,
            "assurance_kind": _agg_kind,
            "assurances_present": sorted({r["assurance_kind"] for r in _records}),
            "nodes": _records,
            "workspace_id": self.workspace_id,
            "profile": self.profile,
            "counts": {
                "types": len(self.types), "caps": len(self.caps), "externs": len(self.externs),
                "infers": len(self.infers), "holes": len(self.holes), "nodes": len(self.nodes),
            },
            "verified_nodes": len(rev_list),
            "graph_merkle_root": self.compute_graph_merkle_root(),
            "elapsed_ms": round(dt, 3),
            "error": err,
        }

    def upsert(self, declaration_l1: str, transactional: bool = True) -> GraphUpsertResult:
        t0 = time.perf_counter()
        try:
            kind, name, obj = self._parse_single_declaration(declaration_l1)
        except (SyntaxErrorAxiom, ValueError) as exc:
            dt = (time.perf_counter() - t0) * 1000.0
            return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, "?", "?", "SYNTAX_ERROR", "", [], len(self.nodes), len(self.nodes), round(dt, 4), str(exc))

        impact = self.compute_impact(name, declaration_l1)

        prev_slot = None
        if kind == "@type": prev_slot = self.types.get(name); self.types[name] = obj
        elif kind == "@cap": prev_slot = self.caps.get(name); self.caps[name] = obj
        elif kind == "@extern": prev_slot = self.externs.get(name); self.externs[name] = obj
        elif kind == "@infer": prev_slot = self.infers.get(name); self.infers[name] = obj
        elif kind == "?hole": prev_slot = self.holes.get(name); self.holes[name] = obj
        elif kind == "@node": prev_slot = self.nodes.get(name); self.nodes[name] = obj
        elif kind == "@fill": prev_slot = self.fills.get(name); self.fills[name] = obj
        elif kind == "@equiv": prev_slot = self.equivs.get((obj.node_a, obj.node_b)); self.equivs[(obj.node_a, obj.node_b)] = obj

        def _rollback() -> None:
            if kind == "@type":
                if prev_slot is None: self.types.pop(name, None)
                else: self.types[name] = prev_slot
            elif kind == "@cap":
                if prev_slot is None: self.caps.pop(name, None)
                else: self.caps[name] = prev_slot
            elif kind == "@extern":
                if prev_slot is None: self.externs.pop(name, None)
                else: self.externs[name] = prev_slot
            elif kind == "@infer":
                if prev_slot is None: self.infers.pop(name, None)
                else: self.infers[name] = prev_slot
            elif kind == "?hole":
                if prev_slot is None: self.holes.pop(name, None)
                else: self.holes[name] = prev_slot
            elif kind == "@node":
                if prev_slot is None: self.nodes.pop(name, None)
                else: self.nodes[name] = prev_slot
            elif kind == "@fill":
                if prev_slot is None: self.fills.pop(name, None)
                else: self.fills[name] = prev_slot
            elif kind == "@equiv":
                k_eq = (obj.node_a, obj.node_b)
                if prev_slot is None: self.equivs.pop(k_eq, None)
                else: self.equivs[k_eq] = prev_slot

        try:
            validate_wellformed_ast(self.to_program_ast())
        except SyntaxErrorAxiom as wf_exc:
            if transactional: _rollback()
            dt = (time.perf_counter() - t0) * 1000.0
            return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, name, kind, impact.change_kind, "", [], len(self.nodes), len(self.nodes), round(dt, 4), str(wf_exc))

        if kind == "@fill":
            if name not in self.holes:
                if transactional: _rollback()
                dt = (time.perf_counter() - t0) * 1000.0
                return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, name, kind, impact.change_kind, "", [], len(self.nodes), len(self.nodes), round(dt, 4), f"Unknown ?hole '{name}'")
            synth = synthesize_filled_hole_node(self.holes[name], obj)
            _rt2, _ht2, _rm2, _hm2 = compute_taint_summaries(self.to_program_ast(), policy=self.policy)
            st_e = analyze_node_static(synth, self.caps, self.infers, self.holes, self.fills, self.types, self.nodes, self.externs, target_kind=f"@fill({obj.agent_meta})", profile=self.profile, policy=self.policy, return_taint=_rt2, hole_taint=_ht2, return_meta=_rm2, hole_meta=_hm2)
            if st_e:
                if transactional: _rollback()
                dt = (time.perf_counter() - t0) * 1000.0
                return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, name, kind, impact.change_kind, "", [], len(self.nodes), len(self.nodes), round(dt, 4), "\n".join(st_e))
            sr_f = verify_node_smt(synth, self.holes, self.types, self.nodes, self.fills, target_kind=f"@fill({obj.agent_meta})", profile=self.profile)
            if not is_accepted_verdict(sr_f.status):
                if transactional: _rollback()
                dt = (time.perf_counter() - t0) * 1000.0
                return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, name, kind, impact.change_kind, "", [name], len(self.nodes), len(self.nodes), round(dt, 4), sr_f.delta_report)
            mh = compute_node_merkle_hash(synth)
            dt = (time.perf_counter() - t0) * 1000.0
            return GraphUpsertResult(self._applied_status(sr_f), self.workspace_id, name, kind, impact.change_kind, mh, [name], len(self.nodes), len(self.nodes), round(dt, 4),
                                     assurance_kind=assurance_kind_for_result(sr_f), properties_checked=sr_f.properties_checked, properties_instrumented=sr_f.properties_instrumented)

        if kind == "@equiv":
            er = verify_equivalence(self.to_program_ast(), obj.node_a, obj.node_b)
            if er.status not in (VerdictStatus.EQUIV_PROVED, VerdictStatus.EQUIV_FUZZ_BOUNDED):
                if transactional: _rollback()
                dt = (time.perf_counter() - t0) * 1000.0
                return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, name, kind, impact.change_kind, "", [], len(self.nodes), len(self.nodes), round(dt, 4), er.delta_report)
            dt = (time.perf_counter() - t0) * 1000.0
            return GraphUpsertResult(_derived_formal_status(VerdictStatus.APPLIED_PROVED, er.evidence, expected_kind="equivalence", expected_subject=er.evidence.subject_digest) if er.status == VerdictStatus.EQUIV_PROVED else VerdictStatus.APPLIED_FUZZ_BOUNDED, self.workspace_id, name, kind, impact.change_kind, "#equiv", [], len(self.nodes), len(self.nodes), round(dt, 4),
                                     assurance_kind=AssuranceKind.FORMAL if er.status == VerdictStatus.EQUIV_PROVED else AssuranceKind.BOUNDED_SAMPLING, properties_checked=getattr(er, "properties_checked", 0))

        ok, err, reverified = self._verify_node_set(impact.nodes_to_reverify)
        if not ok:
            if transactional:
                _rollback()
            dt = (time.perf_counter() - t0) * 1000.0
            return GraphUpsertResult(
                status="REJECTED_ROLLED_BACK",
                workspace_id=self.workspace_id, target=name, kind=kind, change_kind=impact.change_kind,
                merkle_hash="", reverified_nodes=reverified,
                skipped_cached_nodes=max(0, len(self.nodes) - len(impact.nodes_to_reverify)),
                total_nodes=len(self.nodes), elapsed_ms=round(dt, 4), delta_report=err,
            )

        mh = compute_node_merkle_hash(obj) if kind == "@node" else compute_contract_fingerprint(obj)
        dt = (time.perf_counter() - t0) * 1000.0
        _sr_up = self._proof_cache.get(name, (None, None, None))[2]
        # Phase 26 corrective BF26-03: a non-node declaration has no SMT
        # proof of its own — neutral APPLIED_VALIDATED, never formal
        # guarantee. APPLIED_PROVED requires the full freshly verified
        # cone (target + reverified dependents) to be SMT PROVED.
        if kind != "@node":
            _up_status, _up_kind = VerdictStatus.APPLIED_VALIDATED, ""
            _sr_up = None
        else:
            _cone = [self._proof_cache[n][2] for n in dict.fromkeys([name] + list(reverified)) if n in self._proof_cache]
            _agg_u, _up_kind = aggregate_verdict(_cone) if _cone else (VerdictStatus.PARTIAL_REJECTED, AssuranceKind.FORMAL)
            if _agg_u == VerdictStatus.PROVED:
                _up_status = _derived_formal_status(VerdictStatus.APPLIED_PROVED, _cone[0].evidence, expected_kind="node", expected_subject=_cone[0].node_hash)
            else:
                _up_status = {VerdictStatus.VERIFIED_FUZZ_BOUNDED: VerdictStatus.APPLIED_FUZZ_BOUNDED,
                              VerdictStatus.RUNTIME_GUARDED: VerdictStatus.APPLIED_RUNTIME_GUARDED, VerdictStatus.VERIFIED_RUNTIME_CHECKED: VerdictStatus.APPLIED_RUNTIME_GUARDED,
                              VerdictStatus.VERIFIED_MIXED_TIERS: VerdictStatus.APPLIED_VERIFIED_MIXED_TIERS}.get(_agg_u, self._applied_status(_sr_up))
        return GraphUpsertResult(
            status=_up_status,
            workspace_id=self.workspace_id, target=name, kind=kind, change_kind=impact.change_kind,
            merkle_hash=mh, reverified_nodes=reverified,
            skipped_cached_nodes=max(0, len(self.nodes) - len(reverified)),
            total_nodes=len(self.nodes), elapsed_ms=round(dt, 4),
            assurance_kind=_up_kind,
            properties_checked=getattr(_sr_up, "properties_checked", 0),
            properties_instrumented=getattr(_sr_up, "properties_instrumented", 0),
        )

    def attach_journal(self, journal: dict, path: str) -> str:
        """Phase 30: store the signed provenance journal sidecar in the workspace.

        The journal lives out-of-band (never in the Merkle payload), so
        attaching or replacing it cannot change any #h3 identity.
        """
        from .journal import write_journal_file
        self._journal = dict(journal)
        return write_journal_file(path, journal)

    def compute_graph_merkle_root(self) -> str:
        # Phase 21 (P1-10): root binds transitive node identities AND every
        # non-node declaration (caps, types, externs incl. symbol, infers
        # incl. prompt/model/fallback, holes and fills).
        prog_hashes = compute_program_hashes_v3(self.to_program_ast())
        items = [f"NODE:{nm}:{h}" for nm, h in sorted(prog_hashes.items())]
        for kind_map in (self.types, self.caps, self.externs, self.infers, self.holes):
            for nm in sorted(kind_map):
                items.append(f"DECL:{nm}:{compute_contract_fingerprint(kind_map[nm])}")
        for hole_name in sorted(self.fills):
            fl = self.fills[hole_name]
            fill_h = compute_fill_merkle_hash(self.holes[hole_name], fl) if hole_name in self.holes else "ORPHAN"
            items.append(f"FILL:{hole_name}:{fill_h}")
        return "#g_" + hashlib.sha256("|".join(items).encode("utf-8")).hexdigest()[:16]

    def commit(self, out_ax_path: Optional[str] = None, out_l0_path: Optional[str] = None) -> GraphCommitResult:
        _prog_hashes = compute_program_hashes_v3(self.to_program_ast())
        dirty = []
        for nm, nd in self.nodes.items():
            c = self._proof_cache.get(nm)
            if c is None or c[0] != _prog_hashes[nm] or c[1] != self._deps_contract_sig(nd) + policy_hash(self.policy) or not is_accepted_verdict(c[2].status):
                dirty.append(nm)
        if dirty:
            ok, err, _ = self._verify_node_set(dirty)
            if not ok:
                return GraphCommitResult(VerdictStatus.REJECTED_UNPROVED, self.workspace_id, self.compute_graph_merkle_root(), len(self.nodes), 0, error=err)

        prog = self.to_program_ast()
        l1_txt = emit_l1(prog)
        l0_bytes = encode_l0_v3_binary(prog)

        if out_ax_path:
            tmp_ax = f"{out_ax_path}.tmp.{os.getpid()}"
            os.makedirs(os.path.dirname(os.path.abspath(out_ax_path)), exist_ok=True)
            with open(tmp_ax, "w", encoding="utf-8") as f:
                f.write(l1_txt)
            os.replace(tmp_ax, out_ax_path)
        if out_l0_path:
            tmp_l0 = f"{out_l0_path}.tmp.{os.getpid()}"
            os.makedirs(os.path.dirname(os.path.abspath(out_l0_path)), exist_ok=True)
            with open(tmp_l0, "wb") as f:
                f.write(l0_bytes)
            os.replace(tmp_l0, out_l0_path)

        _records = self._assurance_records()
        _agg_c, _agg_kind_c = aggregate_verdict([self._proof_cache[nm][2] for nm in sorted(self.nodes) if nm in self._proof_cache])
        return GraphCommitResult(
            status="COMMITTED",
            workspace_id=self.workspace_id,
            graph_merkle_root=self.compute_graph_merkle_root(),
            total_nodes=len(self.nodes),
            l0_size_bytes=len(l0_bytes),
            out_ax_path=out_ax_path,
            out_l0_path=out_l0_path,
            assurances_present=tuple(sorted({r["assurance_kind"] for r in _records})),
            aggregate_status=_agg_c,
        )


class GraphWorkspaceManager:
    """Manages multiple concurrent live transactional graph workspaces inside `axiom mcp`."""

    def __init__(self, policy=None):
        self.policy = policy
        self.workspaces: Dict[str, AxiomGraphWorkspace] = {}

    def open_workspace(self, source: Optional[str] = None, profile: str = "@core", workspace_id: Optional[str] = None) -> Dict[str, Any]:
        wid = workspace_id or f"ws_{uuid.uuid4().hex[:10]}"
        if wid in self.workspaces:
            raise ValueError(f"workspace '{wid}' already exists (refusing to clobber)")
        ws = AxiomGraphWorkspace(wid, profile=profile, policy=self.policy)
        self.workspaces[wid] = ws
        if source and source.strip():
            return ws.load_program(source)
        return {
            "status": VerdictStatus.OPEN_EMPTY,
            "workspace_id": wid,
            "profile": profile,
            "counts": {"types": 0, "caps": 0, "externs": 0, "infers": 0, "holes": 0, "nodes": 0},
            "verified_nodes": 0,
            "graph_merkle_root": ws.compute_graph_merkle_root(),
            "elapsed_ms": 0.0,
        }

    def get(self, workspace_id: str) -> AxiomGraphWorkspace:
        if workspace_id not in self.workspaces:
            raise KeyError(f"Unknown graph workspace_id '{workspace_id}'")
        return self.workspaces[workspace_id]
