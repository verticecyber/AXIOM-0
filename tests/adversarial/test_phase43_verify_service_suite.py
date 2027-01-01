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

    def raw(self, payload: bytes, *, shutdown_write: bool = True, timeout: float = 30.0):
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

    def __init__(self, base: Path, *, disable_purge: bool = False, suffix: str = "",
                 deadline_s=None, result_ttl_s=None):
        self.deadline_s = deadline_s
        self.result_ttl_s = result_ttl_s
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
            " _deadline_s=float(os.environ['VS_DEADLINE_S']) if os.environ.get('VS_DEADLINE_S') else None,"
            " _result_ttl_s=float(os.environ['VS_RESULT_TTL']) if os.environ.get('VS_RESULT_TTL') else None,"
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
        if self.deadline_s is not None:
            env["VS_DEADLINE_S"] = str(self.deadline_s)
        if self.result_ttl_s is not None:
            env["VS_RESULT_TTL"] = str(self.result_ttl_s)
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
        # dispatched immediately: effective cap is the 10 s worker wall
        # cap, below the 12 s global deadline from admission
        self.assertGreaterEqual(done["result"]["elapsed_ms"], 9_000)
        self.assertLessEqual(done["result"]["elapsed_ms"], 12_000)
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
            from evals.run_phase43_live import corpus_manifest_sha256

            doc = {
                "schema": "axiom.phase43-live-admission.v1", "approved": True,
                "backend": "ollama", "model": "m", "snapshot": "snap-1",
                "endpoint": "http://127.0.0.1:9/v1",
                "window_start_utc": "2000-01-01T00:00:00Z",
                "window_end_utc": "2999-01-01T00:00:00Z",
                "max_requests": 500, "max_cost": 100.0, "max_cost_per_call": 0.01,
                "max_output_tokens": 256, "max_input_chars": 1000000,
                "currency": "USD", "provider_retention": "none",
                "corpus_manifest_sha256": corpus_manifest_sha256(),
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

    # ------------------------------------------------------- R1 regressions
    def test_fifo_head_blocks_later_pair_until_released(self):
        barrier = _variant("proved.ax", "vs_barrier")
        t1 = self.svc.submit(self.svc.cred_a, "PA", "fifo-a1", barrier)["result"]["task_id"]
        self.svc.wait_started(t1)
        t2 = self.svc.submit(self.svc.cred_a, "PA", "fifo-a2", barrier)["result"]["task_id"]
        t3 = self.svc.submit(self.svc.cred_b, "PB", "fifo-b1", barrier)["result"]["task_id"]
        time.sleep(0.6)
        st = self.svc.status(self.svc.cred_b, "PB", t3)
        self.assertEqual(st["result"]["state"], "QUEUED")  # head-of-line blocks
        self.assertNotIn(f"{t3}.started", self.svc.started_files())
        self.svc.release_barrier()
        results = {}
        for tid, cred, proj in [(t1, self.svc.cred_a, "PA"), (t2, self.svc.cred_a, "PA"),
                                (t3, self.svc.cred_b, "PB")]:
            results[tid] = self.svc.poll(cred, proj, tid)["result"]
            self.assertEqual(results[tid]["state"], "FINISHED")
        # durable dispatch order: head (t2) dispatched before t3
        self.assertLess(results[t1]["dispatch_seq"], results[t2]["dispatch_seq"])
        self.assertLess(results[t2]["dispatch_seq"], results[t3]["dispatch_seq"])

    def test_fifo_head_cancel_unblocks_next(self):
        barrier = _variant("proved.ax", "vs_barrier")
        t1 = self.svc.submit(self.svc.cred_a, "PA", "fxc-a1", barrier)["result"]["task_id"]
        self.svc.wait_started(t1)
        t2 = self.svc.submit(self.svc.cred_a, "PA", "fxc-a2", barrier)["result"]["task_id"]
        t3 = self.svc.submit(self.svc.cred_b, "PB", "fxc-b1", barrier)["result"]["task_id"]
        time.sleep(0.4)
        self.assertNotIn(f"{t3}.started", self.svc.started_files())
        self.svc.cancel(self.svc.cred_a, "PA", t2)
        self.svc.wait_started(t3, timeout=10.0)
        self.svc.release_barrier()
        self.assertEqual(self.svc.poll(self.svc.cred_b, "PB", t3)["result"]["state"], "FINISHED")

    def test_fifo_head_expires_then_next_starts(self):
        svc2 = Phase43Supervisor(self.tmp, suffix="-fifoexp", deadline_s=3.0)
        svc2.start()
        try:
            barrier = _variant("proved.ax", "vs_barrier")
            t1 = svc2.submit(svc2.cred_a, "PA", "fxe-a1", barrier)["result"]["task_id"]
            svc2.wait_started(t1)
            t2 = svc2.submit(svc2.cred_a, "PA", "fxe-a2", barrier)["result"]["task_id"]
            time.sleep(2.0)  # t3's own 3 s deadline lands after t2 expires
            t3 = svc2.submit(svc2.cred_b, "PB", "fxe-b1", barrier)["result"]["task_id"]
            st2 = svc2.poll(svc2.cred_a, "PA", t2, want="TIMEOUT", timeout=10.0)
            self.assertEqual(st2["result"]["reason"], "DEADLINE_EXCEEDED")
            svc2.wait_started(t3, timeout=10.0)
            svc2.release_barrier()
        finally:
            svc2.release_barrier()
            svc2.stop()

    def test_deadline_after_queue_wait_uses_global_saldo(self):
        barrier = _variant("proved.ax", "vs_barrier")
        sleepy = _variant("proved.ax", "vs_child")
        t1 = self.svc.submit(self.svc.cred_a, "PA", "dq-a1", barrier)["result"]["task_id"]
        t2 = self.svc.submit(self.svc.cred_b, "PB", "dq-b1", barrier)["result"]["task_id"]
        self.svc.wait_started(t1)
        self.svc.wait_started(t2)
        tq = self.svc.submit(self.svc.cred_a, "PC", "dq-a2", sleepy)["result"]["task_id"]
        time.sleep(3.0)
        self.svc.release_barrier()
        done = self.svc.poll(self.svc.cred_a, "PC", tq, want="TIMEOUT", timeout=20.0)
        # dispatched ~3 s after admission: cap is the remaining global
        # saldo (~9 s), not a fresh 10 s on top of the wait
        self.assertGreaterEqual(done["result"]["elapsed_ms"], 11_000)
        self.assertLessEqual(done["result"]["elapsed_ms"], 12_500)

    def test_rlimit_precondition_and_service_refusal(self):
        import resource as _resource
        from unittest import mock

        from axiomc import verify_service_worker as worker

        with mock.patch.object(_resource, "setrlimit",
                               side_effect=PermissionError("denied")):
            with self.assertRaises(worker.RlimitError):
                worker._set_rlimits()
            self.assertEqual(worker.main(), 4)
        r = self.svc.submit(self.svc.cred_a, "PA", "rlim-1",
                            _variant("proved.ax", "vs_rlimitfail"))
        done = self.svc.poll(self.svc.cred_a, "PA", r["result"]["task_id"])
        self.assertEqual((done["result"]["state"], done["result"]["reason"]),
                         ("FAILED", "WORKER_ERROR"))
        self.assertIsNone(done["result"]["result"])

    def test_socket_ownership_foreign_instance_refused(self):
        before = self.svc.socket_path.stat()
        other = Phase43Supervisor(self.tmp, suffix="-foreign")
        env = other.env()
        env["VS_SOCKET"] = str(self.svc.socket_path)
        env["VS_STATE"] = str(other.state_dir)
        proc = subprocess.Popen(
            [sys.executable, "-B", str(other.launcher)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        _out, err = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"SOCKET_IN_USE", err)
        self.assertTrue(self.svc.socket_path.exists(),
                        "foreign cleanup must not remove the live socket")
        after = self.svc.socket_path.stat()
        self.assertEqual((before.st_dev, before.st_ino), (after.st_dev, after.st_ino))
        # original service untouched and answering
        r = self.svc.submit(self.svc.cred_a, "PA", "own-1", _load_source("proved.ax"))
        self.assertIsNone(r["error"])
        self.svc.poll(self.svc.cred_a, "PA", r["result"]["task_id"])

    def test_socket_path_regular_file_refused_untouched(self):
        target = self.tmp / "occupied.sock"
        target.write_text("not a socket", encoding="utf-8")
        other = Phase43Supervisor(self.tmp, suffix="-regfile")
        env = other.env()
        env["VS_SOCKET"] = str(target)
        proc = subprocess.Popen(
            [sys.executable, "-B", str(other.launcher)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        _out, err = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"PATH_OCCUPIED", err)
        self.assertEqual(target.read_text(encoding="utf-8"), "not a socket")

    def test_expired_result_purged_by_maintenance(self):
        # unit-level: an already-expired RAM result is swept by
        # purge_expired(force=True) even with no old durable row
        from axiomc.verify_service import Supervisor, load_config

        cfg = load_config(self.svc.config_path)
        state = self.tmp / "unit-state"
        state.mkdir(parents=True, exist_ok=True)
        sup = Supervisor(cfg, state, self.tmp / "unit.sock")
        sup._init_db()
        sup.results_mem["ab" * 16] = ({"status": "VERIFIED"}, time.monotonic() - 1.0)
        sup.purge_expired(force=True)
        self.assertNotIn("ab" * 16, sup.results_mem)
        # idle integration: result disappears after TTL with no requests
        svc2 = Phase43Supervisor(self.tmp, suffix="-ttl", result_ttl_s=1.0)
        svc2.start()
        try:
            r = svc2.submit(svc2.cred_a, "PA", "ttl-1", _load_source("proved.ax"))
            tid = r["result"]["task_id"]
            done = svc2.poll(svc2.cred_a, "PA", tid)
            self.assertIsNotNone(done["result"]["result"])
            time.sleep(2.0)
            after = svc2.status(svc2.cred_a, "PA", tid)
            self.assertIsNone(after["result"]["result"])
            self.assertEqual(len(after["result"]["receipts"]), 2)
            self.assertIsNotNone(after["result"]["result_sha256"])
        finally:
            svc2.stop()

    def test_config_digest_binds_key_and_survives_reorder(self):
        from axiomc.verify_service import load_config

        cfg1 = load_config(self.svc.config_path)
        other = Phase43Supervisor(self.tmp, suffix="-otherkey")
        cfg2 = load_config(other.config_path)
        self.assertNotEqual(cfg1.config_sha256, cfg2.config_sha256)
        # reorder principals and projects: digest must be identical
        import shutil as _shutil

        secrets_doc = json.loads((self.svc.dir / "secrets.json").read_text())
        creds = list(reversed(secrets_doc["credentials"]))
        for c in creds:
            c["projects"] = list(reversed(c["projects"]))
        alt = self.tmp / "altcfg"
        alt.mkdir(exist_ok=True)
        alt_secrets = alt / "secrets.json"
        alt_secrets.write_text(json.dumps(
            {"schema": "axiom.verify-service.secrets.v1", "credentials": creds}))
        os.chmod(alt_secrets, 0o600)
        alt_config = alt / "config.json"
        alt_config.write_text(json.dumps({
            "schema": "axiom.verify-service.config.v1", "key_id": "f43-test-key-1",
            "signing_key_file": str(self.svc.dir / "signing.pem"),
            "secrets_file": str(alt_secrets)}))
        _shutil.copy(self.svc.dir / "signing.pem", alt / "signing.pem")
        os.chmod(alt / "signing.pem", 0o600)
        cfg3 = load_config(alt_config)
        self.assertEqual(cfg1.config_sha256, cfg3.config_sha256)

    def test_config_rotation_preserves_admission_digest(self):
        barrier = _variant("proved.ax", "vs_barrier")
        r = self.svc.submit(self.svc.cred_a, "PA", "rot-1", barrier)
        task_id = r["result"]["task_id"]
        admission = r["result"]["receipts"][0]
        self.svc.wait_started(task_id)
        self.svc.proc.send_signal(signal.SIGKILL)
        self.svc.proc.wait(timeout=5)
        # rotate the signing key under the same key_id, then restart
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import (
            Encoding, NoEncryption, PrivateFormat)

        new_key = Ed25519PrivateKey.generate()
        signing = self.svc.dir / "signing.pem"
        signing.write_bytes(new_key.private_bytes(
            Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        os.chmod(signing, 0o600)
        self.svc.start()
        st = self.svc.status(self.svc.cred_a, "PA", task_id)
        self.assertEqual(st["result"]["state"], "FAILED")
        self.assertEqual(st["result"]["reason"], "INTERRUPTED")
        terminal = st["result"]["receipts"][1]
        self.assertEqual(terminal["config_sha256"], admission["config_sha256"])

    def test_live_offline_mechanics(self):
        import contextlib
        import io

        from evals import run_phase43_live as live

        def admission_obj(**over):
            doc = {
                "schema": "axiom.phase43-live-admission.v1", "approved": True,
                "backend": "ollama", "model": "m", "snapshot": "snap-1",
                "endpoint": "http://127.0.0.1:9/v1",
                "window_start_utc": "2000-01-01T00:00:00Z",
                "window_end_utc": "2999-01-01T00:00:00Z",
                "max_requests": 500, "max_cost": 100.0, "max_cost_per_call": 0.01,
                "max_output_tokens": 256, "max_input_chars": 1000000,
                "currency": "USD", "provider_retention": "none",
                "corpus_manifest_sha256": live.corpus_manifest_sha256(),
            }
            doc.update(over)
            return doc

        def run_live(doc=None, raw=None, transport=None):
            path = self.tmp / "live-admission.json"
            if raw is not None:
                path.write_text(raw, encoding="utf-8")
            else:
                path.write_text(json.dumps(doc), encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = live.main(["--admission", str(path)], _transport=transport)
            return rc, json.loads(buf.getvalue())

        proved_src = _load_source("proved.ax")
        # empty probe blocks held-out after exactly one call
        calls = {"n": 0}

        def empty_transport(prompt, seed, arm):
            calls["n"] += 1
            return ""

        rc, out = run_live(admission_obj(), transport=empty_transport)
        self.assertEqual(rc, 2)
        self.assertEqual(out.get("reason"), "endpoint_unavailable_or_incoherent")
        self.assertEqual(calls["n"], 1)
        self.assertEqual(out["attempts"], 0)
        # incoherent probe also blocks
        calls["n"] = 0

        def garbage_transport(prompt, seed, arm):
            calls["n"] += 1
            return "not a program"

        rc, out = run_live(admission_obj(), transport=garbage_transport)
        self.assertEqual(rc, 2)
        self.assertEqual(calls["n"], 1)
        # a proved program returning only the first operand computes
        # the wrong soma: probe vectors refuse it before held-out
        calls["n"] = 0
        first_operand = proved_src.replace("%soma = ADD [a, b]", "%soma = VAL a")
        first_operand = first_operand.replace(
            "POST: OUT >= 0 AND OUT <= 2000000", "POST: OUT == a")
        first_operand = "\n".join(
            line for line in first_operand.splitlines() if "TEST:" not in line)

        def first_operand_transport(prompt, seed, arm):
            calls["n"] += 1
            return first_operand

        rc, out = run_live(admission_obj(), transport=first_operand_transport)
        self.assertEqual(rc, 2)
        self.assertEqual(out.get("reason"), "endpoint_unavailable_or_incoherent")
        self.assertEqual(calls["n"], 1)
        # window expiring between held-out calls: quota breach, never
        # a model-capacity result and never an empirical claim
        import datetime as _dt

        end = (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(seconds=12)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        calls["n"] = 0

        def slow_transport(prompt, seed, arm):
            calls["n"] += 1
            if calls["n"] == 1:
                return proved_src
            time.sleep(13.0)
            return "garbage"

        rc, out = run_live(admission_obj(window_end_utc=end), transport=slow_transport)
        self.assertEqual(rc, 2)
        self.assertEqual(out.get("reason"), "window_expired")
        self.assertFalse(out["empirical_claim"])
        # coherent probe, garbage held-out: completed without claim
        calls["n"] = 0

        def probe_then_garbage(prompt, seed, arm):
            calls["n"] += 1
            return proved_src if calls["n"] == 1 else "garbage"

        rc, out = run_live(admission_obj(), transport=probe_then_garbage)
        self.assertEqual(rc, 2)
        self.assertEqual(out["status"], "COMPLETED_NO_CLAIM")
        self.assertFalse(out["empirical_claim"])
        self.assertGreater(out["transport_calls"], 1)
        # exact decimal ceiling: 121 x 0.10 fits 12.10 exactly and the
        # cumulative reserve reconciles to the centavo (string-exact)
        calls["n"] = 0

        def exact_budget_transport(prompt, seed, arm):
            calls["n"] += 1
            return proved_src if calls["n"] == 1 else "garbage"

        rc, out = run_live(
            admission_obj(max_requests=121, max_cost=12.1, max_cost_per_call=0.1),
            transport=exact_budget_transport)
        self.assertEqual(out["status"], "COMPLETED_NO_CLAIM")
        self.assertEqual(out["transport_origin"], "injected")
        from decimal import Decimal as _Dec

        self.assertEqual(out["reserved_cost_worst_case"],
                         str(_Dec("0.1") * out["transport_calls"]))
        self.assertLessEqual(_Dec(out["reserved_cost_worst_case"]), _Dec("12.1"))
        calls["n"] = 0
        rc, out = run_live(
            admission_obj(max_requests=121, max_cost=12.09, max_cost_per_call=0.1),
            transport=exact_budget_transport)
        self.assertEqual(out["reason"], "cost_ceiling_unverifiable_for_design")
        self.assertEqual(calls["n"], 0)
        # transport unavailable after a coherent probe: unavailable
        # runs, never capacity failures or an empirical claim
        calls["n"] = 0

        def down_transport(prompt, seed, arm):
            calls["n"] += 1
            if calls["n"] == 1:
                return proved_src
            raise ConnectionError("transport down")

        rc, out = run_live(admission_obj(), transport=down_transport)
        self.assertEqual(rc, 2)
        self.assertFalse(out["empirical_claim"])
        self.assertEqual(out["transport_origin"], "injected")
        arms_report = out["protocol_report"]["arms"]
        self.assertGreater(
            sum(a["unavailable_runs"] for a in arms_report.values()), 0)
        # budget must cover probe + design (121): 120 is not enough, zero calls
        calls["n"] = 0
        rc, out = run_live(admission_obj(max_requests=120), transport=empty_transport)
        self.assertEqual(out["reason"], "insufficient_request_budget_for_design")
        self.assertEqual(calls["n"], 0)
        # unverifiable per-call cost: zero calls
        rc, out = run_live(admission_obj(max_cost_per_call=None),
                           transport=empty_transport)
        self.assertEqual(out["reason"], "cost_unverifiable")
        self.assertEqual(calls["n"], 0)
        # non-finite total cost in raw JSON: strict refusal, zero calls
        raw = json.dumps(admission_obj()).replace("100.0", "Infinity")
        rc, out = run_live(raw=raw, transport=empty_transport)
        self.assertEqual(out["reason"], "live_admission_unreadable")
        self.assertEqual(calls["n"], 0)
        # expired window and corpus mismatch: zero calls
        rc, out = run_live(admission_obj(window_end_utc="2000-06-01T00:00:00Z"),
                           transport=empty_transport)
        self.assertEqual(out["reason"], "admission_window_not_current")
        rc, out = run_live(admission_obj(corpus_manifest_sha256="0" * 64),
                           transport=empty_transport)
        self.assertEqual(out["reason"], "corpus_manifest_mismatch")
        self.assertEqual(calls["n"], 0)

    def test_frame_fragmentation_same_classification(self):
        proved = _load_source("proved.ax")
        obj = {"schema": REQ_SCHEMA, "id": "frag-1", "op": "submit",
               "project_id": "PA", "credential": self.svc.cred_a, "source": proved}
        payload = json.dumps(obj, sort_keys=True).encode() + b"\n"
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(15)
        sock.connect(str(self.svc.socket_path))
        try:
            for i in range(len(payload)):
                sock.sendall(payload[i:i + 1])
            sock.shutdown(socket.SHUT_WR)
            buf = bytearray()
            while b"\n" not in buf:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                buf.extend(chunk)
        finally:
            sock.close()
        resp = json.loads(bytes(buf))
        self.assertIsNone(resp["error"], resp)
        self.svc.poll(self.svc.cred_a, "PA", resp["result"]["task_id"])
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(15)
        sock.connect(str(self.svc.socket_path))
        try:
            sock.sendall(b"\xff")
            time.sleep(0.05)
            sock.sendall(b"\xfe\n")
            sock.shutdown(socket.SHUT_WR)
            buf = bytearray()
            while b"\n" not in buf:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                buf.extend(chunk)
        finally:
            sock.close()
        self.assertEqual(json.loads(bytes(buf))["error"], "BAD_REQUEST")

    def test_write_deadline_bounded_under_pressure(self):
        from axiomc import verify_service as vsvc
        from axiomc.verify_service import Supervisor, load_config

        cfg = load_config(self.svc.config_path)
        sup = Supervisor(cfg, self.tmp / "unit-state2", self.tmp / "unit2.sock")
        a, b = socket.socketpair()
        a.setblocking(False)
        filled = 0
        try:
            while True:
                filled += a.send(b"x" * 65536)
        except BlockingIOError:
            pass
        self.assertGreater(filled, 0)
        old = vsvc.WRITE_DEADLINE_S
        vsvc.WRITE_DEADLINE_S = 0.2
        try:
            started = time.monotonic()
            ok = sup._send(a, b"y" * 4096)
            elapsed = time.monotonic() - started
        finally:
            vsvc.WRITE_DEADLINE_S = old
            a.close()
            b.close()
        self.assertFalse(ok)
        self.assertLess(elapsed, 2.0)

    def test_gate_receipt_is_valid_json(self):
        if os.environ.get("AXIOM_F43_INNER_GATE"):
            self.skipTest("nested gate run")
        import hashlib as _hashlib

        evidence = self.tmp / "gate-evidence"
        env = dict(os.environ)
        env["F43_EVIDENCE"] = str(evidence)
        env["PYTHON"] = sys.executable
        clean = not subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            ["bash", "scripts/check_phase43.sh"], cwd=str(ROOT),
            capture_output=True, text=True, timeout=1200, env=env)
        status = json.loads((evidence / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(status["schema"], "axiom.phase43-gate.v1")
        self.assertEqual(status["head"], subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(ROOT),
            capture_output=True, text=True).stdout.strip())
        for step in status["steps"]:
            target = evidence / step["log"]
            self.assertTrue(target.is_file(), step)
            self.assertEqual(
                _hashlib.sha256(target.read_bytes()).hexdigest(),
                step["log_sha256"], step)
        live_steps = [s for s in status["steps"] if s["name"] == "live-unavailable"]
        if clean:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(status["result"], "PASS")
            self.assertEqual(len(live_steps), 1)
            self.assertEqual(live_steps[0]["classification"], "UNAVAILABLE")
            self.assertEqual(live_steps[0]["observed_rc"], 2)
        else:
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(status["result"], "FAIL")
            self.assertEqual(status["steps"][-1]["name"], "clean-tree")
            self.assertEqual(status["steps"][-1]["classification"], "FAIL")

    def test_gate_receipt_helper_roundtrip(self):
        import hashlib as _hashlib

        evidence = self.tmp / "receipt-unit"
        (evidence / "logs").mkdir(parents=True)
        helper = ROOT / "scripts" / "f43_gate_receipt.py"

        def make_steps(names):
            lines = []
            for name in names:
                log = evidence / "logs" / f"{name}.log"
                if name == "live-unavailable":
                    log.write_text(json.dumps({
                        "status": "UNAVAILABLE", "attempts": 0,
                        "empirical_claim": False}) + "\n", encoding="utf-8")
                else:
                    log.write_text("ok\n", encoding="utf-8")
                expected = 2 if name == "live-unavailable" else 0
                classification = "UNAVAILABLE" if name == "live-unavailable" else "PASS"
                lines.append(json.dumps({
                    "name": name, "classification": classification,
                    "expected_rc": expected, "observed_rc": expected,
                    "log": f"logs/{name}.log",
                    "log_sha256": _hashlib.sha256(log.read_bytes()).hexdigest(),
                    "command": ["true"]}))
            (evidence / ".steps.ndjson").write_text("\n".join(lines) + "\n", encoding="utf-8")

        def assemble_validate(result="PASS", reason=""):
            asm = subprocess.run(
                [sys.executable, "-B", str(helper), "assemble", "--evidence", str(evidence),
                 "--head", "head-x", "--tree", "tree-y", "--result", result,
                 "--reason", reason],
                capture_output=True, text=True, timeout=60)
            assert asm.returncode == 0, asm.stdout + asm.stderr
            return subprocess.run(
                [sys.executable, "-B", str(helper), "validate", "--evidence", str(evidence),
                 "--head", "head-x", "--tree", "tree-y"],
                capture_output=True, text=True, timeout=60)

        mandatory = ["clean-tree", "dedicated-suite", "live-unavailable", "live-shape"]
        make_steps(mandatory)
        val = assemble_validate()
        self.assertEqual(val.returncode, 0, val.stdout + val.stderr)
        doc = json.loads((evidence / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["head"], "head-x")
        # zero-step PASS and missing-mandatory-step PASS both refuse
        make_steps([])
        self.assertNotEqual(assemble_validate().returncode, 0)
        make_steps(["clean-tree", "dedicated-suite", "live-shape"])
        self.assertNotEqual(assemble_validate().returncode, 0)
        # live step declaring rc 0 autoconsistently still refuses:
        # its rc is fixed at 2 by the versioned gate entry
        make_steps(mandatory)
        lines = (evidence / ".steps.ndjson").read_text().splitlines()
        live_line = json.loads(lines[2])
        live_line["expected_rc"] = 0
        live_line["observed_rc"] = 0
        lines[2] = json.dumps(live_line)
        (evidence / ".steps.ndjson").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertNotEqual(assemble_validate().returncode, 0)
        # tampered log refuses
        make_steps(mandatory)
        assemble_validate()
        (evidence / "logs" / "clean-tree.log").write_text("tampered\n", encoding="utf-8")
        bad = subprocess.run(
            [sys.executable, "-B", str(helper), "validate", "--evidence", str(evidence),
             "--head", "head-x", "--tree", "tree-y"],
            capture_output=True, text=True, timeout=60)
        self.assertNotEqual(bad.returncode, 0)

    def test_contention_dispatch_and_finish_recover(self):
        # In-process deterministic contention: a write transaction held
        # by a second connection must not let the dispatcher publish
        # RUNNING in RAM while SQLite still says QUEUED (or kill the
        # runner thread); after release the task completes exactly once.
        import threading as _threading

        from axiomc import verify_service_receipt as _rm
        from axiomc.verify_service import Supervisor, TaskMem, load_config

        cfg = load_config(self.svc.config_path)
        state = self.tmp / "unit-contention"
        state.mkdir(parents=True, exist_ok=True)
        sup = Supervisor(cfg, state, self.tmp / "unit-ct.sock")
        sup._init_db()
        source = _load_source("proved.ax")
        source_sha = hashlib.sha256(source.encode()).hexdigest()
        task_id = "cd" * 16
        admitted = _rm.now_utc()
        admission = sup._make_receipt(
            "admission", task_id, "ct-unit", "principal-a", "PA", source_sha,
            "QUEUED", None, admitted, None, 0, 1, None, None, [])
        sup._db_write(
            "INSERT INTO tasks(task_id,request_id,principal_id,project_id,"
            "source_sha256,config_sha256,state,reason,admitted_utc,finished_utc,"
            "elapsed_ms,worker_cpu_ms,result_sha256,obligation_digests,"
            "admission_receipt,terminal_receipt,window_epoch,dispatch_seq)"
            " VALUES(?,?,?,?,?,?, 'QUEUED',NULL,?,NULL,0,NULL,NULL,'[]',?,NULL,?,0)",
            (task_id, "ct-unit", "principal-a", "PA", source_sha,
             cfg.config_sha256, admitted,
             json.dumps(admission, sort_keys=True), 281474976))
        now_mono = time.monotonic()
        sup.tasks[task_id] = TaskMem(
            task_id=task_id, request_id="ct-unit", principal_id="principal-a",
            project_id="PA", source_sha256=source_sha, source=source,
            admitted_utc=admitted, admitted_monotonic=now_mono,
            deadline_monotonic=now_mono + 12.0, seq=1,
            config_sha256=cfg.config_sha256)
        locked = _threading.Event()
        release = _threading.Event()

        def hold_lock():
            conn = sqlite3.connect(str(state / "verify-service.sqlite3"),
                                   isolation_level=None, timeout=10)
            try:
                conn.execute("BEGIN IMMEDIATE")
                locked.set()
                release.wait(timeout=20)
                conn.execute("ROLLBACK")
            finally:
                conn.close()

        holder = _threading.Thread(target=hold_lock, daemon=True)
        holder.start()
        self.assertTrue(locked.wait(timeout=10))
        runner = _threading.Thread(target=sup._runner_loop, daemon=True)
        runner.start()
        time.sleep(2.0)
        # during contention RAM and DB must agree: still QUEUED, no spawn
        self.assertEqual(sup.tasks[task_id].state, "QUEUED")
        conn = sqlite3.connect(str(state / "verify-service.sqlite3"), timeout=10)
        try:
            db_state = conn.execute(
                "SELECT state FROM tasks WHERE task_id=?", (task_id,)).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(db_state, "QUEUED")
        self.assertEqual(sup.metrics["workers_spawned_total"], 0)
        release.set()
        holder.join(timeout=10)
        deadline = time.monotonic() + 20
        final_state = None
        while time.monotonic() < deadline:
            conn = sqlite3.connect(str(state / "verify-service.sqlite3"), timeout=10)
            try:
                final_state = conn.execute(
                    "SELECT state FROM tasks WHERE task_id=?", (task_id,)).fetchone()[0]
            finally:
                conn.close()
            if final_state == "FINISHED":
                break
            time.sleep(0.1)
        sup.stop_event.set()
        runner.join(timeout=5)
        self.assertEqual(final_state, "FINISHED")
        self.assertEqual(sup.metrics["workers_spawned_total"], 1)

    def test_purge_preserves_recent_result_and_reconciles(self):
        proved = _load_source("proved.ax")
        rold = self.svc.submit(self.svc.cred_a, "PA", "prg-old", proved)
        old_id = rold["result"]["task_id"]
        self.svc.poll(self.svc.cred_a, "PA", old_id)
        rnew = self.svc.submit(self.svc.cred_a, "PA", "prg-new", proved)
        new_id = rnew["result"]["task_id"]
        done = self.svc.poll(self.svc.cred_a, "PA", new_id)
        self.assertIsNotNone(done["result"]["result"])
        conn = sqlite3.connect(str(self.svc.state_dir / "verify-service.sqlite3"))
        conn.execute(
            "UPDATE tasks SET admitted_utc='2000-01-01T00:00:00.000000Z',"
            " finished_utc='2000-01-01T00:00:01.000000Z' WHERE task_id=?", (old_id,))
        conn.commit()
        conn.close()
        time.sleep(0.6)
        after = self.svc.status(self.svc.cred_a, "PA", new_id)
        self.assertIsNotNone(after["result"]["result"],
                             "unrelated purge must not drop a recent result")
        self.assertEqual(self.svc.status(self.svc.cred_a, "PA", old_id)["error"],
                         "TASK_NOT_FOUND")
        metrics = self.svc.metrics()
        self.assertEqual(metrics["counters"]["admitted_total"], 1)

    def test_frame_extra_after_lf_segmentation_equivalence(self):
        proved = _load_source("proved.ax")
        obj = {"schema": REQ_SCHEMA, "id": "seg-1", "op": "submit",
               "project_id": "PA", "credential": self.svc.cred_a, "source": proved}
        frame = json.dumps(obj, sort_keys=True).encode() + b"\n"
        variants = [
            [frame + b"EXTRA"],
            [frame[:-1] + b"\n", b"E", b"XTRA"],
            [bytes([b]) for b in (frame + b"EXTRA")],
        ]
        for chunks in variants:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(15)
            sock.connect(str(self.svc.socket_path))
            try:
                for chunk in chunks:
                    sock.sendall(chunk)
                    if len(chunks) < 10:
                        time.sleep(0.05)
                sock.shutdown(socket.SHUT_WR)
                buf = bytearray()
                while b"\n" not in buf:
                    data = sock.recv(65536)
                    if not data:
                        break
                    buf.extend(data)
            finally:
                sock.close()
            resp = json.loads(bytes(buf))
            self.assertEqual(resp["error"], "BAD_REQUEST", resp)
        self.assertEqual(self.svc.metrics()["counters"]["workers_spawned_total"], 0)

    def test_socket_unknown_owner_preserved(self):
        target = self.tmp / "unknown.sock"
        raw = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        raw.bind(str(target))
        raw.close()  # leaves a socket file with no listener and no owner record
        other = Phase43Supervisor(self.tmp, suffix="-unknown")
        env = other.env()
        env["VS_SOCKET"] = str(target)
        proc = subprocess.Popen(
            [sys.executable, "-B", str(other.launcher)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        _out, err = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"SOCKET_OWNERSHIP_UNKNOWN", err)
        self.assertTrue(target.exists())

    def test_adapter_output_cap_enforced(self):
        import io as _io
        from unittest import mock

        import evals.run_live_llm_evals as live_evals

        captured = {}

        class _Resp:
            def __init__(self, payload):
                self._payload = payload

            def read(self):
                return json.dumps(self._payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            captured["payload"] = json.loads(req.data.decode())
            if "grammar" in str(req.full_url) or captured.get("kind") == "llamacpp":
                return _Resp({"content": "x"})
            return _Resp({"response": "x"})

        with mock.patch.object(live_evals.urllib.request, "urlopen", fake_urlopen):
            captured["kind"] = "llamacpp"
            live_evals._call_live_llm("llamacpp", "http://x", "m", "p",
                                      max_output_tokens=123)
            self.assertEqual(captured["payload"]["n_predict"], 123)
            captured["kind"] = "ollama"
            live_evals._call_live_llm("ollama", "http://x", "m", "p",
                                      max_output_tokens=123)
            self.assertEqual(captured["payload"]["options"]["num_predict"], 123)
            captured["kind"] = "openai"
            with mock.patch.object(live_evals.urllib.request, "urlopen",
                                   lambda req, timeout=None: (
                                       captured.__setitem__(
                                           "payload", json.loads(req.data.decode())),
                                       _Resp({"choices": [{"message": {"content": "x"}}]}))[1]):
                live_evals._call_live_llm("openai", "http://x", "m", "p",
                                          max_output_tokens=123)
            self.assertEqual(captured["payload"]["max_tokens"], 123)

    def test_publication_deadline_boundary_under_contention(self):
        # R3: a FINISHED result whose durable publication only becomes
        # possible after the worker deadline must settle as TIMEOUT
        # without result; published before the deadline it stays FINISHED.
        import threading as _threading

        from axiomc import verify_service_receipt as _rm
        from axiomc.verify_service import Supervisor, TaskMem, load_config

        cfg = load_config(self.svc.config_path)
        state = self.tmp / "unit-publish"
        state.mkdir(parents=True, exist_ok=True)
        sup = Supervisor(cfg, state, self.tmp / "unit-pub.sock")
        sup._init_db()
        proved_result = run_check({"schema": "axiom.local-oracle.v1",
                                   "operation": "check",
                                   "source": _load_source("proved.ax")})
        self.assertEqual(proved_result["status"], "VERIFIED")

        def make_running(tag, deadline_s):
            source = _load_source("proved.ax")
            source_sha = hashlib.sha256(source.encode()).hexdigest()
            task_id = hashlib.sha256(tag.encode()).hexdigest()[:32]
            admitted = _rm.now_utc()
            admission = sup._make_receipt(
                "admission", task_id, tag, "principal-a", "PA", source_sha,
                "QUEUED", None, admitted, None, 0, 1, None, None, [])
            sup._db_write(
                "INSERT INTO tasks(task_id,request_id,principal_id,project_id,"
                "source_sha256,config_sha256,state,reason,admitted_utc,finished_utc,"
                "elapsed_ms,worker_cpu_ms,result_sha256,obligation_digests,"
                "admission_receipt,terminal_receipt,window_epoch,dispatch_seq)"
                " VALUES(?,?,?,?,?,?, 'RUNNING',NULL,?,NULL,0,NULL,NULL,'[]',?,NULL,?,1)",
                (task_id, tag, "principal-a", "PA", source_sha, cfg.config_sha256,
                 admitted, json.dumps(admission, sort_keys=True), 281474976))
            now_mono = time.monotonic()
            task = TaskMem(
                task_id=task_id, request_id=tag, principal_id="principal-a",
                project_id="PA", source_sha256=source_sha, source=source,
                admitted_utc=admitted, admitted_monotonic=now_mono,
                deadline_monotonic=now_mono + 30.0, seq=1,
                config_sha256=cfg.config_sha256, state="RUNNING",
                started_monotonic=now_mono,
                worker_deadline_monotonic=now_mono + deadline_s)
            sup.tasks[task_id] = task
            return task

        def db_row(task_id):
            conn = sqlite3.connect(str(state / "verify-service.sqlite3"), timeout=10)
            conn.row_factory = sqlite3.Row
            try:
                return dict(conn.execute(
                    "SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone())
            finally:
                conn.close()

        # case 1: lock released only after the worker deadline
        late = make_running("pub-late", deadline_s=2.5)
        locked = _threading.Event()

        def hold_lock(seconds):
            conn = sqlite3.connect(str(state / "verify-service.sqlite3"),
                                   isolation_level=None, timeout=10)
            try:
                conn.execute("BEGIN IMMEDIATE")
                locked.set()
                time.sleep(seconds)
                conn.execute("ROLLBACK")
            finally:
                conn.close()

        holder = _threading.Thread(target=hold_lock, args=(3.5,), daemon=True)
        holder.start()
        self.assertTrue(locked.wait(timeout=10))
        with sup.lock:
            sup._finish_locked(late, "FINISHED", "COMPLETED", result=proved_result)
        holder.join(timeout=10)
        row = db_row(late.task_id)
        self.assertEqual(row["state"], "TIMEOUT")
        self.assertEqual(row["reason"], "DEADLINE_EXCEEDED")
        self.assertIsNone(row["result_sha256"])
        self.assertEqual(json.loads(row["obligation_digests"]), [])
        terminal = json.loads(row["terminal_receipt"])
        self.assertEqual(terminal["state"], "TIMEOUT")
        self.assertIsNone(terminal["result_sha256"])
        self.assertNotIn(late.task_id, sup.results_mem)
        # case 2: publication comfortably inside the deadline
        early = make_running("pub-early", deadline_s=10.0)
        with sup.lock:
            sup._finish_locked(early, "FINISHED", "COMPLETED", result=proved_result)
        row = db_row(early.task_id)
        self.assertEqual(row["state"], "FINISHED")
        self.assertIsNotNone(row["result_sha256"])
        self.assertIn(early.task_id, sup.results_mem)
        # case 3: zero saldo before the first attempt settles TIMEOUT
        zero = make_running("pub-zero", deadline_s=0.0)
        with sup.lock:
            sup._finish_locked(zero, "FINISHED", "COMPLETED", result=proved_result)
        row = db_row(zero.task_id)
        self.assertEqual((row["state"], row["reason"]), ("TIMEOUT", "DEADLINE_EXCEEDED"))
        self.assertIsNone(row["result_sha256"])

    def test_metrics_window_expires_old_observations(self):
        from axiomc.verify_service import Supervisor, load_config

        cfg = load_config(self.svc.config_path)
        state = self.tmp / "unit-metrics"
        state.mkdir(parents=True, exist_ok=True)
        sup = Supervisor(cfg, state, self.tmp / "unit-met.sock")
        sup._init_db()
        old = time.time() - 25 * 3600
        sup._rejected_events.append((old, "BAD_REQUEST"))
        sup._rejected_events.append((time.time(), "FRAME_TOO_LARGE"))
        sup._peak_active_events.append((old, 2))
        sup._peak_active_events.append((time.time(), 1))
        sup._spawned_events.append((old,))
        sup._spawned_events.append((time.time(),))
        sup._write_metrics_snapshot()
        snap = json.loads((state / "metrics-snapshot.json").read_text(encoding="utf-8"))
        self.assertEqual(snap["rejected_by_reason"], {"FRAME_TOO_LARGE": 1})
        self.assertEqual(snap["peak_active_workers"], 1)
        self.assertEqual(snap["counters"]["workers_spawned_total"], 1)

    def test_public_fixtures_truth_sheet(self):
        doc = json.loads((FIX / "public-cases.json").read_text(encoding="utf-8"))
        for case in doc["cases"]:
            src = (FIX / case["source"]).read_text(encoding="utf-8")
            result = run_check({"schema": "axiom.local-oracle.v1",
                                "operation": "check", "source": src})
            self.assertEqual(result["status"], case["expected_f39_status"], case["name"])


if __name__ == "__main__":
    unittest.main()
