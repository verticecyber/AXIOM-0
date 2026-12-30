"""Phase 43: private verification supervisor (AX-VERIFY-SERVICE).

Linux x86_64, one supervisor per state directory, Unix socket, fixed
FIFO admission with per-principal/per-project quotas, one disposable
worker process per admitted task, Ed25519 admission/terminal
receipts, SQLite (WAL + FULL sync) minimal metadata with a 24 h
retention window, and zero persisted payloads/proofs/credentials.
Source text lives only in supervisor memory while queued/in flight;
the full F39 result lives only in memory for 120 s after completion.
"""
from __future__ import annotations

import errno
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import selectors
import signal
import socket
import stat
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import verify_service_receipt as receipt_mod
from .oracle_contracts import LIMITS as F39_LIMITS

REQUEST_SCHEMA = "axiom.verify-service.request.v1"
RESPONSE_SCHEMA = "axiom.verify-service.response.v1"
CONFIG_SCHEMA = "axiom.verify-service.config.v1"
SECRETS_SCHEMA = "axiom.verify-service.secrets.v1"
WORKER_SCHEMA = "axiom.verify-service.worker.v1"
WORKER_RESULT_SCHEMA = "axiom.verify-service.worker-result.v1"

MAX_REQUEST_BYTES = 131_072
MAX_SOURCE_BYTES = 65_536
MAX_RESULT_BYTES = 524_288
MAX_RESPONSE_BYTES = 1_048_576
WORKER_OUTPUT_CAP = MAX_RESULT_BYTES + 32 * 1024
WORKER_WALL_CAP_S = 10.0
MAX_CONNECTIONS = 8
READ_DEADLINE_S = 2.0
WRITE_DEADLINE_S = 2.0
GLOBAL_DEADLINE_S = 12.0
MAX_ACTIVE = 2
MAX_QUEUED = 4
PAIR_ACTIVE = 1
PAIR_QUEUED = 2
PRINCIPAL_WINDOW_LIMIT = 8
PROJECT_WINDOW_LIMIT = 5
WINDOW_SECONDS = 60
RESULT_MEMORY_TTL_S = 120.0
RETENTION_HOURS = 24
SHUTDOWN_BUDGET_S = 3.0

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TASK_RE = re.compile(r"^[0-9a-f]{32}$")

_SERVICE_LIMITS = {
    "request_bytes": MAX_REQUEST_BYTES, "source_bytes": MAX_SOURCE_BYTES,
    "result_bytes": MAX_RESULT_BYTES, "response_bytes": MAX_RESPONSE_BYTES,
    "connections": MAX_CONNECTIONS, "global_deadline_s": GLOBAL_DEADLINE_S,
    "active_workers": MAX_ACTIVE, "queued_tasks": MAX_QUEUED,
    "pair_active": PAIR_ACTIVE, "pair_queued": PAIR_QUEUED,
    "principal_window_limit": PRINCIPAL_WINDOW_LIMIT,
    "project_window_limit": PROJECT_WINDOW_LIMIT,
    "window_seconds": WINDOW_SECONDS,
}


class ServiceError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Refusal(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class StorageError(RuntimeError):
    """Durable write could not complete within its bounded deadline."""


def config_digest(key_id: str, public_key_fingerprint: str,
                  principals: List[PrincipalEntry]) -> str:
    """Canonical digest of the *effective* configuration.

    Binds the logical key id, the signing public-key fingerprint
    (secret-free), the F39 oracle configuration and encoding
    revision, the service limits, retention/result windows and the
    non-secret principal->projects binding. Lists are sorted so an
    equivalent reordering keeps the digest stable; changing the
    key pair under the same key_id changes it.
    """
    from . import __version__ as _cli_version
    from .oracle_contracts import ENCODING_REVISION, SCHEMA as ORACLE_SCHEMA
    from .oracle_contracts import SOLVER_CONFIG

    payload = {
        "schema": CONFIG_SCHEMA,
        "receipt_schema": receipt_mod.RECEIPT_SCHEMA,
        "cli_version": _cli_version,
        "key_id": key_id,
        "public_key_fingerprint": public_key_fingerprint,
        "oracle": {
            "schema": ORACLE_SCHEMA,
            "encoding_revision": ENCODING_REVISION,
            "solver": dict(SOLVER_CONFIG),
            "f39_limits": {
                "source_bytes": F39_LIMITS["source_bytes"],
                "envelope_bytes": F39_LIMITS["envelope_bytes"],
                "result_bytes": F39_LIMITS["result_bytes"],
                "wall_timeout_s": F39_LIMITS["wall_timeout_s"],
                "cpu_seconds": F39_LIMITS["cpu_seconds"],
                "address_space_bytes": F39_LIMITS["address_space_bytes"],
            },
            "worker_wall_cap_s": WORKER_WALL_CAP_S,
        },
        "limits": _SERVICE_LIMITS,
        "retention_hours": RETENTION_HOURS,
        "result_memory_ttl_s": RESULT_MEMORY_TTL_S,
        "principals": [
            {"principal_id": e.principal_id, "projects": sorted(e.projects)}
            for e in sorted(principals, key=lambda e: e.principal_id)
        ],
    }
    return hashlib.sha256(receipt_mod.canonical_bytes(payload)).hexdigest()


def _strict_json_loads(raw: bytes):
    def no_dups(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError("duplicate_key")
            obj[k] = v
        return obj

    def no_const(_name):
        raise ValueError("non_json_constant")

    return json.loads(raw.decode("utf-8"), object_pairs_hook=no_dups,
                      parse_constant=no_const)


def _check_no_surrogates(value: Any) -> None:
    if isinstance(value, str):
        value.encode("utf-8")  # raises on lone surrogates
    elif isinstance(value, list):
        for item in value:
            _check_no_surrogates(item)
    elif isinstance(value, dict):
        for k, v in value.items():
            _check_no_surrogates(k)
            _check_no_surrogates(v)


def _require_mode_0600(path: Path, error: str) -> None:
    mode = path.stat().st_mode & 0o777
    if mode != 0o600:
        raise ServiceError(error)


@dataclass
class PrincipalEntry:
    principal_id: str
    credential: str
    projects: Tuple[str, ...]


@dataclass
class SupervisorConfig:
    key_id: str
    config_sha256: str
    private_key: Any
    principals: List[PrincipalEntry]
    config_path: Path

    def authenticate(self, credential: Any, project_id: str) -> Optional[PrincipalEntry]:
        if not isinstance(credential, str):
            return None
        found = None
        for entry in self.principals:
            if hmac.compare_digest(credential.encode("utf-8"),
                                   entry.credential.encode("utf-8")):
                found = entry
        if found is None or project_id not in found.projects:
            return None
        return found


def load_config(config_path) -> SupervisorConfig:
    path = Path(config_path)
    try:
        cfg = _strict_json_loads(path.read_bytes())
    except Exception:
        raise ServiceError("CONFIG_INVALID") from None
    if not isinstance(cfg, dict) or set(cfg) != {
            "schema", "key_id", "signing_key_file", "secrets_file"}:
        raise ServiceError("CONFIG_SCHEMA")
    if cfg["schema"] != CONFIG_SCHEMA:
        raise ServiceError("CONFIG_SCHEMA")
    key_id = cfg["key_id"]
    if not isinstance(key_id, str) or not key_id or len(key_id) > 128:
        raise ServiceError("CONFIG_KEY_ID")
    for field in ("signing_key_file", "secrets_file"):
        if not isinstance(cfg[field], str) or not cfg[field]:
            raise ServiceError("CONFIG_PATH")

    def resolve(p: str) -> Path:
        q = Path(p)
        return q if q.is_absolute() else (path.parent / q)

    signing_path = resolve(cfg["signing_key_file"])
    secrets_path = resolve(cfg["secrets_file"])
    for p, err in ((signing_path, "SIGNING_KEY_MODE"), (secrets_path, "SECRETS_MODE")):
        if not p.is_file():
            raise ServiceError(err.replace("MODE", "MISSING"))
        _require_mode_0600(p, err)
    try:
        private_key = receipt_mod.load_private_key_bytes(signing_path.read_bytes())
    except Exception:
        raise ServiceError("SIGNING_KEY_INVALID") from None
    try:
        secrets_doc = _strict_json_loads(secrets_path.read_bytes())
    except Exception:
        raise ServiceError("SECRETS_INVALID") from None
    if not isinstance(secrets_doc, dict) or set(secrets_doc) != {"schema", "credentials"} \
            or secrets_doc.get("schema") != SECRETS_SCHEMA:
        raise ServiceError("SECRETS_SCHEMA")
    entries: List[PrincipalEntry] = []
    seen_principals, seen_creds = set(), set()
    creds = secrets_doc["credentials"]
    if not isinstance(creds, list) or not creds:
        raise ServiceError("SECRETS_EMPTY")
    for item in creds:
        if not isinstance(item, dict) or set(item) != {"principal_id", "credential", "projects"}:
            raise ServiceError("SECRETS_ENTRY_SCHEMA")
        pid, cred, projects = item["principal_id"], item["credential"], item["projects"]
        if not isinstance(pid, str) or not pid or pid in seen_principals:
            raise ServiceError("SECRETS_PRINCIPAL")
        if not isinstance(cred, str) or len(cred) < 16 or cred in seen_creds:
            raise ServiceError("SECRETS_CREDENTIAL")
        if not isinstance(projects, list) or not projects or len(set(projects)) != len(projects) \
                or any(not isinstance(p, str) or not p for p in projects):
            raise ServiceError("SECRETS_PROJECTS")
        seen_principals.add(pid)
        seen_creds.add(cred)
        entries.append(PrincipalEntry(pid, cred, tuple(projects)))
    fingerprint = hashlib.sha256(
        private_key.public_key().public_bytes_raw()).hexdigest()
    return SupervisorConfig(key_id, config_digest(key_id, fingerprint, entries),
                            private_key, entries, path)


@dataclass
class TaskMem:
    task_id: str
    request_id: str
    principal_id: str
    project_id: str
    source_sha256: str
    source: Optional[str]
    admitted_utc: str
    admitted_monotonic: float
    deadline_monotonic: float
    state: str = "QUEUED"
    reason: Optional[str] = None
    cancel_requested: bool = False
    shutdown_requested: bool = False
    worker_pid: Optional[int] = None
    started_monotonic: Optional[float] = None
    seq: int = 0
    config_sha256: str = ""
    worker_deadline_monotonic: Optional[float] = None
    pending_finish: Optional[Tuple[str, str, Optional[dict], Optional[int]]] = None


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
  task_id TEXT PRIMARY KEY,
  request_id TEXT NOT NULL,
  principal_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  source_sha256 TEXT NOT NULL,
  config_sha256 TEXT NOT NULL,
  state TEXT NOT NULL,
  reason TEXT,
  admitted_utc TEXT NOT NULL,
  finished_utc TEXT,
  elapsed_ms INTEGER NOT NULL DEFAULT 0,
  worker_cpu_ms INTEGER,
  result_sha256 TEXT,
  obligation_digests TEXT NOT NULL DEFAULT '[]',
  admission_receipt TEXT NOT NULL,
  terminal_receipt TEXT,
  window_epoch INTEGER NOT NULL,
  dispatch_seq INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS tasks_identity
  ON tasks(principal_id, project_id, request_id);
CREATE INDEX IF NOT EXISTS tasks_window_principal
  ON tasks(window_epoch, principal_id);
CREATE INDEX IF NOT EXISTS tasks_window_project
  ON tasks(window_epoch, project_id);
CREATE INDEX IF NOT EXISTS tasks_state ON tasks(state);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def _pct(values: List[int], pct: float) -> Optional[int]:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, int(round(pct / 100.0 * len(ordered))))
    return ordered[min(rank, len(ordered)) - 1]


class Supervisor:
    def __init__(self, config: SupervisorConfig, state_dir: Path, socket_path: Path,
                 *, worker_module: str = "axiomc.verify_service_worker",
                 test_barrier_dir: Optional[str] = None,
                 disable_purge: bool = False, window_clock=None,
                 deadline_s: float = GLOBAL_DEADLINE_S,
                 result_ttl_s: float = RESULT_MEMORY_TTL_S):
        # window_clock/deadline_s/result_ttl_s are test-only injections
        # (frozen quota window, shortened deadlines/TTL); production
        # serve_main leaves the contracted defaults untouched.
        self._window_clock = window_clock or time.time
        self._deadline_s = float(deadline_s)
        self._result_ttl_s = float(result_ttl_s)
        self._seq = 0
        self._metrics_lock = threading.Lock()
        self._socket_acquired = False
        self._socket_identity: Optional[Tuple[int, int]] = None
        self._maintenance_thread: Optional[threading.Thread] = None
        self.config = config
        self.state_dir = Path(state_dir)
        self.socket_path = Path(socket_path)
        self.worker_module = worker_module
        self.test_barrier_dir = test_barrier_dir
        self.disable_purge = disable_purge
        self.db_path = self.state_dir / "verify-service.sqlite3"
        self.lock = threading.RLock()
        self.cond = threading.Condition(self.lock)
        self.tasks: Dict[str, TaskMem] = {}
        self.results_mem: Dict[str, Tuple[dict, float]] = {}
        self.stop_event = threading.Event()
        self.shutdown_started: Optional[float] = None
        self._conn_sem = threading.Semaphore(MAX_CONNECTIONS)
        self._client_socks = set()
        self._client_lock = threading.Lock()
        self._last_purge_mono = 0.0
        self.metrics: Dict[str, int] = {
            "admitted_total": 0, "finished_total": 0, "failed_total": 0,
            "canceled_total": 0, "timeout_total": 0, "duplicates_total": 0,
            "connections_rejected_total": 0, "workers_spawned_total": 0,
        }
        self.rejected_by_reason: Dict[str, int] = {}
        from collections import deque as _deque
        self._wait_ms = _deque(maxlen=4096)
        self._exec_ms = _deque(maxlen=4096)
        self._cpu_ms = _deque(maxlen=4096)
        # timestamped metric events: the 24 h retention window applies
        # to the represented data (not to the snapshot file's mtime);
        # DB-backed counters reconcile with rows at purge/startup,
        # these in-process observations expire by their own timestamps
        self._rejected_events = _deque(maxlen=8192)
        self._spawned_events = _deque(maxlen=8192)
        self._duplicate_events = _deque(maxlen=8192)
        self._conn_reject_events = _deque(maxlen=8192)
        self._peak_active_events = _deque(maxlen=8192)
        self._peak_queued_events = _deque(maxlen=8192)
        self._peak_active = 0
        self._peak_queued = 0
        self._listener: Optional[socket.socket] = None
        self._runners: List[threading.Thread] = []

    # ------------------------------------------------------------------ db
    def _connect(self, busy_s: float = 0.5) -> sqlite3.Connection:
        # Per-attempt DB waits are short; `_db_write` owns the overall
        # retry deadline so a locked database never renovates a task
        # deadline and never kills a supervisor thread.
        if self.shutdown_started is not None:
            budget = max(0.05, self.shutdown_started + SHUTDOWN_BUDGET_S
                         - time.monotonic())
            busy_s = min(busy_s, budget)
        timeout = max(0.05, float(busy_s))
        conn = sqlite3.connect(str(self.db_path), timeout=timeout,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
        return conn

    def _db_write(self, sql: str, params: Tuple = (), *,
                  deadline_mono: Optional[float] = None,
                  max_wait_s: float = 5.0) -> int:
        """One conditional write with bounded lock retries.

        Retries only on lock contention until ``deadline_mono`` (or
        now+``max_wait_s``, capped by the shutdown budget), then
        raises ``StorageError``. Returns the affected row count so
        callers can verify the transition actually happened before
        publishing any in-memory state.
        """
        limit = deadline_mono if deadline_mono is not None \
            else time.monotonic() + max_wait_s
        if self.shutdown_started is not None:
            limit = min(limit, self.shutdown_started + SHUTDOWN_BUDGET_S)
        while True:
            if time.monotonic() >= limit:
                raise StorageError("STORAGE_TIMEOUT:saldo esgotado")
            try:
                conn = self._connect(busy_s=0.1)
                try:
                    cur = conn.execute(sql, params)
                    return int(cur.rowcount)
                finally:
                    conn.close()
            except sqlite3.OperationalError as exc:
                if "lock" not in str(exc).lower() and "busy" not in str(exc).lower():
                    raise
                remaining = limit - time.monotonic()
                if remaining <= 0:
                    raise StorageError(f"STORAGE_TIMEOUT:{exc}") from exc
                time.sleep(min(0.05, remaining))

    def _db_write_publish(self, sql: str, params: Tuple, *,
                          publish_deadline_mono: float) -> int:
        """Publish a result-bearing terminal transition at the deadline.

        Acquires the write lock under the remaining saldo, rechecks
        the monotonic clock with the lock held and only then applies
        the update inside the same transaction. A write that only
        becomes possible after the saldo raises ``StorageError``
        without committing, so the caller can settle for a terminal
        timeout without a result instead of publishing late.
        """
        while True:
            if time.monotonic() >= publish_deadline_mono:
                raise StorageError("PUBLISH_DEADLINE_EXCEEDED")
            conn = self._connect(busy_s=0.1)
            try:
                conn.execute("BEGIN IMMEDIATE")
                if time.monotonic() >= publish_deadline_mono:
                    conn.execute("ROLLBACK")
                    raise StorageError("PUBLISH_DEADLINE_EXCEEDED")
                cur = conn.execute(sql, params)
                updated = int(cur.rowcount)
                conn.execute("COMMIT")
                return updated
            except sqlite3.OperationalError as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                if "lock" not in str(exc).lower() and "busy" not in str(exc).lower():
                    raise
                remaining = publish_deadline_mono - time.monotonic()
                if remaining <= 0:
                    raise StorageError("PUBLISH_DEADLINE_EXCEEDED") from exc
                time.sleep(min(0.05, remaining))
            finally:
                conn.close()

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, 2):
                raise ServiceError("DB_SCHEMA_VERSION")
            conn.executescript(_SCHEMA_SQL)
            columns = [r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()]
            if "dispatch_seq" not in columns:
                conn.execute(
                    "ALTER TABLE tasks ADD COLUMN dispatch_seq INTEGER NOT NULL DEFAULT 0")
            conn.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('schema','axiom.verify-service.db.v2')")
            if version < 2:
                conn.execute("PRAGMA user_version=2")
        finally:
            conn.close()

    @staticmethod
    def _row_dict(row) -> Dict[str, Any]:
        d = dict(row)
        d["obligation_digests"] = json.loads(d["obligation_digests"])
        return d

    def _fetch_identity(self, conn, principal_id, project_id, request_id):
        row = conn.execute(
            "SELECT * FROM tasks WHERE principal_id=? AND project_id=? AND request_id=?",
            (principal_id, project_id, request_id)).fetchone()
        return self._row_dict(row) if row else None

    def _fetch_task(self, conn, task_id):
        row = conn.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        return self._row_dict(row) if row else None

    # -------------------------------------------------------------- receipts
    def _receipts_for(self, row) -> List[dict]:
        out = [json.loads(row["admission_receipt"])]
        if row.get("terminal_receipt"):
            out.append(json.loads(row["terminal_receipt"]))
        return out

    def _make_receipt(self, kind, task_id, request_id, principal_id, project_id,
                      source_sha256, state, reason, admitted_utc, finished_utc,
                      elapsed_ms, quota_charge, worker_cpu_ms, result_sha256,
                      obligations, config_sha256=None):
        payload = {
            "schema": receipt_mod.RECEIPT_SCHEMA,
            "key_id": self.config.key_id,
            "task_id": task_id,
            "request_id": request_id,
            "principal_id": principal_id,
            "project_id": project_id,
            "source_sha256": source_sha256,
            "config_sha256": config_sha256 or self.config.config_sha256,
            "kind": kind,
            "state": state,
            "reason": reason,
            "admitted_utc": admitted_utc,
            "finished_utc": finished_utc,
            "elapsed_ms": int(elapsed_ms),
            "quota_charge": int(quota_charge),
            "worker_cpu_ms": worker_cpu_ms,
            "result_sha256": result_sha256,
            "obligation_digests": list(obligations),
        }
        return receipt_mod.build_receipt(payload, self.config.private_key)

    def _view(self, row, *, now_mono=None) -> Dict[str, Any]:
        result = None
        cached = self.results_mem.get(row["task_id"])
        if cached is not None:
            value, expires = cached
            if (now_mono if now_mono is not None else time.monotonic()) <= expires:
                result = value
            else:
                del self.results_mem[row["task_id"]]
        return {
            "task_id": row["task_id"],
            "request_id": row["request_id"],
            "state": row["state"],
            "reason": row["reason"],
            "principal_id": row["principal_id"],
            "project_id": row["project_id"],
            "source_sha256": row["source_sha256"],
            "config_sha256": row["config_sha256"],
            "admitted_utc": row["admitted_utc"],
            "dispatch_seq": row.get("dispatch_seq", 0),
            "finished_utc": row["finished_utc"],
            "elapsed_ms": row["elapsed_ms"],
            "quota_charge": 1 if row["state"] not in ("FINISHED", "FAILED", "CANCELED", "TIMEOUT") else 0,
            "result_sha256": row["result_sha256"],
            "obligation_digests": list(row["obligation_digests"]),
            "receipts": self._receipts_for(row),
            "result": result,
        }

    def _reject(self, code: str):
        self.rejected_by_reason[code] = self.rejected_by_reason.get(code, 0) + 1
        self._rejected_events.append((time.time(), code))
        self._write_metrics_snapshot()
        return Refusal(code)

    # -------------------------------------------------------------- retention
    def purge_expired(self, *, force: bool = False) -> int:
        if self.disable_purge:
            return 0
        # never stall a client handler behind maintenance: if the
        # scheduler lock is busy, this cycle is skipped and the
        # periodic maintenance thread retries idly
        if not self.lock.acquire(timeout=0.25):
            return 0
        try:
            return self._purge_expired_locked(force=force)
        finally:
            self.lock.release()

    def _purge_expired_locked(self, *, force: bool = False) -> int:
        now_mono = time.monotonic()
        with self.lock:
            # RAM results expire on their own clock, independently of
            # whether any durable row is old enough to purge.
            for tid in [t for t, (_v, exp) in self.results_mem.items()
                        if now_mono > exp]:
                self.results_mem.pop(tid, None)
            if not force and now_mono - self._last_purge_mono < 0.5:
                return 0
            self._last_purge_mono = now_mono
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=RETENTION_HOURS))
            cutoff_text = receipt_mod.format_utc(cutoff)
            if self.db_path.resolve().parent != self.state_dir.resolve():
                return 0  # never touch a foreign path
            conn = self._connect()
            try:
                purged_ids = [r[0] for r in conn.execute(
                    "SELECT task_id FROM tasks WHERE finished_utc IS NOT NULL"
                    " AND admitted_utc < ?", (cutoff_text,)).fetchall()]
                cur = conn.execute(
                    "DELETE FROM tasks WHERE finished_utc IS NOT NULL AND admitted_utc < ?",
                    (cutoff_text,))
                deleted = cur.rowcount
                if deleted:
                    try:
                        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                        conn.execute("VACUUM")
                        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    except sqlite3.Error as exc:
                        self._maintenance_log(
                            {"event": "purge_checkpoint_failed",
                             "error": type(exc).__name__})
                counts = {r[0]: r[1] for r in conn.execute(
                    "SELECT state, COUNT(*) FROM tasks GROUP BY state").fetchall()}
            finally:
                conn.close()
            if deleted:
                # only the purged identities lose their RAM result; a
                # recent result of another task survives this purge
                for tid in purged_ids:
                    self.results_mem.pop(tid, None)
                # counters reconcile with the rows inside the window
                self.metrics["admitted_total"] = sum(counts.values())
                self.metrics["finished_total"] = counts.get("FINISHED", 0)
                self.metrics["failed_total"] = counts.get("FAILED", 0)
                self.metrics["canceled_total"] = counts.get("CANCELED", 0)
                self.metrics["timeout_total"] = counts.get("TIMEOUT", 0)
                self._maintenance_log({"event": "purge_expired", "deleted": int(deleted)})
                self._write_metrics_snapshot()
            snapshot = self.state_dir / "metrics-snapshot.json"
            try:
                if snapshot.exists() and time.time() - snapshot.stat().st_mtime \
                        > RETENTION_HOURS * 3600:
                    snapshot.unlink()
            except OSError as exc:
                self._maintenance_log(
                    {"event": "metrics_expiry_failed", "error": type(exc).__name__})
            return int(deleted or 0)

    @staticmethod
    def _maintenance_log(record: Dict[str, Any]) -> None:
        try:
            print(json.dumps({"event": record.get("event"),
                              "at_utc": receipt_mod.now_utc(),
                              **{k: v for k, v in record.items() if k != "event"}},
                             sort_keys=True), file=sys.stderr, flush=True)
        except Exception:
            pass

    # ---------------------------------------------------------------- metrics
    def _write_metrics_snapshot(self) -> None:
        with self._metrics_lock:
            self._write_metrics_snapshot_locked()

    def _window_values(self, samples) -> List[int]:
        """Values inside the 24 h retention window; expired samples are
        pruned so a rewrite never reintroduces old observations."""
        cutoff = time.time() - RETENTION_HOURS * 3600
        while samples and samples[0][0] < cutoff:
            samples.popleft()
        return [v for (ts, v) in samples if ts >= cutoff]

    def _window_count(self, events, code=None) -> int:
        cutoff = time.time() - RETENTION_HOURS * 3600
        while events and events[0][0] < cutoff:
            events.popleft()
        if code is None:
            return sum(1 for ts, *_rest in events if ts >= cutoff)
        return sum(1 for ts, c in events if ts >= cutoff and c == code)

    def _window_peak(self, events) -> int:
        cutoff = time.time() - RETENTION_HOURS * 3600
        while events and events[0][0] < cutoff:
            events.popleft()
        values = [v for ts, v in events if ts >= cutoff]
        return max(values) if values else 0

    def _write_metrics_snapshot_locked(self) -> None:
        try:
            wait_values = self._window_values(self._wait_ms)
            exec_values = self._window_values(self._exec_ms)
            cpu_values = self._window_values(self._cpu_ms)
            # DB-backed counters reconcile with the rows inside the
            # retention window; in-process observations (rejections,
            # spawns, duplicates, connection rejects, peaks) expire
            # by their own timestamps, never by the file's mtime
            counters = dict(self.metrics)
            try:
                conn = self._connect(busy_s=0.2)
                try:
                    counts = {r[0]: r[1] for r in conn.execute(
                        "SELECT state, COUNT(*) FROM tasks GROUP BY state").fetchall()}
                finally:
                    conn.close()
                counters["admitted_total"] = sum(counts.values())
                counters["finished_total"] = counts.get("FINISHED", 0)
                counters["failed_total"] = counts.get("FAILED", 0)
                counters["canceled_total"] = counts.get("CANCELED", 0)
                counters["timeout_total"] = counts.get("TIMEOUT", 0)
            except Exception:
                pass
            counters["workers_spawned_total"] = self._window_count(self._spawned_events)
            counters["duplicates_total"] = self._window_count(self._duplicate_events)
            counters["connections_rejected_total"] = \
                self._window_count(self._conn_reject_events)
            rejected_window: Dict[str, int] = {}
            self._window_count(self._rejected_events)  # prune expired first
            for _ts, code in list(self._rejected_events):
                rejected_window[code] = rejected_window.get(code, 0) + 1
            data = {
                "schema": "axiom.verify-service.metrics.v1",
                "generated_utc": receipt_mod.now_utc(),
                "counters": counters,
                "rejected_by_reason": rejected_window,
                "peak_active_workers": self._window_peak(self._peak_active_events),
                "peak_queued_tasks": self._window_peak(self._peak_queued_events),
                "wait_ms": {"count": len(wait_values),
                            "p50": _pct(wait_values, 50), "p95": _pct(wait_values, 95)},
                "exec_ms": {"count": len(exec_values),
                            "p50": _pct(exec_values, 50), "p95": _pct(exec_values, 95)},
                "worker_cpu_ms": {"count": len(cpu_values),
                                  "total": sum(cpu_values),
                                  "p50": _pct(cpu_values, 50), "p95": _pct(cpu_values, 95)},
            }
            tmp = self.state_dir / f".metrics-{os.getpid()}-{threading.get_ident()}.tmp"
            tmp.write_text(json.dumps(data, sort_keys=True) + "\n", encoding="utf-8")
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.state_dir / "metrics-snapshot.json")
            os.chmod(self.state_dir / "metrics-snapshot.json", 0o600)
        except OSError as exc:
            self._maintenance_log(
                {"event": "metrics_snapshot_failed", "error": type(exc).__name__})

    # ------------------------------------------------------------- transitions
    def _counts_locked(self):
        queued = sum(1 for t in self.tasks.values() if t.state == "QUEUED")
        active = sum(1 for t in self.tasks.values() if t.state == "RUNNING")
        return queued, active

    def _finish_locked(self, task: TaskMem, state: str, reason: str, *,
                       result: Optional[dict] = None,
                       worker_cpu_ms: Optional[int] = None) -> Optional[Dict[str, Any]]:
        if task.state in ("FINISHED", "FAILED", "CANCELED", "TIMEOUT"):
            return None
        now_mono = time.monotonic()
        # a FINISHED result is admissible only if publication starts
        # before the effective worker deadline; storage retries for
        # the terminal record itself never extend that saldo
        if state == "FINISHED" and task.worker_deadline_monotonic is not None \
                and now_mono >= task.worker_deadline_monotonic:
            state, reason, result = "TIMEOUT", "DEADLINE_EXCEEDED", None
        elapsed = max(0, int((now_mono - task.admitted_monotonic) * 1000))
        finished_utc = receipt_mod.now_utc()
        obligations: List[str] = []
        result_sha = None
        if state == "FINISHED" and result is not None:
            result_sha = hashlib.sha256(receipt_mod.canonical_bytes(result)).hexdigest()
            rec = result.get("receipt") or {}
            for ob in rec.get("obligations") or []:
                d = ob.get("smt2_sha256") if isinstance(ob, dict) else None
                if isinstance(d, str):
                    obligations.append(d)
        def _terminal(cur_state, cur_reason, cur_result_sha, cur_obligations):
            return self._make_receipt(
                "terminal", task.task_id, task.request_id, task.principal_id,
                task.project_id, task.source_sha256, cur_state, cur_reason,
                task.admitted_utc, finished_utc, elapsed, 0, worker_cpu_ms,
                cur_result_sha, cur_obligations,
                config_sha256=task.config_sha256 or None)

        def _persist(cur_state, cur_reason, cur_result_sha, cur_obligations):
            terminal = _terminal(cur_state, cur_reason, cur_result_sha, cur_obligations)
            params = (cur_state, cur_reason, finished_utc, elapsed, worker_cpu_ms,
                      cur_result_sha, json.dumps(cur_obligations),
                      json.dumps(terminal, sort_keys=True), task.task_id)
            sql = ("UPDATE tasks SET state=?, reason=?, finished_utc=?, elapsed_ms=?,"
                   " worker_cpu_ms=?, result_sha256=?, obligation_digests=?,"
                   " terminal_receipt=? WHERE task_id=? AND state IN ('QUEUED','RUNNING')")
            if cur_state == "FINISHED" and task.worker_deadline_monotonic is not None:
                return self._db_write_publish(
                    sql, params,
                    publish_deadline_mono=task.worker_deadline_monotonic)
            write_deadline = time.monotonic() + 5.0
            if self.shutdown_started is not None:
                write_deadline = min(write_deadline,
                                     self.shutdown_started + SHUTDOWN_BUDGET_S)
            return self._db_write(sql, params, deadline_mono=write_deadline)

        try:
            updated = _persist(state, reason, result_sha, obligations)
        except StorageError:
            if state != "FINISHED":
                raise
            # the result missed its publication saldo: settle as a
            # terminal timeout carrying no result and no digests
            state, reason, result = "TIMEOUT", "DEADLINE_EXCEEDED", None
            result_sha, obligations = None, []
            updated = _persist(state, reason, result_sha, obligations)
        conn = self._connect()
        try:
            row = self._fetch_task(conn, task.task_id)
        finally:
            conn.close()
        if updated != 1:
            return row  # already terminal; persisted exactly once
        task.state = state
        task.reason = reason
        task.source = None
        if state == "FINISHED" and result is not None:
            self.results_mem[task.task_id] = (result, now_mono + self._result_ttl_s)
        if task.started_monotonic is not None:
            self._exec_ms.append((time.time(), elapsed - max(0, int((task.started_monotonic - task.admitted_monotonic) * 1000))))
        if worker_cpu_ms is not None:
            self._cpu_ms.append((time.time(), int(worker_cpu_ms)))
        # terminal tasks leave the scheduler immediately; the durable
        # row + receipts remain the record (source already cleared)
        self.tasks.pop(task.task_id, None)
        if state == "FINISHED":
            self.metrics["finished_total"] += 1
        elif state == "CANCELED":
            self.metrics["canceled_total"] += 1
        elif state == "TIMEOUT":
            self.metrics["timeout_total"] += 1
        elif state == "FAILED":
            self.metrics["failed_total"] += 1
        self._write_metrics_snapshot()
        self.cond.notify_all()
        return row

    def _recover_interrupted(self) -> None:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE state IN ('QUEUED','RUNNING') ORDER BY admitted_utc"
            ).fetchall()
            rows = [self._row_dict(r) for r in rows]
        finally:
            conn.close()
        now_text = receipt_mod.now_utc()
        now_dt = datetime.now(timezone.utc)
        for row in rows:
            try:
                admitted_dt = datetime.fromisoformat(row["admitted_utc"].replace("Z", "+00:00"))
                elapsed = max(0, int((now_dt - admitted_dt).total_seconds() * 1000))
            except Exception:
                elapsed = 0
            terminal = self._make_receipt(
                "terminal", row["task_id"], row["request_id"], row["principal_id"],
                row["project_id"], row["source_sha256"], "FAILED", "INTERRUPTED",
                row["admitted_utc"], now_text, elapsed, 0, None, None, [],
                config_sha256=row["config_sha256"])
            self._db_write(
                "UPDATE tasks SET state='FAILED', reason='INTERRUPTED',"
                " finished_utc=?, elapsed_ms=?, terminal_receipt=?"
                " WHERE task_id=? AND state IN ('QUEUED','RUNNING')",
                (now_text, elapsed, json.dumps(terminal, sort_keys=True), row["task_id"]),
                max_wait_s=10.0)
            self.metrics["failed_total"] += 1

    # ------------------------------------------------------------------ ops
    def submit(self, principal: PrincipalEntry, project_id: str, request_id: str,
               source: str) -> Dict[str, Any]:
        self.purge_expired()
        source_sha = hashlib.sha256(source.encode("utf-8")).hexdigest()
        with self.lock:
            conn = self._connect()
            try:
                existing = self._fetch_identity(conn, principal.principal_id,
                                                project_id, request_id)
                if existing is not None:
                    if existing["source_sha256"] != source_sha or \
                            existing["config_sha256"] != self.config.config_sha256:
                        raise self._reject("IDENTITY_MISMATCH")
                    self.metrics["duplicates_total"] += 1
                    self._duplicate_events.append((time.time(),))
                    return self._view(existing)
                window = int(self._window_clock() // WINDOW_SECONDS)
                p_count = conn.execute(
                    "SELECT COUNT(*) FROM tasks WHERE window_epoch=? AND principal_id=?",
                    (window, principal.principal_id)).fetchone()[0]
                proj_count = conn.execute(
                    "SELECT COUNT(*) FROM tasks WHERE window_epoch=? AND project_id=?",
                    (window, project_id)).fetchone()[0]
                if p_count >= PRINCIPAL_WINDOW_LIMIT or proj_count >= PROJECT_WINDOW_LIMIT:
                    raise self._reject("RATE_LIMITED")
                queued, active = self._counts_locked()
                pair_queued = sum(1 for t in self.tasks.values()
                                  if t.state == "QUEUED" and t.principal_id == principal.principal_id
                                  and t.project_id == project_id)
                if queued >= MAX_QUEUED or pair_queued >= PAIR_QUEUED or queued + active >= MAX_ACTIVE + MAX_QUEUED:
                    raise self._reject("QUEUE_FULL")
                task_id = secrets.token_hex(16)
                admitted_text = receipt_mod.now_utc()
                admitted_mono = time.monotonic()
                admission = self._make_receipt(
                    "admission", task_id, request_id, principal.principal_id,
                    project_id, source_sha, "QUEUED", None, admitted_text, None,
                    0, 1, None, None, [])
                try:
                    self._db_write(
                        "INSERT INTO tasks(task_id,request_id,principal_id,project_id,"
                        "source_sha256,config_sha256,state,reason,admitted_utc,finished_utc,"
                        "elapsed_ms,worker_cpu_ms,result_sha256,obligation_digests,"
                        "admission_receipt,terminal_receipt,window_epoch)"
                        " VALUES(?,?,?,?,?,?, 'QUEUED',NULL,?,NULL,0,NULL,NULL,'[]',?,NULL,?)",
                        (task_id, request_id, principal.principal_id, project_id,
                         source_sha, self.config.config_sha256, admitted_text,
                         json.dumps(admission, sort_keys=True), window),
                        deadline_mono=min(admitted_mono + self._deadline_s,
                                          time.monotonic() + 2.0))
                except StorageError:
                    raise self._reject("WORKER_ERROR") from None
                row = self._fetch_task(conn, task_id)
            finally:
                conn.close()
            self._seq += 1
            task = TaskMem(
                task_id=task_id, request_id=request_id,
                principal_id=principal.principal_id, project_id=project_id,
                source_sha256=source_sha, source=source,
                admitted_utc=admitted_text, admitted_monotonic=admitted_mono,
                deadline_monotonic=admitted_mono + self._deadline_s,
                seq=self._seq, config_sha256=self.config.config_sha256)
            self.tasks[task_id] = task
            self.metrics["admitted_total"] += 1
            queued, _active = self._counts_locked()
            self._peak_queued = max(self._peak_queued, queued)
            self._peak_queued_events.append((time.time(), queued))
            self._write_metrics_snapshot()
            self.cond.notify_all()
            return self._view(row)

    def _lookup_locked(self, principal: PrincipalEntry, project_id: str, task_id: str):
        conn = self._connect()
        try:
            row = self._fetch_task(conn, task_id)
        finally:
            conn.close()
        if row is None or row["principal_id"] != principal.principal_id \
                or row["project_id"] != project_id:
            raise self._reject("TASK_NOT_FOUND")
        return row

    def status(self, principal: PrincipalEntry, project_id: str, task_id: str) -> Dict[str, Any]:
        self.purge_expired()
        with self.lock:
            row = self._lookup_locked(principal, project_id, task_id)
            return self._view(row)

    def cancel(self, principal: PrincipalEntry, project_id: str, task_id: str) -> Dict[str, Any]:
        self.purge_expired()
        with self.lock:
            row = self._lookup_locked(principal, project_id, task_id)
            task = self.tasks.get(task_id)
            if row["state"] in ("FINISHED", "FAILED", "CANCELED", "TIMEOUT"):
                return self._view(row)
            if task is None:
                return self._view(row)
            if task.state == "QUEUED":
                try:
                    updated = self._finish_locked(task, "CANCELED", "CANCELED")
                except StorageError:
                    task.cancel_requested = True
                    task.pending_finish = ("CANCELED", "CANCELED", None, None)
                    self.cond.notify_all()
                    return self._view(row)
                return self._view(updated or row)
            task.cancel_requested = True
            self.cond.notify_all()
            conn = self._connect()
            try:
                row = self._fetch_task(conn, task_id)
            finally:
                conn.close()
            return self._view(row)

    # -------------------------------------------------------------- scheduler
    def _runner_loop(self) -> None:
        while not self.stop_event.is_set():
            task = None
            with self.cond:
                while not self.stop_event.is_set():
                    now = time.monotonic()
                    # retry owed terminal publications first (contention
                    # recovery): RAM/DB stay consistent while pending
                    for t in list(self.tasks.values()):
                        if t.pending_finish is not None:
                            p_state, p_reason, p_result, p_cpu = t.pending_finish
                            try:
                                self._finish_locked(t, p_state, p_reason,
                                                    result=p_result,
                                                    worker_cpu_ms=p_cpu)
                                t.pending_finish = None
                            except StorageError:
                                pass
                    for t in list(self.tasks.values()):
                        if t.state == "QUEUED" and t.cancel_requested \
                                and t.pending_finish is None:
                            t.pending_finish = ("CANCELED", "CANCELED", None, None)
                    expired = [t for t in self.tasks.values()
                               if t.state == "QUEUED" and now >= t.deadline_monotonic]
                    for t in expired:
                        try:
                            self._finish_locked(t, "TIMEOUT", "DEADLINE_EXCEEDED")
                        except StorageError:
                            # remains QUEUED in RAM and DB alike; the
                            # sweep retries on the next iteration
                            t.pending_finish = ("TIMEOUT", "DEADLINE_EXCEEDED", None, None)
                    running_pairs = {(t.principal_id, t.project_id)
                                     for t in self.tasks.values() if t.state == "RUNNING"}
                    # Strict global FIFO: only the head of the queue is
                    # eligible. If its pair is busy, dispatch waits for
                    # the head to run, cancel or expire — no skipping.
                    queued = sorted(
                        (t for t in self.tasks.values() if t.state == "QUEUED"),
                        key=lambda t: t.seq)
                    if queued:
                        candidate = queued[0]
                        if (candidate.principal_id, candidate.project_id) not in running_pairs \
                                and not candidate.shutdown_requested \
                                and not candidate.cancel_requested \
                                and candidate.pending_finish is None:
                            task = candidate
                    if task is not None:
                        break
                    self.cond.wait(timeout=0.05)
                if self.stop_event.is_set():
                    return
            # Persist QUEUED->RUNNING *before* publishing RAM state,
            # outside the scheduler lock so lock retries never block
            # client handlers; verify the transitioned row count. The
            # conditional update makes concurrent dispatchers safe:
            # exactly one wins the row.
            if time.monotonic() >= task.deadline_monotonic:
                continue
            try:
                updated = self._db_write(
                    "UPDATE tasks SET state='RUNNING',"
                    " dispatch_seq=(SELECT COALESCE(MAX(dispatch_seq), 0) + 1 FROM tasks)"
                    " WHERE task_id=? AND state='QUEUED'",
                    (task.task_id,),
                    deadline_mono=task.deadline_monotonic)
            except StorageError:
                updated = 0
            if updated != 1:
                continue
            with self.cond:
                if task.state != "QUEUED":
                    continue
                task.state = "RUNNING"
                task.started_monotonic = time.monotonic()
                task.worker_deadline_monotonic = min(
                    task.deadline_monotonic,
                    task.started_monotonic + WORKER_WALL_CAP_S)
                self._wait_ms.append((time.time(), max(0, int((task.started_monotonic - task.admitted_monotonic) * 1000))))
                running = sum(1 for t in self.tasks.values() if t.state == "RUNNING")
                self._peak_active = max(self._peak_active, running)
                self._peak_active_events.append((time.time(), running))
                self.cond.notify_all()
            self._execute(task)

    def _sanitized_env(self, tmpdir: str) -> Dict[str, str]:
        env: Dict[str, str] = {}
        for key in ("PATH", "LANG", "LC_ALL", "HOME", "TMPDIR", "PYTHONPATH"):
            if key in os.environ:
                env[key] = os.environ[key]
        env["TMPDIR"] = tmpdir
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return env

    @staticmethod
    def _reap(pid: int, block: bool = False):
        try:
            wpid, status, rusage = os.wait4(pid, 0 if block else os.WNOHANG)
        except ChildProcessError:
            return ("exited", -1, None)
        if wpid == 0:
            return None
        cpu = None
        if rusage is not None:
            cpu = int((rusage.ru_utime + rusage.ru_stime) * 1000)
        return ("exited", os.waitstatus_to_exitcode(status), cpu)

    @staticmethod
    def _group_alive(pgid: int) -> bool:
        try:
            os.killpg(pgid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False

    def _kill_group(self, pid: int):
        """Terminate the whole process group, not only the leader.

        Returns only after the leader is reaped *and* the process
        group is gone (or the bounded grace expires): a leader dying
        on SIGTERM does not prove that children are gone.
        """
        def signal_group(sig):
            try:
                os.killpg(pid, sig)
            except (ProcessLookupError, PermissionError, OSError):
                pass

        signal_group(signal.SIGTERM)
        leader = None
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            if leader is None:
                leader = self._reap(pid)
            if leader is not None and not self._group_alive(pid):
                return leader
            time.sleep(0.02)
        signal_group(signal.SIGKILL)
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            if leader is None:
                leader = self._reap(pid)
            if leader is not None and not self._group_alive(pid):
                return leader
            time.sleep(0.02)
        if leader is None:
            leader = self._reap(pid)
        return leader if leader is not None else ("exited", -1, None)

    def _finish_or_pending_locked(self, task: TaskMem, state: str, reason: str, *,
                                  result=None, worker_cpu_ms=None):
        try:
            return self._finish_locked(task, state, reason, result=result,
                                       worker_cpu_ms=worker_cpu_ms)
        except StorageError:
            task.pending_finish = (state, reason, result, worker_cpu_ms)
            return None

    def _execute(self, task: TaskMem) -> None:
        from .local_oracle import _validate_worker_result

        effective_deadline0 = task.worker_deadline_monotonic or task.deadline_monotonic
        if time.monotonic() >= effective_deadline0:
            with self.lock:
                self._finish_or_pending_locked(task, "TIMEOUT", "DEADLINE_EXCEEDED")
            return
        source = task.source or ""
        envelope = {
            "schema": WORKER_SCHEMA,
            "task_id": task.task_id,
            "request_id": task.request_id,
            "principal_id": task.principal_id,
            "project_id": task.project_id,
            "source": source,
            "source_sha256": task.source_sha256,
            "config_sha256": task.config_sha256 or self.config.config_sha256,
            "deadline_monotonic": task.worker_deadline_monotonic or task.deadline_monotonic,
        }
        effective_deadline = task.worker_deadline_monotonic or task.deadline_monotonic
        if self.test_barrier_dir:
            envelope["test_barrier_dir"] = self.test_barrier_dir
        env_bytes = receipt_mod.canonical_bytes(envelope)
        outcome_state, outcome_reason = "FAILED", "WORKER_ERROR"
        result: Optional[dict] = None
        cpu_ms: Optional[int] = None
        proc = None
        out_buf = bytearray()
        too_large = False
        terminated: Optional[Tuple[str, int, Optional[int]]] = None
        tmp_ctx = tempfile.TemporaryDirectory(prefix=f"vs-{task.task_id[:8]}-")
        td = tmp_ctx.name
        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", "-m", self.worker_module],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                # stderr is discarded directly: no raw worker stderr is
                # ever persisted, even transiently, during execution.
                stderr=subprocess.DEVNULL, cwd=td,
                env=self._sanitized_env(td),
                start_new_session=True, close_fds=True)
        except OSError:
            with self.lock:
                self._finish_or_pending_locked(task, "FAILED", "WORKER_ERROR")
            tmp_ctx.cleanup()
            return
        task.worker_pid = proc.pid
        with self.lock:
            self.metrics["workers_spawned_total"] += 1
            self._spawned_events.append((time.time(),))
            self._write_metrics_snapshot()

        def feed_stdin():
            try:
                proc.stdin.write(env_bytes)
                proc.stdin.flush()
            except (BrokenPipeError, OSError):
                pass
            finally:
                try:
                    proc.stdin.close()
                except Exception:
                    pass

        writer = threading.Thread(target=feed_stdin, daemon=True)
        writer.start()
        assert proc.stdout is not None
        fd = proc.stdout.fileno()
        os.set_blocking(fd, False)
        sel = selectors.DefaultSelector()
        sel.register(fd, selectors.EVENT_READ)
        eof = False
        while True:
            if task.cancel_requested:
                terminated = self._kill_group(proc.pid)
                outcome_state, outcome_reason = "CANCELED", "CANCELED"
                break
            if task.shutdown_requested or self.stop_event.is_set():
                terminated = self._kill_group(proc.pid)
                outcome_state, outcome_reason = "CANCELED", "SHUTDOWN"
                break
            if time.monotonic() >= effective_deadline:
                terminated = self._kill_group(proc.pid)
                outcome_state, outcome_reason = "TIMEOUT", "DEADLINE_EXCEEDED"
                break
            got = self._reap(proc.pid)
            if got is not None:
                terminated = got
                # drain whatever buffered output remains
                try:
                    while True:
                        chunk = os.read(fd, 65536)
                        if not chunk:
                            break
                        out_buf.extend(chunk)
                        if len(out_buf) > WORKER_OUTPUT_CAP:
                            too_large = True
                            break
                except BlockingIOError:
                    pass
                except OSError:
                    pass
                break
            events = sel.select(timeout=0.02)
            if not events:
                continue
            try:
                chunk = os.read(fd, 65536)
            except BlockingIOError:
                continue
            except OSError:
                chunk = b""
            if not chunk:
                eof = True
                # wait (bounded by the checks above) for exit
                got2 = self._reap(proc.pid)
                if got2 is not None:
                    terminated = got2
                    break
                continue
            out_buf.extend(chunk)
            if len(out_buf) > WORKER_OUTPUT_CAP:
                too_large = True
                terminated = self._kill_group(proc.pid)
                outcome_state, outcome_reason = "FAILED", "WORKER_ERROR"
                break
        sel.close()
        try:
            if proc.stdout is not None:
                proc.stdout.close()
        except OSError:
            pass
        writer.join(timeout=0.5)
        if terminated is not None:
            _tag, rc, cpu_ms = terminated
            proc.returncode = rc
        if task.cancel_requested:
            outcome_state, outcome_reason = "CANCELED", "CANCELED"
        elif task.shutdown_requested or self.stop_event.is_set():
            if outcome_state != "TIMEOUT":
                outcome_state, outcome_reason = "CANCELED", "SHUTDOWN"
        elif not too_large and time.monotonic() >= effective_deadline \
                and outcome_state not in ("CANCELED", "TIMEOUT"):
            # a result arriving at/after the effective worker deadline
            # (min of global 12 s saldo and the 10 s worker cap) is discarded
            outcome_state, outcome_reason = "TIMEOUT", "DEADLINE_EXCEEDED"
        if outcome_state == "FAILED" and outcome_reason == "WORKER_ERROR" and not too_large:
            # validate the worker wrapper + F39 result binding
            try:
                wrapper = _strict_json_loads(bytes(out_buf).strip())
            except Exception:
                wrapper = None
            if (proc.returncode == 0 and isinstance(wrapper, dict)
                    and set(wrapper) == {"schema", "task_id", "request_id",
                                         "principal_id", "project_id",
                                         "source_sha256", "config_sha256", "result"}
                    and wrapper.get("schema") == WORKER_RESULT_SCHEMA
                    and wrapper.get("task_id") == task.task_id
                    and wrapper.get("request_id") == task.request_id
                    and wrapper.get("principal_id") == task.principal_id
                    and wrapper.get("project_id") == task.project_id
                    and wrapper.get("source_sha256") == task.source_sha256
                    and wrapper.get("config_sha256") == (task.config_sha256 or self.config.config_sha256)):
                candidate = wrapper.get("result")
                if isinstance(candidate, dict) and _validate_worker_result(
                        candidate, task.source_sha256):
                    try:
                        # recheck the saldo after validation, immediately
                        # before the result may be published
                        if len(receipt_mod.canonical_bytes(candidate)) <= MAX_RESULT_BYTES \
                                and time.monotonic() < effective_deadline:
                            result = candidate
                            outcome_state, outcome_reason = "FINISHED", "COMPLETED"
                    except Exception:
                        result = None
        tmp_ctx.cleanup()
        task.worker_pid = None
        with self.lock:
            self._finish_or_pending_locked(task, outcome_state, outcome_reason,
                                           result=result, worker_cpu_ms=cpu_ms)

    # ---------------------------------------------------------------- client
    def _read_frame(self, sock: socket.socket):
        """One NDJSON frame per connection, segmentation-independent.

        End-of-input rule (documented in docs/verify-service.md):
        the frame ends at the first LF; the server then drains until
        the client's half-close (EOF) or the 2 s read deadline.
        Any byte after the LF in the drained stream is protocol
        extra data and refuses as BAD_REQUEST regardless of how the
        bytes were segmented across recv calls; a clean EOF accepts
        immediately, and deadline expiry with LF seen and no extra
        byte also accepts (legacy clients that never half-close).
        """
        deadline = time.monotonic() + READ_DEADLINE_S
        buf = bytearray()
        lf_seen = False
        extra = False
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                if lf_seen and not extra:
                    return bytes(buf), None
                return None, "BAD_REQUEST"
            sock.settimeout(remaining)
            try:
                chunk = sock.recv(16384)
            except socket.timeout:
                if lf_seen and not extra:
                    return bytes(buf), None
                return None, "BAD_REQUEST"
            except OSError:
                return None, "BAD_REQUEST"
            if not chunk:  # EOF: definitive end of the byte stream
                if not lf_seen:
                    return None, "BAD_REQUEST"
                if extra:
                    return None, "BAD_REQUEST"
                return bytes(buf), None
            if not lf_seen:
                idx = chunk.find(b"\n")
                if idx >= 0:
                    total = len(buf) + idx + 1
                    if total > MAX_REQUEST_BYTES:
                        return None, "FRAME_TOO_LARGE"
                    buf.extend(chunk[:idx + 1])
                    lf_seen = True
                    if idx != len(chunk) - 1:
                        extra = True
                    continue
                buf.extend(chunk)
                if len(buf) > MAX_REQUEST_BYTES:
                    return None, "FRAME_TOO_LARGE"
            else:
                extra = True
                # keep draining to EOF/deadline so the decision is made
                # on the whole stream, not on this chunk's boundaries

    def _parse_request(self, raw: bytes):
        """Returns (request_id_for_response, normalized dict|None, error|None)."""
        try:
            _check_no_surrogates(_strict_json_loads(raw))
            req = _strict_json_loads(raw)
        except Exception:
            return None, None, "BAD_REQUEST"
        rid = req.get("id") if isinstance(req, dict) else None
        response_id = rid if isinstance(rid, str) and _ID_RE.match(rid) else None
        try:
            if not isinstance(req, dict):
                raise Refusal("BAD_REQUEST")
            op = req.get("op")
            if op not in ("submit", "status", "cancel"):
                raise Refusal("BAD_REQUEST")
            allowed = {"schema", "id", "op", "project_id", "credential"}
            allowed |= {"source"} if op == "submit" else {"task_id"}
            if set(req) != allowed:
                raise Refusal("BAD_REQUEST")
            if req["schema"] != REQUEST_SCHEMA or response_id is None:
                raise Refusal("BAD_REQUEST")
            if not isinstance(req["project_id"], str) or not req["project_id"] \
                    or len(req["project_id"]) > 128 \
                    or any(ord(c) < 32 for c in req["project_id"]):
                raise Refusal("BAD_REQUEST")
            if not isinstance(req["credential"], str) or not req["credential"] \
                    or len(req["credential"]) > 1024:
                raise Refusal("BAD_REQUEST")
            if op == "submit":
                if not isinstance(req["source"], str):
                    raise Refusal("BAD_REQUEST")
                if len(req["source"].encode("utf-8")) > MAX_SOURCE_BYTES:
                    raise Refusal("FRAME_TOO_LARGE")
            else:
                if not isinstance(req["task_id"], str) or not _TASK_RE.match(req["task_id"]):
                    raise Refusal("BAD_REQUEST")
        except Refusal as exc:
            return response_id, None, exc.code
        except UnicodeEncodeError:
            return response_id, None, "BAD_REQUEST"
        return response_id, req, None

    def _response_bytes(self, request_id, status, error, result) -> bytes:
        payload = {"schema": RESPONSE_SCHEMA, "id": request_id,
                   "status": status, "error": error, "result": result}
        data = receipt_mod.canonical_bytes(payload) + b"\n"
        if len(data) > MAX_RESPONSE_BYTES and isinstance(result, dict):
            trimmed = dict(result)
            trimmed["result"] = None
            payload["result"] = trimmed
            data = receipt_mod.canonical_bytes(payload) + b"\n"
        return data

    def _send(self, sock: socket.socket, data: bytes) -> bool:
        try:
            sock.settimeout(WRITE_DEADLINE_S)
            sock.sendall(data)
            return True
        except OSError:
            return False

    def _handle_client(self, sock: socket.socket) -> None:
        with self._client_lock:
            self._client_socks.add(sock)
        try:
            raw, frame_error = self._read_frame(sock)
            if frame_error is not None:
                with self.lock:
                    rejected = self._reject(frame_error)
                self._send(sock, self._response_bytes(None, None, rejected.code, None))
                return
            response_id, req, parse_error = self._parse_request(raw)
            if parse_error is not None:
                with self.lock:
                    rejected = self._reject(parse_error)
                self._send(sock, self._response_bytes(response_id, None, rejected.code, None))
                return
            try:
                principal = self.config.authenticate(req["credential"], req["project_id"])
                if principal is None:
                    raise self._reject("DENIED")
                if req["op"] == "submit":
                    view = self.submit(principal, req["project_id"], req["id"], req["source"])
                elif req["op"] == "status":
                    view = self.status(principal, req["project_id"], req["task_id"])
                else:
                    view = self.cancel(principal, req["project_id"], req["task_id"])
            except Refusal as exc:
                self._send(sock, self._response_bytes(response_id, None, exc.code, None))
                return
            self._send(sock, self._response_bytes(response_id, view["state"], None, view))
        finally:
            with self._client_lock:
                self._client_socks.discard(sock)
            try:
                sock.close()
            except OSError:
                pass
            self._conn_sem.release()

    # ------------------------------------------------------------------ serve
    def serve(self) -> int:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.state_dir, 0o700)
        lock_path = self.state_dir / "supervisor.lock"
        lock_fh = open(lock_path, "a+")
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print(json.dumps({"status": "REFUSED", "error": "SUPERVISOR_BUSY"},
                             sort_keys=True), file=sys.stderr, flush=True)
            lock_fh.close()
            return 2
        old_handlers = {}
        is_main = threading.current_thread() is threading.main_thread()

        def on_signal(_signum, _frame):
            if self.shutdown_started is None:
                self.shutdown_started = time.monotonic()
            self.stop_event.set()

        try:
            self._init_db()
            with self.lock:
                try:
                    self._recover_interrupted()
                except StorageError:
                    print(json.dumps({"status": "REFUSED", "error": "STORAGE_UNAVAILABLE"},
                                     sort_keys=True), file=sys.stderr, flush=True)
                    return 2
                conn = self._connect()
                try:
                    counts = conn.execute(
                        "SELECT state, COUNT(*) FROM tasks GROUP BY state").fetchall()
                finally:
                    conn.close()
                by_state = {r[0]: r[1] for r in counts}
                self.metrics["admitted_total"] = sum(by_state.values())
                self.metrics["finished_total"] = by_state.get("FINISHED", 0)
                self.metrics["failed_total"] = by_state.get("FAILED", 0)
                self.metrics["canceled_total"] = by_state.get("CANCELED", 0)
                self.metrics["timeout_total"] = by_state.get("TIMEOUT", 0)
            self.purge_expired(force=True)
            if self.socket_path.exists():
                existing = self.socket_path.stat()
                if not stat.S_ISSOCK(existing.st_mode):
                    # a regular file/directory is never ours to remove
                    print(json.dumps({"status": "REFUSED", "error": "PATH_OCCUPIED"},
                                     sort_keys=True), file=sys.stderr, flush=True)
                    return 2
                # A live listener owns the path. A refused probe is NOT
                # enough to remove it: only a residual socket whose
                # (device, inode) matches this state dir's own owner
                # record (written at bind by the previous holder of
                # this same state) may be reclaimed.
                probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                try:
                    probe.connect(str(self.socket_path))
                except OSError:
                    owner = self._read_owner_record()
                    if owner == (existing.st_dev, existing.st_ino):
                        self.socket_path.unlink()
                    else:
                        print(json.dumps(
                            {"status": "REFUSED", "error": "SOCKET_OWNERSHIP_UNKNOWN"},
                            sort_keys=True), file=sys.stderr, flush=True)
                        return 2
                else:
                    print(json.dumps({"status": "REFUSED", "error": "SOCKET_IN_USE"},
                                     sort_keys=True), file=sys.stderr, flush=True)
                    return 2
                finally:
                    try:
                        probe.close()
                    except OSError:
                        pass
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(str(self.socket_path))
            os.chmod(self.socket_path, 0o600)
            bound = self.socket_path.stat()
            self._socket_identity = (bound.st_dev, bound.st_ino)
            self._socket_acquired = True
            self._write_owner_record()
            listener.settimeout(0.2)
            listener.listen(32)
            self._listener = listener
            if is_main:
                for sig in (signal.SIGTERM, signal.SIGINT):
                    old_handlers[sig] = signal.signal(sig, on_signal)
            for _ in range(MAX_ACTIVE):
                t = threading.Thread(target=self._runner_loop, daemon=True)
                t.start()
                self._runners.append(t)
            self._maintenance_thread = threading.Thread(
                target=self._maintenance_loop, daemon=True)
            self._maintenance_thread.start()
            with self.lock:
                self._write_metrics_snapshot()
            print(json.dumps({"status": "SERVING", "socket": str(self.socket_path),
                              "state_dir": str(self.state_dir),
                              "key_id": self.config.key_id}, sort_keys=True), flush=True)
            self._accept_loop(listener)
            return 0
        finally:
            self._shutdown()
            for sig, handler in old_handlers.items():
                try:
                    signal.signal(sig, handler)
                except (ValueError, OSError):
                    pass
            try:
                lock_fh.close()
            except OSError:
                pass

    def _owner_record_path(self) -> Path:
        return self.state_dir / "supervisor.owner.json"

    def _write_owner_record(self) -> None:
        if self._socket_identity is None:
            return
        record = {
            "schema": "axiom.verify-service.owner.v1",
            "socket_dev": self._socket_identity[0],
            "socket_ino": self._socket_identity[1],
            "pid": os.getpid(),
        }
        path = self._owner_record_path()
        tmp = self.state_dir / f".owner-{os.getpid()}.tmp"
        tmp.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        os.chmod(path, 0o600)

    def _read_owner_record(self) -> Optional[Tuple[int, int]]:
        try:
            record = json.loads(self._owner_record_path().read_text(encoding="utf-8"))
            return (int(record["socket_dev"]), int(record["socket_ino"]))
        except Exception:
            return None

    def _maintenance_loop(self) -> None:
        """Idle retention: expire RAM results and durable rows by clock,
        with no new requests required."""
        while not self.stop_event.wait(timeout=0.25):
            try:
                self.purge_expired()
            except Exception as exc:
                self._maintenance_log(
                    {"event": "maintenance_failed", "error": type(exc).__name__})

    def _accept_loop(self, listener: socket.socket) -> None:
        while not self.stop_event.is_set():
            try:
                conn, _addr = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if self.stop_event.is_set():
                conn.close()
                break
            if not self._conn_sem.acquire(blocking=False):
                with self.lock:
                    self.metrics["connections_rejected_total"] += 1
                    self._conn_reject_events.append((time.time(),))
                try:
                    conn.close()
                except OSError:
                    pass
                continue
            t = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
            t.start()

    def _shutdown(self) -> None:
        if self.shutdown_started is None:
            self.shutdown_started = time.monotonic()
        self.stop_event.set()
        with self.cond:
            for task in list(self.tasks.values()):
                if task.state == "QUEUED":
                    try:
                        self._finish_locked(task, "CANCELED", "SHUTDOWN")
                    except StorageError:
                        # durable state remains QUEUED; restart recovery
                        # will terminate it as INTERRUPTED, never rerun it
                        self._maintenance_log(
                            {"event": "shutdown_persist_failed",
                             "error": "StorageError"})
                elif task.state == "RUNNING":
                    task.shutdown_requested = True
            self.cond.notify_all()
        deadline = max(self.shutdown_started + SHUTDOWN_BUDGET_S - 0.2, time.monotonic() + 0.2)
        for t in [*self._runners, self._maintenance_thread]:
            if t is None:
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            t.join(timeout=remaining)
        with self._client_lock:
            socks = list(self._client_socks)
        for s in socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if self._listener is not None:
            try:
                self._listener.close()
            except OSError:
                pass
        try:
            # cleanup releases only the socket this instance acquired,
            # identified by (device, inode) recorded at bind time
            if self._socket_acquired and self._socket_identity is not None \
                    and self.socket_path.exists():
                current = self.socket_path.stat()
                if (current.st_dev, current.st_ino) == self._socket_identity:
                    self.socket_path.unlink()
            if self._socket_acquired \
                    and self._read_owner_record() == self._socket_identity:
                self._owner_record_path().unlink()
        except OSError:
            pass
        with self.lock:
            self._write_metrics_snapshot()


def serve_main(config_path, socket_path, state_dir, *, _worker_module=None,
               _test_barrier_dir=None, _disable_purge=False, _window_clock=None,
               _deadline_s=None, _result_ttl_s=None) -> int:
    try:
        config = load_config(config_path)
    except ServiceError as exc:
        print(json.dumps({"status": "REFUSED", "error": exc.code}, sort_keys=True),
              file=sys.stderr, flush=True)
        return 2
    supervisor = Supervisor(
        config, Path(state_dir), Path(socket_path),
        worker_module=_worker_module or "axiomc.verify_service_worker",
        test_barrier_dir=_test_barrier_dir,
        disable_purge=_disable_purge, window_clock=_window_clock,
        deadline_s=GLOBAL_DEADLINE_S if _deadline_s is None else _deadline_s,
        result_ttl_s=RESULT_MEMORY_TTL_S if _result_ttl_s is None else _result_ttl_s)
    return supervisor.serve()


def verify_receipt_main(receipt_path, public_key_path) -> int:
    try:
        receipt = _strict_json_loads(Path(receipt_path).read_bytes())
        public_key = receipt_mod.load_public_key_bytes(Path(public_key_path).read_bytes())
        payload = receipt_mod.validate_receipt(receipt, public_key)
    except receipt_mod.ReceiptError as exc:
        print(json.dumps({"valid": False, "error": exc.code}, sort_keys=True))
        return 2
    except Exception as exc:
        print(json.dumps({"valid": False, "error": f"UNREADABLE:{type(exc).__name__}"},
                         sort_keys=True))
        return 2
    print(json.dumps({
        "valid": True,
        "key_id": payload["key_id"],
        "task_id": payload["task_id"],
        "request_id": payload["request_id"],
        "principal_id": payload["principal_id"],
        "project_id": payload["project_id"],
        "kind": payload["kind"],
        "state": payload["state"],
        "source_sha256": payload["source_sha256"],
        "config_sha256": payload["config_sha256"],
        "result_sha256": payload["result_sha256"],
    }, sort_keys=True, ensure_ascii=False))
    return 0
