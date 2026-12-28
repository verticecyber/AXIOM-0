---
title: AX-PHASE42-003 — Fechamento da F42
tier: archive
lang: pt
source: docs/project/auditoria-fase42/AX-PHASE42-003_FECHAMENTO.md
html: documentacao/arquivo/auditoria-fase42/ax-phase42-003-fechamento/index.html
---

# AX-PHASE42-003 — Fechamento da F42

Estado oficial `CLOSED_VERIFIED`. Em 2026-12-28, Juan autorizou expressamente o fechamento formal da F42 sobre `217ffcf439e484fe07b1d933cf36f440df8cd64b`, o push do fechamento e a abertura do PR. O aceite se apoia na execução do executor e no parecer independente registrado em `AX-PHASE42-002_VEREDITO_INDEPENDENTE.md`.

- Base promovida da F41 em `main` `cc507f1028b4be0171b2b621437d035e011a942a`, PR #5.

- Abertura da F42 `37c791c386438cfab441d6d00d7be7e3cffb2c16`.

- Candidato executável `5eb19ae39e1cc667a05a966a302632bcf0c7ac40`, árvore `d10e6e9160f6b751d28d24b11d086e2081d9612f`.

- Entrega documental auditada `217ffcf439e484fe07b1d933cf36f440df8cd64b`, árvore `ef01b7e8a78e9ed0098148f2061debd2af77fb87`.

- Parecer independente PASS no escopo executado. Gate F42 e suíte 15/15 reexecutados, com validação material do pacote, proveniência e release. Matriz F42 12/12. Executor registrou 611 + 478 testes e replay F39 6/6.

- Pacote auditado `EVIDENCIAS_F42_CANDIDATA.zip` com SHA-256 `4a0a5c3c09c138cb2c318ede01c8d517d48f52ec610c2e3ba456169235337df7` e 192 entradas verificadas. O wheel original vincula-se ao SHA do candidato executável.

O fechamento altera registros, status, espelhos gerados e asserções de espelhos F36/F37. O runtime, as fixtures, os contratos, os locks e o gate F42 preservam os bytes auditados. A instalação e a reprodução do release original usam o candidato executável e seu SOURCE_DATE_EPOCH.

A promoção para `main` exige decisão própria do operador. F43 e F44 permanecem `PLANNED`. O piloto hospedado F43 depende das admissões previstas no AX-PLAN-001.
