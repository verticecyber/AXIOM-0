---
title: Desconto progressivo em dois níveis
tier: example
lang: pt
source: examples/casos_de_uso/14_desconto_progressivo.ax
html: documentacao/agent-examples/14-14_desconto_progressivo/index.html
---

# Desconto progressivo em dois níveis

Expected: PROVED; group: fluxo.

```axiom
!AXIOM v0.1 @core

@node #desconto_progressivo
  IN: [total: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: total >= 0 AND total <= 1000000
    POST: OUT >= 0 AND OUT <= total
    TEST: [100] => 100
    TEST: [1000] => 900
    TEST: [10000] => 8000
  BODY:
    %desc10 = DIV [total, 10]
    %desc20 = DIV [total, 5]
    %extra = SUB [%desc20, %desc10]
    %ge500 = GT [total, 499]
    %ge5000 = GT [total, 4999]
    %d1 = MUL [%desc10, %ge500]
    %d2 = MUL [%extra, %ge5000]
    %parcial = SUB [total, %d1]
    %out = SUB [%parcial, %d2]
    RET %out
```
