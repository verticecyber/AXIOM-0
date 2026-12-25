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
import contextvars
import copy
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .oracle_contracts import LIMITS, PROFILE_DENIED_OPS, SOLVER_CONFIG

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
    """Project root from --root; state lives under .axiom/workspace/."""

    def __init__(self, root: str):
        self.project = Path(root)
        self.root = self.project / ".axiom" / "workspace"
        self.artifacts = self.root / "artifacts"
        self.locks = self.root / "locks"
        self.snapshots = self.root / "snapshots"
        self.manifests = self.root / "manifests"
        self.history = self.root / "history"
        self.current_path = self.root / "current.json"
        self.history_path = self.root / "history.json"
        self.writer_lock = self.root / "writer.lock"

    def ensure(self):
        for d in (self.artifacts, self.locks, self.snapshots, self.manifests, self.history):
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
    except OSError as exc:
        raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                             f"fsync failed for {path}: {exc}")


def _write_bytes_sync(path: Path, data: bytes):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:
        raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                             f"write failed for {path}: {exc}")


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
    try:
        manifest = _validate_package_manifest(strict_loads((adir / "manifest.json").read_bytes()))
    except OSError as exc:
        raise WorkspaceError("OFFLINE_MISSING", "ARTIFACT_MISSING",
                             "cached manifest unreadable: " + str(exc))
    sources = []
    for rel in manifest["sources"]:
        try:
            text = (adir / "sources" / rel).read_text(encoding="utf-8")
        except OSError as exc:
            raise WorkspaceError("OFFLINE_MISSING", "ARTIFACT_MISSING",
                                 "cached source unreadable: " + rel + ": " + str(exc))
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


def _call_sites(prog, pkgs):
    scoped_to_symbol = {}
    scoped_to_pkg = {}
    for (name, ver), pkg in pkgs.items():
        scoped = _scoped_name(name, ver, pkg["node_name"])
        symbols = sorted(logical_symbol(name, ver, e.lstrip("#"))
                         for e in pkg["manifest"]["exports"])
        scoped_to_symbol[scoped] = symbols[0] if symbols else logical_symbol(name, ver, pkg["node_name"].lstrip("#"))
        scoped_to_pkg[scoped] = pkg
    sites = []
    for node in prog.nodes:
        caller_pkg = scoped_to_pkg.get(node.name)
        for idx, ins in enumerate(node.body or []):
            if ins.op != "CALL":
                continue
            callee = (ins.args or "").strip().split(None, 1)[0] if (ins.args or "").strip() else ""
            alias = None
            if caller_pkg is not None:
                for a in sorted(caller_pkg["manifest"]["imports"]):
                    ref = caller_pkg["manifest"]["imports"][a]
                    dep = pkgs.get((ref["package"], ref["version"]))
                    if dep is not None and _scoped_name(dep["name"], dep["version"], dep["node_name"]) == callee:
                        alias = a
                        break
            sites.append({
                "caller_symbol": scoped_to_symbol.get(node.name),
                "callee_symbol": scoped_to_symbol.get(callee),
                "caller_node": node.name, "callee_node": callee,
                "reg": ins.reg, "body_index": idx,
                "call_index": sum(1 for prior in node.body[:idx] if prior.op == "CALL"),
                "alias": alias})
    return sites


def _raise_proof_failure(node, res, call_records, sites=None):
    delta = res.delta_report or ""
    m_stage = re.search(r"STAGE:\s*(\S+)", delta)
    stage = m_stage.group(1) if m_stage else ""
    m_viol = re.search(r"VIOLATED:\s*(.+)", delta)
    violated = m_viol.group(1).strip() if m_viol else ""
    wit = _witness_of(delta)
    st = str(res.status)
    if stage == "SMT_NODE_CALL_PRE_CHECK" or stage == "SMT_ASSUME_GUARANTEE_TIER_CHECK":
        site = next((r for r in call_records
                     if r.get("caller") == node.name and r.get("result") == "sat"), None)
        edge = {"caller": node.name, "callee": site.get("callee") if site else None,
                "reg": site.get("reg") if site else None,
                "body_index": site.get("body_index") if site else None}
        if site is not None and sites:
            meta = next((s for s in sites if s["caller_node"] == site["caller"]
                         and s["reg"] == site["reg"] and s["callee_node"] == site["callee"]), None)
            if meta is not None:
                edge.update({"caller_symbol": meta["caller_symbol"],
                             "callee_symbol": meta["callee_symbol"], "alias": meta["alias"]})
        raise WorkspaceError(
            "CALL_PRE_UNPROVED", "CALL_PRE_UNPROVED",
            "callee PRE refuted at CALL site " + node.name + " reg " + str(edge.get("reg")) +
            " clause " + str(site.get("clause") if site else violated) + ": " + st,
            symbol=node.name, edge=edge,
            witness=(site.get("witness") if site else None) or wit)
    if st == "UNKNOWN_TIMEOUT" or stage in ("SMT_TIMEOUT_FAIL_CLOSED", "SMT_UNKNOWN_FAIL_CLOSED"):
        raise WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN",
                             node.name + ": " + (violated or st), symbol=node.name, witness=wit)
    if stage == "SMT_SPEC_CHECK":
        if violated.startswith("POST"):
            raise WorkspaceError("INVALID_REQUEST", "POST_UNPROVED",
                                 node.name + " " + violated, symbol=node.name, witness=wit)
        if violated.startswith("TEST"):
            raise WorkspaceError("CASE_MISMATCH", "TEST_VECTOR_FAILED",
                                 node.name + " " + violated, symbol=node.name, witness=wit)
        raise WorkspaceError("INVALID_REQUEST", "PROOF_FAILED",
                             node.name + " " + (violated or delta[:200]), symbol=node.name, witness=wit)
    if stage == "VACUOUS_PRE_REJECTED":
        raise WorkspaceError("INVALID_REQUEST", "VACUOUS_PRE",
                             node.name + " PRE is unsatisfiable", symbol=node.name)
    if stage == "VACUOUS_PATH_REJECTED":
        raise WorkspaceError("INVALID_REQUEST", "VACUOUS_PATH",
                             node.name + " has no feasible normal exit", symbol=node.name)
    if stage.startswith("MISSING_POST"):
        raise WorkspaceError("INVALID_REQUEST", "MISSING_POST",
                             node.name + ": " + (violated or stage), symbol=node.name)
    raise WorkspaceError("INVALID_REQUEST", "PROOF_FAILED",
                         node.name + " " + st + " " + stage + ": " + (violated or delta[:200]),
                         symbol=node.name, witness=wit)


def _verify_linked_inprocess(linked_text: str, policy, reuse_map=None, sites=None):
    import types as _types
    from .smt_verifier import (CALL_SITE_SINK, ORACLE_OBLIGATION_SINK,
                               _topological_node_order, verify_node_smt)
    from .static_analyzer import analyze_program_static
    prog = _parse(linked_text)
    errs = analyze_program_static(prog, policy=policy)
    if errs:
        raise WorkspaceError("INVALID_REQUEST", "STATIC_FAILED", errs[0][:400])
    type_map = {t.name: t for t in prog.types}
    node_map = {n.name: n for n in prog.nodes}
    proved = set(reuse_map or {})
    results = {}
    solver_calls = []
    call_sink = {"records": []}
    cs_token = CALL_SITE_SINK.set(call_sink)
    try:
        for node in _topological_node_order(prog.nodes):
            if reuse_map and node.name in reuse_map:
                old = reuse_map[node.name]
                ev = old.get("evidence") or {}
                carried = _types.SimpleNamespace(
                    node_name=node.name, node_hash=old.get("node_hash"),
                    engine=ev.get("engine") or "carried",
                    status="PROVED",
                    obligations_checked=int(ev.get("obligations") or 0),
                    delta_report=None, smtlib2_script="",
                    proof_tier="SMT_PROVED",
                    evidence=_types.SimpleNamespace(
                        engine=ev.get("evidence_engine") or ev.get("engine"),
                        obligations=int(ev.get("evidence_obligations") or ev.get("obligations") or 0),
                        proof_kind=ev.get("evidence_kind") or "node",
                        subject_digest=ev.get("evidence_subject") or old.get("node_hash")),
                    _carried=True, carried_record=old)
                results[node.name] = carried
                continue
            sink = {"records": [], "node": node.name, "config": dict(SOLVER_CONFIG)}
            token = ORACLE_OBLIGATION_SINK.set(sink)
            try:
                res = verify_node_smt(node, {}, type_map, node_map, {}, "@node",
                                      profile=prog.profile, proved_nodes=proved)
            finally:
                ORACLE_OBLIGATION_SINK.reset(token)
            solver_calls.append(node.name)
            results[node.name] = res
            if _is_formal(res):
                proved.add(node.name)
                continue
            _raise_proof_failure(node, res, call_sink["records"], sites)
    finally:
        CALL_SITE_SINK.reset(cs_token)
    return prog, results, solver_calls, call_sink["records"]


_MONOTONIC = time.monotonic
_DEADLINE: contextvars.ContextVar = contextvars.ContextVar(
    "axiom_f40_proof_deadline", default=None)


def _begin_proof_deadline():
    _DEADLINE.set(_MONOTONIC() + float(LIMITS["wall_timeout_s"]))


def _deadline_remaining() -> float:
    dl = _DEADLINE.get()
    if dl is None:
        _begin_proof_deadline()
        dl = _DEADLINE.get()
    return dl - _MONOTONIC()


def _policy_to_dict(policy):
    if policy is None:
        return None
    return {"version": 1,
            "caps": {k: {"allow": list(v.get("allow", [])), "deny": list(v.get("deny", []))}
                     for k, v in sorted((policy.caps or {}).items())},
            "gate": {"min_confidence_bps": policy.min_confidence_bps,
                     "required_bounds": list(policy.required_bounds),
                     "max_declassify_width": policy.max_declassify_width},
            "architect_did": policy.architect_did}


def _assured_formal(res) -> bool:
    if res is None:
        return False
    if getattr(res, "_carried", False):
        return True
    if getattr(res, "_worker_validated", False):
        ev = getattr(res, "evidence", None)
        return (str(res.status) == "PROVED" and ev is not None
                and int(getattr(ev, "obligations", 0) or 0) > 0
                and getattr(ev, "proof_kind", None) == "node"
                and getattr(ev, "subject_digest", None) == res.node_hash)
    return _is_formal(res)


def _run_worker_envelope(envelope):
    _digest = obj_sha256({k: v for k, v in envelope.items() if k != "_request_sha256"})
    envelope = {**envelope, "_request_sha256": _digest}
    env_bytes = canonical_bytes(envelope)
    if len(env_bytes) > LIMITS["envelope_bytes"]:
        raise WorkspaceError("INCONCLUSIVE", "WORKER_ENVELOPE_TOO_LARGE",
                             f"worker envelope exceeds {LIMITS["envelope_bytes"]} bytes")
    _remaining = _deadline_remaining()
    if _remaining <= 0:
        raise WorkspaceError("INCONCLUSIVE", "WORKER_TIMEOUT",
                             "aggregate proof deadline exhausted before worker spawn")
    wall = min(float(LIMITS["wall_timeout_s"]), _remaining)
    argv = [sys.executable, "-B", "-m", "axiomc.workspace_worker"]
    repo_root = str(Path(__file__).resolve().parent.parent)
    with tempfile.TemporaryDirectory(prefix="axiom_f40_worker_") as td:
        env = {"PATH": os.environ.get("PATH", ""), "TMPDIR": td,
               "PYTHONHASHSEED": "0", "AXIOM_WORKSPACE_WORKER": "1",
               "PYTHONPATH": repo_root}
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, cwd=td, env=env)
            try:
                out, _err = proc.communicate(input=env_bytes, timeout=wall)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.communicate(timeout=2)
                except Exception:
                    pass
                raise WorkspaceError("INCONCLUSIVE", "WORKER_TIMEOUT",
                                     f"worker exceeded cumulative wall deadline {wall}s and was killed")
        except WorkspaceError:
            raise
        except OSError as exc:
            raise WorkspaceError("INFRA_ERROR", "WORKER_SPAWN_FAILED", str(exc))
    if len(out or b"") > LIMITS["result_bytes"]:
        raise WorkspaceError("INCONCLUSIVE", "WORKER_RESULT_TOO_LARGE",
                             f"worker result exceeds {LIMITS["result_bytes"]} bytes")
    if proc.returncode != 0:
        raise WorkspaceError("INFRA_ERROR", "WORKER_FAILED", f"worker exited rc={proc.returncode}")
    try:
        resp = json.loads((out or b"").decode("utf-8"))
    except Exception:
        raise WorkspaceError("INFRA_ERROR", "WORKER_BAD_JSON", "worker stdout was not one JSON result")
    if not isinstance(resp, dict) or resp.get("schema") != "axiom.workspace.worker.v1" or resp.get("kind") != envelope.get("kind"):
        raise WorkspaceError("INFRA_ERROR", "WORKER_BAD_RESULT", "worker response schema/kind binding invalid")
    if resp.get("request_sha256") != _digest:
        raise WorkspaceError("INFRA_ERROR", "WORKER_RESPONSE_INVALID",
                             "worker response request digest mismatch")
    return resp


def _raise_worker_error(resp):
    err = resp.get("error") or {}
    status = err.get("status") if isinstance(err, dict) else None
    if status not in STATUS_RC:
        status = "INFRA_ERROR"
    raise WorkspaceError(status, err.get("code") or "WORKER_FAILED",
                         err.get("cause") or "worker failed",
                         symbol=err.get("symbol"), edge=err.get("edge"),
                         witness=err.get("witness"))


def _verify_linked(linked_text, policy, reuse_map=None, sites=None, policy_json=None):
    import types as _types
    if os.environ.get("AXIOM_WORKSPACE_WORKER") == "1":
        return _verify_linked_inprocess(linked_text, policy, reuse_map=reuse_map, sites=sites)
    envelope = {"schema": "axiom.workspace.worker.v1", "kind": "verify",
                "source": linked_text,
                "policy": policy_json if policy_json is not None else _policy_to_dict(policy),
                "reuse_map": reuse_map or {}, "sites": sites or []}
    resp = _run_worker_envelope(envelope)
    if resp.get("ok") is not True:
        _raise_worker_error(resp)
    prog = _parse(linked_text)
    expected_nodes = [n.name for n in prog.nodes]
    results_raw = resp.get("results")
    solver_calls = resp.get("solver_calls")
    call_records = resp.get("call_records")

    def _invalid(cause):
        raise WorkspaceError("INFRA_ERROR", "WORKER_RESPONSE_INVALID", cause)

    if not isinstance(results_raw, dict) or set(results_raw) != set(expected_nodes):
        _invalid("worker results node set mismatch")
    from .smt_verifier import _topological_node_order
    topo = [n.name for n in _topological_node_order(prog.nodes)]
    expected_solver = [n for n in topo if n not in (reuse_map or {})]
    if solver_calls != expected_solver:
        _invalid("worker solver_calls mismatch")
    if not isinstance(call_records, list):
        _invalid("worker call_records not a list")
    nodes_by_name = {n.name: n for n in prog.nodes}
    for site in (sites or []):
        callee = nodes_by_name.get(site["callee_node"])
        pre = list(callee.spec.pre) if callee is not None else []
        recs = [r for r in call_records
                if r.get("caller") == site["caller_node"] and r.get("reg") == site["reg"]
                and r.get("call_index") == site["call_index"]]
        clauses = [r for r in recs if r.get("result") != "visited"]
        if pre:
            if recs and not clauses:
                _invalid("site visited but no PRE clause records: " + site["caller_node"] + " " + site["reg"])
            if clauses:
                texts = [r.get("clause") for r in clauses]
                if len(texts) % len(pre) != 0 or texts != pre * (len(texts) // len(pre)):
                    _invalid("site clause sequence mismatch: " + site["reg"])
                for r in clauses:
                    par = r.get("params") or {}
                    if par.get("logic") != "QF_BV" or int(par.get("random_seed", -1)) != 0 or int(par.get("rlimit", -1)) != 1000000 or int(par.get("timeout_ms", 999999)) > 3000:
                        _invalid("worker clause params do not match frozen solver config")
        elif clauses:
            _invalid("clause records for site with empty callee PRE")
    results = {}
    for scoped in expected_nodes:
        rec = results_raw[scoped]
        if not isinstance(rec, dict) or rec.get("status") != "PROVED" or not rec.get("node_hash"):
            _invalid("worker result not PROVED for " + scoped)
        ev = rec.get("evidence") or {}
        if ev.get("evidence_kind") != "node" or ev.get("evidence_subject") != rec.get("node_hash") or int(ev.get("evidence_obligations") or 0) <= 0:
            _invalid("worker evidence binding invalid for " + scoped)
        carried = bool(rec.get("carried"))
        results[scoped] = _types.SimpleNamespace(
            node_name=scoped, node_hash=rec["node_hash"], engine=rec.get("engine"),
            status=rec.get("status"), obligations_checked=int(rec.get("obligations_checked") or 0),
            delta_report=None, smtlib2_script=rec.get("smtlib2_script") or "",
            proof_tier="SMT_PROVED",
            evidence=_types.SimpleNamespace(
                engine=ev.get("evidence_engine") or ev.get("engine"),
                obligations=int(ev.get("evidence_obligations") or 0),
                proof_kind=ev.get("evidence_kind"),
                subject_digest=ev.get("evidence_subject")),
            _worker_validated=True, _carried=carried,
            carried_record=(reuse_map or {}).get(scoped) if carried else None)
    return prog, results, list(solver_calls), call_records


def _prove_linked(linked_text: str, policy):
    prog, results, _calls, _records = _verify_linked(linked_text, policy)
    return prog, results


def _canonical_script_digest(script: str) -> str:
    asserts = sorted(ln.strip() for ln in (script or "").splitlines()
                     if ln.strip().startswith("(assert"))
    mapping = {}

    def _repl(m):
        tok = m.group(0)
        if tok not in mapping:
            mapping[tok] = f"k!{len(mapping)}"
        return mapping[tok]

    norm = [re.sub(r"[A-Za-z_][A-Za-z0-9_]*!\d+", _repl, ln) for ln in asserts]
    return sha256_hex((chr(10).join(norm)).encode("utf-8"))


def _evidence_record(res) -> dict:
    script_sha = _canonical_script_digest(res.smtlib2_script or "")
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
    _begin_proof_deadline()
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


def _load_stored_workspace_manifest(root: _Root, manifest_sha: str) -> dict:
    path = root.manifests / (manifest_sha + ".json")
    if not path.is_file():
        raise WorkspaceError("IDENTITY_MISMATCH", "CANONICAL_MANIFEST_MISSING",
                             "canonical workspace manifest not in cache for lock " + manifest_sha[:12] + " (incomplete cache evidence)")
    manifest = _validate_workspace_manifest(strict_loads(path.read_bytes()))
    if obj_sha256(manifest) != manifest_sha:
        raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                             "stored canonical workspace manifest hash mismatch")
    return manifest

def _install_bytes_staged(path: Path, data: bytes):
    """Install ``data`` at ``path`` without ever replacing existing bytes.

    The bytes are staged exclusively in the same directory, synced, and
    hard-linked into place: link(2) fails atomically when the address was
    published concurrently, so a racing writer's bytes are never
    overwritten (rename(2) would silently replace them). The caller owns
    verifying the winner's bytes by readback.
    """
    staging = path.parent / (".staging-" + path.name + "-" + str(os.getpid())
                             + "-" + os.urandom(8).hex() + ".tmp")
    try:
        _write_bytes_sync(staging, data)
        try:
            os.link(staging, path)
        except FileExistsError:
            pass  # concurrent winner published first; caller verifies bytes
        except OSError as exc:
            raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                                 f"immutable install failed for {path}: {exc}")
        _fsync_dir(path.parent)
    finally:
        if staging.exists():
            try:
                staging.unlink()
            except OSError:
                pass


def _store_immutable_bytes(path: Path, data: bytes, code: str = "IDENTITY_MISMATCH"):
    """Admit bytes at an immutable content address.

    Identical existing bytes are idempotent; different, invalid or
    truncated bytes at the same address refuse with the given code and
    are preserved byte for byte. Readers therefore only ever observe
    absence or the complete canonical content.
    """
    if path.is_file():
        if path.read_bytes() != data:
            raise WorkspaceError("IDENTITY_MISMATCH", code,
                                 f"immutable address already exists with different bytes: {path}")
        # Existing identical bytes do not prove an earlier attempt
        # completed its directory sync; confirm durability explicitly
        # before the transaction references this entry.
        _fsync_dir(path.parent)
        return
    _install_bytes_staged(path, data)
    if not path.is_file() or path.read_bytes() != data:
        raise WorkspaceError("IDENTITY_MISMATCH", code,
                             f"immutable install readback mismatch: {path}")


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
        _store_immutable_bytes(root.locks / f"{lock_sha}.json", canonical_bytes(lock), "LOCK_BYTES_DIVERGED")
        _mpath = root.manifests / (lock["manifest_sha256"] + ".json")
        _store_immutable_bytes(_mpath, canonical_bytes(manifest), "IDENTITY_MISMATCH")
        _write_bytes_sync(out, canonical_bytes(lock))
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
                    policy_json, overrides=None, verify: bool = True,
                    reuse_snapshot=None, reprove_symbols=None, base_preferred=None):
    """Build (in memory) a snapshot object from a lock.

    The lock is never trusted as its own root set: roots, packages and
    dependency edges are rederived from the canonical workspace manifest
    stored by the lock step and from the verified artifact manifests,
    then compared exactly with the lock. Edge receipts come from the
    linked CALL sites, not from the lock edge list.

    overrides: {(name,version): {"source_text": str, "source_path": str,
    "artifact_id": str, "artifact_sha256": str}} for edited artifacts.
    reuse_snapshot/reprove_symbols: formal results for symbols outside
    reprove_symbols are carried over without solver work when their
    node hash is unchanged and their call-site receipts exist in the
    new format; everything else is re-proved here.
    """
    overrides = overrides or {}
    reprove_symbols = set(reprove_symbols or set())
    stored_manifest = _load_stored_workspace_manifest(root, lock["manifest_sha256"])
    if stored_manifest["policy_sha256"] != lock["policy_sha256"]:
        raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                             "lock policy does not match canonical workspace manifest")
    seeds = [(r["name"], r["version"]) for r in stored_manifest["roots"]]
    preferred = {(p["name"], p["version"]): p["artifact_sha256"] for p in lock["packages"]}
    if base_preferred:
        preferred.update(base_preferred)
    pkgs = _resolve_closure(root, seeds, preferred=preferred)
    lock_by_key = {(p["name"], p["version"]): p for p in lock["packages"]}
    if len(lock["packages"]) != len(lock_by_key) or set(lock_by_key) != set(pkgs):
        raise WorkspaceError(
            "IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
            "lock package set does not match canonical roots closure",
            hint=("lock=" + ",".join(sorted(f"{n}@{v}" for n, v in lock_by_key)) +
                  " closure=" + ",".join(sorted(f"{n}@{v}" for n, v in pkgs))))
    derived_edges = []
    for (name, ver), pkg in sorted(pkgs.items()):
        for alias in sorted(pkg["manifest"]["imports"]):
            ref = pkg["manifest"]["imports"][alias]
            derived_edges.append({"consumer": {"name": name, "version": ver}, "alias": alias,
                                  "package": ref["package"], "version": ref["version"],
                                  "export": ref["export"]})
    def _edge_key(e):
        return (e["consumer"]["name"], e["consumer"]["version"], e["alias"],
                e["package"], e["version"], e["export"])
    lock_edge_keys = [_edge_key(e) for e in lock["edges"]]
    derived_edge_keys = {_edge_key(e) for e in derived_edges}
    if len(lock_edge_keys) != len(set(lock_edge_keys)) or set(lock_edge_keys) != derived_edge_keys:
        raise WorkspaceError(
            "IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
            "lock edges do not match manifest-derived dependency edges",
            hint=("missing=" + str(sorted(derived_edge_keys - set(lock_edge_keys))[:3]) +
                  " extra=" + str(sorted(set(lock_edge_keys) - derived_edge_keys)[:3])))
    artifact_bindings = []
    for key in sorted(pkgs):
        name, version = key
        entry = lock_by_key[key]
        binding = _find_binding(root, name, version, preferred.get(key))
        pkg = pkgs[key]
        if binding is None or entry["manifest_sha256"] != binding["manifest_sha256"]:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 f"lock manifest mismatch for {name}@{version}")
        _verify_cached_artifact(root, binding, pkg)
        if key in overrides:
            ov = overrides[key]
            artifact_bindings.append({"name": name, "version": version,
                                      "artifact_id": ov["artifact_id"],
                                      "artifact_sha256": ov["artifact_sha256"],
                                      "manifest_sha256": entry["manifest_sha256"]})
        else:
            if entry["artifact_id"] != binding["artifact_id"] or \
                    entry["artifact_sha256"] != binding["artifact_sha256"]:
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     f"lock binding mismatch for {name}@{version}")
            artifact_bindings.append({"name": name, "version": version,
                                      "artifact_id": entry["artifact_id"],
                                      "artifact_sha256": entry["artifact_sha256"],
                                      "manifest_sha256": entry["manifest_sha256"]})
    override_texts = {k: v["source_text"] for k, v in overrides.items()}
    linked = _link_program(pkgs, overrides=override_texts)
    prog0 = _parse(linked)
    sites = _call_sites(prog0, pkgs)
    reuse_map = {}
    if reuse_snapshot is not None:
        from .ir import compute_node_merkle_hash
        hashes = {n.name: compute_node_merkle_hash(n) for n in prog0.nodes}
        old_formal = {fr["symbol"]: fr for fr in reuse_snapshot.get("formal_results", [])}
        old_receipts = reuse_snapshot.get("edge_receipts", [])
        for (name, ver), pkg in pkgs.items():
            scoped = _scoped_name(name, ver, pkg["node_name"])
            symbols = sorted(logical_symbol(name, ver, e.lstrip("#"))
                             for e in pkg["manifest"]["exports"])
            if not symbols or any(s in reprove_symbols for s in symbols):
                continue
            recs = [old_formal.get(s) for s in symbols]
            if any(r is None for r in recs):
                continue
            if any(r.get("node_hash") != hashes.get(scoped) for r in recs):
                continue
            def _has_old(site, _old=old_receipts):
                return any(isinstance(r.get("site"), dict)
                           and r["site"].get("caller_node") == site["caller_node"]
                           and r["site"].get("reg") == site["reg"]
                           and r["site"].get("callee_node") == site["callee_node"]
                           for r in _old)
            if any(not _has_old(s) for s in sites if s["caller_node"] == scoped):
                continue
            reuse_map[scoped] = recs[0]
    if verify:
        prog, results, solver_calls, call_records = _verify_linked(
            linked, policy, reuse_map=reuse_map, sites=sites, policy_json=policy_json)
    else:
        prog, results, solver_calls, call_records = prog0, {}, [], []
    boundary_bindings = []
    formal_results = []
    reused_symbols = []
    bindings_by_key = {(b["name"], b["version"]): b for b in artifact_bindings}
    for key in sorted(pkgs):
        pkg = pkgs[key]
        node = next(n for n in prog.nodes
                    if n.name == _scoped_name(pkg["name"], pkg["version"], pkg["node_name"]))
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
            if res is not None and getattr(res, "_carried", False):
                entry = copy.deepcopy(res.carried_record)
                entry["symbol"] = symbol
                entry.pop("reused", None)
                entry.pop("reused_from_snapshot", None)
                reused_symbols.append(symbol)
            elif res is not None:
                entry = {"symbol": symbol, "node": node.name,
                         "status": str(res.status),
                         "assurance": "formal" if _assured_formal(res) else None,
                         "node_hash": res.node_hash,
                         "evidence": _evidence_record(res)}
            else:
                entry = {"symbol": symbol, "node": node.name, "status": "UNVERIFIED",
                         "assurance": None, "node_hash": None, "evidence": None}
            formal_results.append(entry)
    core = {"schema": SCHEMA_SNAPSHOT, "lock_sha256": lock_sha, "policy_sha256": policy_sha,
            "artifact_bindings": artifact_bindings, "boundary_bindings": boundary_bindings}
    snap_sha = obj_sha256(core)
    boundary_by_symbol = {b["symbol"]: b for b in boundary_bindings}
    grouped = {}
    for rec in call_records:
        grouped.setdefault((rec["caller"], rec["reg"], rec["call_index"]), []).append(rec)
    edge_receipts = []
    for site in sites:
        caller_res = results.get(site["caller_node"])
        callee_res = results.get(site["callee_node"])
        carried = None
        if reuse_snapshot is not None and caller_res is not None and callee_res is not None \
                and getattr(caller_res, "_carried", False) and getattr(callee_res, "_carried", False):
            for old in reuse_snapshot.get("edge_receipts", []):
                osite = old.get("site") if isinstance(old, dict) else None
                if osite and osite.get("caller_node") == site["caller_node"] \
                        and osite.get("reg") == site["reg"] \
                        and osite.get("callee_node") == site["callee_node"]:
                    carried = copy.deepcopy(old)
                    break
        if carried is not None:
            carried["lock_sha256"] = lock_sha
            carried["snapshot_sha256"] = snap_sha
            carried.pop("reused", None)
            carried.pop("reused_from", None)
            edge_receipts.append(carried)
            continue
        clauses = [{"pre_clause": r.get("clause"), "seq": r.get("seq"),
                    "smt2_sha256": r.get("smt2_canonical_sha256") or r.get("smt2_sha256"), "result": r.get("result"),
                    "reason": r.get("reason"), "params": r.get("params") or {},
                    "witness": r.get("witness")}
                   for r in grouped.get((site["caller_node"], site["reg"], site["call_index"]), [])
                   if r.get("result") != "visited"]
        if not clauses:
            status = "PROVED" if caller_res is not None and _assured_formal(caller_res) else "REFUTED"
        elif all(c["result"] == "unsat" for c in clauses):
            status = "PROVED"
        elif any(c["result"] == "unknown" for c in clauses):
            status = "UNKNOWN"
        else:
            status = "REFUTED"
        callee_b = boundary_by_symbol.get(site["callee_symbol"])
        ev_record = None
        if caller_res is not None and not getattr(caller_res, "_carried", False):
            ev_record = _evidence_record(caller_res)
        edge_receipts.append({
            "site": site, "clauses": clauses, "status": status,
            "assurance": "formal" if caller_res is not None and _assured_formal(caller_res) else None,
            "caller_node_hash": caller_res.node_hash if caller_res is not None else None,
            "callee_boundary_sha256": callee_b["boundary_sha256"] if callee_b else None,
            "callee_artifact_id": callee_b["artifact_id"] if callee_b else None,
            "evidence": ev_record,
            "evidence_sha256": obj_sha256(ev_record) if ev_record else None,
            "solver_config": clauses[0]["params"] if clauses and clauses[0].get("params") else dict(SOLVER_CONFIG),
            "policy_sha256": policy_sha, "lock_sha256": lock_sha,
            "snapshot_sha256": snap_sha})
    edge_receipts.sort(key=lambda r: (r["site"]["caller_symbol"] or "", r["site"]["reg"]))
    snapshot = dict(core)
    snapshot["snapshot_sha256"] = snap_sha
    snapshot["policy"] = policy_json
    snapshot["policy_canonical_sha256"] = obj_sha256(policy_json)
    snapshot["formal_results"] = formal_results
    snapshot["edge_receipts"] = edge_receipts
    return snapshot, prog, results, pkgs, {"solver_calls": solver_calls,
                                            "reused_symbols": sorted(reused_symbols),
                                            "call_records": call_records}

def _snapshot_identity(snapshot: dict) -> str:
    core = {k: snapshot[k] for k in ("schema", "lock_sha256", "policy_sha256",
                                     "artifact_bindings", "boundary_bindings")}
    return obj_sha256(core)


def _check_snapshot_file(path: Path, snapshot_sha: str) -> dict:
    try:
        raw = path.read_bytes()
        snap = strict_loads(raw)
    except (OSError, WorkspaceError):
        raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_CORRUPT",
                             "stored snapshot is unreadable or corrupt")
    if not isinstance(snap, dict) or _snapshot_identity(snap) != snapshot_sha \
            or snap.get("snapshot_sha256") != snapshot_sha:
        raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                             "snapshot identity mismatch")
    if raw != canonical_bytes(snap):
        raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_BYTES_MISMATCH",
                             "stored snapshot bytes are not the canonical bytes")
    return snap


def _load_snapshot(root: _Root, snapshot_sha: str) -> dict:
    path = root.snapshots / snapshot_sha / "snapshot.json"
    if not re.fullmatch(r"[0-9a-f]{64}", snapshot_sha or "") or not path.is_file():
        raise WorkspaceError("INVALID_REQUEST", "SNAPSHOT_NOT_FOUND",
                             f"snapshot not found: {snapshot_sha}")
    snap = _check_snapshot_file(path, snapshot_sha)
    # Policy binding: the stored policy object must canonical-hash to the
    # recorded digest and parse as a policy.
    pol = snap.get("policy")
    if not isinstance(pol, dict) or snap.get("policy_canonical_sha256") != obj_sha256(pol):
        raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_POLICY_BINDING_MISMATCH",
                             "snapshot policy binding missing or divergent")
    try:
        from .policy import policy_from_dict
        policy_from_dict(pol, allow_unsigned_policy=True)
    except Exception as exc:
        raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_POLICY_BINDING_MISMATCH",
                             f"stored snapshot policy does not parse: {exc}")
    # Bindings: lock, canonical manifest, artifacts, node hashes,
    # boundaries and receipts must all re-derive from the same bytes.
    try:
        lock = _load_lock_from_cache(root, snap["lock_sha256"])
        stored_manifest = _load_stored_workspace_manifest(root, lock["manifest_sha256"])
        if lock["policy_sha256"] != snap["policy_sha256"] \
                or stored_manifest["policy_sha256"] != snap["policy_sha256"]:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 "snapshot/lock/manifest policy mismatch")
        preferred = {(b["name"], b["version"]): b["artifact_sha256"]
                     for b in snap["artifact_bindings"]}
        pkgs = _resolve_closure(root, [(r["name"], r["version"]) for r in stored_manifest["roots"]],
                                preferred=preferred)
        if {(b["name"], b["version"]) for b in snap["artifact_bindings"]} != set(pkgs):
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 "snapshot artifact set does not match roots closure")
        prog = _parse(_link_program(pkgs))
        from .ir import compute_node_merkle_hash
        hashes = {n.name: compute_node_merkle_hash(n) for n in prog.nodes}
        for fr in snap.get("formal_results", []):
            if hashes.get(fr.get("node")) != fr.get("node_hash"):
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     "formal result node hash does not re-derive: " + str(fr.get("symbol")))
        by_symbol = {b["symbol"]: b for b in snap["boundary_bindings"]}
        nodes_by_name = {n.name: n for n in prog.nodes}
        for b in snap["boundary_bindings"]:
            node = nodes_by_name.get(b.get("node"))
            if node is None or _boundary(node) != b.get("boundary") \
                    or obj_sha256(b.get("boundary")) != b.get("boundary_sha256"):
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     "boundary binding does not re-derive: " + str(b.get("symbol")))
        _formal_syms = [fr.get("symbol") for fr in snap.get("formal_results", [])]
        _boundary_syms = [b["symbol"] for b in snap["boundary_bindings"]]
        if len(_formal_syms) != len(set(_formal_syms)) or set(_formal_syms) != set(_boundary_syms):
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "formal results do not exactly match boundary symbols")
        _expected_sites = {(s["caller_node"], s["reg"], s["callee_node"]) for s in _call_sites(prog, pkgs)}
        _receipt_keys = []
        for _r in snap.get("edge_receipts", []):
            _site0 = _r.get("site") or {}
            _receipt_keys.append((_site0.get("caller_node"), _site0.get("reg"), _site0.get("callee_node")))
        if len(_receipt_keys) != len(set(_receipt_keys)) or set(_receipt_keys) != _expected_sites:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "edge receipts do not exactly match linked CALL sites")
        for _r in snap.get("edge_receipts", []):
            _site = _r.get("site") or {}
            _callee = nodes_by_name.get(_site.get("callee_node") or "")
            _pre = list(_callee.spec.pre) if _callee is not None else []
            _clauses = _r.get("clauses") or []
            if _r.get("status") == "UNREACHABLE":
                if _clauses:
                    raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "unreachable site carries clause records")
                continue
            if _pre:
                if not _clauses:
                    raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "CALL site with PRE has no clause records: " + str(_site.get("reg")))
                _texts = [c.get("pre_clause") for c in _clauses]
                if len(_texts) % len(_pre) != 0 or _texts != _pre * (len(_texts) // len(_pre)):
                    raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "CALL site clause sequence does not match callee PRE")
                if _r.get("status") == "PROVED" and any(c.get("result") != "unsat" for c in _clauses):
                    raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "PROVED receipt carries a non-unsat clause")
            elif _clauses:
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH", "clause records for site with empty callee PRE")
        for r in snap.get("edge_receipts", []):
            if r.get("lock_sha256") != snap["lock_sha256"] \
                    or r.get("policy_sha256") != snap["policy_sha256"] \
                    or r.get("snapshot_sha256") != snapshot_sha:
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     "edge receipt binding mismatch")
            site = r.get("site") or {}
            if hashes.get(site.get("caller_node")) != r.get("caller_node_hash"):
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     "edge receipt caller hash does not re-derive")
            callee_b = by_symbol.get(site.get("callee_symbol") or "")
            if callee_b is not None and r.get("callee_boundary_sha256") != callee_b["boundary_sha256"]:
                raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                     "edge receipt callee boundary does not re-derive")
    except WorkspaceError as exc:
        if exc.status == "IDENTITY_MISMATCH":
            raise
        raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_BINDING_INVALID",
                             exc.code + ": " + exc.cause)
    return snap


def _first_diff(a, b, path="$"):
    if type(a) is not type(b):
        return path
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return path + "/" + str(k)
            found = _first_diff(a[k], b[k], path + "/" + str(k))
            if found:
                return found
        return ""
    if isinstance(a, list):
        if len(a) != len(b):
            return path + "[len]"
        for i, (x, y) in enumerate(zip(a, b)):
            found = _first_diff(x, y, f"{path}[{i}]")
            if found:
                return found
        return ""
    return "" if a == b else path


def _diverged_cause(path, snapshot):
    try:
        existing = strict_loads(path.read_bytes())
        where = _first_diff(existing, snapshot) or "$"
        def _at(root, loc):
            cur = root
            for name, idx in re.findall(r"/([^/\[]+)|\[(\d+)\]", loc):
                cur = cur[int(idx)] if idx else cur[name]
            return cur
        return (f"snapshot bytes diverged at {where}: "
                f"existing={_at(existing, where)!r:.160} rebuilt={_at(snapshot, where)!r:.160}")
    except Exception:
        return "snapshot address already exists with different canonical bytes"


def _store_snapshot(root: _Root, snapshot: dict) -> str:
    sha = snapshot["snapshot_sha256"]
    dest = root.snapshots / sha
    path = dest / "snapshot.json"
    data = canonical_bytes(snapshot)
    if path.is_file():
        if path.read_bytes() != data:
            raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_BYTES_DIVERGED", _diverged_cause(path, snapshot))
        _fsync_dir(root.snapshots)
        return sha
    root.ensure()
    staging = root.snapshots / (".staging-" + sha + "-" + str(os.getpid())
                                + "-" + os.urandom(8).hex())
    staging.mkdir(parents=True)
    try:
        _write_bytes_sync(staging / "snapshot.json", data)
        _fsync_dir(staging)
        if path.is_file():
            if path.read_bytes() != data:
                raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_BYTES_DIVERGED", _diverged_cause(path, snapshot))
            _fsync_dir(root.snapshots)
            return sha
        try:
            os.rename(staging, dest)
        except OSError as exc:
            if path.is_file():
                if path.read_bytes() != data:
                    raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_BYTES_DIVERGED", _diverged_cause(path, snapshot))
                _fsync_dir(root.snapshots)
                return sha
            raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                                 f"snapshot staging rename failed: {exc}")
        _fsync_dir(root.snapshots)
        return sha
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def op_build(root_dir: str, lock_path: str, offline: bool, policy_path: str):
    _begin_proof_deadline()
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
        snapshot, _prog, _res, pkgs, _meta = _build_snapshot(root, lock, lock_sha, policy, policy_sha, policy_json)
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
        site = r["site"]
        cname, cver, cexp = parse_logical_symbol(site["callee_symbol"])
        pname, pver, _pexp = parse_logical_symbol(site["caller_symbol"])
        out.append({"consumer": {"name": pname, "version": pver}, "alias": site["alias"],
                    "package": cname, "version": cver, "export": cexp})
    return out


def op_graph(root_dir: str, snapshot_sha: str):
    root = _Root(root_dir)
    try:
        snap = _load_snapshot(root, snapshot_sha)
        callers: Dict[str, List[str]] = {}
        deps: Dict[str, List[str]] = {}
        for r in snap["edge_receipts"]:
            _site = r["site"]
            callers.setdefault(_site["callee_symbol"], []).append(_site["caller_symbol"])
            deps.setdefault(_site["caller_symbol"], []).append(_site["callee_symbol"])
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
    def _pair(r):
        site = r.get("site") or {}
        return site.get("caller_symbol"), site.get("callee_symbol")
    direct = sorted({_pair(r)[0] for r in logical_edges if _pair(r)[1] == target_symbol})
    seen = set(direct)
    frontier = list(direct)
    while frontier:
        nxt = []
        for cur in frontier:
            for r in logical_edges:
                _caller, _callee = _pair(r)
                if _callee == cur and _caller not in seen:
                    seen.add(_caller)
                    nxt.append(_caller)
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

        # Usable example from a valid TEST case in the contract of a direct
        # caller (inputs/expected from the capsule itself, any arity),
        # confirmed by execution on the linked program.
        example = None
        for ex_symbol in direct:
            ex_pkg_name, ex_pkg_ver, _e = parse_logical_symbol(ex_symbol)
            ex_pkg = pkgs[(ex_pkg_name, ex_pkg_ver)]
            tests = list(getattr(ex_pkg["node"].spec, "tests", []) or [])
            if not tests:
                continue
            inp = list(tests[0].inputs)
            exp = tests[0].expected
            ex_node = _scoped_name(ex_pkg_name, ex_pkg_ver, ex_pkg["node_name"])
            try:
                from .semantic_oracle import eval_node
                tag, _err, val = eval_node(prog, ex_node, inp)
            except Exception:
                continue
            if tag == 0 and val == exp:
                example = {"symbol": ex_symbol, "source": src_of(ex_symbol),
                           "input": inp, "expected": exp, "value": val}
                break
        definition = {"symbol": target_symbol, "source": src_of(target_symbol)}
        callers = [{"symbol": s, "source": src_of(s)} for s in cone]
        cone_payload = {"direct": direct, "transitive": transitive, "all": cone}
        reading_payload = {"context_pack": pack, "definition": definition,
                           "callers": callers, "example": example, "cone": cone_payload}
        reading_bytes = canonical_bytes(reading_payload)
        tokens = count_tokens(reading_bytes.decode("utf-8"), "cl100k_base")
        if tokens > int(budget_tokens):
            raise WorkspaceError(
                "INVALID_REQUEST", "ERR_CONTEXT_BUDGET_TOO_SMALL",
                f"reading payload needs {tokens} tokens > budget {budget_tokens} "
                "(minimum context, including a usable example, does not fit)",
                symbol=target_symbol)
        assembled = pack + "\nWORKSPACE:\n" + json.dumps(
            {"definition": definition, "callers": callers, "example": example},
            sort_keys=True, ensure_ascii=False) + "\n"
        included = {target_symbol} | set(cone)
        if example is not None:
            included.add(example["symbol"])
        return make_result("context", "CONTEXT_READY", subject=target_symbol,
                           result={"target": target_symbol, "snapshot_sha256": snapshot_sha,
                                   "policy_sha256": snap["policy_sha256"],
                                   "definition": definition,
                                   "cone": cone_payload,
                                   "callers": callers,
                                   "example": example,
                                   "included_capsules": len(included),
                                   "total_capsules": len(snap["boundary_bindings"]),
                                   "solver_obligations": sum(
                                       int(fr["evidence"]["obligations"]) if fr.get("evidence") else 0
                                       for fr in snap["formal_results"]),
                                   "read_bytes": len(reading_bytes),
                                   "tokens_read": tokens, "budget_tokens": int(budget_tokens),
                                   "token_source": tokenizer_label("cl100k_base"),
                                   "truncated": ("TRUNCATED:" in pack),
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
        if p["expected_current"] != "none":
            raise WorkspaceError("INVALID_REQUEST", "BAD_EXPECTED_CURRENT", "bootstrap requires expected_current none")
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


def _upgrade_compatibility_local(old_node, new_node, config=None):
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

    def solve(formula, label):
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
        _res = "sat" if r == z3.sat else ("unsat" if r == z3.unsat else "unknown")
        report["queries"].append({"query": label, "result": _res, "config": {"timeout_ms": int(cfg.get("timeout_ms", 3000)), "rlimit": int(cfg.get("rlimit", 1000000)), "random_seed": int(cfg.get("random_seed", 0)), "logic": "QF_BV"}, "reason": (s.reason_unknown() or None) if _res == "unknown" else None, "witness": (witness_of(s) if _res == "sat" else None)})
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
              "pre_implication": None, "post_implication": None, "queries": []}
    pre_old = conj(list(old_node.spec.pre or []))
    pre_new = conj(list(new_node.spec.pre or []))
    post_old = conj(list(old_node.spec.post or []))
    post_new = conj(list(new_node.spec.post or []))
    r, _s = solve(pre_old, "pre_old_sat")
    if r == z3.unknown:
        return report, WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN", "PRE_old satisfiability unknown")
    report["pre_old_sat"] = (r == z3.sat)
    if r != z3.sat:
        return report, WorkspaceError("PRE_NARROWED", "PRE_OLD_VACUOUS",
                                      "old PRE is vacuously false")
    r, _s = solve(pre_new, "pre_new_sat")
    if r == z3.unknown:
        return report, WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN", "PRE_new satisfiability unknown")
    report["pre_new_sat"] = (r == z3.sat)
    if r != z3.sat:
        return report, WorkspaceError("PRE_NARROWED", "PRE_NEW_VACUOUS",
                                      "new PRE is vacuously false")
    r, s = solve(z3.And(pre_old, z3.Not(pre_new)), "pre_implication")
    if r == z3.unknown:
        return report, WorkspaceError("INCONCLUSIVE", "SMT_UNKNOWN", "PRE implication unknown")
    report["pre_implication"] = (r == z3.unsat)
    if r != z3.unsat:
        return report, WorkspaceError("PRE_NARROWED", "PRE_NARROWED",
                                      "PRE_old does not imply PRE_new",
                                      witness=witness_of(s))
    r, s = solve(z3.And(pre_old, post_new, z3.Not(post_old)), "post_implication")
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


def _upgrade_compatibility(old_node, new_node, config=None, old_source=None, new_source=None):
    if os.environ.get("AXIOM_WORKSPACE_WORKER") == "1" or old_source is None or new_source is None:
        return _upgrade_compatibility_local(old_node, new_node, config=config)
    cfg = dict(SOLVER_CONFIG)
    if config:
        cfg.update(config)
    envelope = {"schema": "axiom.workspace.worker.v1", "kind": "compat",
                "old_source": old_source, "new_source": new_source,
                "node_name": old_node.name, "config": cfg}
    resp = _run_worker_envelope(envelope)
    if resp.get("ok") is not True:
        _raise_worker_error(resp)
    report = resp.get("report")
    if not isinstance(report, dict) or set(report) != {"pre_old_sat", "pre_new_sat", "pre_implication", "post_implication", "queries"}:
        raise WorkspaceError("INFRA_ERROR", "WORKER_RESPONSE_INVALID", "compat report schema invalid")
    for q in report.get("queries") or []:
        par = q.get("config") if isinstance(q, dict) else None
        if not isinstance(par, dict) or par.get("logic") != "QF_BV" \
                or int(par.get("random_seed", -1)) != int(cfg.get("random_seed", 0)) \
                or int(par.get("rlimit", -1)) != int(cfg.get("rlimit", 1000000)) \
                or int(par.get("timeout_ms", 999999)) > int(cfg.get("timeout_ms", 3000)):
            raise WorkspaceError("INFRA_ERROR", "WORKER_RESPONSE_INVALID", "compat query config mismatch")
    err = None
    if resp.get("error"):
        ed = resp["error"]
        err = WorkspaceError(ed.get("status") if ed.get("status") in STATUS_RC else "INFRA_ERROR",
                             ed.get("code") or "WORKER_FAILED", ed.get("cause") or "compat failed",
                             symbol=ed.get("symbol"), edge=ed.get("edge"), witness=ed.get("witness"))
    return report, err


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
        compat, err = _upgrade_compatibility(o_node, n_node, old_source=next(s["text"] for s in old_pkg["sources"] if s["path"] == old_pkg["node_source_path"]), new_source=next(s["text"] for s in new_pkg["sources"] if s["path"] == new_pkg["node_source_path"]))
        entry["compatibility"] = compat
        if err is not None:
            if err.symbol is None:
                err.symbol = sym
            raise fail(err)
    return report

def _check_case_coverage(cases, cone_all):
    def _norm(s):
        n, _v, e = parse_logical_symbol(s)
        return n + ":" + e
    have = {}
    for c in cases:
        have.setdefault(_norm(c["target"]), set()).add(c["kind"])
    missing = [s for s in cone_all
               if not {"reference", "regression"}.issubset(have.get(_norm(s), set()))]
    if missing:
        raise WorkspaceError("CASE_MISMATCH", "CASES_INCOMPLETE",
                             "cases do not cover every affected consumer with reference and regression: " + ", ".join(missing),
                             symbol=missing[0])


def _check_upgrade_delta(root, cur_lock, cand_lock, t_name, cone_all):
    allowed = {t_name} | {parse_logical_symbol(s)[0] for s in cone_all}
    def _by_name(lock):
        return {e["name"]: e for e in lock["packages"]}
    old_e, new_e = _by_name(cur_lock), _by_name(cand_lock)
    for name in sorted(set(old_e) | set(new_e)):
        if name not in allowed and old_e.get(name) != new_e.get(name):
            raise WorkspaceError("SCOPE_VIOLATION", "UPGRADE_DELTA_OUT_OF_SCOPE",
                                 f"package {name} changed outside the upgrade cone", symbol=name)
    old_pkgs = _resolve_closure(root, [(e["name"], e["version"]) for e in cur_lock["packages"]],
                                preferred={(e["name"], e["version"]): e["artifact_sha256"] for e in cur_lock["packages"]})
    new_pkgs = _resolve_closure(root, [(e["name"], e["version"]) for e in cand_lock["packages"]],
                                preferred={(e["name"], e["version"]): e["artifact_sha256"] for e in cand_lock["packages"]})
    for name in sorted(allowed - {t_name}):
        if name in old_e and name in new_e and old_e[name]["version"] != new_e[name]["version"]:
            op_ = old_pkgs[(name, old_e[name]["version"])]
            np_ = new_pkgs[(name, new_e[name]["version"])]
            old_src = {s["path"]: s["text"] for s in op_["sources"]}
            new_src = {s["path"]: s["text"] for s in np_["sources"]}
            if old_src != new_src or _boundary(op_["node"]) != _boundary(np_["node"]):
                raise WorkspaceError("SCOPE_VIOLATION", "UPGRADE_DELTA_OUT_OF_SCOPE",
                                     f"cone consumer {name} changed beyond mechanical retarget", symbol=name)
    old_man = _load_stored_workspace_manifest(root, cur_lock["manifest_sha256"])
    new_man = _load_stored_workspace_manifest(root, cand_lock["manifest_sha256"])
    old_roots = {r["name"]: r["version"] for r in old_man["roots"]}
    new_roots = {r["name"]: r["version"] for r in new_man["roots"]}
    if set(old_roots) != set(new_roots) or any(old_roots[n] != new_roots[n] and n not in allowed for n in old_roots):
        raise WorkspaceError("SCOPE_VIOLATION", "UPGRADE_DELTA_OUT_OF_SCOPE",
                             "workspace roots changed outside the upgrade cone")
    def _norm_edges(lock):
        return {(e["consumer"]["name"], e["alias"], e["package"], e["export"]) for e in lock["edges"]}
    if _norm_edges(cur_lock) != _norm_edges(cand_lock):
        raise WorkspaceError("SCOPE_VIOLATION", "UPGRADE_DELTA_OUT_OF_SCOPE",
                             "dependency edges changed beyond version retarget")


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
        if root.read_current() is not None:
            raise _DeriveFailure(WorkspaceError("REVISION_MISMATCH", "BOOTSTRAP_WITH_ACTIVE", "bootstrap requires no active snapshot"), {})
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
        cand_snap, prog, _res, pkgs, _meta = _build_snapshot(root, lock, proposal["candidate_lock_sha256"],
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
        if target_symbol not in {b["symbol"] for b in cur_snap["boundary_bindings"]}:
            raise _DeriveFailure(WorkspaceError("INVALID_REQUEST", "TARGET_NOT_FOUND", "target symbol not in current snapshot: " + target_symbol, symbol=target_symbol), {"impact_cone": cone_payload})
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
        if not changed:
            raise _DeriveFailure(WorkspaceError("SCOPE_VIOLATION", "NO_OP_REPAIR", "proposal BODY/RET are identical to the active BODY/RET; no repair change", symbol=target_symbol), {"changed_fields": changed, "impact_cone": cone_payload})
        if set(proposal["affected_callers"]) != set(cone_all):
            raise _DeriveFailure(
                WorkspaceError("CONE_MISMATCH", "CONE_MISMATCH",
                               "declared affected_callers does not match computed cone",
                               symbol=target_symbol),
                {"changed_fields": changed, "impact_cone": cone_payload,
                 "expected_affected": cone_all,
                 "declared_affected": sorted(proposal["affected_callers"])})
        try:
            _check_case_coverage(cases, [s for s in cone_all if parse_logical_symbol(s)[0] in {r["name"] for r in _load_stored_workspace_manifest(root, cur_lock["manifest_sha256"])["roots"]}])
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
            cand_snap, prog, _res, pkgs, _meta = _build_snapshot(
                root, cand_lock, cand_lock_sha, policy, policy_sha, policy_json,
                overrides={(t_name, t_ver): ov},
                base_preferred={(t_name, t_ver): bindings[(t_name, t_ver)]["artifact_sha256"]}, reuse_snapshot=cur_snap, reprove_symbols={target_symbol} | set(cone_all))
        except WorkspaceError as exc:
            raise _DeriveFailure(exc, {"changed_fields": changed, "impact_cone": cone_payload})
        executed = _execute_cases(prog, pkgs, cases)
        if any(not c["ok"] for c in executed):
            raise _DeriveFailure(WorkspaceError("CASE_MISMATCH", "CASE_MISMATCH",
                                                "candidate failed a case", symbol=target_symbol),
                                 {"changed_fields": changed, "impact_cone": cone_payload,
                                  "executed_cases": executed})
        if target_symbol not in {b["symbol"] for b in cand_snap["boundary_bindings"]}:
            raise _DeriveFailure(WorkspaceError("INVALID_REQUEST", "TARGET_NOT_FOUND_IN_CANDIDATE", "target symbol not in candidate snapshot: " + target_symbol, symbol=target_symbol), {"impact_cone": cone_payload, "changed_fields": changed})
        _solver_scoped = set(_meta.get("solver_calls", []))
        reproved = sorted({b["symbol"] for b in cand_snap["boundary_bindings"] if b["node"] in _solver_scoped})
        reused = sorted(_meta.get("reused_symbols", []))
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
    pass  # case coverage is checked against the cone below
    if set(proposal["affected_callers"]) != set(cone_all):
        raise _DeriveFailure(
            WorkspaceError("CONE_MISMATCH", "CONE_MISMATCH",
                           "declared affected_callers does not match computed cone",
                           symbol=target_symbol),
            {"impact_cone": cone_payload, "expected_affected": cone_all,
             "declared_affected": sorted(proposal["affected_callers"])})
    try:
        _check_case_coverage(cases, [s for s in cone_all if parse_logical_symbol(s)[0] in {r["name"] for r in _load_stored_workspace_manifest(root, cur_lock["manifest_sha256"])["roots"]}])
    except WorkspaceError as exc:
        raise _DeriveFailure(exc, {"impact_cone": cone_payload})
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
    try:
        _check_upgrade_delta(root, cur_lock, lock, t_name, cone_all)
    except WorkspaceError as exc:
        raise _DeriveFailure(exc, {"impact_cone": cone_payload, "upgrade": upgrade_report})
    cand_snap, prog, _res, pkgs, _meta = _build_snapshot(root, lock, proposal["candidate_lock_sha256"],
                                                  policy, policy_sha, policy_json, reuse_snapshot=cur_snap, reprove_symbols={logical_symbol(t_name, new_ver, e.lstrip(chr(35))) for e in new_pkg["manifest"]["exports"]} | set(cone_all))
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
    _solver_scoped = set(_meta.get("solver_calls", []))
    reproved = sorted({b["symbol"] for b in cand_snap["boundary_bindings"] if b["node"] in _solver_scoped})
    reused = sorted(_meta.get("reused_symbols", []))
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
    _begin_proof_deadline()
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
            _store_immutable_bytes(root.locks / f"{lock_sha}.json", canonical_bytes(lock_obj), "LOCK_BYTES_DIVERGED")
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


class _DurabilityUncertain(Exception):
    def __init__(self, current_obj, cause):
        super().__init__(cause)
        self.current = current_obj
        self.cause = cause


def _generation_record_path(root: _Root, generation: int, snapshot_sha: str) -> Path:
    return root.history / f"{generation}-{snapshot_sha}.json"


def _read_generation_record(root: _Root, generation: int, snapshot_sha: str):
    path = _generation_record_path(root, generation, snapshot_sha)
    if not path.is_file():
        return None
    try:
        raw = path.read_bytes()
        rec = _closed(strict_loads(raw),
                      {"schema", "generation", "snapshot_sha256",
                       "previous_snapshot_sha256", "operation"},
                      {"schema", "generation", "snapshot_sha256",
                       "previous_snapshot_sha256"}, "generation record")
    except (OSError, WorkspaceError) as exc:
        raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_CORRUPT",
                             f"accepted-generation record unreadable: {exc}")
    if rec["schema"] != "axiom.workspace.history-entry.v1" \
            or rec["generation"] != generation \
            or rec["snapshot_sha256"] != snapshot_sha:
        raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_DIVERGED",
                             "generation record identity mismatch")
    if raw != canonical_bytes(rec):
        raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_CORRUPT",
                             "generation record bytes are not canonical")
    return rec


def _legacy_history_entries(root: _Root):
    if not root.history_path.is_file():
        return None
    try:
        hist = _closed(strict_loads(root.history_path.read_bytes()),
                       {"schema", "entries"}, {"schema", "entries"}, "history")
        if hist["schema"] != "axiom.workspace.history.v1" or not isinstance(hist["entries"], list):
            raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_CORRUPT", "bad legacy history schema")
        entries = hist["entries"]
        for i, e in enumerate(entries):
            _closed(e, {"generation", "snapshot_sha256", "previous_snapshot_sha256", "operation"},
                    {"generation", "snapshot_sha256", "previous_snapshot_sha256", "operation"},
                    "legacy history entry")
            if e["generation"] != i + 1:
                raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_DIVERGED",
                                     "legacy history generations are not contiguous")
            expect_prev = entries[i - 1]["snapshot_sha256"] if i else None
            if e["previous_snapshot_sha256"] != expect_prev:
                raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_DIVERGED",
                                     "legacy history predecessor chain diverges")
    except WorkspaceError as exc:
        if exc.status == "IDENTITY_MISMATCH":
            raise
        raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_CORRUPT", exc.cause)
    return entries


def _accepted_chain(root: _Root, current) -> list:
    """Accepted generations reachable from the pointer, newest first.

    The whole chain back to generation 1 must be proven before any
    advance: per-generation immutable records, or a complete legacy
    history verified against the pointer, or the single-generation
    legacy case (pointer at G1 with null predecessor and a snapshot
    that passes full validation). Anything else refuses with
    HISTORY_INCOMPLETE before any new generation is prepared —
    the pointer alone never substitutes for the missing chain, and
    no acceptance is fabricated for unproven generations.
    """
    if current is None:
        return []
    entries = []
    gen = current["generation"]
    snap = current["snapshot_sha256"]
    expect_prev = current["previous_snapshot_sha256"]
    first = True
    missing = False
    while gen >= 1:
        if snap is None:
            missing = True
            break
        rec = _read_generation_record(root, gen, snap)
        if rec is None:
            missing = True
            break
        if first and rec["previous_snapshot_sha256"] != expect_prev:
            raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_DIVERGED",
                                 "record predecessor does not match pointer predecessor")
        if gen == 1 and rec["previous_snapshot_sha256"] is not None:
            raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_DIVERGED",
                                 "generation 1 record must have null predecessor")
        entries.append(rec)
        if gen == 1:
            break
        snap = rec["previous_snapshot_sha256"]
        gen -= 1
        first = False
    if not missing:
        return entries
    legacy = _legacy_history_entries(root)
    if legacy is not None:
        by_gen = {e["generation"]: e for e in legacy}
        if set(by_gen) == set(range(1, current["generation"] + 1)):
            head = by_gen[current["generation"]]
            if head["snapshot_sha256"] != current["snapshot_sha256"] \
                    or head["previous_snapshot_sha256"] != current["previous_snapshot_sha256"]:
                raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_DIVERGED",
                                     "legacy history head does not match the pointer")
            return [{"generation": e["generation"],
                     "snapshot_sha256": e["snapshot_sha256"],
                     "previous_snapshot_sha256": e["previous_snapshot_sha256"],
                     "operation": e.get("operation", "legacy")}
                    for e in sorted(legacy, key=lambda x: -x["generation"])]
        raise WorkspaceError(
            "IDENTITY_MISMATCH", "HISTORY_INCOMPLETE",
            f"legacy history does not cover generations 1..{current['generation']}; "
            "recovery: restore the complete accepted history from backup -- "
            "do not edit state manually")
    if current["generation"] == 1 and current["previous_snapshot_sha256"] is None:
        _load_snapshot(root, current["snapshot_sha256"])
        return [{"generation": 1, "snapshot_sha256": current["snapshot_sha256"],
                 "previous_snapshot_sha256": None, "operation": "legacy-single"}]
    raise WorkspaceError(
        "IDENTITY_MISMATCH", "HISTORY_INCOMPLETE",
        f"missing accepted record for generation {gen} ({(snap or 'none')[:12]}); "
        "recovery: restore the per-generation records from backup or migrate a "
        "complete verifiable legacy history -- do not edit state manually")


def _ensure_accepted_chain(root: _Root, current) -> list:
    """Validate the accepted chain and persist any missing legacy records."""
    chain = _accepted_chain(root, current)
    for rec in reversed(chain):
        if rec.get("incomplete_below"):
            continue
        path = _generation_record_path(root, rec["generation"], rec["snapshot_sha256"])
        data = canonical_bytes({
            "schema": "axiom.workspace.history-entry.v1",
            "generation": rec["generation"],
            "snapshot_sha256": rec["snapshot_sha256"],
            "previous_snapshot_sha256": rec["previous_snapshot_sha256"]})
        if path.is_file():
            existing = _read_generation_record(root, rec["generation"], rec["snapshot_sha256"])
            if existing is None or existing["previous_snapshot_sha256"] != rec["previous_snapshot_sha256"]:
                raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_DIVERGED",
                                     "existing generation record bytes differ")
            continue
        _install_bytes_staged(path, data)
        back = _read_generation_record(root, rec["generation"], rec["snapshot_sha256"])
        if back is None or back["previous_snapshot_sha256"] != rec["previous_snapshot_sha256"]:
            raise WorkspaceError("IDENTITY_MISMATCH", "HISTORY_DIVERGED",
                                 "generation record readback mismatch")
    return chain


def _prepare_generation_record(root: _Root, new_current: dict, operation: str) -> dict:
    """Persist the immutable generation record before the pointer moves.

    Record bytes depend only on (generation, snapshot, predecessor):
    the originating operation is attempt metadata and is never part of
    the record identity, so a retry of the same transition through a
    different operation converges on the same record. The record is
    written to an exclusive staging file in the same directory,
    synced, linked into place without replacing any concurrent
    winner's bytes, verified by readback, and only then is the
    directory synced — all before the pointer rename. On retry, an
    identical visible record does not prove the earlier attempt synced
    the history directory, so the existing-entry path re-confirms
    readback and syncs the directory again before returning.
    """
    rec = {"schema": "axiom.workspace.history-entry.v1",
           "generation": new_current["generation"],
           "snapshot_sha256": new_current["snapshot_sha256"],
           "previous_snapshot_sha256": new_current["previous_snapshot_sha256"]}
    path = _generation_record_path(root, rec["generation"], rec["snapshot_sha256"])
    data = canonical_bytes(rec)
    if path.is_file():
        existing = _read_generation_record(root, rec["generation"], rec["snapshot_sha256"])
        if existing is None or existing["previous_snapshot_sha256"] != rec["previous_snapshot_sha256"]:
            raise WorkspaceError("IDENTITY_MISMATCH", "GENERATION_RECORD_DIVERGED",
                                 "generation record already exists with different identity")
        _fsync_dir(root.history)
        return rec
    staging = root.history / (".staging-" + str(rec["generation"]) + "-"
                              + rec["snapshot_sha256"][:12] + "-"
                              + str(os.getpid()) + "-" + os.urandom(8).hex() + ".tmp")
    try:
        _write_bytes_sync(staging, data)
        try:
            os.link(staging, path)
        except FileExistsError:
            existing = _read_generation_record(root, rec["generation"], rec["snapshot_sha256"])
            if existing is None or existing["previous_snapshot_sha256"] != rec["previous_snapshot_sha256"]:
                raise WorkspaceError("IDENTITY_MISMATCH", "GENERATION_RECORD_DIVERGED",
                                     "generation record address raced with different identity")
            _fsync_dir(root.history)
            return rec
        _fsync_dir(root.history)
    except WorkspaceError:
        raise
    except OSError as exc:
        raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                             f"generation record persist failed: {exc}")
    finally:
        if staging.exists():
            try:
                staging.unlink()
            except OSError:
                pass
    back = _read_generation_record(root, rec["generation"], rec["snapshot_sha256"])
    if back is None or back["previous_snapshot_sha256"] != rec["previous_snapshot_sha256"] \
            or back["generation"] != rec["generation"] or back["snapshot_sha256"] != rec["snapshot_sha256"]:
        raise WorkspaceError("IDENTITY_MISMATCH", "GENERATION_RECORD_INVALID",
                             "generation record readback mismatch")
    return rec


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
    try:
        _fsync_dir(root.root)
    except Exception as exc:
        raise _DurabilityUncertain(current_obj, str(exc))


def _observed_pointer(root: _Root, new_current: dict, previous_current):
    try:
        observed = root.read_current()
    except Exception:
        return "unavailable", None, None
    if observed == new_current:
        return "new", observed, f"{observed['generation']}:{observed['snapshot_sha256']}"
    if observed == previous_current:
        tok = "none" if observed is None else f"{observed['generation']}:{observed['snapshot_sha256']}"
        return "previous", observed, tok
    return "unavailable", observed, None


def _publish_pointer(root: _Root, new_current: dict, operation: str, previous_current=None):
    """The single commit point: rename the pointer, then readback.

    The generation record was already prepared and synced before this
    call, so no indispensable write remains after the rename. Returns
    None on recorded success, or an INFRA_ERROR tuple when durability
    or readback is uncertain, stating the observed pointer state
    (new / previous / unavailable) without inferring publication.
    """
    token = f"{new_current['generation']}:{new_current['snapshot_sha256']}"

    def _uncertain(cause, marker, observed_tok):
        diag = _diag(WorkspaceError("INFRA_ERROR", "DURABILITY_UNCERTAIN", cause))
        return (make_result(operation, "INFRA_ERROR", subject=new_current["snapshot_sha256"],
                            diagnostic=diag,
                            result={"pointer_published": marker == "new",
                                    "pointer_state": marker,
                                    "token": token,
                                    "observed_token": observed_tok,
                                    "snapshot_sha256": new_current["snapshot_sha256"],
                                    "generation": new_current["generation"]}), 4)

    try:
        _atomic_pointer_replace(root, new_current)
    except _DurabilityUncertain as du:
        marker, _obs, otok = _observed_pointer(root, new_current, previous_current)
        return _uncertain(du.cause + f"; observed pointer state: {marker}", marker, otok)
    except WorkspaceError:
        raise
    except Exception as exc:
        raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED", str(exc)[:400])
    marker, observed, otok = _observed_pointer(root, new_current, previous_current)
    if observed != new_current:
        return _uncertain("readback pointer does not match the published pointer; "
                          f"observed state: {marker}", marker, otok)
    return None


def _candidate_artifact_files(cand_art, binding) -> dict:
    pkg = cand_art["pkg"]
    files = {"manifest.json": pkg["manifest_canonical"],
             "artifact.bin": cand_art["source_text"].encode("utf-8"),
             "meta.json": canonical_bytes(binding)}
    for s in pkg["sources"]:
        body = cand_art["source_text"] if s["path"] == cand_art["source_path"] else s["text"]
        files["sources/" + s["path"]] = body.encode("utf-8")
    return files


def _verify_candidate_artifact(root: _Root, binding: dict, expected: dict):
    """Validate a candidate artifact address by its persisted bytes.

    Every expected component must be present with exactly the bytes the
    candidate derivation produced (a matching meta.json alone is only a
    necessary condition), and the whole object must pass the normal
    cache read path (_pkg_from_cache + _verify_cached_artifact).
    """
    adir = root.artifacts / binding["artifact_sha256"]
    if not adir.is_dir():
        raise WorkspaceError("IDENTITY_MISMATCH", "CANDIDATE_ARTIFACT_INCOMPLETE",
                             f"candidate artifact address absent: {adir}")
    for rel in sorted(expected):
        path = adir / rel
        if not path.is_file():
            raise WorkspaceError("IDENTITY_MISMATCH", "CANDIDATE_ARTIFACT_INCOMPLETE",
                                 "candidate artifact component missing: " + rel)
        if path.read_bytes() != expected[rel]:
            raise WorkspaceError("IDENTITY_MISMATCH", "CANDIDATE_ARTIFACT_DIVERGED",
                                 "candidate artifact component diverged: " + rel)
    try:
        pkg = _pkg_from_cache(root, binding)
        _verify_cached_artifact(root, binding, pkg)
    except WorkspaceError as exc:
        if exc.status == "IDENTITY_MISMATCH":
            raise WorkspaceError("IDENTITY_MISMATCH", "CANDIDATE_ARTIFACT_DIVERGED",
                                 "candidate artifact fails cached verification: " + str(exc.cause))
        raise WorkspaceError("IDENTITY_MISMATCH", "CANDIDATE_ARTIFACT_INCOMPLETE",
                             "candidate artifact unreadable via cache path: " + str(exc.cause))
    return pkg


def _sync_candidate_artifact_dirs(artifact_dir: Path, files: dict):
    # File fsync does not persist the directory entries that reach that file.
    # Sync the parents of all admitted components from the leaves up.
    parents = {parent for rel in files for parent in Path(rel).parents}
    for parent in sorted(parents, key=lambda path: (-len(path.parts), path)):
        _fsync_dir(artifact_dir / parent)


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
    expected = _candidate_artifact_files(cand_art, binding)
    if adir.exists():
        _verify_candidate_artifact(root, binding, expected)
        _sync_candidate_artifact_dirs(adir, expected)
        _fsync_dir(root.artifacts)
        return binding
    root.ensure()
    staging = root.artifacts / (".staging-" + sha + "-" + str(os.getpid())
                                + "-" + os.urandom(8).hex())
    staging.mkdir(parents=True)
    try:
        for rel in sorted(expected):
            _write_bytes_sync(staging / rel, expected[rel])
        _sync_candidate_artifact_dirs(staging, expected)
        for rel in sorted(expected):
            if (staging / rel).read_bytes() != expected[rel]:
                raise WorkspaceError("IDENTITY_MISMATCH", "CANDIDATE_ARTIFACT_DIVERGED",
                                     "candidate artifact staging readback diverged: " + rel)
        try:
            os.rename(staging, adir)
        except OSError:
            if adir.is_dir():
                _verify_candidate_artifact(root, binding, expected)
                _sync_candidate_artifact_dirs(adir, expected)
                _fsync_dir(root.artifacts)
                return binding
            raise WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                                 "candidate artifact staging rename failed")
        _fsync_dir(root.artifacts)
        return binding
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def op_apply(root_dir: str, plan_path: str, authorization_path: str,
             policy_path: str, expected_current: str):
    _begin_proof_deadline()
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
        # The accepted chain must be fully proven before anything is
        # stored for the candidate or a new generation is prepared.
        current = root.read_current()
        _ensure_accepted_chain(root, current)
        if derived.get("candidate_lock_to_store"):
            lock_obj, lock_sha = derived["candidate_lock_to_store"]
            _store_immutable_bytes(root.locks / f"{lock_sha}.json", canonical_bytes(lock_obj), "LOCK_BYTES_DIVERGED")
        cand_art = derived.get("candidate_artifact")
        if cand_art is not None:
            _store_candidate_artifact(root, cand_art)
        cand_snap = derived["candidate_snapshot"]
        _store_snapshot(root, cand_snap)
        # Validate the snapshot by its persisted bytes through the same
        # loader graph/context use, against the policy and the receipts
        # the rederived plan expects, before preparing the generation.
        persisted_snap = _load_snapshot(root, cand_snap["snapshot_sha256"])
        if persisted_snap["policy_sha256"] != policy_sha:
            raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                                 "persisted candidate snapshot policy mismatch")
        if canonical_bytes(persisted_snap) != canonical_bytes(cand_snap):
            raise WorkspaceError("IDENTITY_MISMATCH", "SNAPSHOT_PERSIST_INVALID",
                                 "persisted candidate snapshot does not match the admitted candidate")
        new_current = {"schema": SCHEMA_CURRENT,
                       "generation": (current["generation"] + 1) if current else 1,
                       "snapshot_sha256": cand_snap["snapshot_sha256"],
                       "previous_snapshot_sha256": current["snapshot_sha256"] if current else None}
        _prepare_generation_record(root, new_current, "apply")
        _fail_result = _publish_pointer(root, new_current, "apply", previous_current=current)
        if _fail_result is not None:
            return _fail_result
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
    _begin_proof_deadline()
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
        current = root.read_current()
        if current is None:
            raise WorkspaceError("REVISION_MISMATCH", "NO_ACTIVE_SNAPSHOT",
                                 "rollback requires an active snapshot")
        if snapshot_sha == current["snapshot_sha256"]:
            raise WorkspaceError("INVALID_REQUEST", "TARGET_ALREADY_ACTIVE",
                                 "rollback target is already the active snapshot")
        history = _ensure_accepted_chain(root, current)
        if snapshot_sha not in {e["snapshot_sha256"] for e in history}:
            raise WorkspaceError("REVISION_MISMATCH", "TARGET_NOT_ACCEPTED",
                                 "rollback target was never accepted (built-only or unknown snapshot)")
        snap = _load_snapshot(root, snapshot_sha)
        if snap["policy_sha256"] != policy_sha:
            raise WorkspaceError("POLICY_MISMATCH", "POLICY_MISMATCH",
                                 "snapshot policy does not match policy file")
        lock = _load_lock_from_cache(root, snap["lock_sha256"])
        rebuilt, _p, _r, _pkgs, _meta = _build_snapshot(root, lock, snap["lock_sha256"],
                                                        policy, policy_sha, policy_json)
        if rebuilt["snapshot_sha256"] != snapshot_sha:
            raise WorkspaceError("IDENTITY_MISMATCH", "IDENTITY_MISMATCH",
                                 "rebuilt snapshot differs from stored snapshot")
        new_current = {"schema": SCHEMA_CURRENT,
                       "generation": current["generation"] + 1,
                       "snapshot_sha256": snapshot_sha,
                       "previous_snapshot_sha256": current["snapshot_sha256"]}
        _prepare_generation_record(root, new_current, "rollback")
        fail = _publish_pointer(root, new_current, "rollback", previous_current=current)
        if fail is not None:
            return fail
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
