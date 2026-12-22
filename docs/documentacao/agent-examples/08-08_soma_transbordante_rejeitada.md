---
title: Soma que transborda: rejeição provada
tier: example
lang: pt
source: examples/casos_de_uso/08_soma_transbordante_rejeitada.ax
html: documentacao/agent-examples/08-08_soma_transbordante_rejeitada/index.html
---

# Soma que transborda: rejeição provada

Expected: PARTIAL_REJECTED; group: limites.

```axiom
!AXIOM v0.1 @core

@node #soma_transbordante
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 9000000000000000000 AND b >= 0 AND b <= 9000000000000000000
    POST: OUT >= 0 AND OUT <= 1000000
  BODY:
    %soma = ADD [a, b]
    RET %soma
```
