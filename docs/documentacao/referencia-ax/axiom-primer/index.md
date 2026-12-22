---
title: AXIOM_PRIMER.txt
tier: archive
lang: pt
source: docs/project/02_Especificacoes_Tecnicas/AXIOM_PRIMER.txt
html: documentacao/referencia-ax/axiom-primer/index.html
---

# AXIOM_PRIMER.txt

```
!AXIOM-PRIMER v0.1 (Zero-Shot Cognitive Bootloader)
AXIOM-0 is a flat, total, capability-isolated SSA language (LL(1), no braces, no nulls, no exceptions).
HEADER: !AXIOM v0.1 @core|@edge|@stochastic|@verified
DECLS: @type #Id | @cap #Id | @node #Id | @infer #Id | ?hole #Id | @fill #Id BY Agent[...]
NODE: IN:[k:T] OUT:T CAPS:[#C] BUDGET:[Latency<=Nms,Mem<=NKB] SPEC:(PRE:|POST:|INV:) BODY:(%i = OP args)+ RET v
OPCODES (24): VAL CONST CONSTRUCT PROJECT UPDATE_LINEAR | GUARD MATCH RET | MAP FILTER FOLD PAR_MAP | CALL STATE_DELTA INFER GATE HOLE | ADD SUB MUL DIV EQ LT GT
RULES:
1. Total flow: use GUARD (cond) ELSE RET Err and exhaustive MATCH.
2. Epistemic safety: <Origin:External|Model> CANNOT enter CALL without GATE %r REQUIRE (Conf>=0.95) ELSE RET Err.
3. Top-down: emit ?hole #id with SPEC, resolve later via @fill #id.
4. No imports, no mutation, no hidden side effects outside CAPS.
```
