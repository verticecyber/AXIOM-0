# AXIOM-0

**Intent as Contract. Proof as Compiler.**

AXIOM-0 is an AI-native programming language and verifiable inter-agent
protocol, designed for the way language models actually work: generating
tokens under uncertainty, without persistent memory, inside a finite
context budget.

Instead of asking a model to "write correct code and hope", AXIOM-0 makes
the model declare a contract first — preconditions, postconditions, effects,
capabilities — and lets a bit-precise verifier decide whether the capsule
honors it.

## Status

> **Research preview — v0.9.0-alpha, under adversarial remediation.**
>
> An earlier internal baseline was quarantined after an external red-team
> audit found that several guarantees did not hold. The project is being
> rebuilt phase by phase, each phase closing only after independent
> re-audit re-executes the adversarial test matrix. Claims in this README
> are limited to what the current phase gates have verified.

- Phases 17–19 (truth/quarantine, parser safety, sound SMT): closed after
  external re-audit.
- Phase 20 (taint & capabilities): implemented, awaiting external
  re-audit before public code snapshot.
- Phases 21–25 (Merkle-DAG identity, native safety, backend parity,
  zero-trust protocol, real evaluation): in progress.

## Core ideas

- **Capsules, not files.** The unit of code is a small SSA capsule with a
  machine-checkable contract (`PRE` / `POST` / `TEST`) attached to the body.
- **Bit-precise proof.** `Int64` is verified as `BitVec(64)` in Z3 (QF_BV),
  so overflow, division and shift semantics match the hardware exactly.
  `PROVED` means the postcondition holds for every input satisfying the
  precondition — with non-vacuity checked, never assumed.
- **Epistemic taint.** Data from the outside world or from a model carries
  its origin in the type. It can only reach a capability through a `GATE`
  whose predicate is proved against an Architect-signed policy.
- **Capabilities, not ambient authority.** Effects are explicit `@cap`
  declarations governed by external policy, fail-closed without a handler.
- **Honest verdicts.** `PROVED`, `FUZZ_BOUNDED` and `RUNTIME_CHECKED` are
  disjoint statuses. Weaker tiers never print the stronger word.
- **Typed abstention.** A model that does not know can say so, structurally:
  `Escalated` results and `Union[Ok, Uncertain]` instead of fabricated
  confidence.

## What AXIOM-0 is not

- Not a general-purpose replacement for Python, Rust or C++.
- Not a production system. The 0.9.x series is a research preview for
  critical kernels: policy checks, finance arithmetic, FFI/LLM boundaries.
- Not "zero-trust" or "bit-for-bit parity" until the corresponding phases
  close under re-audit. Those words were revoked once; they return only
  with evidence.

## Playground

A static preview of the project site and playground lives in
[`docs/`](docs/index.html). The in-browser playground is a structural
preview only — real verification runs in the toolchain, not in JavaScript.

## Philosophy

**FUBU — For Us, By Us.** A language whose client is the AI: contracts
instead of comments, structured repair deltas instead of stack traces,
context budgets instead of file trees, and uncertainty as a typed value
instead of a hidden failure mode.
