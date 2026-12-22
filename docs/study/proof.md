---
title: What PROVED means
tier: normative
lang: en
source: docs/study/proof.html
html: study/proof.html
---

Proof

    Normative6 min

# What PROVED means

After phase 19, PROVED is a bit-vector fact about Int64, not a fact about mathematical integers.

Source · Phase 19 · AX-SOUND-SMT

    - The obligations
- When it fails

Int64 is BitVec(64) in Z3. Addition, subtraction, multiplication, division, and shifts are the machine operations, including overflow. A postcondition that is true on unbounded integers and false at 2^63-1 is not proved.

## The obligations

- The precondition is satisfiable. Vacuous truth is a rejection.
- Every input satisfying PRE satisfies POST, in bit-vector arithmetic.
- Division by zero and out-of-range shifts are rejected unless a guard makes them unreachable.
- Concrete TEST vectors, if present, match the body.
- Code is not emitted, and a cache hit is not taken, before those checks pass.

The standalone axiom-native binary is a smaller, experimental checker. Phase 22 closed its memory-safety gate. It is still not the oracle that prints PROVED for the reference toolchain. Do not treat its verdict as the language verdict.

## When it fails

A rejection is a delta: the clause that failed, a witness input, and the register chain that produced the bad output. That is the object an agent should repair, not a prose stack trace.

    [PreviousContracts](contracts.html)
    [NextTaint](taint.html)
