---
title: AX-PHASE26-016 — Correção do gate de docs (rodada 15)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-016_RODADA15_RELATORIO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-016-rodada15-relatorio/index.html
---

# AX-PHASE26-016 — Correção do gate de docs (rodada 15)

Base publicada: R14 em `6b8d6d33ac65c6ee360908b0e4f3cd55bc7ad01b` Ressalva atendida: BF26-R14-VAL-01 Estado: Fase 26 READY_FOR_REAUDIT; CLOSED_VERIFIED vedado até reauditoria independente; Fase 27 PLANNED.

## Bloqueador reproduzido

A validação independente da R14 (2026-12-17) aprovou a correção do `match_case.guard`, mas registrou que o gate `test_generated_docs_match_builder_output` só era verde no dia da geração: no dia seguinte, F26 (39 testes), `make test` (352 + 219) e F24+F26 (53) falhavam em um único teste — `sitemap.xml` — e somente nas linhas `<lastmod>`. A causa é do MkDocs 1.6.1: `Page.update_date` é a data do build (`get_build_date()`), salvo quando `SOURCE_DATE_EPOCH` está definido; o builder não fixava a variável nem normalizava o sitemap, então cada rebuild carimbava todas as páginas com a data do dia.

## Correção (builder, sem enfraquecer o gate)

`scripts/build_documentacao.py` agora:

- Fixa `SOURCE_DATE_EPOCH` no timestamp do commit HEAD para o subprocesso MkDocs quando a variável não está definida no ambiente (convenção de reproducible builds do próprio MkDocs).

- Normaliza cada `<lastmod>` do `sitemap.xml` gerado para a data do último commit git que tocou o arquivo-fonte da página (`git log -1 --format=%cs HEAD -- <src>`), com a data do HEAD para as páginas geradas sem fonte própria (home e índice do arquivo).

A comparação byte a byte do gate permanece integral: nenhum arquivo é excluído nem normalizado no teste; a árvore commitada é que passa a ser reproduzível em qualquer dia. A normalização é travada por `test_builder_sitemap_lastmod_is_reproducible`.

Prova de independência da data de build: dois builds completos com `SOURCE_DATE_EPOCH=0` e `SOURCE_DATE_EPOCH=1893456000` produziram `sitemap.xml` byte-idênticos (sha256 `783409b30117752f5433cd1b8f6216af2f2907c33c9497091d44a867a5d3f4be` sobre a árvore pré-publicação), com datas por fonte distribuídas (2026-12-13: 103, 2026-12-14: 44, 2026-12-15: 24, 2026-12-16: 16) em vez da data única do build. Nenhum código de produção foi alterado.

## Claims

README, REMEDIATION_STATUS, PLAN, GOV, `STATUS_LINE` do builder e este relatório descrevem a R14 publicada em `6b8d6d3` e validada com a ressalva BF26-R14-VAL-01, e esta correção do gate como o estado contido na publicação; o teste `test_phase26_status_claims_describe_published_state` foi atualizado para a rodada 15.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Os números finais da árvore publicada (F26 isolada, `make test` com Node e builder strict) são reportados no relatório de entrega da rodada; o gate de igualdade volta a ser executável em qualquer data porque o `sitemap.xml` commitado passa a ser função das datas de commit das fontes, não do dia do build.

A correção não promove a fase.
