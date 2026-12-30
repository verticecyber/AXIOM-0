---
title: AX-PHASE44-001 — Entrega técnica e reauditoria
tier: archive
lang: pt
source: docs/project/auditoria-fase44/AX-PHASE44-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase44/ax-phase44-001-relatorio/index.html
---

# AX-PHASE44-001 — Entrega técnica e reauditoria

F44 IN_PROGRESS, candidata 4b54b1c8531788bc7fea5a1ad8aefcfa96b91921, árvore 55d533795459ed4c2d3e6a2fa6c48aecb561a16d. Parecer local PASS. Juan aceitou o SHA para o fechamento local. Recomendação técnica RECOMMEND_V1 para os dois pilotos sintéticos medidos.

A F43 foi promovida no PR #7 em a0fc9ead8807d6db8b7ffe9af3b3d192613e70c3 com a mesma árvore e4fdd1a605e72e4f11f91b7144d991f48592573f da base local designada. A abertura 086af1f4 e o trabalho anterior foram preservados. A retomada começou no smoke de lote, com os dois pilotos ainda no diff local.

- Proxy com quota e reserva atômicas. Cortes reais antes de emitir, após efeito e após confirmação. Consultável recupera sem novo efeito. Opaco mantém a incerteza. Desativação e export conferidos no ledger.

- Lote com retomada, colisão recusada, migração v1→v2 e backup restaurado. Os lotes L1/L2 fecharam em 4 registros e soma 13.

- Wheels idênticos e installs fora do checkout em Python 3.11 e 3.12. Suíte F44 16/16 em ambas. Regressões, duas descobertas e site strict conferidos no gate completo. Reauditoria separada com 12/12 mutações.

- Política fria via MCP. 1 e 9 aceitos, 10 recusado. B reproduziu contagem dupla no release cego, aplicou BODY/RET com F39/F40 e passou a regressão. O avaliador repetiu o original, a variante inédita e a referência no wheel final instalado.

Recibo do gate 40ffdec8faaeca5b13c8ac0c05662e85caaf055ddded5cd5f63171b69a0d631e. Os tempos, transcrições, diffs e logs estão no pacote de evidências. O escopo observado é Linux x86_64 com fixture no loopback.
