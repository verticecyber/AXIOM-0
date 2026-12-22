---
title: Prompt de validação — Fase 30 (AX-CONTEXT-JOURNAL)
tier: archive
lang: pt
source: docs/project/auditoria-fase30/PROMPT_VALIDACAO_F30.md
html: documentacao/arquivo/auditoria-fase30/prompt-validacao-f30/index.html
---

# Prompt de validação — Fase 30 (AX-CONTEXT-JOURNAL)

PROMPT SUPERADO — Fase 30 CLOSED_VERIFIED. Este prompt registrou o critério pré-encerramento; a reauditoria peer independente do HEAD 1ed7f85ea11072268841b601761b01b628e9ef79 aprovou a fase (veredito em docs/project/auditoria-fase30/AX-PHASE30-002_VEREDITO_PEER_R1.md). Fase 31 permanece PLANNED.

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 30. Escopo fechado (PLAN §12 Fase 30): briefing determinístico com orçamento e truncamento explícito, journal assinado fora da banda Merkle, cabeçalho unificado v1.0 com migração lossless. Fases 26–29 `CLOSED_VERIFIED` herdadas sem redefinição — não reabrir.

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; use clone completo ou `--unshallow` (o builder deriva `<lastmod>` do histórico git; clone shallow pode divergir só no sitemap).

- Execute a suíte dedicada: `.venv/bin/python -B -m unittest tests.adversarial.test_phase30_context_journal_suite`. Deve cobrir: pack determinístico com P0–P3 e sem vazamento de BODY de callee; truncamento sempre nomeado em `TRUNCATED:` sob orçamento apertado e `ERR_CONTEXT_BUDGET_TOO_SMALL` quando P0 excede; journal assinar/verificar/adulterar/revogar via trust store; ortogonalidade Merkle (mesmo `package_id` com/sem journal, sidecar presente); migração lossless em 100% do corpus `examples/**/*.ax` (hashes, bytes AX0x03 e status idênticos); CLI `context`/`migrate` e tool MCP `axiom_context_pack`.

- Reexecute por conta própria, fora da suíte: `axiom context` com orçamentos variados (inclusive 10 tokens) conferindo USED ≤ max ou erro fechado; `axiom migrate --to v1.0` num exemplo de cada perfil (@core/@systems/@finance/@tensor/@stochastic/@async/@multitheory) re-checkando o texto migrado; publique o mesmo módulo com e sem journal assinado e compare os ids.

- Execute F26–F29 isoladas, F24+F26 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (gate da F26).

- Confira README (linha 30), REMEDIATION_STATUS (bullet + seção da Fase 30), PLAN (§12 Fase 30), GOV (nota de entrega), SITE_BLUEPRINT (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado: todos dizem Fase 30 `READY_FOR_REAUDIT`, Fases 26–29 `CLOSED_VERIFIED` herdadas e Fase 31 PLANNED.

- Estado final desta rodada: Fase 30 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 31 PLANNED. Nenhum gate local do executor promove a fase.
