"""AXIOM-0 F41 host ABI pilot: capability-gated structured execution
with a durable, recoverable ledger over an activated F40 workspace.

The supervisor serves strict NDJSON on stdin/stdout, reserves budget
through the proved F38 reserve capsule inside the ledger transaction,
emits effects through a local peer subprocess (one socketpair session
per worker slot), and finalizes only on verified peer confirmation.
States are durable in SQLite (WAL + synchronous=FULL): PREPARED,
ISSUED, UNCERTAIN, COMPLETED, FAILED_KNOWN. Cancellation is structured
(SIGINT/SIGTERM): admission stops, queued work is cancelled, in-flight
emissions stay recoverable, and peer processes are reaped.

Harness-only hooks (never ABI fields): environment variables
AXIOM_HOST_REPLAY_STOPPED, AXIOM_HOST_BARRIER_DIR and
AXIOM_HOST_PAUSE_AFTER_PREPARED / _AFTER_ISSUED / _AFTER_CONFIRM /
_BEFORE_MIGRATE_COMMIT let the gate stop the supervisor at exact
checkpoints; peer behaviours live in axiomc.host_abi_peer.
"""
import hashlib
import json
import os
import queue
import select
import selectors
import signal
import socket
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from . import workspace as _ws
from .host_abi_ndjson import (FRAME_LIMIT_BYTES, FrameCancelled,
                              FrameDeadlineExceeded, FrameReader, NdjsonError,
                              canonical_bytes, is_int, strict_parse,
                              valid_id_or_key, write_frame)
from .lexer_parser import parse_l1
from .semantic_oracle import TAG_OK, eval_node

REQUEST_SCHEMA = "axiom.host.request.v1"
REPLY_SCHEMA = "axiom.host.reply.v1"
PEER_REQUEST_SCHEMA = "axiom.host.peer.request.v1"
PEER_REPLY_SCHEMA = "axiom.host.peer.reply.v1"
RECEIPT_SCHEMA = "axiom.host.receipt.v1"
HOST_POLICY_SCHEMA = "axiom.host.policy.v1"
CAPABILITY = "reserve.local.v1"
LEDGER_USER_VERSION = 1

DEADLINE_MS = 5000
CANCEL_MS = 3000
QUEUE_WAITING = 4
PEER_AS_BYTES = 268435456
OWNER_HEARTBEAT_STALE_MS = 2000

RESERVE_RULE_FILE = "reserve_budget.ax"
RESERVE_RULE_SHA256 = "6253daf79f0b1fc4db2c4a2aae84ca9bca21386db3cd8c22119044b6b9354ef4"
RECONCILE_RULE_FILE = "reconcile_delta.ax"
RECONCILE_RULE_SHA256 = "ec9a7d152dd559baa8ed611d2a583c9793c800440fd3e353638aa78d9792fc5d"

KNOWN_STATES = ("PREPARED", "ISSUED", "UNCERTAIN", "COMPLETED", "FAILED_KNOWN")
WIRE_CODES = {
    "BAD_REQUEST", "FRAME_TOO_LARGE", "CAPABILITY_DENIED", "WORKSPACE_MISMATCH",
    "QUEUE_FULL", "DEADLINE_EXCEEDED", "CANCELLED", "KEY_CONFLICT",
    "KEY_NOT_FOUND", "BUDGET_EXCEEDED", "MIGRATION_REQUIRED", "STATE_INVALID",
    "BACKEND_ERROR", "PEER_REJECTED", "PEER_PROTOCOL_ERROR", "EFFECT_DISABLED",
}

_REPO_ROOT = Path(__file__).resolve().parent.parent


class _DeadlineExceeded(Exception):
    """The job's absolute monotonic deadline passed at a durable
    transition boundary; no new write may be requested."""


class HostError(Exception):
    def __init__(self, code: str, message: str, status: str = "ERROR"):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


# ---------------------------------------------------------------- policies

def parse_host_policy(path) -> tuple:
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise HostError("BAD_REQUEST", f"host policy unreadable: {exc}")
    try:
        obj = strict_parse(raw)
    except NdjsonError as exc:
        raise HostError("BAD_REQUEST", f"host policy invalid: {exc}")
    if set(obj) != {"schema", "capabilities", "peer_mode", "workers", "budget_limit"}:
        raise HostError("BAD_REQUEST", "host policy keys invalid")
    if obj["schema"] != HOST_POLICY_SCHEMA:
        raise HostError("BAD_REQUEST", "host policy schema invalid")
    caps = obj["capabilities"]
    if (type(caps) is not list or len(caps) > 1
            or any(type(c) is not str or c != CAPABILITY for c in caps)
            or len(set(caps)) != len(caps)):
        raise HostError("BAD_REQUEST", "host policy capabilities invalid")
    if obj["peer_mode"] not in ("reconcilable", "opaque", "http", "http_opaque"):
        raise HostError("BAD_REQUEST", "host policy peer_mode invalid")
    if not is_int(obj["workers"]) or obj["workers"] not in (1, 2):
        raise HostError("BAD_REQUEST", "host policy workers invalid")
    if not is_int(obj["budget_limit"]) or not 1 <= obj["budget_limit"] <= 1000000:
        raise HostError("BAD_REQUEST", "host policy budget_limit invalid")
    return obj, hashlib.sha256(raw).hexdigest()


def _check_no_symlink_components(base: Path, rel_parts_list) -> None:
    for rel in rel_parts_list:
        cur = base
        for part in Path(rel).parts:
            cur = cur / part
            if cur.is_symlink():
                raise HostError("STATE_INVALID", f"symlink in persistence path: {rel}")


def load_workspace_identity(workspace_dir, workspace_policy_path) -> dict:
    root = _ws._Root(str(workspace_dir))
    try:
        current = root.read_current()
        if current is None:
            raise HostError("WORKSPACE_MISMATCH", "workspace has no active snapshot")
        snap = _ws._load_snapshot(root, current["snapshot_sha256"])
        _ws._load_lock_from_cache(root, snap["lock_sha256"])
        _policy, policy_sha = _ws._load_policy(str(workspace_policy_path))
    except HostError:
        raise
    except _ws.WorkspaceError as exc:
        raise HostError("WORKSPACE_MISMATCH", f"workspace validation failed: {exc.cause}")
    except (OSError, ValueError) as exc:
        raise HostError("WORKSPACE_MISMATCH", f"workspace validation failed: {exc}")
    if policy_sha != snap["policy_sha256"]:
        raise HostError("WORKSPACE_MISMATCH",
                        "workspace policy bytes diverge from the active snapshot policy")
    return {"token": f"{current['generation']}:{current['snapshot_sha256']}",
            "snapshot_sha256": current["snapshot_sha256"],
            "lock_sha256": snap["lock_sha256"],
            "workspace_policy_sha256": policy_sha}


def load_rules(workspace_dir) -> dict:
    base = Path(workspace_dir)
    _check_no_symlink_components(base, ["rules", f"rules/{RESERVE_RULE_FILE}",
                                        f"rules/{RECONCILE_RULE_FILE}"])
    rules = {}
    for label, fname, pin in (("reserve", RESERVE_RULE_FILE, RESERVE_RULE_SHA256),
                              ("reconcile", RECONCILE_RULE_FILE, RECONCILE_RULE_SHA256)):
        path = base / "rules" / fname
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise HostError("STATE_INVALID", f"rule file unreadable: {fname}: {exc}")
        digest = hashlib.sha256(raw).hexdigest()
        if digest != pin:
            raise HostError("STATE_INVALID", f"rule file digest mismatch: {fname}")
        try:
            prog = parse_l1(raw.decode("utf-8"))
        except Exception as exc:
            raise HostError("STATE_INVALID", f"rule file does not parse: {fname}: {exc}")
        if len(prog.nodes) != 1:
            raise HostError("STATE_INVALID", f"rule file must contain one node: {fname}")
        rules[label] = {"sha256": digest, "prog": prog, "node": prog.nodes[0].name}
    return rules


def _eval_capsule(rule: dict, args) -> int:
    tag, _err, val = eval_node(rule["prog"], rule["node"], list(args))
    if tag != TAG_OK:
        raise HostError("BACKEND_ERROR", f"capsule execution trapped: {rule['node']}")
    return val


def eval_reserve(rules: dict, limit: int, spent: int, reserved: int, amount: int) -> int:
    """Run the reserve capsule under its PRE domain (checked by caller)."""
    value = _eval_capsule(rules["reserve"], [limit, spent, reserved, amount])
    if value != -1 and value != reserved + amount:
        raise HostError("BACKEND_ERROR", "reserve capsule output violates its POST")
    return value


def eval_reconcile(rules: dict, expected: int, observed: int) -> int:
    return _eval_capsule(rules["reconcile"], [expected, observed])


def request_fingerprint(key: str, amount: int) -> str:
    return hashlib.sha256(canonical_bytes({"amount": amount, "key": key})).hexdigest()


# ---------------------------------------------------------------- ledger

_V1_DDL = [
    "CREATE TABLE identity (id INTEGER PRIMARY KEY CHECK(id=1),"
    " workspace_token TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL,"
    " lock_sha256 TEXT NOT NULL, workspace_policy_sha256 TEXT NOT NULL,"
    " host_policy_sha256 TEXT NOT NULL, capability TEXT NOT NULL,"
    " peer_mode TEXT NOT NULL, budget_limit INTEGER NOT NULL)",
    "CREATE TABLE balance (id INTEGER PRIMARY KEY CHECK(id=1),"
    " limit_amount INTEGER NOT NULL, spent INTEGER NOT NULL,"
    " reserved INTEGER NOT NULL, next_seq INTEGER NOT NULL)",
    "CREATE TABLE requests (key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,"
    " amount INTEGER NOT NULL, sequence INTEGER NOT NULL UNIQUE,"
    " state TEXT NOT NULL, effect_id TEXT, cause TEXT, owner TEXT,"
    " replay_tick INTEGER NOT NULL)",
    "CREATE TABLE intents (key TEXT PRIMARY KEY REFERENCES requests(key),"
    " request_sha256 TEXT NOT NULL,"
    " status TEXT NOT NULL CHECK(status IN ('OPEN','FULFILLED','RELEASED')),"
    " effect_id TEXT)",
    "CREATE TABLE confirmations (key TEXT PRIMARY KEY REFERENCES requests(key),"
    " effect_id TEXT, evidence_sha256 TEXT NOT NULL, peer_status TEXT NOT NULL)",
    "CREATE TABLE supervisors (instance TEXT PRIMARY KEY, heartbeat_ms INTEGER NOT NULL)",
]


def ledger_paths(workspace_dir):
    host_dir = Path(workspace_dir) / ".axiom" / "host"
    return host_dir, host_dir / "ledger.sqlite3", host_dir / "peer.sqlite3"


def _check_host_paths(workspace_dir: Path) -> None:
    _check_no_symlink_components(workspace_dir, [".axiom", ".axiom/host"])
    host_dir, ledger_path, peer_path = ledger_paths(workspace_dir)
    for p in (ledger_path, peer_path):
        if p.is_symlink():
            raise HostError("STATE_INVALID", f"symlink database path: {p.name}")


def _connect(path, busy_ms: int):
    conn = sqlite3.connect(str(path), timeout=max(busy_ms, 1) / 1000.0,
                           isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=FULL")
    conn.execute(f"PRAGMA busy_timeout={int(max(busy_ms, 1))}")
    return conn


def _probe_user_version(path: Path):
    if not path.is_file():
        return None
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, isolation_level=None)
    try:
        conn.execute("SELECT name FROM sqlite_master LIMIT 1").fetchone()
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def _identity_values(identity: dict, host_policy_sha: str, host_policy: dict):
    return (identity["token"], identity["snapshot_sha256"], identity["lock_sha256"],
            identity["workspace_policy_sha256"], host_policy_sha,
            CAPABILITY, host_policy["peer_mode"], host_policy["budget_limit"])


def _read_identity(conn):
    try:
        row = conn.execute("SELECT * FROM identity WHERE id=1").fetchone()
    except sqlite3.DatabaseError:
        return None
    return dict(row) if row else None


def _identity_matches(stored: dict, identity: dict, host_policy_sha: str) -> bool:
    return (stored["workspace_token"] == identity["token"]
            and stored["snapshot_sha256"] == identity["snapshot_sha256"]
            and stored["lock_sha256"] == identity["lock_sha256"]
            and stored["workspace_policy_sha256"] == identity["workspace_policy_sha256"]
            and stored["host_policy_sha256"] == host_policy_sha)


def _create_v1_tables(conn) -> None:
    for ddl in _V1_DDL:
        conn.execute(ddl)


def init_ledger(workspace_dir, identity, host_policy_sha, host_policy) -> Path:
    host_dir, ledger_path, peer_path = ledger_paths(workspace_dir)
    _check_host_paths(Path(workspace_dir))
    host_dir.mkdir(parents=True, exist_ok=True)
    version = _probe_user_version(ledger_path)
    if version is not None and version != LEDGER_USER_VERSION:
        if version == 0:
            raise HostError("MIGRATION_REQUIRED", "ledger schema v0 requires explicit migrate")
        raise HostError("STATE_INVALID", f"unsupported ledger version: {version}")
    if version == LEDGER_USER_VERSION:
        conn = _connect(ledger_path, 5000)
        try:
            stored = _read_identity(conn)
            if stored is None or not _identity_matches(stored, identity, host_policy_sha):
                raise HostError("WORKSPACE_MISMATCH", "ledger identity diverges from workspace")
        finally:
            conn.close()
        return ledger_path
    if peer_path.exists():
        raise HostError("STATE_INVALID", "peer database exists without a ledger")
    conn = _connect(ledger_path, 5000)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for ddl in _V1_DDL:
                conn.execute(ddl)
            conn.execute(
                "INSERT INTO identity VALUES(1, ?, ?, ?, ?, ?, ?, ?, ?)",
                _identity_values(identity, host_policy_sha, host_policy))
            conn.execute("INSERT INTO balance VALUES(1, ?, 0, 0, 1)",
                         (host_policy["budget_limit"],))
            conn.execute(f"PRAGMA user_version={LEDGER_USER_VERSION}")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    return ledger_path


# ---------------------------------------------------------------- peer client

class PeerCallError(Exception):
    def __init__(self, kind: str, message: str = ""):
        super().__init__(message or kind)
        self.kind = kind  # timeout | eof | invalid | cancelled


class PeerSession:
    def __init__(self, supervisor, slot: int):
        self.supervisor = supervisor
        self.slot = slot
        self.proc = None
        self.sock = None
        self.reader = None
        self.counter = 0
        self.dead = True

    @property
    def pid(self):
        return self.proc.pid if self.proc is not None else None

    def start(self, deadline_abs: float = None) -> None:
        if not self.dead:
            return
        if self.proc is not None:
            self._reap()
        sup = self.supervisor
        read_r, read_w = os.pipe()
        os.set_blocking(read_r, False)
        parent_sock, child_sock = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        env = dict(os.environ)
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(_REPO_ROOT) + (os.pathsep + existing if existing else "")
        env["PYTHONUNBUFFERED"] = "1"
        try:
            self.proc = subprocess.Popen(
                [sys.executable, "-B", "-m", "axiomc.host_abi_peer",
                 "--db", str(sup.peer_path), "--mode", sup.host_policy["peer_mode"],
                 "--fd", str(child_sock.fileno()), "--ready-fd", str(read_w),
                 "--rlimit-as", str(PEER_AS_BYTES)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                pass_fds=(child_sock.fileno(), read_w), env=env, cwd=str(_REPO_ROOT))
        finally:
            child_sock.close()
            os.close(read_w)
        wait_deadline = time.monotonic() + 15.0
        if deadline_abs is not None:
            wait_deadline = min(wait_deadline, deadline_abs)
        ready = False
        while time.monotonic() < wait_deadline:
            try:
                chunk = os.read(read_r, 1)
                if chunk == b"R":
                    ready = True
                    break
                if chunk == b"":
                    break  # EOF before readiness: peer closed the pipe
            except BlockingIOError:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.01)
        os.close(read_r)
        if not ready:
            self._reap()
            if deadline_abs is not None and time.monotonic() >= deadline_abs:
                raise PeerCallError("timeout", "peer start exceeded the job deadline")
            raise HostError("BACKEND_ERROR", f"peer process failed to start (slot {self.slot})")
        self.sock = parent_sock
        self.reader = FrameReader.from_socket(parent_sock)
        self.dead = False
        print(f"host_abi peer slot={self.slot} pid={self.proc.pid} ready",
              file=sys.stderr, flush=True)

    def _reap(self, deadline_abs: float = None) -> None:
        def budget(default: float) -> float:
            if deadline_abs is None:
                return default
            return max(0.01, min(default, deadline_abs - time.monotonic()))

        if self.proc is not None:
            try:
                if self.proc.poll() is None:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=budget(0.6))
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(timeout=budget(1.0))
                else:
                    self.proc.wait(timeout=budget(1.0))
            except Exception:
                pass
            self.proc = None
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        self.reader = None
        self.dead = True

    def close(self, deadline_abs: float = None) -> None:
        if self.sock is not None:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._reap(deadline_abs=deadline_abs)

    def respawn(self) -> None:
        self.close()
        try:
            self.start()
        except HostError:
            pass

    def call(self, op: str, key: str, amount: int, request_sha256: str,
             deadline_abs: float) -> dict:
        if self.dead or self.sock is None:
            raise PeerCallError("eof", "peer session is not running")
        self.counter += 1
        req = {"schema": PEER_REQUEST_SCHEMA, "id": f"peer-{self.slot}-{self.counter}",
               "op": op, "key": key, "amount": amount, "request_sha256": request_sha256}
        # Deadline and cancellation are rechecked immediately before
        # every write: an expired job never reaches the peer.
        if self.supervisor.stop.is_set():
            raise PeerCallError("cancelled", "supervisor cancelled before peer write")
        if self.supervisor.monotonic() > deadline_abs:
            raise PeerCallError("timeout", "deadline exceeded before peer write")
        try:
            self.sock.settimeout(min(0.5, max(0.001, deadline_abs - self.supervisor.monotonic())))
            self.sock.sendall(canonical_bytes(req))
        except (socket.timeout, TimeoutError):
            raise PeerCallError("eof", "peer send timed out")
        except OSError as exc:
            raise PeerCallError("eof", f"peer send failed: {exc}")
        while True:
            if self.supervisor.stop.is_set():
                raise PeerCallError("cancelled", "supervisor cancelled")
            remaining = deadline_abs - time.monotonic()
            if remaining <= 0:
                raise PeerCallError("timeout", "peer reply deadline exceeded")
            self.sock.settimeout(min(0.2, remaining))
            try:
                kind, payload = self.reader.next_frame(
                    deadline_abs=deadline_abs, clock=self.supervisor.monotonic,
                    cancelled=lambda: self.supervisor.stop.is_set())
            except FrameCancelled:
                raise PeerCallError("cancelled", "supervisor cancelled during peer read")
            except (FrameDeadlineExceeded, socket.timeout, TimeoutError, BlockingIOError):
                continue
            except OSError as exc:
                raise PeerCallError("eof", f"peer read failed: {exc}")
            if kind == "eof":
                raise PeerCallError("eof", "peer closed the session")
            if kind != "frame":
                raise PeerCallError("invalid", f"peer frame anomaly: {kind}")
            try:
                reply = strict_parse(payload)
            except NdjsonError as exc:
                raise PeerCallError("invalid", f"peer reply unparseable: {exc}")
            return self._validate(req, reply)

    @staticmethod
    def _validate(req: dict, reply: dict) -> dict:
        def bad(msg):
            raise PeerCallError("invalid", msg)

        if set(reply) != {"schema", "id", "status", "key", "amount",
                          "request_sha256", "effect_id"}:
            bad("peer reply keys invalid")
        if reply["schema"] != PEER_REPLY_SCHEMA:
            bad("peer reply schema invalid")
        if type(reply["id"]) is not str or type(reply["key"]) is not str \
                or type(reply["status"]) is not str \
                or type(reply["request_sha256"]) is not str \
                or not is_int(reply["amount"]):
            bad("peer reply field types invalid")
        if reply["id"] != req["id"]:
            bad("peer reply id mismatch")
        if reply["key"] != req["key"] or reply["amount"] != req["amount"] \
                or reply["request_sha256"] != req["request_sha256"]:
            bad("peer reply binding mismatch")
        status = reply["status"]
        if status not in ("APPLIED", "FOUND", "NOT_FOUND", "REJECTED", "UNSUPPORTED"):
            bad("peer reply status invalid")
        effect_id = reply["effect_id"]
        if status in ("APPLIED", "FOUND"):
            if type(effect_id) is not str or not 1 <= len(effect_id) <= 128 \
                    or any(ord(c) < 33 or ord(c) > 126 for c in effect_id):
                bad("peer reply effect_id invalid")
        elif effect_id is not None:
            bad("peer reply effect_id must be null")
        return reply


class ReplayClock:
    """Deterministic logical clock for replay; separate from wall time."""

    def __init__(self, stopped: bool = False):
        self.stopped = stopped
        self._n = 0
        self._lock = threading.Lock()

    def next_tick(self) -> int:
        if self.stopped:
            return 0
        with self._lock:
            self._n += 1
            return self._n


class _ReplyWriter(threading.Thread):
    """Single-writer NDJSON delivery to stdout.

    Producers enqueue replies without blocking on a stalled consumer;
    this thread streams them with non-blocking writes. On cancellation
    it abandons queued frames after a short grace, so cleanup never
    depends on the client draining stdout. Framing (one canonical
    line per reply) is preserved in normal operation.
    """

    def __init__(self, supervisor):
        super().__init__(name="host-reply-writer", daemon=True)
        self.supervisor = supervisor
        self.queue = queue.Queue(maxsize=64)

    def offer(self, obj) -> None:
        sup = self.supervisor
        while True:
            try:
                self.queue.put_nowait(obj)
                return
            except queue.Full:
                if sup.stop.is_set():
                    return  # abandon: cleanup outranks delivery
                try:
                    self.queue.put(obj, timeout=0.05)
                    return
                except queue.Full:
                    continue

    def run(self):
        sup = self.supervisor
        try:
            os.set_blocking(1, False)
        except OSError:
            pass
        pending = None
        stop_since = None
        while True:
            if sup.stop.is_set():
                if stop_since is None:
                    stop_since = sup.monotonic()
                elapsed = sup.monotonic() - stop_since
                if elapsed > 1.0:
                    return
                if elapsed > 0.4 and pending is None and self.queue.empty():
                    return
            if pending is None:
                try:
                    item = self.queue.get(timeout=0.05)
                except queue.Empty:
                    continue
                try:
                    pending = memoryview(canonical_bytes(item))
                except (NdjsonError, TypeError, ValueError):
                    continue
            try:
                _r, writable, _x = select.select([], [1], [], 0.05)
            except (OSError, ValueError):
                return
            if not writable:
                continue
            try:
                sent = os.write(1, pending)
            except BlockingIOError:
                continue
            except BrokenPipeError:
                sup.stop.set()
                return
            except OSError:
                return
            pending = pending[sent:]
            if len(pending) == 0:
                pending = None


# ---------------------------------------------------------------- supervisor

class Supervisor:
    def __init__(self, *, workspace_dir, identity, host_policy, host_policy_sha,
                 rules, ledger_path, peer_path, monotonic=None, replay_clock=None,
                 workspace_policy_path=None):
        self.workspace_dir = Path(workspace_dir)
        self.identity = identity
        self.host_policy = host_policy
        self.host_policy_sha = host_policy_sha
        self.workspace_policy_path = workspace_policy_path
        self.http_pilot = host_policy["peer_mode"] in ("http", "http_opaque")
        self.rules = rules
        self.ledger_path = ledger_path
        self.peer_path = peer_path
        self.monotonic = monotonic or time.monotonic
        self.replay_clock = replay_clock or ReplayClock(
            stopped=bool(os.environ.get("AXIOM_HOST_REPLAY_STOPPED")))
        self.instance = uuid.uuid4().hex
        self.stop = threading.Event()
        self._admission_closed = threading.Event()
        self._writer = None
        self.queue = queue.Queue(maxsize=QUEUE_WAITING)
        self.reply_lock = threading.Lock()
        self.sessions = [PeerSession(self, i) for i in range(host_policy["workers"])]
        self.workers = []
        self._driving = set()
        self._driving_lock = threading.Lock()
        self._heartbeat_thread = None
        self._barrier_dir = (os.environ.get("AXIOM_HOST_BARRIER_DIR")
                             or os.environ.get("AXIOM_HOST_PEER_BARRIER_DIR"))

    # ---- lifecycle -----------------------------------------------------
    def start(self) -> None:
        conn = self._connect(5000)
        try:
            if self.http_pilot:
                from .dogfood_proxy import init_admissions
                init_admissions(conn)
            conn.execute(
                "INSERT INTO supervisors(instance, heartbeat_ms) VALUES(?, ?) "
                "ON CONFLICT(instance) DO UPDATE SET heartbeat_ms=excluded.heartbeat_ms",
                (self.instance, self._wall_ms()))
        finally:
            conn.close()
        for session in self.sessions:
            session.start()
        self._writer = _ReplyWriter(self)
        self._writer.start()
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop, name="host-heartbeat", daemon=True)
        self._heartbeat_thread.start()
        for i in range(self.host_policy["workers"]):
            t = threading.Thread(target=self._worker_loop, args=(self.sessions[i],),
                                 name=f"host-worker-{i}", daemon=True)
            t.start()
            self.workers.append(t)

    def shutdown(self) -> None:
        """One global budget for the whole cleanup: on cancellation all
        joins share the 3 s window (peer reaping included) and never
        depend on the client draining stdout; on EOF, admitted work
        drains first within its own deadlines."""
        started = self.monotonic()
        eof_drain = self._admission_closed.is_set() and not self.stop.is_set()
        reap_deadline = started + (6.5 if eof_drain else CANCEL_MS / 1000.0)
        if eof_drain:
            for t in self.workers:
                t.join(timeout=max(0.0, started + 6.0 - self.monotonic()))
        else:
            self.stop.set()
            for session in self.sessions:
                if session.sock is not None:
                    try:
                        session.sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
            join_deadline = started + 1.8
            for t in self.workers:
                t.join(timeout=max(0.0, join_deadline - self.monotonic()))
            # Anything still queued gets a best-effort cancel reply.
            while True:
                try:
                    job = self.queue.get_nowait()
                except queue.Empty:
                    break
                self._write_reply(self._reply(job, "ERROR", None, "CANCELLED",
                                              "supervisor cancelled before admission"))
        self.stop.set()
        for session in self.sessions:
            session.close(deadline_abs=reap_deadline)
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=0.3)
        if self._writer is not None:
            self._writer.join(timeout=max(0.0, reap_deadline - self.monotonic()))

    def _heartbeat_loop(self) -> None:
        while not self.stop.is_set():
            try:
                conn = self._connect(1000)
                try:
                    conn.execute("UPDATE supervisors SET heartbeat_ms=? WHERE instance=?",
                                 (self._wall_ms(), self.instance))
                finally:
                    conn.close()
            except sqlite3.Error:
                pass
            self.stop.wait(0.25)

    @staticmethod
    def _wall_ms() -> int:
        return int(time.time() * 1000)

    def _connect(self, busy_ms: int):
        return _connect(self.ledger_path, busy_ms)

    def _remaining_ms(self, deadline_abs: float) -> int:
        return max(1, int((deadline_abs - self.monotonic()) * 1000))

    def _begin_immediate(self, conn, deadline_abs: float, record_outcome: bool = False) -> None:
        """BEGIN IMMEDIATE bounded by the job's absolute deadline.

        The busy wait is re-bounded from the remaining budget before
        every durable transition (connect-time arithmetic would let a
        late confirmation wait a full fresh budget). Effect-committing
        transitions additionally recheck the deadline after acquiring
        the write lock, before writing. Outcome-recording transitions
        (marking UNCERTAIN after a failed attempt) may still record
        when the lock is immediately available; they never wait past
        the remaining budget for it.
        """
        remaining_ms = int((deadline_abs - self.monotonic()) * 1000)
        if remaining_ms <= 0 and not record_outcome:
            raise _DeadlineExceeded("deadline exceeded before write transaction")
        conn.execute(f"PRAGMA busy_timeout={max(1, remaining_ms)}")
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if self.monotonic() > deadline_abs:
                raise _DeadlineExceeded("deadline exceeded acquiring write lock") from exc
            raise
        if not record_outcome and self.monotonic() > deadline_abs:
            conn.execute("ROLLBACK")
            raise _DeadlineExceeded("deadline exceeded after acquiring write lock")

    # ---- checkpoints (harness only) ------------------------------------
    def _checkpoint(self, name: str, key: str) -> None:
        env_name = f"AXIOM_HOST_PAUSE_{name.upper()}"
        if not self._barrier_dir or not os.environ.get(env_name):
            return
        ready = Path(self._barrier_dir) / f"{name}-{key}.ready"
        release = Path(self._barrier_dir) / f"{name}-{key}.release"
        try:
            ready.write_text("ready\n", encoding="utf-8")
            (Path(self._barrier_dir) / f"{name}-{key}.{self.instance}.ready").write_text(
                "ready\n", encoding="utf-8")
        except OSError:
            pass
        deadline = self.monotonic() + 120.0
        while self.monotonic() < deadline and not self.stop.is_set():
            if release.exists():
                return
            time.sleep(0.005)

    # ---- reply helpers ---------------------------------------------------
    def _write_reply(self, obj: dict) -> None:
        if self._writer is not None:
            self._writer.offer(obj)
            return
        try:
            with self.reply_lock:
                write_frame(1, obj)
        except (OSError, NdjsonError):
            self.stop.set()

    def _reply(self, job, status, result, code, message, receipt=None) -> dict:
        return {"schema": REPLY_SCHEMA, "id": job["id"] if job else None,
                "status": status, "result": result,
                "error": {"code": code, "message": message} if code else None,
                "receipt": receipt}

    def _receipt(self, job, row, balance, confirmation, session) -> dict:
        return {
            "schema": RECEIPT_SCHEMA,
            "workspace_token": self.identity["token"],
            "workspace_snapshot_sha256": self.identity["snapshot_sha256"],
            "workspace_lock_sha256": self.identity["lock_sha256"],
            "workspace_policy_sha256": self.identity["workspace_policy_sha256"],
            "host_policy_sha256": self.host_policy_sha,
            "rule_sha256": RESERVE_RULE_SHA256,
            "request_sha256": row["fingerprint"],
            "sequence": row["sequence"],
            "state": row["state"],
            "authority": CAPABILITY,
            "origin": "local-stdio",
            "ownership": {
                "supervisor_pid": os.getpid(),
                "instance": self.instance,
                "peer_pid": session.pid if session is not None else None,
                "ledger": ".axiom/host/ledger.sqlite3",
                "peer_db": ".axiom/host/peer.sqlite3",
                "endpoint": "socketpair",
            },
            "bounds": {"workers": self.host_policy["workers"],
                       "queue_waiting": QUEUE_WAITING,
                       "frame_bytes": FRAME_LIMIT_BYTES,
                       "as_bytes": PEER_AS_BYTES,
                       "deadline_ms": DEADLINE_MS,
                       "cancel_ms": CANCEL_MS},
            "wall_elapsed_ms": int((self.monotonic() - job["admitted"]) * 1000),
            "replay_ticks_ms": job["tick"],
            "peer_evidence_sha256": confirmation["evidence_sha256"] if confirmation else None,
        }

    @staticmethod
    def _projection(row, balance) -> dict:
        return {"key": row["key"], "sequence": row["sequence"], "state": row["state"],
                "amount": row["amount"], "limit": balance["limit_amount"],
                "spent": balance["spent"], "reserved": balance["reserved"],
                "effect_id": row["effect_id"]}

    def _read_state(self, conn, key):
        row = conn.execute("SELECT * FROM requests WHERE key=?", (key,)).fetchone()
        balance = conn.execute("SELECT * FROM balance WHERE id=1").fetchone()
        conf = None
        if row is not None:
            conf = conn.execute("SELECT * FROM confirmations WHERE key=?",
                                (key,)).fetchone()
        return row, balance, conf

    def _state_reply(self, job, session, conn, code_override=None) -> dict:
        row, balance, conf = self._read_state(conn, job["key"])
        if row is None:
            return self._reply(job, "ERROR", None, "KEY_NOT_FOUND", "unknown key")
        result = self._projection(row, balance)
        receipt = self._receipt(job, row, balance, conf, session)
        if self.http_pilot:
            binding = conn.execute(
                "SELECT policy_identity, window_epoch FROM f44_admissions WHERE key=?",
                (row["key"],)).fetchone()
            if binding is None:
                raise HostError("STATE_INVALID", "missing dogfood admission")
            receipt["tool_workspace_identity"] = json.loads(binding["policy_identity"])
            receipt["quota_window_epoch"] = binding["window_epoch"]
        state = row["state"]
        if state == "COMPLETED":
            return self._reply(job, "OK", result, None, None, receipt)
        if state == "FAILED_KNOWN":
            return self._reply(job, "DENIED", result, "PEER_REJECTED",
                               "peer explicitly rejected before any effect", receipt)
        code = code_override
        if code is None and row["cause"] in WIRE_CODES:
            code = row["cause"]
        return self._reply(job, "PENDING", result, code,
                           "request is pending recovery" if code else None, receipt)

    # ---- ledger transitions ---------------------------------------------
    def _reserve(self, job, conn):
        """Admit one key with its reserve, intent and configured quota."""
        key, amount, fingerprint = job["key"], job["amount"], job["fingerprint"]
        self._begin_immediate(conn, job["deadline_abs"])
        try:
            row = conn.execute("SELECT * FROM requests WHERE key=?", (key,)).fetchone()
            if row is not None:
                conn.execute("COMMIT")
                return "existing" if row["fingerprint"] == fingerprint else "conflict"
            if self.monotonic() > job["deadline_abs"]:
                # Expired while waiting: no row, sequence or intent is created.
                conn.execute("ROLLBACK")
                return "expired"
            if self.http_pilot:
                from .dogfood_proxy import QUOTA_LIMIT, read_mode, window_epoch
                if read_mode(conn) == "disabled":
                    conn.execute("ROLLBACK")
                    return "disabled"
                window = window_epoch()
                count = conn.execute(
                    "SELECT COUNT(*) FROM f44_admissions WHERE window_epoch=?",
                    (window,)).fetchone()[0]
                if count >= QUOTA_LIMIT:
                    conn.execute("ROLLBACK")
                    return "quota"
            bal = conn.execute("SELECT * FROM balance WHERE id=1").fetchone()
            limit, spent, reserved = bal["limit_amount"], bal["spent"], bal["reserved"]
            if type(limit) is not int or type(spent) is not int or type(reserved) is not int \
                    or not (0 <= spent and 0 <= reserved and spent + reserved <= limit):
                raise HostError("STATE_INVALID", "ledger balance invariant violated")
            if not (0 <= limit <= 1000000 and 0 <= spent <= 1000000 and 0 <= reserved <= 1000000):
                raise HostError("STATE_INVALID", "ledger balance outside capsule PRE domain")
            outcome = eval_reserve(self.rules, limit, spent, reserved, amount)
            if outcome == -1:
                conn.execute("ROLLBACK")
                return "budget"
            seq = bal["next_seq"]
            conn.execute(
                "INSERT INTO requests(key, fingerprint, amount, sequence, state,"
                " effect_id, cause, owner, replay_tick) VALUES(?, ?, ?, ?, 'PREPARED',"
                " NULL, NULL, NULL, ?)", (key, fingerprint, amount, seq, job["tick"]))
            conn.execute(
                "INSERT INTO intents(key, request_sha256, status, effect_id)"
                " VALUES(?, ?, 'OPEN', NULL)", (key, fingerprint))
            conn.execute("UPDATE balance SET reserved=reserved+?, next_seq=? WHERE id=1",
                         (amount, seq + 1))
            if self.http_pilot:
                conn.execute("INSERT INTO f44_admissions(key,window_epoch,policy_identity)"
                             " VALUES(?,?,?)", (key, window, json.dumps(
                                 job["tool_identity"], sort_keys=True, separators=(",", ":"))))
            conn.execute("COMMIT")
            return "new"
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise

    def _transition_issued(self, conn, key, deadline_abs) -> bool:
        self._begin_immediate(conn, deadline_abs)
        try:
            if self.http_pilot:
                from .dogfood_proxy import read_mode
                if read_mode(conn) == "disabled":
                    conn.execute("ROLLBACK")
                    raise HostError("EFFECT_DISABLED", "emission is disabled", status="DENIED")
            cur = conn.execute(
                "UPDATE requests SET state='ISSUED', owner=? WHERE key=? AND state='PREPARED'",
                (self.instance, key))
            if self.http_pilot and cur.rowcount == 1:
                conn.execute("UPDATE f44_admissions SET emit_deadline=? WHERE key=?",
                             (deadline_abs, key))
            conn.execute("COMMIT")
            return cur.rowcount == 1
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise

    def _mark_uncertain(self, conn, key, cause: str, deadline_abs) -> None:
        self._begin_immediate(conn, deadline_abs, record_outcome=True)
        try:
            conn.execute(
                "UPDATE requests SET state='UNCERTAIN', cause=? WHERE key=?"
                " AND state='ISSUED'", (cause, key))
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise

    def _persist_confirmation(self, conn, key, effect_id, peer_status, evidence,
                              deadline_abs) -> None:
        evidence_sha = hashlib.sha256(canonical_bytes(evidence)).hexdigest()
        self._begin_immediate(conn, deadline_abs)
        try:
            conn.execute(
                "INSERT INTO confirmations(key, effect_id, evidence_sha256, peer_status)"
                " VALUES(?, ?, ?, ?) ON CONFLICT(key) DO NOTHING",
                (key, effect_id, evidence_sha, peer_status))
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise

    def _finalize(self, conn, key, deadline_abs) -> None:
        """Consume/release the reservation exactly once, conditionally
        on the persisted state inside the transaction. Terminal states
        (COMPLETED, FAILED_KNOWN) return the persisted projection
        without touching balance, intent, confirmation or sequence;
        a subtraction beyond the reservation refuses transactionally
        with the previous state preserved."""
        self._begin_immediate(conn, deadline_abs)
        try:
            row = conn.execute("SELECT * FROM requests WHERE key=?", (key,)).fetchone()
            conf = conn.execute("SELECT * FROM confirmations WHERE key=?", (key,)).fetchone()
            if row is None or conf is None \
                    or row["state"] in ("COMPLETED", "FAILED_KNOWN"):
                conn.execute("ROLLBACK")
                return
            bal = conn.execute("SELECT * FROM balance WHERE id=1").fetchone()
            amount = row["amount"]
            if conf["peer_status"] == "REJECTED":
                if bal["reserved"] < amount:
                    raise HostError("STATE_INVALID",
                                    "finalize would subtract beyond the reservation")
                cur = conn.execute(
                    "UPDATE requests SET state='FAILED_KNOWN', cause='PEER_REJECTED'"
                    " WHERE key=? AND state NOT IN ('COMPLETED', 'FAILED_KNOWN')", (key,))
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    return
                conn.execute(
                    "UPDATE balance SET reserved=reserved-? WHERE id=1", (amount,))
                conn.execute(
                    "UPDATE intents SET status='RELEASED' WHERE key=?", (key,))
            else:
                if bal["reserved"] < amount or bal["spent"] + amount > bal["limit_amount"]:
                    raise HostError("STATE_INVALID",
                                    "finalize would violate the ledger balance")
                cur = conn.execute(
                    "UPDATE requests SET state='COMPLETED', effect_id=?, cause=NULL"
                    " WHERE key=? AND state NOT IN ('COMPLETED', 'FAILED_KNOWN')",
                    (conf["effect_id"], key))
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    return
                conn.execute(
                    "UPDATE balance SET reserved=reserved-?, spent=spent+? WHERE id=1",
                    (amount, amount))
                conn.execute(
                    "UPDATE intents SET status='FULFILLED', effect_id=? WHERE key=?",
                    (conf["effect_id"], key))
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise

    def _owner_alive(self, conn, owner) -> bool:
        if not owner or owner == self.instance:
            return False
        try:
            row = conn.execute("SELECT heartbeat_ms FROM supervisors WHERE instance=?",
                               (owner,)).fetchone()
        except sqlite3.Error:
            return False
        if row is None:
            return False
        return self._wall_ms() - row["heartbeat_ms"] < OWNER_HEARTBEAT_STALE_MS

    # ---- driving ---------------------------------------------------------
    def _peer_evidence(self, req_key, fingerprint, amount, reply) -> dict:
        delta = eval_reconcile(self.rules, amount, reply["amount"])
        return {"key": req_key, "request_sha256": fingerprint, "amount": amount,
                "effect_id": reply["effect_id"], "status": reply["status"],
                "reconcile_delta": delta}

    def _drive(self, job, session, conn) -> dict:
        key = job["key"]
        while True:
            with self._driving_lock:
                if key not in self._driving:
                    self._driving.add(key)
                    break
            reply = self._wait_for_other_driver(job, conn)
            if reply is not None:
                return reply
        try:
            return self._drive_locked(job, session, conn)
        finally:
            with self._driving_lock:
                self._driving.discard(key)

    def _wait_for_other_driver(self, job, conn):
        key = job["key"]
        while True:
            with self._driving_lock:
                if key not in self._driving:
                    return None  # caller retries acquisition in _drive loop
            row, _bal, conf = self._read_state(conn, key)
            if row is not None and (row["state"] in ("COMPLETED", "FAILED_KNOWN")
                                    or (conf is not None and conf["peer_status"] != "REJECTED")):
                if conf is not None and row["state"] not in ("COMPLETED", "FAILED_KNOWN"):
                    self._finalize(conn, key, job["deadline_abs"])
                return self._state_reply(job, None, conn)
            if self.stop.is_set():
                return self._state_reply(job, None, conn, code_override="CANCELLED")
            if self.monotonic() > job["deadline_abs"]:
                return self._state_reply(job, None, conn, code_override="DEADLINE_EXCEEDED")
            time.sleep(0.02)

    def _drive_locked(self, job, session, conn) -> dict:
        key = job["key"]
        while True:
            row, _bal, conf = self._read_state(conn, key)
            if row is None:
                return self._reply(job, "ERROR", None, "KEY_NOT_FOUND", "unknown key")
            if row["state"] in ("COMPLETED", "FAILED_KNOWN"):
                return self._state_reply(job, session, conn)
            if conf is not None:
                self._finalize(conn, key, job["deadline_abs"])
                return self._state_reply(job, session, conn)
            if self.stop.is_set():
                return self._state_reply(job, session, conn, code_override="CANCELLED")
            if self.monotonic() > job["deadline_abs"]:
                return self._state_reply(job, session, conn, code_override="DEADLINE_EXCEEDED")
            if row["state"] == "PREPARED":
                self._checkpoint("before_issued_transition", key)
                if self.monotonic() > job["deadline_abs"]:
                    return self._state_reply(job, session, conn,
                                             code_override="DEADLINE_EXCEEDED")
                if self.stop.is_set():
                    return self._state_reply(job, session, conn, code_override="CANCELLED")
                if not self._transition_issued(conn, key, job["deadline_abs"]):
                    continue
                self._checkpoint("after_issued_commit", key)
                return self._emit(job, session, conn)
            # ISSUED / UNCERTAIN without a persisted confirmation.
            if self._owner_alive(conn, row["owner"]):
                time.sleep(0.02)
                continue
            if self.host_policy["peer_mode"] in ("opaque", "http_opaque"):
                if row["state"] == "ISSUED":
                    self._mark_uncertain(conn, key, "opaque_confirmation_unavailable", job["deadline_abs"])
                return self._state_reply(job, session, conn)
            return self._lookup(job, session, conn)

    def _ensure_session(self, session, deadline_abs: float) -> None:
        if session.dead:
            session.start(deadline_abs=deadline_abs)

    def _emit(self, job, session, conn) -> dict:
        key = job["key"]
        if self.stop.is_set():
            self._mark_uncertain(conn, key, "CANCELLED", job["deadline_abs"])
            return self._state_reply(job, session, conn, code_override="CANCELLED")
        if self.monotonic() > job["deadline_abs"]:
            # ISSUED was committed but nothing may be written now:
            # conservative pending with zero emission in this window.
            self._mark_uncertain(conn, key, "DEADLINE_EXCEEDED", job["deadline_abs"])
            return self._state_reply(job, session, conn, code_override="DEADLINE_EXCEEDED")
        try:
            self._ensure_session(session, job["deadline_abs"])
            reply = session.call("EMIT", key, job["amount"], job["fingerprint"],
                                 job["deadline_abs"])
        except PeerCallError as exc:
            return self._peer_failure(job, session, conn, exc)
        return self._handle_peer_reply(job, session, conn, reply)

    def _lookup(self, job, session, conn) -> dict:
        key = job["key"]
        if self.monotonic() > job["deadline_abs"]:
            self._mark_uncertain(conn, key, "DEADLINE_EXCEEDED", job["deadline_abs"])
            return self._state_reply(job, session, conn, code_override="DEADLINE_EXCEEDED")
        try:
            self._ensure_session(session, job["deadline_abs"])
            reply = session.call("LOOKUP", key, job["amount"], job["fingerprint"],
                                 job["deadline_abs"])
        except PeerCallError as exc:
            return self._peer_failure(job, session, conn, exc)
        if reply["status"] == "NOT_FOUND":
            self._mark_uncertain(conn, key, "lookup_not_found", job["deadline_abs"])
            return self._state_reply(job, session, conn)
        if reply["status"] == "FOUND":
            return self._handle_peer_reply(job, session, conn, reply)
        self._mark_uncertain(conn, key, "PEER_PROTOCOL_ERROR", job["deadline_abs"])
        return self._state_reply(job, session, conn, code_override="PEER_PROTOCOL_ERROR")

    @staticmethod
    def _discard_session(session) -> None:
        """Invalidate the transport immediately: shutdown the socket
        (the peer observes EOF and exits) and mark the session dead.
        Restart is lazy, at the next job under its own deadline."""
        if session.sock is not None:
            try:
                session.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        session.dead = True
        if session.proc is not None:
            session.proc.poll()  # reap immediately if already exited

    def _peer_failure(self, job, session, conn, exc: PeerCallError) -> dict:
        if exc.kind in ("timeout", "eof", "invalid"):
            # Discard first, before any ledger write: a late frame must
            # never be readable as the next call's reply, even when
            # recording UNCERTAIN cannot acquire the ledger in time.
            self._discard_session(session)
        if exc.kind == "cancelled":
            self._mark_uncertain(conn, job["key"], "CANCELLED", job["deadline_abs"])
            return self._state_reply(job, session, conn, code_override="CANCELLED")
        if exc.kind == "timeout":
            self._mark_uncertain(conn, job["key"], "DEADLINE_EXCEEDED", job["deadline_abs"])
            return self._state_reply(job, session, conn, code_override="DEADLINE_EXCEEDED")
        self._mark_uncertain(conn, job["key"], "PEER_PROTOCOL_ERROR", job["deadline_abs"])
        return self._state_reply(job, session, conn, code_override="PEER_PROTOCOL_ERROR")

    def _handle_peer_reply(self, job, session, conn, reply) -> dict:
        key = job["key"]
        status = reply["status"]
        if status in ("APPLIED", "FOUND"):
            try:
                evidence = self._peer_evidence(key, job["fingerprint"], job["amount"], reply)
            except HostError:
                self._mark_uncertain(conn, key, "PEER_PROTOCOL_ERROR", job["deadline_abs"])
                return self._state_reply(job, session, conn, code_override="PEER_PROTOCOL_ERROR")
            if evidence["reconcile_delta"] != 0:
                self._mark_uncertain(conn, key, "PEER_PROTOCOL_ERROR", job["deadline_abs"])
                return self._state_reply(job, session, conn, code_override="PEER_PROTOCOL_ERROR")
            self._persist_confirmation(conn, key, reply["effect_id"], status, evidence,
                                   job["deadline_abs"])
            self._checkpoint("after_confirm_persist", key)
            self._finalize(conn, key, job["deadline_abs"])
            return self._state_reply(job, session, conn)
        if status == "REJECTED":
            evidence = {"key": key, "request_sha256": job["fingerprint"],
                        "amount": job["amount"], "effect_id": None,
                        "status": "REJECTED", "reconcile_delta": None}
            self._persist_confirmation(conn, key, None, "REJECTED", evidence, job["deadline_abs"])
            self._checkpoint("after_confirm_persist", key)
            self._finalize(conn, key, job["deadline_abs"])
            return self._state_reply(job, session, conn)
        # UNSUPPORTED or anything else after emission is unconfirmed.
        self._mark_uncertain(conn, key, "PEER_PROTOCOL_ERROR" if status != "UNSUPPORTED"
                             else "opaque_confirmation_unavailable", job["deadline_abs"])
        code = None if status == "UNSUPPORTED" else "PEER_PROTOCOL_ERROR"
        return self._state_reply(job, session, conn, code_override=code)

    def _process(self, job, session) -> dict:
        conn = self._connect(self._remaining_ms(job["deadline_abs"]))
        try:
            if job["op"] in ("resume", "status"):
                if not self._process_resume_status_amount(job, conn):
                    return self._reply(job, "ERROR", None, "KEY_NOT_FOUND",
                                       "unknown key")
            if job["op"] == "status":
                return self._state_reply(job, session, conn)
            if self.http_pilot and job["op"] == "submit":
                from .dogfood_proxy import ProxyRefusal, authorize_tool
                try:
                    policy_workspace = Path(os.environ["AXIOM_F44_TOOL_WORKSPACE"])
                    job["tool_identity"] = authorize_tool(
                        policy_workspace, Path(self.workspace_policy_path), job["amount"])
                except ProxyRefusal as exc:
                    return self._reply(job, "DENIED", None, exc.code,
                                       "tool policy refused or unavailable")
            outcome = self._reserve(job, conn)
            if outcome == "quota":
                return self._reply(job, "DENIED", None, "QUOTA_EXCEEDED",
                                   "UTC quota window is full")
            if outcome == "disabled":
                return self._reply(job, "DENIED", None, "EFFECT_DISABLED",
                                   "emission is disabled")
            if outcome == "conflict":
                return self._reply(job, "DENIED", None, "KEY_CONFLICT",
                                   "key already bound to a different payload")
            if outcome == "budget":
                return self._reply(job, "DENIED", None, "BUDGET_EXCEEDED",
                                   "reserve capsule refused the request")
            if outcome == "expired":
                return self._reply(job, "PENDING", None, "DEADLINE_EXCEEDED",
                                   "deadline expired before admission to the ledger")
            if outcome == "existing" and job["op"] == "submit":
                # Duplicated submit is read-only: only resume drives a
                # pre-existing intent (no transition, lookup or emission).
                return self._state_reply(job, session, conn)
            if outcome == "new":
                self._checkpoint("after_prepared_commit", job["key"])
            return self._drive(job, session, conn)
        except _DeadlineExceeded:
            # No new write may be requested past the deadline. The
            # persisted state (possibly still ISSUED with the lock
            # denying the UNCERTAIN recording) stays recoverable.
            try:
                row = conn.execute("SELECT key FROM requests WHERE key=?",
                                   (job["key"],)).fetchone()
            except sqlite3.Error:
                row = None
            if row is None:
                return self._reply(job, "PENDING", None, "DEADLINE_EXCEEDED",
                                   "deadline exceeded before durable admission")
            return self._state_reply(job, session, conn, code_override="DEADLINE_EXCEEDED")
        except HostError as exc:
            return self._reply(job, exc.status, None, exc.code, exc.message)
        except sqlite3.Error as exc:
            if self.monotonic() > job["deadline_abs"]:
                try:
                    return self._state_reply(job, session, conn,
                                             code_override="DEADLINE_EXCEEDED")
                except sqlite3.Error:
                    pass
                return self._reply(job, "PENDING", None, "DEADLINE_EXCEEDED",
                                   "deadline exceeded during ledger access")
            return self._reply(job, "ERROR", None, "BACKEND_ERROR",
                               f"ledger failure: {exc}")
        finally:
            conn.close()

    def _worker_loop(self, session: PeerSession) -> None:
        while True:
            try:
                job = self.queue.get(timeout=0.05)
            except queue.Empty:
                if self.stop.is_set() or self._admission_closed.is_set():
                    return
                continue
            if self.stop.is_set():
                self._write_reply(self._reply(job, "ERROR", None, "CANCELLED",
                                              "supervisor cancelled before admission"))
                continue
            try:
                reply = self._process(job, session)
            except Exception as exc:  # a worker never dies without answering
                print(f"host_abi worker failure: {exc!r}", file=sys.stderr, flush=True)
                reply = self._reply(job, "ERROR", None, "BACKEND_ERROR",
                                    f"internal failure: {exc}")
            self._write_reply(reply)

    # ---- admission ---------------------------------------------------------
    def _admit_frame(self, kind: str, payload) -> None:
        if kind == "too_large":
            self._write_reply(self._reply(None, "ERROR", None, "FRAME_TOO_LARGE",
                                          "frame exceeds 16384 bytes"))
            return
        if kind == "incomplete":
            self._write_reply(self._reply(None, "ERROR", None, "BAD_REQUEST",
                                          "incomplete frame"))
            return
        try:
            obj = strict_parse(payload)
        except NdjsonError as exc:
            self._write_reply(self._reply(None, "ERROR", None, "BAD_REQUEST", str(exc)))
            return
        raw_id = obj.get("id")
        job = {"id": raw_id if valid_id_or_key(raw_id) else None, "op": None,
               "key": None, "amount": None, "fingerprint": None,
               "admitted": self.monotonic(), "deadline_abs": 0.0, "tick": 0}
        problem = self._validate_envelope(obj, job)
        if problem is not None:
            self._write_reply(self._reply(job, "ERROR", None, "BAD_REQUEST", problem))
            return
        job["admitted"] = self.monotonic()
        job["deadline_abs"] = job["admitted"] + DEADLINE_MS / 1000.0
        job["tick"] = self.replay_clock.next_tick()
        if job["op"] == "submit":
            job["fingerprint"] = request_fingerprint(job["key"], job["amount"])
        else:
            # status/resume identify the request by fingerprint of the
            # stored row at drive time; the amount is read from the ledger.
            job["fingerprint"] = None
        try:
            self.queue.put_nowait(job)
        except queue.Full:
            self._write_reply(self._reply(job, "DENIED", None, "QUEUE_FULL",
                                          "waiting queue is full"))

    def _validate_envelope(self, obj, job) -> str:
        if obj.get("schema") != REQUEST_SCHEMA:
            return "request schema invalid"
        op = obj.get("op")
        if op not in ("submit", "resume", "status"):
            return "request op invalid"
        expected = ({"schema", "id", "op", "key", "amount"} if op == "submit"
                    else {"schema", "id", "op", "key"})
        if set(obj) != expected:
            return "request keys invalid"
        if not valid_id_or_key(obj["id"]):
            job["id"] = None
            return "request id invalid"
        if not valid_id_or_key(obj["key"]):
            return "request key invalid"
        job["op"] = op
        job["key"] = obj["key"]
        if op == "submit":
            limit = 10 if self.http_pilot else 1000000
            if not is_int(obj["amount"]) or not 1 <= obj["amount"] <= limit:
                return "request amount invalid"
            job["amount"] = obj["amount"]
        return None

    # resume/status need the stored amount+fingerprint before driving
    def _process_resume_status_amount(self, job, conn):
        row = conn.execute("SELECT amount, fingerprint FROM requests WHERE key=?",
                           (job["key"],)).fetchone()
        if row is None:
            return False
        job["amount"] = row["amount"]
        job["fingerprint"] = row["fingerprint"]
        return True

    # ---- serve loop ---------------------------------------------------------
    def serve_stdio(self) -> int:
        wake_r, wake_w = os.pipe()
        os.set_blocking(wake_r, False)
        os.set_blocking(wake_w, False)

        def _on_signal(_signum, _frame):
            self.stop.set()
            try:
                os.write(wake_w, b"x")
            except OSError:
                pass

        signal.signal(signal.SIGINT, _on_signal)
        signal.signal(signal.SIGTERM, _on_signal)
        if stat.S_ISREG(os.fstat(0).st_mode):
            # Regular-file stdin (redirected NDJSON): epoll cannot watch
            # regular files, so read frames in order until EOF, then let
            # shutdown drain admitted work within its deadlines.
            os.set_blocking(0, True)
            reader = FrameReader.from_fd(0)
            while not self.stop.is_set():
                kind, payload = reader.next_frame()
                if kind == "eof":
                    break
                self._admit_frame(kind, payload)
            self._admission_closed.set()
            return 0
        os.set_blocking(0, False)
        reader = FrameReader.from_fd(0)
        sel = selectors.DefaultSelector()
        sel.register(0, selectors.EVENT_READ, "stdin")
        sel.register(wake_r, selectors.EVENT_READ, "wake")
        while not self.stop.is_set() and not self._admission_closed.is_set():
            try:
                events = sel.select(timeout=0.25)
            except OSError:
                continue
            for key_obj, _mask in events:
                if key_obj.data == "wake":
                    try:
                        os.read(wake_r, 4096)
                    except OSError:
                        pass
                    self.stop.set()
                    break
                while True:
                    kind, payload = reader.next_frame_nb()
                    if kind == "need_more":
                        break
                    if kind == "eof":
                        self._admission_closed.set()
                        break
                    self._admit_frame(kind, payload)
                    if self.stop.is_set():
                        break
        sel.close()
        return 0


# ---------------------------------------------------------------- migrate

def _read_v0(conn) -> dict:
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if not {"ledger_v0", "requests_v0"}.issubset(tables):
        raise HostError("STATE_INVALID", "legacy tables missing")
    balances = conn.execute(
        "SELECT limit_amount, spent_amount, reserved_amount FROM ledger_v0").fetchall()
    if len(balances) != 1:
        raise HostError("STATE_INVALID", "legacy balance must have exactly one row")
    limit, spent, reserved = balances[0]
    if type(limit) is not int or type(spent) is not int or type(reserved) is not int:
        raise HostError("STATE_INVALID", "legacy balance types invalid")
    rows = conn.execute(
        "SELECT seq, key, amount, state FROM requests_v0 ORDER BY seq").fetchall()
    requests = []
    seen_keys = set()
    for seq, key, amount, state in rows:
        if type(seq) is not int or seq <= 0:
            raise HostError("STATE_INVALID", "legacy sequence invalid")
        if not valid_id_or_key(key) or key in seen_keys:
            raise HostError("STATE_INVALID", "legacy key invalid or duplicated")
        seen_keys.add(key)
        if not is_int(amount) or not 1 <= amount <= 1000000:
            raise HostError("STATE_INVALID", "legacy amount invalid")
        if state not in KNOWN_STATES:
            raise HostError("STATE_INVALID", f"unknown legacy state: {state}")
        requests.append({"seq": seq, "key": key, "amount": amount, "state": state})
    spent_expected = sum(r["amount"] for r in requests if r["state"] == "COMPLETED")
    reserved_expected = sum(r["amount"] for r in requests
                            if r["state"] in ("PREPARED", "ISSUED", "UNCERTAIN"))
    if spent != spent_expected or reserved != reserved_expected:
        raise HostError("STATE_INVALID", "legacy totals do not reconstruct from rows")
    if not (0 <= spent and 0 <= reserved and spent + reserved <= limit):
        raise HostError("STATE_INVALID", "legacy balance invariant violated")
    return {"limit": limit, "spent": spent, "reserved": reserved, "requests": requests}


def _migrate_v0(conn, identity, host_policy_sha, host_policy, barrier_dir) -> dict:
    v0 = _read_v0(conn)
    if v0["limit"] != host_policy["budget_limit"]:
        raise HostError("STATE_INVALID", "legacy limit diverges from host policy budget_limit")
    conn.execute("BEGIN IMMEDIATE")
    try:
        v0 = _read_v0(conn)
        _create_v1_tables(conn)
        conn.execute("INSERT INTO identity VALUES(1, ?, ?, ?, ?, ?, ?, ?, ?)",
                     _identity_values(identity, host_policy_sha, host_policy))
        next_seq = max((r["seq"] for r in v0["requests"]), default=0) + 1
        conn.execute("INSERT INTO balance VALUES(1, ?, ?, ?, ?)",
                     (v0["limit"], v0["spent"], v0["reserved"], next_seq))
        for r in v0["requests"]:
            fingerprint = request_fingerprint(r["key"], r["amount"])
            conn.execute(
                "INSERT INTO requests(key, fingerprint, amount, sequence, state,"
                " effect_id, cause, owner, replay_tick) VALUES(?, ?, ?, ?, ?,"
                " NULL, NULL, NULL, 0)",
                (r["key"], fingerprint, r["amount"], r["seq"], r["state"]))
            intent_status = ("FULFILLED" if r["state"] == "COMPLETED"
                             else "RELEASED" if r["state"] == "FAILED_KNOWN" else "OPEN")
            conn.execute(
                "INSERT INTO intents(key, request_sha256, status, effect_id)"
                " VALUES(?, ?, ?, NULL)", (r["key"], fingerprint, intent_status))
        conn.execute("DROP TABLE ledger_v0")
        conn.execute("DROP TABLE requests_v0")
        conn.execute(f"PRAGMA user_version={LEDGER_USER_VERSION}")
        if barrier_dir and os.environ.get("AXIOM_HOST_PAUSE_BEFORE_MIGRATE_COMMIT"):
            ready = Path(barrier_dir) / "before_migrate_commit.ready"
            release = Path(barrier_dir) / "before_migrate_commit.release"
            try:
                ready.write_text("ready\n", encoding="utf-8")
            except OSError:
                pass
            deadline = time.monotonic() + 120.0
            while time.monotonic() < deadline and not release.exists():
                time.sleep(0.005)
        conn.execute("COMMIT")
    except BaseException:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    return {"version": LEDGER_USER_VERSION, "migrated_from": 0,
            "limit": v0["limit"], "spent": v0["spent"], "reserved": v0["reserved"],
            "next_sequence": next_seq, "requests": len(v0["requests"])}


def migrate_main(workspace_dir, workspace_policy_path, host_policy_path) -> int:
    def emit(status, result, code, message):
        reply = {"schema": REPLY_SCHEMA, "id": None, "status": status,
                 "result": result,
                 "error": {"code": code, "message": message} if code else None,
                 "receipt": None}
        write_frame(1, reply)
        return 0 if status == "OK" else 1

    try:
        host_policy, host_policy_sha = parse_host_policy(host_policy_path)
        if CAPABILITY not in host_policy["capabilities"]:
            raise HostError("CAPABILITY_DENIED", "host policy lacks reserve.local.v1",
                            status="DENIED")
        identity = load_workspace_identity(workspace_dir, workspace_policy_path)
        _check_host_paths(Path(workspace_dir))
        _host_dir, ledger_path, _peer_path = ledger_paths(workspace_dir)
        version = _probe_user_version(ledger_path)
        if version is not None and version not in (0, LEDGER_USER_VERSION):
            raise HostError("STATE_INVALID", f"unsupported ledger version: {version}")
        if version == LEDGER_USER_VERSION:
            conn = _connect(ledger_path, 5000)
            try:
                stored = _read_identity(conn)
                if stored is None or not _identity_matches(stored, identity, host_policy_sha):
                    raise HostError("WORKSPACE_MISMATCH",
                                    "ledger identity diverges from workspace")
                bal = conn.execute("SELECT * FROM balance WHERE id=1").fetchone()
                result = {"version": LEDGER_USER_VERSION, "migrated_from": None,
                          "limit": bal["limit_amount"], "spent": bal["spent"],
                          "reserved": bal["reserved"],
                          "next_sequence": bal["next_seq"], "requests": None}
            finally:
                conn.close()
            return emit("OK", result, None, None)
        if version is None:
            init_ledger(workspace_dir, identity, host_policy_sha, host_policy)
            result = {"version": LEDGER_USER_VERSION, "migrated_from": None,
                      "limit": host_policy["budget_limit"], "spent": 0, "reserved": 0,
                      "next_sequence": 1, "requests": 0}
            return emit("OK", result, None, None)
        conn = _connect(ledger_path, 5000)
        try:
            result = _migrate_v0(conn, identity, host_policy_sha, host_policy,
                                 os.environ.get("AXIOM_HOST_BARRIER_DIR"))
        finally:
            conn.close()
        return emit("OK", result, None, None)
    except HostError as exc:
        return emit(exc.status, None, exc.code, exc.message)
    except (sqlite3.Error, OSError) as exc:
        return emit("ERROR", None, "BACKEND_ERROR", f"migration backend failure: {exc}")


# ---------------------------------------------------------------- serve entry

def serve_main(workspace_dir, workspace_policy_path, host_policy_path) -> int:
    def emit(status, code, message):
        reply = {"schema": REPLY_SCHEMA, "id": None, "status": status,
                 "result": None,
                 "error": {"code": code, "message": message} if code else None,
                 "receipt": None}
        write_frame(1, reply)
        return 1

    try:
        host_policy, host_policy_sha = parse_host_policy(host_policy_path)
        if CAPABILITY not in host_policy["capabilities"]:
            return emit("DENIED", "CAPABILITY_DENIED",
                        "host policy lacks reserve.local.v1")
        identity = load_workspace_identity(workspace_dir, workspace_policy_path)
        rules = load_rules(workspace_dir)
        ledger_path = init_ledger(workspace_dir, identity, host_policy_sha, host_policy)
        _host_dir, _ledger_path, peer_path = ledger_paths(workspace_dir)
    except HostError as exc:
        return emit(exc.status, exc.code, exc.message)
    except (sqlite3.Error, OSError) as exc:
        return emit("ERROR", "BACKEND_ERROR", f"startup backend failure: {exc}")

    supervisor = Supervisor(workspace_dir=workspace_dir, identity=identity,
                            host_policy=host_policy, host_policy_sha=host_policy_sha,
                            rules=rules, ledger_path=ledger_path, peer_path=peer_path,
                            workspace_policy_path=workspace_policy_path)
    try:
        supervisor.start()
    except HostError as exc:
        supervisor.shutdown()
        return emit(exc.status, exc.code, exc.message)
    except (sqlite3.Error, OSError) as exc:
        supervisor.shutdown()
        return emit("ERROR", "BACKEND_ERROR", f"startup backend failure: {exc}")
    print(f"host_abi serve ready instance={supervisor.instance} "
          f"workers={host_policy['workers']} peer_mode={host_policy['peer_mode']}",
          file=sys.stderr, flush=True)
    rc = 1
    try:
        rc = supervisor.serve_stdio()
    except Exception as exc:
        print(f"host_abi serve failure: {exc!r}", file=sys.stderr, flush=True)
        rc = 1
    finally:
        supervisor.shutdown()
    return rc
