"""Publish and build the stdlib capsule package from an installed wheel."""
import hashlib
import json
from pathlib import Path
import sys

import axiomc
from axiomc import workspace


def write_json(path, payload):
    path.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(result, stage):
    payload, rc = result
    if rc != 0:
        raise SystemExit(f"{stage}: {json.dumps(payload, ensure_ascii=False)}")
    return payload


def main(directory):
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    data = Path(axiomc.__file__).parent / "data"
    packages = sorted(data.glob("stdlib-package-*.json"))
    if len(packages) != 6:
        raise SystemExit("expected six installed stdlib capsule manifests")
    wsroot, registry = root / "ws", root / "registry"
    policy = root / "policy.json"
    policy_sha = write_json(policy, {
        "version": 1, "caps": {},
        "gate": {"min_confidence_bps": 9500, "required_bounds": []},
    })
    roots = []
    published = []
    for package in packages:
        payload = json.loads(package.read_text())
        roots.append({key: payload[key] for key in ("name", "version")})
        result = require(workspace.op_publish(
            str(wsroot), str(package), str(registry), str(policy)), f"publish {payload['name']}")
        published.append(result["status"])
    manifest = root / "workspace.json"
    write_json(manifest, {
        "schema": workspace.SCHEMA_WORKSPACE, "roots": roots,
        "policy_sha256": policy_sha,
    })
    lock = root / "workspace.lock.json"
    locked = require(workspace.op_lock(
        str(wsroot), str(manifest), str(registry), str(policy), str(lock)), "lock")
    built = require(workspace.op_build(
        str(wsroot), str(lock), True, str(policy)), "offline build")
    print(json.dumps({
        "published": published, "locked": locked["status"],
        "built": built["status"], "lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest(),
        "snapshot_sha256": built["result"]["snapshot_sha256"],
    }, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
