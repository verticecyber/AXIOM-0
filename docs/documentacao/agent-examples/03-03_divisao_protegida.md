---
title: Divisão inteira com guarda
tier: example
lang: pt
source: examples/casos_de_uso/03_divisao_protegida.ax
html: documentacao/agent-examples/03-03_divisao_protegida/index.html
---

# Divisão inteira com guarda

Expected: PROVED; group: fundamentos.

```axiom
!AXIOM v0.1 @core

@node #divisao_protegida
  IN: [n: Int64, d: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 1000000 AND d >= 1 AND d <= 1000000
    POST: OUT >= 0 AND OUT <= n
    TEST: [100, 4] => 25
    TEST: [7, 2] => 3
  BODY:
    %guard = GUARD (d != 0) ELSE RET 0
    %quociente = DIV [n, d]
    RET %quociente
```
