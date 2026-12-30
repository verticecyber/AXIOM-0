#!/usr/bin/env python3
"""Exercise the installed F44 release from a directory outside its source tree."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

import axiomc
from axiomc.host_abi_ndjson import FrameReader
from prepare_phase44 import prepare


def run_cli(*args, rc=0):
    result = subprocess.run([sys.executable, "-m", "axiomc.cli", *map(str, args)],
                            capture_output=True, text=True, timeout=60)
    if result.returncode != rc:
        raise AssertionError((result.args, result.returncode, result.stdout, result.stderr))
    return json.loads(result.stdout)


def verify_offline(root, lock, policy, artifact_dir):
    args = ["pkg", "workspace", "--root", root, "build", "--lock", lock,
            "--offline", "--policy", policy, "--json"]
    first = run_cli(*args)
    second = run_cli(*args)
    assert first["result"]["snapshot_sha256"] == second["result"]["snapshot_sha256"]
    lock_obj = json.loads(lock.read_bytes())
    variant = lock.with_name("divergent-lock.json")
    lock_obj["packages"].pop()
    variant.write_text(json.dumps(lock_obj) + "\n", encoding="utf-8")
    tampered = [variant if arg == lock else arg for arg in args]
    negative = run_cli(*tampered, rc=1)
    assert negative["status"] == "IDENTITY_MISMATCH", negative
    artifact = next(iter(artifact_dir.iterdir()))
    held = artifact.with_name(artifact.name + ".held")
    artifact.rename(held)
    try:
        missing = run_cli(*args, rc=1)
        assert missing["status"] == "OFFLINE_MISSING", missing
    finally:
        held.rename(artifact)
    return first["result"]["snapshot_sha256"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path)
    args = parser.parse_args()
    module = Path(axiomc.__file__).resolve()
    assert args.source_root.resolve() not in module.parents, module
    assert args.source_root.resolve() not in (Path.cwd(), *Path.cwd().parents)
    root = Path.cwd() / "fixtures"
    setups = prepare(root, "consultable")
    batch_root = Path(setups["batch"]["wsroot"])
    batch_snapshot = verify_offline(
        batch_root, batch_root.parent / "workspace.lock.json", Path(setups["batch"]["policy"]),
        batch_root / ".axiom/workspace/artifacts")
    proxy_root = root / "proxy/policy/workspace"
    proxy_snapshot = verify_offline(
        proxy_root, proxy_root / ".pilot/workspace.lock.json", root / "proxy/workspace-policy.json",
        proxy_root / ".axiom/workspace/artifacts")
    store = Path.cwd() / "batch.sqlite3"
    batch = run_cli("dogfood", "batch", "ingest", "--workspace", batch_root,
                    "--input", args.input, "--store", store)
    assert batch["committed"] == 3, batch
    migrate = run_cli("dogfood", "batch", "migrate", "--store", store)
    assert migrate["status"] == "MIGRATED", migrate
    report = run_cli("dogfood", "batch", "report", "--store", store, "--json")
    assert report["records"] == 3 and report["sum_amount"] == 12, report

    proxy = setups["proxy"]
    cmd = [sys.executable, "-m", "axiomc.cli", "dogfood", "proxy", "serve",
           "--config", proxy["config"], "--state-dir", proxy["state_dir"]]
    operation = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "f44_record", "arguments": {"request_id": "cold", "operation_key": "cold", "amount": 4}}}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as proc:
        proc.stdin.write(json.dumps(operation).encode() + b"\n")
        proc.stdin.close()
        reader = FrameReader.from_fd(proc.stdout.fileno())
        kind, payload = reader.next_frame(deadline_abs=time.monotonic() + 30)
        assert kind == "frame", kind
        result = json.loads(payload)["result"]["structuredContent"]
        assert result["state"] == "COMPLETED", result
        assert proc.wait(timeout=10) == 0
    export_path = Path.cwd() / "export.json"
    run_cli("dogfood", "proxy", "export", "--state-dir", proxy["state_dir"], "--output", export_path)
    export = json.loads(export_path.read_bytes())
    assert export["balance"]["spent"] == 4 and export["fixture"]["effects"] == 1, export
    fixture = Path(proxy["state_dir"]) / "fixture.sqlite3"
    with closing(sqlite3.connect(fixture.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        assert conn.execute("SELECT key FROM effects").fetchall() == [("cold",)]
    print(json.dumps({
        "status": "PASS", "python": sys.version.split()[0],
        "module": str(module), "proxy_snapshot": proxy_snapshot, "batch_snapshot": batch_snapshot,
        "report_sha256": hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest(),
        "effect_id": result["ledger"]["effect_id"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
