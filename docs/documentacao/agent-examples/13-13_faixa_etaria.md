---
title: Faixa etária por comparação somada
tier: example
lang: pt
source: examples/casos_de_uso/13_faixa_etaria.ax
html: documentacao/agent-examples/13-13_faixa_etaria/index.html
---

# Faixa etária por comparação somada

Expected: PROVED; group: fluxo.

```axiom
!AXIOM v0.1 @core

@node #faixa_etaria
  IN: [idade: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: idade >= 0 AND idade <= 130
    POST: OUT >= 0 AND OUT <= 2
    TEST: [10] => 0
    TEST: [15] => 1
    TEST: [40] => 2
  BODY:
    %ge12 = GT [idade, 11]
    %ge18 = GT [idade, 17]
    %faixa = ADD [%ge12, %ge18]
    RET %faixa
```
