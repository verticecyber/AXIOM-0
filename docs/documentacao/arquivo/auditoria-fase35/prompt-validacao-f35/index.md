---
title: Prompt de validação — Fase 35 (AX-DOC-EXAMPLES)
tier: archive
lang: pt
source: docs/project/auditoria-fase35/PROMPT_VALIDACAO_F35.md
html: documentacao/arquivo/auditoria-fase35/prompt-validacao-f35/index.html
---

# Prompt de validação — Fase 35 (AX-DOC-EXAMPLES)

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 35. Escopo fechado (PLAN §15): documentação completa atualizada no site com trinta casos de uso reais executáveis, um por ponto da linguagem, travados por manifesto e anti-drift. Fases 26–34 `CLOSED_VERIFIED` herdadas sem redefinição — não reabrir.

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; use clone completo ou `--unshallow` (o builder deriva `<lastmod>` do histórico git; clone shallow pode divergir só no sitemap).

- Execute a suíte dedicada: `.venv/bin/python -B -m unittest tests.adversarial.test_phase35_examples_suite`. Deve cobrir: manifesto com 30 casos únicos em 6 grupos; cada `.ax` parseia e verifica no pipeline SMT real com o status declarado (28 PROVED; 08 REJECTED por `SMT_ARITH_OVERFLOW_CHECK` com testemunha; 29 REJECTED como módulo só-?hole); cada fonte aparece literalmente nas páginas de `docs/project/04_Exemplos_e_Casos_de_Uso/` junto do comando `axiom check` correspondente; claims sincronizadas.

- Reexecute por conta própria, fora da suíte: rode `axiom check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax --json` e confira a testemunha de overflow no delta; execute um caso provado (`axiom run .../01_soma_limitada.ax --ints 40,2`) e confira o recibo; altere uma PRE de um caso copiado para temporário e confirme que o status declarado deixa de valer.

- Execute F26–F34 isoladas, F24+F26+F33+F34 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (gate da F26), incluindo a seção “Exemplos práticos” na navegação.

- Confira README (linha 35), REMEDIATION_STATUS (bullet + seção da Fase 35), PLAN (§15 Fase 35), GOV (nota de entrega), SITE_BLUEPRINT (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado: todos dizem Fase 35 `READY_FOR_REAUDIT`, Fases 26–34 `CLOSED_VERIFIED` herdadas e Fase 36 PLANNED.

- Estado final desta rodada: Fase 35 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 36 PLANNED. Nenhum gate local do executor promove a fase.
