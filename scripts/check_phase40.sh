#!/usr/bin/env bash
# G40 gate script: canonical CLI flow (publish -> lock -> build -> graph ->
# context -> bootstrap preview/apply) plus the dedicated suite, which
# carries the RESOLVE/COMPOSE/EDIT/UPGRADE/CONTEXTO negative gates.
# Everything runs in a temp root; no versioned file is changed, the phase
# is not opened and no provider is invoked. Exits non-zero on any failure.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
AXIOM="${AXIOM:-$ROOT/.venv/bin/axiom}"
if [ ! -x "$AXIOM" ]; then AXIOM="axiom"; fi
PY="${PYTHON:-python3}"
R="$(mktemp -d "${TMPDIR:-/tmp}/axiom-f40-check.XXXXXX")"
trap 'rm -rf "$R"' EXIT
mkdir -p "$R/ws" "$R/reg"
export F40_R="$R"

"$PY" - <<'PY'
import hashlib, json, os
from pathlib import Path
R = Path(os.environ["F40_R"])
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
R = Path(os.environ["F40_R"])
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

"$AXIOM" pkg workspace --root "$R/ws" graph --snapshot "$(python3 -c "import json,os;print(json.load(open(os.environ['F40_R']+'/build.json'))['result']['snapshot_sha256'])")" \
  --json > "$R/graph.json"
"$AXIOM" pkg workspace --root "$R/ws" context \
  --snapshot "$(python3 -c "import json,os;print(json.load(open(os.environ['F40_R']+'/build.json'))['result']['snapshot_sha256'])")" \
  --target base@1.0.0:inc5 --budget-tokens 12000 --json > "$R/context.json"
"$AXIOM" pkg workspace --root "$R/ws" preview --proposal "$R/bootstrap.json" \
  --authorization "$R/bootstrap-auth.json" --policy "$R/policy.json" \
  --output "$R/bootstrap-plan.json" --json > "$R/preview.json"
"$AXIOM" pkg workspace --root "$R/ws" apply --plan "$R/bootstrap-plan.json" \
  --authorization "$R/bootstrap-auth.json" --policy "$R/policy.json" \
  --expected-current none --json > "$R/apply.json"

"$PY" - <<'PY'
import json, os
from pathlib import Path
R = Path(os.environ["F40_R"])
for name in ("graph.json", "context.json", "preview.json", "apply.json"):
    d = json.loads((R / name).read_text())
    assert d["diagnostic"]["code"] == "OK", (name, d)
print("canonical CLI flow OK:", {n: json.loads((R / n).read_text())["status"]
                                 for n in ("graph.json", "context.json", "preview.json", "apply.json")})
PY

"$PY" -B -m unittest tests.adversarial.test_phase40_workspace_suite
echo "check_phase40: ALL GATES PASS"
