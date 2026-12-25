---
title: AX-PHASE39-003 — Fechamento da F39 (AX-LOCAL-ORACLE)
tier: archive
lang: pt
source: docs/project/auditoria-fase39/AX-PHASE39-003_FECHAMENTO.md
html: documentacao/arquivo/auditoria-fase39/ax-phase39-003-fechamento/index.html
---

# AX-PHASE39-003 — Fechamento da F39 (AX-LOCAL-ORACLE)

## Decisão do operador

Em 25/12/2026, Juan dispensou expressamente a amostra fria de G39-FUBU e autorizou o fechamento no candidato `125a3c0d10410beb5c3f25b91bcd16ee6f9ccb69`. A dispensa cobre a amostra fria desta fase. O exercício reproduzido permanece identificado como fixture e a amostra live consta como dispensada. A decisão conserva os gates de adoção das fases posteriores.

## Veredito no candidato

F39 `CLOSED_VERIFIED` no SHA auditado acima, árvore `e6c50e320e29d4237f1b786ee82accf5199da5f2`, PR #2. F40 `PLANNED`, com abertura reservada a autorização específica. A promoção incorpora o código e as fixtures auditados e atualiza os registros e as projeções de fechamento.

- A rodada R6 validou o worker, o vínculo do recibo e o comportamento inconclusivo. A rodada de correção confirmou o reparo do BF39-PEER-01 e resolveu os quatro achados posteriores: alvo divergente, ausência de casos, cobertura incompleta de replay e divergência do campo de nota no descriptor.

- Em CPython 3.12.12, Node 22.20.0 e Z3 4.13.4 com lock de hashes: F26 40/40, F37 23/23, F39 18/18, replay 6/6 e dois builds strict de 602 arquivos com árvore limpa. Os quatro mutantes definidos para as correções foram detectados. A mutação desta rodada cobre esses quatro controles.

- Controles observados: alvo divergente e caso obrigatório ausente retornam `INVALID_REQUEST`. Caso de regressão com esperado incorreto retorna `CASE_MISMATCH`. Corpus vazio, incompleto ou duplicado falha. Nota textual é aceita, nota não textual é recusada. O reparo positivo continua formal e executa cinco casos, entre eles `[7] → 12`.

- GitHub Actions 51777421169 vinculado ao SHA auditado: smokes Python 3.11 e 3.12 e full em 3.12 aprovados. As duas descobertas de `make test` executaram 528 e 395 testes.

- O descriptor corrigido tem SHA-256 `bc4bb097d7746cfcf2da32e7094dc0cc1fffd68de2bcf4ec9dbe94f191b567b2`. Check, prévia positiva e replay mantiveram os hashes do resumo anterior. A fixture original permaneceu com SHA-256 `0b10f3d0ccce63760cfed812c31e4e4884457006c0eb0703e878567c37643637`.

O parecer R6 e o relatório de execução preservam seus estados históricos. O registro de fechamento acima governa o estado atual.
