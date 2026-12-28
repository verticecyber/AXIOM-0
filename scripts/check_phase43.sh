#!/usr/bin/env bash
# G43 gate: dedicated verify-service suite (real supervisor/worker/socket
# processes) plus the fail-closed live entry. Logs land in $F43_EVIDENCE
# (default ~/axiom-f43-tmp/evidence43), outside the source tree, and a
# JSON status file lists every step with its rc and log hash.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="python3"; fi
EVIDENCE="${F43_EVIDENCE:-$HOME/axiom-f43-tmp/evidence43}"
export F43_EVIDENCE="$EVIDENCE"
mkdir -p "$EVIDENCE/logs"
export PYTHONDONTWRITEBYTECODE=1
case "$(realpath "$EVIDENCE")/" in "$ROOT/"*) echo "check_phase43: FAIL: evidence inside checkout" >&2; exit 1;; esac
[ -z "$(git status --porcelain)" ] || { echo "check_phase43: FAIL: source tree not clean" >&2; exit 1; }
HEAD="$(git rev-parse HEAD)"
echo "evidence: $EVIDENCE (HEAD=$HEAD)"
STATUS="$EVIDENCE/status.json"
printf '{"head":"%s","steps":[]' "$HEAD" > "$STATUS.tmp"

record() { # name rc log
  local sha
  sha="$(sha256sum "$EVIDENCE/logs/$3" | cut -d' ' -f1)"
  printf ',\n{"name":"%s","rc":%s,"log":"logs/%s","log_sha256":"%s"}' "$1" "$2" "$3" "$sha" >> "$STATUS.tmp"
}

step() { # name logfile expect_rc -- cmd...
  local name="$1" log="$2" expect="$3"; shift 3; [ "$1" = "--" ] && shift
  echo "=== $name"
  "$@" > "$EVIDENCE/logs/$log" 2>&1
  local rc=$?
  record "$name" "$rc" "$log"
  if [ "$rc" != "$expect" ]; then
    printf '}\n' >> "$STATUS.tmp"; mv "$STATUS.tmp" "$STATUS"
    echo "check_phase43: FAIL: step $name rc=$rc expected $expect (see logs/$log)" >&2
    exit 1
  fi
}

step dedicated-suite suite.log 0 -- "$PY" -B -m unittest tests.adversarial.test_phase43_verify_service_suite
step live-unavailable live-unavailable.log 2 -- "$PY" -B -m evals.run_phase43_live
"$PY" - "$EVIDENCE/logs/live-unavailable.log" <<'PY'
import json, sys
report = json.loads(open(sys.argv[1], encoding="utf-8").read())
assert report["status"] == "UNAVAILABLE", report
assert report["attempts"] == 0, report
assert report["empirical_claim"] is False, report
print("live entry fail-closed OK:", report["reason"])
PY
rc=$?
if [ "$rc" != 0 ]; then
  printf '}\n' >> "$STATUS.tmp"; mv "$STATUS.tmp" "$STATUS"
  echo "check_phase43: FAIL: live-unavailable.json shape" >&2; exit 1
fi
printf '}\n' >> "$STATUS.tmp"; mv "$STATUS.tmp" "$STATUS"
echo "check_phase43: ALL GATES PASS (evidence in $EVIDENCE)"
