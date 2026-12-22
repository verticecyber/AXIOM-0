---
title: Máximo entre dois valores sem desvio
tier: example
lang: pt
source: examples/casos_de_uso/04_maximo.ax
html: documentacao/agent-examples/04-04_maximo/index.html
---

# Máximo entre dois valores sem desvio

Expected: PROVED; group: fundamentos.

```axiom
!AXIOM v0.1 @core

@node #maximo
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= -1000 AND a <= 1000 AND b >= -1000 AND b <= 1000
    POST: OUT >= a AND OUT >= b AND OUT <= 1000
    TEST: [3, 9] => 9
    TEST: [12, 5] => 12
  BODY:
    %gt = GT [a, b]
    %diff = SUB [a, b]
    %sel = MUL [%diff, %gt]
    %out = ADD [b, %sel]
    RET %out
```
