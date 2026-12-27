"""F41 -> F42 compatibility driver (invoked by scripts/check_phase42.sh).

Runs under the compat venv python (installed axiomc). Modes:
  setup-old  <wsroot> <dir>            materialize F40 workspace + rules,
                                       serve k-7 submit, print readback JSON
  verify     <wsroot> <ws-pol> <hp> <key>
                                       status the key, print readback JSON
  backup     <src> <dst>               verified backup + manifest file
  restore    <backup> <manifest> <dst> verified restore (refuses tamper)
State readbacks come from fresh SQLite connections, never from the
supervisor's own receipts alone.
"""
import hashlib
import importlib.util
import json
import os
import select
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import release42  # noqa: E402

from axiomc import workspace as ws  # noqa: E402

DIGEST_POLICY = {"version": 1, "caps": {},
                 "gate": {"min_confidence_bps": 9500, "required_bounds": []}}
PIN_RESERVE = "6253daf79f0b1fc4db2c4a2aae84ca9bca21386db3cd8c22119044b6b9354ef4"
PIN_RECONCILE = "ec9a7d152dd559baa8ed611d2a583c9793c800440fd3e353638aa78d9792fc5d"


def materialize(base: Path) -> dict:
    wsroot = str(base / "ws")
    registry = str(base / "reg")
    Path(wsroot).mkdir(parents=True, exist_ok=True)
    Path(registry).mkdir(parents=True, exist_ok=True)
    policy_path = base / "policy.json"
    policy_path.write_text(json.dumps(DIGEST_POLICY, indent=2) + "\n")
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    for name in ("base", "tarifa", "venda", "lote"):
        result, rc = ws.op_publish(
            wsroot, str(ROOT / "examples" / "fubu_phase40" / name / "package.json"),
            registry, str(policy_path))
        assert rc == 0, result
    manifest = {"schema": ws.SCHEMA_WORKSPACE,
                "roots": [{"name": "venda", "version": "1.0.0"},
                          {"name": "lote", "version": "1.0.0"}],
                "policy_sha256": policy_sha}
    mpath = base / "manifest.json"
    mpath.write_text(json.dumps(manifest, indent=2) + "\n")
    lock_path = base / "workspace.lock.json"
    result, rc = ws.op_lock(wsroot, str(mpath), registry, str(policy_path), str(lock_path))
    assert rc == 0, result
    lock = json.loads(lock_path.read_text())
    result, rc = ws.op_build(wsroot, str(lock_path), True, str(policy_path))
    assert rc == 0, result
    snap = result["result"]["snapshot_sha256"]
    prop = {"schema": ws.SCHEMA_PROPOSAL, "expected_current": "none",
            "scope": "implementation_only", "operation": "bootstrap", "target": None,
            "candidate_lock_sha256": ws.obj_sha256(lock), "affected_callers": [],
            "cases": [{"target": "venda@1.0.0:checkout", "input": [0],
                       "expected": 8, "kind": "reference"},
                      {"target": "venda@1.0.0:checkout", "input": [7],
                       "expected": 15, "kind": "regression"}],
            "change": {"snapshot_sha256": snap}}
    auth = {"schema": ws.SCHEMA_AUTHORIZATION, "expected_current": "none",
            "proposal_sha256": ws.obj_sha256(prop),
            "allowed_scope": "implementation_only", "policy_sha256": policy_sha}
    ppath, apath, plan = base / "prop.json", base / "auth.json", base / "plan.json"
    ppath.write_text(json.dumps(prop, indent=2) + "\n")
    apath.write_text(json.dumps(auth, indent=2) + "\n")
    result, rc = ws.op_preview(wsroot, str(ppath), str(apath), str(policy_path), str(plan))
    assert rc == 0, result
    result, rc = ws.op_apply(wsroot, str(plan), str(apath), str(policy_path), "none")
    assert rc == 0, result
    rules = Path(wsroot) / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    for fname, pin in (("reserve_budget.ax", PIN_RESERVE),
                       ("reconcile_delta.ax", PIN_RECONCILE)):
        data = (ROOT / "examples" / "fubu_phase38" / fname).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pin
        (rules / fname).write_bytes(data)
    host_policy = {"schema": "axiom.host.policy.v1",
                   "capabilities": ["reserve.local.v1"],
                   "peer_mode": "reconcilable", "workers": 1, "budget_limit": 10}
    hp_path = base / "host-policy.json"
    hp_path.write_text(json.dumps(host_policy, indent=2) + "\n")
    return {"wsroot": wsroot, "policy": str(policy_path), "host_policy": str(hp_path)}


class _Pump:
    def __init__(self, fd):
        self.fd = fd
        os.set_blocking(fd, False)
        self.buf = bytearray()

    def readline(self, timeout=30.0):
        deadline = time.monotonic() + timeout
        while True:
            nl = self.buf.find(b"\n")
            if nl >= 0:
                line = bytes(self.buf[:nl + 1])
                del self.buf[:nl + 1]
                return line
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError("timeout waiting for supervisor reply")
            ready, _, _ = select.select([self.fd], [], [], min(remaining, 0.5))
            if ready:
                chunk = os.read(self.fd, 65536)
                if not chunk:
                    raise AssertionError("supervisor stdout EOF")
                self.buf.extend(chunk)


def serve_once(wsroot, ws_policy, hp_path, frames):
    err_path = Path(tempfile.gettempdir()) / f"f42-compat-{os.getpid()}.stderr"
    err = open(err_path, "wb")
    axiom = str(Path(sys.executable).with_name("axiom"))
    proc = subprocess.Popen(
        [axiom, "host", "serve", "--workspace", wsroot,
         "--workspace-policy", ws_policy, "--host-policy", hp_path],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
        cwd=str(ROOT), start_new_session=True, bufsize=0)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if "serve ready" in err_path.read_text(errors="replace"):
                break
            if proc.poll() is not None:
                raise AssertionError(
                    "supervisor exited before ready:\n"
                    + err_path.read_text(errors="replace"))
            time.sleep(0.05)
        else:
            raise AssertionError("supervisor readiness timeout")
        pump = _Pump(proc.stdout.fileno())
        replies = []
        for frame in frames:
            proc.stdin.write((json.dumps(frame) + "\n").encode())
            proc.stdin.flush()
            replies.append(json.loads(pump.readline()))
        proc.stdin.close()
        rc = proc.wait(timeout=30)
        assert rc == 0, rc
        return replies
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
        err.close()


def readback(wsroot):
    host = Path(wsroot) / ".axiom" / "host"
    ledger = sqlite3.connect(f"file:{host / 'ledger.sqlite3'}?mode=ro", uri=True)
    ledger.row_factory = sqlite3.Row
    try:
        balance = dict(ledger.execute("SELECT * FROM balance").fetchone())
        requests = [dict(r) for r in ledger.execute(
            "SELECT key, amount, sequence, state, effect_id FROM requests"
            " ORDER BY sequence")]
    finally:
        ledger.close()
    peer = sqlite3.connect(f"file:{host / 'peer.sqlite3'}?mode=ro", uri=True)
    try:
        effects = peer.execute(
            "SELECT key, amount, effect_id FROM effects ORDER BY key").fetchall()
        emits = peer.execute(
            "SELECT COUNT(*) FROM emissions WHERE op='EMIT'").fetchone()[0]
    finally:
        peer.close()
    return {"balance": balance, "requests": requests,
            "effects": effects, "emits": emits}


def main(argv) -> int:
    mode = argv[1]
    if mode == "setup-old":
        base = Path(argv[2])
        base.mkdir(parents=True, exist_ok=True)
        info = materialize(base)
        frames = [{"schema": "axiom.host.request.v1", "id": "s1",
                   "op": "submit", "key": "k-7", "amount": 7}]
        replies = serve_once(info["wsroot"], info["policy"],
                             info["host_policy"], frames)
        assert replies[0]["status"] == "OK", replies
        print("SETUP_JSON=" + json.dumps({**info, "readback": readback(info["wsroot"])}))
        return 0
    if mode == "verify":
        wsroot, ws_policy, hp_path, key = argv[2], argv[3], argv[4], argv[5]
        frames = [{"schema": "axiom.host.request.v1", "id": "v1",
                   "op": "status", "key": key}]
        replies = serve_once(wsroot, ws_policy, hp_path, frames)
        print("VERIFY_JSON=" + json.dumps(
            {"reply": replies[0], "readback": readback(wsroot)}))
        return 0
    if mode == "backup":
        src, dst = argv[2], argv[3]
        manifest = release42.backup_workspace(src, dst)
        mpath = Path(dst).with_suffix(".manifest.json")
        mpath.write_text(json.dumps(manifest, indent=2) + "\n")
        print(f"BACKUP_MANIFEST={mpath}")
        return 0
    if mode == "restore":
        backup, mpath, dest = argv[2], argv[3], argv[4]
        manifest = json.loads(Path(mpath).read_text())
        release42.restore_backup(backup, manifest, dest)
        print(f"RESTORED={dest}")
        return 0
    raise SystemExit(f"unknown mode: {mode}")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
