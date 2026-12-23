---
title: Security & Adversarial Remediation Status (`0.9.0-alpha`)
tier: reference
lang: pt
source: docs/security.md
html: documentacao/verificacao/security/index.html
---

# Security & Adversarial Remediation Status (`0.9.0-alpha`)

CI runs GCC AddressSanitizer + UndefinedBehaviorSanitizer (`-fsanitize=address,undefined -fno-omit-frame-pointer -Werror`) on push and pull_request in `.github/workflows/ci.yml`, alongside the frozen P0 adversarial regression matrix (`tests/adversarial/test_p0_regression_matrix.py`). See `SECURITY.md` and `REMEDIATION_STATUS_v0.9.0-alpha.md` for open items scheduled across Phases 18–24.
