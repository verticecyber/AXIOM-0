---
title: AX-PHASE26-017 — Parecer independente de encerramento da Fase 26
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-017-veredito-independente-r15/index.html
---

# AX-PHASE26-017 — Parecer independente de encerramento da Fase 26

Veredito: APROVADA — Fase 26 CLOSED_VERIFIED.

Alvo examinado: repositório verticecyber/AXIOM-0, origin/main, HEAD 72d9a2960f06ae21e040cca13798c457bb50283f (R15, publicado). Executor da R15: Muse. Validador desta confirmação: Codex, em worktree destacado e limpo, independente do checkout do executor. Esta validação examinou a correção do gate documental e reexecutou os gates de encerramento no HEAD publicado.

## Ambiente e integridade do checkout

- Python 3.14.4; Node v22.20.0 (PATH explícito do nvm); gcc 15.2.0; Z3 4.13.4.

- Ambiente virtual recém-criado; requirements.lock instalado com pip install --require-hashes -r requirements.lock.

- Worktree destacado criado de origin/main; HEAD completo acima; árvore limpa antes da execução.

- origin/main apontava ao mesmo SHA examinado.

## Execuções e resultados brutos

| Comando / execução | Resultado observado |
| --- | --- |
| test_builder_sitemap_lastmod_is_reproducible + test_generated_docs_match_builder_output | 2 testes, 5.612 s, OK |
| F26 isolada: unittest discover em test_phase26_tier_fidelity_suite.py | 40 testes, 18.424 s, OK |
| make test PYTHON=.venv/bin/python | suíte principal 353 testes, 337.239 s, OK; suíte adversarial 220 testes, 176.450 s, OK; zero falhas e zero skips |
| F24+F26 com -W error::ResourceWarning | 54 testes, 24.506 s, OK; zero warnings |
| Builder strict com SOURCE_DATE_EPOCH=0 | 188 páginas-fonte, 233 arquivos, 29.00 MiB; sitemap idêntico ao commitado |
| Builder strict com SOURCE_DATE_EPOCH=1893456000 | 188 páginas-fonte, 233 arquivos, 29.00 MiB; sitemap idêntico ao commitado |

O SHA-256 observado para o sitemap commitado e para ambos os builds foi 895510de6317db26b56405ce206ed0b3ae2770686bb208abecd6efcc87c2e2aa. As 188 datas lastmod foram estáveis nos dois epochs; distribuição: 103 em 2026-12-13, 44 em 2026-12-14, 24 em 2026-12-15, 9 em 2026-12-16 e 8 em 2026-12-17. A comparação byte a byte do gate passou, sem exclusões ou normalização na comparação.

## Revisão do R15 e das claims

A correção no builder fixa SOURCE_DATE_EPOCH ao timestamp do HEAD somente quando a variável não está definida e normaliza cada elemento pela data do último commit da fonte da página; páginas geradas usam a data do HEAD. As duas provas com epochs explícitos reproduziram o arquivo commitado, e test_generated_docs_match_builder_output aprovou a árvore gerada completa (233 arquivos), não apenas o sitemap.

A leitura cruzada de README, REMEDIATION, PLAN, GOV, STATUS_LINE, prompt e site confirmou que os documentos de entrega descreviam R15 como READY_FOR_REAUDIT, o estado correto no commit executor. A revisão encontrou um texto de status mais antigo no cabeçalho e no registro de validação do SITE_BLUEPRINT.md (rodada 3). Esses dois trechos foram corrigidos na publicação do encerramento; o prompt foi marcado como superado, preservando seu histórico. O gate de claims agora cobre também SITE e PROMPT. A publicação documental de encerramento inclui a árvore gerada reconstruída a partir dessas fontes.

## Decisão de governança

A R15 corrigiu BF26-R14-VAL-01 sem enfraquecer a igualdade byte a byte. A suíte completa, a F26 isolada, F24+F26 sob warnings fatais e os dois builds com epochs distintos passaram no HEAD exato 72d9a296. A reauditoria independente aprova o encerramento: Fase 26 CLOSED_VERIFIED; Fase 27 permanece PLANNED.

Não houve alteração de código de produção nesta validação. A evidência cobre o repositório e os gates executados; não inclui verificação de um deploy posterior do GitHub Pages nem execução contra endpoint live de AX-EVAL-PROTO-001.
