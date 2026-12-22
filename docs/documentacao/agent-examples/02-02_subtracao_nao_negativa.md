---
title: Subtração que nunca fica negativa
tier: example
lang: pt
source: examples/casos_de_uso/02_subtracao_nao_negativa.ax
html: documentacao/agent-examples/02-02_subtracao_nao_negativa/index.html
---

# Subtração que nunca fica negativa

Expected: PROVED; group: fundamentos.

```axiom
!AXIOM v0.1 @core

@node #subtracao_nao_negativa
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= b AND b >= 0 AND a <= 1000000
    POST: OUT >= 0 AND OUT <= 1000000
    TEST: [50, 8] => 42
  BODY:
    %resto = SUB [a, b]
    RET %resto
```
