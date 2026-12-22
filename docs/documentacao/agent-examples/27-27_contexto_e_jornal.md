---
title: Contexto para agente + journal de proveniência
tier: example
lang: pt
source: examples/casos_de_uso/27_contexto_e_jornal.ax
html: documentacao/agent-examples/27-27_contexto_e_jornal/index.html
---

# Contexto para agente + journal de proveniência

Expected: PROVED; group: ferramentas.

```axiom
!AXIOM v0.1 @core

?hole #taxa_servico
  IN: [base: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: base >= 0 AND base <= 1000000
    POST: OUT >= 0 AND OUT <= 100000

@node #total_final
  IN: [base: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: base >= 0 AND base <= 1000000
    POST: OUT >= base AND OUT <= base + 100000
  BODY:
    %taxa = HOLE #taxa_servico [base]
    %total = ADD [base, %taxa]
    RET %total
```
