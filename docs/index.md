---
title: Intent as contract.Proof as compiler.
tier: normative
lang: en
source: docs/index.html
html: index.html
---

Research preview · v0.9.0-alpha

# Intent as contract.Proof as compiler.

AXIOM-0 is a small language for the boundary between a model and a host. Capsules carry a contract, a verifier accepts or rejects them, and effects exist only as named capabilities.

      [Start the manual](https://verticecyber.github.io/AXIOM-0/study/overview.html)
      [See the study path](#study)
      [30 executable examples (PT)](documentacao/exemplos/00-indice/)

  [01 ## Proof PROVED is a bit-vector fact under a satisfiable precondition. Weaker checks do not borrow the word.](https://verticecyber.github.io/AXIOM-0/study/proof.html)[02 ## Taint Origin rides with the value. A helper, a record, or a channel does not wash it off.](https://verticecyber.github.io/AXIOM-0/study/taint.html)[03 ## Effects A capability is a policy the operator signed. The capsule does not grant itself one.](https://verticecyber.github.io/AXIOM-0/study/effects.html)[04 ## Abstention Unknown is a result. A plain integer output cannot smuggle Escalated.](https://verticecyber.github.io/AXIOM-0/study/abstention.html)

## Study path

Thirteen pages, about an hour. Read them in order. The repository archive is the filing cabinet; this is the course. This `/study/` manual is the canonical agent route; `/documentacao/` is the generated Portuguese archive.

### Start
- What AXIOM-0 is4 min
- Status3 min
- Quickstart3 min

### Language
- Anatomy of a capsule6 min
- Contracts5 min

### Proof
- What PROVED means6 min

### Trust
- Taint7 min
- Capabilities5 min
- Abstention4 min

### Machine
- Backends4 min
- Agents4 min

### Project
- How a phase closes4 min
- Limits of 0.9.x3 min

## A capsule, not a proof

Delete the postcondition, or write a precondition that cannot be true. The page will say the shape is broken. It will never print PROVED. That word belongs to `axiom check`.

        increment.axSTRUCTURE ONLY
        !AXIOM v0.1 @verified
@node #increment
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=16]
  SPEC:
    PRE: x >= 0 AND x < 1000000
    POST: OUT == x + 1
  BODY:
    %next = ADD [x, 1]
    RET %next

          Check structure
