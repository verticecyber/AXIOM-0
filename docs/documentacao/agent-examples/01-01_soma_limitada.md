---
title: Soma com limites declarados
tier: example
lang: pt
source: examples/casos_de_uso/01_soma_limitada.ax
html: documentacao/agent-examples/01-01_soma_limitada/index.html
---

# Soma com limites declarados

Expected: PROVED; group: fundamentos.

```axiom
!AXIOM v0.1 @core

@node #soma_limitada
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000
    POST: OUT >= 0 AND OUT <= 2000000
    TEST: [40, 2] => 42
  BODY:
    %soma = ADD [a, b]
    RET %soma
```
