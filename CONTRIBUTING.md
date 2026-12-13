# Contributing to AXIOM-0 (`0.9.0-alpha`)

Dual-licensed under Apache-2.0 OR MIT. Every change must align with `spec/SPEC_v0.9_Semantic_Draft.md`, compile cleanly under GCC `-Wall -Wextra -Werror` with AddressSanitizer and UndefinedBehaviorSanitizer enabled in CI, and never weaken or delete frozen regression tests in `tests/adversarial/`.

## Governance in one paragraph

Whoever implements a phase does not close it. The executor's maximum
status is `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` requires an external
auditor to re-execute the adversarial matrix against the delivered
artifact. Phase status lives in `REMEDIATION_STATUS_v0.9.0-alpha.md`
(single source of truth, mirrored in the README and the site).
The site and playground plan is `docs/project/SITE_BLUEPRINT.md`;
documentation changes land in the repo first and the site is generated
from it. Agents: start from `AGENTS.md` and `llms.txt`.
