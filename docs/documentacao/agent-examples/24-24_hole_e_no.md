---
title: Buraco ?hole consumido por um nó
tier: example
lang: pt
source: examples/casos_de_uso/24_hole_e_no.ax
html: documentacao/agent-examples/24-24_hole_e_no/index.html
---

# Buraco ?hole consumido por um nó

Expected: PROVED; group: composicao.

```axiom
!AXIOM v0.1 @core

?hole #taxa_entrega
  IN: [distancia_km: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: distancia_km >= 0 AND distancia_km <= 1000
    POST: OUT >= 0 AND OUT <= 5000

@node #total_com_entrega
  IN: [valor: Int64, distancia_km: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: valor >= 0 AND valor <= 1000000 AND distancia_km >= 0 AND distancia_km <= 1000
    POST: OUT >= valor AND OUT <= valor + 5000
  BODY:
    %entrega = HOLE #taxa_entrega [distancia_km]
    %total = ADD [valor, %entrega]
    RET %total
```
