---
title: Contracts
tier: normative
lang: en
source: docs/study/contracts.html
html: study/contracts.html
---

Language

    Normative5 min

# Contracts

PRE, POST, INV, and TEST are the specification. The body is an implementation someone else — or you, later — must not silently weaken.

Source · spec/SPEC_v0.9_Semantic_Draft.md

    - Three statuses, one word reserved

    - PRE — what the caller guarantees. It must be satisfiable. x > 0 AND x

## Three statuses, one word reserved

| Tier | Means | May print PROVED |
| SMT_PROVED | Bit-precise check of POST under a satisfiable PRE | Yes |
| FUZZ_BOUNDED | Sampled inputs inside a declared box | No |
| RUNTIME_CHECKED | Checks deferred to execution | No |

If you omit POST, or write a contradictory PRE, the real verifier rejects the capsule. The structural checker on the home page imitates only that shape check. It is not a proof.

    [PreviousAnatomy of a capsule](capsule.html)
    [NextWhat PROVED means](proof.html)
