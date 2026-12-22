---
title: Acumulador monotônico
tier: example
lang: pt
source: examples/casos_de_uso/10_soma_acumuladora.ax
html: documentacao/agent-examples/10-10_soma_acumuladora/index.html
---

# Acumulador monotônico

Expected: PROVED; group: limites.

```axiom
!AXIOM v0.1 @core

@node #acumular
  IN: [acc: Int64, x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: acc >= 0 AND acc <= 100000000 AND x >= 0 AND x <= 100000000
    POST: OUT >= acc AND OUT <= acc + x
    TEST: [40, 2] => 42
  BODY:
    %novo_acc = ADD [acc, x]
    RET %novo_acc
```
