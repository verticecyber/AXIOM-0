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

Verificar: axiom check examples/casos_de_uso/12_sinal.ax --json → esperado PROVED.

O que a prova garante. GT menos LT produz exatamente -1/0/1 para qualquer x da PRE — prova cobre os três intervalos de uma vez.

Pontos da linguagem: GT/LT máscaras, SUB de flags.

Experimente. Adicione TEST: [-1000000] => -1 e TEST: [1000000] => 1 (as fronteiras da PRE) ou relaxe a PRE para x  55 confere. (Fortalecer a POST para OUT <= n*50 foi tentado na F36 e não fechou limpo no Z3 dentro do budget — a POST provada acima é a declarada, sem inflação.)

Pontos da linguagem: LOOP, INV, DECREASES, BUDGET Steps.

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

Verificar: axiom check examples/casos_de_uso/16_contagem_passos.ax --json → esperado PROVED.

O que a prova garante. A invariante acc <= i prova OUT <= n ao sair do laço, com terminação por DECREASES.

Pontos da linguagem: LOOP, INV acc <= i, DECREASES.

Experimente. Troque o passo para acc + 2 e veja qual cláusula da INV/POST quebra primeiro.
