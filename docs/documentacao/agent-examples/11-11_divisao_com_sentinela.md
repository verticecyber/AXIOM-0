---
title: Divisão por zero vira rejeição sentinela
tier: example
lang: pt
source: examples/casos_de_uso/11_divisao_com_sentinela.ax
html: documentacao/agent-examples/11-11_divisao_com_sentinela/index.html
---

# Divisão por zero vira rejeição sentinela

Expected: PROVED; group: limites.

```axiom
!AXIOM v0.1 @core

@node #divisao_com_sentinela
  IN: [n: Int64, d: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 1000000 AND d >= 0 AND d <= 1000
    POST: OUT >= -1 AND OUT <= n
    TEST: [100, 4] => 25
  BODY:
    %guard = GUARD (d != 0) ELSE RET -1
    %quociente = DIV [n, d]
    RET %quociente
```
