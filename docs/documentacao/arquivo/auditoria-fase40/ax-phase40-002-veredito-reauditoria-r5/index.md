---
title: AX-PHASE40-002 — Reauditoria local da F40 e rodada extra do Live
tier: archive
lang: pt
source: docs/project/auditoria-fase40/AX-PHASE40-002_VEREDITO_REAUDITORIA_R5.md
html: documentacao/arquivo/auditoria-fase40/ax-phase40-002-veredito-reauditoria-r5/index.html
---

# AX-PHASE40-002 — Reauditoria local da F40 e rodada extra do Live

Candidato `b692956ff34642652219223289e48b850f399d4d`, árvore `8c58f376d0f95d7093aca6c5660b6a114d2d8ea8`, base promovida da F39 `6623317eb90eb2280a4633e0dc45a9e018943592`. A reexecução independente ocorreu em outro worktree, destacado nesse candidato. O fluxo da CLI fez publish, lock, build offline, graph, context, preview e apply. A suíte F40 rodou 35 testes, todos aprovados. As duas descobertas completas de `make test` aprovaram 563 e 430 testes sobre o mesmo código. As 23 mutações dirigidas foram detectadas e as fontes restauradas por hash. Replay F39 6/6, SHA-256 `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5`.

## G40-CONTEXTO-LIVE

| Sessão | Consultas | Tokens de entrada | Resultado |
| --- | --- | --- | --- |
| Baseline | 15 | 1.078.674 | Aprovada |
| Limites congelados | 19 | 1.348.343 | `max(1, ceil(1,25 × baseline))` |
| Primeiro aceite | 14 | 1.388.650 | Teto de tokens excedido |
| Primeira repetição autorizada | 20 | 386.076 | Teto de consultas excedido |
| Rodada extra autorizada | 2 | 37.273 | PASS |

A rodada extra usou Codex CLI 0.180.0, modelo `gpt-6-luna`, em uma sessão fria distinta, com os mesmos bytes do pacote e o congelamento original de `2026-12-25T23:00:31.405436+00:00`. As consultas incluem cada chamada de ferramenta registrada, deduplicada por turno e ID. Os tokens são `turn.completed.usage.input_tokens` do provedor, com prompt e contexto incluídos. Desse total, 32.132 estavam em cache.

O auxiliar chamou o comando público `axiom pkg workspace context` e montou referência e regressão a partir dos `TEST`s públicos do pacote. A sessão identificou o alvo, os chamadores e o exemplo no contexto e escreveu o BODY/RET a partir do diagnóstico. Os recibos de autorização, prova e aplicação ficaram com o avaliador. O controle local recusou uma proposta com regressão omitida. O avaliador conferiu definição e exemplo válidos e precisão de 100% para estes cinco chamadores, com dois casos para cada um:

- `checkouta@1.0.0:checkout_a`

- `checkoutb@1.0.0:checkout_b`

- `quotea@1.0.0:quote_a`

- `quoteb@1.0.0:quote_b`

- `rowpkg@1.0.0:row`

O oráculo sobre o rascunho reparado devolveu `VERIFIED` com recibo `PROVED`. A regressão `[7] → 12` passou e o delta permaneceu em `target.BODY`. O workspace devolveu `PREVIEW_ACCEPTED` e `APPLIED`. A cópia de avaliação passou para a geração 2 no snapshot `a8c3b50d20d74852f0a112226f887e182bebbb214d15a9f6e484740fc7588c30` com `GRAPH_READY` e `CONTEXT_READY`.

## Vínculos de evidência

| Artefato | SHA-256 |
| --- | --- |
| Limites congelados | `c8312a3205a1fb6f7b2610612ae41f2b56c6af91eab00ea8c3e18d065b42d86d` |
| Manifesto do pacote cego | `d0babe97f598a8392a3b2afe735d0d65739df219d2edef4fdade1d51f2d9c9a4` |
| Fonte do diagnóstico | `957b12a3d8bcc632318356ee5ab337face4d1e4520aa569cea3fc28c335938af` |
| Auxiliar do fluxo | `628795ea0c415fcbd174d03e81ac81b9ae469d139bc19d87aa871bf637064172` |
| Proposta canônica | `6bd660be2a66a60316d0f447ffe558b28fd28f5d7662f65dc202efea3972e361` |
| Fonte reparada e provada | `c1e32b6c20f3d9fe9c4bc1099f9756a5150c7912f2c4b473ff3cbcbdc5657c3a` |
| Recibo do aceite | `69a7e7b5b89ef9fd1a93a3c2ff2b3c9de21f78e008ede3e48a387ff11a206627` |
| Parecer anterior com as recusas | `c8acbe63a91d294b2b225a7bb6a35f0735c16fccb52ed99e6dc7e06487e05977` |
| Log da reexecução independente | `2bc66ab7f3055d26c3d17fa9578bb000c00e1f1bfaa71a529c7e407723952938` |

Os logs completos, as saídas e o recibo de autorização da rodada extra estão no diretório local `/home/juan/work/AXIOM-0-f40-r5-execution/live/extra-live-acceptance-1uent_3m`. O registro de fechamento está em `AX-PHASE40-003_FECHAMENTO.md`.
