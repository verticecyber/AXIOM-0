---
title: Veredito peer — Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST), re-auditoria R2
tier: archive
lang: pt
source: docs/project/auditoria-fase36/AX-PHASE36-002_VEREDITO_PEER_R2.md
html: documentacao/arquivo/auditoria-fase36/ax-phase36-002-veredito-peer-r2/index.html
---

# Veredito peer — Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST), re-auditoria R2

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-21, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 36 elegível a CLOSED_VERIFIED sobre 87422bc9f3132019be34397a1f5dee6047ceef29, sem correção obrigatória. Fase 37 PLANNED. Ambiente: clone completo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Repo não editado.

## Bloqueador R1 fechado

BF36-PEER-01 (446 links da barra quebrados, off-by-one): resolvedor próprio do peer, independente da suíte, resolveu 52.976 hrefs internos contra o filesystem (prefixo /AXIOM-0/documentacao tratado, âncoras com caminho resolvendo path + id, blocos removidos): zero quebrados. Exclusões contadas: externos 687, mailto/javascript/tel 227, âncoras puras 4.249. Barra conferida em página profunda: ../../comece/status/, ../../llms.txt resolvem.

A contraprova permanente test_every_internal_href_resolves_against_filesystem declara exclusões contadas/nomeadas, resolve prefixo absoluto e id de âncora, e reprova absoluto estrangeiro e escape da raiz do site.

## Números reexecutados

Suítes F36–F26: 165 OK make test: principal 478 OK + adversarial 345 OK, rc=0, zero skips F24+F26+F33+F34+F35+F36 sob -W error::ResourceWarning: 101 OK Builder strict: rc=0, 226 páginas-fonte / 272 arquivos, byte a byte idêntico ao commitado (só diretório vazio assets/images extra) Claims sincronizadas: README linha 36 READY_FOR_REAUDIT, F26–35 CLOSED_VERIFIED, F37 PLANNED

## Limite declarado

Deploy do GitHub Pages não verificado; árvore gerada verificada byte a byte.
