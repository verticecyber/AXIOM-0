---
title: Edição cirúrgica add_guard
tier: example
lang: pt
source: examples/casos_de_uso/28_edicao_guard.ax
html: documentacao/agent-examples/28-28_edicao_guard/index.html
---

# Edição cirúrgica add_guard

Expected: PROVED; group: ferramentas.

```axiom
!AXIOM v0.1 @core

@node #divisao_base
  IN: [n: Int64, d: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 1000000 AND d >= 1 AND d <= 1000000
    POST: OUT >= 0 AND OUT <= n
    TEST: [100, 4] => 25
  BODY:
    %quociente = DIV [n, d]
    RET %quociente
```
