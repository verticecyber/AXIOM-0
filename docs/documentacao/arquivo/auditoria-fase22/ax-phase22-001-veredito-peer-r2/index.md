---
title: Veredito Peer R2 — Fase 22 (AX-NATIVE-SAFE) — APROVADA
tier: archive
lang: pt
source: docs/project/auditoria-fase22/AX-PHASE22-001_VEREDITO_PEER_R2.md
html: documentacao/arquivo/auditoria-fase22/ax-phase22-001-veredito-peer-r2/index.html
---

# Veredito Peer R2 — Fase 22 (AX-NATIVE-SAFE) — APROVADA

Arquivado em 2026-12-14 a partir do veredito de re-auditoria peer (rodada 2), sobre `71eab723036836f2706b04111a48e17f578fd1b9` ("Phase 22 round 2 READY_FOR_REAUDIT"), sobre a R1 `2cb51ab` reprovada. Auditor peer independente (executor: Muse Ember; o auditor não escreveu o código). Ambiente: Python 3.12.3, z3 4.13.4, cryptography 44.0.0, gcc 13.3.0; venv zerado com `--require-hashes` (instalou); nativo `-O1`/`-O2 -Werror` e ASan/UBSan limpos. Confiança zero nos números do executor.

VEREDITO FINAL: APROVADA — recomendada `CLOSED_VERIFIED`, liberando a Fase 23.

## Números brutos (reexecutados pelo auditor)

| Execução | Resultado |
| --- | --- |
| Matriz congelada | 34 testes OK, 10 expected failures (15,2s) |
| Suíte F22 | 17/17 OK (105,9s), incl. os 2 testes novos da R2 e fuzz 5.000 |
| Suíte completa | 259 testes OK, 10 expected failures (228,5s), sem flake nesta corrida |
| Fuzz próprio ASan/UBSan (semente 20261216, 2.000 vetores, metade check metade build) | 0 falhas, rc∈{0,1,2} (94/1866/40), zero sanitizer/timeout |

Nota de contagem do auditor: o executor declarou “257 OK”; o reexecutado é 259 = 257 da R1 + 2 testes novos da rodada 2. Divergência de declaração, não de comportamento — a suíte está verde e maior que o declarado. (Registrado aqui e corrigido no arquivo R1.)

## Bloqueio 1 (P0-01, vácuo) — FECHADO

`check` rejeita rc=1 todo nó com zero cláusulas POST, com `no POST obligation … fail-closed, never vacuous`. Reexecutado: sem SPEC, SPEC vazio, só PRE, só INV, só TEST, INV+TEST, PRE+INV+TEST → todos rc=1, nenhum `INTERVAL_VERIFIED`. POST em comentário (`; POST: …`) → rc=1 sintático. Multi-nó: A decidido + B vácuo → rc=1 nomeando #b; vácuo primeiro → rc=1 nomeando o vácuo; três nós com o do meio só-PRE → rc=1 nomeando o do meio. POST de irmão não salva nó vazio. Ambos decididos → rc=0 com `INTERVAL_VERIFIED` por nó. Qualidade do POST: falso rc=1; não decidido sem PRE rc=1; PRE insatisfatível rc=1; forma inválida `OUT + 1 >= 0` rc=1; `OUT >= OUT` rc=1. Nenhum `PROVED` emitido.

Observação não-bloqueante: POST fraco mas decidido recebe `INTERVAL_VERIFIED` — é obrigação decidida e verdadeira; a força do contrato é do autor, como no tier PROVED do Python. build/run/hash de programa sem SPEC seguem rc=0 sem veredito — consistente com a matriz (veredito é do `check`; build não certifica).

## Bloqueio 2 (P2-07, profiles) — FECHADO

Os cinco profiles proibidos com programa de POST decidido: check/build/run rc=2 (`UNSUPPORTED_IN_NATIVE_SUBSET: profile '…' outside native subset`), hash rc=0 sem gate, nos cinco. Permitidos (`@core @verified @systems @finance`): check rc=0 `INTERVAL_VERIFIED`, build/run/hash rc=0. Variantes próprias: profile inventado `@invented`, caixa `@Core`/`@CORE`, `@corex`, `@verifiedx`, sem `@`, ausente → rc=1 sintático em todos os comandos inclusive hash (nunca aceito calado); válido+inválido e inválido+válido juntos, duplicados → rc=1 `Trailing tokens`; espaços extras e tab antes de `@edge` → rc=2; `@edge;`/`@core;` → rc=1. Nenhuma grafia fura o gate.

## Adaptação colateral `bad.ax` (Fase 12) — NÃO enfraquece

Diff conferido: ganhou `POST: OUT == 0`, decidido e verdadeiro para `CONST 0 / RET %0`; o `TEST [10] => 20` continua errado e a rejeição exercitada continua `SPEC_TEST_VECTOR_CHECK`, agora isolada da rejeição por vácuo. Correção de isolamento, não afrouxamento.

## Veredito por ID

| ID | Veredito | Base |
| --- | --- | --- |
| P0-01 | APROVADA | Bloqueio 1 fechado com variantes; restante já aprovado na R1 |
| P0-02 | APROVADA | R1 + regressão completa verde |
| P0-07 | APROVADA | R1 + fuzz próprio R2 limpo |
| P1-03-C11 | APROVADA | R1 + regressão |
| P1-07 | APROVADA | R1 + regressão |
| P1-08 | APROVADA | R1 + regressão |
| P1-13 | APROVADA | R1 + regressão |
| P2-03 | APROVADA | `-O1`/`-O2 -Werror` limpos nesta rodada |
| P2-04 | APROVADA | R1 + regressão |
| P2-07 | APROVADA | Bloqueio 2 fechado com variantes |
| RT-03 | APROVADA | R1 + regressão |
| RT-04 | APROVADA | Idem P2-03 |
| RT-05 | APROVADA | R1 + regressão |

## Limitações desta auditoria (declaradas)

- Escopo R2 conforme adendo: os 2 bloqueios com variantes + regressão completa; os demais grupos de PoC da R1 não foram reexecutados um a um nesta rodada (cobertos pela suíte completa verde e pelo diff R1→R2 de 13 linhas no nativo, lido integralmente).

- Fuzz próprio menor que o da R1 (2.000 vs 5.000), declarado.

- Mesma família de modelo do executor — independência de processo e execução; confirmação cross-family segue desejável como nota.

## Promoção

Fase 22 promovida a `CLOSED_VERIFIED` com base neste veredito (2026-12-14, sobre `71eab72`). Fase 23 (`AX-BACKEND-PARITY`) liberada.
