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
  BUDGET: [Latency= 0 AND a = 0 AND b = 0 AND OUT  132
  BODY:
    %produto = MUL [a, b]
    RET %produto
```

Verificar: axiom check examples/casos_de_uso/07_multiplicacao_limitada.ax --json → esperado PROVED.

O que a prova garante. 10000 x 10000 cabe folgado no Int64 e o provador confirma OUT = 0 AND a = 0 AND b = 0 AND OUT = -1000 AND x = 0 AND OUT  7
    TEST: [7] => 7
  BODY:
    %neg = LT [x, 0]
    %negado = SUB [0, x]
    %via_neg = MUL [%negado, %neg]
    %um_menos_neg = SUB [1, %neg]
    %via_pos = MUL [x, %um_menos_neg]
    %out = ADD [%via_neg, %via_pos]
    RET %out
```

Verificar: axiom check examples/casos_de_uso/09_absoluto.ax --json → esperado PROVED.

O que a prova garante. A seleção entre x e -x pela máscara LT prova OUT em [0,1000] para x em ±1000, inclusive nos TESTs negativos. Nota: o SUB [0, x] só é livre de overflow dentro da PRE; x = Int64_MIN negaria para fora do Int64 e dispararia a trap.

Pontos da linguagem: LT máscara, SUB/MUL seleção.

Experimente. Note por que não usamos GUARD...ELSE RET -x: o else seria rejeição com valor, e o TEST negativo denunciaria.

## 10 — Acumulador monotônico

Problema real. Soma progressiva (saldo, estoque) em que cada passo nunca pode diminuir o acumulado.

```
!AXIOM v0.1 @core

@node #acumular
  IN: [acc: Int64, x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency= 0 AND acc = 0 AND x = acc AND OUT  42
  BODY:
    %novo_acc = ADD [acc, x]
    RET %novo_acc
```

Verificar: axiom check examples/casos_de_uso/10_soma_acumuladora.ax --json → esperado PROVED.

O que a prova garante. A POST relacional OUT >= acc AND OUT = 0 AND n = 0 AND d = -1 AND OUT  25
  BODY:
    %guard = GUARD (d != 0) ELSE RET -1
    %quociente = DIV [n, d]
    RET %quociente
```

Verificar: axiom check examples/casos_de_uso/11_divisao_com_sentinela.ax --json → esperado PROVED.

O que a prova garante. Com d == 0 o GUARD sai pelo canal de rejeição com val=-1 (não é um retorno comum); com d >= 1 o quociente é provado em [0,n]. O TEST só cobre o caminho normal — o caminho de rejeição aparece na execução/manual.

Pontos da linguagem: GUARD como rejeição, canal de erro tipado.

Experimente. Execute com d=0 pelo executor e observe Rejected(val=-1), diferente de um OUT normal igual a -1.
