---
title: Fluxo e laços
tier: example
lang: pt
source: docs/project/04_Exemplos_e_Casos_de_Uso/03_fluxo_e_lacos.md
html: documentacao/exemplos/03-fluxo-e-lacos/index.html
---

# Fluxo e laços

Seleção de valores por máscaras aritméticas (GT/LT valem 0/1) e laços com invariante e prova de terminação. Lembre: `GUARD ... ELSE RET` é rejeição com valor, não retorno comum.

## 12 — Sinal em três vias (-1, 0, 1)

Problema real. Classificar um sensor numérico em negativo/zero/positivo virando códigos pequenos e estáveis.

```
!AXIOM v0.1 @core

@node #sinal
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= -1000000 AND x <= 1000000
    POST: OUT >= -1 AND OUT <= 1
    TEST: [-5] => -1
    TEST: [0] => 0
    TEST: [9] => 1
  BODY:
    %pos = GT [x, 0]
    %neg = LT [x, 0]
    %out = SUB [%pos, %neg]
    RET %out
```

Verificar: `axiom check examples/casos_de_uso/12_sinal.ax --json` → esperado `PROVED`.

O que a prova garante. GT menos LT produz exatamente -1/0/1 para qualquer x da PRE — prova cobre os três intervalos de uma vez.

Pontos da linguagem: `GT/LT máscaras`, `SUB de flags`.

Experimente. Adicione TEST: [-1000000] =&gt; -1 e TEST: [1000000] =&gt; 1 (as fronteiras da PRE) ou relaxe a PRE para x &lt;= 2000000 e veja a prova se manter.

## 13 — Faixa etária por comparação somada

Problema real. Transformar idade em faixa (criança/adolescente/adulto) para regras de negócio seguintes.

```
!AXIOM v0.1 @core

@node #faixa_etaria
  IN: [idade: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: idade >= 0 AND idade <= 130
    POST: OUT >= 0 AND OUT <= 2
    TEST: [10] => 0
    TEST: [15] => 1
    TEST: [40] => 2
  BODY:
    %ge12 = GT [idade, 11]
    %ge18 = GT [idade, 17]
    %faixa = ADD [%ge12, %ge18]
    RET %faixa
```

Verificar: `axiom check examples/casos_de_uso/13_faixa_etaria.ax --json` → esperado `PROVED`.

O que a prova garante. GT(idade,11) + GT(idade,17) prova códigos 0, 1 ou 2 exatamente nos intervalos declarados.

Pontos da linguagem: `GT encadeado`, `codificação por soma de flags`.

Experimente. Mova os limiares (11/17) e confira os TESTs de fronteira 11, 12, 17 e 18.

## 14 — Desconto progressivo em dois níveis

Problema real. Aplicar 10% acima de 500 e 20% acima de 5000 sem ifs de retorno espalhados pelo corpo.

```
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

Verificar: `axiom check examples/casos_de_uso/14_desconto_progressivo.ax --json` → esperado `PROVED`.

O que a prova garante. Os descontos parciais multiplicados pelas máscaras provam OUT entre 0 e o total, com os TESTs dos três patamares exatos.

Pontos da linguagem: `máscaras GT`, `DIV/SUB encadeados`, `regras comerciais`.

Experimente. Confira as fronteiras 499/500 e 4999/5000 executando os TESTs correspondentes.

## 15 — Soma 1..n com laço provado

Problema real. Somar 1..n iterativamente (não recursivamente) com prova de que o laço termina e não estoura.

```
!AXIOM v0.1 @core

@node #soma_ate_n
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=50, Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 50
    POST: OUT >= 0
    INV: acc >= 0 AND acc <= i * 50 AND i >= 0 AND i <= n
    DECREASES: n - i
    TEST: [10] => 55
  BODY:
    %soma = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + i + 1] YIELD acc
    RET %soma
```

Verificar: `axiom check examples/casos_de_uso/15_soma_ate_n.ax --json` → esperado `PROVED`.

O que a prova garante. INV mantém acc e i dentro das cotas a cada volta e DECREASES (n - i) prova terminação sob Steps&lt;=50; TEST [10] =&gt; 55 confere. (Fortalecer a POST para OUT &lt;= n*50 foi tentado na F36 e não fechou limpo no Z3 dentro do budget — a POST provada acima é a declarada, sem inflação.)

Pontos da linguagem: `LOOP`, `INV`, `DECREASES`, `BUDGET Steps`.

Experimente. Remova o DECREASES ou a INV e observe a verificação recusar o laço sem prova de terminação/invariante.

## 16 — Contagem de passos com invariante

Problema real. Contar voltas de um processo limitado (retries, pacotes) sabendo o teto exato.

```
!AXIOM v0.1 @core

@node #contagem_passos
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=64, Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 64
    POST: OUT >= 0 AND OUT <= n
    INV: acc >= 0 AND acc <= i AND i >= 0 AND i <= n
    DECREASES: n - i
    TEST: [7] => 7
  BODY:
    %total = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + 1] YIELD acc
    RET %total
```

Verificar: `axiom check examples/casos_de_uso/16_contagem_passos.ax --json` → esperado `PROVED`.

O que a prova garante. A invariante acc &lt;= i prova OUT &lt;= n ao sair do laço, com terminação por DECREASES.

Pontos da linguagem: `LOOP`, `INV acc <= i`, `DECREASES`.

Experimente. Troque o passo para acc + 2 e veja qual cláusula da INV/POST quebra primeiro.
