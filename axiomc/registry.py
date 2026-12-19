"""
Immutable Content-Addressed Merkle Package Registry (`axiomc/registry.py` — Phase 11, hardened in Phase 21 `AX-MERKLE-SEC`).

Addresses Gap 6:
  - Indexes capsules exclusively by canonical L0 semantic Merkle hash (`#h3_<32hex>`,
    transitive program hash binding callees and `@cap` definitions, P0-13/P0-17)
    and packages by L0 binary SHA-256 (`#pkg3_<32hex>`). Legacy `#h_`/`#pkg_`
    artifacts are rejected fail-closed.
  - Capsules bundle the full transitive closure of their dependencies (P0-16);
    linking hash-scopes imported names so consumer decls cannot hijack them.
  - Optional Ed25519 package signatures verified against operator
    `trust_roots.json`/`revocations.json` (`axiomc/trust_store.py`).
  - Enforces **Proof-Before-Publish**: unverified or SMT-rejected code cannot be published.
  - Enforces **Fail-Closed Cryptographic Integrity on Fetch/Link**: recomputes both the
    256-bit L0 binary SHA-256 and the alpha-normalized `#h_...` capsule hash on every load;
    any 1-bit tampering raises `RegistryIntegrityError`.
  - Provides both a local filesystem Content-Addressed Store (`AxiomMerkleRegistry`)
    and a zero-dependency HTTP Registry Server & Client (`AxiomRegistryHTTPServer`,
    `AxiomRemoteRegistryClient`).
"""
import copy
from dataclasses import asdict, dataclass, field
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import threading
from typing import Dict, List, Optional, Tuple
import urllib.error
import urllib.request

from .tiers import AssuranceKind, VerdictStatus, DeclaredTier, _derived_formal_status, require_smt_evidence
from .ast_nodes import CapDecl, NodeDecl, ProgramAST, TypeDecl
from .ir import _REF_TOKEN_RE, _node_ref_names, compute_node_merkle_hash, compute_program_hashes_v3, decode_l0_binary, encode_l0_v3_binary
from .lexer_parser import parse_l1
from .smt_verifier import assurance_kind_for_result, is_accepted_verdict, verify_program_smt
from .static_analyzer import analyze_program_static
from .trust_store import TrustStoreError, load_trust_store, verify_package_signature


class RegistryError(Exception):
    pass


class RegistryVerificationError(RegistryError):
    pass


class RegistryIntegrityError(RegistryError):
    pass


class RegistryNotFoundError(RegistryError):
    pass


@dataclass
class PublishedCapsuleMeta:
    merkle_hash: str
    canonical_name: str
    profile: str
    in_types: List[str]
    out_type: str
    caps: List[str]
    proof_tier: str
    smt_engine: str
    l0_sha256: str
    package_id: str
    assurance_kind: str = ""
    properties_checked: int = 0
    properties_instrumented: int = 0


@dataclass
class PublishedPackageMeta:
    package_id: str
    profile: str
    l0_sha256: str
    l0_size_bytes: int
    capsule_hashes: List[str] = field(default_factory=list)
    signer_did: str = ""
    signature: str = ""
    publish_status: str = ""
    assurance_kind: str = ""


def compute_package_id(l0_blob: bytes) -> str:
    return "#pkg3_" + hashlib.sha256(l0_blob).hexdigest()[:32]


def _rewrite_ref_names(text: str, rename: Dict[str, str]) -> str:
    if not rename or not text:
        return text
    out = text
    for orig in sorted(rename, key=len, reverse=True):
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(orig)}(?![A-Za-z0-9_])", rename[orig], out)
    return out


def _transitive_closure(prog: ProgramAST, root_name: str) -> ProgramAST:
    """Reachable sub-program for one capsule root (Phase 21, P0-16): every
    transitively referenced node plus the caps/types/externs/infers/holes
    those nodes (transitively) reference, with their fills/equivs."""
    nodes_by_name = {n.name: n for n in prog.nodes}
    if root_name not in nodes_by_name:
        raise RegistryError(f"capsule root '{root_name}' not found in program")
    reachable = set()
    stack = [root_name]
    while stack:
        cur = stack.pop()
        if cur in reachable:
            continue
        reachable.add(cur)
        for ref in _node_ref_names(nodes_by_name[cur]):
            if ref in nodes_by_name and ref not in reachable:
                stack.append(ref)

    caps_by_name = {c.name: c for c in prog.caps}
    types_by_name = {t.name: t for t in prog.types}
    externs_by_name = {e.name: e for e in prog.externs}
    infers_by_name = {i.name: i for i in prog.infers}
    holes_by_name = {h.name: h for h in prog.holes}
    needed_caps, needed_types, needed_externs, needed_infers, needed_holes = set(), set(), set(), set(), set()

    def _collect(refs) -> bool:
        changed = False
        for ref in refs:
            if ref in caps_by_name and ref not in needed_caps:
                needed_caps.add(ref); changed = True
            if ref in types_by_name and ref not in needed_types:
                needed_types.add(ref); changed = True
            if ref in externs_by_name and ref not in needed_externs:
                needed_externs.add(ref); changed = True
            if ref in infers_by_name and ref not in needed_infers:
                needed_infers.add(ref); changed = True
            if ref in holes_by_name and ref not in needed_holes:
                needed_holes.add(ref); changed = True
        return changed

    def _type_refs_of(params, out_type) -> set:
        refs = set()
        for _, t in params:
            refs.update(_REF_TOKEN_RE.findall(t))
        refs.update(_REF_TOKEN_RE.findall(out_type))
        return refs

    changed = True
    while changed:
        changed = False
        for nm in reachable:
            if _collect(_node_ref_names(nodes_by_name[nm])):
                changed = True
        for nm in needed_types:
            td = types_by_name[nm]
            if _collect(set(_REF_TOKEN_RE.findall(td.base)) | set(_REF_TOKEN_RE.findall(" ".join(td.rules)))):
                changed = True
        for nm in needed_externs:
            e = externs_by_name[nm]
            if _collect({e.cap} | _type_refs_of(e.inputs, e.out_type)):
                changed = True
        for nm in needed_infers:
            inf = infers_by_name[nm]
            if _collect(_type_refs_of(inf.inputs, inf.out_type)):
                changed = True
        for nm in needed_holes:
            h = holes_by_name[nm]
            if _collect(set(h.caps) | _type_refs_of(h.inputs, h.out_type)):
                changed = True

    return ProgramAST(
        version=prog.version,
        profile=prog.profile,
        types=[copy.deepcopy(t) for t in prog.types if t.name in needed_types],
        caps=[copy.deepcopy(c) for c in prog.caps if c.name in needed_caps],
        externs=[copy.deepcopy(e) for e in prog.externs if e.name in needed_externs],
        nodes=[copy.deepcopy(n) for n in prog.nodes if n.name in reachable],
        infers=[copy.deepcopy(i) for i in prog.infers if i.name in needed_infers],
        holes=[copy.deepcopy(h) for h in prog.holes if h.name in needed_holes],
        fills=[copy.deepcopy(f) for f in prog.fills if f.hole_name in needed_holes],
        equivs=[copy.deepcopy(e) for e in prog.equivs if e.node_a in reachable and e.node_b in reachable],
    )


class AxiomMerkleRegistry:
    """Local Content-Addressed Merkle Package Registry."""

    def __init__(self, root_dir: Optional[str] = None, policy=None, trust_store=None):
        self.policy = policy  # operator policy (Phase 20 r3)
        self.root_dir = os.path.abspath(
            root_dir or os.environ.get("AXIOM_REGISTRY_DIR") or os.path.join(os.getcwd(), ".axiom_registry")
        )
        self.pkg_dir = os.path.join(self.root_dir, "packages")
        self.cap_dir = os.path.join(self.root_dir, "capsules")
        self.index_path = os.path.join(self.root_dir, "index.json")
        os.makedirs(self.pkg_dir, exist_ok=True)
        os.makedirs(self.cap_dir, exist_ok=True)
        if not os.path.exists(self.index_path):
            self._write_index({"packages": {}, "capsules": {}})
        # Phase 21 trust store: explicit object wins; otherwise auto-load
        # operator files from the registry root when present. With no
        # trust store configured the registry runs in local-operator mode
        # (unsigned packages accepted, same trust channel as F20 policy).
        roots_path = os.path.join(self.root_dir, "trust_roots.json")
        revocations_path = os.path.join(self.root_dir, "revocations.json")
        self._trust_configured = trust_store is not None or os.path.exists(roots_path) or os.path.exists(revocations_path)
        if trust_store is not None:
            self._trust_store = trust_store
        else:
            self._trust_store = load_trust_store(
                roots_path if os.path.exists(roots_path) else None,
                revocations_path if os.path.exists(revocations_path) else None,
            )

    def _read_index(self) -> Dict:
        with open(self.index_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write_index(self, data: Dict) -> None:
        tmp = f"{self.index_path}.tmp.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        os.replace(tmp, self.index_path)

    def publish(self, src_or_prog, policy=None, signing_key=None, signer_did: str = "", journal=None) -> Tuple[PublishedPackageMeta, List[PublishedCapsuleMeta]]:
        raw_prog = parse_l1(src_or_prog) if isinstance(src_or_prog, str) else copy.deepcopy(src_or_prog)
        prog = self.link_program(raw_prog) if raw_prog.imports else raw_prog

        st_errs = analyze_program_static(prog, policy=policy if policy is not None else self.policy)
        if st_errs:
            raise RegistryVerificationError("Static verification failed on publish:\n" + "\n".join(st_errs))

        smt_res = verify_program_smt(prog)
        engines_by_node: Dict[str, str] = {}
        res_by_node = {}
        for sr in smt_res:
            if not is_accepted_verdict(sr.status):
                raise RegistryVerificationError(sr.delta_report or f"SMT proof failed for {sr.node_name}")
            engines_by_node[sr.node_name] = sr.engine
            res_by_node[sr.node_name] = sr

        pkg_l0 = encode_l0_v3_binary(prog)
        pkg_sha = hashlib.sha256(pkg_l0).hexdigest()
        pkg_id = compute_package_id(pkg_l0)

        # Phase 21 signed packages over the SHA-256 digest of the L0v3 blob.
        pkg_sig, pkg_signer = "", ""
        if signing_key is not None:
            if not signer_did:
                raise RegistryVerificationError("signing_key requires signer_did (trust-root identity)")
            import base64 as _b64
            pkg_sig = _b64.b64encode(signing_key.sign(bytes.fromhex(pkg_sha))).decode("ascii")
            pkg_signer = signer_did
        if self._trust_configured:
            if not pkg_sig:
                raise RegistryVerificationError(
                    "registry trust store configured: unsigned publish rejected (fail-closed)"
                )
            try:
                verify_package_signature(
                    self._trust_store, signer_did=pkg_signer, package_id=pkg_id,
                    message=bytes.fromhex(pkg_sha), signature_b64=pkg_sig,
                )
            except TrustStoreError as exc:
                raise RegistryVerificationError(f"package signature rejected by trust store: {exc}") from exc

        pkg_file = os.path.join(self.pkg_dir, f"{pkg_id[1:]}.l0")
        if not os.path.exists(pkg_file):
            with open(pkg_file, "wb") as wf:
                wf.write(pkg_l0)

        # Phase 30: optional signed provenance journal sidecar. It is
        # stored next to the package and never feeds the L0 bytes or
        # the #h3 identities (Merkle orthogonality invariant).
        if journal is not None:
            from .journal import verify_journal, write_journal_file
            if self._trust_configured and not verify_journal(journal, trust_store=self._trust_store):
                raise RegistryVerificationError(
                    "journal signature rejected by trust store (fail-closed)")
            write_journal_file(os.path.join(self.pkg_dir, f"{pkg_id[1:]}.axjournal.json"), journal)

        idx = self._read_index()
        cap_metas: List[PublishedCapsuleMeta] = []
        cap_hashes: List[str] = []

        prog_hashes = compute_program_hashes_v3(prog)
        for node in prog.nodes:
            h = prog_hashes[node.name]
            cap_hashes.append(h)
            sub_prog = _transitive_closure(prog, node.name)
            cap_l0 = encode_l0_v3_binary(sub_prog)
            cap_sha = hashlib.sha256(cap_l0).hexdigest()
            cap_file = os.path.join(self.cap_dir, f"{h[1:]}.l0")
            if not os.path.exists(cap_file):
                with open(cap_file, "wb") as wf:
                    wf.write(cap_l0)

            in_types = [t for _, t in node.inputs if "@cap" not in t]
            meta = PublishedCapsuleMeta(
                merkle_hash=h,
                canonical_name=node.name,
                profile=prog.profile,
                in_types=in_types,
                out_type=node.out_type,
                caps=list(node.caps),
                proof_tier=node.proof_tier,
                smt_engine=engines_by_node.get(node.name, DeclaredTier.SMT_PROVED),
                l0_sha256=cap_sha,
                package_id=pkg_id,
                assurance_kind=assurance_kind_for_result(res_by_node[node.name]) if node.name in res_by_node else "",
                properties_checked=getattr(res_by_node.get(node.name), "properties_checked", 0),
                properties_instrumented=getattr(res_by_node.get(node.name), "properties_instrumented", 0),
            )
            cap_metas.append(meta)
            idx["capsules"][h] = asdict(meta)

        # Phase 26 (D): qualified publish status. Legacy consumers keep
        # reading the package-level "PUBLISHED" act; publish_status is the
        # tier-qualified primary signal for new consumers. No run is
        # observed at publish time, so runtime capsules are GUARDED.
        _kinds = {c.assurance_kind for c in cap_metas if c.assurance_kind}
        if _kinds == {AssuranceKind.FORMAL}:
            _evs = []
            for c in cap_metas:
                if c.assurance_kind != AssuranceKind.FORMAL:
                    continue
                _res = res_by_node.get(c.canonical_name)
                _subject = getattr(_res, "node_hash", None)
                if not _subject:
                    raise RegistryVerificationError(
                        f"formal result missing node hash for {c.canonical_name}")
                _evs.append(require_smt_evidence(
                    getattr(_res, "evidence", None), expected_kind="node",
                    expected_subject=_subject))
            _pub_status, _pub_kind = _derived_formal_status(
                VerdictStatus.PUBLISHED_SMT_PROVED, _evs[0], expected_kind="node",
                expected_subject=_evs[0].subject_digest), AssuranceKind.FORMAL
        elif _kinds == {AssuranceKind.BOUNDED_SAMPLING}:
            _pub_status, _pub_kind = VerdictStatus.PUBLISHED_FUZZ_BOUNDED, AssuranceKind.BOUNDED_SAMPLING
        elif _kinds == {AssuranceKind.RUNTIME_CHECK}:
            _pub_status, _pub_kind = VerdictStatus.PUBLISHED_RUNTIME_GUARDED, AssuranceKind.RUNTIME_CHECK
        else:
            _pub_status, _pub_kind = VerdictStatus.PUBLISHED_MIXED_TIERS, AssuranceKind.MIXED
        pkg_meta = PublishedPackageMeta(
            package_id=pkg_id,
            profile=prog.profile,
            l0_sha256=pkg_sha,
            l0_size_bytes=len(pkg_l0),
            capsule_hashes=cap_hashes,
            signer_did=pkg_signer,
            signature=pkg_sig,
            publish_status=_pub_status,
            assurance_kind=_pub_kind,
        )
        idx["packages"][pkg_id] = asdict(pkg_meta)
        self._write_index(idx)
        return pkg_meta, cap_metas

    def fetch_capsule_l0_bytes(self, merkle_hash: str) -> bytes:
        if merkle_hash.startswith("#h_") and not merkle_hash.startswith("#h3_"):
            raise RegistryError(
                f"legacy capsule hash '{merkle_hash}' rejected in Phase 21 (AX-MERKLE-SEC); use '#h3_<32hex>'"
            )
        if not merkle_hash.startswith("#h3_"):
            raise RegistryError(f"Invalid capsule Merkle hash '{merkle_hash}'")
        cap_file = os.path.join(self.cap_dir, f"{merkle_hash[1:]}.l0")
        if not os.path.exists(cap_file):
            raise RegistryNotFoundError(f"Capsule '{merkle_hash}' not found in Merkle Registry")
        with open(cap_file, "rb") as rf:
            blob = rf.read()
        try:
            sub_prog = decode_l0_binary(blob)
        except ValueError as exc:
            raise RegistryIntegrityError(f"L0 binary corruption for '{merkle_hash}': {exc}")
        # The capsule blob is the transitive closure (Phase 21, P0-16):
        # exactly one node in it must program-hash to the requested identity.
        matches = [nm for nm, h in compute_program_hashes_v3(sub_prog).items() if h == merkle_hash]
        if len(matches) != 1:
            raise RegistryIntegrityError(
                f"Merkle hash mismatch: requested {merkle_hash}, closure roots matched {matches}"
            )
        return blob

    def fetch_capsule(self, merkle_hash: str) -> ProgramAST:
        return decode_l0_binary(self.fetch_capsule_l0_bytes(merkle_hash))

    def fetch_package_l0_bytes(self, package_id: str) -> bytes:
        if package_id.startswith("#pkg_") and not package_id.startswith("#pkg3_"):
            raise RegistryError(
                f"legacy package ID '{package_id}' rejected in Phase 21 (AX-MERKLE-SEC); use '#pkg3_<32hex>'"
            )
        if not package_id.startswith("#pkg3_"):
            raise RegistryError(f"Invalid package ID '{package_id}'")
        pkg_file = os.path.join(self.pkg_dir, f"{package_id[1:]}.l0")
        if not os.path.exists(pkg_file):
            raise RegistryNotFoundError(f"Package '{package_id}' not found in Merkle Registry")
        with open(pkg_file, "rb") as rf:
            blob = rf.read()
        actual_pkg_id = compute_package_id(blob)
        if actual_pkg_id != package_id:
            raise RegistryIntegrityError(
                f"Package SHA-256 mismatch: requested {package_id}, blob hashed to {actual_pkg_id}"
            )
        try:
            decode_l0_binary(blob)
        except ValueError as exc:
            raise RegistryIntegrityError(f"Package L0 binary corruption for '{package_id}': {exc}")
        if self._trust_configured:
            meta = self._read_index().get("packages", {}).get(package_id) or {}
            if not meta.get("signature") or not meta.get("signer_did"):
                raise RegistryIntegrityError(
                    f"Package '{package_id}' carries no trusted signature (fail-closed)"
                )
            try:
                verify_package_signature(
                    self._trust_store, signer_did=meta["signer_did"], package_id=package_id,
                    message=hashlib.sha256(blob).digest(), signature_b64=meta["signature"],
                )
            except TrustStoreError as exc:
                raise RegistryIntegrityError(f"Package signature rejected by trust store: {exc}") from exc
        return blob

    def fetch_package(self, package_id: str) -> ProgramAST:
        return decode_l0_binary(self.fetch_package_l0_bytes(package_id))

    def ingest_verified_l0_bytes(self, l0_blob: bytes, signing_key=None, signer_did: str = "") -> Tuple[PublishedPackageMeta, List[PublishedCapsuleMeta]]:
        try:
            prog = decode_l0_binary(l0_blob)
        except ValueError as exc:
            raise RegistryIntegrityError(f"Rejected corrupted L0 blob: {exc}")
        return self.publish(prog, signing_key=signing_key, signer_did=signer_did)

    def list_capsules(self) -> List[Dict]:
        idx = self._read_index()
        return [idx["capsules"][k] for k in sorted(idx["capsules"].keys())]

    def list_packages(self) -> List[Dict]:
        idx = self._read_index()
        return [idx["packages"][k] for k in sorted(idx["packages"].keys())]

    def verify_all(self) -> Tuple[int, int]:
        idx = self._read_index()
        p_cnt, c_cnt = 0, 0
        for pid in sorted(idx["packages"].keys()):
            self.fetch_package_l0_bytes(pid)
            p_cnt += 1
        for cid in sorted(idx["capsules"].keys()):
            self.fetch_capsule_l0_bytes(cid)
            c_cnt += 1
        return p_cnt, c_cnt

    def _scoped_merge(self, closure: ProgramAST, prog: ProgramAST) -> Dict[str, str]:
        """Merge a fetched closure into `prog` (Phase 21, P0-16).

        Every imported node is renamed `#nome__h3_<12hex>` from its
        transitive program hash, and all references inside the closure
        are rewritten to the scoped names — a consumer decl with the
        same original name can never hijack imported behavior. Caps,
        types, externs, infers and holes keep their names unless the
        consumer already has a *different* decl under that name, in
        which case they are scoped by their definition hash too.
        Returns the full rename map (original -> scoped).
        """
        hashes = compute_program_hashes_v3(closure)
        rename: Dict[str, str] = {n.name: f"{n.name}__h3_{hashes[n.name][4:16]}" for n in closure.nodes}

        def _scoped(name: str, sig) -> str:
            return f"{name}__h3_{hashlib.sha256(repr(sig).encode('utf-8')).hexdigest()[:12]}"

        def _cap_sig(c):
            return (tuple(sorted(c.allow)), tuple(sorted(c.deny)))

        def _type_sig(t):
            return (t.base, tuple(t.rules))

        def _ext_sig(e):
            return (e.cap, e.op, e.abi, e.symbol, tuple(e.inputs), e.out_type, tuple(sorted(e.budget.items())))

        def _inf_sig(i):
            return (tuple(i.inputs), i.out_type, i.min_conf, i.model_selector, i.prompt, i.verify, i.fallback, tuple(sorted(i.budget.items())))

        def _hole_sig(h):
            return (tuple(h.inputs), h.out_type, tuple(h.caps), tuple(sorted(h.budget.items())),
                    h.domain, h.proof_tier, tuple(h.spec.pre), tuple(h.spec.post), tuple(h.spec.inv), tuple(h.spec.decreases))

        caps_map = {c.name: c for c in prog.caps}
        types_map = {t.name: t for t in prog.types}
        externs_map = {e.name: e for e in prog.externs}
        infers_map = {i.name: i for i in prog.infers}
        holes_map = {h.name: h for h in prog.holes}
        nodes_map = {n.name: n for n in prog.nodes}

        for decl, kind_map, sig_fn in (
            [(c, caps_map, _cap_sig) for c in closure.caps]
            + [(t, types_map, _type_sig) for t in closure.types]
            + [(e, externs_map, _ext_sig) for e in closure.externs]
            + [(i, infers_map, _inf_sig) for i in closure.infers]
            + [(h, holes_map, _hole_sig) for h in closure.holes]
        ):
            existing = kind_map.get(decl.name)
            if existing is not None and sig_fn(existing) != sig_fn(decl):
                rename[decl.name] = _scoped(decl.name, sig_fn(decl))

        for t in closure.types:
            new_name = rename.get(t.name, t.name)
            if new_name in types_map:
                continue
            nt = copy.deepcopy(t)
            nt.name = new_name
            nt.base = _rewrite_ref_names(nt.base, rename)
            nt.rules = [_rewrite_ref_names(r, rename) for r in nt.rules]
            prog.types.append(nt)
            types_map[new_name] = nt
        for c in closure.caps:
            new_name = rename.get(c.name, c.name)
            if new_name in caps_map:
                continue
            nc = copy.deepcopy(c)
            nc.name = new_name
            prog.caps.append(nc)
            caps_map[new_name] = nc
        for e in closure.externs:
            new_name = rename.get(e.name, e.name)
            if new_name in externs_map:
                continue
            ne = copy.deepcopy(e)
            ne.name = new_name
            ne.cap = rename.get(ne.cap, ne.cap)
            ne.inputs = [(k, _rewrite_ref_names(v, rename)) for k, v in ne.inputs]
            ne.out_type = _rewrite_ref_names(ne.out_type, rename)
            prog.externs.append(ne)
            externs_map[new_name] = ne
        for i in closure.infers:
            new_name = rename.get(i.name, i.name)
            if new_name in infers_map:
                continue
            ni = copy.deepcopy(i)
            ni.name = new_name
            ni.inputs = [(k, _rewrite_ref_names(v, rename)) for k, v in ni.inputs]
            ni.out_type = _rewrite_ref_names(ni.out_type, rename)
            prog.infers.append(ni)
            infers_map[new_name] = ni
        for h in closure.holes:
            new_name = rename.get(h.name, h.name)
            if new_name in holes_map:
                continue
            nh = copy.deepcopy(h)
            nh.name = new_name
            nh.caps = [rename.get(c, c) for c in nh.caps]
            nh.inputs = [(k, _rewrite_ref_names(v, rename)) for k, v in nh.inputs]
            nh.out_type = _rewrite_ref_names(nh.out_type, rename)
            prog.holes.append(nh)
            holes_map[new_name] = nh
        for f in closure.fills:
            nf = copy.deepcopy(f)
            nf.hole_name = rename.get(nf.hole_name, nf.hole_name)
            for ins in nf.body:
                ins.args = _rewrite_ref_names(ins.args, rename)
            nf.ret_expr = _rewrite_ref_names(nf.ret_expr, rename)
            prog.fills.append(nf)
        for n in closure.nodes:
            new_name = rename[n.name]
            if new_name in nodes_map:
                continue
            nn = copy.deepcopy(n)
            nn.name = new_name
            nn.caps = [rename.get(c, c) for c in nn.caps]
            nn.inputs = [(k, _rewrite_ref_names(v, rename)) for k, v in nn.inputs]
            nn.out_type = _rewrite_ref_names(nn.out_type, rename)
            for ins in nn.body:
                ins.args = _rewrite_ref_names(ins.args, rename)
            nn.ret_expr = _rewrite_ref_names(nn.ret_expr, rename)
            nn.spec.pre = [_rewrite_ref_names(x, rename) for x in nn.spec.pre]
            nn.spec.post = [_rewrite_ref_names(x, rename) for x in nn.spec.post]
            nn.spec.inv = [_rewrite_ref_names(x, rename) for x in nn.spec.inv]
            nn.spec.decreases = [_rewrite_ref_names(x, rename) for x in nn.spec.decreases]
            prog.nodes.append(nn)
            nodes_map[new_name] = nn
        for eq in closure.equivs:
            na, nb = rename.get(eq.node_a, eq.node_a), rename.get(eq.node_b, eq.node_b)
            if na in nodes_map and nb in nodes_map:
                prog.equivs.append(type(eq)(node_a=na, node_b=nb))
        return rename

    def link_program(self, src_or_prog) -> ProgramAST:
        prog = parse_l1(src_or_prog) if isinstance(src_or_prog, str) else copy.deepcopy(src_or_prog)
        if not prog.imports:
            return prog

        consumer_nodes = list(prog.nodes)
        consumer_defined = {n.name for n in prog.nodes}

        def _rewrite_consumer(ref_name: str, scoped: str) -> None:
            if ref_name == scoped:
                return
            for cn in consumer_nodes:
                for ins in cn.body:
                    ins.args = _rewrite_ref_names(ins.args, {ref_name: scoped})
                cn.ret_expr = _rewrite_ref_names(cn.ret_expr, {ref_name: scoped})

        for imp in prog.imports:
            if imp.merkle_ref.startswith("#h3_"):
                closure = self.fetch_capsule(imp.merkle_ref)
                hashes = compute_program_hashes_v3(closure)
                roots = [nm for nm, h in hashes.items() if h == imp.merkle_ref]
                if len(roots) != 1:
                    raise RegistryIntegrityError(f"@import capsule '{imp.merkle_ref}' roots matched {roots}")
                root_name = roots[0]
                rename = self._scoped_merge(closure, prog)
                scoped_root = rename[root_name]
                if imp.alias:
                    _rewrite_consumer(imp.alias, scoped_root)
                elif root_name not in consumer_defined:
                    _rewrite_consumer(root_name, scoped_root)
                else:
                    consumer_node = next(n for n in consumer_nodes if n.name == root_name)
                    closure_root = next(n for n in closure.nodes if n.name == root_name)
                    if compute_node_merkle_hash(consumer_node) != compute_node_merkle_hash(closure_root):
                        raise RegistryError(
                            f"@import collision on '{root_name}': consumer node differs from imported capsule (use AS #alias)"
                        )
            elif imp.merkle_ref.startswith("#pkg3_"):
                pkg_prog = self.fetch_package(imp.merkle_ref)
                pkg_node_names = {n.name for n in pkg_prog.nodes}
                rename = self._scoped_merge(pkg_prog, prog)
                for orig_name in sorted(pkg_node_names):
                    if orig_name not in consumer_defined:
                        _rewrite_consumer(orig_name, rename[orig_name])
            elif imp.merkle_ref.startswith(("#h_", "#pkg_")):
                raise RegistryError(
                    f"legacy @import ref '{imp.merkle_ref}' rejected in Phase 21 (AX-MERKLE-SEC); use #h3_/#pkg3_"
                )
            else:
                raise RegistryError(f"unsupported @import ref '{imp.merkle_ref}'")

        prog.imports = []
        return prog


class AxiomRegistryHTTPServer:
    """Zero-dependency HTTP Content-Addressed Merkle Registry Server."""

    def __init__(self, registry: AxiomMerkleRegistry, host: str = "127.0.0.1", port: int = 0):
        self.registry = registry
        reg = registry

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def _send_json(self, code: int, obj: Dict) -> None:
                raw = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _send_bytes(self, code: int, blob: bytes) -> None:
                self.send_response(code)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(blob)))
                self.end_headers()
                self.wfile.write(blob)

            def do_GET(self):
                try:
                    if self.path == "/v1/index":
                        self._send_json(200, {"packages": reg.list_packages(), "capsules": reg.list_capsules()})
                    elif self.path.startswith("/v1/capsule/"):
                        hid = "#" + self.path.split("/v1/capsule/", 1)[1].lstrip("#")
                        self._send_bytes(200, reg.fetch_capsule_l0_bytes(hid))
                    elif self.path.startswith("/v1/package/"):
                        pid = "#" + self.path.split("/v1/package/", 1)[1].lstrip("#")
                        self._send_bytes(200, reg.fetch_package_l0_bytes(pid))
                    else:
                        self._send_json(404, {"error": "not_found"})
                except RegistryNotFoundError as exc:
                    self._send_json(404, {"error": str(exc)})
                except RegistryError as exc:
                    self._send_json(400, {"error": str(exc)})

            def do_POST(self):
                if self.path != "/v1/publish":
                    self._send_json(404, {"error": "not_found"})
                    return
                cl = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(cl)
                try:
                    pmeta, cmetas = reg.ingest_verified_l0_bytes(body)
                    self._send_json(200, {
                        "status": VerdictStatus.PUBLISHED,
                        "package": asdict(pmeta),
                        "capsules": [asdict(c) for c in cmetas],
                    })
                except RegistryError as exc:
                    self._send_json(422, {"status": VerdictStatus.REJECTED, "error": str(exc)})

        self._httpd = ThreadingHTTPServer((host, port), _Handler)
        self._thread: Optional[threading.Thread] = None

    @property
    def base_url(self) -> str:
        h, p = self._httpd.server_address[:2]
        return f"http://{h}:{p}"

    def start(self) -> str:
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.base_url

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread:
            self._thread.join(timeout=2.0)


class AxiomRemoteRegistryClient:
    """HTTP Client that syncs verified L0 capsules/packages with a remote Merkle Registry."""

    def __init__(self, base_url: str, local_cache: Optional[AxiomMerkleRegistry] = None):
        self.base_url = base_url.rstrip("/")
        self.local_cache = local_cache

    def publish_source(self, src_or_prog) -> Dict:
        prog = parse_l1(src_or_prog) if isinstance(src_or_prog, str) else src_or_prog
        blob = encode_l0_v3_binary(prog)
        req = urllib.request.Request(
            f"{self.base_url}/v1/publish",
            data=blob,
            headers={"Content-Type": "application/octet-stream"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RegistryVerificationError(f"Remote publish rejected ({exc.code}): {err_body}")

    def pull_capsule(self, merkle_hash: str) -> ProgramAST:
        clean = merkle_hash.lstrip("#")
        with urllib.request.urlopen(f"{self.base_url}/v1/capsule/{clean}", timeout=5.0) as resp:
            blob = resp.read()
        try:
            prog = decode_l0_binary(blob)
        except ValueError as exc:
            raise RegistryIntegrityError(f"Remote registry served corrupted L0 for {merkle_hash}: {exc}")
        if merkle_hash not in compute_program_hashes_v3(prog).values():
            raise RegistryIntegrityError(f"Remote registry hash spoofing detected for {merkle_hash}!")
        if self.local_cache is not None:
            self.local_cache.ingest_verified_l0_bytes(blob)
        return prog
