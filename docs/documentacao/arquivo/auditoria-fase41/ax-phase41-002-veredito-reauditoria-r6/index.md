---
title: AX-PHASE41-002 — Veredito local de reauditoria R6 (AX-HOST-ABI)
tier: archive
lang: pt
source: docs/project/auditoria-fase41/AX-PHASE41-002_VEREDITO_REAUDITORIA_R6.md
html: documentacao/arquivo/auditoria-fase41/ax-phase41-002-veredito-reauditoria-r6/index.html
---

# AX-PHASE41-002 — Veredito local de reauditoria R6 (AX-HOST-ABI)

PASS. Este registro portável consolida o parecer independente R6 e a verificação final de prontidão executada no fechamento, no mesmo ciclo e sem reabrir o escopo.

## Candidato e linhagem

- Candidato auditado na R6: `2f4030f3ace8ce9545c3c6eace41ad8ae209c1ab` (código `0a8a5e30f14c2979c5cf63052cd5bd1a3a9c8478`), sobre a abertura `5c59dea79fbca5ea71c2dfecc7e261abef10a75b` e a base promovida da F40 `ca22d0b960b4039ecadfe52a366ac4f52036497f` (ancestralidade confirmada).

- Delta final desta execução: correção mínima de prontidão em `20439b94e7dbfce684de226444167ed9ea399df2` (`axiomc/host_abi.py` + regressivo + inventário F26 + manual; evidência em `AX-PHASE41-001_RELATORIO.md`, adendo R6). Nenhum outro comportamento de runtime foi alterado após o PASS.

## O que a R6 confirmou no candidato

- `BF41-R5-01` resolvido: v0 alheio (tabela e view) e v1 sem unicidade recusam antes da prontidão com rc 2 e preservação; v2 com `amount TEXT` recusa antes da prontidão; v0 vazio, v1 canônica (`LOOKUP FOUND`, ID original) e v2 canônica valem.

- Gate F41 independente 32/32 rc 0; matriz dirigida 25/25 com restauração por SHA-256; F36 9/9 (índice 2.708.168 ≤ 2.800.000); replay F39 6/6 `dfd5efaa89796219…`; dois builds strict idênticos de 620 arquivos; `make test` do executor 595 + 462 conferido pelos logs.

## Verificação de prontidão liquidada nesta execução

- Peer com `user_version=163` encerra o descritor sem `R`: a abertura a frio falha rápido com `BACKEND_ERROR` (não consome a janela de prontidão), sem criar pedido, reserva, intenção, confirmação ou efeito; leituras do ledger/peer por conexões novas conferidas.

- Respawn com o peer morto e o banco corrompido: a sessão morta é descartada, a reabertura encontra EOF imediato (`BACKEND_ERROR` rápido), nenhum EMIT novo é autorizado e as transições persistidas ficam recuperáveis; restaurada a versão, `resume` reconcilia pelo `LOOKUP` sem reemissão.

- Descritor aberto sem dados (peer pausado na migração) continua aguardando legitimamente até a liberação, quando conclui e serve normalmente — espera legítima, término antecipado e prontidão são três resultados distintos e observados.

## Gates finais no HEAD efetivo

Gate F41 33/33 rc 0; mutação 26/26 semanticamente detectada (diff, log e asserção identificada por caso; restaurações por SHA-256); `check_phase40.sh` 35 OK; replay F39 6/6; F26 40, F31 14, F36 9, F37 23, F39 18, Phase10 8, Phase11/15 rc 0; `make test` 596 + 463 OK; dois builds strict byte-idênticos no HEAD de fechamento, índice sob o teto de 2.800.000 bytes e árvore limpa (hashes/logs no registro de fechamento e no pacote de evidências da rodada).
