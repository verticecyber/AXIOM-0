---
title: Veredito peer — Fase 37 (AX-AGENT-MODE), rodada 1
tier: archive
lang: pt
source: docs/project/auditoria-fase37/AX-PHASE37-002_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase37/ax-phase37-002-veredito-peer-r1/index.html
---

# Veredito peer — Fase 37 (AX-AGENT-MODE), rodada 1

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-22, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

REPROVADA — Fase 37 permanece READY_FOR_REAUDIT sobre 6d6278c7bfc82c748b5d1811276bb112519f916a; CLOSED_VERIFIED vedado. Ambiente: clone completo, checkout pinado, venv --require-hashes de requirements.lock, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Repo não editado (árvore restaurada após cada execução; o builder muta docs/study/*.html no lugar, ver BF37-PEER-01).

## Bloqueadores

BF37-PEER-01 — builder não-idempotente: acumulação de nas páginas de estudo. generate_study_mirrors em scripts/agent_mode.py remove o anterior, mas não remove o anterior antes de injetar outro a cada run (linha ~309). Resultado no HEAD publicado: cada uma das 13 páginas docs/study/*.html (exceto index.html) carrega 40 ocorrências de agent-mode.css no — 520 links duplicados commitados. Cada execução do builder acrescenta mais um por página (verificado: um run sobre árvore limpa deixa 13 arquivos modificados, +2 linhas cada). O relatório declara o acúmulo corrigido ("remove as injeções anteriores e escreve uma única forma canônica"), mas isso só vale para a página de entrada; a superfície de estudo ficou fora. Correção: remover injeções anteriores de CSS (e conferir nav/script/linhas em branco) em generate_study_mirrors, regenerar com exatamente um link por página, contraprova de idempotência executando o builder duas vezes sobre árvore limpa exigindo git status limpo.

BF37-PEER-02 — gate de docs geradas falha no HEAD publicado (sitemap lastmod). test_generated_docs_match_builder_output (F26) falha sobre clone limpo do HEAD pinado: generated docs drift: ['sitemap.xml']. Rebuild próprio confirma: uma única diferença, comece/visao-geral/ com 2026-12-13 commitado vs 2026-12-21 no rebuild — a data vem do último commit que tocou a fonte, e a fonte foi tocada no próprio commit da F37, depois do build do executor. Os números declarados (488/355 OK) valem para a árvore pré-commit, não para o HEAD publicado. Correção: regenerar e commitar o sitemap já sobre a base publicada (ou tornar a data independente do commit que carrega o build) e travar reexecutando a suíte sobre clone do HEAD final.

## Números reexecutados

Suíte dedicada F37: 10 OK. make test principal: 488 testes, FAILED (failures=1) — só o gate do BF37-PEER-02. Adversarial: 355 testes, FAILED (failures=1) — o mesmo gate. F24+F26+F37 sob -W error::ResourceWarning: 64 testes, FAILED (failures=1) — o mesmo gate. Builder strict rc=0; rebuild difere do commitado só no sitemap.xml acima, mas muta docs/study/*.html no lugar (BF37-PEER-01).
