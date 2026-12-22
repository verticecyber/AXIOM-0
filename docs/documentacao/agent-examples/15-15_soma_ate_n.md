---
title: Soma 1..n com laço provado
tier: example
lang: pt
source: examples/casos_de_uso/15_soma_ate_n.ax
html: documentacao/agent-examples/15-15_soma_ate_n/index.html
---

# Soma 1..n com laço provado

Expected: PROVED; group: fluxo.

```axiom
!AXIOM v0.1 @core

@node #soma_ate_n
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=50, Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 50
    POST: OUT >= 0
    INV: acc >= 0 AND acc <= i * 50 AND i >= 0 AND i <= n
    DECREASES: n - i
    TEST: [10] => 55
  BODY:
    %soma = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + i + 1] YIELD acc
    RET %soma
```
