"""Real CLI and database controls for the two isolated F44 workloads."""

from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

from axiomc import workspace
from axiomc.dogfood_batch import materialize_batch_workspace
from axiomc.host_abi_ndjson import FrameReader


ROOT = Path(__file__).resolve().parents[2]
INPUTS = ROOT / "examples/fubu_phase44/batch/inputs"
CLI = [sys.executable, "-B", "-m", "axiomc.cli"]
RUN_ENV = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")


def json_file(path, payload):
    path.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return path


def command(*args, rc=0):
    completed = subprocess.run(
        [*CLI, *map(str, args)], capture_output=True, timeout=90, env=RUN_ENV)
    if completed.returncode != rc:
        raise AssertionError((completed.args, completed.returncode,
                              completed.stdout.decode(), completed.stderr.decode()))
    return json.loads(completed.stdout)


def read_db(path, sql, parameters=()):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        return conn.execute(sql, parameters).fetchall()


def await_condition(predicate, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            value = predicate()
        except sqlite3.OperationalError:
            value = None
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("observable checkpoint did not arrive")


@contextmanager
def process(args, env=None):
    proc = subprocess.Popen(
        [*CLI, *map(str, args)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, env=dict(RUN_ENV, **(env or {})), start_new_session=True)
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.stdin.close()
            try:
                proc.wait(timeout=9)
            except subprocess.TimeoutExpired:
                kill_process_group(proc)
        proc.stdin.close()
        proc.stdout.close()


def kill_process_group(proc):
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait(timeout=4)


class Proxy:
    def __init__(self, root, profile="consultable"):
        self.root = root
        self.state = root / "state"
        self.policy = root / "policy.json"
        self.policy_workspace = root / "policy/workspace"
        self.ledger = root / "accounting/workspace/.axiom/host/ledger.sqlite3"
        self.fixture = self.state / "fixture.sqlite3"
        self.host_policy = root / "host.json"
        json_file(self.host_policy, {"schema": "axiom.host.policy.v1",
                                     "capabilities": ["reserve.local.v1"],
                                     "peer_mode": "http" if profile == "consultable" else "http_opaque",
                                     "workers": 2, "budget_limit": 10})
        self.config = root / "config.json"
        self.configure(profile)
        self.counter = 0

    def configure(self, profile, barrier=None):
        json_file(self.config, {
            "schema": "axiom.dogfood.proxy.config.v1",
            "accounting_workspace": "accounting/workspace",
            "policy_workspace": "policy/workspace", "workspace_policy": "policy.json",
            "host_policy": "host.json",
            "http": {"host": "127.0.0.1", "port": 0, "profile": profile, "barrier": barrier}})

    @contextmanager
    def serve(self, **env):
        env.setdefault("AXIOM_F44_FIXED_EPOCH", "1920000060")
        with process(["dogfood", "proxy", "serve", "--config", self.config,
                      "--state-dir", self.state], env) as proc:
            self.proc = proc
            self.reader = FrameReader.from_fd(proc.stdout.fileno())
            proc.stdin.write(b'{"jsonrpc":"2.0","id":0,"method":"tools/list"}\n')
            proc.stdin.flush()
            response = self.receive_frame()
            if [tool["name"] for tool in response["result"]["tools"]] != [
                    "f44_record", "f44_status", "f44_resume"]:
                raise AssertionError(response)
            yield self

    def send(self, op, key, amount=None):
        self.counter += 1
        args = {"request_id": f"try-{self.counter}", "operation_key": key}
        if amount is not None:
            args["amount"] = amount
        request = {"jsonrpc": "2.0", "id": self.counter, "method": "tools/call",
                   "params": {"name": "f44_" + op, "arguments": args}}
        self.proc.stdin.write(json.dumps(request).encode() + b"\n")
        self.proc.stdin.flush()
        return self.counter

    def receive_frame(self):
        status, payload = self.reader.next_frame(deadline_abs=time.monotonic() + 30)
        if status != "frame":
            raise AssertionError(f"MCP reply unavailable ({status})")
        return json.loads(payload)

    def receive(self):
        response = self.receive_frame()
        return response["id"], response["result"]["structuredContent"]

    def call(self, op, key, amount=None):
        wanted = self.send(op, key, amount)
        identifier, payload = self.receive()
        if wanted != identifier:
            raise AssertionError("MCP correlation mismatch")
        return payload

    def disable(self):
        return command("dogfood", "proxy", "disable", "--state-dir", self.state)

    def export(self):
        path = self.root / "export.json"
        response = command("dogfood", "proxy", "export", "--state-dir", self.state, "--output", path)
        payload = json.loads(path.read_bytes())
        digest = payload.pop("export_sha256")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        if hashlib.sha256(canonical).hexdigest() != digest or response["export_sha256"] != digest:
            raise AssertionError("proxy export digest mismatch")
        return payload


class Phase44DogfoodTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="f44-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_proxy_admission_budget_disable_and_export(self):
        proxy = Proxy(self.root)
        with proxy.serve():
            self.assertEqual(proxy.call("record", "policy", 9)["error"], "TOOL_NOT_AUTHORIZED")
            first = proxy.call("record", "a", 4)
            self.assertEqual(first["state"], "COMPLETED")
            self.assertEqual(proxy.call("record", "b", 7)["error"], "BUDGET_EXCEEDED")
            self.assertEqual(proxy.call("record", "a", 3)["error"], "KEY_CONFLICT")
            self.assertEqual(proxy.call("record", "a", 4)["state"], "COMPLETED")
            self.assertEqual(proxy.call("record", "c", 6)["state"], "COMPLETED")
            self.assertEqual(proxy.disable()["status"], "DISABLED")
            self.assertEqual(proxy.call("record", "d", 1)["error"], "EFFECT_DISABLED")
            self.assertEqual(proxy.call("status", "a")["state"], "COMPLETED")
            self.assertEqual(proxy.call("resume", "a")["state"], "COMPLETED")
            result = proxy.export()
        self.assertEqual((result["balance"]["spent"], result["balance"]["reserved"]), (10, 0))
        self.assertEqual(result["admissions"], [{"window_epoch": 32000001, "count": 2}])
        self.assertEqual(result["fixture"], {"requests": 2, "effects": 2})
        self.assertEqual(result["operations"][0]["policy_identity"],
                         first["receipt"]["tool_workspace_identity"])
        self.assertEqual(read_db(proxy.ledger, "SELECT COUNT(*) FROM confirmations"), [(2,)])

    def test_quota_atomic_after_concurrent_duplicates_and_restart(self):
        proxy = Proxy(self.root)
        with proxy.serve():
            for key in ("a", "a", "b", "c"):
                proxy.send("record", key, 1)
            replies = [proxy.receive()[1] for _ in range(4)]
            self.assertTrue(all(reply["state"] in {"COMPLETED", "PREPARED", "ISSUED"}
                                for reply in replies), replies)
            self.assertEqual(proxy.call("record", "d", 1)["error"], "QUOTA_EXCEEDED")
        with proxy.serve():
            self.assertEqual(proxy.call("record", "d", 1)["error"], "QUOTA_EXCEEDED")
        with proxy.serve(AXIOM_F44_FIXED_EPOCH="1920000120"):
            self.assertEqual(proxy.call("record", "d", 1)["state"], "COMPLETED")
        self.assertEqual(read_db(proxy.fixture, "SELECT key FROM effects WHERE key='a'"), [("a",)])
        self.assertEqual(read_db(proxy.ledger, "SELECT spent,reserved FROM balance"), [(4, 0)])

    def test_actual_host_queue_returns_overload_before_barrier_release(self):
        proxy = Proxy(self.root)
        with proxy.serve(AXIOM_HOST_BARRIER_DIR=str(self.root), AXIOM_HOST_PAUSE_AFTER_PREPARED_COMMIT="1"):
            for i in range(2):
                proxy.send("record", f"q{i}", 1)
            await_condition(lambda: len(list(self.root.glob("after_prepared_commit-*.ready"))) >= 4)
            for i in range(2, 7):
                proxy.send("record", f"q{i}", 1)
            _, refusal = proxy.receive()
            self.assertEqual(refusal["error"], "QUEUE_FULL")
            self.assertEqual(read_db(proxy.ledger, "SELECT spent,reserved FROM balance"), [(0, 2)])
            self.assertEqual(read_db(proxy.fixture, "SELECT COUNT(*) FROM effects"), [(0,)])
            for i in range(7):
                (self.root / f"after_prepared_commit-q{i}.release").touch()
            replies = [proxy.receive()[1] for _ in range(6)]
            self.assertEqual(sum(reply["state"] == "COMPLETED" for reply in replies), 3)

    def test_recovery_from_prepared(self):
        proxy = Proxy(self.root)
        with proxy.serve(AXIOM_HOST_BARRIER_DIR=str(self.root), AXIOM_HOST_PAUSE_AFTER_PREPARED_COMMIT="1"):
            proxy.send("record", "a", 4)
            await_condition((self.root / "after_prepared_commit-a.ready").exists)
            self.assertEqual(read_db(proxy.ledger, "SELECT state FROM requests"), [("PREPARED",)])
            self.assertEqual(read_db(proxy.fixture, "SELECT COUNT(*) FROM effects"), [(0,)])
            kill_process_group(proxy.proc)
        with proxy.serve():
            self.assertEqual(proxy.call("resume", "a")["state"], "COMPLETED")
        self.assertEqual(read_db(proxy.fixture, "SELECT COUNT(*) FROM effects"), [(1,)])

    def _recover_after_effect(self, profile):
        proxy = Proxy(self.root, profile)
        proxy.configure(profile, "after_record")
        with proxy.serve():
            proxy.send("record", "a", 4)
            await_condition(lambda: read_db(proxy.fixture, "SELECT id FROM effects"))
            self.assertEqual(read_db(proxy.ledger, "SELECT state FROM requests"), [("ISSUED",)])
            self.assertEqual(read_db(proxy.ledger, "SELECT COUNT(*) FROM confirmations"), [(0,)])
            kill_process_group(proxy.proc)
        proxy.configure(profile)
        with proxy.serve():
            result = proxy.call("resume", "a")
            exported = proxy.export()
        self.assertEqual(exported["fixture"]["effects"], 1)
        self.assertEqual(read_db(proxy.fixture, "SELECT COUNT(*) FROM http_requests WHERE method='POST'"), [(1,)])
        return result, exported

    def test_recovery_from_unacknowledged_http_consultable(self):
        result, exported = self._recover_after_effect("consultable")
        self.assertEqual(result["state"], "COMPLETED", result)
        self.assertEqual((exported["balance"]["spent"], exported["balance"]["reserved"]), (4, 0))
        self.assertEqual(exported["fixture"]["requests"], 2)

    def test_recovery_from_unacknowledged_http_opaque(self):
        result, exported = self._recover_after_effect("opaque")
        self.assertEqual(result["state"], "UNCERTAIN", result)
        self.assertEqual((exported["balance"]["spent"], exported["balance"]["reserved"]), (0, 4))
        self.assertEqual(exported["fixture"]["requests"], 1)

    def test_recovery_from_persisted_confirmation(self):
        proxy = Proxy(self.root)
        with proxy.serve(AXIOM_HOST_BARRIER_DIR=str(self.root), AXIOM_HOST_PAUSE_AFTER_CONFIRM_PERSIST="1"):
            proxy.send("record", "a", 4)
            await_condition((self.root / "after_confirm_persist-a.ready").exists)
            self.assertEqual(read_db(proxy.ledger, "SELECT peer_status FROM confirmations"), [("APPLIED",)])
            self.assertEqual(read_db(proxy.ledger, "SELECT spent,reserved FROM balance"), [(0, 4)])
            kill_process_group(proxy.proc)
        with proxy.serve():
            self.assertEqual(proxy.call("resume", "a")["state"], "COMPLETED")
        self.assertEqual(read_db(proxy.fixture, "SELECT method FROM http_requests"), [("POST",)])
        self.assertEqual(read_db(proxy.ledger, "SELECT spent,reserved FROM balance"), [(4, 0)])

    def test_disable_fences_request_already_issued(self):
        proxy = Proxy(self.root)
        proxy.configure("consultable", "before_record")
        with proxy.serve():
            proxy.send("record", "cut", 4)
            await_condition(lambda: read_db(proxy.ledger, "SELECT state FROM requests") == [("ISSUED",)])
            self.assertEqual(proxy.disable()["status"], "DISABLED")
            (proxy.state / "fixture-barrier.release").touch()
            proxy.receive()
            self.assertEqual(proxy.call("status", "cut")["state"], "FAILED_KNOWN")
            self.assertEqual(proxy.export()["fixture"]["effects"], 0)
        self.assertEqual(read_db(proxy.ledger, "SELECT spent,reserved FROM balance"), [(0, 0)])

    def batch_fixture(self):
        batch = materialize_batch_workspace(self.root / "batch")
        return Path(batch["wsroot"]), self.root / "batch.sqlite3"

    def ingest(self, ws, store, source, rc=0):
        return command("dogfood", "batch", "ingest", "--workspace", ws,
                       "--store", store, "--input", source, rc=rc)

    def report(self, store):
        return command("dogfood", "batch", "report", "--store", store, "--json")

    def _upgrade_policy(self, pilot, root, policy, kind, boundary):
        scenario = ROOT / "examples/fubu_phase44" / pilot
        package = scenario / "policy-change" / kind / "package.json"
        name = f"{pilot}_authorize"
        if pilot == "proxy":
            baseline = root / ".pilot/manifest.json"
            registry = root.parent / "registry"
        else:
            baseline = root.parent / "manifest.json"
            registry = root.parent / "registry"
        ops = ["pkg", "workspace", "--root", root]
        command(*ops, "publish", "--package", package, "--registry", registry,
                "--policy", policy, "--json")
        manifest = json.loads(baseline.read_bytes())
        for entry in manifest["roots"]:
            if entry["name"] == name:
                entry["version"] = "1.1.0"
        candidate = json_file(self.root / f"{pilot}-{kind}-manifest.json", manifest)
        lock = self.root / f"{pilot}-{kind}-lock.json"
        command(*ops, "lock", "--manifest", candidate, "--registry", registry,
                "--policy", policy, "--output", lock, "--json")
        built = command(*ops, "build", "--lock", lock, "--offline", "--policy", policy, "--json")
        current_path = root / ".axiom/workspace/current.json"
        initial_bytes = current_path.read_bytes()
        current = json.loads(initial_bytes)
        token = f"{current['generation']}:{current['snapshot_sha256']}"
        new_target = f"{name}@1.1.0:authorize"
        proposal = {"schema": workspace.SCHEMA_PROPOSAL, "expected_current": token,
                    "scope": "contract_change", "operation": "upgrade_package",
                    "target": f"{name}@1.0.0:authorize", "affected_callers": [],
                    "candidate_lock_sha256": built["result"]["lock_sha256"],
                    "change": {"old_version": "1.0.0", "new_version": "1.1.0"},
                    "cases": [
                        {"target": new_target, "input": [4], "expected": 4, "kind": "reference"},
                        {"target": new_target, "input": [boundary], "expected": boundary,
                         "kind": "regression"}]}
        if pilot == "batch":
            proposal["cases"] += [
                {"target": "batch_count@1.0.0:delta", "input": [0, 0], "expected": 1, "kind": "reference"},
                {"target": "batch_count@1.0.0:delta", "input": [1, 1], "expected": 0, "kind": "regression"},
                {"target": "batch_sum@1.0.0:add", "input": [3, 4], "expected": 7, "kind": "reference"},
                {"target": "batch_sum@1.0.0:add", "input": [10, 1], "expected": 11, "kind": "regression"}]
        prop = json_file(self.root / f"{pilot}-{kind}-proposal.json", proposal)
        auth = json_file(self.root / f"{pilot}-{kind}-authorization.json", {
            "schema": workspace.SCHEMA_AUTHORIZATION, "expected_current": token,
            "proposal_sha256": workspace.obj_sha256(proposal), "allowed_scope": "contract_change",
            "policy_sha256": manifest["policy_sha256"]})
        plan = self.root / f"{pilot}-{kind}-plan.json"
        preview = command(*ops, "preview", "--proposal", prop, "--authorization", auth,
                          "--policy", policy, "--output", plan, "--json",
                          rc=0 if kind == "broader" else 1)
        if kind == "narrower":
            self.assertEqual(preview["status"], "PRE_NARROWED", preview)
            self.assertIn('"amount": ' + str(boundary), json.dumps(preview), preview)
            self.assertEqual(current_path.read_bytes(), initial_bytes)
            self.assertFalse(plan.exists())
            return None, current
        compat = preview["result"]["upgrade"]["exports"][f"{name}@1.0.0:authorize"]["compatibility"]
        self.assertTrue(compat["pre_implication"] and compat["post_implication"])
        result = command(*ops, "apply", "--plan", plan, "--authorization", auth,
                         "--policy", policy, "--expected-current", token, "--json")
        self.assertEqual(result["status"], "APPLIED")
        return result["result"], current

    def test_proxy_upgrade_widening_and_rollback(self):
        proxy = Proxy(self.root)
        with proxy.serve():
            self.assertEqual(proxy.call("record", "new", 9)["error"], "TOOL_NOT_AUTHORIZED")
            base = proxy.call("record", "old", 1)
            self.assertEqual(base["state"], "COMPLETED")
            current, previous = self._upgrade_policy("proxy", proxy.policy_workspace, proxy.policy,
                                                     "broader", 9)
            new = proxy.call("record", "new", 9)
            self.assertEqual(new["state"], "COMPLETED")
            self.assertEqual(new["receipt"]["tool_workspace_identity"]["token"], current["token"])
            self.assertEqual(base["receipt"]["workspace_token"], new["receipt"]["workspace_token"])
            command("pkg", "workspace", "--root", proxy.policy_workspace, "rollback",
                    "--snapshot", previous["snapshot_sha256"], "--policy", proxy.policy,
                    "--expected-current", current["token"], "--json")
            self.assertEqual(proxy.call("status", "new")["state"], "COMPLETED")
            self.assertEqual(proxy.call("record", "after-rollback", 9)["error"], "TOOL_NOT_AUTHORIZED")
        self.assertEqual(read_db(proxy.fixture, "SELECT COUNT(*) FROM effects"), [(2,)])

    def test_proxy_upgrade_narrowing_preserves_effect_fixture(self):
        proxy = Proxy(self.root)
        with proxy.serve():
            self._upgrade_policy("proxy", proxy.policy_workspace, proxy.policy, "narrower", 8)
            self.assertEqual(proxy.call("record", "boundary", 8)["state"], "COMPLETED")
        self.assertEqual(read_db(proxy.fixture, "SELECT COUNT(*) FROM effects"), [(1,)])

    def test_batch_upgrade_widening_uses_active_snapshot(self):
        ws, store = self.batch_fixture()
        policy = ws.parent / "policy.json"
        self.assertEqual(self.ingest(ws, store, INPUTS / "over-domain.ndjson", rc=2)["error"],
                         "POLICY_DENIED")
        current, _previous = self._upgrade_policy("batch", ws, policy, "broader", 1100)
        self.assertEqual(self.ingest(ws, store, INPUTS / "l1.ndjson")["committed"], 3)
        receipt = self.ingest(ws, store, INPUTS / "over-domain.ndjson")
        self.assertEqual(receipt["workspace"]["token"], current["token"])
        self.assertEqual(receipt["committed"], 1)
        self.assertEqual(self.report(store)["schema_version"], 1)

    def test_batch_upgrade_narrowing_leaves_v1_intact(self):
        ws, store = self.batch_fixture()
        self.ingest(ws, store, INPUTS / "l1.ndjson")
        before = self.report(store)
        self._upgrade_policy("batch", ws, ws.parent / "policy.json", "narrower", 1000)
        self.assertEqual(self.report(store), before)
        boundary = self.root / "boundary.ndjson"
        boundary.write_text('{"batch_id":"boundary","key":"A","amount":1000,"sequence":1}\n')
        self.assertEqual(self.ingest(ws, store, boundary)["committed"], 1)

    def test_batch_rejects_frame_and_store_shape_without_writes(self):
        from axiomc.dogfood_batch import _V1_DDL

        ws, store = self.batch_fixture()
        fixture = self.root / "frame.ndjson"
        valid = b'{"batch_id":"limit","sequence":1,"key":"ascii","amount":3}'
        invalid_frames = {
            "FRAME_TOO_LARGE": valid + b" " * (16384 - len(valid)) + b"\n",
            "BAD_FRAME_NO_LF": valid,
            "BAD_FRAME_JSON": valid.replace(b'"amount":3', b'"amount":3,"amount":3') + b"\n",
            "BAD_ID": valid.replace(b'"ascii"', b'"ascii\\n"') + b"\n",
            "BAD_AMOUNT": valid.replace(b'"amount":3', b'"amount":true') + b"\n",
        }
        for code, frame in invalid_frames.items():
            with self.subTest(code=code):
                fixture.write_bytes(frame)
                self.assertEqual(self.ingest(ws, store, fixture, rc=2)["error"], code)
                self.assertFalse(store.exists())
        fixture.write_bytes(valid + b" " * (16383 - len(valid)) + b"\n")
        self.assertEqual(self.ingest(ws, store, fixture)["committed"], 1)

        incompatible = self.root / "incompatible.sqlite3"
        with closing(sqlite3.connect(incompatible)) as conn, conn:
            conn.executescript(_V1_DDL.replace("amount INTEGER NOT NULL", "amount TEXT NOT NULL", 1))
            conn.execute("INSERT INTO meta VALUES('schema', 'axiom.dogfood.batch.store.v1')")
            conn.execute("PRAGMA user_version=1")
        refused = command("dogfood", "batch", "migrate", "--store", incompatible, rc=2)
        self.assertEqual(refused["error"], "STORE_SCHEMA_INCOMPATIBLE")
        self.assertEqual(read_db(incompatible, "PRAGMA user_version"), [(1,)])
        self.assertEqual(read_db(incompatible,
                                 "SELECT name FROM sqlite_schema WHERE name='agg_batch'"), [])

    def test_proxy_closed_tool_schema_and_ascii_ids(self):
        proxy = Proxy(self.root)
        with proxy.serve():
            proxy.proc.stdin.write(b'{"jsonrpc":"2.0","id":0,"method":"tools/list"}\n')
            proxy.proc.stdin.flush()
            tools = proxy.receive_frame()["result"]["tools"]
            self.assertTrue(all(tool["inputSchema"]["additionalProperties"] is False for tool in tools))
            self.assertEqual(proxy.call("record", "key\n", 1)["error"], "BAD_REQUEST")
            self.assertEqual(proxy.call("record", "key", True)["error"], "BAD_REQUEST")
            self.assertEqual(proxy.call("record", "key", 11)["error"], "BAD_REQUEST")
            self.assertEqual(proxy.export()["fixture"]["effects"], 0)

    def test_batch_reference_collisions_and_reentry(self):
        ws, store = self.batch_fixture()
        original = self.ingest(ws, store, INPUTS / "l1.ndjson")
        self.assertEqual(original["committed"], 3)
        self.assertEqual(self.ingest(ws, store, INPUTS / "l1.ndjson")["duplicates"], 3)
        bad = self.root / "bad.ndjson"
        bad.write_text('{"batch_id":"L1","sequence":2,"key":"A","amount":5}\n', encoding="utf-8")
        self.assertEqual(self.ingest(ws, store, bad, rc=2)["error"], "IDENTITY_CONFLICT")
        self.assertEqual(self.ingest(ws, store, INPUTS / "over-domain.ndjson", rc=2)["error"], "POLICY_DENIED")
        self.assertEqual(self.ingest(ws, store, INPUTS / "l2.ndjson")["committed"], 1)
        self.assertEqual(read_db(store, "SELECT batch_id,cursor FROM batches ORDER BY batch_id"),
                         [("L1", 3), ("L2", 1)])
        result = self.report(store)
        self.assertEqual((result["records"], result["sum_amount"]), (4, 13))
        self.assertEqual(result["keys"], [{"key": "A", "records": 3, "sum_amount": 11},
                                          {"key": "B", "records": 1, "sum_amount": 2}])

    def test_batch_commit_boundaries_and_migration_restore(self):
        ws, store = self.batch_fixture()
        args = ["dogfood", "batch", "ingest", "--workspace", ws, "--store", store,
                "--input", INPUTS / "l1.ndjson"]
        barriers = {"AXIOM_F44_BATCH_BARRIER_DIR": str(self.root)}
        with process(args, barriers) as proc:
            await_condition((self.root / "before_commit-L1-1.arrived").exists)
            self.assertEqual(read_db(store, "SELECT COUNT(*) FROM facts"), [(0,)])
            kill_process_group(proc)
        with process(args, barriers) as proc:
            (self.root / "before_commit-L1-1.release").touch()
            await_condition((self.root / "after_commit-L1-1.arrived").exists)
            self.assertEqual(read_db(store, "SELECT cursor FROM batches"), [(1,)])
            kill_process_group(proc)
        self.assertEqual(self.ingest(ws, store, INPUTS / "l1.ndjson")["committed"], 2)
        self.ingest(ws, store, INPUTS / "l2.ndjson")
        initial = self.report(store)
        backup = self.root / "backup.sqlite3"
        with closing(sqlite3.connect(store)) as source, closing(sqlite3.connect(backup)) as target:
            source.backup(target)
        digest = hashlib.sha256(backup.read_bytes()).hexdigest()
        migration = ["dogfood", "batch", "migrate", "--store", store]
        with process(migration, barriers) as proc:
            await_condition((self.root / "before_migrate_commit-migration-2.arrived").exists)
            self.assertEqual(self.report(store), initial)
            kill_process_group(proc)
        self.assertEqual(self.report(store), initial)
        self.assertEqual(command(*migration)["status"], "MIGRATED")
        self.assertEqual(command(*migration)["status"], "ALREADY_V2")
        final = self.report(store)
        self.assertEqual(final["schema_version"], 2)
        self.assertEqual(final["batches"], [
            {"batch_id": "L1", "keys": [{"key": "A", "records": 2, "sum_amount": 10},
                                        {"key": "B", "records": 1, "sum_amount": 2}]},
            {"batch_id": "L2", "keys": [{"key": "A", "records": 1, "sum_amount": 1}]}])
        self.assertEqual(self.ingest(ws, store, INPUTS / "l1.ndjson")["committed"], 0)
        self.assertEqual(self.report(store), final)
        self.assertEqual(self.report(backup), initial)
        self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(), digest)


if __name__ == "__main__":
    unittest.main()
