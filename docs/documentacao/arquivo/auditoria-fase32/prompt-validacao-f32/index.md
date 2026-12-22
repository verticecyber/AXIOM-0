---
title: Prompt de validação — Fase 32 (AX-NEGOTIATE)
tier: archive
lang: pt
source: docs/project/auditoria-fase32/PROMPT_VALIDACAO_F32.md
html: documentacao/arquivo/auditoria-fase32/prompt-validacao-f32/index.html
---

# Prompt de validação — Fase 32 (AX-NEGOTIATE)

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 32. Escopo fechado (PLAN §12 Fase 32): máquina de estados de negociação tipada em `!AXIOM-MSG v0.3` sobre o canal autenticado, verificação zero-trust de challenges no Z3 do arquiteto e benchmark determinístico de negociação. Fases 26–31 `CLOSED_VERIFIED` herdadas sem redefinição — não reabrir.

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; use clone completo ou `--unshallow` (o builder deriva `<lastmod>` do histórico git; clone shallow pode divergir só no sitemap).

- Execute a suíte dedicada: `.venv/bin/python -B -m unittest tests.adversarial.test_phase32_negotiation_suite`. Deve cobrir: canal não autenticado recusado; proposta assinada e roundtrip wire `!AXIOM-MSG` (tipo 0x30) verificado; challenge de contradição aceito e journalizado (journal verifica); bluff repetido ⇒ `ERR_INVALID_CHALLENGE_PROOF` por strike até `BLOCKED`; overflow só com output exigido fora do Int64 para a testemunha; budget lower-bound recomputado (alegação divergente rejeitada); counter-budget só com fill provado; escalação e resposta assinada; ator errado rejeitado; rejeição do arquiteto fecha a sessão; benchmark interno com detecção 1.0 e economia vs retry cego.

- Reexecute por conta própria, fora da suíte: desafie um contrato impossível novo (outra contradição/overflow/orçamento) via API da sessão e confirme a re-verificação independente; tente um bluff (testemunha fora do PRE ou bound inventado) e confirme strike + `ERR_INVALID_CHALLENGE_PROOF`; rode `evals/run_negotiation_evals.py` e confira o resumo (sem claim empírica de LLM).

- Execute F26–F31 isoladas, F24+F26 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (gate da F26).

- Confira README (linha 32), REMEDIATION_STATUS (bullet + seção da Fase 32), PLAN (§12 Fase 32), GOV (nota de entrega), SITE_BLUEPRINT (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado: todos dizem Fase 32 `READY_FOR_REAUDIT`, Fases 26–31 `CLOSED_VERIFIED` herdadas e Fase 33 PLANNED.

- Estado final desta rodada: Fase 32 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 33 PLANNED. Nenhum gate local do executor promove a fase.
