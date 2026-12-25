"""Phase 40 (AX-WORKSPACE): multipackage workspace domain.

Local, offline workspace over the existing local registry: exact-version
resolution from declared manifests, linked capsules proved by the real
QF_BV verifier, transactional snapshots with a single active pointer.

Identity rules (closed choices, see docs/workspace.md):
- canonical JSON for every hashed object: sorted keys, compact
  separators, UTF-8, terminal LF;
- a published package's ``artifact_sha256`` is the SHA-256 of the
  registry L0v3 blob bytes and its ``artifact_id`` is the registry
  `#pkg3_…` package id;
- an edited (replace_body) candidate artifact is local-only:
  ``artifact_sha256`` is the SHA-256 of the candidate source bytes and
  ``artifact_id`` is ``local-sha256:<same digest>`` (never published to
  the registry under a conflicting name/version);
- logical symbol identity is ``package@version:export``; proof/cache
  references always also carry artifact and boundary bindings.
"""
from __future__ import annotations

import ast as _ast
import copy
import fcntl
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .oracle_contracts import PROFILE_DENIED_OPS, SOLVER_CONFIG

SCHEMA_PACKAGE = "axiom.package.v1"
SCHEMA_WORKSPACE = "axiom.workspace.v1"
SCHEMA_LOCK = "axiom.workspace.lock.v1"
SCHEMA_SNAPSHOT = "axiom.workspace.snapshot.v1"
SCHEMA_CURRENT = "axiom.workspace.current.v1"
SCHEMA_PROPOSAL = "axiom.workspace.proposal.v1"
SCHEMA_AUTHORIZATION = "axiom.workspace.authorization.v1"
SCHEMA_PLAN = "axiom.workspace.plan.v1"
SCHEMA_RESULT = "axiom.workspace.result.v1"

STATUS_RC = {
    "PUBLISHED": 0, "LOCKED": 0, "BUILT": 0, "GRAPH_READY": 0,
    "CONTEXT_READY": 0, "PREVIEW_ACCEPTED": 0, "APPLIED": 0, "ROLLED_BACK": 0,
    "DEPENDENCY_CYCLE": 1, "VERSION_CONFLICT": 1, "OFFLINE_MISSING": 1,
    "IDENTITY_MISMATCH": 1, "UNRESOLVED_IMPORT": 1, "SCOPE_VIOLATION": 1,
    "CONE_MISMATCH": 1, "CALL_PRE_UNPROVED": 1, "PRE_NARROWED": 1,
    "POST_WEAKENED": 1, "EFFECTS_WIDENED": 1, "ABI_INCOMPATIBLE": 1,
    "ERROR_CONTRACT_CHANGED": 1, "BUDGET_CHANGED": 1, "CASE_MISMATCH": 1,
    "INVALID_REQUEST": 2, "UNSUPPORTED": 2,
    "POLICY_MISMATCH": 3, "REVISION_MISMATCH": 3,
    "INCONCLUSIVE": 4, "INFRA_ERROR": 4,
}

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class WorkspaceError(Exception):
    def __init__(self, status: str, code: str, cause: str = "",
                 symbol: Optional[str] = None, edge: Optional[dict] = None,
                 witness: Any = None, hint: Optional[str] = None):
        super().__init__(cause or code)
        self.status = status
        self.code = code
        self.cause = cause or code
        self.symbol = symbol
        self.edge = edge
        self.witness = witness
        self.hint = hint


def canonical_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False) + "\n").encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def obj_sha256(obj: Any) -> str:
    return sha256_hex(canonical_bytes(obj))


def _dup_check(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise WorkspaceError("INVALID_REQUEST", "DUPLICATE_KEY",
                                 f"duplicate JSON key: {k}")
        out[k] = v
    return out


def strict_loads(data: bytes) -> Any:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WorkspaceError("INVALID_REQUEST", "INVALID_UTF8", str(exc))
    try:
        return json.loads(text, object_pairs_hook=_dup_check)
    except WorkspaceError:
        raise
    except json.JSONDecodeError as exc:
        raise WorkspaceError("INVALID_REQUEST", "INVALID_JSON", str(exc))


def _closed(obj: Any, allowed: set, required: set, what: str) -> dict:
    if not isinstance(obj, dict):
        raise WorkspaceError("INVALID_REQUEST", "INVALID_REQUEST",
                             f"{what} must be a JSON object")
    keys = set(obj)
    if not required.issubset(keys) or not keys.issubset(allowed):
        raise WorkspaceError("INVALID_REQUEST", "CLOSED_SCHEMA",
                             f"{what} keys {sorted(keys)} outside closed schema")
    return obj


def _diag(err: WorkspaceError) -> dict:
    return {"code": err.code, "cause": err.cause, "symbol": err.symbol,
            "edge": err.edge, "witness": err.witness, "hint": err.hint}


def make_result(operation: str, status: str, subject=None, diagnostic=None,
                receipt=None, result=None) -> dict:
    return {"schema": SCHEMA_RESULT, "operation": operation, "status": status,
            "diagnostic": diagnostic or {"code": "OK", "cause": None, "symbol": None,
                                         "edge": None, "witness": None, "hint": None},
            "subject": subject, "receipt": receipt,
            "result": result if result is not None else {}}


def _fail(operation: str, err: WorkspaceError, subject=None) -> Tuple[dict, int]:
    return make_result(operation, err.status, subject=subject,
                       diagnostic=_diag(err)), STATUS_RC[err.status]


def _load_policy(path: str):
    from .policy import PolicyError, load_policy_file
    p = Path(path)
    if not p.is_file():
        raise WorkspaceError("INVALID_REQUEST", "POLICY_NOT_FOUND", f"policy not found: {path}")
    raw = p.read_bytes()
    try:
        obj = load_policy_file(str(p), allow_unsigned_policy=True)
    except PolicyError as exc:
        raise WorkspaceError("INVALID_REQUEST", "POLICY_INVALID", str(exc))
    return obj, sha256_hex(raw)


def _version_ok(v: Any) -> bool:
    if not isinstance(v, str):
        return False
    parts = v.split(".")
    if len(parts) != 3:
        return False
    for part in parts:
        if not part.isdigit() or str(int(part)) != part:
            return False
    return True


def logical_symbol(package: str, version: str, export: str) -> str:
    return f"{package}@{version}:{export}"


def parse_logical_symbol(text: Any) -> Tuple[str, str, str]:
    if not isinstance(text, str):
        raise WorkspaceError("INVALID_REQUEST", "INVALID_SYMBOL", "symbol must be text")
    m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_-]*)@(\d+\.\d+\.\d+):([A-Za-z_][A-Za-z0-9_]*)", text)
    if not m:
        raise WorkspaceError("INVALID_REQUEST", "INVALID_SYMBOL", f"bad logical symbol: {text!r}")
    return m.group(1), m.group(2), m.group(3)


class _Root:
    def __init__(self, root: str):
        self.root = Path(root)
        self.artifacts = self.root / "artifacts"
        self.locks = self.root / "locks"
        self.snapshots = self.root / "snapshots"
        self.current_path = self.root / "current.json"
        self.writer_lock = self.root / "writer.lock"

    def ensure(self):
        for d in (self.artifacts, self.locks, self.snapshots):
            d.mkdir(parents=True, exist_ok=True)

    def read_current(self):
        if not self.current_path.is_file():
            return None
        cur = strict_loads(self.current_path.read_bytes())
        _closed(cur, {"schema", "generation", "snapshot_sha256",
                      "previous_snapshot_sha256"},
                {"schema", "generation", "snapshot_sha256",
                 "previous_snapshot_sha256"}, "current")
        if cur["schema"] != SCHEMA_CURRENT or not isinstance(cur["generation"], int) \
                or cur["generation"] < 1:
            raise WorkspaceError("INVALID_REQUEST", "INVALID_CURRENT", "bad current pointer")
        return cur

    def token(self):
        cur = self.read_current()
        return "none" if cur is None else f"{cur['generation']}:{cur['snapshot_sha256']}"


def _fsync_dir(path: Path):
    try:
        fd = os.open(str(path), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def _write_bytes_sync(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def _rewrite_refs(text: str, rename: Dict[str, str]) -> str:
    if not rename or not text:
        return text
    out = text
    for orig in sorted(rename, key=len, reverse=True):
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(orig)}(?![A-Za-z0-9_])", rename[orig], out)
    return out


def _scoped_name(package: str, version: str, node_name: str) -> str:
    raw = f"{package}__{version.replace('.', '_')}__{node_name.lstrip('#')}"
    return "#" + re.sub(r"[^A-Za-z0-9_]", "_", raw)


def _parse(text: str):
    from .lexer_parser import SyntaxErrorAxiom, parse_l1
    try:
        return parse_l1(text)
    except SyntaxErrorAxiom as exc:
        raise WorkspaceError("INVALID_REQUEST", "PARSE_ERROR", str(exc))


def _profile_check(prog, manifest_imports: Dict[str, dict], symbol: Optional[str]):
    """Workspace pilot profile over one parsed package module."""
    def bad(code, cause):
        return WorkspaceError("UNSUPPORTED", code, cause, symbol=symbol)
    if getattr(prog, "profile", None) != "@core":
        raise bad("PROFILE_NOT_CORE", "package module must be @core")
    for field in ("imports", "types", "externs", "caps", "holes", "fills", "equivs", "infers"):
        if getattr(prog, field, None):
            raise bad("PROFILE_UNSUPPORTED", f"module field present: {field}")
    nodes = list(getattr(prog, "nodes", []) or [])
    if len(nodes) != 1:
        raise bad("NOT_SINGLE_NODE", "package must contain exactly one @node")
    node = nodes[0]
    if list(getattr(node, "caps", []) or []):
        raise WorkspaceError("EFFECTS_WIDENED", "EFFECTS_WIDENED",
                             "node CAPS must be [] in the pilot profile", symbol=symbol)
    for _n, t in (getattr(node, "inputs", []) or []):
        if t != "Int64":
            raise bad("NON_INT64_INPUT", f"input type {t} outside pilot profile")
    if getattr(node, "out_type", None) != "Int64":
        raise bad("NON_INT64_OUTPUT", "output must be Int64")
    allowed_calls = {node.name} | {f"#{a}" for a in manifest_imports}
    for ins in (getattr(node, "body", []) or []):
        if ins.op in PROFILE_DENIED_OPS:
            raise WorkspaceError("EFFECTS_WIDENED", "EFFECTS_WIDENED",
                                 f"op {ins.op} outside pilot profile", symbol=symbol)
        if ins.op == "CALL":
            callee = (ins.args or "").strip().split(None, 1)[0] if (ins.args or "").strip() else ""
            if callee not in allowed_calls:
                raise WorkspaceError("UNRESOLVED_IMPORT", "UNRESOLVED_IMPORT",
                                     f"CALL target {callee} is not a declared import",
                                     symbol=symbol, edge={"alias": callee.lstrip("#")})
    return node


def _validate_package_manifest(obj: Any) -> dict:
    m = _closed(obj, {"schema", "name", "version", "sources", "exports", "imports"},
                {"schema", "name", "version", "sources", "exports", "imports"},
                "package manifest")
    if m["schema"] != SCHEMA_PACKAGE:
        raise WorkspaceError("INVALID_REQUEST", "BAD_SCHEMA", "schema must be axiom.package.v1")
    if not isinstance(m["name"], str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", m["name"]):
        raise WorkspaceError("INVALID_REQUEST", "BAD_NAME", f"bad package name {m['name']!r}")
    if not _version_ok(m["version"]):
        raise WorkspaceError("INVALID_REQUEST", "BAD_VERSION", f"bad version {m['version']!r}")
    if not isinstance(m["sources"], list) or not m["sources"] or \
            not all(isinstance(s, str) and s for s in m["sources"]):
        raise WorkspaceError("INVALID_REQUEST", "BAD_SOURCES", "sources must be a non-empty list of paths")
    if len(set(m["sources"])) != len(m["sources"]):
        raise WorkspaceError("INVALID_REQUEST", "DUPLICATE_SOURCE", "duplicate source path")
    if not isinstance(m["exports"], dict) or not m["exports"]:
        raise WorkspaceError("INVALID_REQUEST", "BAD_EXPORTS", "exports must be a non-empty object")
    for pub, local in m["exports"].items():
        if pub.startswith("#"):
            pub = pub[1:]
        if not _NAME_RE.match(pub) or not isinstance(local, str) or not local:
            raise WorkspaceError("INVALID_REQUEST", "BAD_EXPORT", f"bad export {pub!r}")
    if not isinstance(m["imports"], dict):
        raise WorkspaceError("INVALID_REQUEST", "BAD_IMPORTS", "imports must be an object")
    for alias, ref in m["imports"].items():
        if not _NAME_RE.match(alias):
            raise WorkspaceError("INVALID_REQUEST", "BAD_ALIAS", f"bad import alias {alias!r}")
        _closed(ref, {"package", "version", "export"}, {"package", "version", "export"},
                f"import {alias}")
        if not isinstance(ref["package"], str) or not _NAME_RE.match(ref["package"]) \
                or not _version_ok(ref["version"]) \
                or not isinstance(ref["export"], str) or not _NAME_RE.match(ref["export"].lstrip("#")):
            raise WorkspaceError("INVALID_REQUEST", "BAD_IMPORT_REF", f"bad import ref for {alias}")
    return m


def _load_package_dir(package_dir: str) -> dict:
    base = Path(package_dir)
    # --package may name the manifest file itself or itscontaining directory.
    mpath = base if base.is_file() else base / "package.json"
    if base.is_file():
        base = base.parent
    if not base.is_dir() or not mpath.is_file():
        raise WorkspaceError("INVALID_REQUEST", "PACKAGE_NOT_FOUND",
                             f"package.json not found under {package_dir}")
    manifest = _validate_package_manifest(strict_loads(mpath.read_bytes()))
    root_resolved = base.resolve()
    sources = []
    nodes = []
    node_source = {}
    for rel in manifest["sources"]:
        relp = Path(rel)
        if relp.is_absolute() or ".." in relp.parts or "\\" in rel:
            raise WorkspaceError("INVALID_REQUEST", "SOURCE_PATH_ESCAPE",
                                 f"source path escapes package: {rel}")
        cand = (base / relp).resolve()
        if not cand.is_relative_to(root_resolved):
            raise WorkspaceError("INVALID_REQUEST", "SOURCE_PATH_ESCAPE",
                                 f"source path escapes package root: {rel}")
        if not cand.is_file() or cand.is_dir():
            raise WorkspaceError("INVALID_REQUEST", "SOURCE_NOT_FOUND", f"source not found: {rel}")
        try:
            text = cand.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("INVALID_REQUEST", "INVALID_UTF8", f"{rel}: {exc}")
        prog = _parse(text)
        sources.append({"path": rel, "sha256": sha256_hex(text.encode("utf-8")), "text": text})
        for n in prog.nodes:
            if n.name in node_source:
                raise WorkspaceError("INVALID_REQUEST", "DUPLICATE_NODE",
                                     f"duplicate node {n.name}")
            node_source[n.name] = rel
            nodes.append(n)
    if len(nodes) != 1:
        raise WorkspaceError("UNSUPPORTED", "NOT_SINGLE_NODE",
                             "package must contain exactly one @node")
    node = nodes[0]
    local_names = {node.name, node.name.lstrip("#")}
    for pub, local in manifest["exports"].items():
        if local not in local_names:
            raise WorkspaceError("INVALID_REQUEST", "EXPORT_NOT_FOUND",
                                 f"export {pub} targets unknown local node {local}",
                                 symbol=logical_symbol(manifest["name"], manifest["version"], pub.lstrip("#")))
    if node.name.lstrip("#") in manifest["imports"]:
        raise WorkspaceError("INVALID_REQUEST", "ALIAS_COLLISION",
                             "import alias collides with local node name")
    # Profile over the (single-node) module that defines the node; for a
    # multi-file package each file must individually be a capsule module.
    for src in sources:
        _profile_check(_parse(src["text"]), manifest["imports"],
                       logical_symbol(manifest["name"], manifest["version"],
                                      next(iter(manifest["exports"])).lstrip("#")))
    return {"manifest": manifest, "name": manifest["name"], "version": manifest["version"],
            "sources": sources, "node": node, "node_name": node.name,
            "node_source_path": node_source[node.name],
            "manifest_canonical": canonical_bytes(manifest), "dir": str(base)}


def _pkg_from_cache(root: _Root, binding: dict) -> dict:
    adir = root.artifacts / binding["artifact_sha256"]
    manifest = _validate_package_manifest(strict_loads((adir / "manifest.json").read_bytes()))
    sources = []
    for rel in manifest["sources"]:
        text = (adir / "sources" / rel).read_text(encoding="utf-8")
        sources.append({"path": rel, "sha256": sha256_hex(text.encode("utf-8")), "text": text})
    node = None
    node_source = None
    for src in sources:
        prog = _parse(src["text"])
        for n in prog.nodes:
            node, node_source = n, src["path"]
    return {"manifest": manifest, "name": manifest["name"], "version": manifest["version"],
            "sources": sources, "node": node, "node_name": node.name,
            "node_source_path": node_source,
            "manifest_canonical": (adir / "manifest.json").read_bytes(),
            "artifact_id": binding["artifact_id"],
            "artifact_sha256": binding["artifact_sha256"]}


def _scan_bindings(root: _Root) -> List[dict]:
    out = []
    if not root.artifacts.is_dir():
        return out
    for meta_path in sorted(root.artifacts.glob("*/meta.json")):
        try:
            out.append(strict_loads(meta_path.read_bytes()))
        except WorkspaceError:
            continue
    return out


def _find_binding(root: _Root, name: str, version: str, preferred_sha=None) -> Optional[dict]:
    matches = [b for b in _scan_bindings(root)
               if b.get("name") == name and b.get("version") == version]
    if not matches:
        return None
    if preferred_sha:
        for b in matches:
            if b.get("artifact_sha256") == preferred_sha:
                return b
    # Default: the registry-published binding wins over local edited ones.
    for b in matches:
        if str(b.get("artifact_id", "")).startswith("#pkg3_"):
            return b
    return matches[0]


def _topo_packages(pkgs: Dict[Tuple[str, str], dict]) -> List[dict]:
    """Packages in dependency-first order; cycle -> WorkspaceError."""
    order: List[dict] = []
    state: Dict[Tuple[str, str], int] = {}
    stack: List[Tuple[str, str]] = []

    def visit(key):
        st = state.get(key, 0)
        if st == 2:
            return
        if st == 1:
            i = stack.index(key)
            cyc = stack[i:] + [key]
            raise WorkspaceError("DEPENDENCY_CYCLE", "DEPENDENCY_CYCLE",
                                 " -> ".join(f"{n}@{v}" for n, v in cyc),
                                 hint="cycle=" + ",".join(f"{n}@{v}" for n, v in cyc))
        state[key] = 1
        stack.append(key)
        pkg = pkgs[key]
        deps = []
        for alias in sorted(pkg["manifest"]["imports"]):
            ref = pkg["manifest"]["imports"][alias]
            dk = (ref["package"], ref["version"])
            if dk in pkgs:
                deps.append(dk)
        for dk in sorted(set(deps)):
            visit(dk)
        stack.pop()
        state[key] = 2
        order.append(pkg)

    for key in sorted(pkgs):
        visit(key)
    return order


def _link_program(pkgs: Dict[Tuple[str, str], dict], overrides=None) -> str:
    from .ir import emit_l1
    overrides = overrides or {}
    ordered = _topo_packages(pkgs)
    blocks = []
    for pkg in ordered:
        key = (pkg["name"], pkg["version"])
        src_text = overrides.get(key, pkg["sources"][0]["text"] if len(pkg["sources"]) == 1
                                 else None)
        if src_text is None:
            # Multi-source package: use the source defining the exported node.
            src_text = next(s["text"] for s in pkg["sources"] if s["path"] == pkg["node_source_path"])
        prog = _parse(src_text)
        node = copy.deepcopy(next(n for n in prog.nodes if n.name == pkg["node_name"]))
        scoped = _scoped_name(pkg["name"], pkg["version"], node.name)
        rename = {node.name: scoped}
        for alias, ref in pkg["manifest"]["imports"].items():
            dep = pkgs.get((ref["package"], ref["version"]))
            if dep is None:
                raise WorkspaceError("UNRESOLVED_IMPORT", "UNRESOLVED_IMPORT",
                                     f"{pkg['name']} import {alias} -> {ref['package']}@{ref['version']} not in closure",
                                     edge={"consumer": logical_symbol(pkg["name"], pkg["version"], ""),
                                           "alias": alias, "package": ref["package"],
                                           "version": ref["version"], "export": ref["export"]})
            rename[f"#{alias}"] = _scoped_name(dep["name"], dep["version"], dep["node_name"])
        for ins in node.body:
            ins.args = _rewrite_refs(ins.args or "", rename)
        node.ret_expr = _rewrite_refs(node.ret_expr or "", rename)
        node.name = scoped
        tmp = copy.deepcopy(prog)
        tmp.nodes = [node]
        tmp.imports = []
        emitted = emit_l1(tmp)
        idx = emitted.find("@node")
        blocks.append(emitted[idx:].strip())
    return "!AXIOM v0.1 @core\n\n" + "\n\n".join(blocks) + "\n"


def _is_formal(res) -> bool:
    from .smt_verifier import assurance_kind_for_result
    from .tiers import require_smt_evidence
    try:
        if str(res.status) != "PROVED":
            return False
        if str(assurance_kind_for_result(res)) != "formal":
            return False
        require_smt_evidence(res.evidence, expected_kind="node",
                             expected_subject=res.node_hash)
        return True
    except Exception:
        return False


def _witness_of(delta: str):
    m = re.search(r"WITNESS:\s*(\{.*\})", delta or "")
    if not m:
        return None
    try:
        return _ast.literal_eval(m.group(1))
    except Exception:
        return m.group(1)


def _prove_linked(linked_text: str, policy):
    from .smt_verifier import is_accepted_verdict, verify_program_smt
    from .static_analyzer import analyze_program_static
    prog = _parse(linked_text)
    errs = analyze_program_static(prog, policy=policy)
    if errs:
        raise WorkspaceError("INVALID_REQUEST", "STATIC_FAILED", errs[0][:400])
    results = {}
    for res in verify_program_smt(prog):
        results[res.node_name] = res
        if not _is_formal(res):
            delta = res.delta_report or ""
            node = next((n for n in prog.nodes if n.name == res.node_name), None)
            has_call = node is not None and any(i.op == "CALL" for i in (node.body or []))
            wit = _witness_of(delta)
            if "UNKNOWN" in str(res.status):
                raise WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN",
                                     f"{res.node_name}: {res.status}",
                                     symbol=res.node_name, witness=wit)
            if has_call:
                callee = next((i.args.strip().split(None, 1)[0] for i in node.body if i.op == "CALL"), None)
                raise WorkspaceError("CALL_PRE_UNPROVED", "CALL_PRE_UNPROVED",
                                     f"call precondition unproved at {res.node_name} -> {callee}: {res.status}",
                                     symbol=res.node_name,
                                     edge={"caller": res.node_name, "callee": callee},
                                     witness=wit)
            raise WorkspaceError("INVALID_REQUEST", "PROOF_FAILED",
                                 f"{res.node_name}: {res.status}: {delta[:300]}",
                                 symbol=res.node_name, witness=wit)
    return prog, results


def _evidence_record(res) -> dict:
    script_sha = sha256_hex((chr(10).join(sorted((res.smtlib2_script or "").splitlines()))).encode("utf-8"))
    ev = res.evidence
    return {"engine": res.engine, "status": str(res.status),
            "node_hash": res.node_hash, "obligations": int(res.obligations_checked),
            "evidence_engine": getattr(ev, "engine", None),
            "evidence_obligations": int(getattr(ev, "obligations", 0) or 0),
            "evidence_kind": getattr(ev, "proof_kind", None),
            "evidence_subject": getattr(ev, "subject_digest", None),
            "smt2_sha256": script_sha}


def _resolve_closure(root: _Root, seeds: List[Tuple[str, str]],
                     registry_dir=None, policy=None, preferred=None) -> Dict[Tuple[str, str], dict]:
    """Resolve exact (name,version) closure from workspace cache bindings.

    When a cached artifact is incomplete, repopulate its blob from the
    local registry (the `lock` step abastece o cache). Offline paths
    pass registry_dir=None and never touch the network/registry.
    """
    pkgs: Dict[Tuple[str, str], dict] = {}
    queue = list(seeds)
    seen_names: Dict[str, str] = {}
    while queue:
        name, version = queue.pop(0)
        if name in seen_names and seen_names[name] != version:
            raise WorkspaceError("VERSION_CONFLICT", "VERSION_CONFLICT",
                                 f"{name}: {seen_names[name]} vs {version}",
                                 symbol=f"{name}@{version}",
                                 hint=f"versions={seen_names[name]},{version}")
        seen_names[name] = version
        key = (name, version)
        if key in pkgs:
            continue
        binding = _find_binding(root, name, version,
                                preferred.get((name, version)) if preferred else None)
        if binding is None:
            raise WorkspaceError("OFFLINE_MISSING", "OFFLINE_MISSING",
                                 f"no verified local artifact for {name}@{version}",
                                 symbol=f"{name}@{version}")
        pkg = _pkg_from_cache(root, binding)
        # Verify stored manifest hash and repopulate blob from registry if needed.
        if pkg["manifest_canonical"] and sha256_hex(pkg["manifest_canonical"]) != binding["manifest_sha256"]:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 f"manifest hash mismatch for {name}@{version}")
        adir = root.artifacts / binding["artifact_sha256"]
        blob_path = adir / "artifact.l0"
        if not blob_path.is_file() and registry_dir:
            from .registry import AxiomMerkleRegistry
            reg = AxiomMerkleRegistry(str(registry_dir), policy=policy)
            try:
                blob = reg.fetch_package_l0_bytes(binding["artifact_id"])
            except Exception as exc:
                raise WorkspaceError("OFFLINE_MISSING", "OFFLINE_MISSING",
                                     f"registry artifact unavailable for {name}@{version}: {exc}")
            if sha256_hex(blob) != binding["artifact_sha256"]:
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     f"registry blob hash mismatch for {name}@{version}")
            _write_bytes_sync(blob_path, blob)
        pkgs[key] = pkg
        for alias in sorted(pkg["manifest"]["imports"]):
            ref = pkg["manifest"]["imports"][alias]
            # Export must exist in the dependency manifest when resolved;
            # existence is checked when the dep is loaded (below via queue).
            queue.append((ref["package"], ref["version"]))
    # Export existence + transitive-import declaration closure.
    for pkg in list(pkgs.values()):
        for alias, ref in pkg["manifest"]["imports"].items():
            dep = pkgs.get((ref["package"], ref["version"]))
            if dep is None:
                continue
            dep_exports = {e.lstrip("#") for e in dep["manifest"]["exports"]}
            if ref["export"].lstrip("#") not in dep_exports:
                raise WorkspaceError("UNRESOLVED_IMPORT", "UNRESOLVED_IMPORT",
                                     f"{pkg['name']} import {alias}: {ref['package']} does not export {ref['export']}",
                                     edge={"consumer": f"{pkg['name']}@{pkg['version']}", "alias": alias,
                                           "package": ref["package"], "version": ref["version"],
                                           "export": ref["export"]})
    _topo_packages(pkgs)  # cycle gate (raises DEPENDENCY_CYCLE)
    return pkgs


def op_publish(root_dir: str, package_dir: str, registry_dir: str, policy_path: str):
    root = _Root(root_dir)
    try:
        policy, policy_sha = _load_policy(policy_path)
        pkg = _load_package_dir(package_dir)
        root.ensure()
        # Pre-resolve declared imports from the local cache (dependencies
        # are published first); unknown/private imports refuse here.
        seeds = [(r["package"], r["version"]) for r in pkg["manifest"]["imports"].values()]
        closure: Dict[Tuple[str, str], dict] = {}
        for _alias in sorted(pkg["manifest"]["imports"]):
            _ref = pkg["manifest"]["imports"][_alias]
            if _find_binding(root, _ref["package"], _ref["version"]) is None:
                raise WorkspaceError("UNRESOLVED_IMPORT", "UNRESOLVED_IMPORT",
                                     f"import {_alias} -> {_ref['package']}@{_ref['version']} not published locally",
                                     edge={"consumer": f"{pkg['name']}@{pkg['version']}", "alias": _alias,
                                           "package": _ref["package"], "version": _ref["version"],
                                           "export": _ref["export"]})
        if seeds:
            closure = _resolve_closure(root, seeds)
            for alias, ref in pkg["manifest"]["imports"].items():
                dep = closure.get((ref["package"], ref["version"]))
                if dep is None or ref["export"].lstrip("#") not in {e.lstrip("#") for e in dep["manifest"]["exports"]}:
                    raise WorkspaceError("UNRESOLVED_IMPORT", "UNRESOLVED_IMPORT",
                                         f"import {alias} -> {ref['package']}@{ref['version']}:{ref['export']} unresolved",
                                         edge={"consumer": f"{pkg['name']}@{pkg['version']}", "alias": alias,
                                               "package": ref["package"], "version": ref["version"],
                                               "export": ref["export"]})
        all_pkgs = dict(closure)
        all_pkgs[(pkg["name"], pkg["version"])] = pkg
        _topo_packages(all_pkgs)
        linked = _link_program(all_pkgs)
        _prove_linked(linked, policy)
        from .registry import AxiomMerkleRegistry, RegistryError
        reg = AxiomMerkleRegistry(str(registry_dir), policy=policy)
        try:
            meta, _caps = reg.publish(linked)
            blob = reg.fetch_package_l0_bytes(meta.package_id)
        except RegistryError as exc:
            raise WorkspaceError("INVALID_REQUEST", "REGISTRY_REJECTED", str(exc)[:400])
        if sha256_hex(blob) != meta.l0_sha256:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "registry blob hash mismatch")
        artifact_sha = meta.l0_sha256
        existing = _find_binding(root, pkg["name"], pkg["version"])
        if existing is not None and existing["artifact_sha256"] != artifact_sha:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 f"different bytes already bound to {pkg['name']}@{pkg['version']}")
        manifest_sha = sha256_hex(pkg["manifest_canonical"])
        adir = root.artifacts / artifact_sha
        binding = {"name": pkg["name"], "version": pkg["version"],
                   "artifact_id": meta.package_id, "artifact_sha256": artifact_sha,
                   "manifest_sha256": manifest_sha,
                   "sources": [{"path": s["path"], "sha256": s["sha256"]} for s in pkg["sources"]],
                   "exports": pkg["manifest"]["exports"], "imports": pkg["manifest"]["imports"]}
        idempotent = existing is not None and (adir / "meta.json").is_file()
        if (adir / "meta.json").is_file():
            prev = strict_loads((adir / "meta.json").read_bytes())
            if prev != binding:
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     "artifact address reused with different binding")
        else:
            _write_bytes_sync(adir / "manifest.json", pkg["manifest_canonical"])
            _write_bytes_sync(adir / "artifact.l0", blob)
            for s in pkg["sources"]:
                _write_bytes_sync(adir / "sources" / s["path"], s["text"].encode("utf-8"))
            _write_bytes_sync(adir / "meta.json", canonical_bytes(binding))
            _fsync_dir(adir)
            _fsync_dir(root.artifacts)
        result = {"package": pkg["name"], "version": pkg["version"],
                  "artifact_id": meta.package_id, "artifact_sha256": artifact_sha,
                  "manifest_sha256": manifest_sha, "idempotent": bool(idempotent),
                  "edges": [{"alias": a, "package": r["package"], "version": r["version"],
                             "export": r["export"]} for a, r in sorted(pkg["manifest"]["imports"].items())]}
        return make_result("publish", "PUBLISHED", subject=f"{pkg['name']}@{pkg['version']}",
                           result=result), 0
    except WorkspaceError as exc:
        return _fail("publish", exc)


def _validate_workspace_manifest(obj: Any):
    m = _closed(obj, {"schema", "roots", "policy_sha256"},
                {"schema", "roots", "policy_sha256"}, "workspace manifest")
    if m["schema"] != SCHEMA_WORKSPACE:
        raise WorkspaceError("INVALID_REQUEST", "BAD_SCHEMA", "schema must be axiom.workspace.v1")
    if not isinstance(m["policy_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", m["policy_sha256"]):
        raise WorkspaceError("INVALID_REQUEST", "BAD_POLICY_SHA", "policy_sha256 must be 64 hex")
    if not isinstance(m["roots"], list) or not m["roots"]:
        raise WorkspaceError("INVALID_REQUEST", "BAD_ROOTS", "roots must be a non-empty list")
    seen = {}
    for r in m["roots"]:
        _closed(r, {"name", "version"}, {"name", "version"}, "workspace root")
        if not _NAME_RE.match(r["name"]) or not _version_ok(r["version"]):
            raise WorkspaceError("INVALID_REQUEST", "BAD_ROOT", f"bad root {r!r}")
        if r["name"] in seen and seen[r["name"]] != r["version"]:
            raise WorkspaceError("VERSION_CONFLICT", "VERSION_CONFLICT",
                                 f"root {r['name']} requested at {seen[r['name']]} and {r['version']}",
                                 symbol=f"{r['name']}@{r['version']}")
        if (r["name"], r["version"]) in seen_items(seen):
            raise WorkspaceError("INVALID_REQUEST", "DUPLICATE_ROOT", f"duplicate root {r}")
        seen[r["name"]] = r["version"]
    return m


def seen_items(seen):
    return {(k, v) for k, v in seen.items()}


def _validate_lock(obj: Any) -> dict:
    lock = _closed(obj, {"schema", "manifest_sha256", "policy_sha256", "packages", "edges"},
                   {"schema", "manifest_sha256", "policy_sha256", "packages", "edges"}, "lock")
    if lock["schema"] != SCHEMA_LOCK:
        raise WorkspaceError("INVALID_REQUEST", "BAD_SCHEMA", "schema must be axiom.workspace.lock.v1")
    if not isinstance(lock["packages"], list) or not isinstance(lock["edges"], list):
        raise WorkspaceError("INVALID_REQUEST", "BAD_LOCK", "packages/edges must be lists")
    for e in lock["packages"]:
        _closed(e, {"name", "version", "artifact_id", "artifact_sha256", "manifest_sha256"},
                {"name", "version", "artifact_id", "artifact_sha256", "manifest_sha256"}, "lock package")
    for e in lock["edges"]:
        _closed(e, {"consumer", "alias", "package", "version", "export"},
                {"consumer", "alias", "package", "version", "export"}, "lock edge")
        _closed(e["consumer"], {"name", "version"}, {"name", "version"}, "lock edge consumer")
    return lock


def _load_lock_path(path: str):
    p = Path(path)
    if not p.is_file():
        raise WorkspaceError("OFFLINE_MISSING", "LOCK_NOT_FOUND", f"lock not found: {path}")
    lock = _validate_lock(strict_loads(p.read_bytes()))
    return lock, obj_sha256(lock)


def op_lock(root_dir: str, manifest_path: str, registry_dir: str, policy_path: str, output_path: str):
    root = _Root(root_dir)
    try:
        policy, policy_sha = _load_policy(policy_path)
        mpath = Path(manifest_path)
        if not mpath.is_file():
            raise WorkspaceError("INVALID_REQUEST", "MANIFEST_NOT_FOUND", f"workspace manifest not found: {manifest_path}")
        manifest = _validate_workspace_manifest(strict_loads(mpath.read_bytes()))
        if manifest["policy_sha256"] != policy_sha:
            raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                                 "workspace manifest policy_sha256 does not match policy file")
        out = Path(output_path)
        if out.exists():
            raise WorkspaceError("INVALID_REQUEST", "OUTPUT_EXISTS", f"lock output already exists: {output_path}")
        root.ensure()
        seeds = [(r["name"], r["version"]) for r in manifest["roots"]]
        pkgs = _resolve_closure(root, seeds, registry_dir=registry_dir, policy=policy)
        packages = []
        edges = []
        for (name, version) in sorted(pkgs):
            b = _find_binding(root, name, version)
            packages.append({"name": name, "version": version, "artifact_id": b["artifact_id"],
                             "artifact_sha256": b["artifact_sha256"], "manifest_sha256": b["manifest_sha256"]})
            pkg = pkgs[(name, version)]
            for alias in sorted(pkg["manifest"]["imports"]):
                ref = pkg["manifest"]["imports"][alias]
                edges.append({"consumer": {"name": name, "version": version}, "alias": alias,
                              "package": ref["package"], "version": ref["version"],
                              "export": ref["export"]})
        edges.sort(key=lambda e: (e["consumer"]["name"], e["consumer"]["version"], e["alias"],
                                  e["package"], e["version"], e["export"]))
        lock = {"schema": SCHEMA_LOCK, "manifest_sha256": obj_sha256(manifest),
                "policy_sha256": policy_sha, "packages": packages, "edges": edges}
        lock_sha = obj_sha256(lock)
        _write_bytes_sync(out, canonical_bytes(lock))
        cache_path = root.locks / f"{lock_sha}.json"
        if cache_path.is_file() and cache_path.read_bytes() != canonical_bytes(lock):
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "cached lock differs")
        _write_bytes_sync(cache_path, canonical_bytes(lock))
        _fsync_dir(root.locks)
        return make_result("lock", "LOCKED", subject=lock_sha,
                           result={"lock_sha256": lock_sha, "manifest_sha256": lock["manifest_sha256"],
                                   "packages": [{"name": p["name"], "version": p["version"]} for p in packages],
                                   "edges": edges, "output": str(output_path)}), 0
    except WorkspaceError as exc:
        return _fail("lock", exc)


def _boundary(node) -> dict:
    from .local_oracle import _node_fields
    f = _node_fields(node)
    return {k: f[k] for k in ("IN", "OUT", "CAPS", "BUDGET", "domain", "PRE", "POST", "INV", "DECREASES", "TEST")}


def _verify_cached_artifact(root: _Root, binding: dict, pkg: dict):
    adir = root.artifacts / binding["artifact_sha256"]
    if not (adir / "manifest.json").is_file():
        raise WorkspaceError("OFFLINE_MISSING", "OFFLINE_MISSING",
                             f"cached manifest missing for {binding['name']}@{binding['version']}")
    if (adir / "manifest.json").read_bytes() != canonical_bytes(pkg["manifest"]):
        raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                             f"cached manifest bytes differ for {binding['name']}@{binding['version']}")
    blob_path = adir / "artifact.l0"
    if not blob_path.is_file():
        # Edited local artifacts store source bytes in artifact.bin instead.
        blob_path = adir / "artifact.bin"
        if not blob_path.is_file():
            raise WorkspaceError("OFFLINE_MISSING", "OFFLINE_MISSING",
                                 f"cached artifact missing for {binding['name']}@{binding['version']}")
    if sha256_hex(blob_path.read_bytes()) != binding["artifact_sha256"]:
        raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                             f"artifact bytes hash mismatch for {binding['name']}@{binding['version']}")
    src_sha = {s["path"]: s["sha256"] for s in binding.get("sources", [])}
    for s in pkg["sources"]:
        if s["path"] in src_sha and s["sha256"] != src_sha[s["path"]]:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 f"source bytes hash mismatch: {s['path']}")


def _build_snapshot(root: _Root, lock: dict, lock_sha: str, policy, policy_sha: str,
                    policy_json, overrides=None, verify: bool = True, base_preferred=None):
    """Build (in memory) a snapshot object from a lock.

    overrides: {(name,version): {"source_text": str, "source_path": str,
    "artifact_id": str, "artifact_sha256": str}} for edited artifacts.
    """
    overrides = overrides or {}
    seeds = [(p["name"], p["version"]) for p in lock["packages"]]
    preferred = {(p["name"], p["version"]): p["artifact_sha256"] for p in lock["packages"]}
    if base_preferred:
        preferred.update(base_preferred)
    pkgs = _resolve_closure(root, seeds, preferred=preferred)
    lock_by_key = {(p["name"], p["version"]): p for p in lock["packages"]}
    if set(lock_by_key) != set(pkgs):
        raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                             "lock package set does not match resolved closure")
    artifact_bindings = []
    for key in sorted(pkgs):
        name, version = key
        entry = lock_by_key[key]
        binding = _find_binding(root, name, version, preferred.get(key))
        pkg = pkgs[key]
        if key in overrides:
            ov = overrides[key]
            if entry["manifest_sha256"] != binding["manifest_sha256"]:
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     f"lock manifest mismatch for {name}@{version}")
            _verify_cached_artifact(root, binding, pkg)
            artifact_bindings.append({"name": name, "version": version,
                                      "artifact_id": ov["artifact_id"],
                                      "artifact_sha256": ov["artifact_sha256"],
                                      "manifest_sha256": entry["manifest_sha256"]})
        else:
            if entry["artifact_id"] != binding["artifact_id"] or \
                    entry["artifact_sha256"] != binding["artifact_sha256"] or \
                    entry["manifest_sha256"] != binding["manifest_sha256"]:
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     f"lock binding mismatch for {name}@{version}")
            _verify_cached_artifact(root, binding, pkg)
            artifact_bindings.append({"name": name, "version": version,
                                      "artifact_id": entry["artifact_id"],
                                      "artifact_sha256": entry["artifact_sha256"],
                                      "manifest_sha256": entry["manifest_sha256"]})
    override_texts = {k: v["source_text"] for k, v in overrides.items()}
    linked = _link_program(pkgs, overrides=override_texts)
    prog, results = (None, {})
    if verify:
        prog, results = _prove_linked(linked, policy)
    else:
        prog = _parse(linked)
    boundary_bindings = []
    formal_results = []
    bindings_by_key = {(b["name"], b["version"]): b for b in artifact_bindings}
    for key in sorted(pkgs):
        pkg = pkgs[key]
        node = next(n for n in prog.nodes if n.name == _scoped_name(pkg["name"], pkg["version"], pkg["node_name"]))
        bnd = _boundary(node)
        bnd_sha = obj_sha256(bnd)
        for pub in sorted(pkg["manifest"]["exports"], key=lambda s: s.lstrip("#")):
            symbol = logical_symbol(pkg["name"], pkg["version"], pub.lstrip("#"))
            boundary_bindings.append({
                "symbol": symbol, "package": pkg["name"], "version": pkg["version"],
                "export": pub.lstrip("#"), "node": node.name,
                "artifact_id": bindings_by_key[key]["artifact_id"],
                "artifact_sha256": bindings_by_key[key]["artifact_sha256"],
                "boundary": bnd, "boundary_sha256": bnd_sha})
            res = results.get(node.name)
            formal_results.append({
                "symbol": symbol, "node": node.name,
                "status": str(res.status) if res else "UNVERIFIED",
                "assurance": "formal" if res and _is_formal(res) else None,
                "node_hash": res.node_hash if res else None,
                "evidence": _evidence_record(res) if res else None})
    boundary_by_symbol = {b["symbol"]: b for b in boundary_bindings}
    edge_receipts = []
    for e in lock["edges"]:
        consumer_pkg = pkgs[(e["consumer"]["name"], e["consumer"]["version"])]
        consumer_node = _scoped_name(consumer_pkg["name"], consumer_pkg["version"], consumer_pkg["node_name"])
        callee_symbol = logical_symbol(e["package"], e["version"], e["export"].lstrip("#"))
        callee_b = boundary_by_symbol.get(callee_symbol)
        res = results.get(consumer_node)
        edge_receipts.append({
            "consumer": {"name": e["consumer"]["name"], "version": e["consumer"]["version"]},
            "consumer_symbol": logical_symbol(consumer_pkg["name"], consumer_pkg["version"],
                                              consumer_pkg["node_name"].lstrip("#")),
            "alias": e["alias"], "package": e["package"], "version": e["version"],
            "export": e["export"].lstrip("#"), "callee_symbol": callee_symbol,
            "caller_node": consumer_node,
            "caller_node_hash": res.node_hash if res else None,
            "callee_artifact_id": callee_b["artifact_id"] if callee_b else None,
            "callee_boundary_sha256": callee_b["boundary_sha256"] if callee_b else None,
            "status": str(res.status) if res else "UNVERIFIED",
            "assurance": "formal" if res and _is_formal(res) else None,
            "evidence": _evidence_record(res) if res else None,
            "solver": dict(SOLVER_CONFIG), "policy_sha256": policy_sha,
            "lock_sha256": lock_sha})
    edge_receipts.sort(key=lambda r: (r["consumer"]["name"], r["alias"], r["package"], r["export"]))
    core = {"schema": SCHEMA_SNAPSHOT, "lock_sha256": lock_sha, "policy_sha256": policy_sha,
            "artifact_bindings": artifact_bindings, "boundary_bindings": boundary_bindings}
    snap_sha = obj_sha256(core)
    snapshot = dict(core)
    snapshot["snapshot_sha256"] = snap_sha
    snapshot["policy"] = policy_json
    snapshot["formal_results"] = formal_results
    snapshot["edge_receipts"] = edge_receipts
    return snapshot, prog, results, pkgs


def _snapshot_identity(snapshot: dict) -> str:
    core = {k: snapshot[k] for k in ("schema", "lock_sha256", "policy_sha256",
                                     "artifact_bindings", "boundary_bindings")}
    return obj_sha256(core)


def _load_snapshot(root: _Root, snapshot_sha: str) -> dict:
    path = root.snapshots / snapshot_sha / "snapshot.json"
    if not re.fullmatch(r"[0-9a-f]{64}", snapshot_sha or "") or not path.is_file():
        raise WorkspaceError("INVALID_REQUEST", "SNAPSHOT_NOT_FOUND",
                             f"snapshot not found: {snapshot_sha}")
    snap = strict_loads(path.read_bytes())
    if _snapshot_identity(snap) != snapshot_sha or snap.get("snapshot_sha256") != snapshot_sha:
        raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                             "snapshot identity mismatch")
    return snap


def _store_snapshot(root: _Root, snapshot: dict) -> str:
    sha = snapshot["snapshot_sha256"]
    dest = root.snapshots / sha
    path = dest / "snapshot.json"
    data = canonical_bytes(snapshot)
    if path.is_file():
        existing = strict_loads(path.read_bytes())
        if _snapshot_identity(existing) != sha or existing.get("snapshot_sha256") != sha:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 "snapshot address reused with different identity")
        return sha
    root.ensure()
    staging = root.snapshots / (".staging-" + sha)
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    _write_bytes_sync(staging / "snapshot.json", data)
    _fsync_dir(staging)
    os.rename(staging, dest)
    _fsync_dir(root.snapshots)
    return sha


def op_build(root_dir: str, lock_path: str, offline: bool, policy_path: str):
    root = _Root(root_dir)
    try:
        if not offline:
            raise WorkspaceError("INVALID_REQUEST", "OFFLINE_REQUIRED",
                                 "workspace build requires --offline")
        policy, policy_sha = _load_policy(policy_path)
        policy_json = strict_loads(Path(policy_path).read_bytes())
        lock, lock_sha = _load_lock_path(lock_path)
        if lock["policy_sha256"] != policy_sha:
            raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                                 "lock policy_sha256 does not match policy file")
        root.ensure()
        snapshot, _prog, _res, pkgs = _build_snapshot(root, lock, lock_sha, policy, policy_sha, policy_json)
        sha = _store_snapshot(root, snapshot)
        total_oblig = sum(int(fr["evidence"]["obligations"]) if fr.get("evidence") else 0
                          for fr in snapshot["formal_results"])
        return make_result("build", "BUILT", subject=sha,
                           receipt={"snapshot_sha256": sha, "lock_sha256": lock_sha,
                                    "policy_sha256": policy_sha},
                           result={"snapshot_sha256": sha, "lock_sha256": lock_sha,
                                   "packages": len(snapshot["artifact_bindings"]),
                                   "edges": len(snapshot["edge_receipts"]),
                                   "formal_obligations": total_oblig}), 0
    except WorkspaceError as exc:
        return _fail("build", exc)


def _edges_of(snapshot: dict) -> List[dict]:
    out = []
    for r in snapshot["edge_receipts"]:
        out.append({"consumer": r["consumer"], "alias": r["alias"], "package": r["package"],
                    "version": r["version"], "export": r["export"]})
    return out


def op_graph(root_dir: str, snapshot_sha: str):
    root = _Root(root_dir)
    try:
        snap = _load_snapshot(root, snapshot_sha)
        callers: Dict[str, List[str]] = {}
        deps: Dict[str, List[str]] = {}
        for r in snap["edge_receipts"]:
            callers.setdefault(r["callee_symbol"], []).append(r["consumer_symbol"])
            deps.setdefault(r["consumer_symbol"], []).append(r["callee_symbol"])
        for k in callers:
            callers[k] = sorted(set(callers[k]))
        for k in deps:
            deps[k] = sorted(set(deps[k]))
        return make_result("graph", "GRAPH_READY", subject=snapshot_sha,
                           result={"snapshot_sha256": snapshot_sha,
                                   "lock_sha256": snap["lock_sha256"],
                                   "packages": [{"name": b["name"], "version": b["version"],
                                                  "artifact_id": b["artifact_id"],
                                                  "artifact_sha256": b["artifact_sha256"]}
                                                 for b in snap["artifact_bindings"]],
                                   "symbols": [b["symbol"] for b in snap["boundary_bindings"]],
                                   "edges": _edges_of(snap), "callers": callers,
                                   "dependencies": deps}), 0
    except WorkspaceError as exc:
        return _fail("graph", exc)


def _reverse_cone(logical_edges, target_symbol: str):
    direct = sorted({r["consumer_symbol"] for r in logical_edges
                     if r["callee_symbol"] == target_symbol})
    seen = set(direct)
    frontier = list(direct)
    while frontier:
        nxt = []
        for cur in frontier:
            for r in logical_edges:
                if r["callee_symbol"] == cur and r["consumer_symbol"] not in seen:
                    seen.add(r["consumer_symbol"])
                    nxt.append(r["consumer_symbol"])
        frontier = nxt
    transitive = sorted(seen - set(direct))
    return direct, transitive, sorted(seen)


def op_context(root_dir: str, snapshot_sha: str, target_symbol: str, budget_tokens: int):
    root = _Root(root_dir)
    try:
        from .context_pack import (ContextBudgetTooSmallError, build_context_pack,
                                   count_tokens, tokenizer_label)
        from .policy import policy_from_dict
        snap = _load_snapshot(root, snapshot_sha)
        pkg_name, pkg_ver, export = parse_logical_symbol(target_symbol)
        bindings = {(b["name"], b["version"]): b for b in snap["artifact_bindings"]}
        if (pkg_name, pkg_ver) not in bindings:
            raise WorkspaceError("INVALID_REQUEST", "SYMBOL_NOT_FOUND",
                                 f"target package not in snapshot: {target_symbol}",
                                 symbol=target_symbol)
        seeds = sorted(bindings)
        pkgs = _resolve_closure(root, seeds, preferred={
            (b["name"], b["version"]): b["artifact_sha256"] for b in snap["artifact_bindings"]})
        linked = _link_program(pkgs)
        prog = _parse(linked)
        target_pkg = pkgs[(pkg_name, pkg_ver)]
        scoped_target = _scoped_name(pkg_name, pkg_ver, target_pkg["node_name"])
        if export.lstrip("#") not in {e.lstrip("#") for e in target_pkg["manifest"]["exports"]}:
            raise WorkspaceError("INVALID_REQUEST", "SYMBOL_NOT_FOUND",
                                 f"symbol not exported: {target_symbol}", symbol=target_symbol)
        policy_obj = None
        if isinstance(snap.get("policy"), dict):
            try:
                policy_obj = policy_from_dict(snap["policy"], allow_unsigned_policy=True)
            except Exception:
                policy_obj = None
        try:
            pack = build_context_pack(prog, scoped_target, int(budget_tokens),
                                      tokenizer="cl100k_base", policy=policy_obj)
        except ContextBudgetTooSmallError as exc:
            raise WorkspaceError("INVALID_REQUEST", "ERR_CONTEXT_BUDGET_TOO_SMALL", str(exc),
                                 symbol=target_symbol)
        edges = snap["edge_receipts"]
        direct, transitive, cone = _reverse_cone(edges, target_symbol)

        def src_of(symbol):
            p_name, p_ver, _exp = parse_logical_symbol(symbol)
            pkg = pkgs[(p_name, p_ver)]
            return next(s["text"] for s in pkg["sources"] if s["path"] == pkg["node_source_path"])

        # One usable example: the first direct caller (sorted), executed at 0.
        example = None
        if direct:
            ex_symbol = direct[0]
            ex_pkg_name, ex_pkg_ver, _e = parse_logical_symbol(ex_symbol)
            ex_node = _scoped_name(ex_pkg_name, ex_pkg_ver, pkgs[(ex_pkg_name, ex_pkg_ver)]["node_name"])
            ex_value = None
            try:
                from .semantic_oracle import eval_node
                arity = len(pkgs[(ex_pkg_name, ex_pkg_ver)]["node"].inputs)
                tag, _err, val = eval_node(prog, ex_node, [0] * arity)
                ex_value = val if tag == 0 else None
            except Exception:
                ex_value = None
            example = {"symbol": ex_symbol, "source": src_of(ex_symbol),
                       "input": [0], "value": ex_value}

        def assemble(include_example: bool):
            definitions = {"target": {"symbol": target_symbol, "source": src_of(target_symbol)},
                           "callers": [{"symbol": s, "source": src_of(s)} for s in cone]}
            if include_example and example is not None:
                definitions["example"] = example
            text = pack + "\nWORKSPACE:\n" + json.dumps(
                definitions, sort_keys=True, ensure_ascii=False) + "\n"
            return text, definitions

        assembled, definitions = assemble(True)
        tokens = count_tokens(assembled, "cl100k_base")
        dropped_example = False
        if tokens > int(budget_tokens) and example is not None:
            assembled, definitions = assemble(False)
            tokens = count_tokens(assembled, "cl100k_base")
            dropped_example = True
        if tokens > int(budget_tokens):
            raise WorkspaceError("INVALID_REQUEST", "ERR_CONTEXT_BUDGET_TOO_SMALL",
                                 f"context needs {tokens} tokens > budget {budget_tokens}",
                                 symbol=target_symbol)
        included = {target_symbol} | set(cone)
        if example is not None and not dropped_example:
            included.add(example["symbol"])
        return make_result("context", "CONTEXT_READY", subject=target_symbol,
                           result={"target": target_symbol, "snapshot_sha256": snapshot_sha,
                                   "policy_sha256": snap["policy_sha256"],
                                   "definition": definitions["target"],
                                   "cone": {"direct": direct, "transitive": transitive, "all": cone},
                                   "callers": definitions["callers"],
                                   "example": definitions.get("example"),
                                   "included_capsules": len(included),
                                   "total_capsules": len(snap["boundary_bindings"]),
                                   "solver_obligations": sum(
                                       int(fr["evidence"]["obligations"]) if fr.get("evidence") else 0
                                       for fr in snap["formal_results"]),
                                   "read_bytes": len(assembled.encode("utf-8")),
                                   "tokens_read": tokens, "budget_tokens": int(budget_tokens),
                                   "token_source": tokenizer_label("cl100k_base"),
                                   "truncated": ("TRUNCATED:" in pack) or dropped_example,
                                   "context": assembled}), 0
    except WorkspaceError as exc:
        return _fail("context", exc)


def _validate_proposal(obj: Any) -> dict:
    p = _closed(obj, {"schema", "expected_current", "scope", "operation", "target",
                      "candidate_lock_sha256", "affected_callers", "cases", "change"},
                {"schema", "expected_current", "scope", "operation", "target",
                 "candidate_lock_sha256", "affected_callers", "cases", "change"}, "proposal")
    if p["schema"] != SCHEMA_PROPOSAL:
        raise WorkspaceError("INVALID_REQUEST", "BAD_SCHEMA", "schema must be axiom.workspace.proposal.v1")
    if p["scope"] not in ("implementation_only", "contract_change"):
        raise WorkspaceError("INVALID_REQUEST", "BAD_SCOPE", f"bad scope {p['scope']!r}")
    if p["operation"] not in ("bootstrap", "replace_body", "upgrade_package"):
        raise WorkspaceError("INVALID_REQUEST", "BAD_OPERATION", f"bad operation {p['operation']!r}")
    if not isinstance(p["expected_current"], str) or \
            not re.fullmatch(r"none|\d+:[0-9a-f]{64}", p["expected_current"]):
        raise WorkspaceError("INVALID_REQUEST", "BAD_EXPECTED_CURRENT", "expected_current must be none or generation:sha256")
    if not isinstance(p["candidate_lock_sha256"], str) or \
            not re.fullmatch(r"[0-9a-f]{64}", p["candidate_lock_sha256"]):
        raise WorkspaceError("INVALID_REQUEST", "BAD_CANDIDATE_LOCK", "candidate_lock_sha256 must be 64 hex")
    if not isinstance(p["affected_callers"], list) or \
            not all(isinstance(s, str) for s in p["affected_callers"]):
        raise WorkspaceError("INVALID_REQUEST", "BAD_AFFECTED", "affected_callers must be a list of symbols")
    for s in p["affected_callers"]:
        parse_logical_symbol(s)
    if len(set(p["affected_callers"])) != len(p["affected_callers"]):
        raise WorkspaceError("INVALID_REQUEST", "DUPLICATE_AFFECTED", "duplicate affected caller")
    if not isinstance(p["cases"], list):
        raise WorkspaceError("INVALID_REQUEST", "BAD_CASES", "cases must be a list")
    for c in p["cases"]:
        _closed(c, {"target", "input", "expected", "kind"}, {"target", "input", "expected", "kind"}, "case")
        parse_logical_symbol(c["target"])
        if not isinstance(c["input"], list) or any(type(v) is not int for v in c["input"]) \
                or type(c["expected"]) is not int or c["kind"] not in ("reference", "regression"):
            raise WorkspaceError("INVALID_REQUEST", "BAD_CASE", f"bad case {c!r}")
    change = p["change"]
    if p["operation"] == "bootstrap":
        if p["target"] is not None:
            raise WorkspaceError("INVALID_REQUEST", "BAD_TARGET", "bootstrap target must be null")
        _closed(change, {"snapshot_sha256"}, {"snapshot_sha256"}, "bootstrap change")
        if not re.fullmatch(r"[0-9a-f]{64}", change["snapshot_sha256"]):
            raise WorkspaceError("INVALID_REQUEST", "BAD_SNAPSHOT", "change.snapshot_sha256 must be 64 hex")
        if p["scope"] != "implementation_only":
            raise WorkspaceError("SCOPE_VIOLATION", "SCOPE_VIOLATION", "bootstrap requires implementation_only scope")
    elif p["operation"] == "replace_body":
        parse_logical_symbol(p["target"])
        _closed(change, {"body_lines", "ret"}, {"body_lines", "ret"}, "replace_body change")
        if not isinstance(change["body_lines"], list) or \
                not all(isinstance(s, str) for s in change["body_lines"]) or \
                not isinstance(change["ret"], str):
            raise WorkspaceError("INVALID_REQUEST", "BAD_CHANGE", "bad replace_body change")
        if p["scope"] != "implementation_only":
            raise WorkspaceError("SCOPE_VIOLATION", "SCOPE_VIOLATION", "replace_body requires implementation_only scope")
    else:
        parse_logical_symbol(p["target"])
        _closed(change, {"old_version", "new_version"}, {"old_version", "new_version"}, "upgrade change")
        if not _version_ok(change["old_version"]) or not _version_ok(change["new_version"]) \
                or change["old_version"] == change["new_version"]:
            raise WorkspaceError("INVALID_REQUEST", "BAD_CHANGE", "bad upgrade versions")
        _p_name, p_ver, _exp = parse_logical_symbol(p["target"])
        if change["old_version"] != p_ver:
            raise WorkspaceError("INVALID_REQUEST", "BAD_CHANGE", "upgrade old_version must match target version")
        if p["scope"] != "contract_change":
            raise WorkspaceError("SCOPE_VIOLATION", "SCOPE_VIOLATION", "upgrade_package requires contract_change scope")
    return p


def _validate_authorization(obj: Any) -> dict:
    a = _closed(obj, {"schema", "expected_current", "proposal_sha256", "allowed_scope", "policy_sha256"},
                {"schema", "expected_current", "proposal_sha256", "allowed_scope", "policy_sha256"},
                "authorization")
    if a["schema"] != SCHEMA_AUTHORIZATION:
        raise WorkspaceError("INVALID_REQUEST", "BAD_SCHEMA", "schema must be axiom.workspace.authorization.v1")
    return a


def _load_lock_from_cache(root: _Root, lock_sha: str):
    path = root.locks / f"{lock_sha}.json"
    if not path.is_file():
        raise WorkspaceError("INVALID_REQUEST", "CANDIDATE_LOCK_NOT_FOUND",
                             f"candidate lock not in cache: {lock_sha}")
    lock = _validate_lock(strict_loads(path.read_bytes()))
    if obj_sha256(lock) != lock_sha:
        raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "cached lock hash mismatch")
    return lock


def derive_replace_body_candidate_lock(lock: dict, package_name: str, package_version: str,
                                       candidate_source: str):
    """Candidate lock for a replace_body edit (proposer/preview shared derivation).

    The edited package entry gets the local candidate artifact identity;
    every other entry is carried over from the current lock unchanged.
    """
    cand_sha = sha256_hex(candidate_source.encode("utf-8"))
    new_lock = copy.deepcopy(lock)
    found = False
    for e in new_lock["packages"]:
        if e["name"] == package_name and e["version"] == package_version:
            e["artifact_id"] = "local-sha256:" + cand_sha
            e["artifact_sha256"] = cand_sha
            found = True
    if not found:
        raise WorkspaceError("INVALID_REQUEST", "TARGET_PACKAGE_NOT_IN_LOCK",
                             f"{package_name}@{package_version} not in lock")
    return new_lock, obj_sha256(new_lock), cand_sha


def _execute_cases(prog, pkgs, cases):
    from .semantic_oracle import eval_node
    out = []
    for c in cases:
        name, ver, export = parse_logical_symbol(c["target"])
        pkg = pkgs.get((name, ver))
        if pkg is None or export not in {e.lstrip("#") for e in pkg["manifest"]["exports"]}:
            out.append({**c, "value": None, "ok": False, "error": "unknown target symbol"})
            continue
        scoped = _scoped_name(name, ver, pkg["node_name"])
        try:
            tag, err, val = eval_node(prog, scoped, list(c["input"]))
            out.append({**c, "value": val if tag == 0 else None, "ok": bool(tag == 0 and val == c["expected"])})
        except Exception as exc:
            out.append({**c, "value": None, "ok": False, "error": str(exc)[:200]})
    return out


def _upgrade_compatibility(old_node, new_node, config=None):
    """Prove PRE_old => PRE_new and PRE_old & POST_new => POST_old (QF_BV).

    Returns (report_dict, error_or_None). Uses the existing bv128 SPEC
    encoder from smt_verifier with the F39 solver configuration.
    """
    import z3
    from .smt_verifier import _bv128_spec_bool
    cfg = dict(SOLVER_CONFIG)
    if config:
        cfg.update(config)
    names = [n for n, _t in (old_node.inputs or [])]
    env = {}
    for n in names:
        env[n] = z3.BitVec("x_" + n, 64)
    env["OUT"] = z3.BitVec("OUT", 64)

    def conj(clauses):
        vals = [_bv128_spec_bool(c, env) for c in clauses]
        return z3.And(*vals) if vals else z3.BoolVal(True)

    def solve(formula):
        s = z3.SolverFor("QF_BV")
        try:
            s.set(random_seed=int(cfg.get("random_seed", 0)))
        except Exception:
            pass
        try:
            s.set("timeout", int(cfg.get("timeout_ms", 3000)))
        except Exception:
            pass
        try:
            s.set("rlimit", int(cfg.get("rlimit", 1000000)))
        except Exception:
            pass
        s.add(formula)
        r = s.check()
        return r, s

    def witness_of(solver):
        try:
            m = solver.model()
            w = {}
            for n in names:
                v = m.eval(env[n], model_completion=True)
                w[n] = v.as_signed_long() if hasattr(v, "as_signed_long") else int(str(v))
            ov = m.eval(env["OUT"], model_completion=True)
            w["OUT"] = ov.as_signed_long() if hasattr(ov, "as_signed_long") else int(str(ov))
            return w
        except Exception:
            return None

    report = {"pre_old_sat": None, "pre_new_sat": None,
              "pre_implication": None, "post_implication": None}
    pre_old = conj(list(old_node.spec.pre or []))
    pre_new = conj(list(new_node.spec.pre or []))
    post_old = conj(list(old_node.spec.post or []))
    post_new = conj(list(new_node.spec.post or []))
    r, _s = solve(pre_old)
    if r == z3.unknown:
        return report, WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN", "PRE_old satisfiability unknown")
    report["pre_old_sat"] = (r == z3.sat)
    if r != z3.sat:
        return report, WorkspaceError("PRE_NARROWED", "PRE_OLD_VACUOUS",
                                      "old PRE is vacuously false")
    r, _s = solve(pre_new)
    if r == z3.unknown:
        return report, WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN", "PRE_new satisfiability unknown")
    report["pre_new_sat"] = (r == z3.sat)
    if r != z3.sat:
        return report, WorkspaceError("PRE_NARROWED", "PRE_NEW_VACUOUS",
                                      "new PRE is vacuously false")
    r, s = solve(z3.And(pre_old, z3.Not(pre_new)))
    if r == z3.unknown:
        return report, WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN", "PRE implication unknown")
    report["pre_implication"] = (r == z3.unsat)
    if r != z3.unsat:
        return report, WorkspaceError("PRE_NARROWED", "PRE_NARROWED",
                                      "PRE_old does not imply PRE_new",
                                      witness=witness_of(s))
    r, s = solve(z3.And(pre_old, post_new, z3.Not(post_old)))
    if r == z3.unknown:
        return report, WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN", "POST implication unknown")
    report["post_implication"] = (r == z3.unsat)
    if r != z3.unsat:
        return report, WorkspaceError("POST_WEAKENED", "POST_WEAKENED",
                                      "PRE_old and POST_new do not imply POST_old",
                                      witness=witness_of(s))
    return report, None


class _DeriveFailure(Exception):
    def __init__(self, err: WorkspaceError, payload: dict):
        super().__init__(err.cause)
        self.err = err
        self.payload = payload


def _check_upgrade_boundary(old_pkg, new_pkg, t_name):
    # Raises WorkspaceError (with .upgrade_report attached) or returns the report.
    old_ver = old_pkg["version"]
    new_ver = new_pkg["version"]
    report = {"old_version": old_ver, "new_version": new_ver, "exports": {},
              "abi_compatible": True, "data_migration": "none_declared_out_of_scope"}
    def fail(err):
        err.upgrade_report = report
        return err
    old_exports = {e.lstrip("#"): e for e in old_pkg["manifest"]["exports"]}
    new_exports = {e.lstrip("#"): e for e in new_pkg["manifest"]["exports"]}
    if set(old_exports) != set(new_exports):
        raise fail(WorkspaceError("ABI_INCOMPATIBLE", "ABI_INCOMPATIBLE", "export set changed: " + str(sorted(old_exports)) + " -> " + str(sorted(new_exports))))
    for exp in sorted(old_exports):
        sym = logical_symbol(t_name, old_ver, exp)
        o_node, n_node = old_pkg["node"], new_pkg["node"]
        sig_o = (list(o_node.inputs or []), o_node.out_type)
        sig_n = (list(n_node.inputs or []), n_node.out_type)
        o_ops = {i.op for i in (o_node.body or [])}
        n_ops = {i.op for i in (n_node.body or [])}
        entry = {"signature_equal": sig_o == sig_n,
                 "budget_equal": list(o_node.budget or []) == list(n_node.budget or []),
                 "effects_equal": list(o_node.caps or []) == list(n_node.caps or [])}
        report["exports"][sym] = entry
        if sig_o != sig_n:
            report["abi_compatible"] = False
            raise fail(WorkspaceError("ABI_INCOMPATIBLE", "ABI_INCOMPATIBLE", "signature changed for " + sym, symbol=sym))
        if list(o_node.caps or []) != list(n_node.caps or []) or (n_ops - o_ops) & PROFILE_DENIED_OPS:
            raise fail(WorkspaceError("EFFECTS_WIDENED", "EFFECTS_WIDENED", "effects changed for " + sym, symbol=sym))
        if list(o_node.budget or []) != list(n_node.budget or []):
            raise fail(WorkspaceError("BUDGET_CHANGED", "BUDGET_CHANGED", "budget changed for " + sym, symbol=sym))
        compat, err = _upgrade_compatibility(o_node, n_node)
        entry["compatibility"] = compat
        if err is not None:
            if err.symbol is None:
                err.symbol = sym
            raise fail(err)
    return report

def _derive_preview(root: _Root, proposal: dict, policy, policy_sha: str, policy_json):
    """Shared preview derivation for preview/apply. Returns a dict with
    plan + candidate snapshot + optional candidate lock to store.
    Raises _DeriveFailure with a refusal payload."""
    from .local_oracle import _changed_fields, _excluded_inputs
    lock = None
    if proposal["operation"] != "replace_body":
        # replace_body candidate locks are derived below from the current
        # lock; they cannot exist in cache before this derivation.
        lock = _load_lock_from_cache(root, proposal["candidate_lock_sha256"])
        if lock["policy_sha256"] != policy_sha:
            raise _DeriveFailure(WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                                                "candidate lock policy mismatch"), {})
    op = proposal["operation"]
    cases = proposal["cases"]

    def need_both_kinds():
        kinds = {c["kind"] for c in cases}
        if not {"reference", "regression"}.issubset(kinds):
            raise WorkspaceError("INVALID_REQUEST", "CASES_REQUIRED",
                                 "accepted repair/upgrade requires reference and regression cases")

    if op == "bootstrap":
        snap = _load_snapshot(root, proposal["change"]["snapshot_sha256"])
        if snap["lock_sha256"] != proposal["candidate_lock_sha256"]:
            raise _DeriveFailure(WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                                "candidate snapshot lock mismatch"), {})
        if snap["policy_sha256"] != policy_sha:
            raise _DeriveFailure(WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                                                "candidate snapshot policy mismatch"), {})
        if proposal["affected_callers"]:
            raise _DeriveFailure(WorkspaceError("CONE_MISMATCH", "CONE_MISMATCH",
                                                "bootstrap affected_callers must be empty"),
                                 {"expected_affected": [], "declared_affected": proposal["affected_callers"]})
        # Rebuild in memory to re-verify proofs against current cache bytes.
        cand_snap, prog, _res, pkgs = _build_snapshot(root, lock, proposal["candidate_lock_sha256"],
                                                      policy, policy_sha, policy_json)
        if cand_snap["snapshot_sha256"] != snap["snapshot_sha256"]:
            raise _DeriveFailure(WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                                "rebuilt snapshot differs from candidate snapshot"), {})
        executed = _execute_cases(prog, pkgs, cases)
        if any(not c["ok"] for c in executed):
            raise _DeriveFailure(WorkspaceError("CASE_MISMATCH", "CASE_MISMATCH",
                                                "bootstrap case failed"),
                                 {"executed_cases": executed, "impact_cone": {"target": None, "direct": [], "transitive": [], "all": []}})
        reproved = sorted(fr["symbol"] for fr in cand_snap["formal_results"])
        return {"candidate_snapshot": cand_snap, "candidate_lock": lock,
                "candidate_lock_to_store": None, "prog": prog, "pkgs": pkgs,
                "executed_cases": executed, "changed_fields": [],
                "impact_cone": {"target": None, "direct": [], "transitive": [], "all": []},
                "reproved": reproved, "reused": [], "excluded_inputs": [],
                "match": {"kind": "bootstrap"}}

    current = root.read_current()
    if current is None:
        raise _DeriveFailure(WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH",
                                            "operation requires an active snapshot"), {})
    cur_snap = _load_snapshot(root, current["snapshot_sha256"])
    if cur_snap["policy_sha256"] != policy_sha:
        raise _DeriveFailure(WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                                            "current snapshot policy mismatch"), {})
    cur_lock = _load_lock_from_cache(root, cur_snap["lock_sha256"])
    target_symbol = proposal["target"]
    t_name, t_ver, t_export = parse_logical_symbol(target_symbol)
    direct, transitive, cone_all = _reverse_cone(cur_snap["edge_receipts"], target_symbol)
    cone_payload = {"target": target_symbol, "direct": direct,
                    "transitive": transitive, "all": cone_all}

    if op == "replace_body":
        bindings = {(b["name"], b["version"]): b for b in cur_snap["artifact_bindings"]}
        if (t_name, t_ver) not in bindings:
            raise _DeriveFailure(WorkspaceError("INVALID_REQUEST", "TARGET_NOT_IN_SNAPSHOT",
                                                f"target {target_symbol} not in current snapshot",
                                                symbol=target_symbol), {"impact_cone": cone_payload})
        pkg = _pkg_from_cache(root, bindings[(t_name, t_ver)])
        src_text = next(s["text"] for s in pkg["sources"] if s["path"] == pkg["node_source_path"])
        orig_prog = _parse(src_text)
        orig_node = next(n for n in orig_prog.nodes if n.name == pkg["node_name"])
        from .edit_algebra import _parse_body_lines
        from .ir import emit_l1
        cand_prog = copy.deepcopy(orig_prog)
        cand_node = next(n for n in cand_prog.nodes if n.name == pkg["node_name"])
        try:
            new_body, new_ret = _parse_body_lines(cand_node, list(proposal["change"]["body_lines"]),
                                                  proposal["change"]["ret"])
        except Exception as exc:
            raise _DeriveFailure(WorkspaceError("INVALID_REQUEST", "BODY_PARSE", str(exc)[:300]),
                                 {"impact_cone": cone_payload})
        cand_node.body, cand_node.ret_expr = new_body, new_ret
        cand_text = emit_l1(cand_prog)
        changed = _changed_fields(orig_prog, cand_prog, pkg["node_name"])
        task_like = {"valid_cases": [c for c in cases if c["kind"] == "reference"],
                     "regression_cases": [c for c in cases if c["kind"] == "regression"]}
        excluded = _excluded_inputs(orig_node, cand_node, task_like)
        if [c for c in changed if c != "target.BODY"]:
            raise _DeriveFailure(
                WorkspaceError("SCOPE_VIOLATION", "SCOPE_VIOLATION",
                               "boundary changed under replace_body: " + ";".join(changed),
                               symbol=target_symbol,
                               hint=json.dumps(excluded, sort_keys=True) if excluded else None),
                {"changed_fields": changed, "excluded_inputs": excluded,
                 "impact_cone": cone_payload})
        if set(proposal["affected_callers"]) != set(cone_all):
            raise _DeriveFailure(
                WorkspaceError("CONE_MISMATCH", "CONE_MISMATCH",
                               "declared affected_callers does not match computed cone",
                               symbol=target_symbol),
                {"changed_fields": changed, "impact_cone": cone_payload,
                 "expected_affected": cone_all,
                 "declared_affected": sorted(proposal["affected_callers"])})
        try:
            need_both_kinds()
        except WorkspaceError as exc:
            raise _DeriveFailure(exc, {"changed_fields": changed, "impact_cone": cone_payload})
        cand_lock, cand_lock_sha, cand_sha = derive_replace_body_candidate_lock(
            cur_lock, t_name, t_ver, cand_text)
        if cand_lock_sha != proposal["candidate_lock_sha256"]:
            raise _DeriveFailure(
                WorkspaceError("INVALID_REQUEST", "CANDIDATE_LOCK_MISMATCH",
                               "proposal candidate_lock_sha256 does not match derived candidate lock",
                               hint=f"derived={cand_lock_sha}"),
                {"changed_fields": changed, "impact_cone": cone_payload})
        ov = {"source_text": cand_text, "source_path": pkg["node_source_path"],
              "artifact_id": "local-sha256:" + cand_sha, "artifact_sha256": cand_sha}
        try:
            cand_snap, prog, _res, pkgs = _build_snapshot(
                root, cand_lock, cand_lock_sha, policy, policy_sha, policy_json,
                overrides={(t_name, t_ver): ov},
                base_preferred={(t_name, t_ver): bindings[(t_name, t_ver)]["artifact_sha256"]})
        except WorkspaceError as exc:
            raise _DeriveFailure(exc, {"changed_fields": changed, "impact_cone": cone_payload})
        executed = _execute_cases(prog, pkgs, cases)
        if any(not c["ok"] for c in executed):
            raise _DeriveFailure(WorkspaceError("CASE_MISMATCH", "CASE_MISMATCH",
                                                "candidate failed a case", symbol=target_symbol),
                                 {"changed_fields": changed, "impact_cone": cone_payload,
                                  "executed_cases": executed})
        reproved = [target_symbol] + cone_all
        reused = sorted(fr["symbol"] for fr in cand_snap["formal_results"]
                        if fr["symbol"] not in set(reproved))
        return {"candidate_snapshot": cand_snap, "candidate_lock": cand_lock,
                "candidate_lock_to_store": (cand_lock, cand_lock_sha), "prog": prog,
                "pkgs": pkgs, "executed_cases": executed, "changed_fields": changed,
                "impact_cone": cone_payload, "reproved": reproved, "reused": reused,
                "excluded_inputs": excluded,
                "candidate_artifact": {"key": (t_name, t_ver), "source_text": cand_text,
                                       "source_path": pkg["node_source_path"],
                                       "pkg": pkg, "artifact_sha256": cand_sha},
                "match": {"kind": "replace_body"}}

    # upgrade_package
    old_ver = proposal["change"]["old_version"]
    new_ver = proposal["change"]["new_version"]
    try:
        need_both_kinds()
    except WorkspaceError as exc:
        raise _DeriveFailure(exc, {"impact_cone": cone_payload})
    if set(proposal["affected_callers"]) != set(cone_all):
        raise _DeriveFailure(
            WorkspaceError("CONE_MISMATCH", "CONE_MISMATCH",
                           "declared affected_callers does not match computed cone",
                           symbol=target_symbol),
            {"impact_cone": cone_payload, "expected_affected": cone_all,
             "declared_affected": sorted(proposal["affected_callers"])})
    cur_bindings = {(b["name"], b["version"]): b for b in cur_snap["artifact_bindings"]}
    cand_lock_bindings = lock_by_key(lock)
    if (t_name, old_ver) not in cur_bindings or (t_name, new_ver) not in cand_lock_bindings:
        raise _DeriveFailure(WorkspaceError("INVALID_REQUEST", "UPGRADE_PACKAGE_NOT_FOUND",
                                            "old/new package binding not found", symbol=target_symbol),
                             {"impact_cone": cone_payload})
    old_pkg = _pkg_from_cache(root, cur_bindings[(t_name, old_ver)])
    try:
        new_pkg = _pkg_from_cache(root, cand_lock_bindings[(t_name, new_ver)])
    except Exception as exc:
        raise _DeriveFailure(WorkspaceError("INVALID_REQUEST", "UPGRADE_PACKAGE_NOT_FOUND", str(exc)[:300]),
                             {"impact_cone": cone_payload})
    try:
        upgrade_report = _check_upgrade_boundary(old_pkg, new_pkg, t_name)
    except WorkspaceError as exc:
        raise _DeriveFailure(exc, {"impact_cone": cone_payload,
                             "upgrade": getattr(exc, "upgrade_report", None)})
    cand_snap, prog, _res, pkgs = _build_snapshot(root, lock, proposal["candidate_lock_sha256"],
                                                  policy, policy_sha, policy_json)
    _d2, _t2, cand_cone = _reverse_cone(cand_snap["edge_receipts"],
                                        logical_symbol(t_name, new_ver, t_export))
    def _strip_ver(s):
        _mn, _mv, _me = parse_logical_symbol(s)
        return _mn + ":" + _me
    if {_strip_ver(s) for s in cand_cone} != {_strip_ver(s) for s in cone_all}:
        raise _DeriveFailure(WorkspaceError("CONE_MISMATCH", "CONE_MISMATCH",
                                            "candidate cone does not correspond to current cone",
                                            symbol=target_symbol),
                             {"impact_cone": cone_payload, "candidate_cone": cand_cone})
    executed = _execute_cases(prog, pkgs, cases)
    if any(not c["ok"] for c in executed):
        raise _DeriveFailure(WorkspaceError("CASE_MISMATCH", "CASE_MISMATCH",
                                            "candidate failed a case", symbol=target_symbol),
                             {"impact_cone": cone_payload, "upgrade": upgrade_report,
                              "executed_cases": executed})
    reproved = sorted({logical_symbol(t_name, new_ver, e.lstrip("#"))
                       for e in new_pkg["manifest"]["exports"]} | set(cand_cone))
    reused = sorted(fr["symbol"] for fr in cand_snap["formal_results"]
                    if fr["symbol"] not in set(reproved))
    return {"candidate_snapshot": cand_snap, "candidate_lock": lock,
            "candidate_lock_to_store": None, "prog": prog, "pkgs": pkgs,
            "executed_cases": executed, "changed_fields": [],
            "impact_cone": cone_payload, "reproved": reproved, "reused": reused,
            "excluded_inputs": [], "upgrade": upgrade_report,
            "match": {"kind": "upgrade_package"}}


def lock_by_key(lock):
    return {(p["name"], p["version"]): p for p in lock["packages"]}


def _plan_object(proposal, authorization, policy_sha, derived):
    cand = derived["candidate_snapshot"]
    plan = {
        "schema": SCHEMA_PLAN,
        "proposal": proposal,
        "proposal_sha256": obj_sha256(proposal),
        "expected_current": proposal["expected_current"],
        "authorization_sha256": obj_sha256(authorization),
        "policy_sha256": policy_sha,
        "candidate_lock_sha256": proposal["candidate_lock_sha256"],
        "candidate_snapshot_sha256": cand["snapshot_sha256"],
        "scope": proposal["scope"],
        "operation": proposal["operation"],
        "target": proposal["target"],
        "impact_cone": derived["impact_cone"],
        "reproved": derived["reproved"],
        "reused": derived["reused"],
        "executed_cases": derived["executed_cases"],
        "excluded_inputs": derived.get("excluded_inputs", []),
        "status": "PREVIEW_ACCEPTED",
    }
    if "upgrade" in derived:
        plan["upgrade"] = derived["upgrade"]
    return plan


def _load_proposal_auth(proposal_path, authorization_path, policy_path):
    policy, policy_sha = _load_policy(policy_path)
    policy_json = strict_loads(Path(policy_path).read_bytes())
    pp = Path(proposal_path)
    if not pp.is_file():
        raise WorkspaceError("INVALID_REQUEST", "PROPOSAL_NOT_FOUND", f"proposal not found: {proposal_path}")
    proposal = _validate_proposal(strict_loads(pp.read_bytes()))
    ap = Path(authorization_path)
    if not ap.is_file():
        raise WorkspaceError("INVALID_REQUEST", "AUTHORIZATION_NOT_FOUND",
                             f"authorization not found: {authorization_path}")
    authorization = _validate_authorization(strict_loads(ap.read_bytes()))
    # Authorization bindings (order: proposal digest, revision, policy, scope).
    if authorization["proposal_sha256"] != obj_sha256(proposal):
        raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                             "authorization proposal_sha256 does not match proposal")
    if authorization["expected_current"] != proposal["expected_current"]:
        raise WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH",
                             "authorization expected_current does not match proposal")
    if authorization["policy_sha256"] != policy_sha:
        raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                             "authorization policy_sha256 does not match policy file")
    if authorization["allowed_scope"] != proposal["scope"]:
        raise WorkspaceError("SCOPE_VIOLATION", "SCOPE_VIOLATION",
                             "authorization allowed_scope does not match proposal scope")
    return proposal, authorization, policy, policy_sha, policy_json


def op_preview(root_dir: str, proposal_path: str, authorization_path: str,
               policy_path: str, output_path: str):
    root = _Root(root_dir)
    try:
        out = Path(output_path)
        if out.exists():
            raise WorkspaceError("INVALID_REQUEST", "OUTPUT_EXISTS", f"plan output already exists: {output_path}")
        proposal, authorization, policy, policy_sha, policy_json = \
            _load_proposal_auth(proposal_path, authorization_path, policy_path)
        root.ensure()
        observed = root.token()
        if proposal["expected_current"] != observed:
            raise WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH",
                                 f"expected_current {proposal['expected_current']} != observed {observed}")
        try:
            derived = _derive_preview(root, proposal, policy, policy_sha, policy_json)
        except _DeriveFailure as df:
            return (make_result("preview", df.err.status, subject=proposal["target"],
                                diagnostic=_diag(df.err), result=df.payload),
                    STATUS_RC[df.err.status])
        if derived.get("candidate_lock_to_store"):
            lock_obj, lock_sha = derived["candidate_lock_to_store"]
            cache_path = root.locks / f"{lock_sha}.json"
            if cache_path.is_file() and cache_path.read_bytes() != canonical_bytes(lock_obj):
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "cached candidate lock differs")
            _write_bytes_sync(cache_path, canonical_bytes(lock_obj))
            _fsync_dir(root.locks)
        plan = _plan_object(proposal, authorization, policy_sha, derived)
        _write_bytes_sync(out, canonical_bytes(plan))
        payload = {"proposal_sha256": plan["proposal_sha256"],
                   "candidate_lock_sha256": plan["candidate_lock_sha256"],
                   "candidate_snapshot_sha256": plan["candidate_snapshot_sha256"],
                   "impact_cone": derived["impact_cone"], "reproved": derived["reproved"],
                   "reused": derived["reused"], "executed_cases": derived["executed_cases"],
                   "excluded_inputs": derived.get("excluded_inputs", []),
                   "plan": str(output_path)}
        if "upgrade" in derived:
            payload["upgrade"] = derived["upgrade"]
        return make_result("preview", "PREVIEW_ACCEPTED", subject=proposal["target"],
                           result=payload), 0
    except WorkspaceError as exc:
        return _fail("preview", exc)


_before_pointer_hook = None


def _atomic_pointer_replace(root: _Root, current_obj: dict):
    global _before_pointer_hook
    tmp = root.root / f".current-{os.getpid()}.tmp"
    _write_bytes_sync(tmp, canonical_bytes(current_obj))
    try:
        if _before_pointer_hook is not None:
            _before_pointer_hook()
        os.rename(tmp, root.current_path)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise
    _fsync_dir(root.root)


def _store_candidate_artifact(root: _Root, cand_art) -> dict:
    pkg = cand_art["pkg"]
    sha = cand_art["artifact_sha256"]
    adir = root.artifacts / sha
    binding = {"name": pkg["name"], "version": pkg["version"],
               "artifact_id": "local-sha256:" + sha, "artifact_sha256": sha,
               "manifest_sha256": sha256_hex(pkg["manifest_canonical"]),
               "sources": [{"path": s["path"],
                            "sha256": sha256_hex((cand_art["source_text"] if s["path"] == cand_art["source_path"]
                                                   else s["text"]).encode("utf-8"))}
                           for s in pkg["sources"]],
               "exports": pkg["manifest"]["exports"], "imports": pkg["manifest"]["imports"]}
    if (adir / "meta.json").is_file():
        prev = strict_loads((adir / "meta.json").read_bytes())
        if prev != binding:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 "candidate artifact address reused with different binding")
        return binding
    _write_bytes_sync(adir / "manifest.json", pkg["manifest_canonical"])
    _write_bytes_sync(adir / "artifact.bin", cand_art["source_text"].encode("utf-8"))
    for s in pkg["sources"]:
        body = cand_art["source_text"] if s["path"] == cand_art["source_path"] else s["text"]
        _write_bytes_sync(adir / "sources" / s["path"], body.encode("utf-8"))
    _write_bytes_sync(adir / "meta.json", canonical_bytes(binding))
    _fsync_dir(adir)
    _fsync_dir(root.artifacts)
    return binding


def op_apply(root_dir: str, plan_path: str, authorization_path: str,
             policy_path: str, expected_current: str):
    root = _Root(root_dir)
    lock_fd = None
    try:
        plan_path_obj = Path(plan_path)
        if not plan_path_obj.is_file():
            raise WorkspaceError("INVALID_REQUEST", "PLAN_NOT_FOUND", f"plan not found: {plan_path}")
        loaded_plan = _closed(strict_loads(plan_path_obj.read_bytes()),
                              {"schema", "proposal", "proposal_sha256", "expected_current",
                               "authorization_sha256", "policy_sha256", "candidate_lock_sha256",
                               "candidate_snapshot_sha256", "scope", "operation", "target",
                               "impact_cone", "reproved", "reused", "executed_cases",
                               "excluded_inputs", "status", "upgrade"},
                              {"schema", "proposal", "proposal_sha256", "expected_current",
                               "authorization_sha256", "policy_sha256", "candidate_lock_sha256",
                               "candidate_snapshot_sha256", "scope", "operation", "target",
                               "impact_cone", "reproved", "reused", "executed_cases",
                               "excluded_inputs", "status"}, "plan")
        if loaded_plan["schema"] != SCHEMA_PLAN or loaded_plan["status"] != "PREVIEW_ACCEPTED":
            raise WorkspaceError("INVALID_REQUEST", "BAD_PLAN", "plan schema/status invalid")
        proposal = _validate_proposal(loaded_plan["proposal"])
        # Authorization file is rechecked against the proposal inside the loader;
        # the plan's recorded authorization digest must also match that file.
        _p2, authorization, policy, policy_sha, policy_json = \
            _load_proposal_auth_from_obj(proposal, authorization_path, policy_path)
        if _p2 != proposal:
            raise WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH", "proposal in plan diverged")
        if obj_sha256(authorization) != loaded_plan["authorization_sha256"]:
            raise WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH",
                                 "authorization digest diverged from plan")
        if policy_sha != loaded_plan["policy_sha256"]:
            raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH", "policy diverged from plan")
        root.ensure()
        lock_fd = os.open(str(root.writer_lock), os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        observed = root.token()
        if expected_current != observed or proposal["expected_current"] != observed:
            raise WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH",
                                 f"expected_current {expected_current} != observed {observed}")
        try:
            derived = _derive_preview(root, proposal, policy, policy_sha, policy_json)
        except _DeriveFailure as df:
            raise df.err
        re_plan = _plan_object(proposal, authorization, policy_sha, derived)
        if re_plan != loaded_plan:
            raise WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH",
                                 "rederived plan diverges from stored plan")
        cand_art = derived.get("candidate_artifact")
        if cand_art is not None:
            _store_candidate_artifact(root, cand_art)
        if derived.get("candidate_lock_to_store"):
            lock_obj, lock_sha = derived["candidate_lock_to_store"]
            _write_bytes_sync(root.locks / f"{lock_sha}.json", canonical_bytes(lock_obj))
        cand_snap = derived["candidate_snapshot"]
        _store_snapshot(root, cand_snap)
        current = root.read_current()
        new_current = {"schema": SCHEMA_CURRENT,
                       "generation": (current["generation"] + 1) if current else 1,
                       "snapshot_sha256": cand_snap["snapshot_sha256"],
                       "previous_snapshot_sha256": current["snapshot_sha256"] if current else None}
        try:
            _atomic_pointer_replace(root, new_current)
        except WorkspaceError:
            raise
        except Exception as exc:
            raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED", str(exc)[:400])
        return make_result("apply", "APPLIED", subject=cand_snap["snapshot_sha256"],
                           result={"generation": new_current["generation"],
                                   "snapshot_sha256": new_current["snapshot_sha256"],
                                   "previous_snapshot_sha256": new_current["previous_snapshot_sha256"],
                                   "token": f"{new_current['generation']}:{new_current['snapshot_sha256']}"}), 0
    except WorkspaceError as exc:
        return _fail("apply", exc)
    finally:
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
                os.close(lock_fd)
            except OSError:
                pass


def _load_proposal_auth_from_obj(proposal, authorization_path, policy_path):
    """Reload policy+authorization for an already-parsed proposal object."""
    policy, policy_sha = _load_policy(policy_path)
    policy_json = strict_loads(Path(policy_path).read_bytes())
    ap = Path(authorization_path)
    if not ap.is_file():
        raise WorkspaceError("INVALID_REQUEST", "AUTHORIZATION_NOT_FOUND",
                             f"authorization not found: {authorization_path}")
    authorization = _validate_authorization(strict_loads(ap.read_bytes()))
    if authorization["proposal_sha256"] != obj_sha256(proposal):
        raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                             "authorization proposal_sha256 does not match proposal")
    if authorization["expected_current"] != proposal["expected_current"]:
        raise WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH",
                             "authorization expected_current does not match proposal")
    if authorization["policy_sha256"] != policy_sha:
        raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                             "authorization policy_sha256 does not match policy file")
    if authorization["allowed_scope"] != proposal["scope"]:
        raise WorkspaceError("SCOPE_VIOLATION", "SCOPE_VIOLATION",
                             "authorization allowed_scope does not match proposal scope")
    return proposal, authorization, policy, policy_sha, policy_json


def op_rollback(root_dir: str, snapshot_sha: str, policy_path: str, expected_current: str):
    root = _Root(root_dir)
    lock_fd = None
    try:
        policy, policy_sha = _load_policy(policy_path)
        policy_json = strict_loads(Path(policy_path).read_bytes())
        root.ensure()
        lock_fd = os.open(str(root.writer_lock), os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        observed = root.token()
        if expected_current != observed:
            raise WorkspaceError("REVISION_MISMATCH", "REVISION_MISMATCH",
                                 f"expected_current {expected_current} != observed {observed}")
        snap = _load_snapshot(root, snapshot_sha)
        if snap["policy_sha256"] != policy_sha:
            raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                                 "snapshot policy does not match policy file")
        lock = _load_lock_from_cache(root, snap["lock_sha256"])
        rebuilt, _p, _r, _pkgs = _build_snapshot(root, lock, snap["lock_sha256"],
                                                 policy, policy_sha, policy_json)
        if rebuilt["snapshot_sha256"] != snapshot_sha:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 "rebuilt snapshot differs from stored snapshot")
        current = root.read_current()
        new_current = {"schema": SCHEMA_CURRENT,
                       "generation": (current["generation"] + 1) if current else 1,
                       "snapshot_sha256": snapshot_sha,
                       "previous_snapshot_sha256": current["snapshot_sha256"] if current else None}
        try:
            _atomic_pointer_replace(root, new_current)
        except WorkspaceError:
            raise
        except Exception as exc:
            raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED", str(exc)[:400])
        return make_result("rollback", "ROLLED_BACK", subject=snapshot_sha,
                           result={"generation": new_current["generation"],
                                   "snapshot_sha256": snapshot_sha,
                                   "previous_snapshot_sha256": new_current["previous_snapshot_sha256"],
                                   "token": f"{new_current['generation']}:{snapshot_sha}"}), 0
    except WorkspaceError as exc:
        return _fail("rollback", exc)
    finally:
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
                os.close(lock_fd)
            except OSError:
                pass


