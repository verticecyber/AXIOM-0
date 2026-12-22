---
title: Prompt de validação — Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST)
tier: archive
lang: pt
source: docs/project/auditoria-fase36/PROMPT_VALIDACAO_F36.md
html: documentacao/arquivo/auditoria-fase36/prompt-validacao-f36/index.html
---

# Prompt de validação — Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST)

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 36. Escopo fechado (PLAN §16): verdade única no site live (sem links 404/fetch de releases, banner compacto, busca corrigida, lexer .ax com paridade, AI-only gerado) e honestidade pós-F35 dos casos 08/12/27/29/30. Fases 26–35 CLOSED_VERIFIED herdadas sem redefinição — não reabrir.

- Confirme HEAD publicado igual a origin/main, árvore limpa; use clone completo ou --unshallow (o builder deriva  do histórico git; clone shallow pode divergir só no sitemap). Confirme requirements.lock idêntico ao da base befe87a9 (zero dependências novas declaradas).

- Execute as suítes dedicadas: .venv/bin/python -B -m unittest tests.adversarial.test_phase36_site_truth_suite tests.adversarial.test_phase35_examples_suite. Devem cobrir: zero links raw/master reais e zero data-md-component="source"/fetch de releases nos HTMLs; faixa .ax-status-bar presente e  por página; search_index.json
