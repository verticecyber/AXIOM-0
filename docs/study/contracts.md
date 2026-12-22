---
title: Contracts
tier: normative
lang: en
source: docs/study/contracts.html
html: study/contracts.html
---

# Contracts

PRE, POST, INV, and TEST are the specification. The body is an implementation someone else — or you, later — must not silently weaken.

- PRE — what the caller guarantees. It must be satisfiable. `x > 0 AND x < 0` is rejected, not proved.
- POST — what the capsule guarantees about OUT (and, where declared, about effects).
- INV — a loop or state invariant. Fuel-bounded loops are the only loops.
- TEST — a concrete vector. It blocks the trick of returning a constant that happens to type-check.

## Three statuses, one word reserved

| Tier | Means | May print PROVED |
| --- | --- | --- |
| SMT_PROVED | Bit-precise check of POST under a satisfiable PRE | Yes |
| FUZZ_BOUNDED | Sampled inputs inside a declared box | No |
| RUNTIME_CHECKED | Checks deferred to execution | No |

If you omit `POST`, or write a contradictory `PRE`, the real verifier rejects the capsule. The structural checker on the home page imitates only that shape check. It is not a proof.
