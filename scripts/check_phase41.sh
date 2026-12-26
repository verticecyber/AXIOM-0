#!/usr/bin/env bash
# G41 gate script: materialize an activated F40 workspace through the
# public CLI flow, prove the pinned F38 rules, drive the host ABI
# positive flow (submit/status/conflict) over real subprocesses, verify
# ledger + peer readbacks by independent connections, exercise the v0
# migration fixture on a copy, then run the dedicated suite.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
AXIOM="${AXIOM:-$ROOT/.venv/bin/axiom}"
if [ ! -x "$AXIOM" ]; then AXIOM="axiom"; fi
PY="${PYTHON:-python3}"
R="$(mktemp -d "${TMPDIR:-/tmp}/axiom-f41-check.XXXXXX")"
trap 'rm -rf "$R"' EXIT
mkdir -p "$R/ws" "$R/reg"
export F41_R="$R"

"$PY" - <<'PY'
import hashlib, json, os
from pathlib import Path
R = Path(os.environ["F41_R"])
pol = {"version": 1, "caps": {}, "gate": {"min_confidence_bps": 9500, "required_bounds": []}}
(R / "policy.json").write_text(json.dumps(pol, indent=2) + "\n")
psha = hashlib.sha256((R / "policy.json").read_bytes()).hexdigest()
man = {"schema": "axiom.workspace.v1",
       "roots": [{"name": "venda", "version": "1.0.0"}, {"name": "lote", "version": "1.0.0"}],
       "policy_sha256": psha}
(R / "manifest.json").write_text(json.dumps(man, indent=2) + "\n")
PY

for p in base tarifa venda lote; do
  "$AXIOM" pkg workspace --root "$R/ws" publish \
    --package "examples/fubu_phase40/$p/package.json" \
    --registry "$R/reg" --policy "$R/policy.json" --json > "$R/pub-$p.json"
done

"$AXIOM" pkg workspace --root "$R/ws" lock --manifest "$R/manifest.json" \
  --registry "$R/reg" --policy "$R/policy.json" --output "$R/workspace.lock.json" \
  --json > "$R/lock.json"

"$AXIOM" pkg workspace --root "$R/ws" build --lock "$R/workspace.lock.json" \
  --offline --policy "$R/policy.json" --json > "$R/build.json"

"$PY" - <<'PY'
import hashlib, json, os
from pathlib import Path
import sys
sys.path.insert(0, os.getcwd())
from axiomc.workspace import obj_sha256
R = Path(os.environ["F41_R"])
def status(name):
    d = json.loads((R / name).read_text())
    assert d["diagnostic"]["code"] == "OK", (name, d)
    return d
for name in ("pub-base.json", "pub-tarifa.json", "pub-venda.json", "pub-lote.json", "lock.json", "build.json"):
    status(name)
snap = status("build.json")["result"]["snapshot_sha256"]
lock = json.loads((R / "workspace.lock.json").read_text())
pol_sha = hashlib.sha256((R / "policy.json").read_bytes()).hexdigest()
prop = {"schema": "axiom.workspace.proposal.v1", "expected_current": "none",
        "scope": "implementation_only", "operation": "bootstrap", "target": None,
        "candidate_lock_sha256": obj_sha256(lock), "affected_callers": [],
        "cases": [{"target": "venda@1.0.0:checkout", "input": [0], "expected": 8, "kind": "reference"},
                  {"target": "venda@1.0.0:checkout", "input": [7], "expected": 15, "kind": "regression"}],
        "change": {"snapshot_sha256": snap}}
(R / "bootstrap.json").write_text(json.dumps(prop, indent=2) + "\n")
auth = {"schema": "axiom.workspace.authorization.v1", "expected_current": "none",
        "proposal_sha256": obj_sha256(prop), "allowed_scope": "implementation_only",
        "policy_sha256": pol_sha}
(R / "bootstrap-auth.json").write_text(json.dumps(auth, indent=2) + "\n")
print("canonical flow prepared; snapshot", snap)
PY

"$AXIOM" pkg workspace --root "$R/ws" preview --proposal "$R/bootstrap.json" \
  --authorization "$R/bootstrap-auth.json" --policy "$R/policy.json" \
  --output "$R/bootstrap-plan.json" --json > "$R/preview.json"
"$AXIOM" pkg workspace --root "$R/ws" apply --plan "$R/bootstrap-plan.json" \
  --authorization "$R/bootstrap-auth.json" --policy "$R/policy.json" \
  --expected-current none --json > "$R/apply.json"

"$PY" - <<'PY'
import json, os
from pathlib import Path
R = Path(os.environ["F41_R"])
for name in ("preview.json", "apply.json"):
    d = json.loads((R / name).read_text())
    assert d["diagnostic"]["code"] == "OK", (name, d)
print("workspace activated:", json.loads((R / "apply.json").read_text())["result"]["token"])
PY

# Materialize the pinned F38 rules and prove both capsules.
mkdir -p "$R/ws/rules"
cp examples/fubu_phase38/reserve_budget.ax "$R/ws/rules/reserve_budget.ax"
cp examples/fubu_phase38/reconcile_delta.ax "$R/ws/rules/reconcile_delta.ax"
test "$(sha256sum "$R/ws/rules/reserve_budget.ax" | cut -d' ' -f1)" = \
  "6253daf79f0b1fc4db2c4a2aae84ca9bca21386db3cd8c22119044b6b9354ef4"
test "$(sha256sum "$R/ws/rules/reconcile_delta.ax" | cut -d' ' -f1)" = \
  "ec9a7d152dd559baa8ed611d2a583c9793c800440fd3e353638aa78d9792fc5d"
"$AXIOM" check "$R/ws/rules/reserve_budget.ax" --json > "$R/check-reserve.json"
"$AXIOM" check "$R/ws/rules/reconcile_delta.ax" --json > "$R/check-reconcile.json"
"$PY" - <<'PY'
import json, os
from pathlib import Path
R = Path(os.environ["F41_R"])
for name in ("check-reserve.json", "check-reconcile.json"):
    d = json.loads((R / name).read_text())
    assert d["status"] == "PROVED", (name, d)
    assert all(c["tier"] == "SMT_PROVED" for c in d["capsules"]), (name, d)
print("both F38 rules PROVED")
PY

# Host ABI positive flow over real subprocesses + independent readbacks.
"$PY" - <<'PY'
import json, os, sqlite3, subprocess, sys
from pathlib import Path
R = Path(os.environ["F41_R"])
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
env = dict(os.environ)
env["PYTHONPATH"] = str(ROOT)
err = open(R / "serve.stderr", "wb")
proc = subprocess.Popen(
    [sys.executable, "-B", "-m", "axiomc.cli", "host", "serve",
     "--workspace", str(R / "ws"), "--workspace-policy", str(R / "policy.json"),
     "--host-policy", "examples/fubu_phase41/host-policy-reconcilable.json"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
    cwd=str(ROOT), env=env, bufsize=0)
def send(obj):
    proc.stdin.write((json.dumps(obj) + "\n").encode()); proc.stdin.flush()
def recv():
    line = proc.stdout.readline()
    assert line, "supervisor EOF"
    return json.loads(line)
send({"schema": "axiom.host.request.v1", "id": "g1", "op": "submit", "key": "k-7", "amount": 7})
rep = recv()
assert rep["status"] == "OK" and rep["result"]["state"] == "COMPLETED", rep
assert (rep["result"]["sequence"], rep["result"]["spent"], rep["result"]["reserved"]) == (1, 7, 0), rep
assert rep["receipt"]["rule_sha256"] == "6253daf79f0b1fc4db2c4a2aae84ca9bca21386db3cd8c22119044b6b9354ef4", rep
send({"schema": "axiom.host.request.v1", "id": "g2", "op": "status", "key": "k-7"})
rep2 = recv()
assert rep2["result"]["effect_id"] == rep["result"]["effect_id"], rep2
send({"schema": "axiom.host.request.v1", "id": "g3", "op": "submit", "key": "k-7", "amount": 8})
rep3 = recv()
assert rep3["error"]["code"] == "KEY_CONFLICT", rep3
proc.stdin.close()
rc = proc.wait(timeout=15)
assert rc == 0, rc
host = R / "ws" / ".axiom" / "host"
led = sqlite3.connect(f"file:{host / 'ledger.sqlite3'}?mode=ro", uri=True)
assert led.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
assert led.execute("SELECT limit_amount, spent, reserved, next_seq FROM balance").fetchone() == (10, 7, 0, 2)
assert led.execute("SELECT state FROM requests WHERE key='k-7'").fetchone()[0] == "COMPLETED"
led.close()
peer = sqlite3.connect(f"file:{host / 'peer.sqlite3'}?mode=ro", uri=True)
assert peer.execute("SELECT amount FROM effects WHERE key='k-7'").fetchone()[0] == 7
assert peer.execute("SELECT COUNT(*) FROM emissions WHERE op='EMIT'").fetchone()[0] == 1
peer.close()
print("host ABI positive flow OK")
PY

# Migration fixture on a copy of the activated workspace.
cp -a "$R/ws" "$R/ws-mig"
rm -rf "$R/ws-mig/.axiom/host"
mkdir -p "$R/ws-mig/.axiom/host"
"$PY" - <<'PY'
import os, sqlite3
from pathlib import Path
R = Path(os.environ["F41_R"])
sql = Path("examples/fubu_phase41/ledger_v0.sql").read_text()
conn = sqlite3.connect(str(R / "ws-mig" / ".axiom" / "host" / "ledger.sqlite3"))
conn.executescript(sql)
conn.commit(); conn.close()
PY
"$AXIOM" host migrate --workspace "$R/ws-mig" --workspace-policy "$R/policy.json" \
  --host-policy examples/fubu_phase41/host-policy-reconcilable.json > "$R/migrate.json"
"$PY" - <<'PY'
import json, os, sqlite3
from pathlib import Path
R = Path(os.environ["F41_R"])
rep = json.loads((R / "migrate.json").read_text())
assert rep["status"] == "OK" and rep["id"] is None, rep
assert rep["result"]["migrated_from"] == 0 and rep["result"]["next_sequence"] == 3, rep
conn = sqlite3.connect(f"file:{R / 'ws-mig/.axiom/host/ledger.sqlite3'}?mode=ro", uri=True)
assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
assert conn.execute("SELECT limit_amount, spent, reserved, next_seq FROM balance").fetchone() == (10, 7, 2, 3)
conn.close()
print("migration fixture OK")
PY

"$PY" -B -m unittest tests.adversarial.test_phase41_host_abi_suite
echo "check_phase41: ALL GATES PASS"
