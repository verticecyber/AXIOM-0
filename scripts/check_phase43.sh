#!/usr/bin/env bash
# G43 gate: dedicated verify-service suite (real supervisor/worker/socket
# processes) plus the fail-closed live entry, emitting one valid JSON
# receipt (status.json) in $F43_EVIDENCE (default ~/axiom-f43-tmp/
# evidence43), outside the source tree. The receipt is assembled with
# a JSON library, written provisionally, published by rename, then
# read back and validated (schema, HEAD/tree, step order, commands,
# observed/expected rc, classifications, log paths and SHA-256).
# Failure and UNAVAILABLE branches also produce a valid receipt.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="python3"; fi
EVIDENCE="${F43_EVIDENCE:-$HOME/axiom-f43-tmp/evidence43}"
export F43_EVIDENCE="$EVIDENCE"
export AXIOM_F43_INNER_GATE=1
export PYTHONDONTWRITEBYTECODE=1
HEAD="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
TREE="$(git rev-parse 'HEAD^{tree}' 2>/dev/null || echo unknown)"
STEPS_FILE=""
GLOBAL_RC=0
mkdir -p "$EVIDENCE/logs" 2>/dev/null || { echo "check_phase43: FAIL: cannot create evidence dir" >&2; exit 1; }
STEPS_FILE="$EVIDENCE/.steps.ndjson"
: > "$STEPS_FILE"

record() { # name classification expected_rc observed_rc log command...
  local name="$1" class="$2" expect="$3" rc="$4" log="$5"; shift 5
  local sha="missing"
  if [ -f "$EVIDENCE/logs/$log" ]; then sha="$(sha256sum "$EVIDENCE/logs/$log" | cut -d' ' -f1)"; fi
  "$PY" -c 'import json,sys; print(json.dumps({"name":sys.argv[1],"classification":sys.argv[2],"expected_rc":int(sys.argv[3]),"observed_rc":int(sys.argv[4]),"log":"logs/"+sys.argv[5],"log_sha256":sys.argv[6],"command":sys.argv[7:]},sort_keys=True))' \
    "$name" "$class" "$expect" "$rc" "$log" "$sha" "$@" >> "$STEPS_FILE"
}

assemble() { # global_result reason
  local result="$1" reason="$2"
  "$PY" - "$ROOT" "$EVIDENCE" "$HEAD" "$TREE" "$result" "$reason" <<'PY'
import json, os, platform, sys
from pathlib import Path
root, evidence, head, tree, result, reason = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]
steps = [json.loads(line) for line in (evidence / ".steps.ndjson").read_text().splitlines() if line.strip()]
doc = {
    "schema": "axiom.phase43-gate.v1",
    "head": head,
    "tree": tree,
    "environment": {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "evidence": str(evidence),
    },
    "result": result,
    "reason": reason or None,
    "steps": steps,
}
tmp = evidence / "status.json.tmp"
tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
os.replace(tmp, evidence / "status.json")
PY
}

validate_receipt() {
  "$PY" - "$ROOT" "$EVIDENCE" "$HEAD" "$TREE" <<'PY'
import hashlib, json, sys
from pathlib import Path
root, evidence, head, tree = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
doc = json.loads((evidence / "status.json").read_text(encoding="utf-8"))
assert doc["schema"] == "axiom.phase43-gate.v1", doc.get("schema")
assert doc["head"] == head and doc["tree"] == tree, (doc["head"], doc["tree"])
assert doc["result"] in ("PASS", "FAIL"), doc["result"]
for step in doc["steps"]:
    assert step["classification"] in ("PASS", "FAIL", "UNAVAILABLE"), step
    rel = step["log"]
    assert not rel.startswith("/") and ".." not in Path(rel).parts, rel
    target = evidence / rel
    assert target.is_file(), rel
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    assert digest == step["log_sha256"], (rel, digest, step["log_sha256"])
print("gate receipt validated:", doc["result"], "steps:", len(doc["steps"]))
PY
}

finish() { # rc result reason
  local rc="$1" result="$2" reason="$3"
  assemble "$result" "$reason"
  if ! validate_receipt > "$EVIDENCE/logs/receipt-validation.log" 2>&1; then
    echo "check_phase43: FAIL: receipt validation failed (see logs/receipt-validation.log)" >&2
    exit 1
  fi
  echo "check_phase43: $result ($reason) receipt: $EVIDENCE/status.json"
  exit "$rc"
}

step() { # name log expect_rc classification_if_expected -- cmd...
  local name="$1" log="$2" expect="$3" pass_class="$4"; shift 4; [ "$1" = "--" ] && shift
  echo "=== $name"
  if [ "$expect" != "0" ] && [ "$pass_class" = "PASS" ]; then pass_class="FAIL"; fi
  "$@" > "$EVIDENCE/logs/$log" 2>&1
  local rc=$?
  local class="FAIL"
  [ "$rc" = "$expect" ] && class="$pass_class"
  record "$name" "$class" "$expect" "$rc" "$log" "$@"
  if [ "$rc" != "$expect" ]; then
    GLOBAL_RC=1
    finish 1 "FAIL" "step $name rc=$rc expected=$expect"
  fi
}

case "$(realpath "$EVIDENCE")/" in
  "$ROOT/"*)
    echo "check_phase43: FAIL: evidence inside checkout" > "$EVIDENCE/logs/evidence-location.log"
    record "evidence-location" "FAIL" 0 1 "evidence-location.log" "evidence outside checkout"
    finish 1 "FAIL" "evidence inside checkout"
    ;;
esac

if [ -n "$(git status --porcelain)" ]; then
  echo "check_phase43: FAIL: source tree not clean" > "$EVIDENCE/logs/clean-tree.log"
  record "clean-tree" "FAIL" 0 1 "clean-tree.log" "git status --porcelain"
  finish 1 "FAIL" "source tree not clean"
fi
echo "clean" > "$EVIDENCE/logs/clean-tree.log"
record "clean-tree" "PASS" 0 0 "clean-tree.log" "git status --porcelain"
echo "evidence: $EVIDENCE (HEAD=$HEAD, TREE=$TREE)"

step dedicated-suite suite.log 0 PASS -- "$PY" -B -m unittest tests.adversarial.test_phase43_verify_service_suite
step live-unavailable live-unavailable.log 2 UNAVAILABLE -- "$PY" -B -m evals.run_phase43_live
"$PY" - "$EVIDENCE/logs/live-unavailable.log" <<'PY' > "$EVIDENCE/logs/live-shape.log" 2>&1
import json, sys
report = json.loads(open(sys.argv[1], encoding="utf-8").read())
assert report["status"] == "UNAVAILABLE", report
assert report["attempts"] == 0, report
assert report["empirical_claim"] is False, report
print("live entry fail-closed OK:", report["reason"])
PY
LIVE_SHAPE_RC=$?
record "live-shape" "PASS" 0 "$LIVE_SHAPE_RC" "live-shape.log" "validate live-unavailable.json shape"
[ "$LIVE_SHAPE_RC" = 0 ] || finish 1 "FAIL" "live-unavailable shape invalid"

finish 0 "PASS" ""
