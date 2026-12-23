---
title: Veredito peer — Fase 27 (AX-FUZZ-PROPERTY), rodada 1
tier: archive
lang: pt
source: docs/project/auditoria-fase27/AX-PHASE27-002_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase27/ax-phase27-002-veredito-peer-r1/index.html
---

# Veredito peer — Fase 27 (AX-FUZZ-PROPERTY), rodada 1

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-17, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 27 elegível a CLOSED_VERIFIED, com uma correção obrigatória nomeada para o commit de promoção. HEAD auditado: 24abd7e95567764ebd880d17c78b354cded1df7a sobre 2ce68a0 (F26 CLOSED_VERIFIED). Clone limpo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4.

## O que foi reexecutado

Suíte dedicada F27: 13 OK (API/CLI/MCP/graph/registry, precedência, contadores, claims).

PoCs próprios além da suíte: sem propriedade, sem propriedade com PRE vacuoso e FUZZ_100K vacuoso retornam NO_OUTPUT_PROPERTY com obligations_checked=0, properties_checked=0, samples_checked=0, não aceitos. POST, INV e regra de tipo de saída aceitos FUZZ_BOUNDED_5K_OK, properties_checked &gt; 0, samples_checked=5000. Amostragem insuficiente REJECTED (40 amostras); violação REJECTED com properties_checked &gt;= 1. POST malformado e INV referenciando OUT rejeitados no parser, fail-closed.

Descoberta adversarial completa: 233 OK, zero skips.

F24+F26 com -W error::ResourceWarning: 54 OK.

Descoberta principal: 366 testes, 1 failure — test_generated_docs_match_builder_output, drift só em sitemap.xml. Causa isolada e provada: meu clone inicial era shallow (profundidade 5) e o builder deriva do histórico git. Após git fetch --unshallow, o mesmo teste passa isolado (13,4 s, OK). Não é defeito do HEAD; é condição do clone do auditor, declarada aqui. O flake declarado pelo executor (test_07_anti_slop_empirical_evals_10_tasks) não reproduziu nesta corrida principal.

## Correção obrigatória na promoção

README, linha da Fase 26 na tabela de status, termina com "Phase 27 remains PLANNED", contradizendo a linha seguinte da própria tabela (F27 READY_FOR_REAUDIT). Corrigir no commit de promoção para o estado promovido e regenerar as docs; a checagem é o grep dessa frase fora de entradas históricas datadas do REMEDIATION.

## Limites declarados

Resíduos F26 seguem: forja deliberada in-process e fluxo opaco ou reexportação entre módulos, fora do critério. Propriedade trivial (POST: OUT == OUT) e INV só sobre entrada são aceitas como propriedade existente: o escopo da F27 é existência da propriedade (F-02), não sua força; registrado como fato, não como bloqueador.
