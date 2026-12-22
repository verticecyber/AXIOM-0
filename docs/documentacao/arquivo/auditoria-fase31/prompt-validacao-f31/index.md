---
title: Prompt de validação — Fase 31 (AX-EDIT-ALGEBRA)
tier: archive
lang: pt
source: docs/project/auditoria-fase31/PROMPT_VALIDACAO_F31.md
html: documentacao/arquivo/auditoria-fase31/prompt-validacao-f31/index.html
---

# Prompt de validação — Fase 31 (AX-EDIT-ALGEBRA)

PROMPT SUPERADO — Fase 31 CLOSED_VERIFIED. Este prompt registrou o critério pré-encerramento; a reauditoria peer independente do HEAD 6164fcd74b519910e2fab93360af87148f65d949 aprovou a fase (veredito em docs/project/auditoria-fase31/AX-PHASE31-002_VEREDITO_PEER_R1.md). Fase 32 permanece PLANNED.

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 31. Escopo fechado (PLAN §12 Fase 31): seis operadores cirúrgicos com diff semântico Z3 e execução sombra com clearance assinado, sobre as Fases 26–30 `CLOSED_VERIFIED` (não reabrir).

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; use clone completo ou `--unshallow` (o builder deriva `<lastmod>` do histórico git; clone shallow pode divergir só no sitemap).

- Execute a suíte dedicada: `.venv/bin/python -B -m unittest tests.adversarial.test_phase31_edit_algebra_suite`. Deve cobrir: `SUGGESTED_EDIT_OP: add_guard(...)` no delta de divisão por zero e o conserto aplicado por efeito (novo nó `PROVED`, domínio `RESTRICTED_BY_GUARD`); `replace_instr` divergente detectado no diff e opcode inválido rejeitado; `replace_body` congelando IN/OUT/CAPS/BUDGET/SPEC/TEST; `swap_callee` por nome e por hash `#h3_` com rejeição por aridade; `tighten_post` worker rejeitado quando a cláusula já é implicada e aceito quando estritamente mais forte (`STRONGER`); `weaken_pre` sem token e com token não-architect rejeitados, com token architect aceito e cone reverso re-verificado.

- Reexecute por conta própria, fora da suíte: `axiom edit --op add_guard` no PoC de divisão por zero conferindo o `!AXIOM-SEMANTIC-DIFF` e o `PROVED` resultante; `axiom simulate` no exemplo `ledger_ffi.ax` conferindo a trilha ordenada de efeitos, a ausência de `steps=`/handlers reais e um clearance que verifica (e falha adulterado); variante com ordem exigida invertida e teto de chamadas estourado devem violar sem clearance.

- Execute F26–F30 isoladas, F24+F26 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (gate da F26).

- Confira README (linha 31), REMEDIATION_STATUS (bullet + seção da Fase 31), PLAN (§12 Fase 31), GOV (nota de entrega), SITE_BLUEPRINT (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado: todos dizem Fase 31 `READY_FOR_REAUDIT`, Fases 26–30 `CLOSED_VERIFIED` herdadas e Fase 32 PLANNED.

- Estado final desta rodada: Fase 31 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 32 PLANNED. Nenhum gate local do executor promove a fase.
