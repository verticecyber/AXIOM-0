---
title: AX-PHASE41-000 — Abertura da F41 (AX-HOST-ABI)
tier: archive
lang: pt
source: docs/project/auditoria-fase41/AX-PHASE41-000_ABERTURA.md
html: documentacao/arquivo/auditoria-fase41/ax-phase41-000-abertura/index.html
---

# AX-PHASE41-000 — Abertura da F41 (AX-HOST-ABI)

## Decisão e base

Em 2026-12-26, Juan autorizou o squash merge do PR #4 em `main` no HEAD `c0b0be24f6b5c5758b3e1c2712354d58ad4e51c8` e a abertura da F41 sobre o SHA promovido. GitHub confirmou o squash em `ca22d0b960b4039ecadfe52a366ac4f52036497f`. A ponta de `main` e a árvore promovida foram conferidas. A árvore `9b2541a788563f0bf81e926671ba21d94699a1cc` é idêntica à do PR aprovado. A F40 permanece `CLOSED_VERIFIED` no candidato reauditorado `b692956ff34642652219223289e48b850f399d4d`. O parecer externo final é `PASS` no critério autorizado, com Live `RECEIPTS_VERIFIED` no fluxo assistido. PR #4 · CI do head revisado

F41 `IN_PROGRESS`, rodada 0. Branch `f41/exec`, worktree `/home/juan/work/AXIOM-0-f41`, criada do SHA promovido. A F41 trata de capacidades do host, execução estruturada e recuperação de estado conforme `AX-PLAN-001`. F42–44 permanecem `PLANNED`.

## Baseline da abertura

Execuções sobre `ca22d0b960b4039ecadfe52a366ac4f52036497f`, com árvore limpa antes e depois. Ambiente Linux x86_64 com Python 3.12.12, Node v22.20.0, GCC 15.2.0 e Z3 4.13.4. Dependências instaladas por hash com `requirements-f38-linux-x86_64-py312.lock` e instalação editável local. `pip check` passou.

| Entrada | Comando | Resultado e SHA-256 do log |
| --- | --- | --- |
| Regressão F40 | `bash scripts/check_phase40.sh` | rc 0, 35 testes OK. `dd414054cb47f610fe66172aa862bf0e9a5af0d2374a10c4805876188cc43cab` |
| Perfil estruturado existente | `python -B -m unittest tests.test_phase10_async_streams_persist_suite` | rc 0, 8 testes OK. `e2c007749c4926a629b506f3f3a8c7b6b756508b81be3a30643154c40f8d5b55` |

A evidência bruta da abertura fica em `/home/juan/work/AXIOM-0-f41-opening`. O parecer externo recebido da F40 vincula o HEAD anterior e tem SHA-256 `b1316898d233c2d4fbf24a2d31dba9364ed2509647d426b1cd7f67626bc5562e`.

## Recorte e limites do piloto

Use Linux x86_64, um adaptador local de processo com mensagens por canal local, relógio monotônico injetado para replay e armazenamento durável sob a raiz do workspace. Use SQLite local como backend inicial do piloto. Separe a base do supervisor da base usada pelo downstream de integração para que o efeito observado seja conferível após restart real. A política fornecida pelo operador controla capabilities, recursos, ownership e ciclo de vida. Os exemplos puros de reserva e reconciliação da F38 são a referência do núcleo. O lock, a identidade e a autorização da F40 são entradas do perfil.

Tetos iniciais do harness local da F41: 2 workers, fila com capacidade 4, mensagens de até 16 KiB, espaço de endereçamento do subprocesso do piloto de até 256 MiB, deadline de parede de 5 s por chamada e liberação em até 3 s após solicitar cancelamento. Registre relógio injetado e relógio de parede separadamente. Registre recursos efetivamente abertos e seu responsável. Use identificadores e sequências duráveis para correlação e replay. A rede externa, novos fornecedores e generalização para outros bancos ficam para fases ou decisões posteriores.

## Gates de entrega

| Entrega | Controle positivo | Controle de recusa ou falha |
| --- | --- | --- |
| ABI de capability | Recurso declarado executa no perfil local com recibo de versão, autoridade, origem do dado, ownership, erro observável e tetos aplicados. | Capability omitida ou envelope inválido recusa antes de qualquer efeito ou reserva. |
| Ledger, intenção e idempotência | Dois processos reais, mesma chave e mesmo pedido, preservam uma reserva, um efeito observado e um total. Recibos vinculam chave, sequência, identidade do pedido e estado. | Mesma chave com outro conteúdo recusa. Concorrência e reinício preservam a proteção agregada e o vínculo da chave. |
| Interrupção e recuperação | Interromper antes do envio, após emissão antes de confirmação e após confirmação antes de finalização. Reiniciar e retomar por ID, distinguindo preparado, emitido, concluído, falhou de modo conhecido e resultado incerto. | Downstream sem consulta ou idempotência deixa resultado incerto pendente, com zero reenvios automáticos. Conferir o efeito no processo downstream e no ledger. |
| Fila, prazo e cancelamento | A fila atinge a capacidade acordada. Cancelar o supervisor com filhos ativos e verificar, por readback, a liberação de filhos, handles e sockets locais registrados no prazo do piloto. | Ocultar um recurso sobrevivente ou aceitar extensão indevida da fila reprova o controle. Timeout de parede é distinto do relógio injetado. |
| Migração | Migrar fixture de schema anterior, verificar chaves, sequências, totais e saldos e reabrir o estado migrado em processo novo. | Migração interrompida ou entrada inválida deixa versão anterior legível ou restore verificável conforme o contrato. |
| Verificação final | Reexecutar gates F39/F40, perfil de efeitos existente, suítes afetadas e builder strict. Persistir logs e readbacks com SHAs e tempo de recuperação, pendências, duplicatas e intervenções do operador. | Falha de orçamento, prova ou recuperação permanece explícita e impede promoção do resultado. |

Teto de seis rodadas corretivas conforme o roadmap. A evidência distingue prova da cápsula, execução local da fronteira e efeitos do downstream. Comparações de uso do agente usam tarefa, versão do harness e modo de assistência fixados antes da medição. A autorização atual cobre a abertura local.
