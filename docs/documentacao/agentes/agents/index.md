---
title: AGENTS.md — Operational Notes for Coding Agents (`0.9.0-alpha` Research Preview)
tier: normative
lang: pt
source: AGENTS.md
html: documentacao/agentes/agents/index.html
---

# AGENTS.md — Operational Notes for Coding Agents (`0.9.0-alpha` Research Preview)

Status: Phases 17-39 `CLOSED_VERIFIED`; Phase 40 `CLOSED_VERIFIED`. Phase 41 `CLOSED_VERIFIED` on audited candidate `20439b94e7dbfce684de226444167ed9ea399df2` (local closing over R6 PASS on `2f4030f3ace8ce9545c3c6eace41ad8ae209c1ab` plus the EOF readiness fix; `docs/project/auditoria-fase41/AX-PHASE41-003_FECHAMENTO.md`). Phase 41 was promoted to `main` as `cc507f1028b4be0171b2b621437d035e011a942a` in PR #5. Phase 42 (AX-STDLIB-RELEASE) is `CLOSED_VERIFIED` on audited delivery `217ffcf439e484fe07b1d933cf36f440df8cd64b` with operator acceptance (`docs/project/auditoria-fase42/AX-PHASE42-003_FECHAMENTO.md`). Phase 42 was squash-promoted to `main` as `59b76566859f467b8b4cd8b6619a8099a00013a1` in PR #6. Phase 43 is `CLOSED_VERIFIED` on audited candidate `641c200b82aa5e6b1f90ebf0f53113f472b5a803` with operator acceptance and an explicit live-evidence waiver (`docs/project/auditoria-fase43/AX-PHASE43-006_FECHAMENTO.md`). Phase 44 is `CLOSED_VERIFIED` on audited candidate `4b54b1c8531788bc7fea5a1ad8aefcfa96b91921`, closed on 2026-12-30 (`docs/project/auditoria-fase44/AX-PHASE44-002_FECHAMENTO.md`). Phase 40 (AX-WORKSPACE) closed on audited candidate `b692956ff34642652219223289e48b850f399d4d` after independent local re-audit and real cold-session acceptance (`docs/project/auditoria-fase40/AX-PHASE40-003_FECHAMENTO.md`). Closed phases are not reopened; a phase's status means only what its independent peer re-audit recorded. Phase 39 (AX-LOCAL-ORACLE) closed on audited candidate `125a3c0d10410beb5c3f25b91bcd16ee6f9ccb69` after corrective revalidation and the operator's recorded cold-sample waiver (`docs/project/auditoria-fase39/AX-PHASE39-003_FECHAMENTO.md`). Phase 38 (AX-ADOPTION) closed by independent peer re-audits R4/R5 on candidate `c15ddfd094547e6be5f9235e6741a464cbc628fc` published byte-identical on main as `5b2c408313f2a1ca1d5c1912f4bfdd8cf5035060` (verdict archived in `docs/project/auditoria-fase38/AX-PHASE38-002_VEREDITO_PEER_R5.md`; BF38-PEER-01 post-squash sitemap correction applied in this promotion). Phase 37 (AX-AGENT-MODE) closed by independent peer re-audit R2 on `59123bd4b9cef034b3802cd131a22e59484b53bf` (verdict archived in `docs/project/auditoria-fase37/AX-PHASE37-003_VEREDITO_PEER_R2.md`; mandatory AGENTS.md status correction applied in this promotion).

- Read `spec/SPEC_v0.9_Semantic_Draft.md` for the normative `Int64`, `UInt*`, `Decimal<0..6>`, `Float32/64`, taint, and error-code (`1001..1021`) semantics.

- Connect via `axiom mcp` for local capsule checking (`axiom_check`), C11 execution (`axiom_run`), scoped GBNF (`axiom_scoped_gbnf`), CEGIS constant synthesis (`axiom_synth`), workspace graph operations (`axiom_graph_*`), context briefing (`axiom_context_pack`), verified surgical edits (`axiom_edit_*`) and shadow simulation (`axiom_simulate`).

- Experimental targets (`aarch64`, `wgsl`, `cuda`) live under `axiomc/experimental/` and require `--experimental-target` on the CLI (`experimental_ack=true` in MCP); they are not silicon-verified in CI.

- Worked examples: thirty executable use cases in `examples/casos_de_uso/` (manifest: `examples/casos_de_uso/manifest.json`), each verified through the full `axiom check` CLI path — start there before writing new capsules.

- Consult `REMEDIATION_STATUS_v0.9.0-alpha.md` (single status source) and `tests/adversarial/test_p0_regression_matrix.py` for the closed-phase evidence. Open by-design limits are declared on the status surfaces: no freshness guarantee across negotiation sessions (no nonce beyond target), GitHub Pages deploy not verified in-repo, live LLM runs pending endpoint/keys.
