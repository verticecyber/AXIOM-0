---
title: Release candidate F42 — distribuição e compatibilidade
tier: normative
lang: pt
source: docs/release-candidate.md
html: documentacao/agentes/release-candidate/index.html
---

# Release candidate F42 — distribuição e compatibilidade

Candidata de trabalho `axiom0 1.0.0rc1` (a partir de `0.9.0a1` da base promovida F44). Sem tag, publicação ou push nesta entrega: artefatos locais verificáveis em `scripts/check_phase42.sh` e no pacote de evidências da rodada. Plataforma: Linux x86_64; CPython 3.11 e 3.12; C11 no caminho de aplicação do host; Wasm somente no perfil puro já existente.

## Artefatos

| Artefato | Conteúdo | Reprodutibilidade |
| --- | --- | --- |
| Wheel `axiom0-1.0.0rc1-py3-none-any.whl` | pacote `axiomc` instalável, cápsulas `data/stdlib_*.ax`, runtime e exemplo instaláveis | dois builds do mesmo commit em diretórios distintos com `SOURCE_DATE_EPOCH` do commit; SHA-256 idêntico |
| OCI `linux/amd64` (layout OCI 1.0 com metadados Docker load) | base `python:3.12-slim-bookworm` por digest + wheelhouse offline + wheel candidata; sem checkout, docs ou toolchain de build no estágio final | manifesto/config/camadas normalizados (época fixa, ordenação fixa) idênticos entre builds; executado sem rede como usuário não-root |
| Wheelhouse | rodas das dependências de runtime dos dois locks (`requirements-runtime-py311/312.lock`), por hash | obtido uma vez por download com `--require-hashes`; installs frios `--no-index` |
| SBOM SPDX 2.3 JSON | pacotes do wheelhouse com checksums reais + candidata com árvore-fonte | gerado de disco; verificado contra o wheelhouse |
| Manifesto de proveniência (`axiom.release.provenance.v1`) | commit/árvore, SHA do wheel, digest OCI (manifesto/config/camadas), dependências com hashes, plataforma e recibos | verificação recalcula todos os digests; divergência de wheel, dependência ou SBOM recusa |

Escopo exato de reprodutibilidade da OCI: layout OCI 1.0 e a vista compatível com Docker load gerados pelo normalizador de `scripts/release42.py` sobre o rootfs exportado (uma camada, dono/mtime normalizados para `SOURCE_DATE_EPOCH`, config fixa). O builder clássico do Docker não expõe buildx neste ambiente; a normalização fixa timestamps e ordenação. A conferência lê diretamente os descritores e blobs do arquivo OCI e compara a proveniência ao commit e à árvore.

## Política de compatibilidade por fronteira

| Fronteira | Versão | Leitura da versão anterior | Recusa de incompatível | Evidência |
| --- | --- | --- | --- | --- |
| IR `!AXIOM v0.1` | `v0.1` | inalterada na F42 | parser/LL rejeita sintaxe fora da versão | suítes existentes |
| ABI local do host (F41) | `axiom.host.request/reply/receipt.v1` | preservada; candidata abre estado da base anterior | schema desconhecido → `BAD_REQUEST`; identidade divergente → `WORKSPACE_MISMATCH` | fluxo de compat F41→F42 do gate |
| Wire do peer (F41) | `axiom.host.peer.request/reply.v1` | preservada | vínculo de frame divergente → `PEER_PROTOCOL_ERROR`/`UNCERTAIN` | suíte F41 |
| Contratos do workspace (F40) | lock/snapshot/current/history inalterados | mesma leitura F40 | `IDENTITY_MISMATCH` tipado | `check_phase40.sh` |
| Schema do ledger do host | `user_version=1` | aberto sem migração pela candidata | v0 exige `migrate`; identidade divergente recusa sem mutar | migração F41 + compat |
| Schema do banco do peer | v2 (migração v1→v2) | lido/migrado transacionalmente | layout incompatível recusa controlada rc 2 antes da prontidão | controles R5/R6 |
| Distribuição (novo na F42) | wheel/OCI/SBOM/proveniência `1.0.0rc1` | anterior empacotada localmente da base promovida para restore | hash divergente/ausente recusa antes de confiar no artefato | G42-REPRO/COMPAT |

Elegibilidade de suporte por fronteira depende da execução da linha da matriz nos dois ambientes (3.11/3.12): instalação fria fora do checkout, CLI e exemplo instalados, prova local e recibos conferidos por origem de import e `pip check`. Restore: backup verificado por SHA-256 com os escritores encerrados; hash errado recusa antes de copiar qualquer arquivo, preservando o original. Sem efeito duplicado ao reabrir o estado restaurado (leituras de ledger/peer por conexões novas).

O gate exige um HEAD commitado e limpo. As duas compilações do wheel leem arquivos distintos extraídos por git archive. F42_WHEELHOUSE reutiliza um espelho local com hashes dos locks verificados. Os dois builds de imagem usam contextos distintos, rede desligada e cache desativado. Os SBOMs SPDX são vinculados às rodas efetivamente selecionadas pelo pip em cada versão de Python. A instalação fria usa os fixtures distribuídos, faz publish/lock/build offline da biblioteca no workspace e compara os seis recibos de obrigações entre ambientes.
