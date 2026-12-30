---
title: AX-PHASE43-001 — Relatório da candidata AX-VERIFY-SERVICE
tier: archive
lang: pt
source: docs/project/auditoria-fase43/AX-PHASE43-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase43/ax-phase43-001-relatorio/index.html
---

# AX-PHASE43-001 — Relatório da candidata AX-VERIFY-SERVICE

Candidata local `READY_FOR_REAUDIT`. A F43 segue `IN_PROGRESS` para aceite do operador; a avaliação live está `UNAVAILABLE` nesta abertura (sem admissão de modelo/endpoint/orçamento) e a F44 permanece `PLANNED`. Base F42 promovida `59b76566859f467b8b4cd8b6619a8099a00013a1` (árvore `92f089946dd5b1f6d2aba0fccbad9e37e23d9e24`), abertura F43 `48c73e1e9101343c4b70c2a5a5c7ebe2c295d37f`. Candidato executável `f89d11f1dcd63e34f41ee55fd42fe7b43a3e27f9` (árvore `2ef33664925ec45fee15925c9be03c2463fb4e53`), congelado antes dos gates; o HEAD documental é provado por delta vazio sobre `axiomc/`, `evals/`, `scripts/check_phase43.sh` e a suíte dedicada.

## O que foi entregue

- `axiomc/verify_service.py`: supervisor de um processo por estado (lock `flock` antes do bind, socket `0600`, estado `0700`), admissão transacional em SQLite (`WAL`, `FULL`, esquema v1), fila FIFO 2 ativos + 4 esperando, 1 ativo + 2 esperando por par principal/projeto, quotas 8/principal e 5/projeto por janela UTC alinhada de 60 s (PC compartilhado entre A e B sem vazamento de tarefas), deadline absoluto de 12 s desde a admissão, um worker descartável por tarefa com grupo de processos encerrado/colhido em cancelamento, timeout e `SIGTERM` (teto de 3 s), retenção de 24 h com expurgo transacional + checkpoint/truncamento do WAL + `VACUUM`, e snapshot de métricas agregadas sem IDs.

- `axiomc/verify_service_worker.py`: processo descartável por tarefa que chama a lógica F39 (`run_check_envelope`) no próprio processo, com rlimits de CPU/ESPAÇO da F39, e devolve o wrapper vinculado a tarefa/pedido/config; o supervisor valida esquema/identidade/digest e descarta resposta forjada, truncada, oversized ou tardia.

- `axiomc/verify_service_receipt.py`: recibos fechados `axiom.verify-service.receipt.v1` (admissão quota 1, terminal quota 0) assinados com Ed25519 sobre JSON canônico com domínio literal + NUL; `axiom service verify-receipt` valida offline com a chave pública confiável do operador e divulga só identidade, estado e digests.

- Dispatch exclusivamente `axiom service serve|verify-receipt` no `cli.py` existente; `evals/run_phase43_live.py` falha fechado (`UNAVAILABLE`, rc 2, zero tentativas) sem admissão congelada completa e nunca classifica simulação como live.

- Fixtures sintéticas públicas, manifesto held-out sob custódia do avaliador, manual `docs/verify-service.md` e gate versionado `scripts/check_phase43.sh`.

## Gates sintéticos (evidência)

Suíte dedicada `tests/adversarial/test_phase43_verify_service_suite.py` (20 testes, processos supervisor/workers/cliente reais, estado temporário, contas A=PA/PC e B=PB/PC, barreira de harness para saturação determinística, sem qualquer gasto externo):

| gate | prova |
| --- | --- |
| G43-ADMISSION | duas contas submetem/consultam; frame contado com LF; credencial/projeto/id/UTF-8/campo extra/tamanho+1 recusados com zero worker |
| G43-BACKPRESSURE | 2 ativos + 4 na fila, limites por par, contadores exatos, quota e identidade sobrevivem ao restart |
| G43-WORKER | PID/diretório distintos por tarefa, resposta vinculada, F39 real, cancelamento em fila/ativo com reap do grupo, resposta tardia/forjada/oversized descartada, SIGTERM ≤ 3 s com cliente sem drenar |
| G43-ISOLATION | B não vê, cancela nem lê resultado de A mesmo com `task_id` conhecido; retorno idêntico ao de tarefa inexistente |
| G43-RECEIPTS | assinatura sobre recibo canônico, verificação offline em processo novo, reexecução amostral de prova e refutação; adulteração de identidade/config/estado/obrigação, chave errada e campo extra recusam |
| G43-RETENTION | após execução e expurgo, arquivos/banco/WAL sem fonte, payload ou credencial; controle com expurgo desativado mantém a linha expirada (detector distingue) |
| G43-COST | carga sintética de 20 pedidos por conta a 20 ms respeita tetos; interrupção entre admissão e resultado vira terminal `INTERRUPTED` sem reexecução |
| G43-LIVE | sem admissão, orçamento insuficiente, backend simulado e endpoint indisponível retornam `UNAVAILABLE` sem empiria nem fallback |

Logs (SHA-256): suíte `a626328ebade7e852a60295ef7e9f0042a631459f3842251d0e11234ace4683b`; gate38-smoke `61508e65d801aa3c1bca08fbeacea4e26718f87d6c67c4b617d474de62a9a0a8`; gate40 `142f60f24a7574399b2eec43ded83a691e6f76a8dd73097efd149615f0790845`; gate41 `d554d3ad903393cc76efd0d89035ac6aab22168461466bfb670de0fc545eaeb1`; gate42 `18fbf6d65be2f3ece77948e48fba5b052e777931ef81fbae8ee1e250bd2fed63`; gate39 `a509c88e8d0475781bbb61084cf1aa6b88cb7c9dc33a79db6f692e001b993827`; replay `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5`; F26 `6c594dc0009d2604cb1b952d0f7e210d4acfd43e632e8d31d5e599b2bdf49ba3`; F31 `81d4e8ce64350b0809ac9178d5a33145ee90720b37c5d769c508a8e36ca4d04e`; F36 `f6044e4739025c813d908ef53321220829cebdf1709aa6acc538805ea1b13b60`; F37 `f880d57684eb632e7858fadee82df48b8272aee35961c1e7a4396d78d2a932e9`. `make test` (duas descobertas): 631 + 498 OK no candidato, log `374dcd5c8b68087574cfb4168089435f4b73b24014a6a09373cd9e5392e3f5bf`. Site: dois builds strict pelo gerador do projeto com manifestos idênticos (638 arquivos no candidato, manifesto `9103c948e281a7537cdce9ecb4814e27c6d6c235ef21c4018ad380ee8a0a32c8`), índice de busca de 2.755.362 bytes (`25bb7647c9a61e1c9ce06622bd89825e5bb80e81608202ec27e8562ef7bd6e21`) no candidato; no HEAD documental (que regenera o site com este relatório) são 640 arquivos e índice abaixo do mesmo teto de 2.800.000, conferidos em checkout limpo contra a árvore commitada. Whitespace limpo em log separado. Matriz de mutação 12/12 com asserções semânticas e restauração por SHA-256: manifesto `eedd742164cb2566d16edb25040e9597784c6f704e428b0824f80ecb7a4b7db5`.

## Avaliação live

`UNAVAILABLE` por ausência de admissão do operador (janela, modelo/snapshot, endpoint exato, tetos de requisição/custo e retenção do provedor). Nenhuma empiria live é alegada; o código da trilha existe e recusa simulação como live. A sondagem fria, as cinco seeds 0–4, o teto de duas tentativas e o contador BPE normativo seguem o AX-EVAL-PROTO-001 quando houver admissão própria.

## Limites e pendências

- Sem SLO ou capacidade além do cenário sintético medido; sem transporte público, UI, deploy ou diversidade de modelos.

- Resultado íntegro apenas em memória por 120 s no mesmo processo; após isso resta o recibo.

- Ruído permitido apenas em RAM (buffers do worker e do socket); a verificação de retenção cobre arquivos, banco e WAL do diretório autorizado.

- Pendentes de decisão própria do operador: aceite da F43, admissão live, push/PR/merge/publicação e abertura da F44.

Veredito do executor: gates exigíveis verdes; `READY_FOR_REAUDIT` com a fase `IN_PROGRESS`. Live `UNAVAILABLE` explícito requer decisão para encerrar.
