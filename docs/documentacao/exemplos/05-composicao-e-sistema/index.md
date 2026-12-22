---
title: Composição e sistema
tier: example
lang: pt
source: docs/project/04_Exemplos_e_Casos_de_Uso/05_composicao_e_sistema.md
html: documentacao/exemplos/05-composicao-e-sistema/index.html
---

# Composição e sistema

CALL entre nós provados, capabilities auditadas (com a policy do arquiteto entregue junto), buracos ?hole com contrato, canais locais e testes embutidos na SPEC.

## 22 — Composição de nós via CALL

Problema real. Reusar o cálculo de imposto aprovado em outro nó sem duplicar a prova.

```
!AXIOM v0.1 @core

@node #imposto_10
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0 AND OUT <= 100000
    TEST: [1000] => 100
  BODY:
    %imposto = DIV [x, 10]
    RET %imposto

@node #total_com_taxa
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= x AND OUT <= x + 100000
    TEST: [1000] => 1100
  BODY:
    %imposto = CALL #imposto_10 [x]
    %total = ADD [x, %imposto]
    RET %total
```

Verificar: `axiom check examples/casos_de_uso/22_composicao_call.ax --json` → esperado `PROVED`.

O que a prova garante. O chamador prova seu contrato apoiado na POST do chamado (imposto_10 em [0,100000]) — composição com prova local dos dois lados.

Pontos da linguagem: `CALL #node`, `Assume-Guarantee`, `dois @node provados`.

Experimente. Enfraqueca a POST do #imposto_10 e observe o #total_com_taxa perder a prova junto.

## 23 — Efeito auditado via @cap

Problema real. Registrar um total num log de auditoria sem abrir mão da prova do valor que retorna.

```
!AXIOM v0.1 @core

@cap #AuditLog
  ALLOW: [Record]
  DENY: [Delete, NetworkExternal]

@node #registrar_total
  IN: [total: Int64, log: @cap#AuditLog]
  OUT: Int64
  CAPS: [#AuditLog]
  BUDGET: [Latency<=5ms, Calls<=1, Mem<=4KB]
  SPEC:
    PRE: total >= 0 AND total <= 1000000
    POST: OUT >= 0 AND OUT <= 1000000
    TEST: [42] => 42
  BODY:
    %registrado = CALL log.Record [total]
    RET total
```

Verificar: `axiom check examples/casos_de_uso/23_cap_auditoria.ax --json --policy examples/casos_de_uso/audit_policy.axpolicy.json --allow-unsigned-policy` → esperado `PROVED`.

O que a prova garante. A capability declara exatamente Record permitido e Delete/NetworkExternal negados; o nó mantém CAPS mínimos e a prova do retorno. Sem a policy do arquiteto a CLI recusa com POLICY_REQUIRED antes de provar.

Pontos da linguagem: `@cap ALLOW/DENY`, `CAPS`, `CALL efeito`.

Experimente. Peça uma operação fora do ALLOW (ex.: Delete) e veja a fronteira estática/taint recusar.

## 24 — Buraco ?hole consumido por um nó

Problema real. Delegar a taxa de entrega a um worker/swarm mantendo o total provado mesmo sem conhecer a implementação.

```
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

Verificar: `axiom check examples/casos_de_uso/24_hole_e_no.ax --json` → esperado `PROVED`.

O que a prova garante. O nó prova OUT em [valor, valor+5000] apoiado apenas na SPEC do ?hole — quem preencher o buraco precisa satisfazer exatamente esse contrato.

Pontos da linguagem: `?hole SPEC`, `HOLE`, `contrato do buraco`.

Experimente. Preencha o buraco com um @fill que viole a POST do hole e veja a síntese/verificação recusar.

## 25 — Canal local CHAN/SEND/RECV

Problema real. Passar um valor por um canal interno (fila) preservando a faixa provada de ponta a ponta.

```
!AXIOM v0.1 @async

@node #eco_via_canal
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB, Queue<=4]
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT == x
    TEST: [42] => 42
  BODY:
    %canal = CHAN_NEW [2]
    %enviado = SEND [%canal, x]
    %recebido = RECV [%canal]
    RET %recebido
```

Verificar: `axiom check examples/casos_de_uso/25_canal_local.ax --json` → esperado `PROVED`.

O que a prova garante. O valor recebido é exatamente o enviado: OUT == x provado através de SEND/RECV (o canal não transforma o valor), além da faixa [0,1000000].

Pontos da linguagem: `CHAN_NEW`, `SEND`, `RECV`, `@async modelo mental`.

Experimente. Envie outro registrador e ajuste a POST: o canal não transforma o valor, só o transporta.

## 26 — Vetores de teste na SPEC

Problema real. Documentar comportamento esperado em casos concretos (zero, meio, teto) junto do contrato.

```
!AXIOM v0.1 @core

@node #dobro_limitado
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 500000
    POST: OUT >= 0 AND OUT <= 1000000
    TEST: [0] => 0
    TEST: [21] => 42
    TEST: [500000] => 1000000
  BODY:
    %dobro = ADD [x, x]
    RET %dobro
```

Verificar: `axiom check examples/casos_de_uso/26_testes_embutidos.ax --json` → esperado `PROVED`.

O que a prova garante. TESTs são executados na verificação (não substituem a prova): os três vetores conferem e a POST cobre todos os valores, não só os testados.

Pontos da linguagem: `TEST múltiplos`, `execução concreta`, `OBSERVED vs prova`.

Experimente. Altere um TEST esperado errado e veja a verificação rejeitar mesmo com a prova SMT verde — estágios distintos.
