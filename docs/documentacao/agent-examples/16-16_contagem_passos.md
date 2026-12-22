---
title: Contagem de passos com invariante
tier: example
lang: pt
source: examples/casos_de_uso/16_contagem_passos.ax
html: documentacao/agent-examples/16-16_contagem_passos/index.html
---

# Contagem de passos com invariante

Expected: PROVED; group: fluxo.

```axiom
!AXIOM v0.1 @core

@node #contagem_passos
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=64, Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 64
    POST: OUT >= 0 AND OUT <= n
    INV: acc >= 0 AND acc <= i AND i >= 0 AND i <= n
    DECREASES: n - i
    TEST: [7] => 7
  BODY:
    %total = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + 1] YIELD acc
    RET %total
```
