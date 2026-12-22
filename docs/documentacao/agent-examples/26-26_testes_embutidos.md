---
title: Vetores de teste na SPEC
tier: example
lang: pt
source: examples/casos_de_uso/26_testes_embutidos.ax
html: documentacao/agent-examples/26-26_testes_embutidos/index.html
---

# Vetores de teste na SPEC

Expected: PROVED; group: composicao.

```axiom
!AXIOM v0.1 @core

@node #dobro_limitado
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 500000
    POST: OUT >= 0 AND OUT <= 1000000
    TEST: [0] => 0
    TEST: [21] => 42
    TEST: [500000] => 1000000
  BODY:
    %dobro = ADD [x, x]
    RET %dobro
```
