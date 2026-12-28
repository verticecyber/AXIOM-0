"""Phase 43 (AX-VERIFY-SERVICE): private Unix-socket verification pilot.

Real supervisor subprocesses, real disposable workers (F39 logic via a
protocol-identical fake worker for barrier/forgery/size/hang control),
real Unix-socket clients and temporary SQLite state. Covers gates
G43-ADMISSION/BACKPRESSURE/WORKER/ISOLATION/RECEIPTS/RETENTION/COST/LIVE
with the synthetic accounts A (PA, PC) and B (PB, PC).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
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
FIX = ROOT / "tests" / "fixtures" / "f43"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(FIX))

from axiomc import verify_service_receipt as receipt_mod  # noqa: E402
from axiomc.local_oracle import run_check  # noqa: E402

REQ_SCHEMA = "axiom.verify-service.request.v1"
TERMINAL = ("FINISHED", "FAILED", "CANCELED", "TIMEOUT")


def _load_source(name: str) -> str:
    return (FIX / "sources" / name).read_text(encoding="utf-8")


def _variant(base_name: str, marker: str) -> str:
    src = _load_source(base_name)
    return src.replace("#soma_limitada", f"#task_{marker}")


class _Client:
    def __init__(self, socket_path: Path):
        self.socket_path = str(socket_path)

    def raw(self, payload: bytes, *, shutdown_write: bool = False, timeout: float = 15.0):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect(self.socket_path)
        try:
            sock.sendall(payload)
            if shutdown_write:
                sock.shutdown(socket.SHUT_WR)
            buf = bytearray()
            while b"\n" not in buf:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                buf.extend(chunk)
            return bytes(buf)
        finally:
            sock.close()

    def request(self, obj: dict, **kw):
        payload = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n"
        data = self.raw(payload, **kw)
        return json.loads(data.decode("utf-8"))

    def call(self, cred, project, op, req_id, **extra):
        obj = {"schema": REQ_SCHEMA, "id": req_id, "op": op,
               "project_id": project, "credential": cred}
        obj.update(extra)
        return self.request(obj)


class Phase43Supervisor:
    """One supervisor subprocess with generated keys/credentials."""

    def __init__(self, base: Path, *, disable_purge: bool = False, suffix: str = ""):
        self.base = base
        self.dir = base / f"svc{suffix}"
        self.state_dir = self.dir / "state"
        self.socket_path = self.dir / "srv.sock"
        self.barrier_dir = self.dir / "barrier"
        self.barrier_dir.mkdir(parents=True, exist_ok=True)
        self.dir.mkdir(parents=True, exist_ok=True)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import (
            Encoding, NoEncryption, PrivateFormat, PublicFormat)

        self.key = Ed25519PrivateKey.generate()
        signing_path = self.dir / "signing.pem"
        signing_path.write_bytes(self.key.private_bytes(
            Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        os.chmod(signing_path, 0o600)
        self.public_path = self.dir / "public.b64"
        self.public_path.write_text(base64.b64encode(
            self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode(),
            encoding="ascii")
        self.other_key_path = self.dir / "other.b64"
        other = Ed25519PrivateKey.generate()
        self.other_key_path.write_text(base64.b64encode(
            other.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode(),
            encoding="ascii")
        self.cred_a = "cred-a-" + secrets.token_hex(24)
        self.cred_b = "cred-b-" + secrets.token_hex(24)
        secrets_path = self.dir / "secrets.json"
        secrets_path.write_text(json.dumps({
            "schema": "axiom.verify-service.secrets.v1",
            "credentials": [
                {"principal_id": "principal-a", "credential": self.cred_a,
                 "projects": ["PA", "PC"]},
                {"principal_id": "principal-b", "credential": self.cred_b,
                 "projects": ["PB", "PC"]},
            ]}, sort_keys=True), encoding="utf-8")
        os.chmod(secrets_path, 0o600)
        self.config_path = self.dir / "config.json"
        self.config_path.write_text(json.dumps({
            "schema": "axiom.verify-service.config.v1",
            "key_id": "f43-test-key-1",
            "signing_key_file": str(signing_path),
            "secrets_file": str(secrets_path)}, sort_keys=True), encoding="utf-8")
        launcher = self.dir / "launcher.py"
        launcher.write_text(
            "import os, sys\n"
            f"sys.path.insert(0, {str(ROOT)!r})\n"
            f"sys.path.insert(0, {str(FIX)!r})\n"
            "from axiomc.verify_service import serve_main\n"
            "raise SystemExit(serve_main(os.environ['VS_CONFIG'], os.environ['VS_SOCKET'],"
            " os.environ['VS_STATE'], _worker_module='f43_fake_worker',"
            " _test_barrier_dir=os.environ.get('VS_BARRIER') or None,"
            " _window_clock=(lambda: float(os.environ['VS_FIXED_EPOCH']))"
            " if os.environ.get('VS_FIXED_EPOCH') else None,"
            " _disable_purge=os.environ.get('VS_DISABLE_PURGE') == '1'))\n",
            encoding="utf-8")
        self.launcher = launcher
        self.disable_purge = disable_purge
        self.proc = None
        self.client = _Client(self.socket_path)

    def env(self):
        env = dict(os.environ)
        env["VS_CONFIG"] = str(self.config_path)
        env["VS_SOCKET"] = str(self.socket_path)
        env["VS_STATE"] = str(self.state_dir)
        env["VS_BARRIER"] = str(self.barrier_dir)
        env["VS_DISABLE_PURGE"] = "1" if self.disable_purge else "0"
        env["VS_FIXED_EPOCH"] = "1700000100.0"  # frozen aligned quota window
        env["PYTHONPATH"] = f"{ROOT}{os.pathsep}{FIX}"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return env

    def start(self):
        if self.proc is not None and self.proc.poll() is not None:
            for stream in (self.proc.stdout, self.proc.stderr):
                try:
                    if stream is not None:
                        stream.close()
                except Exception:
                    pass
        self.proc = subprocess.Popen(
            [sys.executable, "-B", str(self.launcher)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env())
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        info = json.loads(line.decode("utf-8"))
        assert info["status"] == "SERVING", info
        return info

    def stop(self, sig=signal.SIGTERM, timeout=6.0):
        if self.proc is None:
            return None
        if self.proc.poll() is not None:
            for stream in (self.proc.stdout, self.proc.stderr):
                try:
                    if stream is not None:
                        stream.close()
                except Exception:
                    pass
            return None
        started = time.monotonic()
        self.proc.send_signal(sig)
        try:
            rc = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            rc = self.proc.wait(timeout=5)
        for stream in (self.proc.stdout, self.proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except Exception:
                pass
        return time.monotonic() - started, rc

    def release_barrier(self):
        (self.barrier_dir / "release").write_text("go", encoding="utf-8")

    def wait_started(self, task_id: str, timeout: float = 15.0) -> int:
        marker = self.barrier_dir / f"{task_id}.started"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if marker.exists():
                return int(marker.read_text(encoding="utf-8").strip())
            time.sleep(0.02)
        raise AssertionError(f"worker for {task_id} never started")

    def wait_child(self, task_id: str, timeout: float = 15.0) -> int:
        marker = self.barrier_dir / f"{task_id}.childpid"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if marker.exists():
                return int(marker.read_text(encoding="utf-8").strip())
            time.sleep(0.02)
        raise AssertionError("child pid never recorded")

    def started_files(self):
        return sorted(p.name for p in self.barrier_dir.glob("*.started"))

    def metrics(self):
        path = self.state_dir / "metrics-snapshot.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def db_rows(self):
        conn = sqlite3.connect(str(self.state_dir / "verify-service.sqlite3"))
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute("SELECT * FROM tasks ORDER BY admitted_utc, task_id").fetchall()
        finally:
            conn.close()

    # -- high-level client helpers
    def submit(self, cred, project, req_id, source):
        return self.client.call(cred, project, "submit", req_id, source=source)

    def status(self, cred, project, task_id, req_id="status-1"):
        return self.client.call(cred, project, "status", req_id, task_id=task_id)

    def cancel(self, cred, project, task_id, req_id="cancel-1"):
        return self.client.call(cred, project, "cancel", req_id, task_id=task_id)

    def poll(self, cred, project, task_id, want=None, timeout=20.0):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            last = self.status(cred, project, task_id, req_id=f"poll-{secrets.token_hex(3)}")
            assert last["error"] is None, last
            state = last["result"]["state"]
            if want is not None and state == want:
                return last
            if want is None and state in TERMINAL:
                return last
            time.sleep(0.05)
        raise AssertionError(f"task {task_id} did not reach {want}: {last}")


def _pid_alive(pid: int) -> bool:
    return Path(f"/proc/{pid}").exists()


class TestPhase43VerifyService(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ax-f43-"))
        self.svc = Phase43Supervisor(self.tmp)
        self.svc.start()

    def tearDown(self):
        try:
            self.svc.release_barrier()
        except Exception:
            pass
        self.svc.stop(timeout=6.0)
        if self.svc.proc is not None and self.svc.proc.poll() is None:
            self.svc.proc.kill()
        # reap any barrier children recorded by fake workers
        for marker in self.svc.barrier_dir.glob("*.childpid"):
            try:
                pid = int(marker.read_text().strip())
                os.kill(pid, signal.SIGKILL)
            except Exception:
                pass

    # ------------------------------------------------------------ G43-ADMISSION
    def test_admission_two_principals_submit_and_status(self):
        proved = _load_source("proved.ax")
        ra = self.svc.submit(self.svc.cred_a, "PA", "adm-a-1", proved)
        self.assertIsNone(ra["error"])
        self.assertEqual(ra["schema"], "axiom.verify-service.response.v1")
        task_a = ra["result"]["task_id"]
        rb = self.svc.submit(self.svc.cred_b, "PB", "adm-b-1", _load_source("refuted.ax"))
        task_b = rb["result"]["task_id"]
        fa = self.svc.poll(self.svc.cred_a, "PA", task_a)
        fb = self.svc.poll(self.svc.cred_b, "PB", task_b)
        self.assertEqual(fa["result"]["state"], "FINISHED")
        self.assertEqual(fa["result"]["result"]["status"], "VERIFIED")
        self.assertEqual(fa["result"]["result"]["verification_status"], "PROVED")
        self.assertEqual(fb["result"]["result"]["status"], "REFUTED")
        self.assertEqual(fa["result"]["source_sha256"],
                         hashlib.sha256(proved.encode()).hexdigest())
        receipts = fa["result"]["receipts"]
        self.assertEqual([r["kind"] for r in receipts], ["admission", "terminal"])
        self.assertEqual(receipts[0]["quota_charge"], 1)
        self.assertEqual(receipts[1]["quota_charge"], 0)
        self.assertTrue(receipts[1]["obligation_digests"])
        self.assertEqual(self.svc.metrics()["counters"]["workers_spawned_total"], 2)
        # socket and state permissions
        self.assertEqual(self.svc.socket_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.svc.state_dir.stat().st_mode & 0o777, 0o700)

    def test_frame_rejections_zero_worker(self):
        proved = _load_source("proved.ax")
        cases = []

        def expect(obj=None, raw=None, code="BAD_REQUEST", shutdown_write=False):
            if raw is None:
                data = json.dumps(obj, sort_keys=True).encode() + b"\n"
            else:
                data = raw
            resp = json.loads(self.svc.client.raw(data, shutdown_write=shutdown_write).decode())
            self.assertEqual(resp["error"], code, resp)
            self.assertIsNone(resp["result"])
            self.assertIsNone(resp["status"])
            cases.append(resp)

        base = {"schema": REQ_SCHEMA, "id": "rej-1", "op": "submit",
                "project_id": "PA", "credential": self.svc.cred_a, "source": proved}
        expect(dict(base, credential="cred-a-" + "0" * 24), code="DENIED")
        expect(dict(base, project_id="PB"), code="DENIED")  # A's credential, B's project
        expect(dict(base, id="bad id!"), code="BAD_REQUEST")
        expect(dict(base, extra=1), code="BAD_REQUEST")
        dup = (b'{"schema":"x","schema":"y","id":"rej-dup","op":"submit",'
               b'"project_id":"PA","credential":"' + self.svc.cred_a.encode()
               + b'","source":"s"}\n')
        expect(raw=dup)
        expect(raw=b"\xff\xfe not utf8\n")
        expect(raw=json.dumps(base).encode(), shutdown_write=True)  # missing LF
        expect(dict(base, source="x" * 65537), code="FRAME_TOO_LARGE")
        # frame of exactly 131073 bytes including LF
        big = dict(base, source="")
        encoded = json.dumps(big, sort_keys=True).encode()
        pad = 131073 - 1 - len(encoded)
        big["source"] = "x" * pad
        exact = json.dumps(big, sort_keys=True).encode() + b"\n"
        self.assertEqual(len(exact), 131073)
        expect(raw=exact, code="FRAME_TOO_LARGE")
        # padding inside another field: only the frame gate can refuse
        # this as FRAME_TOO_LARGE (a parse-first server would say BAD_REQUEST)
        big_cred = dict(base, credential="")
        encoded = json.dumps(big_cred, sort_keys=True).encode()
        big_cred["credential"] = "c" * (131073 - 1 - len(encoded))
        exact_cred = json.dumps(big_cred, sort_keys=True).encode() + b"\n"
        self.assertEqual(len(exact_cred), 131073)
        expect(raw=exact_cred, code="FRAME_TOO_LARGE")
        self.assertEqual(len(cases), 10)
        metrics = self.svc.metrics()
        self.assertEqual(metrics["counters"]["workers_spawned_total"], 0)
        self.assertEqual(metrics["counters"]["admitted_total"], 0)
        self.assertEqual(metrics["rejected_by_reason"].get("DENIED"), 2)

    def test_identity_duplicate_and_collision(self):
        proved = _load_source("proved.ax")
        r1 = self.svc.submit(self.svc.cred_a, "PA", "dup-1", proved)
        task_id = r1["result"]["task_id"]
        self.svc.poll(self.svc.cred_a, "PA", task_id)
        r2 = self.svc.submit(self.svc.cred_a, "PA", "dup-1", proved)
        self.assertIsNone(r2["error"])
        self.assertEqual(r2["result"]["task_id"], task_id)
        self.assertEqual(r2["result"]["state"], "FINISHED")
        r3 = self.svc.submit(self.svc.cred_a, "PA", "dup-1", _load_source("refuted.ax"))
        self.assertEqual(r3["error"], "IDENTITY_MISMATCH")
        metrics = self.svc.metrics()
        self.assertEqual(metrics["counters"]["admitted_total"], 1)
        self.assertEqual(metrics["counters"]["duplicates_total"], 1)
        self.assertEqual(metrics["counters"]["workers_spawned_total"], 1)

    # ---------------------------------------------------------- G43-BACKPRESSURE
    def test_backpressure_global_queue_full(self):
        barrier = _variant("proved.ax", "vs_barrier")
        t1 = self.svc.submit(self.svc.cred_a, "PA", "bp-a1", barrier)["result"]["task_id"]
        t2 = self.svc.submit(self.svc.cred_b, "PB", "bp-b1", barrier)["result"]["task_id"]
        p1 = self.svc.wait_started(t1)
        p2 = self.svc.wait_started(t2)
        self.assertNotEqual(p1, p2)
        queued = [
            self.svc.submit(self.svc.cred_a, "PA", "bp-a2", barrier)["result"]["task_id"],
            self.svc.submit(self.svc.cred_b, "PB", "bp-b2", barrier)["result"]["task_id"],
            self.svc.submit(self.svc.cred_a, "PC", "bp-a3", barrier)["result"]["task_id"],
            self.svc.submit(self.svc.cred_b, "PC", "bp-b3", barrier)["result"]["task_id"],
        ]
        for tid in queued:
            st = self.svc.status(self.svc.cred_a if tid in (queued[0], queued[2]) else self.svc.cred_b,
                                 "PA" if tid == queued[0] else "PB" if tid == queued[1] else "PC", tid)
            self.assertEqual(st["result"]["state"], "QUEUED", st)
        overflow = self.svc.submit(self.svc.cred_a, "PC", "bp-a4", barrier)
        self.assertEqual(overflow["error"], "QUEUE_FULL")
        metrics = self.svc.metrics()
        self.assertEqual(metrics["counters"]["workers_spawned_total"], 2)
        self.assertEqual(metrics["counters"]["admitted_total"], 6)
        self.assertLessEqual(metrics["peak_active_workers"], 2)
        self.assertLessEqual(metrics["peak_queued_tasks"], 4)
        self.svc.release_barrier()
        for tid, cred, proj in [(t1, self.svc.cred_a, "PA"), (t2, self.svc.cred_b, "PB")]:
            self.assertEqual(self.svc.poll(cred, proj, tid)["result"]["state"], "FINISHED")

    def test_pair_queue_limit(self):
        barrier = _variant("proved.ax", "vs_barrier")
        t1 = self.svc.submit(self.svc.cred_a, "PA", "pq-a1", barrier)["result"]["task_id"]
        t2 = self.svc.submit(self.svc.cred_b, "PB", "pq-b1", barrier)["result"]["task_id"]
        self.svc.wait_started(t1)
        self.svc.wait_started(t2)
        self.svc.submit(self.svc.cred_a, "PA", "pq-a2", barrier)
        self.svc.submit(self.svc.cred_a, "PA", "pq-a3", barrier)
        third = self.svc.submit(self.svc.cred_a, "PA", "pq-a4", barrier)
        self.assertEqual(third["error"], "QUEUE_FULL")
        self.assertEqual(self.svc.metrics()["counters"]["workers_spawned_total"], 2)
        self.svc.release_barrier()

    def test_rate_limits_and_restart_preserves_quota(self):
        proved = _load_source("proved.ax")

        def admitted(cred, proj, tag):
            r = self.svc.submit(cred, proj, tag, proved)
            self.assertIsNone(r["error"], r)
            self.svc.poll(cred, proj, r["result"]["task_id"])
            return r

        for i in range(5):
            admitted(self.svc.cred_a, "PC", f"rl-pc-{i}")
        # project PC quota (5) is shared across principals
        self.assertEqual(self.svc.submit(self.svc.cred_a, "PC", "rl-pc-5", proved)["error"],
                         "RATE_LIMITED")
        self.assertEqual(self.svc.submit(self.svc.cred_b, "PC", "rl-bpc-0", proved)["error"],
                         "RATE_LIMITED")
        admitted(self.svc.cred_b, "PB", "rl-pb-0")
        for i in range(3):
            admitted(self.svc.cred_a, "PA", f"rl-pa-{i}")
        # principal A has now 8 admissions in this window
        self.assertEqual(self.svc.submit(self.svc.cred_a, "PA", "rl-pa-3", proved)["error"],
                         "RATE_LIMITED")
        spawned_before = self.svc.metrics()["counters"]["workers_spawned_total"]
        self.assertEqual(spawned_before, 9)
        # graceful restart: quotas survive, no task is re-executed
        self.svc.stop()
        self.svc.start()
        self.assertEqual(self.svc.submit(self.svc.cred_a, "PA", "rl-pa-4", proved)["error"],
                         "RATE_LIMITED")
        self.assertEqual(self.svc.submit(self.svc.cred_b, "PC", "rl-bpc-1", proved)["error"],
                         "RATE_LIMITED")
        admitted(self.svc.cred_b, "PB", "rl-pb-1")
        rows = self.svc.db_rows()
        self.assertEqual(len(rows), 10)

    # ---------------------------------------------------------------- G43-WORKER
    def test_worker_binding_forge_big_crash(self):
        forge = self.svc.submit(self.svc.cred_a, "PA", "wk-forge",
                                _variant("proved.ax", "vs_forge"))
        done = self.svc.poll(self.svc.cred_a, "PA", forge["result"]["task_id"])
        self.assertEqual(done["result"]["state"], "FAILED")
        self.assertEqual(done["result"]["reason"], "WORKER_ERROR")
        self.assertIsNone(done["result"]["result"])
        big = self.svc.submit(self.svc.cred_a, "PA", "wk-big",
                              _variant("proved.ax", "vs_big"))
        done = self.svc.poll(self.svc.cred_a, "PA", big["result"]["task_id"])
        self.assertEqual((done["result"]["state"], done["result"]["reason"]),
                         ("FAILED", "WORKER_ERROR"))
        crash = self.svc.submit(self.svc.cred_a, "PA", "wk-crash",
                                _variant("proved.ax", "vs_crash"))
        done = self.svc.poll(self.svc.cred_a, "PA", crash["result"]["task_id"])
        self.assertEqual((done["result"]["state"], done["result"]["reason"]),
                         ("FAILED", "WORKER_ERROR"))
        # stderr marker from the crash never reaches state files
        self.assertNotIn(b"fake crash marker", self._state_bytes())

    def _state_bytes(self, extra_dirs=()):
        blob = bytearray()
        roots = [self.svc.state_dir, *extra_dirs]
        for root in roots:
            for path in sorted(Path(root).rglob("*")):
                if path.is_file():
                    blob.extend(path.read_bytes())
        return bytes(blob)

    def test_cancel_queued_running_and_child_reaped(self):
        barrier = _variant("proved.ax", "vs_barrier")
        t1 = self.svc.submit(self.svc.cred_a, "PA", "cx-a1", barrier)["result"]["task_id"]
        t2 = self.svc.submit(self.svc.cred_b, "PB", "cx-b1", barrier)["result"]["task_id"]
        self.svc.wait_started(t1)
        self.svc.wait_started(t2)
        tq = self.svc.submit(self.svc.cred_a, "PC", "cx-a2", barrier)["result"]["task_id"]
        cancelled = self.svc.cancel(self.svc.cred_a, "PC", tq)
        self.assertEqual(cancelled["result"]["state"], "CANCELED")
        self.assertNotIn(f"{tq}.started", self.svc.started_files())
        self.svc.release_barrier()
        for tid, cred, proj in [(t1, self.svc.cred_a, "PA"), (t2, self.svc.cred_b, "PB")]:
            self.svc.poll(cred, proj, tid)
        # running child-hosting worker: cancel must reap the whole group
        child_src = _variant("proved.ax", "vs_child")
        tc = self.svc.submit(self.svc.cred_a, "PA", "cx-a3", child_src)["result"]["task_id"]
        child_pid = self.svc.wait_child(tc)
        worker_pid = None
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and worker_pid is None:
            rows = {r["task_id"]: dict(r) for r in self.svc.db_rows()}
            worker_pid = child_pid  # child pid recorded by the worker itself
            time.sleep(0.02)
        resp = self.svc.cancel(self.svc.cred_a, "PA", tc)
        self.assertIn(resp["result"]["state"], ("RUNNING", "CANCELED"))
        done = self.svc.poll(self.svc.cred_a, "PA", tc, want="CANCELED")
        self.assertEqual(done["result"]["reason"], "CANCELED")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and _pid_alive(child_pid):
            time.sleep(0.05)
        self.assertFalse(_pid_alive(child_pid), "worker child survived cancel")

    def test_deadline_timeout_from_admission(self):
        src = _variant("proved.ax", "vs_child")
        r = self.svc.submit(self.svc.cred_a, "PA", "dl-1", src)
        task_id = r["result"]["task_id"]
        child_pid = self.svc.wait_child(task_id)
        done = self.svc.poll(self.svc.cred_a, "PA", task_id, want="TIMEOUT", timeout=20.0)
        self.assertEqual(done["result"]["reason"], "DEADLINE_EXCEEDED")
        self.assertGreaterEqual(done["result"]["elapsed_ms"], 11_000)
        self.assertLessEqual(done["result"]["elapsed_ms"], 14_000)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and _pid_alive(child_pid):
            time.sleep(0.05)
        self.assertFalse(_pid_alive(child_pid))

    def test_sigterm_shutdown_reaps_group_within_budget(self):
        src = _variant("proved.ax", "vs_child")
        r = self.svc.submit(self.svc.cred_a, "PA", "st-1", src)
        task_id = r["result"]["task_id"]
        child_pid = self.svc.wait_child(task_id)
        # a client that never drains its response
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(str(self.svc.socket_path))
        req = {"schema": REQ_SCHEMA, "id": "st-status", "op": "status",
               "project_id": "PA", "credential": self.svc.cred_a, "task_id": task_id}
        sock.sendall(json.dumps(req).encode() + b"\n")
        started = time.monotonic()
        self.svc.proc.send_signal(signal.SIGTERM)
        rc = self.svc.proc.wait(timeout=5)
        elapsed = time.monotonic() - started
        sock.close()
        self.assertLessEqual(elapsed, 3.0)
        self.assertEqual(rc, 0)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and _pid_alive(child_pid):
            time.sleep(0.05)
        self.assertFalse(_pid_alive(child_pid))
        self.assertFalse(self.svc.socket_path.exists())

    # ------------------------------------------------------------- G43-ISOLATION
    def test_isolation_other_principal_task_not_found(self):
        r = self.svc.submit(self.svc.cred_a, "PA", "iso-1", _load_source("proved.ax"))
        task_id = r["result"]["task_id"]
        self.svc.poll(self.svc.cred_a, "PA", task_id)
        ghost = "0" * 32
        for tid, proj in [(task_id, "PB"), (task_id, "PC"), (ghost, "PB")]:
            st = self.svc.status(self.svc.cred_b, proj, tid)
            self.assertEqual(st["error"], "TASK_NOT_FOUND")
            cx = self.svc.cancel(self.svc.cred_b, proj, tid)
            self.assertEqual(cx["error"], "TASK_NOT_FOUND")
        after = self.svc.status(self.svc.cred_a, "PA", task_id)
        self.assertEqual(after["result"]["state"], "FINISHED")
        self.assertEqual(after["result"]["result"]["status"], "VERIFIED")

    # -------------------------------------------------------------- G43-RECEIPTS
    def test_receipts_verify_offline_and_tamper_rejected(self):
        proved = _load_source("proved.ax")
        refuted = _load_source("refuted.ax")
        r1 = self.svc.submit(self.svc.cred_a, "PA", "rc-1", proved)
        t1 = r1["result"]["task_id"]
        f1 = self.svc.poll(self.svc.cred_a, "PA", t1)
        r2 = self.svc.submit(self.svc.cred_a, "PA", "rc-2", refuted)
        f2 = self.svc.poll(self.svc.cred_a, "PA", r2["result"]["task_id"])
        # independent re-execution of both capsules (proof + refutation)
        for source, finished in ((proved, f1), (refuted, f2)):
            again = run_check({"schema": "axiom.local-oracle.v1",
                               "operation": "check", "source": source})
            terminal = finished["result"]["receipts"][1]
            self.assertEqual(
                terminal["result_sha256"],
                hashlib.sha256(receipt_mod.canonical_bytes(again)).hexdigest())
            self.assertEqual(
                terminal["obligation_digests"],
                [o["smt2_sha256"] for o in (again.get("receipt") or {}).get("obligations", [])]
                if again.get("receipt") else [])

        def verify(receipt_obj, key_path):
            rp = self.tmp / "receipt-under-test.json"
            rp.write_text(json.dumps(receipt_obj), encoding="utf-8")
            return subprocess.run(
                [sys.executable, "-B", "-m", "axiomc.cli", "service", "verify-receipt",
                 "--receipt", str(rp), "--public-key", str(key_path)],
                cwd=str(ROOT), capture_output=True, text=True, timeout=60)

        terminal = f1["result"]["receipts"][1]
        ok = verify(terminal, self.svc.public_path)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        out = json.loads(ok.stdout)
        self.assertTrue(out["valid"])
        self.assertEqual(set(out), {"valid", "key_id", "task_id", "request_id",
                                    "principal_id", "project_id", "kind", "state",
                                    "source_sha256", "config_sha256", "result_sha256"})
        tampers = []
        t = dict(terminal); t["principal_id"] = "principal-b"; tampers.append(t)
        t = dict(terminal); t["config_sha256"] = "0" * 64; tampers.append(t)
        t = dict(terminal); t["state"] = "FAILED"; tampers.append(t)
        t = dict(terminal)
        t["obligation_digests"] = ["0" * 64] + list(t["obligation_digests"][1:])
        tampers.append(t)
        t = dict(terminal); t["surprise"] = 1; tampers.append(t)
        for i, bad in enumerate(tampers):
            res = verify(bad, self.svc.public_path)
            self.assertEqual(res.returncode, 2, (i, res.stdout))
            self.assertFalse(json.loads(res.stdout)["valid"])
        res = verify(terminal, self.svc.other_key_path)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(json.loads(res.stdout)["error"], "SIGNATURE_INVALID")

    # ------------------------------------------------------------- G43-RETENTION
    def test_retention_purge_and_marker_scan(self):
        marker = "scanmarker" + secrets.token_hex(6)
        src = _variant("proved.ax", f"proof_{marker}")
        cred_before = self.svc.cred_a
        r = self.svc.submit(self.svc.cred_a, "PA", "ret-1", src)
        task_id = r["result"]["task_id"]
        self.svc.poll(self.svc.cred_a, "PA", task_id)
        blob = self._state_bytes()
        self.assertNotIn(marker.encode(), blob)
        self.assertNotIn(cred_before.encode(), blob)
        self.assertNotIn(src.encode(), blob)
        # backdate the row beyond the 24 h window, then trigger a purge
        conn = sqlite3.connect(str(self.svc.state_dir / "verify-service.sqlite3"))
        conn.execute(
            "UPDATE tasks SET admitted_utc='2000-01-01T00:00:00.000000Z',"
            " finished_utc='2000-01-01T00:00:01.000000Z' WHERE task_id=?", (task_id,))
        conn.commit()
        conn.close()
        time.sleep(0.6)
        st = self.svc.status(self.svc.cred_a, "PA", task_id)
        self.assertEqual(st["error"], "TASK_NOT_FOUND")  # purged row is gone
        remaining = {r["task_id"] for r in self.svc.db_rows()}
        self.assertNotIn(task_id, remaining)
        blob = self._state_bytes()
        self.assertNotIn(marker.encode(), blob)
        self.assertNotIn(cred_before.encode(), blob)
        wal = Path(str(self.svc.state_dir / "verify-service.sqlite3") + "-wal")
        if wal.exists():
            self.assertNotIn(marker.encode(), wal.read_bytes())

    def test_retention_disabled_control_keeps_expired_row(self):
        svc2 = Phase43Supervisor(self.tmp, disable_purge=True, suffix="-nopurge")
        svc2.start()
        try:
            r = svc2.submit(svc2.cred_a, "PA", "ret-ctl-1", _load_source("proved.ax"))
            task_id = r["result"]["task_id"]
            svc2.poll(svc2.cred_a, "PA", task_id)
            conn = sqlite3.connect(str(svc2.state_dir / "verify-service.sqlite3"))
            conn.execute(
                "UPDATE tasks SET admitted_utc='2000-01-01T00:00:00.000000Z',"
                " finished_utc='2000-01-01T00:00:01.000000Z' WHERE task_id=?", (task_id,))
            conn.commit()
            conn.close()
            time.sleep(0.6)
            st = svc2.status(svc2.cred_a, "PA", task_id)
            self.assertIsNone(st["error"])  # control: purge off -> row still there
            self.assertIn(task_id, {r["task_id"] for r in svc2.db_rows()})
        finally:
            svc2.stop()

    # ------------------------------------------------------------------ G43-COST
    def test_restart_interrupts_without_reexecution(self):
        barrier = _variant("proved.ax", "vs_barrier")
        t1 = self.svc.submit(self.svc.cred_a, "PA", "ri-1", barrier)["result"]["task_id"]
        t2 = self.svc.submit(self.svc.cred_b, "PB", "ri-2", barrier)["result"]["task_id"]
        self.svc.wait_started(t1)
        self.svc.wait_started(t2)
        t3 = self.svc.submit(self.svc.cred_a, "PC", "ri-3", barrier)["result"]["task_id"]
        started_before = set(self.svc.started_files())
        self.assertEqual(len(started_before), 2)
        self.svc.proc.send_signal(signal.SIGKILL)
        self.svc.proc.wait(timeout=5)
        self.svc.start()
        for tid, cred, proj in [(t1, self.svc.cred_a, "PA"), (t2, self.svc.cred_b, "PB"),
                                (t3, self.svc.cred_a, "PC")]:
            st = self.svc.status(cred, proj, tid)
            self.assertEqual(st["result"]["state"], "FAILED", st)
            self.assertEqual(st["result"]["reason"], "INTERRUPTED")
            self.assertEqual(st["result"]["receipts"][1]["reason"], "INTERRUPTED")
        time.sleep(0.5)
        self.assertEqual(set(self.svc.started_files()), started_before)
        self.svc.release_barrier()
        time.sleep(0.5)
        self.assertEqual(set(self.svc.started_files()), started_before)

    def test_load_synthetic_20_per_account(self):
        proved = _load_source("proved.ax")
        offered = {"admitted": 0, "rate": 0, "queue": 0, "other": 0}
        tasks = []
        for i in range(20):
            for cred, proj, tag in ((self.svc.cred_a, "PA", "a"), (self.svc.cred_b, "PB", "b")):
                r = self.svc.submit(cred, proj, f"load-{tag}-{i}", proved)
                if r["error"] is None:
                    offered["admitted"] += 1
                    tasks.append((cred, proj, r["result"]["task_id"]))
                elif r["error"] == "RATE_LIMITED":
                    offered["rate"] += 1
                elif r["error"] == "QUEUE_FULL":
                    offered["queue"] += 1
                else:
                    offered["other"] += 1
                time.sleep(0.02)
        self.assertEqual(offered["other"], 0)
        self.assertEqual(offered["admitted"] + offered["rate"] + offered["queue"], 40)
        for cred, proj, tid in tasks:
            done = self.svc.poll(cred, proj, tid, timeout=25.0)
            self.assertEqual(done["result"]["state"], "FINISHED")
        rows = self.svc.db_rows()
        per_project = {}
        for row in rows:
            per_project[row["project_id"]] = per_project.get(row["project_id"], 0) + 1
        # window quotas are ceilings, never exceeded, however the timing
        # interleaves admissions with queue/rate rejections
        self.assertLessEqual(per_project.get("PA", 0), 5)
        self.assertLessEqual(per_project.get("PB", 0), 5)
        self.assertGreaterEqual(per_project.get("PA", 0), 2)
        self.assertGreaterEqual(per_project.get("PB", 0), 2)
        self.assertEqual(offered["admitted"], len(rows))
        metrics = self.svc.metrics()
        self.assertLessEqual(metrics["peak_active_workers"], 2)
        self.assertLessEqual(metrics["peak_queued_tasks"], 4)
        self.assertEqual(metrics["counters"]["admitted_total"], len(rows))
        self.assertGreater(metrics["worker_cpu_ms"]["total"], 0)
        rejected = sum(metrics["rejected_by_reason"].values())
        self.assertEqual(rejected, 40 - len(rows))

    # ------------------------------------------------------------------- G43-LIVE
    def test_live_unavailable_without_admission(self):
        def run(entry_args):
            return subprocess.run(
                [sys.executable, "-B", "-m", "evals.run_phase43_live", *entry_args],
                cwd=str(ROOT), capture_output=True, text=True, timeout=60)

        res = run([])
        self.assertEqual(res.returncode, 2)
        out = json.loads(res.stdout)
        self.assertEqual(out["status"], "UNAVAILABLE")
        self.assertEqual(out["attempts"], 0)
        self.assertFalse(out["empirical_claim"])

        def admission(**over):
            doc = {
                "schema": "axiom.phase43-live-admission.v1", "approved": True,
                "backend": "ollama", "model": "m", "snapshot": "snap-1",
                "endpoint": "http://127.0.0.1:9/v1",
                "window_start_utc": "2000-01-01T00:00:00Z",
                "window_end_utc": "2999-01-01T00:00:00Z",
                "max_requests": 500, "max_cost": 10, "currency": "USD",
                "provider_retention": "none",
            }
            doc.update(over)
            path = self.tmp / "live-admission.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            return ["--admission", str(path)]

        res = run(admission(backend="simulated"))
        out = json.loads(res.stdout)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(out["reason"], "simulated_not_live")
        self.assertFalse(out["empirical_claim"])

        res = run(admission(max_requests=3))
        out = json.loads(res.stdout)
        self.assertEqual(out["reason"], "insufficient_request_budget_for_design")
        self.assertEqual(out["attempts"], 0)

        res = run(admission())
        out = json.loads(res.stdout)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(out["status"], "UNAVAILABLE")
        self.assertEqual(out["attempts"], 0)
        self.assertEqual(out["probe_attempts"], 1)

    # -------------------------------------------------------------- misc gates
    def test_second_supervisor_refused_on_lock(self):
        other = Phase43Supervisor(self.tmp, suffix="-second")
        # point the second instance at the same state dir/socket via env
        env = other.env()
        env["VS_STATE"] = str(self.svc.state_dir)
        env["VS_SOCKET"] = str(self.svc.socket_path)
        proc = subprocess.Popen(
            [sys.executable, "-B", str(other.launcher)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        out, err = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"SUPERVISOR_BUSY", err)
        # first supervisor untouched
        st = self.svc.submit(self.svc.cred_a, "PA", "second-1", _load_source("proved.ax"))
        self.assertIsNone(st["error"])

    def test_outside_profile_and_parse_refusals_are_typed(self):
        r = self.svc.submit(self.svc.cred_a, "PA", "prof-1", _load_source("unsupported.ax"))
        done = self.svc.poll(self.svc.cred_a, "PA", r["result"]["task_id"])
        self.assertEqual(done["result"]["state"], "FINISHED")
        self.assertEqual(done["result"]["result"]["status"], "UNSUPPORTED")
        r = self.svc.submit(self.svc.cred_a, "PA", "prof-2", "not axiom at all")
        done = self.svc.poll(self.svc.cred_a, "PA", r["result"]["task_id"])
        self.assertEqual(done["result"]["result"]["status"], "REFUTED")

    def test_public_fixtures_truth_sheet(self):
        doc = json.loads((FIX / "public-cases.json").read_text(encoding="utf-8"))
        for case in doc["cases"]:
            src = (FIX / case["source"]).read_text(encoding="utf-8")
            result = run_check({"schema": "axiom.local-oracle.v1",
                                "operation": "check", "source": src})
            self.assertEqual(result["status"], case["expected_f39_status"], case["name"])


if __name__ == "__main__":
    unittest.main()
