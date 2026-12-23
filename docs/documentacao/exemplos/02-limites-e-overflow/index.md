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

Verificar: `axiom check examples/casos_de_uso/07_multiplicacao_limitada.ax --json` → esperado `PROVED`.

O que a prova garante. 10000 x 10000 cabe folgado no Int64 e o provador confirma OUT &lt;= 100000000 para toda a PRE.

Pontos da linguagem: `MUL`, `orçamento de overflow`.

Experimente. Suba um fator para 10^9: a verificação de overflow do MUL passa a rejeitar com testemunha.

## 08 — Soma que transborda: rejeição provada

Problema real. Mostrar o outro lado: uma soma cujos operandos podem ultrapassar o Int64 não deve ser aprovada.

```
!AXIOM v0.1 @core

@node #soma_transbordante
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 9000000000000000000 AND b >= 0 AND b <= 9000000000000000000
    POST: OUT >= 0 AND OUT <= 1000000
  BODY:
    %soma = ADD [a, b]
    RET %soma
```

Verificar: `axiom check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax --json` → esperado `PARTIAL_REJECTED`.

O que a prova garante. O verificador rejeita com SMT_ARITH_OVERFLOW_CHECK e devolve uma testemunha concreta qualquer (a,b cuja soma excede INT64_MAX dentro da PRE; o solver pode devolver outro par a cada execução, p.ex. a=6899514627776313310, b=6953558821021546021) — nada é executado em produção sem prova.

Pontos da linguagem: `overflow Int64 (trap 1005)`, `testemunha SMT`, `fail-closed`.

Experimente. Copie a testemunha do delta para um TEST e veja a execução denunciar o overflow; depois restitua limites seguros na PRE.

## 09 — Valor absoluto por seleção aritmética

Problema real. Normalizar um desvio (positivo ou negativo) para magnitude sem ramificação de retorno.

```
!AXIOM v0.1 @core

@node #valor_absoluto
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= -1000 AND x <= 1000
    POST: OUT >= 0 AND OUT <= 1000
    TEST: [-7] => 7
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

Verificar: `axiom check examples/casos_de_uso/09_absoluto.ax --json` → esperado `PROVED`.

O que a prova garante. A seleção entre x e -x pela máscara LT prova OUT em [0,1000] para x em ±1000, inclusive nos TESTs negativos. Nota: o SUB [0, x] só é livre de overflow dentro da PRE; x = Int64_MIN negaria para fora do Int64 e dispararia a trap.

Pontos da linguagem: `LT máscara`, `SUB/MUL seleção`.

Experimente. Note por que não usamos GUARD...ELSE RET -x: o else seria rejeição com valor, e o TEST negativo denunciaria.

## 10 — Acumulador monotônico

Problema real. Soma progressiva (saldo, estoque) em que cada passo nunca pode diminuir o acumulado.

```
!AXIOM v0.1 @core

@node #acumular
  IN: [acc: Int64, x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: acc >= 0 AND acc <= 100000000 AND x >= 0 AND x <= 100000000
    POST: OUT >= acc AND OUT <= acc + x
    TEST: [40, 2] => 42
  BODY:
    %novo_acc = ADD [acc, x]
    RET %novo_acc
```

Verificar: `axiom check examples/casos_de_uso/10_soma_acumuladora.ax --json` → esperado `PROVED`.

O que a prova garante. A POST relacional OUT &gt;= acc AND OUT &lt;= acc + x é provada para todos os passos sob a PRE — o invariante vira contrato.

Pontos da linguagem: `ADD acumulador`, `POST relacional`.

Experimente. Permita x negativo na PRE e a monotonicidade deixa de ser provável: o contraexemplo aparece no delta.

## 11 — Divisão por zero vira rejeição sentinela

Problema real. Distinguir 'dividiu e deu 0' de 'não pôde dividir' sem exceções em tempo de execução.

```
!AXIOM v0.1 @core

@node #divisao_com_sentinela
  IN: [n: Int64, d: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 1000000 AND d >= 0 AND d <= 1000
    POST: OUT >= -1 AND OUT <= n
    TEST: [100, 4] => 25
  BODY:
    %guard = GUARD (d != 0) ELSE RET -1
    %quociente = DIV [n, d]
    RET %quociente
```

Verificar: `axiom check examples/casos_de_uso/11_divisao_com_sentinela.ax --json` → esperado `PROVED`.

O que a prova garante. Com d == 0 o GUARD sai pelo canal de rejeição com val=-1 (não é um retorno comum); com d &gt;= 1 o quociente é provado em [0,n]. O TEST só cobre o caminho normal — o caminho de rejeição aparece na execução/manual.

Pontos da linguagem: `GUARD como rejeição`, `canal de erro tipado`.

Experimente. Execute com d=0 pelo executor e observe Rejected(val=-1), diferente de um OUT normal igual a -1.
