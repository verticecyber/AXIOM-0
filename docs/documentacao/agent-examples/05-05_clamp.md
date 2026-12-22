---
title: Clamp de percentual entre 0 e 100
tier: example
lang: pt
source: examples/casos_de_uso/05_clamp.ax
html: documentacao/agent-examples/05-05_clamp/index.html
---

# Clamp de percentual entre 0 e 100

Expected: PROVED; group: fundamentos.

```axiom
!AXIOM v0.1 @core

@node #clamp_percentual
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= -10000 AND x <= 10000
    POST: OUT >= 0 AND OUT <= 100
    TEST: [42] => 42
    TEST: [-7] => 0
    TEST: [250] => 100
  BODY:
    %neg = LT [x, 0]
    %um_menos_neg = SUB [1, %neg]
    %base = MUL [x, %um_menos_neg]
    %big = GT [%base, 100]
    %folga = SUB [100, %base]
    %over = MUL [%folga, %big]
    %out = ADD [%base, %over]
    RET %out
```
