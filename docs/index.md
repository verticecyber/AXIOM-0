# AXIOM-0 (`0.9.0-alpha` Research Preview)

**Intent as Contract. Proof as Compiler.**

AXIOM-0 is an AI-native programming language and verifiable inter-agent
protocol: the model declares a contract first — preconditions,
postconditions, effects, capabilities — and a bit-precise verifier
(Z3 QF_BV) decides whether the capsule honors it. FUBU — For Us, By Us:
a language whose client is the AI.

> **Status, without makeup.** An earlier internal baseline was
> quarantined after an external red-team audit. Phases 17–19 are
> `CLOSED_VERIFIED`. Phase 20 (taint & capabilities) had Rounds 1–2
> rejected by external re-audit (19 + 25 bypasses); Round 3 is
> `READY_FOR_REAUDIT`, under local validation by the maintainer, and is
> **not** closed. Phase 21 remains blocked. Words like "zero-trust"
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
