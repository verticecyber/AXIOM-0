---
title: Multi-Theory Composition, CEGIS Synthesis & Zero-Overhead Trap-Trace (`v1.2.0`)
tier: reference
lang: pt
source: docs/multitheory-cegis-traptrace.md
html: documentacao/verificacao/multitheory-cegis-traptrace/index.html
---

# Multi-Theory Composition, CEGIS Synthesis & Zero-Overhead Trap-Trace (`v1.2.0`)

AXIOM-0 `v1.2.0` closes Phase 14 (Gaps 19, 20 & 21 — `AX-SYNTH`, governed by `AX-ADR-001`):

- Per-Capsule Multi-Theory Composition (`!AXIOM v0.1 @multitheory` + `DOMAIN:`):

- Composes `@systems` (QF_BV bit-blasting), `@finance` (exact fixed-point `Decimal<S>`), `@tensor` (IEEE-754 interval arithmetic), `@stochastic` (`@infer` + `GATE`), and `@async` (`SPAWN`/`AWAIT`/Streams/Persist) in a single verified DAG.

- Adds explicit total boundary conversion opcodes: `BV_TO_INT` (`0xE061`), `INT_TO_DEC` (`0xE062`), and `DEC_TO_FLOAT` (`0xE063`) with lossless `L0 <-> L1 <-> L2` round-trip.

- CEGIS Symbolic Constant Synthesis (`?c_<name>`), Causal `FAULT_SLICE:` & `PINNED_TEST:` (`axiom synth`, MCP `axiom_synth`):

- Solves `EXISTS ?c FORALL inputs: PRE => POST AND TESTs` via Counterexample-Guided Inductive Synthesis (CEGIS), converting symbolic sketches into proved concrete canonical L1/L0 capsules in milliseconds.

- Enriches `!AXIOM-DELTA v0.2` with minimal backward SSA `FAULT_SLICE:` and automatic regression `PINNED_TEST:` generation.

- Zero-Overhead Runtime `!AXIOM-TRAP-TRACE v0.1`:

- Instruments only cold `AX_UNLIKELY` error/trap paths in C11 and WebAssembly 1.0 (0 overhead on happy `OK` path), emitting exact `TRAP_STAGE`, `AT_REG`, and concrete failing `OPERANDS`.
