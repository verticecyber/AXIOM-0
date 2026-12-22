---
title: Prompt de validação — Fase 27 (AX-FUZZ-PROPERTY)
tier: archive
lang: pt
source: docs/project/auditoria-fase27/PROMPT_VALIDACAO_F27.md
html: documentacao/arquivo/auditoria-fase27/prompt-validacao-f27/index.html
---

# Prompt de validação — Fase 27 (AX-FUZZ-PROPERTY)

PROMPT SUPERADO — Fase 27 CLOSED_VERIFIED. Este prompt registrou o critério pré-encerramento; a reauditoria peer independente do HEAD 24abd7e95567764ebd880d17c78b354cded1df7a aprovou a fase (veredito em docs/project/auditoria-fase27/AX-PHASE27-002_VEREDITO_PEER_R1.md). Fase 28 permanece PLANNED.

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 27. A Fase 27 herda o guard mínimo F-02 da Fase 26 (`CLOSED_VERIFIED`, não reabrir) e completa a semântica na fonte.

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; instale `requirements.lock` com `--require-hashes` num venv novo se for reexecutar do zero.

- Execute a suíte dedicada: `.venv/bin/python -B -m unittest tests.adversarial.test_phase27_fuzz_property_suite`. Matriz obrigatória: fuzz sem propriedade ⇒ `NO_OUTPUT_PROPERTY` com `obligations_checked=0`, `properties_checked=0`, `samples_checked=0` via API, CLI `check --json` (rc≠0, `PARTIAL_REJECTED`) e MCP; o mesmo com PRE vacuoso combinações (precedência do guard); fuzz com POST, INV e regra de tipo de saída ⇒ `FUZZ_BOUNDED_5K_OK` com `properties_checked > 0` e `samples_checked >= 1000`; amostragem insuficiente e violação de propriedade ⇒ `REJECTED`; registry recusa sem propriedade e publica com propriedade como `PUBLISHED_FUZZ_BOUNDED`.

- Execute F26 isolada, F24+F26 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (o gate da F26 cobre isto; o sitemap é reproduzível por data de commit de fonte desde a R15).

- Confira README (linha 27), REMEDIATION_STATUS (bullet + seção da Fase 27), PLAN (item 11), GOV (nota de entrega), `STATUS_LINE` do builder e o HTML gerado: todos devem dizer Fase 27 `READY_FOR_REAUDIT` com o guard/semântica acima, Fase 26 `CLOSED_VERIFIED` herdada sem redefinição e Fase 28 PLANNED.

- Estado final desta rodada: Fase 27 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 28 PLANNED. Nenhum gate local do executor promove a fase.
