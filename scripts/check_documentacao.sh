#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "$(git rev-parse --is-shallow-repository)" == true ]]; then
  printf '%s\n' 'Documentation gate needs full Git history for sitemap dates and reference ancestry. Use a full-history worktree or fetch the missing history, then retry.' >&2
  exit 2
fi

if ! command -v node >/dev/null || [[ "$(node -p 'process.versions.node.split(".")[0]')" != 22 ]]; then
  printf '%s\n' 'Documentation gate needs Node.js 22 on PATH, as used in CI. Activate Node.js 22, then retry.' >&2
  exit 2
fi

if ! command -v python >/dev/null || ! python -c 'import platform, sys; sys.exit(not (sys.platform == "linux" and platform.machine() == "x86_64" and platform.python_implementation() == "CPython" and sys.version_info[:2] in ((3, 11), (3, 12))))'; then
  printf '%s\n' 'Documentation gate needs the pinned CPython 3.11 or 3.12 environment on Linux x86-64. Follow the maintainer section of the Quickstart.' >&2
  exit 2
fi

python -B scripts/build_documentacao.py
for phase_suite in phase26_tier_fidelity phase36_site_truth phase37_agent_mode; do
  python -B -m unittest "tests.adversarial.test_${phase_suite}_suite"
done
