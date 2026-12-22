---
title: Fatura Decimal com imposto
tier: example
lang: pt
source: examples/casos_de_uso/19_decimal_fatura.ax
html: documentacao/agent-examples/19-19_decimal_fatura/index.html
---

# Fatura Decimal com imposto

Expected: PROVED; group: tipos.

```axiom
!AXIOM v0.1 @finance

@node #fatura_com_imposto
  IN: [subtotal: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: subtotal >= 0.00 AND subtotal <= 100000.00
    POST: OUT >= 0.00 AND OUT <= 110000.00
    TEST: [200.0] => 220.0
  BODY:
    %imposto = DMUL [subtotal, 0.10]
    %total = DADD [subtotal, %imposto]
    RET %total
```
