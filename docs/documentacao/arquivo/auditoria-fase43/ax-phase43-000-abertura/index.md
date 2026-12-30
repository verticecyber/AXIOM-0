---
title: AX-PHASE43-000 — Abertura do piloto privado de verificação
tier: archive
lang: pt
source: docs/project/auditoria-fase43/AX-PHASE43-000_ABERTURA.md
html: documentacao/arquivo/auditoria-fase43/ax-phase43-000-abertura/index.html
---

# AX-PHASE43-000 — Abertura do piloto privado de verificação

F43 `IN_PROGRESS`, rodada 0. Juan autorizou o squash do PR #6 no HEAD `85e7835cbd286a05a94db368b5bc4a5877976f2c` após três checks aprovados e a abertura da F43 com o piloto privado. Registro de abertura em 2026-12-28 UTC.

- Branch `f43/exec`, worktree `/home/juan/work/AXIOM-0-f43`.

- Base efetivamente promovida em `main` `59b76566859f467b8b4cd8b6619a8099a00013a1`, árvore `92f089946dd5b1f6d2aba0fccbad9e37e23d9e24`. A árvore promovida coincide com o HEAD aprovado do PR.

- Checks do PR #6 no HEAD autorizado: smoke CPython 3.11, smoke CPython 3.12 e full aprovados.

- A F42 permanece `CLOSED_VERIFIED`. A F44 permanece `PLANNED`.

## Admissão registrada do piloto

- Operador: Juan. Execução: agente no worktree de trabalho. Avaliação: rodada separada em checkout limpo, sem acesso aos segredos do supervisor.

- Ambiente: Linux x86_64 privado sob controle do operador, CPython 3.11/3.12, cliente local via socket Unix e corpus sintético; execução por demanda em sessões de teste. Registre início e fim UTC de cada sessão. O perfil fixado no prompt limita cada prova a 12 s e cada cenário de carga a 40 pedidos.

- Serviço: verificação pura F39, fila global 2 ativos + 4 em espera, quotas por principal e projeto, cancelamento, workers descartáveis, recibos assinados e prova de retenção. Preserve as garantias da F42 e a execução local.

- Custo e retenção: teto de gasto externo zero para o piloto sintético. Retenção persistida zero para fontes, payloads, dumps e credenciais. Recibos, metadados mínimos e métricas locais agregadas com janela de 24 h. Sem exportador ou backup automático no perfil admitido.

- Modelos live: `UNAVAILABLE` nesta abertura por falta de janela/modelo/endpoint/orçamento autorizados para live. Quando houver autorização própria, use a trilha local com AX-EVAL-PROTO-001, sonda fria e held-out. A admissão privada cobre os gates sintéticos do serviço.

## Disciplina de entrega

Use o prompt F43 atualizado com esta base e o commit de abertura. Quatro rodadas no máximo. Registre resultados do piloto e do live separadamente. O ponto de entrega do executor é `READY_FOR_REAUDIT` com a fase `IN_PROGRESS`, após os gates e com pendências externas explicitadas. Fechamento, publicação, push da F43 e abertura da F44 dependem de decisão própria.
