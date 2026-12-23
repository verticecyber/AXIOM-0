---
title: Fundamentos inteiros
tier: example
lang: pt
source: docs/project/04_Exemplos_e_Casos_de_Uso/01_fundamentos_inteiros.md
html: documentacao/exemplos/01-fundamentos-inteiros/index.html
---

# Fundamentos inteiros

Aritmética básica com contrato: cada nó declara PRE/POST e o Z3 prova a faixa de saída para todos os valores — não apenas nos TESTs.

## 01 — Soma com limites declarados

Problema real. Somar dois valores de entrada sem estourar o Int64 nem sair da faixa combinada com o chamador.

```
!AXIOM v0.1 @core

@node #soma_limitada
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000
    POST: OUT >= 0 AND OUT <= 2000000
    TEST: [40, 2] => 42
  BODY:
    %soma = ADD [a, b]
    RET %soma
```

Verificar: `axiom check examples/casos_de_uso/01_soma_limitada.ax --json` → esperado `PROVED`.

O que a prova garante. Para todo a,b na PRE, a soma não transborda e fica entre 0 e 2000000 — provado no Z3, não testado só em exemplos. Nota: o ADD só é livre de overflow dentro do domínio declarado na PRE; operandos próximos de Int64_MAX transbordam e são rejeitados (caso 08).

Pontos da linguagem: `@node`, `IN/OUT Int64`, `PRE/POST`, `ADD`, `TEST`.

Experimente. Alargue um limite da PRE além de 1000000 e observe o status mudar; o provador denuncia o contraexemplo.

## 02 — Subtração que nunca fica negativa

Problema real. Calcular um resto (troco, saldo restante) garantindo que nunca seja negativo.

```
!AXIOM v0.1 @core

@node #subtracao_nao_negativa
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= b AND b >= 0 AND a <= 1000000
    POST: OUT >= 0 AND OUT <= 1000000
    TEST: [50, 8] => 42
  BODY:
    %resto = SUB [a, b]
    RET %resto
```

Verificar: `axiom check examples/casos_de_uso/02_subtracao_nao_negativa.ax --json` → esperado `PROVED`.

O que a prova garante. A relação a &gt;= b na PRE basta para provar OUT &gt;= 0 para todos os valores, sem nenhum IF em tempo de execução. Nota: o SUB [a, b] só é livre de overflow dentro do domínio declarado na PRE (a &lt;= 1000000); fora dele, extremos como Int64_MIN disparam a trap de overflow.

Pontos da linguagem: `SUB`, `PRE relacional (a >= b)`.

Experimente. Remova a cláusula a &gt;= b da PRE e veja a prova de OUT &gt;= 0 falhar com um contraexemplo concreto.

## 03 — Divisão inteira com guarda

Problema real. Dividir valores de um relatório sem nunca cair em divisão por zero em produção.

```
!AXIOM v0.1 @core

@node #divisao_protegida
  IN: [n: Int64, d: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 1000000 AND d >= 1 AND d <= 1000000
    POST: OUT >= 0 AND OUT <= n
    TEST: [100, 4] => 25
    TEST: [7, 2] => 3
  BODY:
    %guard = GUARD (d != 0) ELSE RET 0
    %quociente = DIV [n, d]
    RET %quociente
```

Verificar: `axiom check examples/casos_de_uso/03_divisao_protegida.ax --json` → esperado `PROVED`.

O que a prova garante. O GUARD rejeita d == 0 antes da divisão (canal de rejeição, não valor comum) e o quociente provado fica entre 0 e n.

Pontos da linguagem: `DIV truncada`, `GUARD`, `divisão por zero`.

Experimente. Troque o divisor do TEST por 0 e observe a execução virar rejeição com valor, não erro de runtime.

## 04 — Máximo entre dois valores sem desvio

Problema real. Escolher o maior entre dois preços/forças sem desvios condicionais no corpo.

```
!AXIOM v0.1 @core

@node #maximo
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= -1000 AND a <= 1000 AND b >= -1000 AND b <= 1000
    POST: OUT >= a AND OUT >= b AND OUT <= 1000
    TEST: [3, 9] => 9
    TEST: [12, 5] => 12
  BODY:
    %gt = GT [a, b]
    %diff = SUB [a, b]
    %sel = MUL [%diff, %gt]
    %out = ADD [b, %sel]
    RET %out
```

Verificar: `axiom check examples/casos_de_uso/04_maximo.ax --json` → esperado `PROVED`.

O que a prova garante. OUT é provadamente &gt;= a e &gt;= b: a máscara GT vale 0 ou 1 e a fórmula b + (a-b)*gt reproduz o máximo em todos os casos.

Pontos da linguagem: `GT como máscara 0/1`, `seleção aritmética`, `SUB/MUL/ADD`.

Experimente. Compare com a versão com GUARD...ELSE RET: o else é rejeição com valor, não retorno comum — a execução dos TESTs denuncia.

## 05 — Clamp de percentual entre 0 e 100

Problema real. Normalizar uma entrada externa qualquer para a faixa 0–100 antes de exibir ou persistir.

```
!AXIOM v0.1 @core

@node #clamp_percentual
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= -10000 AND x <= 10000
    POST: OUT >= 0 AND OUT <= 100
    TEST: [42] => 42
    TEST: [-7] => 0
    TEST: [250] => 100
  BODY:
    %neg = LT [x, 0]
    %um_menos_neg = SUB [1, %neg]
    %base = MUL [x, %um_menos_neg]
    %big = GT [%base, 100]
    %folga = SUB [100, %base]
    %over = MUL [%folga, %big]
    %out = ADD [%base, %over]
    RET %out
```

Verificar: `axiom check examples/casos_de_uso/05_clamp.ax --json` → esperado `PROVED`.

O que a prova garante. Para x em ±10000, a saída fica provadamente em [0,100] nos três caminhos (abaixo, dentro, acima).

Pontos da linguagem: `LT/GT máscaras`, `clamp aritmético`.

Experimente. Passe TEST: [-7] =&gt; 0 e [250] =&gt; 100 pela execução e confira os três caminhos.

## 06 — Média inteira de dois valores

Problema real. Média de duas notas/valores sem transbordar a soma intermediária.

```
!AXIOM v0.1 @core

@node #media_de_dois
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000
    POST: OUT >= 0 AND OUT <= 1000000
    TEST: [10, 20] => 15
  BODY:
    %soma = ADD [a, b]
    %media = DIV [%soma, 2]
    RET %media
```

Verificar: `axiom check examples/casos_de_uso/06_media.ax --json` → esperado `PROVED`.

O que a prova garante. Com entradas até 1000000 a soma cabe no Int64 e a média fica na mesma faixa — sem divisão por zero (divisor constante 2). Nota: o ADD intermediário só é livre de overflow dentro da PRE; operandos próximos de Int64_MAX transbordam e são rejeitados.

Pontos da linguagem: `ADD+DIV composição local`, `truncamento`.

Experimente. Com entradas ímpares a média trunca para baixo: [10, 21] =&gt; 15. Confira a semântica de truncamento.
