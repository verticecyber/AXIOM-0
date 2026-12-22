---
title: Limits of 0.9.x
tier: normative
lang: en
source: docs/study/limits.html
html: limits.html
---

Project

    Plan3 min

# Limits of 0.9.x

Read this before you design a system on top of the language.

Source · README.md · Out of scope

    - Small, contract-critical capsules: policy checks, bounded arithmetic, fixed-point kernels, the boundary where a model meets a host.
- Not application servers, not CRUD, not a standard library.
- No ambient filesystem, network, or clock. Those are @extern handlers the host supplies.
- No claim of constant-time, cache, or power resistance.
- No published pass@k on live models. Phase 25 closed the protocol; live-endpoint runs are still pending and fail closed.
- GitHub Pages hosts this English manual and a generated archive in Portuguese. That archive was built on 2026-12-13 and can lag the README; read it as the filing cabinet, not the status page.

    [PreviousHow a phase closes](governance.html)
