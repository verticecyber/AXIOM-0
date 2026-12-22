---
title: Prompt de validação — Fase 29 (AX-DIAGNOSTICS)
tier: archive
lang: pt
source: docs/project/auditoria-fase29/PROMPT_VALIDACAO_F29.md
html: documentacao/arquivo/auditoria-fase29/prompt-validacao-f29/index.html
---

# Prompt de validação — Fase 29 (AX-DIAGNOSTICS)

PROMPT SUPERADO — Fase 29 CLOSED_VERIFIED. Este prompt registrou o critério pré-encerramento; a reauditoria peer independente do HEAD c9be9b4fdf2b80882329795c46de15c5adcaf06f aprovou a fase (veredito em docs/project/auditoria-fase29/AX-PHASE29-002_VEREDITO_PEER_R1.md). Fase 30 permanece PLANNED.

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 29. Escopo fechado (PLAN item 13): spans reais, códigos estáveis fechados, witness estruturado e code actions nomeadas aplicadas por efeito sobre as Fases 26–28 `CLOSED_VERIFIED` (não reabrir; nenhum veredito muda).

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; use clone completo ou `--unshallow` (o builder deriva `<lastmod>` do histórico git; clone shallow pode divergir só no sitemap).

- Execute a suíte dedicada: `.venv/bin/python -B -m unittest tests.adversarial.test_phase29_lsp_diagnostics_suite`. Deve cobrir, com ranges numéricos exatos: fixture A (opcode desconhecido ⇒ `AX-LSP-SYN-001`, range = token; ação `Replace unknown opcode with '<suggestion>'` aplicada zera os diagnósticos); fixture B (campo `taxes` ⇒ `AX-LSP-STATIC-001`, range = 5 caracteres do campo; ação de rename aplicada remove o `AX-LSP-STATIC-001`); fixture C (POST falso ⇒ `AX-LSP-SMT-001`, range = cláusula `POST:` inteira, `data.witness`/`actual_out` estruturados; ação `Insert PINNED_TEST from witness` insere a linha exata `TEST: [<inputs>] => <observado>` após o `POST:` e a ação desaparece ao re-diagnosticar); fixture D (PRE vacuoso ⇒ `AX-LSP-SMT-002`, range = cláusula `PRE:` inteira); regressão de span de sintaxe dentro da linha.

- Reexecute por conta própria, fora da suíte, sondagens LSP próprias nas quatro classes (outro opcode a distância 1–2, outro campo de Record, outro POST falso com witness multi-entrada, PRE vacuoso por igualdade) aplicando cada `WorkspaceEdit` retornado e re-diagnosticando o texto resultante.

- Execute F26/F27/F28 isoladas, F24+F26 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (gate da F26).

- Confira README (linha 29), REMEDIATION_STATUS (bullet + seção da Fase 29), PLAN (item 13), GOV (nota de entrega), SITE_BLUEPRINT (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado: todos dizem Fase 29 `READY_FOR_REAUDIT`, Fases 26–28 `CLOSED_VERIFIED` herdadas e Fase 30 PLANNED.

- Estado final desta rodada: Fase 29 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 30 PLANNED. Nenhum gate local do executor promove a fase.
