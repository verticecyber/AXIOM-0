---
title: Status
tier: normative
lang: en
source: docs/study/status.html
html: status.html
---

Start

    Evidence3 min

# Status

Research preview v0.9.0-alpha. Phases close only when an external auditor re-runs the attack matrix.

Source · README.md · REMEDIATION_STATUS_v0.9.0-alpha.md

    - How to read a claim

An earlier internal baseline carried a GA label it had not earned. An external red-team quarantined it. The project is rebuilt phase by phase. The implementer may mark a phase READY_FOR_REAUDIT. Only an external re-execution may mark it CLOSED_VERIFIED.

| Phase | Scope | State |
| 17 · AX-TRUTH | Quarantine and honest status | Closed |
| 18 · AX-PARSE-SAFE | Parser safety, no silent truncation | Closed |
| 19 · AX-SOUND-SMT | Bit-precise proof, no vacuous PRE | Closed |
| 20 · AX-TAINT-CAP | Taint lattice, GATE, capability policy | Closed, Round 4 |
| 21 · AX-MERKLE-SEC | Content-addressed identity | Closed |
| 22 · AX-NATIVE-SAFE | Native compiler memory safety | Closed, Round 2 |
| 23 · AX-BACKEND-PARITY | C11, Wasm, x86_64 differentials | Closed |
| 24 · AX-PROTO-ZERO-TRUST | Authenticated inter-agent protocol | Closed, Round 2 |
| 25 · AX-EVAL-REAL | Live models, real token accounting | Closed, Round 2 (live runs pending external execution) |
| 26 · AX-TIER-FIDELITY | Tier fidelity across MCP, graph, registry, LSP, equivalence | Closed (Verified) |
| 27 · AX-FUZZ-PROPERTY | Fuzz requires an output property | Closed (Verified) |
| 28 · AX-FIRST-CONTACT | Executable quickstart, typed receipts | Closed (Verified) |
| 29 · AX-DIAGNOSTICS | Localized LSP diagnostics | Closed (Verified) |
| 30 · AX-CONTEXT-JOURNAL | Deterministic context briefing, signed journal, unified v1.0 header | Closed (Verified) |
| 31 · AX-EDIT-ALGEBRA | Surgical edit algebra, semantic diff, shadow execution | Closed (Verified) |
| 32 · AX-NEGOTIATE | Z3-assisted typed negotiation protocol | Closed (Verified) |
| 33 · AX-TRANSPORT-REAL | Real mTLS transport and real MCP client | Closed (Verified) |
| 34 · AX-NEGOTIATE-MP | Real multi-process negotiation over mTLS | Closed (Verified) |
| 35 · AX-DOC-EXAMPLES | Complete documentation and thirty real use cases | Closed (Verified) |
| 36 · AX-SITE-TRUTH-AND-AI-FIRST | Single truth on the live site, AI-only surface, post-F35 hardening | Closed (Verified) |
| 37 · AX-AGENT-MODE | Agent-first documentation surfaces and clean Markdown mirrors | Closed (Verified) |

Phases 17–35 are closed (verified). Phase 20 closed on c89b6b7 after rounds 1–3 were rejected. Phases 21–25 closed by peer re-audit on 2026-12-14 (21: 65d479f; 22: 71eab72 round 2; 23: 3d03410; 24: 794aeed round 2; 25: 8103b9c round 2). Phases 26–35 closed sequentially by independent peer re-audits (Phase 26 after the R15 gate fix on 72d9a296; Phase 35 on 348685d2, R2, carrying its mandatory corrections). Phase 36 (AX-SITE-TRUTH-AND-AI-FIRST) closed by independent peer re-audit R2 on 87422bc9 (2026-12-21). Phase 37 (AX-AGENT-MODE) is READY_FOR_REAUDIT; CLOSED_VERIFIED requires independent re-audit. Live LLM runs under AX-EVAL-PROTO-001 are still pending and fail closed. The names zero-trust and bit-for-bit parity belong to closed phases and mean only the verdicts those phases recorded.

## How to read a claim

- Normative — the rule the 0.9.0-alpha toolchain is supposed to enforce.
- Evidence — a report of what an auditor actually ran.
- Plan — intention. Not a capability.
- Historical — the quarantined v2.0.0 baseline. Do not treat it as current.

    [PreviousWhat AXIOM-0 is](overview.html)
    [NextQuickstart](quickstart.html)
