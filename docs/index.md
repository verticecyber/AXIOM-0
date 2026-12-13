# AXIOM-0 (`0.9.0-alpha` Research Preview)

**Intent as Contract. Proof as Compiler.**

AXIOM-0 is an AI-native programming language and verifiable inter-agent
protocol: the model declares a contract first — preconditions,
postconditions, effects, capabilities — and a bit-precise verifier
(Z3 QF_BV) decides whether the capsule honors it. FUBU — For Us, By Us:
a language whose client is the AI.

> **Status, without makeup.** An earlier internal baseline was
> quarantined after an external red-team audit. Phases 17–19 are
> `CLOSED_VERIFIED` — Phase 20 (taint & capabilities) closed by
> external re-audit approval of Round 4 on commit `c89b6b7`
> (2026-12-13), after Rounds 1–3 were rejected (19 + 25 + 3
> bypasses). Phase 21 is released and not yet started. Declared
> caveats: one operational cache-latency test failure on WSL `/mnt/c`,
> CI workflows not yet activated, Drive lineage not verifiable from
> the clone. Words like "zero-trust"
> return only with evidence. Single source of truth:
> `REMEDIATION_STATUS_v0.9.0-alpha.md` in the repository root.

## Start here

- [Quickstart](quickstart.md) — clone, install, check and run a capsule
- [ISA & Grammar](isa-reference.md) — capsule format and instruction set
- [Security & Remediation Status](security.md) — threat model and gates
- [MCP, LSP & Query](mcp-lsp-query.md) — the agent interface

## Complete documentation

The full project archive — master plan, governance, language reference,
paper, manifesto, phase reports, adversarial audit and re-audit
prompts — lives in [Project Documentation](project/README.md).
The executable plan for this site and the playground is the
[Site + Playground Blueprint](project/SITE_BLUEPRINT.md).

Normative semantics and explicit `0.9.x` out-of-scope boundaries:
`spec/SPEC_v0.9_Semantic_Draft.md` in the repository. For agents:
`AGENTS.md` and `llms.txt` in the repository root.
