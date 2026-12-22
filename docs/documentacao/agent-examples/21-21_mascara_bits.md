---
title: Extração de campo por máscara de bits
tier: example
lang: pt
source: examples/casos_de_uso/21_mascara_bits.ax
html: documentacao/agent-examples/21-21_mascara_bits/index.html
---

# Extração de campo por máscara de bits

Expected: PROVED; group: tipos.

```axiom
!AXIOM v0.1 @systems

@node #extrair_campo_bits
  IN: [pacote: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: pacote >= 0 AND pacote <= 65535
    POST: OUT >= 0 AND OUT <= 4095
    TEST: [20736] => 256
  BODY:
    %campo = BAND [pacote, 4095]
    RET %campo
```
