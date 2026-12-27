"""Phase 41 (AX-HOST-ABI): host capability ABI, durable ledger,
structured execution and recovery gates G41-ABI / G41-LEDGER /
G41-RECOVERY / G41-BOUNDS / G41-MIGRATE.

The supervisor under test is always the real CLI subprocess
(`axiom host serve`) over a real F40 workspace materialized through
the public workspace APIs, with a real peer subprocess per worker
over socketpair(AF_UNIX, SOCK_STREAM). Crash/concurrency tests
synchronize through explicit barrier files (peer-held EMIT replies
and supervisor pause checkpoints), never through estimated delays.
"""
import fcntl
import hashlib
import json
import os
import select
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from axiomc import workspace as ws

F38 = ROOT / "examples" / "fubu_phase38"
F41_EXAMPLES = ROOT / "examples" / "fubu_phase41"
PIN_RESERVE = "6253daf79f0b1fc4db2c4a2aae84ca9bca21386db3cd8c22119044b6b9354ef4"
PIN_RECONCILE = "ec9a7d152dd559baa8ed611d2a583c9793c800440fd3e353638aa78d9792fc5d"
DIGEST_POLICY = {"version": 1, "caps": {},
                 "gate": {"min_confidence_bps": 9500, "required_bounds": []}}


def _materialize(base: Path) -> dict:
    """Activated F40 workspace from examples/fubu_phase40 (public APIs),
    with the pinned F38 rules materialized under rules/."""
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
        data = (F38 / fname).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pin
        (rules / fname).write_bytes(data)
    return {"wsroot": wsroot, "policy": str(policy_path),
            "token": result["result"]["token"], "snapshot": snap,
            "lock_sha256": ws.obj_sha256(lock), "policy_sha256": policy_sha}


def _wait_until(predicate, timeout: float, desc: str):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError(f"timeout waiting for {desc}")


class _LinePump:
    def __init__(self, fd: int):
        self.fd = fd
        os.set_blocking(fd, False)
        self.buf = bytearray()

    def readline(self, timeout: float) -> bytes:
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
                    raise AssertionError("supervisor stdout reached EOF")
                self.buf.extend(chunk)


class _Serve:
    def __init__(self, test: unittest.TestCase, wsroot: str, ws_policy: str,
                 host_policy: str, env_extra=None, stdout_pipe=None):
        self.test = test
        self.wsroot = wsroot
        self.err_path = Path(test._tmp.name) / f"serve-{id(self)}.stderr"
        err_fh = open(self.err_path, "wb")
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT) + (os.pathsep + env["PYTHONPATH"]
                                         if env.get("PYTHONPATH") else "")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        if env_extra:
            env.update(env_extra)
        if stdout_pipe is None:
            stdout_target = subprocess.PIPE
            pump_fd = None
        else:
            stdout_target, pump_fd = stdout_pipe
        self.proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "axiomc.cli", "host", "serve",
             "--workspace", wsroot, "--workspace-policy", ws_policy,
             "--host-policy", host_policy],
            stdin=subprocess.PIPE, stdout=stdout_target, stderr=err_fh,
            cwd=str(ROOT), env=env, start_new_session=True, bufsize=0)
        test._procs.append(self.proc)
        self._err_fh = err_fh
        if pump_fd is None:
            pump_fd = self.proc.stdout.fileno()
        self.pump = _LinePump(pump_fd)
        self._wait_ready()

    def _stderr_text(self) -> str:
        try:
            return self.err_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def _wait_ready(self):
        def ready():
            if "serve ready" in self._stderr_text():
                return True
            if self.proc.poll() is not None:
                raise AssertionError(
                    f"supervisor exited rc={self.proc.returncode} before ready:\n"
                    + self._stderr_text())
            return False
        _wait_until(ready, 30.0, "supervisor ready")

    def peer_pids(self):
        pids = []
        for line in self._stderr_text().splitlines():
            if "peer slot=" in line and "pid=" in line:
                try:
                    pids.append(int(line.split("pid=")[1].split()[0]))
                except (IndexError, ValueError):
                    pass
        return pids

    def send(self, obj: dict) -> None:
        self.proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def send_raw(self, data: bytes) -> None:
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def recv(self, timeout: float = 20.0) -> dict:
        return json.loads(self.pump.readline(timeout))

    def recv_ids(self, ids, timeout: float = 30.0) -> dict:
        out = {}
        deadline = time.monotonic() + timeout
        while set(out) != set(ids):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError(f"timeout collecting replies {ids}, got {sorted(out)}")
            reply = self.recv(timeout=remaining)
            if reply.get("id") in ids:
                out[reply["id"]] = reply
        return out

    def close(self):
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        try:
            rc = self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.kill9()
            raise AssertionError("supervisor did not exit on stdin EOF")
        self._err_fh.close()
        if self.proc.stdout is not None:
            try:
                self.proc.stdout.close()
            except OSError:
                pass
        return rc

    def kill9(self):
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            try:
                self.proc.kill()
            except ProcessLookupError:
                pass
        self.proc.wait(timeout=10)
        self._err_fh.close()
        if self.proc.stdout is not None:
            try:
                self.proc.stdout.close()
            except OSError:
                pass


def _ledger_dump(wsroot: str):
    path = Path(wsroot) / ".axiom" / "host" / "ledger.sqlite3"
    if not path.is_file():
        return None
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        dump = {"user_version": conn.execute("PRAGMA user_version").fetchone()[0],
                "integrity": conn.execute("PRAGMA integrity_check").fetchone()[0],
                "balance": [dict(r) for r in conn.execute("SELECT * FROM balance")],
                "requests": [dict(r) for r in conn.execute(
                    "SELECT key, fingerprint, amount, sequence, state, effect_id, cause"
                    " FROM requests ORDER BY sequence")],
                "intents": [dict(r) for r in conn.execute(
                    "SELECT key, status, effect_id FROM intents ORDER BY key")],
                "confirmations": [dict(r) for r in conn.execute(
                    "SELECT key, effect_id, peer_status FROM confirmations ORDER BY key")]}
        return dump
    finally:
        conn.close()


def _peer_dump(wsroot: str):
    path = Path(wsroot) / ".axiom" / "host" / "peer.sqlite3"
    if not path.is_file():
        return {"effects": [], "emissions": []}
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        effects = conn.execute(
            "SELECT key, amount, effect_id FROM effects ORDER BY key").fetchall()
        emissions = conn.execute(
            "SELECT op, result_status, key FROM emissions ORDER BY id").fetchall()
        return {"effects": effects, "emissions": emissions}
    finally:
        conn.close()


def _emission_counts(peer: dict):
    emit = sum(1 for op, _s, _k in peer["emissions"] if op == "EMIT")
    lookup = sum(1 for op, _s, _k in peer["emissions"] if op == "LOOKUP")
    return emit, lookup


def _req(rid, op, key, amount=None):
    obj = {"schema": "axiom.host.request.v1", "id": rid, "op": op, "key": key}
    if amount is not None:
        obj["amount"] = amount
    return obj


def _run_cli(args, timeout=30.0, cwd=None):
    return subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", *args],
                          cwd=str(cwd or ROOT), capture_output=True, text=True,
                          timeout=timeout)


def _serve_startup(wsroot, ws_policy, hp_path, env_extra=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-B", "-m", "axiomc.cli", "host", "serve",
         "--workspace", wsroot, "--workspace-policy", ws_policy,
         "--host-policy", hp_path],
        input=b"", capture_output=True, timeout=60, cwd=str(ROOT), env=env)


class TestPhase41HostAbi(unittest.TestCase):
    _template = None
    _template_dir = None

    @classmethod
    def setUpClass(cls):
        cls._template_dir = tempfile.TemporaryDirectory(prefix="f41-template-")
        cls._template = _materialize(Path(cls._template_dir.name) / "proj")

    @classmethod
    def tearDownClass(cls):
        cls._template_dir.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="f41-case-")
        self._procs = []
        self.base = Path(self._tmp.name) / "proj"
        shutil.copytree(Path(self._template_dir.name) / "proj", self.base)
        self.wsroot = str(self.base / "ws")
        self.ws_policy = str(self.base / "policy.json")
        self.barrier = Path(self._tmp.name) / "barriers"
        self.barrier.mkdir(parents=True, exist_ok=True)

    def _reset_case(self):
        for proc in self._procs:
            try:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=10)
            except (ProcessLookupError, PermissionError, subprocess.TimeoutExpired):
                pass
        self._tmp.cleanup()
        self.setUp()

    def tearDown(self):
        for proc in self._procs:
            try:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=10)
            except (ProcessLookupError, PermissionError, subprocess.TimeoutExpired):
                pass
        self._tmp.cleanup()

    def host_policy(self, label="hp", capabilities=("reserve.local.v1",),
                    peer_mode="reconcilable", workers=2, budget_limit=10):
        obj = {"schema": "axiom.host.policy.v1",
               "capabilities": list(capabilities), "peer_mode": peer_mode,
               "workers": workers, "budget_limit": budget_limit}
        path = self.base / f"{label}.json"
        path.write_text(json.dumps(obj, indent=2) + "\n")
        return str(path)

    def serve(self, hp_path, env_extra=None, stdout_pipe=None):
        return _Serve(self, self.wsroot, self.ws_policy, hp_path, env_extra,
                      stdout_pipe=stdout_pipe)

    def assert_proc_gone(self, pid, timeout=10.0):
        _wait_until(lambda: not Path(f"/proc/{pid}").exists(), timeout,
                    f"process {pid} reaped")

    # -- G41-ABI -----------------------------------------------------------
    def test_g41_abi_positive_k7_and_capsule_proofs(self):
        for fname, pin in (("reserve_budget.ax", PIN_RESERVE),
                           ("reconcile_delta.ax", PIN_RECONCILE)):
            rule = Path(self.wsroot) / "rules" / fname
            self.assertEqual(hashlib.sha256(rule.read_bytes()).hexdigest(), pin)
            out = _run_cli(["check", str(rule), "--json"], timeout=180)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertEqual(json.loads(out.stdout)["status"], "PROVED")
        hp = self.host_policy()
        sup = self.serve(hp)
        sup.send(_req("r1", "submit", "k-7", 7))
        rep = sup.recv()
        self.assertEqual(rep["id"], "r1")
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual(rep["result"], {"key": "k-7", "sequence": 1,
                                         "state": "COMPLETED", "amount": 7,
                                         "limit": 10, "spent": 7, "reserved": 0,
                                         "effect_id": rep["result"]["effect_id"]})
        self.assertIsNotNone(rep["result"]["effect_id"])
        rec = rep["receipt"]
        self.assertEqual(set(rec), {
            "schema", "workspace_token", "workspace_snapshot_sha256",
            "workspace_lock_sha256", "workspace_policy_sha256",
            "host_policy_sha256", "rule_sha256", "request_sha256", "sequence",
            "state", "authority", "origin", "ownership", "bounds",
            "wall_elapsed_ms", "replay_ticks_ms", "peer_evidence_sha256"})
        self.assertEqual(rec["schema"], "axiom.host.receipt.v1")
        self.assertEqual(rec["workspace_token"], self._template["token"])
        self.assertEqual(rec["workspace_snapshot_sha256"], self._template["snapshot"])
        self.assertEqual(rec["workspace_lock_sha256"], self._template["lock_sha256"])
        self.assertEqual(rec["workspace_policy_sha256"], self._template["policy_sha256"])
        self.assertEqual(rec["host_policy_sha256"],
                         hashlib.sha256(Path(hp).read_bytes()).hexdigest())
        self.assertEqual(rec["rule_sha256"], PIN_RESERVE)
        self.assertEqual(rec["authority"], "reserve.local.v1")
        self.assertEqual(rec["origin"], "local-stdio")
        self.assertEqual(rec["sequence"], 1)
        self.assertEqual(rec["state"], "COMPLETED")
        self.assertIsNotNone(rec["peer_evidence_sha256"])
        self.assertEqual(rec["bounds"]["as_bytes"], 268435456)
        self.assertEqual(rec["bounds"]["deadline_ms"], 5000)
        # Idempotent resubmission: same material result, no second emission.
        sup.send(_req("r2", "submit", "k-7", 7))
        rep2 = sup.recv()
        self.assertEqual(rep2["result"]["effect_id"], rep["result"]["effect_id"])
        # Capsule budget refusal: 7 spent of 10, request 8 exceeds.
        sup.send(_req("r3", "submit", "k-8", 8))
        rep3 = sup.recv()
        self.assertEqual(rep3["status"], "DENIED", rep3)
        self.assertEqual(rep3["error"]["code"], "BUDGET_EXCEEDED", rep3)
        sup.send(_req("r4", "submit", "k-3", 3))
        rep4 = sup.recv()
        self.assertEqual(rep4["result"]["sequence"], 2)
        self.assertEqual(rep4["result"]["spent"], 10)
        self.assertEqual(sup.close(), 0)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(_emission_counts(peer), (2, 0))
        self.assertEqual(sorted(e[0] for e in peer["effects"]), ["k-3", "k-7"])

    def test_g41_abi_negatives(self):
        # (a) empty capability refuses at startup before any state exists.
        hp_empty = self.host_policy("hp-empty", capabilities=())
        out = _serve_startup(self.wsroot, self.ws_policy, hp_empty)
        self.assertEqual(out.returncode, 1, out.stdout)
        reply = json.loads(out.stdout.decode().splitlines()[0])
        self.assertEqual((reply["status"], reply["error"]["code"], reply["id"]),
                         ("DENIED", "CAPABILITY_DENIED", None))
        self.assertFalse((Path(self.wsroot) / ".axiom/host/ledger.sqlite3").exists())
        self.assertFalse((Path(self.wsroot) / ".axiom/host/peer.sqlite3").exists())

        hp = self.host_policy(budget_limit=1000)
        sup = self.serve(hp)
        # (b) duplicate JSON key -> BAD_REQUEST id null; server survives.
        sup.send_raw(b'{"schema":"axiom.host.request.v1","schema":"x","id":"d1",'
                     b'"op":"submit","key":"k-1","amount":1}\n')
        rep = sup.recv()
        self.assertEqual((rep["status"], rep["error"]["code"], rep["id"]),
                         ("ERROR", "BAD_REQUEST", None), rep)
        # (c) unknown schema version -> BAD_REQUEST with readable id.
        sup.send({"schema": "axiom.host.request.v2", "id": "v2", "op": "submit",
                  "key": "k-1", "amount": 1})
        rep = sup.recv()
        self.assertEqual((rep["error"]["code"], rep["id"]), ("BAD_REQUEST", "v2"))
        # (d) extra field -> BAD_REQUEST.
        bad = _req("x1", "submit", "k-1", 1); bad["path"] = "/etc/passwd"
        sup.send(bad)
        self.assertEqual(sup.recv()["error"]["code"], "BAD_REQUEST")
        # (e) bool amount is not an integer.
        sup.send_raw(b'{"schema":"axiom.host.request.v1","id":"b1","op":"submit",'
                     b'"key":"k-1","amount":true}\n')
        self.assertEqual(sup.recv()["error"]["code"], "BAD_REQUEST")
        # (f) unknown op, bad amount domain, bad key, empty id.
        sup.send({"schema": "axiom.host.request.v1", "id": "o1", "op": "explode",
                  "key": "k-1"})
        self.assertEqual(sup.recv()["error"]["code"], "BAD_REQUEST")
        sup.send(_req("a0", "submit", "k-1", 0))
        self.assertEqual(sup.recv()["error"]["code"], "BAD_REQUEST")
        sup.send(_req("a1", "submit", "k-1", 1000001))
        self.assertEqual(sup.recv()["error"]["code"], "BAD_REQUEST")
        sup.send(_req("k9", "submit", "bad key!", 1))
        self.assertEqual(sup.recv()["error"]["code"], "BAD_REQUEST")
        # (g) frame of exactly 16384 bytes (incl LF) passes the decoder.
        base_frame = json.dumps(_req("pad1", "submit", "k-pad", 1)).encode()
        padded = base_frame[:-1] + b" " * (16383 - len(base_frame)) + b"}\n"
        self.assertEqual(len(padded), 16384)
        sup.send_raw(padded)
        rep = sup.recv()
        self.assertEqual(rep["status"], "OK", rep)
        # (h) 16385-byte frame -> FRAME_TOO_LARGE, then the server still works.
        big = base_frame[:-1] + b" " * (16384 - len(base_frame)) + b"}\n"
        self.assertEqual(len(big), 16385)
        sup.send_raw(big)
        rep = sup.recv()
        self.assertEqual((rep["status"], rep["error"]["code"], rep["id"]),
                         ("ERROR", "FRAME_TOO_LARGE", None), rep)
        sup.send(_req("ok1", "submit", "k-2", 2))
        self.assertEqual(sup.recv()["status"], "OK")
        # (i) status/resume of unknown key.
        sup.send(_req("s1", "status", "nope"))
        rep = sup.recv()
        self.assertEqual((rep["status"], rep["error"]["code"]),
                         ("ERROR", "KEY_NOT_FOUND"))
        sup.send(_req("s2", "resume", "nope"))
        self.assertEqual(sup.recv()["error"]["code"], "KEY_NOT_FOUND")
        self.assertEqual(sup.close(), 0)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(sorted(r["key"] for r in dump["requests"]), ["k-2", "k-pad"])

        # (j) diverged workspace policy at startup: refusal, ledger untouched.
        before = _ledger_dump(self.wsroot)
        bad_policy = self.base / "bad-policy.json"
        bad_policy.write_text(json.dumps(
            {"version": 1, "caps": {"x": True},
             "gate": {"min_confidence_bps": 1, "required_bounds": []}}, indent=2) + "\n")
        out = _serve_startup(self.wsroot, str(bad_policy), hp)
        self.assertEqual(out.returncode, 1, out.stdout)
        reply = json.loads(out.stdout.decode().splitlines()[0])
        self.assertEqual(reply["error"]["code"], "WORKSPACE_MISMATCH")
        self.assertEqual(_ledger_dump(self.wsroot), before)

    def test_g41_abi_corrupt_ack_keeps_reservation_uncertain(self):
        hp = self.host_policy()
        sup = self.serve(hp, env_extra={"AXIOM_HOST_PEER_CORRUPT_ACK": "1"})
        sup.send(_req("c1", "submit", "k-7", 7))
        rep = sup.recv()
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["error"]["code"], "PEER_PROTOCOL_ERROR")
        self.assertEqual(rep["result"]["state"], "UNCERTAIN")
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (0, 7))
        self.assertEqual(sup.close(), 0)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(len(peer["effects"]), 1)  # peer persisted before the bad ACK

    # -- G41-LEDGER ---------------------------------------------------------
    def test_g41_ledger_two_supervisors_one_emission(self):
        hp = self.host_policy(workers=1)
        env = {"AXIOM_HOST_PEER_BARRIER_DIR": str(self.barrier),
               "AXIOM_HOST_PAUSE_BEFORE_ISSUED_TRANSITION": "1"}
        sup_a = self.serve(hp, env_extra=env)
        sup_b = self.serve(hp, env_extra=env)
        sup_a.send(_req("a1", "submit", "k-7", 7))
        _wait_until(lambda: len(list(self.barrier.glob(
            "before_issued_transition-k-7.*.ready"))) >= 1,
            20.0, "first supervisor paused before the ISSUED election")
        # B's duplicate submit is read-only (PREPARED projection, no drive);
        # only its resume joins the election.
        sup_b.send(_req("b0", "submit", "k-7", 7))
        rep_b0 = sup_b.recv()
        self.assertEqual(rep_b0["status"], "PENDING", rep_b0)
        self.assertEqual(rep_b0["result"]["state"], "PREPARED")
        sup_b.send(_req("b1", "resume", "k-7"))
        # Both supervisors reach the election checkpoint in PREPARED; the
        # conditional transition must elect exactly one emitter.
        _wait_until(lambda: len(list(self.barrier.glob(
            "before_issued_transition-k-7.*.ready"))) >= 2,
            20.0, "both supervisors paused before the ISSUED election")
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["requests"][0]["state"], "PREPARED")
        self.assertEqual(dump["balance"][0]["reserved"], 7)
        (self.barrier / "before_issued_transition-k-7.release").write_text("go\n")
        _wait_until(lambda: (self.barrier / "peer-emit-k-7.arrived").exists(),
                    20.0, "winner peer holding ACK at barrier")

        def reserved_seen():
            dump = _ledger_dump(self.wsroot)
            return (dump["balance"][0]["spent"] == 0
                    and dump["balance"][0]["reserved"] == 7
                    and len(dump["requests"]) == 1
                    and dump["requests"][0]["sequence"] == 1
                    and dump["intents"][0]["status"] == "OPEN")
        _wait_until(reserved_seen, 20.0, "single durable reservation of 7")
        dump = _ledger_dump(self.wsroot)
        self.assertIn(dump["requests"][0]["state"], ("PREPARED", "ISSUED"))
        (self.barrier / "peer-emit-k-7.release").write_text("go\n")
        rep_a = sup_a.recv()
        rep_b = sup_b.recv()
        self.assertEqual(rep_a["status"], "OK", rep_a)
        self.assertEqual(rep_b["status"], "OK", rep_b)
        self.assertEqual(rep_a["result"]["effect_id"], rep_b["result"]["effect_id"])
        # Budget: reserved-by-completion is spent=7; a new 4 must refuse.
        sup_b.send(_req("b2", "submit", "k-4", 4))
        rep = sup_b.recv()
        self.assertEqual((rep["status"], rep["error"]["code"]),
                         ("DENIED", "BUDGET_EXCEEDED"), rep)
        sup_a.send(_req("a2", "submit", "k-7", 8))
        rep = sup_a.recv()
        self.assertEqual((rep["status"], rep["error"]["code"]),
                         ("DENIED", "KEY_CONFLICT"), rep)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual((dump["balance"][0]["spent"], dump["balance"][0]["reserved"],
                          dump["balance"][0]["next_seq"]), (7, 0, 2))
        self.assertEqual(len(dump["requests"]), 1)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(_emission_counts(peer)[0], 1)
        self.assertEqual(peer["effects"][0][1], 7)
        self.assertEqual(sup_a.close(), 0)
        self.assertEqual(sup_b.close(), 0)
        # Restart resubmission preserves state and effect without re-emitting.
        sup_c = self.serve(hp)
        sup_c.send(_req("c1", "submit", "k-7", 7))
        rep = sup_c.recv()
        self.assertEqual(rep["status"], "OK")
        self.assertEqual(rep["result"]["effect_id"], rep_a["result"]["effect_id"])
        self.assertEqual(sup_c.close(), 0)
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot))[0], 1)

    def test_g41_ledger_peer_rejected_releases_once(self):
        hp = self.host_policy()
        sup = self.serve(hp, env_extra={"AXIOM_HOST_PEER_REJECT_ALL": "1"})
        sup.send(_req("r1", "submit", "k-7", 7))
        rep = sup.recv()
        self.assertEqual((rep["status"], rep["error"]["code"]),
                         ("DENIED", "PEER_REJECTED"), rep)
        self.assertEqual(rep["result"]["state"], "FAILED_KNOWN")
        sup.send(_req("r2", "status", "k-7"))
        rep = sup.recv()
        self.assertEqual(rep["result"]["state"], "FAILED_KNOWN")
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (0, 0))
        self.assertEqual(sup.close(), 0)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual((dump["balance"][0]["spent"], dump["balance"][0]["reserved"]),
                         (0, 0))
        self.assertEqual(dump["intents"][0]["status"], "RELEASED")
        self.assertEqual(_peer_dump(self.wsroot)["effects"], [])

    # -- G41-RECOVERY ---------------------------------------------------------
    def test_g41_recovery_cut_a_after_prepared_commit(self):
        hp = self.host_policy()
        sup = self.serve(hp, env_extra={
            "AXIOM_HOST_BARRIER_DIR": str(self.barrier),
            "AXIOM_HOST_PAUSE_AFTER_PREPARED_COMMIT": "1"})
        peer_pids = sup.peer_pids()
        sup.send(_req("r1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "after_prepared_commit-k-7.ready").exists(),
                    20.0, "pause after PREPARED commit")
        sup.kill9()
        for pid in peer_pids:
            self.assert_proc_gone(pid)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["requests"][0]["state"], "PREPARED")
        self.assertEqual(dump["balance"][0]["reserved"], 7)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(peer["effects"], [])
        self.assertEqual(_emission_counts(peer), (0, 0))
        sup2 = self.serve(hp)
        sup2.send(_req("r2", "resume", "k-7"))
        rep = sup2.recv()
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (7, 0))
        self.assertEqual(sup2.close(), 0)
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (1, 0))

    def _cut_b_setup(self, peer_mode):
        hp = self.host_policy(peer_mode=peer_mode)
        env = {"AXIOM_HOST_PEER_BARRIER_DIR": str(self.barrier)}
        sup = self.serve(hp, env_extra=env)
        peer_pids = sup.peer_pids()
        sup.send(_req("r1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "peer-emit-k-7.arrived").exists(),
                    20.0, "peer persisted effect and held ACK")
        dump = _ledger_dump(self.wsroot)
        # At the emission moment the ISSUED intent is already durable.
        self.assertEqual(dump["requests"][0]["state"], "ISSUED")
        sup.kill9()
        for pid in peer_pids:
            self.assert_proc_gone(pid)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["requests"][0]["state"], "ISSUED")
        self.assertEqual(dump["confirmations"], [])
        self.assertEqual(dump["balance"][0]["reserved"], 7)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(len(peer["effects"]), 1)
        self.assertEqual(_emission_counts(peer), (1, 0))
        return hp

    def test_g41_recovery_cut_b_reconcilable_lookup_found(self):
        hp = self._cut_b_setup("reconcilable")
        sup2 = self.serve(hp)
        sup2.send(_req("r2", "resume", "k-7"))
        rep = sup2.recv()
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (7, 0))
        self.assertEqual(sup2.close(), 0)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(_emission_counts(peer), (1, 1))  # one EMIT, one LOOKUP
        self.assertEqual(len(peer["effects"]), 1)

    def test_g41_recovery_cut_b_opaque_never_resends(self):
        hp = self._cut_b_setup("opaque")
        sup2 = self.serve(hp)
        for rid in ("r2", "r3"):
            sup2.send(_req(rid, "resume", "k-7"))
            rep = sup2.recv()
            self.assertEqual(rep["status"], "PENDING", rep)
            self.assertEqual(rep["result"]["state"], "UNCERTAIN")
            self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (0, 7))
        sup2.send(_req("r4", "status", "k-7"))
        rep = sup2.recv()
        self.assertEqual(rep["result"]["state"], "UNCERTAIN")
        self.assertEqual(sup2.close(), 0)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(_emission_counts(peer), (1, 0))  # no LOOKUP, no re-EMIT
        self.assertEqual(len(peer["effects"]), 1)

    def test_g41_recovery_cut_c_after_confirmation_persist(self):
        hp = self.host_policy()
        sup = self.serve(hp, env_extra={
            "AXIOM_HOST_BARRIER_DIR": str(self.barrier),
            "AXIOM_HOST_PAUSE_AFTER_CONFIRM_PERSIST": "1"})
        peer_pids = sup.peer_pids()
        sup.send(_req("r1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "after_confirm_persist-k-7.ready").exists(),
                    20.0, "pause after confirmation persist")
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(len(dump["confirmations"]), 1)
        self.assertEqual(dump["requests"][0]["state"], "ISSUED")
        sup.kill9()
        for pid in peer_pids:
            self.assert_proc_gone(pid)
        sup2 = self.serve(hp)
        sup2.send(_req("r2", "resume", "k-7"))
        rep = sup2.recv()
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (7, 0))
        self.assertEqual(sup2.close(), 0)
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (1, 0))

    def test_g41_recovery_cut_d_after_issued_before_write(self):
        hp = self.host_policy()
        sup = self.serve(hp, env_extra={
            "AXIOM_HOST_BARRIER_DIR": str(self.barrier),
            "AXIOM_HOST_PAUSE_AFTER_ISSUED_COMMIT": "1"})
        peer_pids = sup.peer_pids()
        sup.send(_req("r1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "after_issued_commit-k-7.ready").exists(),
                    20.0, "pause after ISSUED commit, before first write")
        sup.kill9()
        for pid in peer_pids:
            self.assert_proc_gone(pid)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["requests"][0]["state"], "ISSUED")
        peer = _peer_dump(self.wsroot)
        self.assertEqual(_emission_counts(peer), (0, 0))
        sup2 = self.serve(hp)
        for rid in ("r2", "r3"):
            sup2.send(_req(rid, "resume", "k-7"))
            rep = sup2.recv()
            self.assertEqual(rep["status"], "PENDING", rep)
            self.assertEqual(rep["result"]["state"], "UNCERTAIN")
            self.assertEqual(rep["result"]["reserved"], 7)
        self.assertEqual(sup2.close(), 0)
        # Never emitted from ISSUED: zero EMITs; each resume does one
        # bounded conservative LOOKUP and stays pending.
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (0, 2))

    # -- G41-BOUNDS -----------------------------------------------------------
    def test_g41_bounds_queue_full_then_drain(self):
        hp = self.host_policy(workers=2, budget_limit=1000)
        sup = self.serve(hp, env_extra={"AXIOM_HOST_PEER_BARRIER_DIR": str(self.barrier)})
        for i in (1, 2):
            sup.send(_req(f"q{i}", "submit", f"k{i}", 1))
        _wait_until(lambda: all((self.barrier / f"peer-emit-k{i}.arrived").exists()
                                for i in (1, 2)), 20.0, "both workers held at peer")
        for i in (3, 4, 5, 6):
            sup.send(_req(f"q{i}", "submit", f"k{i}", 1))
        sup.send(_req("q7", "submit", "k7", 1))
        rep7 = sup.pump.readline(10.0)
        reply7 = json.loads(rep7)
        self.assertEqual(reply7["id"], "q7")
        self.assertEqual((reply7["status"], reply7["error"]["code"]),
                         ("DENIED", "QUEUE_FULL"), reply7)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(sorted(r["key"] for r in dump["requests"]), ["k1", "k2"])
        for i in range(1, 7):
            (self.barrier / f"peer-emit-k{i}.release").write_text("go\n")
        replies = sup.recv_ids({f"q{i}" for i in range(1, 7)})
        self.assertTrue(all(r["status"] == "OK" for r in replies.values()), replies)
        self.assertEqual(sup.close(), 0)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual((dump["balance"][0]["spent"], dump["balance"][0]["reserved"]),
                         (6, 0))
        self.assertEqual(len(_peer_dump(self.wsroot)["effects"]), 6)

    def test_g41_bounds_deadline_peer_silent_and_stopped_replay_clock(self):
        hp = self.host_policy()
        sup = self.serve(hp, env_extra={"AXIOM_HOST_PEER_DROP": "1"})
        started = time.monotonic()
        sup.send(_req("d1", "submit", "k-7", 7))
        rep = sup.recv(timeout=20.0)
        elapsed = time.monotonic() - started
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["error"]["code"], "DEADLINE_EXCEEDED")
        self.assertEqual(rep["result"]["state"], "UNCERTAIN")
        self.assertEqual(rep["result"]["reserved"], 7)
        self.assertGreaterEqual(elapsed, 4.0)
        self.assertLess(elapsed, 10.0)
        self.assertEqual(_peer_dump(self.wsroot)["effects"], [])
        started = time.monotonic()
        sup.proc.send_signal(signal.SIGTERM)
        rc = sup.proc.wait(timeout=10)
        cancel_elapsed = time.monotonic() - started
        self.assertLess(cancel_elapsed, 3.0)
        self.assertEqual(rc, 0)
        try:
            sup.proc.stdout.close()
        except OSError:
            pass
        sup._err_fh.close()

        # Stopped injected replay clock: wall deadline still fires.
        self._reset_case()
        hp2 = self.host_policy()
        sup2 = self.serve(hp2, env_extra={"AXIOM_HOST_PEER_DROP": "1",
                                          "AXIOM_HOST_REPLAY_STOPPED": "1"})
        sup2.send(_req("d9", "submit", "k-7", 7))
        rep = sup2.recv(timeout=20.0)
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["error"]["code"], "DEADLINE_EXCEEDED")
        self.assertEqual(rep["receipt"]["replay_ticks_ms"], 0)
        self.assertEqual(sup2.close(), 0)

    def test_g41_bounds_cancel_reaps_peer_within_budget(self):
        hp = self.host_policy()
        sup = self.serve(hp, env_extra={"AXIOM_HOST_PEER_BARRIER_DIR": str(self.barrier)})
        peer_pids = sup.peer_pids()
        self.assertTrue(peer_pids)
        sup.send(_req("c1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "peer-emit-k-7.arrived").exists(),
                    20.0, "peer held at barrier")
        started = time.monotonic()
        sup.proc.send_signal(signal.SIGTERM)
        rc = sup.proc.wait(timeout=10)
        elapsed = time.monotonic() - started
        self.assertEqual(rc, 0)
        self.assertLess(elapsed, 3.0)
        for pid in peer_pids:
            self.assert_proc_gone(pid)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["balance"][0]["reserved"], 7)  # never released
        self.assertIn(dump["requests"][0]["state"], ("ISSUED", "UNCERTAIN"))

    def test_g41_bounds_peer_memory_limit(self):
        hp = self.host_policy(workers=1)
        sup = self.serve(hp, env_extra={"AXIOM_HOST_PEER_ALLOC_MIB": "257"})
        peer_pids = sup.peer_pids()
        self.assertTrue(peer_pids)
        limits = Path(f"/proc/{peer_pids[0]}/limits").read_text()
        as_line = [ln for ln in limits.splitlines()
                   if ln.startswith("Max address space")][0]
        self.assertIn("268435456", as_line)
        self.assertIn("rlimit_as_soft=268435456", sup._stderr_text())
        sup.send(_req("m1", "submit", "k-7", 7))
        rep = sup.recv()
        self.assertEqual((rep["status"], rep["error"]["code"]),
                         ("DENIED", "PEER_REJECTED"), rep)
        self.assertEqual(sup.close(), 0)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(peer["effects"], [])
        self.assertEqual(peer["emissions"][0][1], "REJECTED")

    # -- G41-MIGRATE ------------------------------------------------------------
    def _write_v0(self, reserved=2):
        host_dir = Path(self.wsroot) / ".axiom" / "host"
        host_dir.mkdir(parents=True, exist_ok=True)
        sql = (F41_EXAMPLES / "ledger_v0.sql").read_text()
        if reserved != 2:
            sql = sql.replace("VALUES (10, 7, 2)", f"VALUES (10, 7, {reserved})")
        conn = sqlite3.connect(str(host_dir / "ledger.sqlite3"))
        try:
            conn.executescript(sql)
            conn.commit()
        finally:
            conn.close()

    def _migrate_cli(self, env_extra=None):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT)
        if env_extra:
            env.update(env_extra)
        hp = self.host_policy()
        return subprocess.run(
            [sys.executable, "-B", "-m", "axiomc.cli", "host", "migrate",
             "--workspace", self.wsroot, "--workspace-policy", self.ws_policy,
             "--host-policy", hp],
            capture_output=True, timeout=60, cwd=str(ROOT), env=env), hp

    def test_g41_migrate_v0_roundtrip_and_refusals(self):
        hp = self.host_policy()
        self._write_v0()
        # serve over v0 requires explicit migration.
        out = _serve_startup(self.wsroot, self.ws_policy, hp)
        self.assertEqual(out.returncode, 1, out.stdout)
        reply = json.loads(out.stdout.decode().splitlines()[0])
        self.assertEqual(reply["error"]["code"], "MIGRATION_REQUIRED")
        # Migrate.
        proc, _ = self._migrate_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        reply = json.loads(proc.stdout.decode().splitlines()[0])
        self.assertEqual((reply["status"], reply["id"]), ("OK", None))
        self.assertEqual(reply["result"]["migrated_from"], 0)
        self.assertEqual(reply["result"]["next_sequence"], 3)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["user_version"], 1)
        self.assertEqual((dump["balance"][0]["limit_amount"],
                          dump["balance"][0]["spent"],
                          dump["balance"][0]["reserved"],
                          dump["balance"][0]["next_seq"]), (10, 7, 2, 3))
        by_key = {r["key"]: r for r in dump["requests"]}
        self.assertEqual(by_key["legacy-done"]["state"], "COMPLETED")
        self.assertIsNone(by_key["legacy-done"]["effect_id"])
        self.assertEqual(by_key["legacy-pending"]["state"], "PREPARED")
        self.assertEqual(by_key["legacy-pending"]["amount"], 2)
        # New key continues the sequence; balances move exactly once.
        sup = self.serve(hp)
        sup.send(_req("n1", "submit", "new-key", 1))
        rep = sup.recv()
        self.assertEqual(rep["result"]["sequence"], 3, rep)
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (8, 2))
        self.assertEqual(sup.close(), 0)
        # Repeat migrate is a no-op success.
        before = _ledger_dump(self.wsroot)
        proc, _ = self._migrate_cli()
        self.assertEqual(proc.returncode, 0)
        reply = json.loads(proc.stdout.decode().splitlines()[0])
        self.assertIsNone(reply["result"]["migrated_from"])
        self.assertEqual(_ledger_dump(self.wsroot), before)

    def test_g41_migrate_corrupt_unknown_and_interrupted(self):
        # Corrupt legacy totals (reserved=3) refuse and keep v0 intact.
        self._write_v0(reserved=3)
        proc, _ = self._migrate_cli()
        self.assertEqual(proc.returncode, 1, proc.stdout)
        reply = json.loads(proc.stdout.decode().splitlines()[0])
        self.assertEqual(reply["error"]["code"], "STATE_INVALID")
        conn = sqlite3.connect(
            f"file:{Path(self.wsroot) / '.axiom/host/ledger.sqlite3'}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(
                conn.execute("SELECT limit_amount, spent_amount, reserved_amount"
                             " FROM ledger_v0").fetchall(), [(10, 7, 3)])
        finally:
            conn.close()
        # Unknown version refuses on both migrate and serve.
        self._reset_case()
        self._write_v0()
        conn = sqlite3.connect(str(Path(self.wsroot) / ".axiom/host/ledger.sqlite3"))
        conn.execute("PRAGMA user_version=99")
        conn.commit(); conn.close()
        proc, _ = self._migrate_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(json.loads(proc.stdout.decode().splitlines()[0])
                         ["error"]["code"], "STATE_INVALID")
        hp = self.host_policy()
        out = _serve_startup(self.wsroot, self.ws_policy, hp)
        self.assertEqual(out.returncode, 1)
        self.assertEqual(json.loads(out.stdout.decode().splitlines()[0])
                         ["error"]["code"], "STATE_INVALID")
        # Interrupted migrate: pause inside the transaction, kill, v0 intact.
        self._reset_case()
        self._write_v0()
        hp2 = self.host_policy()
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT)
        env["AXIOM_HOST_BARRIER_DIR"] = str(self.barrier)
        env["AXIOM_HOST_PAUSE_BEFORE_MIGRATE_COMMIT"] = "1"
        proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "axiomc.cli", "host", "migrate",
             "--workspace", self.wsroot, "--workspace-policy", self.ws_policy,
             "--host-policy", hp2],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(ROOT),
            env=env, start_new_session=True)
        self._procs.append(proc)
        _wait_until(lambda: (self.barrier / "before_migrate_commit.ready").exists(),
                    20.0, "migrate paused inside transaction")
        proc.send_signal(signal.SIGKILL)
        proc.wait(timeout=10)
        conn = sqlite3.connect(
            f"file:{Path(self.wsroot) / '.axiom/host/ledger.sqlite3'}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(
                conn.execute("SELECT spent_amount, reserved_amount FROM ledger_v0").fetchall(),
                [(7, 2)])
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            self.assertNotIn("requests", tables)
        finally:
            conn.close()
        proc2, _ = self._migrate_cli()
        self.assertEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)
        self.assertEqual(_ledger_dump(self.wsroot)["user_version"], 1)

    # -- replay determinism + confinement ------------------------------------
    def test_g41_replay_determinism_stopped_clock(self):
        def run_sequence():
            hp = self.host_policy()
            sup = self.serve(hp, env_extra={"AXIOM_HOST_REPLAY_STOPPED": "1"})
            sup.send(_req("s1", "submit", "ra", 3))
            r1 = sup.recv()
            sup.send(_req("s2", "submit", "rb", 4))
            r2 = sup.recv()
            sup.send(_req("s3", "status", "ra"))
            r3 = sup.recv()
            sup.send(_req("s4", "submit", "ra", 3))
            r4 = sup.recv()
            self.assertEqual(sup.close(), 0)
            self.assertTrue(all(r["receipt"]["replay_ticks_ms"] == 0
                                for r in (r1, r2, r3, r4)))
            dump = _ledger_dump(self.wsroot)
            projection = {
                "replies": [(r["status"], r["result"]) for r in (r1, r2, r3, r4)],
                "receipt_material": [
                    {k: r["receipt"][k] for k in
                     ("sequence", "state", "request_sha256", "peer_evidence_sha256")}
                    for r in (r1, r2, r3, r4)],
                "balance": (dump["balance"][0]["limit_amount"],
                            dump["balance"][0]["spent"],
                            dump["balance"][0]["reserved"],
                            dump["balance"][0]["next_seq"]),
                "requests": [(r["key"], r["amount"], r["sequence"], r["state"],
                              r["effect_id"]) for r in dump["requests"]],
            }
            return projection

        first = run_sequence()
        first_wsroot = self.wsroot
        self._reset_case()
        second = run_sequence()
        self.assertEqual(first, second)
        self.assertNotEqual(first_wsroot, self.wsroot)

    def test_g41_confinement_symlinks_refused(self):
        hp = self.host_policy()
        # Host directory as symlink.
        elsewhere = self.base / "elsewhere-host"
        elsewhere.mkdir()
        os.symlink(elsewhere, Path(self.wsroot) / ".axiom" / "host",
                   target_is_directory=True)
        out = _serve_startup(self.wsroot, self.ws_policy, hp)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertEqual(json.loads(out.stdout.decode().splitlines()[0])
                         ["error"]["code"], "STATE_INVALID")
        self.assertEqual(list(elsewhere.iterdir()), [])
        # Rule file as symlink (same bytes through the link still refuse).
        self._reset_case()
        hp2 = self.host_policy()
        rule = Path(self.wsroot) / "rules" / "reserve_budget.ax"
        target = self.base / "reserve-target.ax"
        shutil.copy(rule, target)
        rule.unlink()
        os.symlink(target, rule)
        out = _serve_startup(self.wsroot, self.ws_policy, hp2)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertEqual(json.loads(out.stdout.decode().splitlines()[0])
                         ["error"]["code"], "STATE_INVALID")
        self.assertFalse((Path(self.wsroot) / ".axiom/host/ledger.sqlite3").exists())


    # -- R1 regressions ------------------------------------------------------
    def test_g41_ledger_double_rejection_finalize_once(self):
        hp = self.host_policy()
        env_reject = {"AXIOM_HOST_PEER_REJECT_ALL": "1"}
        sup1 = self.serve(hp, env_extra={
            **env_reject, "AXIOM_HOST_BARRIER_DIR": str(self.barrier),
            "AXIOM_HOST_PAUSE_AFTER_CONFIRM_PERSIST": "1"})
        sup1.send(_req("r1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "after_confirm_persist-k-7.ready").exists(),
                    20.0, "first supervisor paused after REJECTED confirmation")
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["requests"][0]["state"], "ISSUED")
        self.assertEqual(dump["confirmations"][0]["peer_status"], "REJECTED")
        self.assertEqual(dump["balance"][0]["reserved"], 7)
        sup2 = self.serve(hp, env_extra=env_reject)
        sup2.send(_req("r2", "resume", "k-7"))
        rep2 = sup2.recv()
        self.assertEqual(rep2["status"], "DENIED", rep2)
        self.assertEqual((rep2["result"]["state"], rep2["result"]["reserved"]),
                         ("FAILED_KNOWN", 0), rep2)
        (self.barrier / "after_confirm_persist-k-7.release").write_text("go\n")
        rep1 = sup1.recv()
        self.assertEqual(rep1["status"], "DENIED", rep1)
        self.assertEqual((rep1["result"]["state"], rep1["result"]["reserved"]),
                         ("FAILED_KNOWN", 0), rep1)
        self.assertEqual(sup1.close(), 0)
        self.assertEqual(sup2.close(), 0)
        # A following request on a normal peer is accepted (no poisoned ledger).
        sup3 = self.serve(hp)
        sup3.send(_req("r3", "submit", "k-next", 1))
        rep3 = sup3.recv()
        self.assertEqual(rep3["status"], "OK", rep3)
        self.assertEqual(rep3["result"]["sequence"], 2)
        self.assertEqual(sup3.close(), 0)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual((dump["balance"][0]["spent"], dump["balance"][0]["reserved"],
                          dump["balance"][0]["next_seq"]), (1, 0, 3))
        self.assertEqual(len([c for c in dump["confirmations"]
                              if c["key"] == "k-7"]), 1)
        self.assertEqual(_peer_dump(self.wsroot)["effects"][0][0], "k-next")

    def test_g41_recovery_cut_d_expired_no_late_emission(self):
        hp = self.host_policy(workers=1)
        sup = self.serve(hp, env_extra={
            "AXIOM_HOST_BARRIER_DIR": str(self.barrier),
            "AXIOM_HOST_PAUSE_AFTER_ISSUED_COMMIT": "1"})
        t0 = time.monotonic()
        sup.send(_req("r1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "after_issued_commit-k-7.ready").exists(),
                    20.0, "paused after ISSUED commit")
        _wait_until(lambda: time.monotonic() >= t0 + 5.25, 15.0, "deadline passed")
        (self.barrier / "after_issued_commit-k-7.release").write_text("go\n")
        rep = sup.recv()
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["error"]["code"], "DEADLINE_EXCEEDED")
        self.assertEqual(rep["result"]["state"], "UNCERTAIN")
        self.assertEqual(rep["result"]["reserved"], 7)
        self.assertEqual(sup.close(), 0)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(peer["effects"], [])
        self.assertEqual(_emission_counts(peer), (0, 0))
        # Queued expiry: a job that expires waiting in the queue is
        # never reserved (no row, sequence or intent).
        self._reset_case()
        hp2 = self.host_policy(workers=1, budget_limit=1000)
        sup2 = self.serve(hp2, env_extra={
            "AXIOM_HOST_BARRIER_DIR": str(self.barrier),
            "AXIOM_HOST_PAUSE_AFTER_ISSUED_COMMIT": "1"})
        sup2.send(_req("s1", "submit", "slow1", 1))
        _wait_until(lambda: (self.barrier / "after_issued_commit-slow1.ready").exists(),
                    20.0, "slow1 paused after ISSUED commit")
        t_exp = time.monotonic()
        sup2.send(_req("e2", "submit", "exp2", 1))
        _wait_until(lambda: time.monotonic() >= t_exp + 5.25, 15.0, "exp2 deadline")
        (self.barrier / "after_issued_commit-slow1.release").write_text("go\n")
        replies = sup2.recv_ids({"s1", "e2"}, timeout=25.0)
        self.assertEqual(replies["s1"]["status"], "PENDING", replies["s1"])
        self.assertEqual(replies["s1"]["error"]["code"], "DEADLINE_EXCEEDED")
        self.assertEqual(replies["e2"]["status"], "PENDING", replies["e2"])
        self.assertEqual(replies["e2"]["error"]["code"], "DEADLINE_EXCEEDED")
        self.assertIsNone(replies["e2"]["result"])
        self.assertEqual(sup2.close(), 0)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual([r["key"] for r in dump["requests"]], ["slow1"])
        self.assertEqual(dump["balance"][0]["next_seq"], 2)
        self.assertEqual(_peer_dump(self.wsroot)["effects"], [])

    def test_g41_bounds_cancel_stdout_saturated(self):
        hp = self.host_policy(workers=2, budget_limit=100000)
        read_fd, write_fd = os.pipe()
        fcntl.fcntl(write_fd, fcntl.F_SETPIPE_SZ, 4096)
        sup = self.serve(hp, stdout_pipe=(write_fd, read_fd))
        os.close(write_fd)
        peer_pids = sup.peer_pids()
        self.assertEqual(len(peer_pids), 2)
        for i in range(24):
            sup.send(_req(f"sat{i}", "submit", f"sat-{i}", 1))

        def saturated():
            # Burst admission admits only 4 jobs (2 active + 2 queued at
            # snapshot time, the rest QUEUE_FULL); once all 4 complete,
            # every reply has been offered to the writer while the 4 KiB
            # pipe holds only the first frames: delivery is saturated.
            dump = _ledger_dump(self.wsroot)
            return (bool(dump) and len(dump["requests"]) == 4
                    and dump["balance"][0]["spent"] == 4
                    and dump["balance"][0]["reserved"] == 0)
        _wait_until(saturated, 20.0, "replies overflow the saturated pipe")
        started = time.monotonic()
        sup.proc.send_signal(signal.SIGTERM)
        try:
            rc = sup.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            rc = None
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 3.0)
        self.assertEqual(rc, 0)
        for pid in peer_pids:
            remaining = max(0.1, 3.0 - (time.monotonic() - started))
            self.assert_proc_gone(pid, timeout=remaining)
        # Drain whatever framing survived: every line must parse.
        os.set_blocking(read_fd, False)
        data = bytearray()
        while True:
            try:
                chunk = os.read(read_fd, 65536)
            except BlockingIOError:
                break
            if not chunk:
                break
            data.extend(chunk)
        os.close(read_fd)
        lines = [ln for ln in bytes(data).split(b"\n") if ln]
        self.assertGreaterEqual(len(lines), 1)
        for ln in lines:
            json.loads(ln)

    def test_g41_submit_existing_is_readonly(self):
        # Migrated PREPARED legacy request: duplicate submit does not drive.
        self._write_v0()
        proc, hp = self._migrate_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        sup = self.serve(hp)
        sup.send(_req("m1", "submit", "legacy-pending", 2))
        rep = sup.recv()
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["result"]["state"], "PREPARED")
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"],
                          rep["result"]["sequence"]), (7, 2, 2))
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (0, 0))
        sup.send(_req("m2", "submit", "legacy-pending", 2))
        rep = sup.recv()
        self.assertEqual(rep["result"]["state"], "PREPARED")
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (0, 0))
        sup.send(_req("m3", "resume", "legacy-pending"))
        rep = sup.recv()
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (9, 0))
        self.assertEqual(sup.close(), 0)
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (1, 0))
        # UNCERTAIN existing key: duplicate submit stays read-only too.
        self._reset_case()
        hp2 = self.host_policy()
        sup2 = self.serve(hp2, env_extra={"AXIOM_HOST_PEER_CORRUPT_ACK": "1"})
        sup2.send(_req("u1", "submit", "k-7", 7))
        rep = sup2.recv()
        self.assertEqual(rep["result"]["state"], "UNCERTAIN")
        sup2.send(_req("u2", "submit", "k-7", 7))
        rep = sup2.recv()
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["result"]["state"], "UNCERTAIN")
        self.assertEqual(rep["result"]["reserved"], 7)
        self.assertEqual(sup2.close(), 0)
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (1, 0))

    def test_g41_abi_boundary_hardening(self):
        hp = self.host_policy(budget_limit=1000)
        sup = self.serve(hp)
        # Newline inside key/id must not validate (full-string match).
        sup.send(_req("nl1", "submit", "k-line\n", 1))
        rep = sup.recv()
        self.assertEqual((rep["status"], rep["error"]["code"], rep["id"]),
                         ("ERROR", "BAD_REQUEST", "nl1"), rep)
        sup.send({"schema": "axiom.host.request.v1", "id": "bad\nid",
                  "op": "submit", "key": "k-1", "amount": 1})
        rep = sup.recv()
        self.assertEqual((rep["error"]["code"], rep["id"]), ("BAD_REQUEST", None), rep)
        # Giant integer literal: typed BAD_REQUEST, next frame still served.
        sup.send_raw(b'{"schema":"axiom.host.request.v1","id":"big1","op":"submit",'
                     b'"key":"k-big","amount":' + b"9" * 5000 + b"}\n")
        rep = sup.recv()
        self.assertEqual((rep["status"], rep["error"]["code"]),
                         ("ERROR", "BAD_REQUEST"), rep)
        sup.send(_req("ok1", "submit", "k-ok", 1))
        self.assertEqual(sup.recv()["status"], "OK")
        self.assertEqual(sup.close(), 0)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual([r["key"] for r in dump["requests"]], ["k-ok"])
        # Regular-file stdin: frames are consumed and drained at EOF.
        self._reset_case()
        hp2 = self.host_policy(workers=1)
        frames = Path(self._tmp.name) / "frames.ndjson"
        frames.write_bytes(
            (json.dumps(_req("f1", "submit", "k-file", 1)) + "\n"
             + json.dumps(_req("f2", "status", "k-file")) + "\n").encode())
        err_file = open(Path(self._tmp.name) / "file-serve.stderr", "wb")
        with open(frames, "rb") as fin:
            proc = subprocess.Popen(
                [sys.executable, "-B", "-m", "axiomc.cli", "host", "serve",
                 "--workspace", self.wsroot, "--workspace-policy", self.ws_policy,
                 "--host-policy", hp2],
                stdin=fin, stdout=subprocess.PIPE, stderr=err_file,
                cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT)},
                start_new_session=True, bufsize=0)
            self._procs.append(proc)
            out, _ = proc.communicate(timeout=30)
        err_file.close()
        self.assertEqual(proc.returncode, 0)
        replies = {json.loads(ln)["id"]: json.loads(ln)
                   for ln in out.decode().splitlines() if ln}
        self.assertEqual(replies["f1"]["status"], "OK", replies)
        self.assertEqual(replies["f1"]["result"]["state"], "COMPLETED")
        self.assertEqual(replies["f2"]["status"], "OK", replies)
        # ACK amount with wrong JSON type (bool / float) is invalid.
        for env_name in ("AXIOM_HOST_PEER_CORRUPT_ACK_BOOL",
                         "AXIOM_HOST_PEER_CORRUPT_ACK_FLOAT"):
            self._reset_case()
            hp3 = self.host_policy()
            sup3 = self.serve(hp3, env_extra={env_name: "1"})
            sup3.send(_req("t1", "submit", "k-7", 7))
            rep = sup3.recv()
            self.assertEqual(rep["status"], "PENDING", rep)
            self.assertEqual(rep["error"]["code"], "PEER_PROTOCOL_ERROR")
            self.assertEqual(rep["result"]["state"], "UNCERTAIN")
            self.assertEqual(rep["result"]["reserved"], 7)
            self.assertEqual(sup3.close(), 0)
            self.assertEqual(len(_peer_dump(self.wsroot)["effects"]), 1)

    def test_g41_peer_opaque_no_dedupe_direct(self):
        from axiomc.host_abi_ndjson import FrameReader
        for mode, expected_statuses, expected_effects in (
                ("reconcilable", ["APPLIED", "APPLIED", "FOUND"], 1),
                ("opaque", ["APPLIED", "APPLIED", "UNSUPPORTED"], 2)):
            with self.subTest(mode=mode):
                db_path = Path(self._tmp.name) / f"direct-{mode}.sqlite3"
                err = open(Path(self._tmp.name) / f"direct-{mode}.stderr", "wb")
                parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
                ready_r, ready_w = os.pipe()
                env = dict(os.environ)
                env["PYTHONPATH"] = str(ROOT)
                proc = subprocess.Popen(
                    [sys.executable, "-B", "-m", "axiomc.host_abi_peer",
                     "--db", str(db_path), "--mode", mode,
                     "--fd", str(child.fileno()), "--ready-fd", str(ready_w),
                     "--rlimit-as", "268435456"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=err, pass_fds=(child.fileno(), ready_w),
                    cwd=str(ROOT), env=env, start_new_session=True, bufsize=0)
                self._procs.append(proc)
                child.close()
                os.close(ready_w)
                self.assertEqual(os.read(ready_r, 1), b"R")
                os.close(ready_r)
                parent.settimeout(15.0)
                reader = FrameReader.from_socket(parent)
                sha = "a" * 64

                def call(op, rid):
                    req = {"schema": "axiom.host.peer.request.v1", "id": rid,
                           "op": op, "key": "direct-k", "amount": 7,
                           "request_sha256": sha}
                    parent.sendall((json.dumps(req) + "\n").encode())
                    kind, payload = reader.next_frame()
                    self.assertEqual(kind, "frame")
                    return json.loads(payload)

                statuses = [call("EMIT", "e1")["status"],
                            call("EMIT", "e2")["status"],
                            call("LOOKUP", "e3")["status"]]
                self.assertEqual(statuses, expected_statuses)
                parent.close()
                proc.wait(timeout=15)
                err.close()
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                try:
                    count, distinct = conn.execute(
                        "SELECT COUNT(*), COUNT(DISTINCT effect_id) FROM effects"
                    ).fetchone()
                finally:
                    conn.close()
                self.assertEqual((count, distinct),
                                 (expected_effects, expected_effects))


    # -- R2 regressions ------------------------------------------------------
    def _spawn_direct_peer(self, mode, db_path, env_extra=None, wait_ready=True):
        from axiomc.host_abi_ndjson import FrameReader
        err = open(Path(self._tmp.name) / f"direct-{mode}-{len(self._procs)}.stderr", "wb")
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        ready_r, ready_w = os.pipe()
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT)
        if env_extra:
            env.update(env_extra)
        proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "axiomc.host_abi_peer",
             "--db", str(db_path), "--mode", mode,
             "--fd", str(child.fileno()), "--ready-fd", str(ready_w),
             "--rlimit-as", "268435456"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=err, pass_fds=(child.fileno(), ready_w),
            cwd=str(ROOT), env=env, start_new_session=True, bufsize=0)
        self._procs.append(proc)
        child.close()
        os.close(ready_w)
        if wait_ready:
            ready = select.select([ready_r], [], [], 15.0)
            self.assertTrue(ready, "peer did not signal readiness")
            self.assertEqual(os.read(ready_r, 1), b"R")
            os.close(ready_r)
            ready_r = None
        parent.settimeout(20.0)
        reader = FrameReader.from_socket(parent)

        def call(op, rid, key="direct-k", amount=7, sha="a" * 64):
            req = {"schema": "axiom.host.peer.request.v1", "id": rid,
                   "op": op, "key": key, "amount": amount, "request_sha256": sha}
            parent.sendall((json.dumps(req) + "\n").encode())
            kind, payload = reader.next_frame()
            self.assertEqual(kind, "frame")
            return json.loads(payload)

        def close():
            try:
                parent.close()
            except OSError:
                pass
            rc = proc.wait(timeout=15)
            err.close()
            return rc

        return {"proc": proc, "call": call, "close": close, "parent": parent,
                "ready_r": ready_r}

    def test_g41_bounds_fragmented_ack_deadline(self):
        hp = self.host_policy(workers=1)
        sup = self.serve(hp, env_extra={"AXIOM_HOST_PEER_FRAGMENT_MS": "160"})
        sup.send(_req("f1", "submit", "frag-k", 1))
        rep = sup.recv(timeout=25.0)
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["error"]["code"], "DEADLINE_EXCEEDED")
        self.assertEqual(rep["result"]["state"], "UNCERTAIN")
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (0, 1))
        self.assertEqual(sup.close(), 0)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["confirmations"], [])
        peer = _peer_dump(self.wsroot)
        self.assertEqual(len(peer["effects"]), 1)
        self.assertEqual(_emission_counts(peer), (1, 0))
        # Resume in a new session reconciles by LOOKUP, without a new EMIT.
        sup2 = self.serve(hp)
        sup2.send(_req("f2", "resume", "frag-k"))
        rep = sup2.recv()
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (1, 0))
        self.assertEqual(sup2.close(), 0)
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (1, 1))
        # Fragmented ACK completing inside the deadline still completes.
        self._reset_case()
        hp2 = self.host_policy(workers=1)
        sup3 = self.serve(hp2, env_extra={"AXIOM_HOST_PEER_FRAGMENT_MS": "15"})
        sup3.send(_req("f3", "submit", "frag-ok", 1))
        rep = sup3.recv(timeout=25.0)
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual(rep["result"]["state"], "COMPLETED")
        self.assertEqual(sup3.close(), 0)

    def test_g41_peer_reconcilable_concurrent_dedupe(self):
        import threading as _threading
        for label, sha_b, expected in (
                ("same", "a" * 64, ("APPLIED", "APPLIED")),
                ("divergent", "b" * 64, None)):
            with self.subTest(case=label):
                db_path = Path(self._tmp.name) / f"dedupe-{label}.sqlite3"
                p1 = self._spawn_direct_peer("reconcilable", db_path)
                p2 = self._spawn_direct_peer("reconcilable", db_path)

                def _call(peer, rid, sha, out, idx):
                    start_barrier.wait()
                    out[idx] = peer["call"]("EMIT", rid, sha=sha)

                start_barrier = _threading.Barrier(2)
                out = [None, None]
                threads = [
                    _threading.Thread(target=_call, args=(p1, "e1", "a" * 64, out, 0)),
                    _threading.Thread(target=_call, args=(p2, "e2", sha_b, out, 1)),
                ]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(timeout=30)
                self.assertFalse(any(t.is_alive() for t in threads))
                self.assertEqual(p1["close"](), 0)
                self.assertEqual(p2["close"](), 0)
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                try:
                    effects = conn.execute(
                        "SELECT key, amount, effect_id FROM effects").fetchall()
                    emissions = conn.execute(
                        "SELECT result_status FROM emissions WHERE op='EMIT'"
                        " ORDER BY id").fetchall()
                finally:
                    conn.close()
                if expected is not None:
                    self.assertEqual(sorted(o["status"] for o in out),
                                     ["APPLIED", "APPLIED"])
                    self.assertEqual(out[0]["effect_id"], out[1]["effect_id"])
                    self.assertIsNotNone(out[0]["effect_id"])
                else:
                    self.assertEqual(sorted(o["status"] for o in out),
                                     ["APPLIED", "REJECTED"])
                self.assertEqual(len(effects), 1, effects)
                self.assertEqual(len(emissions), 2, emissions)

    def _write_peer_v1(self, db_path):
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                "CREATE TABLE effects (key TEXT PRIMARY KEY,"
                " request_sha256 TEXT NOT NULL, amount INTEGER NOT NULL,"
                " effect_id TEXT NOT NULL UNIQUE)")
            conn.execute(
                "CREATE TABLE emissions (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " key TEXT NOT NULL, request_sha256 TEXT NOT NULL,"
                " amount INTEGER NOT NULL, op TEXT NOT NULL,"
                " result_status TEXT NOT NULL)")
            conn.execute(
                "CREATE TABLE meta (id INTEGER PRIMARY KEY CHECK(id=1),"
                " mode TEXT NOT NULL)")
            conn.execute("INSERT INTO meta VALUES(1, 'reconcilable')")
            conn.execute("INSERT INTO effects VALUES('legacy-k', ?, 7, 'eff-legacy123')",
                         ("c" * 64,))
            conn.execute(
                "INSERT INTO emissions(key, request_sha256, amount, op, result_status)"
                " VALUES('legacy-k', ?, 7, 'EMIT', 'APPLIED')", ("c" * 64,))
            conn.execute("PRAGMA user_version=1")
            conn.commit()
        finally:
            conn.close()

    def test_g41_peer_migration_concurrent(self):
        legacy_sha = "c" * 64
        # v1 -> v2 raced by two processes on the same database. Both
        # peers are held inside the migration transaction window (the
        # first pauses before commit holding the write lock; the second
        # must re-read the version after acquiring it).
        db1 = Path(self._tmp.name) / "peer-v1race.sqlite3"
        self._write_peer_v1(db1)
        race_env = {"AXIOM_HOST_PEER_PAUSE_MIGRATION": "1",
                    "AXIOM_HOST_BARRIER_DIR": str(self.barrier)}
        p1 = self._spawn_direct_peer("reconcilable", db1, env_extra=race_env,
                                     wait_ready=False)
        p2 = self._spawn_direct_peer("reconcilable", db1, env_extra=race_env,
                                     wait_ready=False)
        _wait_until(lambda: (self.barrier / "peer-migration.ready").exists(),
                    20.0, "first peer paused inside migration transaction")
        (self.barrier / "peer-migration.release").write_text("go\n")
        for peer in (p1, p2):
            ready = select.select([peer["ready_r"]], [], [], 15.0)
            self.assertTrue(ready, "peer did not signal readiness")
            self.assertEqual(os.read(peer["ready_r"], 1), b"R")
            os.close(peer["ready_r"])
        for peer in (p1, p2):
            rep = peer["call"]("LOOKUP", "look1", key="legacy-k", amount=7,
                               sha=legacy_sha)
            self.assertEqual(rep["status"], "FOUND", rep)
            self.assertEqual(rep["effect_id"], "eff-legacy123")
        self.assertEqual(p1["close"](), 0)
        self.assertEqual(p2["close"](), 0)
        conn = sqlite3.connect(f"file:{db1}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(
                conn.execute("SELECT key, amount, effect_id FROM effects").fetchall(),
                [("legacy-k", 7, "eff-legacy123")])
            self.assertGreaterEqual(
                conn.execute("SELECT COUNT(*) FROM emissions WHERE op='EMIT'"
                             ).fetchone()[0], 1)
        finally:
            conn.close()
        # Parallel fresh (v0) initialization converges on v2.
        db2 = Path(self._tmp.name) / "peer-v0race.sqlite3"
        q1 = self._spawn_direct_peer("reconcilable", db2)
        q2 = self._spawn_direct_peer("opaque", db2)
        self.assertEqual(q1["close"](), 0)
        self.assertEqual(q2["close"](), 0)
        conn = sqlite3.connect(f"file:{db2}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
        finally:
            conn.close()
        # Interruption during migration: recoverable state by new connection.
        db3 = Path(self._tmp.name) / "peer-migkill.sqlite3"
        self._write_peer_v1(db3)
        victim = self._spawn_direct_peer(
            "reconcilable", db3,
            env_extra={"AXIOM_HOST_PEER_PAUSE_MIGRATION": "1",
                       "AXIOM_HOST_BARRIER_DIR": str(self.barrier)},
            wait_ready=False)
        _wait_until(lambda: (self.barrier / "peer-migration.ready").exists(),
                    20.0, "peer paused inside migration transaction")
        os.killpg(victim["proc"].pid, signal.SIGKILL)
        victim["proc"].wait(timeout=15)
        victim["parent"].close()
        conn = sqlite3.connect(f"file:{db3}?mode=ro", uri=True)
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            self.assertIn(version, (1, 2))
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            rows = conn.execute(
                "SELECT key, amount, effect_id FROM effects").fetchall()
            self.assertEqual(rows, [("legacy-k", 7, "eff-legacy123")])
        finally:
            conn.close()
        reopened = self._spawn_direct_peer("reconcilable", db3)
        rep = reopened["call"]("LOOKUP", "look9", key="legacy-k", amount=7,
                               sha=legacy_sha)
        self.assertEqual(rep["status"], "FOUND", rep)
        self.assertEqual(reopened["close"](), 0)


    # -- R3 regressions ------------------------------------------------------
    def test_g41_bounds_persist_deadline_blocks_late_confirmation(self):
        hp = self.host_policy(workers=1)
        sup = self.serve(hp, env_extra={
            "AXIOM_HOST_PEER_BARRIER_DIR": str(self.barrier)})
        ledger_path = Path(self.wsroot) / ".axiom" / "host" / "ledger.sqlite3"

        def run_leg(release_lock_at, expect_ok):
            t0 = time.monotonic()
            sup.send(_req("d1", "submit", "k-7", 7))
            _wait_until(lambda: (self.barrier / "peer-emit-k-7.arrived").exists(),
                        20.0, "peer persisted effect and held ACK")
            ext = sqlite3.connect(str(ledger_path), isolation_level=None)
            ext.execute("BEGIN IMMEDIATE")
            try:
                _wait_until(lambda: time.monotonic() >= t0 + 4.0, 15.0, "ACK release time")
                (self.barrier / "peer-emit-k-7.release").write_text("go\n")
                if expect_ok:
                    _wait_until(lambda: time.monotonic() >= t0 + release_lock_at,
                                15.0, "writer release time")
                    ext.execute("ROLLBACK")
                    rep = sup.recv(timeout=20.0)
                    self.assertEqual(rep["status"], "OK", rep)
                    self.assertEqual(rep["result"]["state"], "COMPLETED")
                else:
                    rep = sup.recv(timeout=20.0)
                    self.assertEqual(rep["status"], "PENDING", rep)
                    self.assertEqual(rep["error"]["code"], "DEADLINE_EXCEEDED")
                    self.assertEqual(rep["result"]["state"], "ISSUED")
                    self.assertEqual((rep["result"]["spent"],
                                      rep["result"]["reserved"]), (0, 7))
                    dump = _ledger_dump(self.wsroot)
                    self.assertEqual(dump["confirmations"], [])
                    self.assertEqual(dump["balance"][0]["spent"], 0)
                    self.assertEqual(dump["balance"][0]["reserved"], 7)
                    self.assertEqual(len(_peer_dump(self.wsroot)["effects"]), 1)
                    _wait_until(lambda: time.monotonic() >= t0 + release_lock_at,
                                15.0, "writer release time")
                    ext.execute("ROLLBACK")
                    dump = _ledger_dump(self.wsroot)
                    self.assertEqual(dump["confirmations"], [])
                    self.assertEqual((dump["balance"][0]["spent"],
                                      dump["balance"][0]["reserved"]), (0, 7))
            finally:
                try:
                    ext.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                ext.close()

        run_leg(release_lock_at=6.2, expect_ok=False)
        # Resume reconciles by LOOKUP exactly once, no second EMIT.
        sup.send(_req("d2", "resume", "k-7"))
        rep = sup.recv(timeout=20.0)
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (7, 0))
        self.assertEqual(sup.close(), 0)
        self.assertEqual(_emission_counts(_peer_dump(self.wsroot)), (1, 1))
        # Positive leg: writer released inside the deadline completes.
        self._reset_case()
        hp2 = self.host_policy(workers=1)
        sup2 = self.serve(hp2, env_extra={
            "AXIOM_HOST_PEER_BARRIER_DIR": str(self.barrier)})
        # Rebind ledger path to the fresh case inside run_leg's closure
        # via a fresh supervisor run:
        t0 = time.monotonic()
        sup2.send(_req("p1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "peer-emit-k-7.arrived").exists(),
                    20.0, "peer persisted effect (positive leg)")
        ledger2 = Path(self.wsroot) / ".axiom" / "host" / "ledger.sqlite3"
        ext = sqlite3.connect(str(ledger2), isolation_level=None)
        ext.execute("BEGIN IMMEDIATE")
        _wait_until(lambda: time.monotonic() >= t0 + 4.0, 15.0, "ACK release (positive)")
        (self.barrier / "peer-emit-k-7.release").write_text("go\n")
        _wait_until(lambda: time.monotonic() >= t0 + 4.5, 15.0, "writer release (positive)")
        ext.execute("ROLLBACK")
        ext.close()
        rep = sup2.recv(timeout=20.0)
        self.assertEqual(rep["status"], "OK", rep)
        self.assertEqual(rep["result"]["state"], "COMPLETED")
        self.assertEqual(sup2.close(), 0)

    def _spawn_peer_expect_refusal(self, mode, db_path):
        err = open(Path(self._tmp.name) / f"refusal-{len(self._procs)}.stderr", "wb")
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        ready_r, ready_w = os.pipe()
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT)
        proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "axiomc.host_abi_peer",
             "--db", str(db_path), "--mode", mode,
             "--fd", str(child.fileno()), "--ready-fd", str(ready_w),
             "--rlimit-as", "268435456"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=err, pass_fds=(child.fileno(), ready_w),
            cwd=str(ROOT), env=env, start_new_session=True, bufsize=0)
        self._procs.append(proc)
        child.close()
        os.close(ready_w)
        os.set_blocking(ready_r, False)
        deadline = time.monotonic() + 15.0
        got = b""
        while time.monotonic() < deadline:
            try:
                chunk = os.read(ready_r, 1)
            except BlockingIOError:
                if proc.poll() is not None:
                    break
                time.sleep(0.01)
                continue
            if not chunk:
                break
            got += chunk
            break
        parent.close()
        try:
            rc = proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            rc = proc.wait(timeout=15)
        err.close()
        os.close(ready_r)
        return got, rc, Path(err.name).read_text(encoding="utf-8", errors="replace")

    def test_g41_peer_v2_schema_validation(self):
        # Renamed column: v2 accepted by table names must now refuse.
        db1 = Path(self._tmp.name) / "peer-renamed.sqlite3"
        peer = self._spawn_direct_peer("reconcilable", db1)
        rep = peer["call"]("EMIT", "e1", key="legacy-k", amount=7, sha="c" * 64)
        self.assertEqual(rep["status"], "APPLIED")
        self.assertEqual(peer["close"](), 0)
        conn = sqlite3.connect(str(db1))
        conn.execute("ALTER TABLE effects RENAME COLUMN effect_id TO legacy_name")
        conn.commit(); conn.close()
        sha_before = hashlib.sha256(db1.read_bytes()).hexdigest()
        got, rc, stderr_text = self._spawn_peer_expect_refusal("reconcilable", db1)
        self.assertEqual(got, b"")
        self.assertEqual(rc, 2)
        self.assertIn("schema refusal", stderr_text)
        self.assertEqual(hashlib.sha256(db1.read_bytes()).hexdigest(), sha_before)
        conn = sqlite3.connect(f"file:{db1}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(
                conn.execute("SELECT key, legacy_name FROM effects").fetchall(),
                [("legacy-k", rep["effect_id"])])
        finally:
            conn.close()
        # Missing effect_id uniqueness: same layout, incompatible schema.
        db2 = Path(self._tmp.name) / "peer-nounique.sqlite3"
        peer2 = self._spawn_direct_peer("reconcilable", db2)
        rep2 = peer2["call"]("EMIT", "e1", key="legacy-k", amount=7, sha="c" * 64)
        self.assertEqual(peer2["close"](), 0)
        conn = sqlite3.connect(str(db2))
        conn.execute("ALTER TABLE effects RENAME TO effects_old")
        conn.execute(
            "CREATE TABLE effects (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " key TEXT NOT NULL, request_sha256 TEXT NOT NULL,"
            " amount INTEGER NOT NULL, effect_id TEXT NOT NULL)")
        conn.execute(
            "INSERT INTO effects(key, request_sha256, amount, effect_id)"
            " SELECT key, request_sha256, amount, effect_id FROM effects_old")
        conn.execute("DROP TABLE effects_old")
        conn.commit(); conn.close()
        got, rc, stderr_text = self._spawn_peer_expect_refusal("reconcilable", db2)
        self.assertEqual(got, b"")
        self.assertEqual(rc, 2)
        self.assertIn("schema refusal", stderr_text)
        conn = sqlite3.connect(f"file:{db2}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(
                conn.execute("SELECT key, effect_id FROM effects").fetchall(),
                [("legacy-k", rep2["effect_id"])])
        finally:
            conn.close()
        # A valid v2 database reopens and serves LOOKUP FOUND.
        db3 = Path(self._tmp.name) / "peer-valid.sqlite3"
        peer3 = self._spawn_direct_peer("reconcilable", db3)
        rep3 = peer3["call"]("EMIT", "e1", key="legacy-k", amount=7, sha="c" * 64)
        self.assertEqual(peer3["close"](), 0)
        peer4 = self._spawn_direct_peer("reconcilable", db3)
        rep4 = peer4["call"]("LOOKUP", "e2", key="legacy-k", amount=7, sha="c" * 64)
        self.assertEqual(rep4["status"], "FOUND")
        self.assertEqual(rep4["effect_id"], rep3["effect_id"])
        self.assertEqual(peer4["close"](), 0)


    # -- R4 regressions ------------------------------------------------------
    def test_g41_recovery_late_ack_session_discarded(self):
        hp = self.host_policy(workers=1)
        sup = self.serve(hp, env_extra={
            "AXIOM_HOST_PEER_BARRIER_DIR": str(self.barrier),
            "AXIOM_HOST_PEER_BARRIER_KEYS": "k-7"})
        ledger_path = Path(self.wsroot) / ".axiom" / "host" / "ledger.sqlite3"
        sup.send(_req("d1", "submit", "k-7", 7))
        _wait_until(lambda: (self.barrier / "peer-emit-k-7.arrived").exists(),
                    20.0, "peer persisted effect and held ACK")

        def issued_seen():
            dump = _ledger_dump(self.wsroot)
            return (bool(dump) and dump["requests"]
                    and dump["requests"][0]["state"] == "ISSUED")
        _wait_until(issued_seen, 20.0, "ISSUED durable before external lock")
        ext = sqlite3.connect(str(ledger_path), isolation_level=None)
        ext.execute("BEGIN IMMEDIATE")
        try:
            rep = sup.recv(timeout=25.0)
        finally:
            pass
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["error"]["code"], "DEADLINE_EXCEEDED")
        self.assertEqual(rep["result"]["state"], "ISSUED")
        self.assertEqual((rep["result"]["spent"], rep["result"]["reserved"]), (0, 7))
        first_pid = rep["receipt"]["ownership"]["peer_pid"]
        dump = _ledger_dump(self.wsroot)
        self.assertEqual(dump["confirmations"], [])
        self.assertEqual((dump["balance"][0]["spent"],
                          dump["balance"][0]["reserved"]), (0, 7))
        peer = _peer_dump(self.wsroot)
        self.assertEqual(len(peer["effects"]), 1)
        self.assertEqual(_emission_counts(peer), (1, 0))
        ext.execute("ROLLBACK")
        ext.close()
        (self.barrier / "peer-emit-k-7.release").write_text("go\n")
        sup.send(_req("n1", "submit", "k-1", 1))
        rep2 = sup.recv(timeout=25.0)
        self.assert_proc_gone(first_pid, timeout=15.0)
        self.assertEqual(rep2["status"], "OK", rep2)
        self.assertEqual(rep2["result"]["state"], "COMPLETED")
        self.assertNotEqual(rep2["receipt"]["ownership"]["peer_pid"], first_pid)
        dump = _ledger_dump(self.wsroot)
        self.assertEqual((dump["balance"][0]["spent"],
                          dump["balance"][0]["reserved"]), (1, 7))
        peer = _peer_dump(self.wsroot)
        emits_by_key = {}
        for op, _st, key in peer["emissions"]:
            if op == "EMIT":
                emits_by_key[key] = emits_by_key.get(key, 0) + 1
        self.assertEqual(emits_by_key, {"k-7": 1, "k-1": 1})
        sup.send(_req("n2", "resume", "k-7"))
        rep3 = sup.recv(timeout=25.0)
        self.assertEqual(rep3["status"], "OK", rep3)
        self.assertEqual((rep3["result"]["spent"], rep3["result"]["reserved"]), (8, 0))
        self.assertEqual(sup.close(), 0)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(len(peer["effects"]), 2)
        self.assertEqual(_emission_counts(peer), (2, 1))

    def test_g41_peer_v2_partial_index_and_legacy_refusals(self):
        # Partial unique index does not prove global uniqueness.
        db1 = Path(self._tmp.name) / "peer-partial.sqlite3"
        peer = self._spawn_direct_peer("reconcilable", db1)
        rep = peer["call"]("EMIT", "e1", key="legacy-k", amount=7, sha="c" * 64)
        self.assertEqual(peer["close"](), 0)
        conn = sqlite3.connect(str(db1))
        conn.execute("ALTER TABLE effects RENAME TO effects_old")
        conn.execute(
            "CREATE TABLE effects (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " key TEXT NOT NULL, request_sha256 TEXT NOT NULL,"
            " amount INTEGER NOT NULL, effect_id TEXT NOT NULL)")
        conn.execute(
            "INSERT INTO effects(key, request_sha256, amount, effect_id)"
            " SELECT key, request_sha256, amount, effect_id FROM effects_old")
        conn.execute("DROP TABLE effects_old")
        conn.execute(
            "CREATE UNIQUE INDEX only_negative ON effects(effect_id)"
            " WHERE amount < 0")
        conn.commit(); conn.close()
        got, rc, stderr_text = self._spawn_peer_expect_refusal("reconcilable", db1)
        self.assertEqual(got, b"")
        self.assertEqual(rc, 2)
        self.assertIn("schema refusal", stderr_text)
        self.assertNotIn("Traceback", stderr_text)
        conn = sqlite3.connect(f"file:{db1}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(
                conn.execute("SELECT key, effect_id FROM effects").fetchall(),
                [("legacy-k", rep["effect_id"])])
        finally:
            conn.close()
        # Incompatible v0 (foreign effects table) refuses controlled.
        db2 = Path(self._tmp.name) / "peer-v0bad.sqlite3"
        conn = sqlite3.connect(str(db2))
        conn.execute("CREATE TABLE effects (legacy_id INTEGER PRIMARY KEY,"
                     " preserved TEXT NOT NULL)")
        conn.execute("INSERT INTO effects VALUES(1, 'keep-me')")
        conn.commit(); conn.close()
        got, rc, stderr_text = self._spawn_peer_expect_refusal("reconcilable", db2)
        self.assertEqual(got, b"")
        self.assertEqual(rc, 2)
        self.assertIn("schema refusal", stderr_text)
        self.assertNotIn("Traceback", stderr_text)
        conn = sqlite3.connect(f"file:{db2}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(
                conn.execute("SELECT legacy_id, preserved FROM effects").fetchall(),
                [(1, "keep-me")])
        finally:
            conn.close()
        # Incompatible v1 layout refuses controlled, version preserved.
        db3 = Path(self._tmp.name) / "peer-v1bad.sqlite3"
        conn = sqlite3.connect(str(db3))
        conn.execute("CREATE TABLE effects (key TEXT NOT NULL, amount INTEGER NOT NULL)")
        conn.execute("INSERT INTO effects VALUES('legacy-k', 7)")
        conn.execute("PRAGMA user_version=1")
        conn.commit(); conn.close()
        got, rc, stderr_text = self._spawn_peer_expect_refusal("reconcilable", db3)
        self.assertEqual(got, b"")
        self.assertEqual(rc, 2)
        self.assertIn("schema refusal", stderr_text)
        self.assertNotIn("Traceback", stderr_text)
        conn = sqlite3.connect(f"file:{db3}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(
                conn.execute("SELECT key, amount FROM effects").fetchall(),
                [("legacy-k", 7)])
        finally:
            conn.close()
        # Canonical v2: reopening serves LOOKUP FOUND and SQLite itself
        # refuses a repeated effect_id in a rolled-back control write.
        db4 = Path(self._tmp.name) / "peer-canonical.sqlite3"
        peer4 = self._spawn_direct_peer("reconcilable", db4)
        rep4 = peer4["call"]("EMIT", "e1", key="legacy-k", amount=7, sha="c" * 64)
        self.assertEqual(peer4["close"](), 0)
        conn = sqlite3.connect(str(db4), isolation_level=None)
        try:
            conn.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO effects(key, request_sha256, amount, effect_id)"
                    " VALUES('other-k', ?, 1, ?)", ("d" * 64, rep4["effect_id"]))
            conn.execute("ROLLBACK")
        finally:
            conn.close()
        peer5 = self._spawn_direct_peer("reconcilable", db4)
        rep5 = peer5["call"]("LOOKUP", "e2", key="legacy-k", amount=7, sha="c" * 64)
        self.assertEqual(rep5["status"], "FOUND")
        self.assertEqual(rep5["effect_id"], rep4["effect_id"])
        self.assertEqual(peer5["close"](), 0)


    # -- R5 regression -------------------------------------------------------
    def test_g41_peer_schema_admission_refusals(self):
        # v0 with an unrelated user table: refuse before any DDL.
        db0 = Path(self._tmp.name) / "peer-v0alien.sqlite3"
        conn = sqlite3.connect(str(db0))
        conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, content TEXT)")
        conn.execute("INSERT INTO notes VALUES(1, 'keep-me')")
        conn.commit(); conn.close()
        got, rc, stderr_text = self._spawn_peer_expect_refusal("reconcilable", db0)
        self.assertEqual(got, b"")
        self.assertEqual(rc, 2)
        self.assertIn("schema refusal", stderr_text)
        self.assertNotIn("Traceback", stderr_text)
        conn = sqlite3.connect(f"file:{db0}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            self.assertEqual(tables, {"notes"})
            self.assertEqual(
                conn.execute("SELECT id, content FROM notes").fetchall(),
                [(1, "keep-me")])
        finally:
            conn.close()
        # v1 without effect_id uniqueness (duplicate ids present):
        # controlled refusal before migration, both rows preserved.
        db1 = Path(self._tmp.name) / "peer-v1nounique.sqlite3"
        conn = sqlite3.connect(str(db1))
        conn.execute(
            "CREATE TABLE effects (key TEXT PRIMARY KEY,"
            " request_sha256 TEXT NOT NULL, amount INTEGER NOT NULL,"
            " effect_id TEXT NOT NULL)")
        conn.execute("INSERT INTO effects VALUES('k-a', ?, 2, 'eff-dup')", ("a" * 64,))
        conn.execute("INSERT INTO effects VALUES('k-b', ?, 3, 'eff-dup')", ("b" * 64,))
        conn.execute("PRAGMA user_version=1")
        conn.commit(); conn.close()
        got, rc, stderr_text = self._spawn_peer_expect_refusal("reconcilable", db1)
        self.assertEqual(got, b"")
        self.assertEqual(rc, 2)
        self.assertIn("schema refusal", stderr_text)
        self.assertNotIn("Traceback", stderr_text)
        conn = sqlite3.connect(f"file:{db1}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(
                conn.execute("SELECT key, amount, effect_id FROM effects"
                             " ORDER BY key").fetchall(),
                [("k-a", 2, "eff-dup"), ("k-b", 3, "eff-dup")])
        finally:
            conn.close()
        # v2 with amount declared TEXT: refusal before readiness even
        # though names/PKs/global uniqueness all match.
        db2 = Path(self._tmp.name) / "peer-v2text.sqlite3"
        peer = self._spawn_direct_peer("reconcilable", db2)
        rep = peer["call"]("EMIT", "e1", key="legacy-k", amount=2, sha="c" * 64)
        self.assertEqual(peer["close"](), 0)
        conn = sqlite3.connect(str(db2))
        conn.execute("ALTER TABLE effects RENAME TO effects_old")
        conn.execute(
            "CREATE TABLE effects (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " key TEXT NOT NULL, request_sha256 TEXT NOT NULL,"
            " amount TEXT NOT NULL, effect_id TEXT NOT NULL UNIQUE)")
        conn.execute(
            "INSERT INTO effects(key, request_sha256, amount, effect_id)"
            " SELECT key, request_sha256, CAST(amount AS TEXT), effect_id"
            " FROM effects_old")
        conn.execute("DROP TABLE effects_old")
        conn.commit(); conn.close()
        got, rc, stderr_text = self._spawn_peer_expect_refusal("reconcilable", db2)
        self.assertEqual(got, b"")
        self.assertEqual(rc, 2)
        self.assertIn("schema refusal", stderr_text)
        self.assertNotIn("Traceback", stderr_text)
        conn = sqlite3.connect(f"file:{db2}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(
                conn.execute("SELECT key, amount, typeof(amount), effect_id"
                             " FROM effects").fetchall(),
                [("legacy-k", "2", "text", rep["effect_id"])])
        finally:
            conn.close()


    # -- R6 closing verification: readiness EOF --------------------------------
    def test_g41_peer_readiness_eof_and_open_descriptor(self):
        hp = self.host_policy(workers=1)
        # Generate canonical state through a normal opening, then close.
        sup = self.serve(hp)
        sup.send(_req("g1", "submit", "k-7", 7))
        self.assertEqual(sup.recv()["status"], "OK")
        self.assertEqual(sup.close(), 0)
        peer_path = Path(self.wsroot) / ".axiom" / "host" / "peer.sqlite3"
        ledger_before = _ledger_dump(self.wsroot)
        # Cold leg: corrupt peer copy (unsupported version) -> the peer
        # exits without R; startup must fail fast on EOF, not burn the
        # whole readiness window.
        conn = sqlite3.connect(str(peer_path))
        conn.execute("PRAGMA user_version=163")
        conn.commit(); conn.close()
        started = time.monotonic()
        out = _serve_startup(self.wsroot, self.ws_policy, hp)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 5.0)
        self.assertEqual(out.returncode, 1, out.stdout)
        reply = json.loads(out.stdout.decode().splitlines()[0])
        self.assertEqual((reply["status"], reply["error"]["code"]),
                         ("ERROR", "BACKEND_ERROR"), reply)
        self.assertEqual(_ledger_dump(self.wsroot), ledger_before)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(len(peer["effects"]), 1)
        # Restore the valid version for the respawn leg.
        conn = sqlite3.connect(str(peer_path))
        conn.execute("PRAGMA user_version=2")
        conn.commit(); conn.close()
        sup2 = self.serve(hp)
        sup2.send(_req("g2", "status", "k-7"))
        self.assertEqual(sup2.recv()["status"], "OK")
        # Respawn leg: kill the live peer, corrupt its database version,
        # and submit: the replacement session must fail fast on EOF
        # without emitting or changing k-7's completed state.
        peer_pid = sup2.peer_pids()[0]
        os.kill(peer_pid, signal.SIGKILL)

        def _gone_or_zombie():
            stat_path = Path(f"/proc/{peer_pid}/stat")
            if not stat_path.exists():
                return True
            try:
                return stat_path.read_text().split()[2] == "Z"
            except OSError:
                return True
        _wait_until(_gone_or_zombie, 10.0, "killed peer exited")
        conn = sqlite3.connect(str(peer_path))
        conn.execute("PRAGMA user_version=163")
        conn.commit(); conn.close()
        started = time.monotonic()
        sup2.send(_req("g3", "submit", "k-8", 1))
        rep = sup2.recv(timeout=20.0)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 4.0)
        # First attempt hits the dead session socket (eof): the request
        # is recorded UNCERTAIN with its reservation, no emission.
        self.assertEqual((rep["status"], rep["error"]["code"]),
                         ("PENDING", "PEER_PROTOCOL_ERROR"), rep)
        peer = _peer_dump(self.wsroot)
        self.assertEqual([e[0] for e in peer["effects"]], ["k-7"])
        dump = _ledger_dump(self.wsroot)
        states = {r["key"]: r["state"] for r in dump["requests"]}
        self.assertEqual(states["k-7"], "COMPLETED")
        # The respawn attempt itself now meets EOF before readiness on
        # the corrupted database: fast BACKEND_ERROR, state preserved.
        started = time.monotonic()
        sup2.send(_req("g4", "resume", "k-8"))
        rep = sup2.recv(timeout=20.0)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 4.0)
        self.assertEqual((rep["status"], rep["error"]["code"]),
                         ("ERROR", "BACKEND_ERROR"), rep)
        dump = _ledger_dump(self.wsroot)
        states = {r["key"]: r["state"] for r in dump["requests"]}
        self.assertEqual(states["k-8"], "UNCERTAIN")
        # Restore the version; resume conservatively reconciles without EMIT.
        conn = sqlite3.connect(str(peer_path))
        conn.execute("PRAGMA user_version=2")
        conn.commit(); conn.close()
        sup2.send(_req("g5", "resume", "k-8"))
        rep = sup2.recv(timeout=25.0)
        self.assertEqual(rep["status"], "PENDING", rep)
        self.assertEqual(rep["result"]["state"], "UNCERTAIN")
        self.assertEqual(sup2.close(), 0)
        peer = _peer_dump(self.wsroot)
        self.assertEqual(_emission_counts(peer), (1, 1))
        # Open-descriptor leg: a peer paused before readiness (alive,
        # pipe open, no data) keeps the supervisor legitimately waiting
        # until the real deadline; releasing it lets startup complete.
        self._reset_case()
        hp2 = self.host_policy(workers=1)
        # Normal opening first so the supervisor ledger exists; then the
        # peer database is replaced by a v1 fixture whose migration the
        # peer will pause inside (descriptor open, no readiness byte).
        pre = self.serve(hp2)
        pre_peer_db = Path(self.wsroot) / ".axiom" / "host" / "peer.sqlite3"
        self.assertEqual(pre.close(), 0)
        host_dir = Path(self.wsroot) / ".axiom" / "host"
        for suffix in ("", "-wal", "-shm"):
            Path(str(pre_peer_db) + suffix).unlink(missing_ok=True)
        self._write_peer_v1(pre_peer_db)
        err_file = open(Path(self._tmp.name) / "paused-serve.stderr", "wb")
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT)
        env["AXIOM_HOST_PEER_PAUSE_MIGRATION"] = "1"
        env["AXIOM_HOST_BARRIER_DIR"] = str(self.barrier)
        proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "axiomc.cli", "host", "serve",
             "--workspace", self.wsroot, "--workspace-policy", self.ws_policy,
             "--host-policy", hp2],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err_file,
            cwd=str(ROOT), env=env, start_new_session=True, bufsize=0)
        self._procs.append(proc)
        _wait_until(lambda: (self.barrier / "peer-migration.ready").exists(),
                    20.0, "peer paused before readiness, descriptor open")
        time.sleep(2.0)
        self.assertIsNone(proc.poll())
        readable, _, _ = select.select([proc.stdout.fileno()], [], [], 0.2)
        self.assertFalse(readable, "supervisor answered before readiness")
        (self.barrier / "peer-migration.release").write_text("go\n")
        proc.stdin.write((json.dumps(_req("w1", "submit", "k-8", 1)) + "\n").encode())
        proc.stdin.flush()
        line = proc.stdout.readline()
        self.assertTrue(line, "no reply after readiness release")
        rep = json.loads(line)
        self.assertEqual(rep["status"], "OK", rep)
        proc.stdin.close()
        self.assertEqual(proc.wait(timeout=20), 0)
        err_file.close()
        conn = sqlite3.connect(f"file:{host_dir / 'peer.sqlite3'}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
