---
title: AXIOM_PRIMER.txt
tier: reference
lang: pt
source: spec/AXIOM_PRIMER.txt
html: documentacao/referencia/axiom-primer/index.html
---

# AXIOM_PRIMER.txt

```
!AXIOM-PRIMER v0.1 (Zero-Shot Cognitive Bootloader) — AUTO-GENERATED from compiler tables; spec/AXIOM_PRIMER.txt is a regeneration of axiomc.resources.generate_primer_text(), do not edit by hand.
AXIOM-0 is a flat, total, capability-isolated SSA language (LL(1), no braces, no nulls, no exceptions, no hidden mutation outside CAPS).
HEADER: !AXIOM v0.1 @core|@edge|@stochastic|@verified|@systems|@tensor|@finance|@async|@multitheory  (9 profiles)
DECLS: @import #mod | @type #Id | @cap #Id | @extern #Id | @node #Id | @infer #Id | ?hole #Id | @fill #Id BY Agent[...] | @equiv #a #b
IMPORTS: @import brings capsule/module declarations into scope; imported capsules keep their own CAPS/BUDGET/SPEC and are verified under the importing program policy.
NODE: IN:[k:T] OUT:T CAPS:[#C] BUDGET:[Latency CANNOT enter CALL without GATE %r REQUIRE (Conf>=0.95) ELSE RET Err.
3. Top-down: emit ?hole #id with SPEC, resolve later via @fill #id.
4. Composition is explicit via @import; there is no mutation and no hidden side effect outside CAPS.
5. Profiles gate opcode/type families per group above; @multitheory composes per-capsule DOMAIN selections.
```
