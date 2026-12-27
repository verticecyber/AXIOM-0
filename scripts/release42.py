"""F42 release machinery: offline wheelhouse, SPDX SBOM, provenance
manifest, VC projection comparison and verified backup/restore.

Everything here is deterministic given pinned inputs: wheelhouse
downloads are constrained by the hashed uv locks, SBOM entries are
derived from the actual wheel files present, and provenance
verification recomputes every digest from disk (a tampered wheel,
dependency or SBOM refuses instead of being silently accepted).
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

_LOCK_ENTRY_RE = re.compile(r"^([A-Za-z0-9_.\-]+)==([^\s\\]+)\s*\\?\s*$")
_LOCK_HASH_RE = re.compile(r"--hash=sha256:([0-9a-f]{64})")


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_lock(path) -> list:
    entries = []
    current = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        match = _LOCK_ENTRY_RE.match(line)
        if match:
            current = {"name": match.group(1), "version": match.group(2),
                       "hashes": []}
            entries.append(current)
            continue
        hash_match = _LOCK_HASH_RE.search(line)
        if hash_match and current is not None:
            current["hashes"].append(hash_match.group(1))
    return entries


def build_wheelhouse(dest, lock_paths, python_exe=None) -> list:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    exe = python_exe or sys.executable
    for lock in lock_paths:
        cmd = [exe, "-m", "pip", "download", "--require-hashes", "--no-deps",
               "-r", str(lock), "--dest", str(dest)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        if result.returncode != 0:
            raise RuntimeError(
                f"wheelhouse download failed for {lock}:\n"
                + result.stdout[-2000:] + result.stderr[-2000:])
    return sorted(p.name for p in dest.glob("*.whl"))


def _canon_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _wheel_identity(filename: str):
    parts = filename[:-4].split("-")
    if len(parts) < 5:
        raise ValueError(f"unparsable wheel filename: {filename}")
    return _canon_name(parts[0]), parts[1]


def verify_lock_artifacts(wheelhouse_dir, entries) -> None:
    wheelhouse = Path(wheelhouse_dir)
    wheels = {}
    for path in sorted(wheelhouse.glob("*.whl")):
        wheels.setdefault(_wheel_identity(path.name), []).append(path)
    for entry in entries:
        name = (_canon_name(entry["name"]), entry["version"])
        matches = wheels.get(name, ())
        if not matches:
            raise ValueError(f"lock entry absent from wheelhouse: {entry['name']}")
        if not any(sha256_file(path) in entry["hashes"] for path in matches):
            raise ValueError(f"wheel hash outside lock: {entry['name']}")


def generate_sbom(wheel_path, wheelhouse_dir, source_commit: str,
                  source_tree: str, created: str, candidate_version: str,
                  lock_entries=None) -> dict:
    packages = []
    wheelhouse = Path(wheelhouse_dir)
    allowed = None
    if lock_entries is not None:
        allowed = {(_canon_name(e["name"]), e["version"]) for e in lock_entries}
    for whl in sorted(wheelhouse.glob("*.whl")):
        name, version = _wheel_identity(whl.name)
        if allowed is not None and (name, version) not in allowed:
            continue
        if allowed is not None:
            entry = next(e for e in lock_entries
                         if (_canon_name(e["name"]), e["version"]) == (name, version))
            if entry["hashes"] and sha256_file(whl) not in entry["hashes"]:
                continue
        packages.append({
            "SPDXID": "SPDXRef-Package-" + re.sub(r"[^A-Za-z0-9.\-]+", "-",
                                                  f"{name}-{version}"),
            "name": name,
            "versionInfo": version,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "checksums": [{"algorithm": "SHA-256",
                           "checksumValue": sha256_file(whl)}],
            "externalRefs": [{"referenceCategory": "PACKAGE-MANAGER",
                              "referenceType": "purl",
                              "referenceLocator":
                                  f"pkg:pypi/{name.lower()}@{version}"}],
        })
    packages.append({
        "SPDXID": "SPDXRef-Package-axiom0-candidate",
        "name": "axiom0",
        "versionInfo": candidate_version,
        "downloadLocation": "NOASSERTION",
        "filesAnalyzed": False,
        "supplier": f"Person: AXIOM-0 source {source_commit}",
        "checksums": [{"algorithm": "SHA-256",
                       "checksumValue": sha256_file(wheel_path)}],
        "externalRefs": [{"referenceCategory": "OTHER",
                          "referenceType": "source-tree",
                          "referenceLocator": source_tree}],
    })
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": f"axiom0-{candidate_version}-sbom",
        "documentNamespace":
            f"https://github.com/verticecyber/AXIOM-0/releases/{source_commit}",
        "creationInfo": {"created": created,
                         "creators": ["Tool: scripts/release42.py"]},
        "packages": packages,
    }


def verify_sbom_matches_wheelhouse(sbom: dict, wheelhouse_dir) -> None:
    present = {p.name: sha256_file(p) for p in Path(wheelhouse_dir).glob("*.whl")}
    for package in sbom["packages"]:
        if package["SPDXID"] == "SPDXRef-Package-axiom0-candidate":
            continue
        matches = [(fn, actual) for fn, actual in present.items()
                   if _wheel_identity(fn) == (_canon_name(package["name"]),
                                              package["versionInfo"])]
        if not matches:
            raise ValueError(
                f"SBOM package absent from wheelhouse: {package['name']}")
        expected = package["checksums"][0]["checksumValue"]
        if expected not in {actual for _fn, actual in matches}:
            raise ValueError(
                f"SBOM checksum mismatch for {matches[0][0]}")


def generate_provenance(*, source_commit, source_tree, candidate_version,
                        wheel_path, wheelhouse_dir, lock_entries,
                        oci_manifest_digest=None, oci_config_digest=None,
                        oci_layer_digests=None, receipts=None) -> dict:
    wheelhouse = Path(wheelhouse_dir)
    by_name = {}
    for whl in sorted(wheelhouse.glob("*.whl")):
        name, version = _wheel_identity(whl.name)
        by_name.setdefault((name, version), []).append(whl)
    dependencies = []
    for entry in lock_entries:
        matches = by_name.get((_canon_name(entry["name"]), entry["version"]))
        if not matches:
            raise ValueError(f"lock entry absent from wheelhouse: {entry['name']}")
        whl = None
        digest = None
        for candidate in matches:
            cand_digest = sha256_file(candidate)
            if not entry["hashes"] or cand_digest in entry["hashes"]:
                whl, digest = candidate, cand_digest
                break
        if whl is None:
            raise ValueError(f"wheel hash outside lock for {entry['name']}")
        dependencies.append({"name": entry["name"], "version": entry["version"],
                             "wheel": whl.name, "sha256": digest})
    return {
        "schema": "axiom.release.provenance.v1",
        "source": {"commit": source_commit, "tree": source_tree},
        "candidate": {"name": "axiom0", "version": candidate_version,
                      "wheel": Path(wheel_path).name,
                      "wheel_sha256": sha256_file(wheel_path)},
        "platform": {"os": "linux", "arch": "x86_64",
                     "python_versions": ["3.11", "3.12"]},
        "oci": {"manifest_digest": oci_manifest_digest,
                "config_digest": oci_config_digest,
                "layer_digests": oci_layer_digests or []},
        "dependencies": dependencies,
        "receipts": receipts or {},
    }


def verify_provenance(manifest: dict, wheel_path, wheelhouse_dir,
                      sbom_path, *, source=None, oci_path=None,
                      receipt_root=None) -> None:
    if source is not None and manifest["source"] != source:
        raise ValueError("source commit or tree diverges from provenance")
    if oci_path is not None:
        observed = image_archive_digests(oci_path)
        declared = manifest["oci"]
        if declared != {
                "manifest_digest": "sha256:" + observed["manifest_digest"],
                "config_digest": "sha256:" + observed["config_digest"],
                "layer_digests": ["sha256:" + value for value in observed["layer_digests"]]}:
            raise ValueError("OCI manifest, configuration or layer diverges from provenance")
    if receipt_root is not None:
        root = Path(receipt_root).resolve()
        if not manifest["receipts"]:
            raise ValueError("provenance is missing release receipts")
        for relative, digest in manifest["receipts"].items():
            path = (root / relative).resolve()
            if not path.is_relative_to(root) or sha256_file(path) != digest:
                raise ValueError(f"receipt diverges from provenance: {relative}")
    if sha256_file(wheel_path) != manifest["candidate"]["wheel_sha256"]:
        raise ValueError("candidate wheel SHA-256 diverges from provenance")
    sbom_bytes = Path(sbom_path).read_bytes()
    if hashlib.sha256(sbom_bytes).hexdigest() != manifest.get("sbom_sha256"):
        raise ValueError("SBOM SHA-256 diverges from provenance")
    sbom = json.loads(sbom_bytes.decode("utf-8"))
    verify_sbom_matches_wheelhouse(sbom, wheelhouse_dir)
    wheelhouse = Path(wheelhouse_dir)
    for dep in manifest["dependencies"]:
        whl = wheelhouse / dep["wheel"]
        if not whl.is_file():
            raise ValueError(f"dependency wheel missing: {dep['wheel']}")
        if sha256_file(whl) != dep["sha256"]:
            raise ValueError(f"dependency wheel SHA-256 diverges: {dep['wheel']}")


def require_pure_wasm(module: bytes) -> None:
    from axiomc.wasm_vm import parse_and_validate_wasm

    parsed = parse_and_validate_wasm(module)
    if parsed.imports:
        raise ValueError("Wasm host imports are outside the F42 pure profile")


def vc_projection(receipt: dict) -> dict:
    """The cross-environment VC identity: obligation sequence/kind,
    canonical SMT digest, applied configuration and result class,
    plus node/subject identity and solver/encoding metadata."""
    inner = receipt.get("receipt") or {}
    obligations = []
    for ob in inner.get("obligations", []):
        obligations.append({
            "seq": ob.get("seq"), "kind": ob.get("kind"),
            "smt2_sha256": ob.get("smt2_sha256"), "result": ob.get("result"),
            "node": ob.get("node"),
            "property": ob.get("property"),
            "params": ob.get("params"),
        })
    return {
        "status": receipt.get("status"),
        "verification_status": receipt.get("verification_status"),
        "subject_sha256": receipt.get("subject_sha256"),
        "node_hash": inner.get("node_hash"),
        "source_sha256": inner.get("source_sha256"),
        "config": inner.get("config"),
        "encoding_revision": inner.get("encoding_revision"),
        "z3": inner.get("z3"),
        "obligations": obligations,
    }


def assert_vc_equal(left: dict, right: dict) -> None:
    proj_left, proj_right = vc_projection(left), vc_projection(right)
    if proj_left == proj_right:
        return
    for key in proj_left:
        if proj_left[key] != proj_right[key]:
            if key == "obligations":
                for a, b in zip(proj_left[key], proj_right[key]):
                    if a != b:
                        raise ValueError(
                            f"VC obligation divergence at seq {a.get('seq')}:"
                            f" {a} != {b}")
                raise ValueError("VC obligation count diverges")
            raise ValueError(f"VC projection diverges at {key}: "
                             f"{proj_left[key]!r} != {proj_right[key]!r}")


def backup_workspace(src_dir, backup_dir) -> dict:
    src, dst = Path(src_dir), Path(backup_dir)
    if dst.exists():
        raise ValueError(f"backup destination already exists: {dst}")
    shutil.copytree(src, dst)
    manifest = {}
    for path in sorted(dst.rglob("*")):
        if path.is_file():
            manifest[str(path.relative_to(dst))] = sha256_file(path)
    return manifest


def verify_backup(backup_dir, manifest: dict) -> None:
    base = Path(backup_dir)
    for rel, expected in sorted(manifest.items()):
        path = base / rel
        if not path.is_file():
            raise ValueError(f"backup file missing: {rel}")
        if sha256_file(path) != expected:
            raise ValueError(f"backup file SHA-256 diverges: {rel}")


def image_archive_digests(path) -> dict:
    """Read the actual OCI descriptors and validate the Docker load view."""
    import tarfile

    with tarfile.open(path, "r:*") as archive:
        def read_json(name):
            with archive.extractfile(name) as payload:
                return json.load(payload)

        def check_blob(descriptor):
            digest = descriptor["digest"]
            if re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None:
                raise ValueError("invalid OCI descriptor digest")
            name = "blobs/sha256/" + digest[7:]
            current = archive.getmember(name)
            if current.size != descriptor["size"]:
                raise ValueError(f"OCI blob size diverges: {digest}")
            with archive.extractfile(current) as payload:
                if hashlib.file_digest(payload, "sha256").hexdigest() != digest[7:]:
                    raise ValueError(f"OCI blob content diverges: {digest}")
            return name, digest[7:]

        if read_json("oci-layout") != {"imageLayoutVersion": "1.0.0"}:
            raise ValueError("unsupported OCI image layout")
        index = read_json("index.json")
        if index["schemaVersion"] != 2 or len(index["manifests"]) != 1:
            raise ValueError("expected one OCI image manifest")
        entry = index["manifests"][0]
        manifest_name, manifest_digest = check_blob(entry)
        manifest = read_json(manifest_name)
        config_name, config_digest = check_blob(manifest["config"])
        layers = [check_blob(layer) for layer in manifest["layers"]]
        docker_manifest = read_json("manifest.json")
        if docker_manifest != [{
                "Config": config_name,
                "RepoTags": [entry["annotations"]["org.opencontainers.image.ref.name"]],
                "Layers": [name for name, _digest in layers]}]:
            raise ValueError("Docker load entries diverge from OCI descriptors")
        return {"manifest_digest": manifest_digest, "config_digest": config_digest,
                "layer_digests": [digest for _name, digest in layers]}


def normalize_image_tar(export_tar_path, out_tar_path, epoch: int,
                        repo_tag: str) -> dict:
    """Build a deterministic OCI image layout with Docker load metadata."""
    import io
    import tarfile

    src = Path(export_tar_path)
    members = []
    with tarfile.open(src, "r:*") as tf:
        for member in tf.getmembers():
            members.append((member.name, member.isdir(), member.mode,
                            member.linkname, member.type))
    members.sort(key=lambda item: item[0])
    layer_path = Path(str(out_tar_path) + ".layer.tmp")
    with tarfile.open(src, "r:*") as tf, open(layer_path, "wb") as raw:
        with tarfile.open(fileobj=raw, mode="w",
                          format=tarfile.USTAR_FORMAT) as out_tf:
            for name, isdir, mode, linkname, typ in members:
                info = tarfile.TarInfo(name)
                info.mtime = epoch
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mode = mode & 0o777
                data = None
                if isdir:
                    info.type = tarfile.DIRTYPE
                elif typ == tarfile.SYMTYPE:
                    info.type = tarfile.SYMTYPE
                    info.linkname = linkname
                elif typ == tarfile.LNKTYPE:
                    info.type = tarfile.LNKTYPE
                    info.linkname = linkname
                else:
                    info.type = tarfile.REGTYPE
                    extracted = tf.extractfile(name)
                    data = extracted.read() if extracted is not None else b""
                    info.size = len(data)
                out_tf.addfile(info, io.BytesIO(data) if data is not None else None)
    layer_digest = sha256_file(layer_path)
    created = _iso_z(epoch)
    config = {
        "architecture": "amd64",
        "os": "linux",
        "created": created,
        "config": {
            "Entrypoint": ["axiom"],
            "Env": ["PATH=/usr/local/bin:/usr/local/sbin:/usr/local/bin:"
                    "/usr/sbin:/usr/bin:/sbin:/bin",
                    "PYTHONDONTWRITEBYTECODE=1"],
            "WorkingDir": "/",
            "User": "65534:65534",
        },
        "rootfs": {"type": "layers", "diff_ids": [f"sha256:{layer_digest}"]},
        "history": [{"created": created,
                     "created_by": "axiom0 release42 deterministic flatten"}],
    }
    config_bytes = json.dumps(config, separators=(",", ":"),
                              sort_keys=True).encode("utf-8")
    config_digest = hashlib.sha256(config_bytes).hexdigest()
    def descriptor(kind, digest, size):
        return {"mediaType": f"application/vnd.oci.image.{kind}",
                "digest": f"sha256:{digest}", "size": size}

    def canonical(data):
        return json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")

    manifest = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.manifest.v1+json",
        "config": descriptor("config.v1+json", config_digest, len(config_bytes)),
        "layers": [descriptor("layer.v1.tar", layer_digest, layer_path.stat().st_size)],
    }
    manifest_bytes = canonical(manifest)
    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
    entry = descriptor("manifest.v1+json", manifest_digest, len(manifest_bytes))
    entry["annotations"] = {"org.opencontainers.image.ref.name": repo_tag}
    index = {"schemaVersion": 2, "manifests": [entry]}

    config_name = f"blobs/sha256/{config_digest}"
    layer_name = f"blobs/sha256/{layer_digest}"
    docker_manifest = [{"Config": config_name, "RepoTags": [repo_tag], "Layers": [layer_name]}]
    files = {
        "oci-layout": canonical({"imageLayoutVersion": "1.0.0"}),
        "index.json": canonical(index),
        "manifest.json": canonical(docker_manifest),
        config_name: config_bytes,
        f"blobs/sha256/{manifest_digest}": manifest_bytes,
    }
    try:
        with tarfile.open(out_tar_path, "w", format=tarfile.USTAR_FORMAT) as archive:
            for name, content in sorted({**files, layer_name: layer_path}.items()):
                info = tarfile.TarInfo(name)
                info.mtime = epoch
                info.mode = 0o644
                if isinstance(content, Path):
                    info.size = content.stat().st_size
                    with content.open("rb") as payload:
                        archive.addfile(info, payload)
                else:
                    info.size = len(content)
                    archive.addfile(info, io.BytesIO(content))
    finally:
        layer_path.unlink()
    return image_archive_digests(out_tar_path)


def _iso_z(epoch: int) -> str:
    import datetime
    return datetime.datetime.fromtimestamp(
        epoch, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def restore_backup(backup_dir, manifest: dict, dest_dir) -> None:
    verify_backup(backup_dir, manifest)
    dest = Path(dest_dir)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"restore destination non-empty: {dest}")
    shutil.copytree(backup_dir, dest, dirs_exist_ok=True)
