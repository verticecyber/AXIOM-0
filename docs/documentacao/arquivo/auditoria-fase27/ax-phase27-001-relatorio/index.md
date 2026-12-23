---
title: AX-PHASE27-001 — Entrega da Fase 27 (AX-FUZZ-PROPERTY)
tier: archive
lang: pt
source: docs/project/auditoria-fase27/AX-PHASE27-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase27/ax-phase27-001-relatorio/index.html
---

# AX-PHASE27-001 — Entrega da Fase 27 (AX-FUZZ-PROPERTY)

Base: Fase 26 `CLOSED_VERIFIED` em `2ce68a0a378f7cb1dd638039c96ec289a540536e` Estado: Fase 27 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 28 PLANNED.

## Escopo

A Fase 27 herda o guard mínimo F-02 nascido na Fase 26 sem redefini-lo (status `NO_OUTPUT_PROPERTY`, stage `FUZZ_NO_OUTPUT_PROPERTY`, fora de `ACCEPTED_VERDICTS`, cinco superfícies) e completa a semântica na fonte (`axiomc/smt_verifier.py`, `_run_fuzz_tier_verification`):

- Precedência do guard: a ausência de propriedade de saída (POST/INV/regra de tipo do OUT) é detectada antes do cheque de PRE vacuoso. Antes desta entrega, fuzz sem propriedade com PRE insatisfatível retornava `REJECTED` com `obligations_checked=1`; agora retorna sempre `NO_OUTPUT_PROPERTY` com `obligations_checked=0`, `properties_checked=0`, `samples_checked=0`.

- `obligations_checked` conta somente obrigações reais de propriedade (`len(post_clauses)`) em todos os ramos do tier fuzz (vacuoso, erro de execução, violação e amostragem insuficiente).

- `properties_checked` conta cláusulas efetivamente avaliadas (conjunto rastreado durante a amostragem; 0 sob `NO_OUTPUT_PROPERTY`, &gt; 0 nos casos aceitos) — semântica da Fase 26 preservada.

Aceite travado por `tests/adversarial/test_phase27_fuzz_property_suite.py` (12 testes): PoC F-02 via API, CLI `check --json` e MCP; fuzz com POST, INV e regra de tipo de saída aceito (`FUZZ_BOUNDED_5K_OK`, `properties_checked > 0`, `samples_checked >= 1000`); amostragem insuficiente `REJECTED`; violação de propriedade `REJECTED`; graph sem propriedade nunca `OPEN_PROVED`; registry recusa fuzz sem propriedade e publica com propriedade como `PUBLISHED_FUZZ_BOUNDED` (`bounded_sampling`). `FUZZ_100K` sem propriedade também é recusado com o mesmo status.

Fora de escopo (herdado, sem redefinição): tiers `SMT_PROVED` e `RUNTIME_CHECKED` (runtime sem POST segue `RUNTIME_CHECKED_ONLY`), nome/status da equivalência e a técnica de amostragem em si.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. A suíte dedicada falhou antes da correção exatamente em `test_f02_no_property_precedes_vacuous_pre` (11/12) e passou depois (12/12). Os números finais da árvore publicada (suíte dedicada, F26, `make test`, F24+F26 sob `-W error::ResourceWarning`, builder strict) são reportados no relatório de entrega da rodada.

A entrega não promove a fase.
