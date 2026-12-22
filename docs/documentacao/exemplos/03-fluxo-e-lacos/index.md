---
title: Fluxo e laços
tier: example
lang: pt
source: docs/project/04_Exemplos_e_Casos_de_Uso/03_fluxo_e_lacos.md
html: documentacao/exemplos/03-fluxo-e-lacos/index.html
---

# Fluxo e laços

Seleção de valores por máscaras aritméticas (GT/LT valem 0/1) e laços com invariante e prova de terminação. Lembre: GUARD ... ELSE RET é rejeição com valor, não retorno comum.

## 12 — Sinal em três vias (-1, 0, 1)

Problema real. Classificar um sensor numérico em negativo/zero/positivo virando códigos pequenos e estáveis.

```
!AXIOM v0.1 @core

@node #sinal
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency= -1000000 AND x = -1 AND OUT  -1
    TEST: [0] => 0
    TEST: [9] => 1
  BODY:
    %pos = GT [x, 0]
    %neg = LT [x, 0]
    %out = SUB [%pos, %neg]
    RET %out
```

Verificar: axiom check examples/casos_de_uso/12_sinal.ax --json → esperado PROVED.

O que a prova garante. GT menos LT produz exatamente -1/0/1 para qualquer x da PRE — prova cobre os três intervalos de uma vez.

Pontos da linguagem: GT/LT máscaras, SUB de flags.

Experimente. Adicione TEST: [-1000000] => -1 e TEST: [1000000] => 1 (as fronteiras da PRE) ou relaxe a PRE para x = 0 AND idade = 0 AND OUT  0
    TEST: [15] => 1
    TEST: [40] => 2
  BODY:
    %ge12 = GT [idade, 11]
    %ge18 = GT [idade, 17]
    %faixa = ADD [%ge12, %ge18]
    RET %faixa
```

Verificar: axiom check examples/casos_de_uso/13_faixa_etaria.ax --json → esperado PROVED.

O que a prova garante. GT(idade,11) + GT(idade,17) prova códigos 0, 1 ou 2 exatamente nos intervalos declarados.

Pontos da linguagem: GT encadeado, codificação por soma de flags.

Experimente. Mova os limiares (11/17) e confira os TESTs de fronteira 11, 12, 17 e 18.

## 14 — Desconto progressivo em dois níveis

Problema real. Aplicar 10% acima de 500 e 20% acima de 5000 sem ifs de retorno espalhados pelo corpo.

```
!AXIOM v0.1 @core

@node #desconto_progressivo
  IN: [total: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency= 0 AND total = 0 AND OUT  100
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

Verificar: axiom check examples/casos_de_uso/14_desconto_progressivo.ax --json → esperado PROVED.

O que a prova garante. Os descontos parciais multiplicados pelas máscaras provam OUT entre 0 e o total, com os TESTs dos três patamares exatos.

Pontos da linguagem: máscaras GT, DIV/SUB encadeados, regras comerciais.

Experimente. Confira as fronteiras 499/500 e 4999/5000 executando os TESTs correspondentes.

## 15 — Soma 1..n com laço provado

Problema real. Somar 1..n iterativamente (não recursivamente) com prova de que o laço termina e não estoura.

```
!AXIOM v0.1 @core

@node #soma_ate_n
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps= 0 AND n = 0
    INV: acc >= 0 AND acc = 0 AND i  55
  BODY:
    %soma = LOOP [i: 0, acc: 0] WHILE (i  55 confere. (Fortalecer a POST para OUT = 0 AND n = 0 AND OUT = 0 AND acc = 0 AND i  7
  BODY:
    %total = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + 1] YIELD acc
    RET %total
```

Verificar: axiom check examples/casos_de_uso/16_contagem_passos.ax --json → esperado PROVED.

O que a prova garante. A invariante acc <= i prova OUT <= n ao sair do laço, com terminação por DECREASES.

Pontos da linguagem: LOOP, INV acc <= i, DECREASES.

Experimente. Troque o passo para acc + 2 e veja qual cláusula da INV/POST quebra primeiro.
