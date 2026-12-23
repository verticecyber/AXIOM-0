---
title: Prompt de validação — Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST)
tier: archive
lang: pt
source: docs/project/auditoria-fase36/PROMPT_VALIDACAO_F36.md
html: documentacao/arquivo/auditoria-fase36/prompt-validacao-f36/index.html
---

# Prompt de validação — Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST)

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 36. Escopo fechado (PLAN §16): verdade única no site live (sem links 404/fetch de releases, banner compacto, busca corrigida, lexer `.ax` com paridade, AI-only gerado) e honestidade pós-F35 dos casos 08/12/27/29/30. Fases 26–35 `CLOSED_VERIFIED` herdadas sem redefinição — não reabrir.

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; use clone completo ou `--unshallow` (o builder deriva `<lastmod>` do histórico git; clone shallow pode divergir só no sitemap). Confirme `requirements.lock` idêntico ao da base `befe87a9` (zero dependências novas declaradas).

- Execute as suítes dedicadas: `.venv/bin/python -B -m unittest tests.adversarial.test_phase36_site_truth_suite tests.adversarial.test_phase35_examples_suite`. Devem cobrir: zero links `raw/master` reais e zero `data-md-component="source"`/fetch de releases nos HTMLs; faixa `.ax-status-bar` presente e &lt; 800 chars em toda página, sem o ledger de 6 KB fora de `comece/status`; todo href interno do site gerado resolvido contra o filesystem (BF36-PEER-01: zero quebrados — o resolvedor cobre barra, navegação e demais links relativos/absolutos-do-site, com exclusões declaradas de externos/mailto/âncora pura contadas); `llms.txt` gerado com os 30 casos e URLs raw; blocos `.ax` destacados com texto plano idêntico byte a byte aos 30 fontes; badges presentes; exatamente um `<h1>` por página; `search_index.json` &lt; 2,8 MB contendo `casos_de_uso`, `journal_exemplo`, `#h3_`, `DECREASES`, `PARTIAL_REJECTED`, `TRUNCATED`.

- Reexecute por conta própria, fora da suíte: rode os comandos das páginas dos casos 27 (1000 → TRUNCATED: 932/1000; 50 → ERR_CONTEXT_BUDGET_TOO_SMALL), 28 (edit add_guard + check do resultado), 30 (pkg publish/resolve) e um `axiom run` do caso 08 (rejeição tipada rc=1, sem traceback); mute em cópia o status do caso 01 no índice e um comando de fluxo do caso 27 e confirme que a suíte F35 falha.

- Execute F26–F35 isoladas, F24+F26+F33+F34+F35+F36 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (gate da F26), incluindo `llms.txt` e a ausência da pasta `overrides/` na saída commitada.

- Confira README (linha 36), REMEDIATION_STATUS (bullet + seção da Fase 36), PLAN (§16 Fase 36), GOV (nota de entrega), SITE_BLUEPRINT (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado: todos dizem Fase 36 `READY_FOR_REAUDIT`, Fases 26–35 `CLOSED_VERIFIED` herdadas e Fase 37 PLANNED.

- Estado final desta rodada: Fase 36 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 37 PLANNED. Nenhum gate local do executor promove a fase.
