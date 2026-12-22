---
title: Prompt de validação — Fase 28 (AX-FIRST-CONTACT)
tier: archive
lang: pt
source: docs/project/auditoria-fase28/PROMPT_VALIDACAO_F28.md
html: documentacao/arquivo/auditoria-fase28/prompt-validacao-f28/index.html
---

# Prompt de validação — Fase 28 (AX-FIRST-CONTACT)

PROMPT SUPERADO — Fase 28 CLOSED_VERIFIED. Este prompt registrou o critério pré-encerramento; a reauditoria peer independente do HEAD 7338103d46ce3e9a419f85e536a15f20e19a4bd5 aprovou a fase (veredito em docs/project/auditoria-fase28/AX-PHASE28-002_VEREDITO_PEER_R1.md). Fase 29 permanece PLANNED.

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 28. Escopo fechado (PLAN item 12): F-04 `./axiom` executável, F-05 recibos tipados, F-07 lista fechada de 11 exemplos em SSA semântico (allowlist vazia), F-08 mapa de versões na primeira página. Fases 26/27 `CLOSED_VERIFIED` herdadas sem redefinição — não reabrir.

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; use clone completo ou `--unshallow` (o builder deriva `<lastmod>` do histórico git; clone shallow pode divergir só no sitemap).

- Execute a suíte dedicada: `.venv/bin/python -B -m unittest tests.adversarial.test_phase28_first_contact_suite`. Deve cobrir: modo `100755` de `./axiom` no índice git e primeiro comando do README numa simulação fiel de checkout limpo (cópia fresca + dependências instaladas); matriz de recibos das quatro cápsulas @core/@systems/@finance/@tensor (`value=` decodificado, `raw=` separado, `fuel=` presente, sem `steps=`, LATENCY com `wall-clock invoke`); os 11 caminhos exatos sem `%<d>` fora de literais string; mapa de versões após os badges e antes do quickstart com rótulos exatos e links relativos resolvendo.

- Reexecute por conta própria, fora da suíte: `./axiom check` e `run` nos exemplos de domínio (em especial `finance_settlement.ax`, `tensor_norm.ax`, `packet_header.ax`, `fuel_accumulator.ax`) e confira os recibos campo a campo.

- Execute F26 isolada, F24+F26 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (gate da F26; sitemap reproduzível por data de commit de fonte desde a R15).

- Confira README (linha 28 + mapa de versões), REMEDIATION_STATUS (bullet + seção da Fase 28), PLAN (item 12), GOV (nota de entrega), SITE_BLUEPRINT (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado: todos dizem Fase 28 `READY_FOR_REAUDIT`, Fases 26/27 `CLOSED_VERIFIED` herdadas e Fase 29 PLANNED.

- Estado final desta rodada: Fase 28 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 29 PLANNED. Nenhum gate local do executor promove a fase.
