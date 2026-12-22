---
title: Limits of 0.9.x
tier: normative
lang: en
source: docs/study/limits.html
html: study/limits.html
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
- No hosted playground that proves: the browser playground on the landing page validates capsule shape only and never prints PROVED; real proof runs in a local toolchain (axiom check).
- No stable published package: 0.9.0-alpha is a research preview. Install from a repository checkout (pip install -e .); syntax, CLI and APIs may change between 0.9.x revisions.
- No general-purpose I/O: there is no ambient filesystem, network, clock or standard library. Every effect crosses an explicit @extern/@cap handler supplied by the host.
- GitHub Pages hosts this English manual at /study/ — the canonical agent route — and a generated Portuguese archive at /documentacao/, built from the same sources by scripts/build_documentacao.py. Read the archive as the filing cabinet and this manual as the course; canonical per-phase status is the Status page (version, audited commit, closing date and state per phase).

    [PreviousHow a phase closes](governance.html)
