---
title: Content-Addressed Registry, Macaroon Tokens, `!AXIOM-MSG` & Replay (`0.9.0-alpha`)
tier: reference
lang: pt
source: docs/registry-net-replay.md
html: documentacao/runtime/registry-net-replay/index.html
---

# Content-Addressed Registry, Macaroon Tokens, `!AXIOM-MSG` & Replay (`0.9.0-alpha`)

Security Notice: In `0.9.0-alpha`, `axucan1.` is a symmetric `HMAC-SHA256` macaroon (not asymmetric `Ed25519` UCAN), `!AXIOM-MSG` runs over unencrypted TCP without mutual authentication, and `.axtape.json` is unsigned. Full mTLS 1.3, asymmetric `Ed25519` `axucan2.`, and signed replay tapes are scheduled in Phase 24.
