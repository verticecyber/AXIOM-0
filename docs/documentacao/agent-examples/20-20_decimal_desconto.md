---
title: Desconto Decimal com DSUB
tier: example
lang: pt
source: examples/casos_de_uso/20_decimal_desconto.ax
html: documentacao/agent-examples/20-20_decimal_desconto/index.html
---

# Desconto Decimal com DSUB

Expected: PROVED; group: tipos.

```axiom
!AXIOM v0.1 @finance

@node #preco_com_desconto
  IN: [preco: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: preco >= 0.00 AND preco <= 100000.00
    POST: OUT >= 0.00 AND OUT <= 100000.00
    TEST: [50.0] => 42.5
  BODY:
    %desconto = DMUL [preco, 0.15]
    %final = DSUB [preco, %desconto]
    RET %final
```
