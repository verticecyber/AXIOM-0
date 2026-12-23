---
title: Security Policy (`0.9.0-alpha` Research Preview)
tier: normative
lang: pt
source: SECURITY.md
html: documentacao/comece/seguranca/index.html
---

# Security Policy (`0.9.0-alpha` Research Preview)

AXIOM-0 `0.9.0-alpha` is an experimental research preview undergoing active post-audit remediation (`AX-PLAN-001 v5.1`, Phases 17–25). Do not expose `axiom mcp`, `AxiomWorkerNodeServer` (`!AXIOM-MSG`), `AxiomRegistryHTTPServer`, or untrusted `.ax`/`.l0` inputs to untrusted networks or multi-tenant hosts until Phases 18–24 are marked `CLOSED_VERIFIED`. All known red-team P0 findings are tracked as executable tests in `tests/adversarial/test_p0_regression_matrix.py`.

## Reporting

Please report suspected bypasses of closed phase gates privately via GitHub's private vulnerability reporting on this repository when available; otherwise open an issue with the affected claim/gate and a minimal reproducer, omitting weaponized detail until the maintainer responds. Findings are confirmed or refuted by re-execution against the delivered artifact, and credited in the audit trail under `docs/project/`.
