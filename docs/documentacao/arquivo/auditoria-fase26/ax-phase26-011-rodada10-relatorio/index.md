---
title: AX-PHASE26-011 — Correção da rodada 10
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-011_RODADA10_RELATORIO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-011-rodada10-relatorio/index.html
---

# AX-PHASE26-011 — Correção da rodada 10

Errata (rodada 11, 2026-12-16): a linha de estado abaixo descreve o instante pré-publicação. A correção da rodada 10 foi publicada em `cb8f853` e reprovada pela reauditoria peer (BF26-R10-PEER-01/02); ver `VEREDITO_F26_PEER_R10.md`.

Data: 2026-12-16 HEAD-base: 796c5de30d1f8c9af5296b58dc30e43abe002533 Estado: R10 local no checkout; sem commit/push e sem promoção. Fase 26: READY_FOR_REAUDIT; CLOSED_VERIFIED vedado. Fase 27 PLANNED.

## Escopo

Correção localizada dos três bloqueadores do veredito peer R9, arquivado em VEREDITO_F26_PEER_R9.md. Não houve alteração do estado público da fase.

## Correções

- BF26-R9-PEER-01 — badge Lens: removido o parâmetro público verify_badge. render_node_lens agora executa verify_node_smt e só encaminha evidência quando o resultado é PROVED. A rotina interna valida proof_kind=node e subject_digest igual ao Merkle hash do nó por require_smt_evidence. O render_lens mantém o gate estático e encaminha evidência somente quando a análise estática passa e o solver retorna PROVED.

- BF26-R9-PEER-02 — bindings do sweep: o coletor AST resolve aliases por escopo introduzidos por tuple/list destructuring, defaults de parâmetros, targets de for/async-for e as bindings de with/async-with via nullcontext. Cinco snippets executam PROVED e a regressão exige um sítio formal inesperado para cada função.

- BF26-R9-PEER-03 — claims: README, REMEDIATION_STATUS e STATUS_LINE deixam explícito que R9 foi publicado em 796c5de e reprovado; descrevem R10 como trabalho local ainda sem commit/push. O HTML do site foi regenerado pelo builder strict.

## Reprodução e validação

Antes da alteração do código de produção, as duas regressões foram executadas contra a implementação do HEAD-base: - a contraprova do sweep falhou no primeiro caso de tuple unpack, sem sítio formal; - a tentativa de passar verify_badge=True não gerou TypeError, confirmando que o parâmetro público ainda era aceito.

Após a correção: - regressão do badge, inventário exato e mutação dos cinco bindings: 3 testes OK; - make test, descoberta principal: 349 testes em 301.829s, OK; - make test, descoberta adversarial explícita: 216 testes em 140.868s, OK; - ambas as execuções sem skips. A primeira descoberta também percorre o pacote adversarial; a segunda é uma execução explícita repetida pelo próprio Makefile; - F24+F26 com ResourceWarning tratado como erro: 50 testes em 20.638s, OK; - MkDocs strict e gate de igualdade byte a byte executados após regeneração: 181 páginas-fonte, 226 arquivos gerados, OK.

## Ambiente observado

Python 3.14.4 no .venv; Z3 4.13.4; Node Linux v22.20.0 (no PATH do script da suíte); gcc 15.2.0. O veredito peer R9 foi executado em outro ambiente (Python 3.12.3, Node v24.22.1, gcc 13.3.0), conforme seu arquivo arquivado. Não atribuí esses números ao ambiente local.

## Limites

Esta rodada executa as contraprovas e suítes localmente, mas não é reauditoria independente. A fase continua READY_FOR_REAUDIT. Não houve commit, push ou promoção; CLOSED_VERIFIED segue vedado até reexecução independente dos PoCs.
