---
title: Sinal em três vias (-1, 0, 1)
tier: example
lang: pt
source: examples/casos_de_uso/12_sinal.ax
html: documentacao/agent-examples/12-12_sinal/index.html
---

# Sinal em três vias (-1, 0, 1)

Expected: PROVED; group: fluxo.

```axiom
!AXIOM v0.1 @core

@node #sinal
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= -1000000 AND x <= 1000000
    POST: OUT >= -1 AND OUT <= 1
    TEST: [-5] => -1
    TEST: [0] => 0
    TEST: [9] => 1
  BODY:
    %pos = GT [x, 0]
    %neg = LT [x, 0]
    %out = SUB [%pos, %neg]
    RET %out
```
