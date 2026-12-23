---
title: Veredito peer — Fase 37 (AX-AGENT-MODE), re-auditoria R2
tier: archive
lang: pt
source: docs/project/auditoria-fase37/AX-PHASE37-003_VEREDITO_PEER_R2.md
html: documentacao/arquivo/auditoria-fase37/ax-phase37-003-veredito-peer-r2/index.html
---

# Veredito peer — Fase 37 (AX-AGENT-MODE), re-auditoria R2

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-22, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 37 elegível a CLOSED_VERIFIED sobre 59123bd4b9cef034b3802cd131a22e59484b53bf, com uma correção obrigatória na promoção. Ambiente: clone completo novo, checkout pinado 59123bd4, venv --require-hashes de requirements.lock, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Repo não editado (git status limpo ao fim; mutações só em cópia separada).

## Bloqueadores da R1, fechados e reexecutados

BF37-PEER-01 — builder não-idempotente: fechado. Cada página docs/study/*.html (exceto index.html) carrega exatamente 1 agent-mode.css, 1 agent-mode.js e 1 rel="alternate" no HEAD publicado. Builder próprio executado 2× sobre a árvore commitada: rc=0 nas duas, git status --porcelain vazio após cada run (572 arquivos gerados, byte a byte idênticos ao commitado). Gate vivo em cópia: injetar um segundo link CSS faz test_study_pages_carry_exactly_one_agent_injection falhar.

BF37-PEER-02 — gate F26 / sitemap: fechado. test_generated_docs_match_builder_output verde neste HEAD (dentro das suítes e do make test completos abaixo); rebuild próprio não produz drift algum, sitemap incluído.

## Correção obrigatória na promoção

AGENTS.md com status stale: a linha 3 ainda diz "Phase 37 PLANNED", contra README, llms.txt (3 cópias), índice e relatório, que dizem READY_FOR_REAUDIT — e o bundle normativo embute a claim velha. É justamente a superfície que um agente lê primeiro, numa fase de modo de leitura para agentes. Atualizar para o status promovido, regenerar docs/bundle byte a byte e adicionar AGENTS.md à lista de superfícies de test_phase37_status_is_synchronized_across_live_surfaces (hoje ela não o cobre, por isso o drift passou). Promoção só fecha com isso contraprovado.

## Aprovado e reexecutado

Suítes F37+F36+F35+F34+F33+F32+F31+F30+F29+F26+F27+F28: 177 OK. make test principal: 490 OK; adversarial: 357 OK; rc=0, zero skips. F24+F26+F37 sob -W error::ResourceWarning: 66 OK, 0 warnings. Builder strict rc=0: 230 páginas-fonte, 572 arquivos; idempotente (2 runs, árvore limpa).

Índice docs/agent-index.json: 275 documentos (42 normative, 18 reference, 37 example, 178 archive), ids sem duplicata, sha256_md/bytes_md conferindo nos 275 espelhos, HTML correspondente existe, espelhos sem chrome (&lt;div/&lt;script ausentes). Cópia em docs/documentacao/ com 274, consistente. Bundle llms-normative.txt 296.918 bytes idêntico nas duas cópias; 67 DOCs todos tier normative/reference/example no índice (nenhum archive), 30 exemplos do manifesto presentes. llms.txt 11.466 bytes idêntico na raiz, docs/ e docs/documentacao/, status F37 READY_FOR_REAUDIT. Nenhum código de produção em axiomc/ no diff da correção; veredito R1 arquivado no repo.

## Limites

Pages deploy não verificado; clipboard real do SO e navegadores/tecnologias assistivas fora do alcance, como declarado.
