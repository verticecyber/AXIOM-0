---
title: Status
tier: normative
lang: en
source: docs/study/status.html
html: study/status.html
---

# Status

Research preview v0.9.0-alpha. Phases close only when an external auditor re-runs the attack matrix.

An earlier internal baseline carried a GA label it had not earned. An external red-team quarantined it. The project is rebuilt phase by phase. The implementer may mark a phase `READY_FOR_REAUDIT`. Only an external re-execution may mark it `CLOSED_VERIFIED`.

| Phase | Scope | Audited commit | Closed | State |
| --- | --- | --- | --- | --- |
| 17 · AX-TRUTH | Quarantine and honest status | `—` | 2026-12-14* | Closed (Verified) |
| 18 · AX-PARSE-SAFE | Parser safety, no silent truncation | `—` | 2026-12-14* | Closed (Verified) |
| 19 · AX-SOUND-SMT | Bit-precise proof, no vacuous PRE | `—` | 2026-12-14* | Closed (Verified) |
| 20 · AX-TAINT-CAP | Taint lattice, GATE, capability policy | `c89b6b7` | 2026-12-13 | Closed (Verified), Round 4 |
| 21 · AX-MERKLE-SEC | Content-addressed identity | `65d479f` | 2026-12-14 | Closed (Verified) |
| 22 · AX-NATIVE-SAFE | Native compiler memory safety | `71eab72` | 2026-12-14 | Closed (Verified), Round 2 |
| 23 · AX-BACKEND-PARITY | C11, Wasm, x86_64 differentials | `3d03410` | 2026-12-14 | Closed (Verified) |
| 24 · AX-PROTO-ZERO-TRUST | Authenticated inter-agent protocol | `794aeed` | 2026-12-14 | Closed (Verified), Round 2 |
| 25 · AX-EVAL-REAL | Live models, real token accounting | `8103b9c` | 2026-12-14 | Closed (Verified), Round 2 — live runs still pending external execution (fail-closed unavailable; does not reopen the phase) |
| 26 · AX-TIER-FIDELITY | Tier fidelity across MCP, graph, registry, LSP, equivalence | `72d9a296` | 2026-12-17 | Closed (Verified) |
| 27 · AX-FUZZ-PROPERTY | Fuzz requires an output property | `24abd7e9` | 2026-12-17 | Closed (Verified) |
| 28 · AX-FIRST-CONTACT | Executable quickstart, typed receipts | `7338103d` | 2026-12-17 | Closed (Verified) |
| 29 · AX-DIAGNOSTICS | Localized LSP diagnostics | `c9be9b4f` | 2026-12-19 | Closed (Verified) |
| 30 · AX-CONTEXT-JOURNAL | Deterministic context briefing, signed journal, unified v1.0 header | `1ed7f85e` | 2026-12-19 | Closed (Verified) |
| 31 · AX-EDIT-ALGEBRA | Surgical edit algebra, semantic diff, shadow execution | `6164fcd7` | 2026-12-19 | Closed (Verified) |
| 32 · AX-NEGOTIATE | Z3-assisted typed negotiation protocol | `69a8cb89` | 2026-12-20 | Closed (Verified) |
| 33 · AX-TRANSPORT-REAL | Real mTLS transport and real MCP client | `4c30ed3b` | 2026-12-20 | Closed (Verified) |
| 34 · AX-NEGOTIATE-MP | Real multi-process negotiation over mTLS | `5c2fda96` | 2026-12-20 | Closed (Verified) |
| 35 · AX-DOC-EXAMPLES | Complete documentation and thirty real use cases | `348685d2` | 2026-12-21 | Closed (Verified) |
| 36 · AX-SITE-TRUTH-AND-AI-FIRST | Single truth on the live site, AI-only surface, post-F35 hardening | `87422bc9` | 2026-12-21 | Closed (Verified) |
| 37 · AX-AGENT-MODE | Agent-first documentation surfaces and clean Markdown mirrors | `59123bd4` | 2026-12-22 | Closed (Verified) |
| 38 · AX-ADOPTION | Adoption and reproducible path | `5b2c4083` | 2026-12-23 | Closed (Verified) |
| 39 · AX-LOCAL-ORACLE | Local agent loop and proof provenance | `125a3c0d` | 2026-12-25 | Closed (Verified) |
| 40 · AX-WORKSPACE | Workspace composition and upgrades | `b692956f` | 2026-12-25 | Closed (Verified) |
| 41 · AX-HOST-ABI | Host capabilities, structured execution and recoverable state | `20439b94` | 2026-12-27 | Closed (Verified) |
| 42 · AX-STDLIB-RELEASE | Minimal standard library, installation and release candidate | `217ffcf4` | 2026-12-28 | Closed (Verified) |
| 43 · AX-VERIFY-SERVICE | Private verification pilot and separately admitted live evaluation | `641c200b` | 2026-12-29 | Closed (Verified) |
| 44 · F44 | Local dogfood and v1 technical decision | `4b54b1c8` | 2026-12-30 | Closed (Verified) |

Canonical status at v0.9.0-alpha (0.9.0a1): Phases 17–39 are CLOSED_VERIFIED; Phase 40 is CLOSED_VERIFIED. Phase 41 is CLOSED_VERIFIED. Phase 42 is CLOSED_VERIFIED. Phase 43 is CLOSED_VERIFIED on 641c200b with operator acceptance and an explicit live-evidence waiver. Phase 44 is CLOSED_VERIFIED. Phase 44 closed on 4b54b1c8. Commits above are the independently re-audited HEADs recorded by the peer verdicts (*Phases 17–19 closed with the first remediation cycle on 2026-12-14; no per-phase commit was recorded for them). Phase 20 closed on c89b6b7 after rounds 1–3 were rejected. Phases 21–25 closed by peer re-audit on 2026-12-14. Phases 26–38 closed sequentially by independent peer re-audits (Phase 26 after the R15 gate fix on 72d9a296; Phase 37 on 59123bd4, R2, with the mandatory AGENTS.md correction; Phase 38 on 5b2c4083, peer R4/R5, candidate c15ddfd0 published byte-identical). Live LLM runs under AX-EVAL-PROTO-001 are still pending and fail closed. The names zero-trust and bit-for-bit parity belong to closed phases and mean only the verdicts those phases recorded.

## How to read a claim

- Normative — the rule the 0.9.0-alpha toolchain is supposed to enforce.
- Evidence — a report of what an auditor actually ran.
- Plan — intention. Not a capability.
- Historical — the quarantined v2.0.0 baseline. Do not treat it as current.
