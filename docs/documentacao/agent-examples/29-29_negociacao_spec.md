---
title: Spec impossível negociada (anti-bluff)
tier: example
lang: pt
source: examples/casos_de_uso/29_negociacao_spec.ax
html: documentacao/agent-examples/29-29_negociacao_spec/index.html
---

# Spec impossível negociada (anti-bluff)

Expected: PARTIAL_REJECTED; group: ferramentas.

```axiom
!AXIOM v0.1 @core

?hole #preco_final
  IN: [base: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: base >= 0 AND base <= 1000000
    POST: OUT >= 900000
    POST: OUT <= 500
```
