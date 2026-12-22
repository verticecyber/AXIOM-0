---
title: Registro estruturado (CONSTRUCT/PROJECT)
tier: example
lang: pt
source: examples/casos_de_uso/17_registro_ponto.ax
html: documentacao/agent-examples/17-17_registro_ponto/index.html
---

# Registro estruturado (CONSTRUCT/PROJECT)

Expected: PROVED; group: tipos.

```axiom
!AXIOM v0.1 @core

@type #Ponto
  BASE: Record[x: Int64, y: Int64]

@node #soma_coordenadas
  IN: [x: Int64, y: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 1000000 AND y >= 0 AND y <= 1000000
    POST: OUT >= 0 AND OUT <= 2000000
    TEST: [10, 32] => 42
  BODY:
    %ponto = CONSTRUCT #Ponto [x: x, y: y]
    %cx = PROJECT [%ponto, x]
    %cy = PROJECT [%ponto, y]
    %soma = ADD [%cx, %cy]
    RET %soma
```
