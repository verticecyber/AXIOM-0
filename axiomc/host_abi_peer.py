"""Reference peer process for the F41 host ABI pilot.

Spawned by the supervisor over a socketpair(AF_UNIX, SOCK_STREAM); one
peer session per active worker. The peer persists material effects in
its own SQLite database (WAL, synchronous=FULL) BEFORE confirming EMIT,
deduplicates EMIT by business key, and answers LOOKUP by identity in
reconcilable mode. In opaque mode it records every emission separately
and answers LOOKUP with UNSUPPORTED (no lookup/idempotency offering).

Harness-only behaviours are selected by environment variables (never by
ABI fields): AXIOM_HOST_PEER_REJECT_ALL, AXIOM_HOST_PEER_CORRUPT_ACK,
AXIOM_HOST_PEER_DROP, AXIOM_HOST_PEER_SLEEP_MS, AXIOM_HOST_PEER_ALLOC_MIB,
AXIOM_HOST_PEER_BARRIER_DIR (hold each EMIT reply until a release file
appears; used by the gate's deterministic barriers).
"""
import argparse
import hashlib
import json
import os
import re
import resource
import sqlite3
import sys
import time
import http.client
import urllib.parse
from pathlib import Path

from .host_abi_ndjson import (FRAME_LIMIT_BYTES, FrameReader, NdjsonError,
                              canonical_bytes, is_int, strict_parse, valid_id_or_key,
                              write_frame)

PEER_REQUEST_SCHEMA = "axiom.host.peer.request.v1"
PEER_REPLY_SCHEMA = "axiom.host.peer.reply.v1"
PEER_USER_VERSION = 2


def _log(msg: str) -> None:
    print(f"host_abi_peer[{os.getpid()}] {msg}", file=sys.stderr, flush=True)


def _effect_id(key: str, request_sha256: str) -> str:
    digest = hashlib.sha256(f"{key}\n{request_sha256}".encode("utf-8")).hexdigest()
    return "eff-" + digest[:32]


class PeerDb:
    def __init__(self, path: str, mode: str):
        self.path = path
        self.conn = sqlite3.connect(path, timeout=30.0, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=FULL")
        # The schema decision is taken inside the write transaction:
        # BEGIN IMMEDIATE serializes concurrent openers, and the
        # version is re-read after acquiring the write lock, so a peer
        # that waited behind a concurrent migration observes the
        # promoted schema instead of re-running its steps.
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            if version in (0, 1):
                self._require_existing_layout(version)
            if version == 0:
                self._create_v2_tables()
                self._record_meta(mode)
                self.conn.execute(f"PRAGMA user_version={PEER_USER_VERSION}")
                self._validate_v2_layout()
            elif version == 1:
                self._migrate_v1_to_v2(mode)
                self._validate_v2_layout()
            elif version == PEER_USER_VERSION:
                self._validate_v2_layout()
            else:
                raise RuntimeError(f"unsupported peer schema version: {version}")
            self._pause_before_commit()
            self.conn.execute("COMMIT")
        except BaseException as exc:
            try:
                self.conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if isinstance(exc, sqlite3.Error) and any(
                    s in str(exc) for s in ("no such column", "already exists",
                                            "no such table", "duplicate column",
                                            "has no column",
                                            "UNIQUE constraint failed",
                                            "NOT NULL constraint failed",
                                            "CHECK constraint failed")):
                raise RuntimeError(f"peer schema incompatible: {exc}") from exc
            raise
        self.mode = mode

    def _create_v2_tables(self) -> None:
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS effects ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL,"
            " request_sha256 TEXT NOT NULL, amount INTEGER NOT NULL,"
            " effect_id TEXT NOT NULL UNIQUE)")
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS effects_by_key ON effects(key)")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS emissions ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL,"
            " request_sha256 TEXT NOT NULL, amount INTEGER NOT NULL,"
            " op TEXT NOT NULL, result_status TEXT NOT NULL)")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS meta ("
            " id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT NOT NULL)")

    def _has_global_unique(self, table: str, column: str) -> bool:
        """True iff a persisted unique, non-partial index over exactly
        [column] exists. Partial, composite or expression indexes do
        not prove global uniqueness of the column."""
        quoted_table = '"' + table.replace('"', '""') + '"'
        for idx in self.conn.execute(
                f"PRAGMA index_list({quoted_table})").fetchall():
            if idx[2] and not idx[4]:
                quoted = '"' + str(idx[1]).replace('"', '""') + '"'
                idx_cols = [r[2] for r in self.conn.execute(
                    f"PRAGMA index_info({quoted})").fetchall()]
                if idx_cols == [column]:
                    return True
        return False

    def _validate_v2_layout(self) -> None:
        """Verify the persisted v2 layout the queries actually depend
        on: tables, exact columns with their declared types and
        NOT NULL constraints (amount must be INTEGER, or SQLite would
        hand back text for a protocol integer), primary keys and the
        persisted global uniqueness of effect_id. Anything else
        refuses startup without repairing or mutating stored data."""
        expected = {
            "effects": [("id", "INTEGER", 0), ("key", "TEXT", 1),
                        ("request_sha256", "TEXT", 1), ("amount", "INTEGER", 1),
                        ("effect_id", "TEXT", 1)],
            "emissions": [("id", "INTEGER", 0), ("key", "TEXT", 1),
                          ("request_sha256", "TEXT", 1), ("amount", "INTEGER", 1),
                          ("op", "TEXT", 1), ("result_status", "TEXT", 1)],
            "meta": [("id", "INTEGER", 0), ("mode", "TEXT", 1)],
        }
        tables = {r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for table, cols in expected.items():
            if table not in tables:
                raise RuntimeError(f"peer schema v2 table missing: {table}")
            info = self.conn.execute(f"PRAGMA table_info({table})").fetchall()
            actual = [(r[1], (r[2] or "").upper(), r[3], r[5]) for r in info]
            want = [(name, typ, notnull, 1 if name == "id" else 0)
                    for name, typ, notnull in cols]
            if actual != want:
                raise RuntimeError(
                    f"peer schema v2 layout incompatible: {table} columns"
                    f" {actual} != {want}")
        if not self._has_global_unique("effects", "effect_id"):
            raise RuntimeError(
                "peer schema v2 layout incompatible: effect_id uniqueness missing")

    def _require_existing_layout(self, version: int) -> None:
        """Refuse incompatible pre-existing layouts before any DDL:
        v0 creations are atomic (no tables may pre-exist), and a v1
        database must carry the v1 effects layout (plus compatible
        emissions/meta when present)."""
        tables = {r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

        def _cols(table):
            return [r[1] for r in self.conn.execute(
                f"PRAGMA table_info({table})").fetchall()]

        if version == 0:
            # v0 creation is atomic: initialize only over an empty user
            # schema. Any pre-existing user object (even unrelated)
            # refuses startup with data and version preserved.
            objects = [r[0] for r in self.conn.execute(
                "SELECT name FROM sqlite_master"
                " WHERE type IN ('table', 'view', 'trigger')"
                " AND substr(name, 1, 7) <> 'sqlite_'").fetchall()]
            if objects:
                raise RuntimeError(
                    f"peer schema v0 incompatible: unexpected user objects"
                    f" {sorted(objects)}")
        elif version == 1:
            if "effects" not in tables:
                raise RuntimeError("peer schema v1 incompatible: effects missing")
            if _cols("effects") != ["key", "request_sha256", "amount", "effect_id"]:
                raise RuntimeError("peer schema v1 incompatible: effects layout")
            pk = [r[1] for r in self.conn.execute(
                "PRAGMA table_info(effects)").fetchall() if r[5]]
            if pk != ["key"]:
                raise RuntimeError(
                    "peer schema v1 incompatible: effects key primary key")
            if not self._has_global_unique("effects", "effect_id"):
                raise RuntimeError(
                    "peer schema v1 incompatible: effect_id uniqueness missing")
            for table, want in (
                    ("emissions", ["id", "key", "request_sha256", "amount",
                                   "op", "result_status"]),
                    ("meta", ["id", "mode"])):
                if table in tables and _cols(table) != want:
                    raise RuntimeError(
                        f"peer schema v1 incompatible: {table} layout")

    def _record_meta(self, mode: str) -> None:
        self.conn.execute(
            "INSERT INTO meta(id, mode) VALUES(1, ?) "
            "ON CONFLICT(id) DO UPDATE SET mode=excluded.mode", (mode,))

    def _migrate_v1_to_v2(self, mode: str) -> None:
        # v1 -> v2: effects gain a surrogate id so the opaque profile
        # can record an independent material effect per emission
        # (no key deduplication); reconcilable keeps dedupe by key.
        self.conn.execute("ALTER TABLE effects RENAME TO effects_v1")
        self._create_v2_tables()
        self.conn.execute(
            "INSERT INTO effects(key, request_sha256, amount, effect_id)"
            " SELECT key, request_sha256, amount, effect_id FROM effects_v1")
        self.conn.execute("DROP TABLE effects_v1")
        self._record_meta(mode)
        self.conn.execute(f"PRAGMA user_version={PEER_USER_VERSION}")

    def _pause_before_commit(self) -> None:
        barrier_dir = os.environ.get("AXIOM_HOST_BARRIER_DIR")
        if not barrier_dir or not os.environ.get("AXIOM_HOST_PEER_PAUSE_MIGRATION"):
            return
        ready = os.path.join(barrier_dir, "peer-migration.ready")
        release = os.path.join(barrier_dir, "peer-migration.release")
        try:
            with open(ready, "w", encoding="utf-8") as fh:
                fh.write("ready\n")
        except OSError:
            pass
        deadline = time.monotonic() + 120.0
        while time.monotonic() < deadline:
            if os.path.exists(release):
                return
            time.sleep(0.005)

    def log_emission(self, op, key, request_sha256, amount, result_status):
        self.conn.execute(
            "INSERT INTO emissions(key, request_sha256, amount, op, result_status)"
            " VALUES(?, ?, ?, ?, ?)",
            (key, request_sha256, amount, op, result_status))

    def _latest_effect(self, key):
        return self.conn.execute(
            "SELECT request_sha256, amount, effect_id FROM effects WHERE key=?"
            " ORDER BY id DESC LIMIT 1", (key,)).fetchone()

    # ---------------------------------------------------------- HTTP mode
    # F44 dogfood: modes "http" (consultable fixture) and "http_opaque"
    # drive the operator's loopback fixture instead of inventing the
    # effect locally. The fixture config (base URL + profile) comes
    # from AXIOM_F44_HTTP_CONFIG, a frozen operator file; the profile
    # must match the mode. Effects are still persisted in this peer
    # DB before any APPLIED reply, and every attempt is logged.
    def _http_cfg(self):
        raw = os.environ.get("AXIOM_F44_HTTP_CONFIG")
        if raw is None:
            raise OSError("HTTP fixture configuration required")
        cfg = strict_parse(Path(raw).read_bytes())
        expected = "consultable" if self.mode == "http" else "opaque"
        if set(cfg) != {"base_url", "profile"} or cfg["profile"] != expected:
            raise OSError("HTTP fixture profile mismatch")
        base = cfg["base_url"]
        if not isinstance(base, str) or re.fullmatch(
                r"http://127[.]0[.]0[.]1:[0-9]{1,5}/v1", base) is None:
            raise OSError("HTTP fixture must use configured loopback port")
        port = urllib.parse.urlsplit(base).port
        if not port:
            raise OSError("HTTP fixture port required")
        return port

    def _http_json(self, method, path, body=None):
        try:
            port = self._http_cfg()
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
            try:
                conn.request(method, "/v1" + path,
                             body=canonical_bytes(body) if body is not None else None,
                             headers={"Content-Type": "application/json", "Connection": "close"})
                with conn.getresponse() as response:
                    data = response.read(FRAME_LIMIT_BYTES + 1)
                    if len(data) > FRAME_LIMIT_BYTES:
                        raise OSError("HTTP fixture reply exceeds frame limit")
                    return response.status, strict_parse(data)
            finally:
                conn.close()
        except (http.client.HTTPException, ValueError) as exc:
            raise OSError("invalid HTTP fixture exchange") from exc

    @staticmethod
    def _http_effect(resp, key, request_sha256, amount):
        effect_id = resp.get("effect_id")
        if (set(resp) != {"operation_key", "amount", "request_sha256", "effect_id", "digest"}
                or resp["operation_key"] != key or type(resp["amount"]) is not int
                or resp["amount"] != amount or resp["request_sha256"] != request_sha256
                or not valid_id_or_key(effect_id)):
            raise OSError("HTTP effect identity mismatch")
        identity = {"key": key, "amount": amount,
                    "request_sha256": request_sha256, "effect_id": effect_id}
        if resp["digest"] != hashlib.sha256(canonical_bytes(identity)[:-1]).hexdigest():
            raise OSError("HTTP effect digest mismatch")
        return effect_id

    def _emit_http(self, key, request_sha256, amount):
        self.log_emission("EMIT", key, request_sha256, amount, "STARTED")
        status, resp = self._http_json("POST", "/record", {
            "operation_key": key, "amount": amount, "request_sha256": request_sha256})
        if (status, resp) in ((409, {"error": "KEY_CONFLICT"}),
                              (423, {"error": "EFFECT_DISABLED"})):
            return "REJECTED", None
        if status != 200:
            raise OSError("HTTP effect outcome unknown")
        effect_id = self._http_effect(resp, key, request_sha256, amount)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            self.conn.execute(
                "INSERT INTO effects(key, request_sha256, amount, effect_id)"
                " VALUES(?, ?, ?, ?)", (key, request_sha256, amount, effect_id))
        return "APPLIED", effect_id

    def _lookup_http(self, key, request_sha256, amount):
        quoted = urllib.parse.quote(key, safe="")
        status, resp = self._http_json("GET", f"/record/{quoted}")
        if status == 404 and resp == {"error": "NOT_FOUND"}:
            self.log_emission("LOOKUP", key, request_sha256, amount, "NOT_FOUND")
            return "NOT_FOUND", None
        if status != 200:
            raise OSError("HTTP lookup outcome unknown")
        effect_id = self._http_effect(resp, key, request_sha256, amount)
        self.log_emission("LOOKUP", key, request_sha256, amount, "FOUND")
        return "FOUND", effect_id

    def emit(self, key, request_sha256, amount):
        """Persist a material effect before any reply.

        The dedupe decision and the write share one BEGIN IMMEDIATE
        transaction: after acquiring the write lock the persisted key
        is examined, so concurrent reconcilable EMITs converge on a
        single effect. Opaque has no lookup/idempotency offering:
        every deliberate EMIT records an independent material effect
        with its own identity. Each received attempt is logged with
        its outcome. Returns (status, effect_id_or_None)."""
        if self.mode in ("http", "http_opaque"):
            return self._emit_http(key, request_sha256, amount)
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            if self.mode == "reconcilable":
                row = self._latest_effect(key)
                if row is not None:
                    if row["request_sha256"] == request_sha256 and row["amount"] == amount:
                        self.conn.execute(
                            "INSERT INTO emissions(key, request_sha256, amount, op,"
                            " result_status) VALUES(?, ?, ?, 'EMIT', 'APPLIED')",
                            (key, request_sha256, amount))
                        self.conn.execute("COMMIT")
                        return "APPLIED", row["effect_id"]
                    self.conn.execute(
                        "INSERT INTO emissions(key, request_sha256, amount, op,"
                        " result_status) VALUES(?, ?, ?, 'EMIT', 'REJECTED')",
                        (key, request_sha256, amount))
                    self.conn.execute("COMMIT")
                    return "REJECTED", None
            cur = self.conn.execute(
                "INSERT INTO emissions(key, request_sha256, amount, op, result_status)"
                " VALUES(?, ?, ?, 'EMIT', 'APPLIED')",
                (key, request_sha256, amount))
            emission_id = cur.lastrowid
            digest = hashlib.sha256(
                f"{key}\n{request_sha256}\n{emission_id}".encode("utf-8")).hexdigest()
            effect_id = "eff-" + digest[:32]
            self.conn.execute(
                "INSERT INTO effects(key, request_sha256, amount, effect_id)"
                " VALUES(?, ?, ?, ?)", (key, request_sha256, amount, effect_id))
            self.conn.execute("COMMIT")
        except BaseException:
            try:
                self.conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        return "APPLIED", effect_id

    def lookup(self, key, request_sha256, amount):
        if self.mode == "http_opaque":
            self.log_emission("LOOKUP", key, request_sha256, amount, "UNSUPPORTED")
            return "UNSUPPORTED", None
        if self.mode == "http":
            return self._lookup_http(key, request_sha256, amount)
        if self.mode == "opaque":
            self.log_emission("LOOKUP", key, request_sha256, amount, "UNSUPPORTED")
            return "UNSUPPORTED", None
        row = self._latest_effect(key)
        if row is None:
            self.log_emission("LOOKUP", key, request_sha256, amount, "NOT_FOUND")
            return "NOT_FOUND", None
        if row["request_sha256"] == request_sha256 and row["amount"] == amount:
            self.log_emission("LOOKUP", key, request_sha256, amount, "FOUND")
            return "FOUND", row["effect_id"]
        self.log_emission("LOOKUP", key, request_sha256, amount, "REJECTED")
        return "REJECTED", None


def _barrier_hold(key: str) -> None:
    barrier_dir = os.environ.get("AXIOM_HOST_PEER_BARRIER_DIR")
    if not barrier_dir:
        return
    keys_env = os.environ.get("AXIOM_HOST_PEER_BARRIER_KEYS", "")
    wanted = {k for k in keys_env.split(",") if k}
    if wanted and key not in wanted:
        return
    arrived = os.path.join(barrier_dir, f"peer-emit-{key}.arrived")
    release = os.path.join(barrier_dir, f"peer-emit-{key}.release")
    try:
        with open(arrived, "w", encoding="utf-8") as fh:
            fh.write("arrived\n")
    except OSError:
        pass
    deadline = time.monotonic() + 120.0
    while time.monotonic() < deadline:
        if os.path.exists(release):
            return
        time.sleep(0.005)


def _validate_request(obj):
    if set(obj) != {"schema", "id", "op", "key", "amount", "request_sha256"}:
        raise NdjsonError("peer request keys invalid")
    if obj["schema"] != PEER_REQUEST_SCHEMA:
        raise NdjsonError("peer request schema invalid")
    if not valid_id_or_key(obj["id"]) or not valid_id_or_key(obj["key"]):
        raise NdjsonError("peer request id/key invalid")
    if obj["op"] not in ("EMIT", "LOOKUP"):
        raise NdjsonError("peer request op invalid")
    if not is_int(obj["amount"]) or not 1 <= obj["amount"] <= 1000000:
        raise NdjsonError("peer request amount invalid")
    sha = obj["request_sha256"]
    if type(sha) is not str or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise NdjsonError("peer request_sha256 invalid")
    return obj


def _send_reply(fd, reply, fragment_ms: int) -> None:
    """Write one reply frame, optionally fragmented in 5-byte pieces
    with per-piece delays (harness knob AXIOM_HOST_PEER_FRAGMENT_MS;
    the supervisor-side absolute deadline must still govern)."""
    if not fragment_ms:
        write_frame(fd, reply)
        return
    data = canonical_bytes(reply)
    for i in range(0, len(data), 5):
        os.write(fd, data[i:i + 5])
        if i + 5 < len(data):
            time.sleep(fragment_ms / 1000.0)


def _reply(req, status, effect_id):
    return {"schema": PEER_REPLY_SCHEMA, "id": req["id"], "status": status,
            "key": req["key"], "amount": req["amount"],
            "request_sha256": req["request_sha256"], "effect_id": effect_id}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="axiom host peer")
    ap.add_argument("--db", required=True)
    ap.add_argument("--mode", choices=["reconcilable", "opaque", "http", "http_opaque"], required=True)
    ap.add_argument("--fd", type=int, required=True)
    ap.add_argument("--ready-fd", type=int, default=-1)
    ap.add_argument("--rlimit-as", type=int, default=268435456)
    args = ap.parse_args(argv)

    resource.setrlimit(resource.RLIMIT_AS, (args.rlimit_as, args.rlimit_as))
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    try:
        db = PeerDb(args.db, args.mode)
    except RuntimeError as exc:
        _log(f"schema refusal: {exc}")
        return 2
    if args.mode in ("http", "http_opaque"):
        try:
            db._http_cfg()
        except (OSError, ValueError) as exc:
            _log(f"fixture refusal: {exc}")
            return 2
    if args.ready_fd >= 0:
        os.write(args.ready_fd, b"R")
        os.close(args.ready_fd)
    _log(f"ready mode={args.mode} rlimit_as_soft={soft} rlimit_as_hard={hard}")
    reader = FrameReader.from_fd(args.fd)
    reject_all = bool(os.environ.get("AXIOM_HOST_PEER_REJECT_ALL"))
    corrupt_ack = bool(os.environ.get("AXIOM_HOST_PEER_CORRUPT_ACK"))
    corrupt_bool = bool(os.environ.get("AXIOM_HOST_PEER_CORRUPT_ACK_BOOL"))
    corrupt_float = bool(os.environ.get("AXIOM_HOST_PEER_CORRUPT_ACK_FLOAT"))
    drop = bool(os.environ.get("AXIOM_HOST_PEER_DROP"))
    fragment_ms = int(os.environ.get("AXIOM_HOST_PEER_FRAGMENT_MS", "0") or "0")
    sleep_ms = int(os.environ.get("AXIOM_HOST_PEER_SLEEP_MS", "0") or "0")
    alloc_mib = int(os.environ.get("AXIOM_HOST_PEER_ALLOC_MIB", "0") or "0")
    while True:
        kind, payload = reader.next_frame()
        if kind == "eof":
            return 0
        if kind != "frame":
            _log(f"protocol frame anomaly: {kind}")
            return 2
        try:
            req = _validate_request(strict_parse(payload))
        except NdjsonError as exc:
            _log(f"invalid peer request: {exc}")
            return 2
        try:
            if req["op"] == "EMIT":
                if alloc_mib:
                    try:
                        _blob = bytearray(alloc_mib * 1024 * 1024)
                        del _blob
                    except MemoryError:
                        db.log_emission("EMIT", req["key"], req["request_sha256"],
                                        req["amount"], "REJECTED")
                        _send_reply(args.fd, _reply(req, "REJECTED", None), fragment_ms)
                        continue
                if sleep_ms:
                    time.sleep(sleep_ms / 1000.0)
                if drop:
                    db.log_emission("EMIT", req["key"], req["request_sha256"],
                                    req["amount"], "DROPPED")
                    continue
                if reject_all:
                    db.log_emission("EMIT", req["key"], req["request_sha256"],
                                    req["amount"], "REJECTED")
                    _send_reply(args.fd, _reply(req, "REJECTED", None), fragment_ms)
                    continue
                status, effect_id = db.emit(req["key"], req["request_sha256"], req["amount"])
                _barrier_hold(req["key"])
                reply = _reply(req, status, effect_id)
                if corrupt_ack and status == "APPLIED":
                    reply["request_sha256"] = hashlib.sha256(b"corrupt-ack").hexdigest()
                if corrupt_bool and status == "APPLIED":
                    reply["amount"] = True
                if corrupt_float and status == "APPLIED":
                    reply["amount"] = float(req["amount"])
                _send_reply(args.fd, reply, fragment_ms)
            else:  # LOOKUP
                status, effect_id = db.lookup(req["key"], req["request_sha256"], req["amount"])
                reply = _reply(req, status, effect_id)
                if corrupt_bool and status == "FOUND":
                    reply["amount"] = True
                if corrupt_float and status == "FOUND":
                    reply["amount"] = float(req["amount"])
                write_frame(args.fd, reply)
        except BrokenPipeError:
            return 0
        except OSError as exc:
            _log(f"peer io failure: {exc}")
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
