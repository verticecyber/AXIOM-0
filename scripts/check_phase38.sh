#!/usr/bin/env bash
set -euo pipefail
mode=${1:?expected smoke or full}
case "$(python -c 'import sys; print(f"{sys.version_info.major}{sys.version_info.minor}")')" in
  311) lock=requirements-f38-linux-x86_64-py311.lock ;;
  312) lock=requirements-f38-linux-x86_64-py312.lock ;;
  *) echo "Unsupported Python for F38 CI" >&2; exit 2 ;;
esac
python -m pip install --require-hashes -r "$lock"
python -m pip install --no-build-isolation --no-deps -e .
python -m pip check
axiom primer >/dev/null
axiom check examples/casos_de_uso/01_soma_limitada.ax --json
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | axiom mcp
python -B scripts/f38_check_fidelity.py
python -B -m unittest tests.adversarial.test_phase37_agent_mode_suite.TestPhase37AgentMode.test_contract_mirror_and_bundle_keep_clauses_comparators_and_tables -v
case "$mode" in
  smoke) ;;
  full)
    python -B -m unittest tests.adversarial.test_phase38_adoption_suite -v
    make test PYTHON="$(command -v python)"
    ;;
  *) echo "Invalid mode" >&2; exit 2 ;;
esac
