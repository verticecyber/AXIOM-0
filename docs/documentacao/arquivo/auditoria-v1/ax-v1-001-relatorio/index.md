---
title: AX-V1-001 — Relatório da candidata 1.0.0rc1
tier: archive
lang: pt
source: docs/project/auditoria-v1/AX-V1-001_RELATORIO.md
html: documentacao/arquivo/auditoria-v1/ax-v1-001-relatorio/index.html
---

# AX-V1-001 — Relatório da candidata 1.0.0rc1

Candidata em qualificação. Base `442fb354`. Wheel de `c5b7b95f`; verificação da entrega em andamento.

G1: ZIP F44 conferido; OCI base presente; descoberta 669+536. Wheel adulterado recusa antes do uso.

G2: versão de `pyproject.toml` no gate F42/OCI. Wheel reproduzível, installs frios, OCI offline, compat/restore, SBOM/proveniência verificados.

G3: gate integral F44 PASS; replay `dfd5efaa…`; `make test` 669+536 descobertos, com uma omissão interna em cada descoberta. Sessões frias: política 1/9 aceitos, 10 recusa tipada; manutenção por `replace_body` autorizado, regressão verde. Matriz D01–D12: 12/12.

Pendências: reauditoria V1-04 e aceite de Juan. Publicação: autorização própria.

## Correção após o parecer R1

O parecer do HEAD `9785140e` ficou INCONCLUSIVE. Registrou divergência de versão nas superfícies ativas e ausência de insumos para a reprodução integral na VM peer.

O índice do estudo é regenerado a partir do HTML mantido. O teste de distribuição compara a versão do wheel instalado, do módulo, do CLI e do MCP com `pyproject.toml`. O dossiê da rodada corretiva vincula os resultados ao novo HEAD. Aceite e publicação continuam sujeitos à decisão do operador.
