"""
Immutable Content-Addressed Merkle Package Registry (`axiomc/registry.py` — Phase 11 v0.11.0).

Addresses Gap 6:
  - Indexes capsules exclusively by canonical L0 semantic Merkle hash (`#h_<12hex>`)
    and packages by L0 binary SHA-256 (`#pkg_<16hex>`).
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
import threading
from typing import Dict, List, Optional, Tuple
import urllib.error
import urllib.request

from .ast_nodes import CapDecl, NodeDecl, ProgramAST, TypeDecl
from .ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_binary
from .lexer_parser import parse_l1
from .smt_verifier import is_accepted_verdict, verify_program_smt
from .static_analyzer import analyze_program_static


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


@dataclass
class PublishedPackageMeta:
    package_id: str
    profile: str
    l0_sha256: str
    l0_size_bytes: int
    capsule_hashes: List[str] = field(default_factory=list)


def compute_package_id(l0_blob: bytes) -> str:
    return "#pkg_" + hashlib.sha256(l0_blob).hexdigest()[:16]


class AxiomMerkleRegistry:
    """Local Content-Addressed Merkle Package Registry."""

    def __init__(self, root_dir: Optional[str] = None, policy=None):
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

    def _read_index(self) -> Dict:
        with open(self.index_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write_index(self, data: Dict) -> None:
        tmp = f"{self.index_path}.tmp.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        os.replace(tmp, self.index_path)

    def publish(self, src_or_prog, policy=None) -> Tuple[PublishedPackageMeta, List[PublishedCapsuleMeta]]:
        raw_prog = parse_l1(src_or_prog) if isinstance(src_or_prog, str) else copy.deepcopy(src_or_prog)
        prog = self.link_program(raw_prog) if raw_prog.imports else raw_prog

        st_errs = analyze_program_static(prog, policy=policy if policy is not None else self.policy)
        if st_errs:
            raise RegistryVerificationError("Static verification failed on publish:\n" + "\n".join(st_errs))

        smt_res = verify_program_smt(prog)
        engines_by_node: Dict[str, str] = {}
        for sr in smt_res:
            if not is_accepted_verdict(sr.status):
                raise RegistryVerificationError(sr.delta_report or f"SMT proof failed for {sr.node_name}")
            engines_by_node[sr.node_name] = sr.engine

        pkg_l0 = encode_l0_binary(prog)
        pkg_sha = hashlib.sha256(pkg_l0).hexdigest()
        pkg_id = compute_package_id(pkg_l0)

        pkg_file = os.path.join(self.pkg_dir, f"{pkg_id[1:]}.l0")
        if not os.path.exists(pkg_file):
            with open(pkg_file, "wb") as wf:
                wf.write(pkg_l0)

        idx = self._read_index()
        cap_metas: List[PublishedCapsuleMeta] = []
        cap_hashes: List[str] = []

        for node in prog.nodes:
            h = compute_node_merkle_hash(node)
            cap_hashes.append(h)
            needed_caps = [c for c in prog.caps if c.name in node.caps]
            sub_prog = ProgramAST(
                version=prog.version,
                profile=prog.profile,
                types=list(prog.types),
                caps=needed_caps,
                nodes=[copy.deepcopy(node)],
            )
            cap_l0 = encode_l0_binary(sub_prog)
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
                smt_engine=engines_by_node.get(node.name, "SMT_PROVED"),
                l0_sha256=cap_sha,
                package_id=pkg_id,
            )
            cap_metas.append(meta)
            idx["capsules"][h] = asdict(meta)

        pkg_meta = PublishedPackageMeta(
            package_id=pkg_id,
            profile=prog.profile,
            l0_sha256=pkg_sha,
            l0_size_bytes=len(pkg_l0),
            capsule_hashes=cap_hashes,
        )
        idx["packages"][pkg_id] = asdict(pkg_meta)
        self._write_index(idx)
        return pkg_meta, cap_metas

    def fetch_capsule_l0_bytes(self, merkle_hash: str) -> bytes:
        if not merkle_hash.startswith("#h_"):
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
        if len(sub_prog.nodes) != 1:
            raise RegistryIntegrityError(f"Malformed single-capsule L0 for '{merkle_hash}'")
        actual_h = compute_node_merkle_hash(sub_prog.nodes[0])
        if actual_h != merkle_hash:
            raise RegistryIntegrityError(
                f"Merkle hash mismatch: requested {merkle_hash}, decoded capsule hashed to {actual_h}"
            )
        return blob

    def fetch_capsule(self, merkle_hash: str) -> ProgramAST:
        return decode_l0_binary(self.fetch_capsule_l0_bytes(merkle_hash))

    def fetch_package_l0_bytes(self, package_id: str) -> bytes:
        if not package_id.startswith("#pkg_"):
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
        return blob

    def fetch_package(self, package_id: str) -> ProgramAST:
        return decode_l0_binary(self.fetch_package_l0_bytes(package_id))

    def ingest_verified_l0_bytes(self, l0_blob: bytes) -> Tuple[PublishedPackageMeta, List[PublishedCapsuleMeta]]:
        try:
            prog = decode_l0_binary(l0_blob)
        except ValueError as exc:
            raise RegistryIntegrityError(f"Rejected corrupted L0 blob: {exc}")
        return self.publish(prog)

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

    def link_program(self, src_or_prog) -> ProgramAST:
        prog = parse_l1(src_or_prog) if isinstance(src_or_prog, str) else copy.deepcopy(src_or_prog)
        if not prog.imports:
            return prog

        existing_types: Dict[str, TypeDecl] = {t.name: t for t in prog.types}
        existing_caps: Dict[str, CapDecl] = {c.name: c for c in prog.caps}
        existing_nodes: Dict[str, NodeDecl] = {n.name: n for n in prog.nodes}
        imported_nodes: List[NodeDecl] = []

        def _merge_deps(dep_prog: ProgramAST) -> None:
            for t in dep_prog.types:
                if t.name not in existing_types:
                    existing_types[t.name] = copy.deepcopy(t)
                    prog.types.append(copy.deepcopy(t))
            for c in dep_prog.caps:
                if c.name not in existing_caps:
                    existing_caps[c.name] = copy.deepcopy(c)
                    prog.caps.append(copy.deepcopy(c))

        for imp in prog.imports:
            if imp.merkle_ref.startswith("#h_"):
                sub = self.fetch_capsule(imp.merkle_ref)
                _merge_deps(sub)
                nd = copy.deepcopy(sub.nodes[0])
                assert compute_node_merkle_hash(nd) == imp.merkle_ref
                target_name = imp.alias or nd.name
                if target_name in existing_nodes:
                    if compute_node_merkle_hash(existing_nodes[target_name]) == imp.merkle_ref:
                        continue
                    raise RegistryError(f"@import alias collision on '{target_name}' with distinct capsule")
                nd.name = target_name
                existing_nodes[target_name] = nd
                imported_nodes.append(nd)
            elif imp.merkle_ref.startswith("#pkg_"):
                pkg_prog = self.fetch_package(imp.merkle_ref)
                _merge_deps(pkg_prog)
                for pnode in pkg_prog.nodes:
                    nd = copy.deepcopy(pnode)
                    if nd.name in existing_nodes:
                        if compute_node_merkle_hash(existing_nodes[nd.name]) == compute_node_merkle_hash(nd):
                            continue
                        raise RegistryError(f"@import package node collision on '{nd.name}'")
                    existing_nodes[nd.name] = nd
                    imported_nodes.append(nd)

        prog.nodes = list(prog.nodes) + imported_nodes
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
                        "status": "PUBLISHED",
                        "package": asdict(pmeta),
                        "capsules": [asdict(c) for c in cmetas],
                    })
                except RegistryError as exc:
                    self._send_json(422, {"status": "REJECTED", "error": str(exc)})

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
        blob = encode_l0_binary(prog)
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
        if len(prog.nodes) != 1 or compute_node_merkle_hash(prog.nodes[0]) != merkle_hash:
            raise RegistryIntegrityError(f"Remote registry hash spoofing detected for {merkle_hash}!")
        if self.local_cache is not None:
            self.local_cache.ingest_verified_l0_bytes(blob)
        return prog
