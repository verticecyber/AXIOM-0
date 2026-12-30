"""Phase 44 pilot A: MCP dogfood proxy with one real HTTP tool.

`axiom dogfood proxy serve` runs an MCP stdio server announcing
f44_record/f44_status/f44_resume. Each record goes through three
observable decisions before any effect: (1) tool authorization by
the active F40 policy-workspace capsule (amount domain), (2) quota
admission (3 new admissions per aligned UTC 60 s window, counted
only for admitted+reserved operations), (3) budget reservation in
the F41 host ledger — whose peer EMIT drives the operator's
loopback HTTP fixture (consultable or opaque profile). The
operator can disable new effects and export the ledger snapshot.

Config (operator file, closed):
{schema:"axiom.dogfood.proxy.config.v1",
 accounting_workspace, policy_workspace, workspace_policy, host_policy,
 http:{host:"127.0.0.1", port:int, profile:"consultable"|"opaque",
       barrier:null|"before_record"|"after_record"}}
Paths resolve relative to the config file when relative.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .host_abi_ndjson import FRAME_LIMIT_BYTES, NdjsonError, strict_parse

CONFIG_SCHEMA = "axiom.dogfood.proxy.config.v1"
_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
HTTP_MODES = ("http", "http_opaque")
QUOTA_LIMIT = 3
WINDOW_SECONDS = 60
_PIN_RESERVE = "6253daf79f0b1fc4db2c4a2aae84ca9bca21386db3cd8c22119044b6b9354ef4"
_PIN_RECONCILE = "ec9a7d152dd559baa8ed611d2a583c9793c800440fd3e353638aa78d9792fc5d"
_POLICY_DIGEST = {"version": 1, "caps": {},
                  "gate": {"min_confidence_bps": 9500, "required_bounds": []}}

TOOLS_SPEC = [
    {"name": "f44_record",
     "description": "Record one synthetic amount against an operation key through tool authorization, quota admission and F41 budget reservation; the effect materializes on the operator HTTP fixture.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "properties": {"request_id": {"type": "string", "pattern": _ID_RE.pattern},
                                    "operation_key": {"type": "string", "pattern": _ID_RE.pattern},
                                    "amount": {"type": "integer", "minimum": 1, "maximum": 10}},
                     "required": ["request_id", "operation_key", "amount"]}},
    {"name": "f44_status",
     "description": "Read the durable ledger status of an operation without new effects.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "properties": {"request_id": {"type": "string", "pattern": _ID_RE.pattern},
                                    "operation_key": {"type": "string", "pattern": _ID_RE.pattern}},
                     "required": ["request_id", "operation_key"]}},
    {"name": "f44_resume",
     "description": "Resume/reconcile an operation by its stable key without repeating a material effect.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "properties": {"request_id": {"type": "string", "pattern": _ID_RE.pattern},
                                    "operation_key": {"type": "string", "pattern": _ID_RE.pattern}},
                     "required": ["request_id", "operation_key"]}},
]


class ProxyRefusal(Exception):
    def __init__(self, code: str, **extra):
        super().__init__(code)
        self.code = code
        self.extra = extra


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _data_bytes(name: str) -> bytes:
    return (Path(__file__).resolve().parent / "data" / name).read_bytes()


def _strict_loads(raw: bytes) -> Any:
    def no_dups(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError("duplicate_key")
            obj[k] = v
        return obj

    return json.loads(raw.decode("utf-8"), object_pairs_hook=no_dups,
                      parse_constant=lambda _n: (_ for _ in ()).throw(ValueError("const")))


# --------------------------------------------------------- HTTP fixture
class FixtureState:
    def __init__(self, profile: str, barrier: Optional[str], barrier_file: Path,
                 log_path: Path, ledger_path: Path):
        self.profile = profile
        self.barrier = barrier
        self.barrier_file = barrier_file
        self.db_path = log_path.with_name("fixture.sqlite3")
        self.ledger_path = ledger_path
        with closing(self._connect()) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("BEGIN IMMEDIATE")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                conn.execute("CREATE TABLE fixture_identity (profile TEXT NOT NULL)")
                conn.execute("INSERT INTO fixture_identity VALUES (?)", (profile,))
                conn.execute("CREATE TABLE effects (id INTEGER PRIMARY KEY,"
                             " key TEXT NOT NULL, receipt TEXT NOT NULL)")
                conn.execute("CREATE TABLE http_requests (id INTEGER PRIMARY KEY,"
                             " method TEXT NOT NULL, key TEXT NOT NULL, status INTEGER NOT NULL)")
                conn.execute("PRAGMA user_version=1")
            elif version != 1 or conn.execute(
                    "SELECT profile FROM fixture_identity").fetchall() != [(profile,)]:
                raise ProxyRefusal("FIXTURE_IDENTITY_MISMATCH")

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=1.0)
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    def _wait_barrier(self):
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            if self.barrier_file.exists():
                return True
            time.sleep(0.02)
        return False

    @staticmethod
    def _log(conn, method, key, code):
        conn.execute("INSERT INTO http_requests(method,key,status) VALUES(?,?,?)",
                     (method, key, code))

    def record(self, body: Dict[str, Any]):
        key = body["operation_key"]
        if self.barrier == "before_record" and not self._wait_barrier():
            return 503, {"error": "FIXTURE_UNAVAILABLE"}
        # Disable and effect publication acquire the same ledger writer lock.
        # A POST may already be on the wire when the operator disables effects.
        ledger = sqlite3.connect(self.ledger_path, timeout=1.0)
        try:
            with ledger:
                ledger.execute("BEGIN IMMEDIATE")
                row = ledger.execute(
                    "SELECT r.state, r.fingerprint, r.amount, a.emit_deadline"
                    " FROM requests r JOIN f44_admissions a USING(key) WHERE r.key=?",
                    (key,)).fetchone()
                if (row is None or row[:3] != ("ISSUED", body["request_sha256"], body["amount"])
                        or row[3] is None or time.monotonic() >= row[3]):
                    return 503, {"error": "INTENT_UNAVAILABLE"}
                if read_mode(ledger) == "disabled":
                    return 423, {"error": "EFFECT_DISABLED"}
                with closing(self._connect()) as conn, conn:
                    conn.execute("BEGIN IMMEDIATE")
                    if self.profile == "consultable":
                        existing = conn.execute(
                            "SELECT receipt FROM effects WHERE key=?", (key,)).fetchone()
                        if existing is not None:
                            record = json.loads(existing[0])
                            if any(record[field] != body[field]
                                   for field in ("request_sha256", "amount")):
                                self._log(conn, "POST", key, 409)
                                return 409, {"error": "KEY_CONFLICT"}
                            self._log(conn, "POST", key, 200)
                            return 200, record
                    effect_id = "fx-" + os.urandom(16).hex()
                    digest = hashlib.sha256(_canonical({
                        "key": key, "amount": body["amount"],
                        "request_sha256": body["request_sha256"],
                        "effect_id": effect_id})).hexdigest()
                    record = {**body, "effect_id": effect_id, "digest": digest}
                    if time.monotonic() >= row[3]:
                        return 503, {"error": "INTENT_UNAVAILABLE"}
                    self._log(conn, "POST", key, 200)
                    conn.execute("INSERT INTO effects(key,receipt) VALUES(?,?)",
                                 (key, _canonical(record).decode("utf-8")))
        finally:
            ledger.close()
        if self.barrier == "after_record":
            self._wait_barrier()
        return 200, record

    def lookup(self, key: str):
        with closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT receipt FROM effects WHERE key=?",
                               (key,)).fetchone() if self.profile == "consultable" else None
            code = 200 if row else 404
            self._log(conn, "GET", key, code)
        return code, json.loads(row[0]) if row else {"error": "NOT_FOUND"}


def _make_fixture_handler(state: FixtureState):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # keep stderr clean
            pass

        def _send(self, code, payload):
            data = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            if self.path != "/v1/record":
                self._send(404, {"error": "NOT_FOUND"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length < FRAME_LIMIT_BYTES:
                    raise NdjsonError("invalid content length")
                self.connection.settimeout(2)
                body = strict_parse(self.rfile.read(length))
            except (OSError, ValueError):
                self._send(400, {"error": "BAD_REQUEST"})
                return
            if not isinstance(body, dict) or set(body) != {
                    "operation_key", "amount", "request_sha256"} or (
                    type(body["operation_key"]) is not str
                    or _ID_RE.fullmatch(body["operation_key"]) is None
                    or type(body["amount"]) is not int or not 1 <= body["amount"] <= 10
                    or type(body["request_sha256"]) is not str
                    or re.fullmatch(r"[0-9a-f]{64}", body["request_sha256"]) is None):
                self._send(400, {"error": "BAD_REQUEST"})
                return
            try:
                code, payload = state.record(body)
            except sqlite3.Error:
                code, payload = 503, {"error": "FIXTURE_UNAVAILABLE"}
            self._send(code, payload)

        def do_GET(self):
            prefix = "/v1/record/"
            if not self.path.startswith(prefix):
                self._send(404, {"error": "NOT_FOUND"})
                return
            key = urllib.parse.unquote(self.path[len(prefix):])
            code, payload = state.lookup(key)
            self._send(code, payload)

    return Handler


# ------------------------------------------------------------ proxy DB
def init_admissions(conn):
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS f44_control (id INTEGER PRIMARY KEY,"
                     " mode TEXT NOT NULL CHECK(mode IN ('enabled','disabled')))")
        conn.execute("INSERT OR IGNORE INTO f44_control VALUES(1,'enabled')")
        conn.execute("CREATE TABLE IF NOT EXISTS f44_admissions ("
                     " key TEXT PRIMARY KEY REFERENCES requests(key),"
                     " window_epoch INTEGER NOT NULL, policy_identity TEXT NOT NULL,"
                     " emit_deadline REAL)")
        conn.execute("CREATE INDEX IF NOT EXISTS f44_admissions_window"
                     " ON f44_admissions(window_epoch)")


def read_mode(conn):
    return conn.execute("SELECT mode FROM f44_control WHERE id=1").fetchone()[0]


def window_epoch():
    fixed = os.environ.get("AXIOM_F44_FIXED_EPOCH")
    return int((time.time() if fixed is None else int(fixed)) // WINDOW_SECONDS)


class ProxyStore:
    def __init__(self, state_dir: Path):
        self.state_dir = state_dir
        self.path = state_dir / "accounting-workspace.json"

    def bind(self, accounting_workspace: Path):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        data = _canonical({"accounting_workspace": str(accounting_workspace.resolve())})
        try:
            with self.path.open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        except FileExistsError:
            if self.path.read_bytes() != data:
                raise ProxyRefusal("ACCOUNTING_WORKSPACE_MISMATCH")

    def ledger_path(self):
        if not self.path.is_file():
            raise ProxyRefusal("STATE_NOT_MATERIALIZED")
        workspace = _strict_loads(self.path.read_bytes())["accounting_workspace"]
        return Path(workspace) / ".axiom/host/ledger.sqlite3"

    def connect(self, writable=False):
        mode = "rw" if writable else "ro"
        conn = sqlite3.connect(self.ledger_path().as_uri() + "?mode=" + mode,
                               timeout=3, uri=True)
        conn.row_factory = sqlite3.Row
        if writable:
            conn.execute("PRAGMA synchronous=FULL")
        return conn

    def mode(self):
        with closing(self.connect()) as conn, conn:
            return read_mode(conn)

    def disable(self):
        with closing(self.connect(writable=True)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE f44_control SET mode='disabled' WHERE id=1")


# -------------------------------------------------------- workspace setup
def _materialize_workspace(wsroot: Path, registry: Path, policy_path: Path,
                           pkg_name: str, ax_file: str, pkg_file: str,
                           src_name: str, node: str, export: str,
                           extra_cases=()) -> Dict[str, Any]:
    from . import workspace as ws

    wsroot = Path(wsroot)
    registry = Path(registry)
    wsroot.mkdir(parents=True, exist_ok=True)
    registry.mkdir(parents=True, exist_ok=True)
    if (wsroot / ".axiom/workspace/current.json").exists():
        return {"wsroot": str(wsroot)}
    policy_path.parent.mkdir(parents=True, exist_ok=True)
    if not policy_path.exists():
        policy_path.write_text(json.dumps(_POLICY_DIGEST, indent=2) + "\n", encoding="utf-8")
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    bootstrap = wsroot / ".pilot"
    pkg_dir = bootstrap / "pkgs" / pkg_name
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / src_name).write_bytes(_data_bytes(ax_file))
    (pkg_dir / "package.json").write_bytes(_data_bytes(pkg_file))
    result, rc = ws.op_publish(str(wsroot), str(pkg_dir / "package.json"),
                               str(registry), str(policy_path))
    if rc != 0:
        raise ProxyRefusal("WORKSPACE_PUBLISH_FAILED", status=result.get("status"))
    manifest = {"schema": ws.SCHEMA_WORKSPACE,
                "roots": [{"name": pkg_name, "version": "1.0.0"}],
                "policy_sha256": policy_sha}
    mpath = bootstrap / "manifest.json"
    mpath.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    lock_path = bootstrap / "workspace.lock.json"
    result, rc = ws.op_lock(str(wsroot), str(mpath), str(registry),
                            str(policy_path), str(lock_path))
    if rc != 0:
        raise ProxyRefusal("WORKSPACE_LOCK_FAILED", status=result.get("status"))
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    result, rc = ws.op_build(str(wsroot), str(lock_path), True, str(policy_path))
    if rc != 0:
        raise ProxyRefusal("WORKSPACE_BUILD_FAILED", status=result.get("status"))
    snap = result["result"]["snapshot_sha256"]
    target = f"{pkg_name}@1.0.0:{export}"
    cases = [{"target": target, "input": [1], "expected": 1, "kind": "reference"}]
    cases.extend(extra_cases)
    prop = {"schema": ws.SCHEMA_PROPOSAL, "expected_current": "none",
            "scope": "implementation_only", "operation": "bootstrap", "target": None,
            "candidate_lock_sha256": ws.obj_sha256(lock), "affected_callers": [],
            "cases": cases, "change": {"snapshot_sha256": snap}}
    auth = {"schema": ws.SCHEMA_AUTHORIZATION, "expected_current": "none",
            "proposal_sha256": ws.obj_sha256(prop),
            "allowed_scope": "implementation_only", "policy_sha256": policy_sha}
    ppath = bootstrap / "prop.json"
    apath = bootstrap / "auth.json"
    plan = bootstrap / "plan.json"
    ppath.write_text(json.dumps(prop, indent=2) + "\n", encoding="utf-8")
    apath.write_text(json.dumps(auth, indent=2) + "\n", encoding="utf-8")
    result, rc = ws.op_preview(str(wsroot), str(ppath), str(apath), str(policy_path), str(plan))
    if rc != 0:
        raise ProxyRefusal("WORKSPACE_PREVIEW_FAILED", status=result.get("status"))
    result, rc = ws.op_apply(str(wsroot), str(plan), str(apath), str(policy_path), "none")
    if rc != 0:
        raise ProxyRefusal("WORKSPACE_APPLY_FAILED", status=result.get("status"))
    return {"wsroot": str(wsroot), "snapshot": snap, "token": result["result"]["token"]}


def authorize_tool(policy_wsroot: Path, policy_path: Path, amount: int):
    from .dogfood_batch import _verified_active_sources
    from .host_abi import load_workspace_identity, HostError
    from .semantic_oracle import eval_node
    from .workspace import WorkspaceError

    try:
        identity = load_workspace_identity(policy_wsroot, policy_path)
        capsules, verified = _verified_active_sources(
            policy_wsroot, {"proxy_authorize": "authorize"})
        if any(identity[key] != value for key, value in verified.items()):
            raise ValueError("policy changed during read")
        program, node = capsules["proxy_authorize"]
        tag, _error, value = eval_node(program, node, [amount])
    except (HostError, WorkspaceError, OSError, KeyError, ValueError) as exc:
        raise ProxyRefusal("POLICY_WORKSPACE_MISMATCH") from exc
    if tag != 0 or value != amount:
        raise ProxyRefusal("TOOL_NOT_AUTHORIZED", amount=amount)
    return identity


# ------------------------------------------------------------ host client
class HostClient:
    """Bridge concurrent MCP calls to the F41 queue over a single stream."""

    def __init__(self, proc: subprocess.Popen):
        from .host_abi_ndjson import FrameReader

        self.proc = proc
        self.lock = threading.Lock()
        self.counter = 0
        self.pending = {}
        self.closed = False
        self.reader = FrameReader.from_fd(proc.stdout.fileno())
        self.thread = threading.Thread(target=self._read_replies, daemon=True)
        self.thread.start()

    def _read_replies(self):
        try:
            while True:
                kind, payload = self.reader.next_frame()
                if kind != "frame":
                    break
                reply = strict_parse(payload)
                with self.lock:
                    future = self.pending.pop(reply["id"], None)
                    if future is not None:
                        future.set_result(reply)
        except (NdjsonError, OSError, KeyError):
            pass
        finally:
            with self.lock:
                self.closed = True
                pending, self.pending = self.pending, {}
            for future in pending.values():
                future.set_exception(ProxyRefusal("HOST_UNAVAILABLE"))

    def call(self, op: str, key: str, amount: Optional[int] = None,
             timeout: float = 8.0) -> Dict[str, Any]:
        with self.lock:
            if self.closed:
                raise ProxyRefusal("HOST_UNAVAILABLE")
            self.counter += 1
            identifier = f"dogfood-{self.counter}"
            request = {"schema": "axiom.host.request.v1", "id": identifier,
                       "op": op, "key": key}
            if amount is not None:
                request["amount"] = amount
            future = Future()
            self.pending[identifier] = future
            try:
                self.proc.stdin.write(_canonical(request) + b"\n")
                self.proc.stdin.flush()
            except OSError as exc:
                self.pending.pop(identifier, None)
                raise ProxyRefusal("HOST_UNAVAILABLE") from exc
        try:
            return future.result(timeout=timeout)
        except TimeoutError as exc:
            with self.lock:
                self.pending.pop(identifier, None)
            raise ProxyRefusal("HOST_TIMEOUT") from exc


# ---------------------------------------------------------------- service
class DogfoodProxyService:
    def __init__(self, config: Dict[str, Any], state_dir: Path):
        self.config = config
        self.state_dir = Path(state_dir)
        self.store = ProxyStore(self.state_dir)
        self.host_client: Optional[HostClient] = None
        self.fixture_state: Optional[FixtureState] = None
        self.fixture_server: Optional[ThreadingHTTPServer] = None

    # -- config/workspace plumbing
    def _ensure_workspaces(self) -> None:
        cfg = self.config
        acct_ws = Path(cfg["accounting_workspace"])
        pol_ws = Path(cfg["policy_workspace"])
        ws_policy = Path(cfg["workspace_policy"])
        base = acct_ws.parent
        _materialize_workspace(
            acct_ws, base / "registry", ws_policy, "proxy_authorize",
            "fubu44-proxy-authorize.ax", "fubu44-proxy-authorize-package.json",
            "proxy_authorize.ax", "#proxy_authorize", "authorize",
            extra_cases=[{"target": "proxy_authorize@1.0.0:authorize",
                          "input": [8], "expected": 8, "kind": "regression"}])
        rules = acct_ws / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        for fname, pin in (("reserve_budget.ax", _PIN_RESERVE),
                           ("reconcile_delta.ax", _PIN_RECONCILE)):
            data = _data_bytes(f"fubu44-{fname}")
            assert hashlib.sha256(data).hexdigest() == pin
            (rules / fname).write_bytes(data)
        _materialize_workspace(
            pol_ws, pol_ws.parent / "registry", ws_policy, "proxy_authorize",
            "fubu44-proxy-authorize.ax", "fubu44-proxy-authorize-package.json",
            "proxy_authorize.ax", "#proxy_authorize", "authorize")
        self.store.bind(acct_ws)

    def _start_fixture(self) -> None:
        http_cfg = self.config["http"]
        barrier = http_cfg.get("barrier")
        barrier_file = self.state_dir / "fixture-barrier.release"
        self.fixture_state = FixtureState(
            http_cfg["profile"], barrier, barrier_file,
            self.state_dir / "fixture-log.jsonl", self.store.ledger_path())
        server = ThreadingHTTPServer(
            (http_cfg.get("host", "127.0.0.1"), int(http_cfg.get("port", 0))),
            _make_fixture_handler(self.fixture_state))
        server.daemon_threads = True
        self.fixture_server = server
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        http_effect = {"base_url": f"http://127.0.0.1:{port}/v1",
                       "profile": "consultable" if http_cfg["profile"] == "consultable" else "opaque"}
        cfg_path = self.state_dir / "http-effect.json"
        cfg_path.write_text(json.dumps(http_effect, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(cfg_path, 0o600)
        self._http_effect_path = cfg_path

    def _start_host(self) -> None:
        cfg = self.config
        acct_ws = cfg["accounting_workspace"]
        # migrate first (initializes the v1 ledger; serve never migrates)
        mig = subprocess.run(
            [sys.executable, "-B", "-m", "axiomc.cli", "host", "migrate",
             "--workspace", str(acct_ws), "--workspace-policy", str(cfg["workspace_policy"]),
             "--host-policy", str(cfg["host_policy"])],
            capture_output=True, text=True, timeout=120)
        if mig.returncode != 0:
            raise ProxyRefusal("HOST_MIGRATE_FAILED", detail=(mig.stderr or mig.stdout)[:300])
        env = dict(os.environ)
        env["AXIOM_F44_HTTP_CONFIG"] = str(self._http_effect_path)
        env["AXIOM_F44_TOOL_WORKSPACE"] = cfg["policy_workspace"]
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        err_fh = open(self.state_dir / "host.stderr.log", "wb")
        proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "axiomc.cli", "host", "serve",
             "--workspace", str(acct_ws), "--workspace-policy", str(cfg["workspace_policy"]),
             "--host-policy", str(cfg["host_policy"])],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err_fh,
            env=env, cwd=str(Path(__file__).resolve().parent.parent))
        self._host_proc = proc
        self._host_err_fh = err_fh
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            err_path = self.state_dir / "host.stderr.log"
            if err_path.exists() and "serve ready" in err_path.read_text(errors="replace"):
                break
            if proc.poll() is not None:
                raise ProxyRefusal("HOST_START_FAILED",
                                   detail=err_path.read_text(errors="replace")[:500])
            time.sleep(0.1)
        else:
            raise ProxyRefusal("HOST_START_TIMEOUT")
        self.host_client = HostClient(proc)

    def start(self) -> None:
        self._ensure_workspaces()
        self._start_fixture()
        self._start_host()

    def stop(self) -> None:
        proc = getattr(self, "_host_proc", None)
        if proc is not None and proc.poll() is None:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
        if self.host_client is not None:
            self.host_client.thread.join(timeout=2)
        if proc is not None and proc.stdout is not None:
            proc.stdout.close()
        err_fh = getattr(self, "_host_err_fh", None)
        if err_fh is not None:
            err_fh.close()
        if self.fixture_server is not None:
            self.fixture_server.shutdown()
            self.fixture_server.server_close()

    # -- decisions

    @staticmethod
    def _validate_args(args: Dict[str, Any], with_amount: bool) -> Tuple[str, str, Optional[int]]:
        expected = {"request_id", "operation_key"} | ({"amount"} if with_amount else set())
        if not isinstance(args, dict) or set(args) != expected:
            raise ProxyRefusal("BAD_REQUEST", fields=sorted(args) if isinstance(args, dict) else [])
        request_id, key = args["request_id"], args["operation_key"]
        for v in (request_id, key):
            if not isinstance(v, str) or not _ID_RE.fullmatch(v):
                raise ProxyRefusal("BAD_REQUEST")
        amount = args.get("amount") if with_amount else None
        if with_amount and (type(amount) is not int or not (1 <= amount <= 10)):
            raise ProxyRefusal("BAD_REQUEST", amount=amount)
        return request_id, key, amount

    def _host_status(self, key: str) -> Dict[str, Any]:
        assert self.host_client is not None
        return self.host_client.call("status", key)

    def _map_reply(self, reply: Dict[str, Any], request_id: str, key: str) -> Dict[str, Any]:
        error = reply.get("error")
        result = reply.get("result")
        payload: Dict[str, Any] = {
            "request_id": request_id, "operation_key": key,
            "status": (result or {}).get("state") if result else None,
            "error": (error or {}).get("code") if error else None,
            "state": (result or {}).get("state") if result else None,
            "ledger": result,
            "receipt": reply.get("receipt"),
            "mode": self.store.mode(),
        }
        if error:
            payload["error_code"] = error.get("code")
        return payload

    def record(self, args: Dict[str, Any]) -> Dict[str, Any]:
        request_id, key, amount = self._validate_args(args, with_amount=True)
        assert self.host_client is not None
        return self._map_reply(self.host_client.call("submit", key, amount), request_id, key)

    def status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        request_id, key, _ = self._validate_args(args, with_amount=False)
        reply = self._host_status(key)
        payload = self._map_reply(reply, request_id, key)
        if reply.get("result") is None and not reply.get("error"):
            payload["error"] = "TASK_NOT_FOUND"
            payload["error_code"] = "TASK_NOT_FOUND"
        return payload

    def resume(self, args: Dict[str, Any]) -> Dict[str, Any]:
        request_id, key, _ = self._validate_args(args, with_amount=False)
        assert self.host_client is not None
        reply = self.host_client.call("resume", key)
        return self._map_reply(reply, request_id, key)


# ------------------------------------------------------------------- MCP
class DogfoodMCPServer:
    """MCP stdio server announcing only the three dogfood tools."""

    def __init__(self, service: DogfoodProxyService):
        self.service = service

    def handle_request(self, req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(req, dict) or req.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None,
                    "error": {"code": -32600, "message": "Invalid Request"}}
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params", {})
        if type(params) is not dict:
            return {"jsonrpc": "2.0", "id": req_id,
                    "error": {"code": -32602, "message": "Invalid params"}}
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            from . import __version__
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "axiom-dogfood-proxy", "version": __version__}}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id,
                    "result": {"tools": TOOLS_SPEC}}
        if method == "tools/call":
            name = params.get("name", "")
            targs = params.get("arguments") or {}
            try:
                if name == "f44_record":
                    payload = self.service.record(targs)
                elif name == "f44_status":
                    payload = self.service.status(targs)
                elif name == "f44_resume":
                    payload = self.service.resume(targs)
                else:
                    return {"jsonrpc": "2.0", "id": req_id, "error": {
                        "code": -32601, "message": f"Unknown tool {name}"}}
            except ProxyRefusal as exc:
                payload = {"error": exc.code, **exc.extra}
                result = {"content": [{"type": "text", "text": json.dumps(payload, sort_keys=True)}],
                          "structuredContent": payload, "isError": True}
                return {"jsonrpc": "2.0", "id": req_id, "result": result}
            is_error = bool(payload.get("error"))
            result = {"content": [{"type": "text", "text": json.dumps(payload, sort_keys=True)}],
                      "structuredContent": payload, "isError": is_error}
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        return {"jsonrpc": "2.0", "id": req_id,
                "error": {"code": -32601, "message": f"Unknown method {method}"}}

    def serve_stdio(self, in_stream=None, out_stream=None) -> None:
        inp = in_stream or sys.stdin.buffer
        out = out_stream or sys.stdout.buffer
        write_lock = threading.Lock()
        # Six slots reach the F41 scheduler. The seventh observes its
        # overload response while the first six are blocked.
        slots = threading.BoundedSemaphore(7)

        def respond(response):
            if response is not None:
                with write_lock:
                    out.write(_canonical(response) + b"\n")
                    out.flush()

        def handle(req):
            try:
                respond(self.handle_request(req))
            except (OSError, sqlite3.Error, ValueError, KeyError):
                respond({"jsonrpc": "2.0", "id": req.get("id"),
                         "error": {"code": -32603, "message": "Backend unavailable"}})

        def handle_call(req):
            try:
                handle(req)
            finally:
                slots.release()

        with ThreadPoolExecutor(max_workers=7, thread_name_prefix="f44-mcp") as calls:
            while True:
                raw_line = inp.readline(FRAME_LIMIT_BYTES + 1)
                if not raw_line:
                    return
                try:
                    if len(raw_line) > FRAME_LIMIT_BYTES or not raw_line.endswith(b"\n"):
                        while raw_line and not raw_line.endswith(b"\n"):
                            raw_line = inp.readline(FRAME_LIMIT_BYTES + 1)
                        raise NdjsonError("frame must end in LF within 16384 bytes")
                    req = strict_parse(raw_line[:-1])
                except NdjsonError:
                    respond({"jsonrpc": "2.0", "id": None,
                             "error": {"code": -32700, "message": "Invalid JSON frame"}})
                    continue
                if req.get("method") != "tools/call":
                    handle(req)
                elif slots.acquire(blocking=False):
                    calls.submit(handle_call, req)
                else:
                    payload = {"error": "QUEUE_FULL"}
                    respond({"jsonrpc": "2.0", "id": req.get("id"), "result": {
                        "structuredContent": payload, "isError": True,
                        "content": [{"type": "text", "text": _canonical(payload).decode()}]}})


# ---------------------------------------------------------------- export
def export_snapshot(state_dir: Path, output: Path) -> Dict[str, Any]:
    store = ProxyStore(Path(state_dir))
    with closing(store.connect()) as conn, conn:
        conn.execute("BEGIN")
        mode = read_mode(conn)
        balance = conn.execute("SELECT * FROM balance").fetchone()
        ops = [dict(row) for row in conn.execute(
            "SELECT r.key AS operation_key, r.amount, a.window_epoch, a.policy_identity"
            " FROM f44_admissions a JOIN requests r ON r.key=a.key ORDER BY r.sequence")]
        for operation in ops:
            operation["policy_identity"] = json.loads(operation["policy_identity"])
        admissions = [dict(row) for row in conn.execute(
            "SELECT window_epoch, COUNT(*) AS count FROM f44_admissions"
            " GROUP BY window_epoch ORDER BY window_epoch")]
        rows = conn.execute(
            "SELECT r.key, r.state, r.amount, r.sequence, r.effect_id,"
            " i.request_sha256, i.status AS intent_status, c.peer_status"
            " FROM requests r JOIN intents i ON i.key=r.key"
            " LEFT JOIN confirmations c ON c.key=r.key ORDER BY r.sequence").fetchall()
    fixture_db = Path(state_dir) / "fixture.sqlite3"
    with closing(sqlite3.connect(
            fixture_db.resolve().as_uri() + "?mode=ro", uri=True)) as conn, conn:
        conn.execute("BEGIN")
        fixture_counts = {"effects": conn.execute("SELECT COUNT(*) FROM effects").fetchone()[0],
                          "requests": conn.execute("SELECT COUNT(*) FROM http_requests").fetchone()[0]}
    payload: Dict[str, Any] = {
        "schema": "axiom.dogfood.proxy.export.v1",
        "mode": mode,
        "balance": dict(balance) if balance else None,
        "operations": ops,
        "admissions": admissions,
        "ledger_requests": [dict(r) for r in rows],
        "fixture": fixture_counts,
    }
    payload["export_sha256"] = hashlib.sha256(_canonical(payload)).hexdigest()
    Path(output).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    return {"status": "EXPORTED", "export_sha256": payload["export_sha256"],
            "operations": len(ops), "mode": payload["mode"], "output": str(output)}


def _load_config(path: Path) -> Dict[str, Any]:
    cfg = _strict_loads(Path(path).read_bytes())
    if not isinstance(cfg, dict) or cfg.get("schema") != CONFIG_SCHEMA:
        raise ProxyRefusal("CONFIG_SCHEMA")
    expected = {"schema", "accounting_workspace", "policy_workspace",
                "workspace_policy", "host_policy", "http"}
    if set(cfg) != expected:
        raise ProxyRefusal("CONFIG_SCHEMA")
    http = cfg["http"]
    if not isinstance(http, dict) or set(http) != {"host", "port", "profile", "barrier"}:
        raise ProxyRefusal("CONFIG_HTTP")
    if http["host"] != "127.0.0.1" or type(http["port"]) is not int \
            or not (0 <= http["port"] <= 65535) \
            or http["profile"] not in ("consultable", "opaque") \
            or http["barrier"] not in (None, "before_record", "after_record"):
        raise ProxyRefusal("CONFIG_HTTP")
    resolved = dict(cfg)
    for field in ("accounting_workspace", "policy_workspace", "workspace_policy", "host_policy"):
        v = cfg[field]
        if not isinstance(v, str) or not v:
            raise ProxyRefusal("CONFIG_PATH")
        p = Path(v)
        resolved[field] = str((p if p.is_absolute() else Path(path).parent / p).resolve())
    if resolved["accounting_workspace"] == resolved["policy_workspace"]:
        raise ProxyRefusal("CONFIG_PATH")
    from .host_abi import HostError, parse_host_policy
    try:
        host, _digest = parse_host_policy(resolved["host_policy"])
    except (HostError, OSError) as exc:
        raise ProxyRefusal("CONFIG_HOST_POLICY") from exc
    expected_mode = "http" if http["profile"] == "consultable" else "http_opaque"
    if (host["peer_mode"], host["workers"], host["budget_limit"]) != (expected_mode, 2, 10):
        raise ProxyRefusal("CONFIG_HOST_POLICY")
    return resolved


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
        return 2
    op = argv[0]
    rest = argv[1:]
    args: Dict[str, str] = {}
    i = 0
    while i < len(rest):
        if rest[i].startswith("--") and i + 1 < len(rest):
            args[rest[i][2:]] = rest[i + 1]
            i += 2
        else:
            print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
            return 2
    try:
        if op == "serve":
            config = _load_config(Path(args["config"]))
            service = DogfoodProxyService(config, Path(args["state-dir"]).resolve())
            try:
                service.start()
                DogfoodMCPServer(service).serve_stdio()
            finally:
                service.stop()
            return 0
        if op == "disable":
            store = ProxyStore(Path(args["state-dir"]))
            store.disable()
            print(json.dumps({"status": "DISABLED", "mode": "disabled"}, sort_keys=True))
            return 0
        if op == "export":
            result = export_snapshot(Path(args["state-dir"]), Path(args["output"]))
            print(json.dumps(result, sort_keys=True))
            return 0
        print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
        return 2
    except ProxyRefusal as exc:
        payload = {"status": "REFUSED", "error": exc.code}
        payload.update(exc.extra)
        print(json.dumps(payload, sort_keys=True, default=str))
        return 2
    except KeyError:
        print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
        return 2
    except (OSError, sqlite3.Error, ValueError, subprocess.TimeoutExpired):
        print(json.dumps({"status": "REFUSED", "error": "BACKEND_ERROR"}))
        return 2
