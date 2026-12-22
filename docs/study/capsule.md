---
title: Anatomy of a capsule
tier: normative
lang: en
source: docs/study/capsule.html
html: study/capsule.html
---

# Anatomy of a capsule

One header, one node, a contract, a flat body, a single return. That is the whole surface you need before opcodes.

```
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
```

## Line by line

| Line | Role |
| --- | --- |
| !AXIOM v0.1 @verified | Grammar version and module profile. v0.1 is frozen across this series. |
| @node #increment | Capsule name. Hash identifiers, not file paths. |
| IN / OUT | Types of the arguments and the result. |
| CAPS: [] | No effects. A pure capsule. |
| BUDGET | Resource ceiling. Steps is the one the verifier actually counts. |
| PRE / POST | The contract. Both are required for a non-vacuous proof. |
| BODY | Single-assignment instructions. A register is defined once. |
| RET | The value the postcondition talks about as OUT. |

## Names, not numbers

Registers may be semantic (`%next`, `%gross_after_fee`) or positional (`%0`). The canonical hash is alpha-normal. Prefer names. Positional registers are easy to swap after a handful of lines, which is exactly the error this syntax was meant to avoid.

Indentation has no meaning. The leading keyword of each line is the parse decision. Comments start with `//`.
