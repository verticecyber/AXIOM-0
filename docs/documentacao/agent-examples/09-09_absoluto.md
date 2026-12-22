---
title: Valor absoluto por seleção aritmética
tier: example
lang: pt
source: examples/casos_de_uso/09_absoluto.ax
html: documentacao/agent-examples/09-09_absoluto/index.html
---

# Valor absoluto por seleção aritmética

Expected: PROVED; group: limites.

```axiom
!AXIOM v0.1 @core

@node #valor_absoluto
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= -1000 AND x <= 1000
    POST: OUT >= 0 AND OUT <= 1000
    TEST: [-7] => 7
    TEST: [7] => 7
  BODY:
    %neg = LT [x, 0]
    %negado = SUB [0, x]
    %via_neg = MUL [%negado, %neg]
    %um_menos_neg = SUB [1, %neg]
    %via_pos = MUL [x, %um_menos_neg]
    %out = ADD [%via_neg, %via_pos]
    RET %out
```
