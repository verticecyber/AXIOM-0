---
title: Composição de nós via CALL
tier: example
lang: pt
source: examples/casos_de_uso/22_composicao_call.ax
html: documentacao/agent-examples/22-22_composicao_call/index.html
---

# Composição de nós via CALL

Expected: PROVED; group: composicao.

```axiom
!AXIOM v0.1 @core

@node #imposto_10
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0 AND OUT <= 100000
    TEST: [1000] => 100
  BODY:
    %imposto = DIV [x, 10]
    RET %imposto

@node #total_com_taxa
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= x AND OUT <= x + 100000
    TEST: [1000] => 1100
  BODY:
    %imposto = CALL #imposto_10 [x]
    %total = ADD [x, %imposto]
    RET %total
```
