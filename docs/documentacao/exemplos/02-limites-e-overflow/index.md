---
title: Limites e overflow
tier: example
lang: pt
source: docs/project/04_Exemplos_e_Casos_de_Uso/02_limites_e_overflow.md
html: documentacao/exemplos/02-limites-e-overflow/index.html
---

# Limites e overflow

Onde a linguagem morde: multiplicação limitada, soma que transborda rejeitada com testemunha, absoluto e acumulador monotônico.

## 07 — Multiplicação com teto provado

Problema real. Multiplicar quantidades/preços garantindo que o produto não transborde nem passe do teto combinado.

```
!AXIOM v0.1 @core

@node #multiplicacao_limitada
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 10000 AND b >= 0 AND b <= 10000
    POST: OUT >= 0 AND OUT <= 100000000
    TEST: [12, 11] => 132
  BODY:
    %produto = MUL [a, b]
    RET %produto
```

Verificar: axiom check examples/casos_de_uso/07_multiplicacao_limitada.ax --json → esperado PROVED.

O que a prova garante. 10000 x 10000 cabe folgado no Int64 e o provador confirma OUT = acc AND OUT = 1 o quociente é provado em [0,n]. O TEST só cobre o caminho normal — o caminho de rejeição aparece na execução/manual.

Pontos da linguagem: GUARD como rejeição, canal de erro tipado.

Experimente. Execute com d=0 pelo executor e observe Rejected(val=-1), diferente de um OUT normal igual a -1.
