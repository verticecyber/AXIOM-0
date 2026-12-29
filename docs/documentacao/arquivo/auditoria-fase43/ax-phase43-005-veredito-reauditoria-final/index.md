---
title: AX-PHASE43-005 — Parecer final da reauditoria F43
tier: archive
lang: pt
source: docs/project/auditoria-fase43/AX-PHASE43-005_VEREDITO_REAUDITORIA_FINAL.md
html: documentacao/arquivo/auditoria-fase43/ax-phase43-005-veredito-reauditoria-final/index.html
---

# AX-PHASE43-005 — Parecer final da reauditoria F43

PASS sem bloqueadores no escopo local da F43. Candidato executável `641c200b82aa5e6b1f90ebf0f53113f472b5a803`, árvore `5be8db08b0f65c68100731544f8bb75ab00d366a`. HEAD documental da entrega `06b3c832ccd4e11d744c980073191792be8ff810`, árvore `10a82da4457b30030fb4f8bb4fe59105b557fbec`.

| Evidência | Resultado registrado |
| --- | --- |
| Correções R3 | Quatro controles reexecutados em checkout separado. Resultado tardio recusado, janela de métricas demonstrada, recibo de gate inconsistente recusado e cálculo exato de orçamento confirmado |
| CLI | Prova e refutação pelo serviço real. Recibos de admissão e terminal verificados em novos processos. Quatro obrigações conferidas via F39 |
| Gate e replay | PASS dedicado. O live sem admissão foi registrado como UNAVAILABLE, rc 2 e zero chamadas. Replay F39 6/6 com SHA-256 `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5` |
| Matriz | 29 controles detectados, com hashes de log/diff e restauração conferidos |
| Evidência do executor | Gates 3.11/3.12, regressões e make test 653 + 520 registrados no pacote. O parecer separado reexecutou os controles e o gate dedicado e conferiu os hashes da matriz. |
| Site entregue | 646 arquivos, manifesto SHA-256 `9c90445326aee3cbcf2b4ca67022f97d2cb5a26e2566b7c45471580335781112` |

Parecer JSON original em `~/work/CLAUDE_AXIOM0_F43_REAUDITORIA_FINAL_20261229.json`, SHA-256 `7fca5390fed0bf556bf572b996c4c2f23864ce049ee4366123aff2129dd0453f`. O JSON está no pacote final `EVIDENCIAS_F43_R3_FINAL.zip` de 272606 bytes, SHA-256 `fcc53835ed662c740df5d23f0c3a4c7eaf8f59e27372a3b8324dd01896f8284a`. Foram lidas e verificadas as 127 entradas do manifesto.

Este parecer registra o resultado local. A decisão do operador está no documento de fechamento.
