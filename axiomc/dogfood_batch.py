"""Phase 44 pilot B: durable batch processor with real migration.

NDJSON ingest into a SQLite store (v1: facts + global aggregates;
v2 adds per-batch aggregates), where counting/summing/domain
decisions come from pure capsules in the F40 workspace snapshot
active in the given workspace root. Identity is (batch_id,
sequence); identical re-entry is an idempotent duplicate, the same
identity with different canonical bytes refuses. Each row commits
fact + aggregate + cursor in one short transaction, so a resume
after commit-but-before-ack reads the durable end and materializes
nothing new.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path
import os
from typing import Any, Dict, List, Optional, Tuple

FRAME_MAX = 16_384
_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
STORE_SCHEMA_V1 = "axiom.dogfood.batch.store.v1"
REPORT_SCHEMA = "axiom.dogfood.batch.report.v1"

_PACKAGES = (
    ("batch_authorize", "fubu44-batch-authorize.ax", "fubu44-batch-authorize-package.json", "batch_authorize.ax"),
    ("batch_count", "fubu44-batch-count.ax", "fubu44-batch-count-package.json", "batch_count.ax"),
    ("batch_sum", "fubu44-batch-sum.ax", "fubu44-batch-sum-package.json", "batch_sum.ax"),
)
_POLICY_DIGEST = {"version": 1, "caps": {},
                  "gate": {"min_confidence_bps": 9500, "required_bounds": []}}


class BatchRefusal(Exception):
    def __init__(self, code: str, **extra):
        super().__init__(code)
        self.code = code
        self.extra = extra


def _strict_loads(raw: bytes) -> Any:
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


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _data_bytes(name: str) -> bytes:
    return (Path(__file__).resolve().parent / "data" / name).read_bytes()


# ------------------------------------------------------------- workspace
def materialize_batch_workspace(root: Path) -> Dict[str, Any]:
    """Publish/lock/build/bootstrap the batch capsules workspace."""
    from . import workspace as ws

    root = Path(root)
    wsroot = root / "ws"
    registry = root / "registry"
    wsroot.mkdir(parents=True, exist_ok=True)
    registry.mkdir(parents=True, exist_ok=True)
    policy_path = root / "policy.json"
    if not policy_path.exists():
        policy_path.write_text(json.dumps(_POLICY_DIGEST, indent=2) + "\n", encoding="utf-8")
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    for pkg_name, ax_file, pkg_file, src_name in _PACKAGES:
        pkg_dir = root / "pkgs" / pkg_name
        pkg_dir.mkdir(parents=True, exist_ok=True)
        (pkg_dir / src_name).write_bytes(_data_bytes(ax_file))
        (pkg_dir / "package.json").write_bytes(_data_bytes(pkg_file))
        result, rc = ws.op_publish(str(wsroot), str(pkg_dir / "package.json"),
                                   str(registry), str(policy_path))
        if rc != 0:
            raise BatchRefusal("WORKSPACE_PUBLISH_FAILED", status=result.get("status"))
    manifest = {"schema": ws.SCHEMA_WORKSPACE,
                "roots": [{"name": n, "version": "1.0.0"} for n, *_ in _PACKAGES],
                "policy_sha256": policy_sha}
    mpath = root / "manifest.json"
    mpath.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    lock_path = root / "workspace.lock.json"
    result, rc = ws.op_lock(str(wsroot), str(mpath), str(registry),
                            str(policy_path), str(lock_path))
    if rc != 0:
        raise BatchRefusal("WORKSPACE_LOCK_FAILED", status=result.get("status"))
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    result, rc = ws.op_build(str(wsroot), str(lock_path), True, str(policy_path))
    if rc != 0:
        raise BatchRefusal("WORKSPACE_BUILD_FAILED", status=result.get("status"))
    snap = result["result"]["snapshot_sha256"]
    cases = [
        {"target": "batch_authorize@1.0.0:authorize", "input": [10], "expected": 10, "kind": "reference"},
        {"target": "batch_count@1.0.0:delta", "input": [0, 0], "expected": 1, "kind": "reference"},
        {"target": "batch_count@1.0.0:delta", "input": [1, 0], "expected": 0, "kind": "regression"},
        {"target": "batch_sum@1.0.0:add", "input": [3, 4], "expected": 7, "kind": "reference"},
    ]
    prop = {"schema": ws.SCHEMA_PROPOSAL, "expected_current": "none",
            "scope": "implementation_only", "operation": "bootstrap", "target": None,
            "candidate_lock_sha256": ws.obj_sha256(lock), "affected_callers": [],
            "cases": cases, "change": {"snapshot_sha256": snap}}
    auth = {"schema": ws.SCHEMA_AUTHORIZATION, "expected_current": "none",
            "proposal_sha256": ws.obj_sha256(prop),
            "allowed_scope": "implementation_only", "policy_sha256": policy_sha}
    ppath, apath, plan = root / "prop.json", root / "auth.json", root / "plan.json"
    ppath.write_text(json.dumps(prop, indent=2) + "\n", encoding="utf-8")
    apath.write_text(json.dumps(auth, indent=2) + "\n", encoding="utf-8")
    result, rc = ws.op_preview(str(wsroot), str(ppath), str(apath), str(policy_path), str(plan))
    if rc != 0:
        raise BatchRefusal("WORKSPACE_PREVIEW_FAILED", status=result.get("status"))
    result, rc = ws.op_apply(str(wsroot), str(plan), str(apath), str(policy_path), "none")
    if rc != 0:
        raise BatchRefusal("WORKSPACE_APPLY_FAILED", status=result.get("status"))
    return {"wsroot": str(wsroot), "policy": str(policy_path),
            "registry": str(registry), "snapshot": snap,
            "token": result["result"]["token"]}


def _verified_active_sources(workspace_root: Path, wanted: Dict[str, str]):
    """Read validated exports and their execution identity from one F40 snapshot."""
    from . import workspace
    from .lexer_parser import parse_l1

    root = workspace._Root(str(workspace_root))
    current = root.read_current()
    if current is None:
        raise ValueError("workspace has no active snapshot")
    snap_sha = current["snapshot_sha256"]
    snapshot = workspace._load_snapshot(root, snap_sha)
    workspace._accepted_chain(root, current)
    loaded = {}
    for binding in snapshot["artifact_bindings"]:
        name = binding["name"]
        if name not in wanted or name in loaded:
            raise ValueError("unexpected or duplicate package")
        directory = root.artifacts / binding["artifact_sha256"]
        manifest = workspace.strict_loads((directory / "manifest.json").read_bytes())
        relative, = manifest["sources"]
        node = manifest["exports"][wanted[name]]
        source = (directory / "sources" / relative).read_text(encoding="utf-8")
        loaded[name] = (parse_l1(source), node)
    if set(loaded) != set(wanted):
        raise ValueError("workspace exports missing")
    identity = {"snapshot_sha256": snap_sha, "lock_sha256": snapshot["lock_sha256"],
                "token": f"{current['generation']}:{snap_sha}"}
    return loaded, identity


def _active_capsules(workspace_root: Path):
    from .workspace import WorkspaceError

    try:
        return _verified_active_sources(workspace_root, {
            "batch_authorize": "authorize", "batch_count": "delta", "batch_sum": "add",
        })
    except (WorkspaceError, OSError, ValueError, KeyError) as exc:
        raise BatchRefusal("WORKSPACE_POLICY_MISMATCH") from exc


def _eval_capsule(loaded, args) -> int:
    from .semantic_oracle import eval_node

    prog, node = loaded
    tag, _err, val = eval_node(prog, node, list(args))
    if tag != 0:
        raise BatchRefusal("CAPSULE_EVAL_FAILED", node=node)
    return int(val)


# ----------------------------------------------------------------- store
_V1_DDL = """
CREATE TABLE facts (
  batch_id TEXT NOT NULL,
  sequence INTEGER NOT NULL,
  key TEXT NOT NULL,
  amount INTEGER NOT NULL,
  digest TEXT NOT NULL,
  snapshot_sha256 TEXT NOT NULL,
  lock_sha256 TEXT NOT NULL,
  PRIMARY KEY (batch_id, sequence)
);
CREATE TABLE batches (
  batch_id TEXT PRIMARY KEY,
  cursor INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE agg_global (
  key TEXT PRIMARY KEY,
  records INTEGER NOT NULL,
  sum_amount INTEGER NOT NULL
);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def _connect(store: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(store), timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=FULL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


_V2_DDL = ("CREATE TABLE agg_batch (batch_id TEXT NOT NULL, key TEXT NOT NULL,"
           " records INTEGER NOT NULL, sum_amount INTEGER NOT NULL,"
           " PRIMARY KEY (batch_id, key))")


def _schema_version(conn, *, initialize=False) -> int:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    objects = {tuple(row) for row in conn.execute(
        "SELECT type,name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'")}
    if version == 0 and initialize and not objects:
        for ddl in _V1_DDL.strip().split(";"):
            if ddl.strip():
                conn.execute(ddl)
        conn.execute("INSERT INTO meta VALUES('schema',?)", (STORE_SCHEMA_V1,))
        conn.execute("PRAGMA user_version=1")
        return 1
    expected = {"facts", "batches", "agg_global", "meta"}
    if version == 2:
        expected.add("agg_batch")
    if version not in (1, 2) or objects != {("table", name) for name in expected}:
        raise BatchRefusal("STORE_SCHEMA_INCOMPATIBLE", version=version)
    # Column order, declaration, NOT NULL and PK ordinals are used by
    # inserts, aggregate math, idempotent lookup and cursor recovery.
    signature = {
        "facts": [("batch_id", "TEXT", 1, 1), ("sequence", "INTEGER", 1, 2),
                  ("key", "TEXT", 1, 0), ("amount", "INTEGER", 1, 0),
                  ("digest", "TEXT", 1, 0), ("snapshot_sha256", "TEXT", 1, 0),
                  ("lock_sha256", "TEXT", 1, 0)],
        "batches": [("batch_id", "TEXT", 0, 1), ("cursor", "INTEGER", 1, 0)],
        "agg_global": [("key", "TEXT", 0, 1), ("records", "INTEGER", 1, 0),
                       ("sum_amount", "INTEGER", 1, 0)],
        "meta": [("key", "TEXT", 0, 1), ("value", "TEXT", 1, 0)],
        "agg_batch": [("batch_id", "TEXT", 1, 1), ("key", "TEXT", 1, 2),
                      ("records", "INTEGER", 1, 0), ("sum_amount", "INTEGER", 1, 0)],
    }
    for name in expected:
        columns = [(row[1], row[2], row[3], row[5])
                   for row in conn.execute(f"PRAGMA table_info({name})")]
        if columns != signature[name]:
            raise BatchRefusal("STORE_SCHEMA_INCOMPATIBLE", version=version)
    meta = conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
    if not meta or meta[0] != f"axiom.dogfood.batch.store.v{version}":
        raise BatchRefusal("STORE_SCHEMA_INCOMPATIBLE", version=version)
    return version


def _existing_store(store: Path, *, readonly=False) -> sqlite3.Connection:
    if not store.is_file():
        raise BatchRefusal("STORE_NOT_FOUND")
    if readonly:
        return sqlite3.connect(store.resolve().as_uri() + "?mode=ro", uri=True)
    return _connect(store)


def _cursor_for(conn, batch_id: str) -> int:
    cursor = conn.execute("SELECT cursor FROM batches WHERE batch_id=?", (batch_id,)).fetchone()[0]
    for (sequence,) in conn.execute(
            "SELECT sequence FROM facts WHERE batch_id=? AND sequence>? ORDER BY sequence",
            (batch_id, cursor)):
        if sequence != cursor + 1:
            break
        cursor = sequence
    return cursor


def _parse_input(stream) -> List[Dict[str, Any]]:
    rows = []
    while frame := stream.readline(FRAME_MAX + 1):
        if len(frame) > FRAME_MAX:
            raise BatchRefusal("FRAME_TOO_LARGE", bytes=len(frame))
        if not frame.endswith(b"\n"):
            raise BatchRefusal("BAD_FRAME_NO_LF")
        try:
            obj = _strict_loads(frame[:-1])
        except (ValueError, RecursionError):
            raise BatchRefusal("BAD_FRAME_JSON") from None
        if not isinstance(obj, dict) or set(obj) != {"batch_id", "sequence", "key", "amount"}:
            raise BatchRefusal("BAD_FRAME_FIELDS")
        for field in ("batch_id", "key"):
            value = obj[field]
            if not isinstance(value, str) or not _ID_RE.fullmatch(value):
                raise BatchRefusal("BAD_ID", field=field)
        if type(obj["sequence"]) is not int or not (1 <= obj["sequence"] <= 1_000_000):
            raise BatchRefusal("BAD_SEQUENCE")
        if type(obj["amount"]) is not int or not (0 <= obj["amount"] <= 1100):
            raise BatchRefusal("BAD_AMOUNT")
        rows.append(obj)
    return rows


def _checkpoint(name: str, batch_id: str, sequence: int) -> None:
    """Opt-in local harness barrier; ordinary execution never waits here."""
    folder = os.environ.get("AXIOM_F44_BATCH_BARRIER_DIR")
    if not folder:
        return
    import time

    marker = Path(folder) / f"{name}-{batch_id}-{sequence}"
    marker.with_suffix(".arrived").write_text(str(os.getpid()), encoding="ascii")
    deadline = time.monotonic() + 15.0
    while not marker.with_suffix(".release").exists():
        if time.monotonic() >= deadline:
            raise BatchRefusal("CHECKPOINT_TIMEOUT", checkpoint=name)
        time.sleep(0.02)


def _apply_aggregate(conn, table, keys, count_delta, amount, sum_prog):
    key_names = ("key",) if table == "agg_global" else ("batch_id", "key")
    condition = " AND ".join(f"{k}=?" for k in key_names)
    row = conn.execute(f"SELECT records, sum_amount FROM {table} WHERE {condition}", keys).fetchone()
    count, total = tuple(row) if row else (0, 0)
    new_total = _eval_capsule(sum_prog, [total, amount])
    if count < 0 or count + count_delta > (1 << 63) - 1 or new_total != total + amount:
        raise BatchRefusal("AGGREGATE_OUT_OF_RANGE")
    columns = ",".join(key_names)
    marks = ",".join("?" for _ in (*keys, count, total))
    conn.execute(
        f"INSERT INTO {table}({columns},records,sum_amount) VALUES({marks})"
        f" ON CONFLICT({columns}) DO UPDATE SET records=excluded.records,"
        " sum_amount=excluded.sum_amount",
        (*keys, count + count_delta, new_total))


def ingest(workspace_root: Path, store: Path, input_path: Path) -> Dict[str, Any]:
    capsules, identity = _active_capsules(Path(workspace_root))
    with Path(input_path).open("rb") as stream:
        rows = _parse_input(stream)
    for row in rows:
        if _eval_capsule(capsules["batch_authorize"], [row["amount"]]) != row["amount"]:
            raise BatchRefusal("POLICY_DENIED", batch_id=row["batch_id"],
                               sequence=row["sequence"], amount=row["amount"])
    conn = _connect(Path(store))
    output = []
    duplicates = 0
    resume_mode = {}
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            version = _schema_version(conn, initialize=True)
        for row in rows:
            batch_id, seq, key, amount = (row[n] for n in ("batch_id", "sequence", "key", "amount"))
            digest = hashlib.sha256(_canonical(row)).hexdigest()
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                version = _schema_version(conn)
                if batch_id not in resume_mode:
                    resume_mode[batch_id] = int(conn.execute(
                        "SELECT 1 FROM batches WHERE batch_id=?", (batch_id,)).fetchone() is not None)
                existing = conn.execute(
                    "SELECT digest FROM facts WHERE batch_id=? AND sequence=?", (batch_id, seq)).fetchone()
                seen = existing is not None
                if seen and existing[0] != digest:
                    raise BatchRefusal("IDENTITY_CONFLICT", batch_id=batch_id, sequence=seq)
                delta = _eval_capsule(capsules["batch_count"], [int(seen), resume_mode[batch_id]])
                if delta not in (0, 1) or (not seen and delta != 1):
                    raise BatchRefusal("CAPSULE_DELTA_UNEXPECTED", delta=delta)
                if not seen:
                    conn.execute("INSERT OR IGNORE INTO batches(batch_id,cursor) VALUES(?,0)", (batch_id,))
                    conn.execute(
                        "INSERT INTO facts VALUES(?,?,?,?,?,?,?)",
                        (batch_id, seq, key, amount, digest, identity["snapshot_sha256"], identity["lock_sha256"]))
                if not seen or delta:
                    contribution = 0 if seen else amount
                    _apply_aggregate(conn, "agg_global", (key,), delta, contribution, capsules["batch_sum"])
                    if version == 2:
                        _apply_aggregate(conn, "agg_batch", (batch_id, key), delta, contribution, capsules["batch_sum"])
                if not seen:
                    conn.execute("UPDATE batches SET cursor=? WHERE batch_id=?",
                                 (_cursor_for(conn, batch_id), batch_id))
                _checkpoint("before_commit", batch_id, seq)
            _checkpoint("after_commit", batch_id, seq)
            duplicates += int(seen)
            output.append({**row, "duplicate": seen, "digest": digest})
    finally:
        conn.close()
    return {"status": "INGESTED", "store_schema_version": version,
            "rows": output, "duplicates": duplicates, "committed": len(output) - duplicates,
            "workspace": identity}


def migrate(store: Path) -> Dict[str, Any]:
    conn = _existing_store(Path(store))
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            version = _schema_version(conn)
            if version == 2:
                return {"status": "ALREADY_V2", "store_schema_version": 2, "migrated": False}
            conn.execute(_V2_DDL)
            conn.execute(
                "INSERT INTO agg_batch(batch_id,key,records,sum_amount)"
                " SELECT batch_id,key,COUNT(*),SUM(amount) FROM facts GROUP BY batch_id,key")
            conn.execute("UPDATE meta SET value='axiom.dogfood.batch.store.v2' WHERE key='schema'")
            conn.execute("PRAGMA user_version=2")
            _checkpoint("before_migrate_commit", "migration", 2)
        return {"status": "MIGRATED", "store_schema_version": 2, "migrated": True}
    finally:
        conn.close()


def report(store: Path) -> Dict[str, Any]:
    conn = _existing_store(Path(store), readonly=True)
    try:
        conn.execute("BEGIN")
        version = _schema_version(conn)
        agg = conn.execute(
            "SELECT key, records, sum_amount FROM agg_global ORDER BY key").fetchall()
        total_records = sum(row[1] for row in agg)
        total_sum = sum(row[2] for row in agg)
        batches = None
        if version >= 2:
            batches = []
            for (bid,) in conn.execute(
                    "SELECT DISTINCT batch_id FROM agg_batch ORDER BY batch_id").fetchall():
                keys = [{"key": r[0], "records": r[1], "sum_amount": r[2]}
                        for r in conn.execute(
                            "SELECT key, records, sum_amount FROM agg_batch"
                            " WHERE batch_id=? ORDER BY key", (bid,)).fetchall()]
                batches.append({"batch_id": bid, "keys": keys})
        return {
            "schema": REPORT_SCHEMA,
            "schema_version": version,
            "records": int(total_records),
            "sum_amount": int(total_sum),
            "keys": [{"key": r[0], "records": r[1], "sum_amount": r[2]} for r in agg],
            "batches": batches,
        }
    finally:
        conn.close()


def _refuse(exc: BatchRefusal) -> int:
    payload = {"status": "REFUSED", "error": exc.code}
    payload.update(exc.extra)
    print(json.dumps(payload, sort_keys=True, ensure_ascii=False))
    return 2


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] != ["batch"] or len(argv) < 2:
        print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
        return 2
    op = argv[1]
    rest = argv[2:]
    args = {}
    i = 0
    while i < len(rest):
        if rest[i].startswith("--") and i + 1 < len(rest):
            args[rest[i][2:]] = rest[i + 1]
            i += 2
        elif rest[i] == "--json":
            args["json"] = "1"
            i += 1
        else:
            print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
            return 2
    try:
        if op == "ingest":
            result = ingest(Path(args["workspace"]), Path(args["store"]), Path(args["input"]))
        elif op == "migrate":
            result = migrate(Path(args["store"]))
        elif op == "report":
            result = report(Path(args["store"]))
        else:
            print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
            return 2
    except BatchRefusal as exc:
        return _refuse(exc)
    except (OSError, sqlite3.Error):
        return _refuse(BatchRefusal("BATCH_IO_ERROR"))
    except KeyError:
        print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
        return 2
    print(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
