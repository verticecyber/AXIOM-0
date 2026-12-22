---
title: Multiplicação com teto provado
tier: example
lang: pt
source: examples/casos_de_uso/07_multiplicacao_limitada.ax
html: documentacao/agent-examples/07-07_multiplicacao_limitada/index.html
---

# Multiplicação com teto provado

Expected: PROVED; group: limites.

```axiom
!AXIOM v0.1 @core

@node #multiplicacao_limitada
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 10000 AND b >= 0 AND b <= 10000
    POST: OUT >= 0 AND OUT <= 100000000
    TEST: [12, 11] => 132
  BODY:
    %produto = MUL [a, b]
    RET %produto
```
