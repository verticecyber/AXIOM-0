---
title: Scope and limits
tier: normative
lang: en
source: docs/study/limits.html
html: study/limits.html
---

# Scope and limits

Read this before you design a system on top of the language.

- Small, contract-critical capsules: policy checks, bounded arithmetic, fixed-point kernels, the boundary where a model meets a host.
- Application servers, CRUD and broad library coverage are outside this scope.
- No ambient filesystem, network, or clock. Those are `@extern` handlers the host supplies.
- No claim of constant-time, cache, or power resistance.
- No published pass@k on live models. Phase 25 closed the protocol; live-endpoint runs are still pending and fail closed.
- No hosted playground that proves: the browser playground on the landing page validates capsule shape only and never prints `PROVED`; real proof runs in a local toolchain (`axiom check`).
- Qualification is local. Install the candidate from a verified wheel or the pinned checkout.
- Filesystem, network and clock access require explicit host capabilities. Every effect crosses an explicit `@extern`/`@cap` handler supplied by the host.
- GitHub Pages hosts this English manual at `/study/` — the canonical agent route — and a generated Portuguese archive at `/documentacao/`, built from the same sources by `scripts/build_documentacao.py`. Read the archive as the filing cabinet and this manual as the course; canonical per-phase status is the Status page (version, audited commit, closing date and state per phase).
