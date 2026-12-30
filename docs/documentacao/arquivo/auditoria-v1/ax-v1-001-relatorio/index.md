---
title: AX-V1-001 — Relatório da candidata 1.0.0rc1
tier: archive
lang: pt
source: docs/project/auditoria-v1/AX-V1-001_RELATORIO.md
html: documentacao/arquivo/auditoria-v1/ax-v1-001-relatorio/index.html
---

# AX-V1-001 — Relatório da candidata 1.0.0rc1

Candidata `READY_FOR_REAUDIT` (checkpoint V1-04). Base `442fb354` (F44 promovida). Candidato `c5b7b95f` (`70a5d34b…`); HEAD documental com delta executável vazio.

## G1 — Baseline

ZIP F44 conferido (641 somas OK); base OCI pinada presente; descoberta 669 + 536. Wheel adulterado recusa antes do uso.

## G2 — Empacotamento

Versão de `pyproject.toml` no gate F42/OCI. Wheel reproduzível, installs frios 3.11/3.12, OCI offline, compat F41→candidata→ restore, SBOM/proveniência verificados.

## G3 — Operação

Gate integral F44 PASS (20 etapas, replay `dfd5efaa…`, `make test` 653+520). Sessões frias novas: política (1/9 aceitos; 10 `TOOL_NOT_AUTHORIZED` antes de reserva/efeito) e manutenção (B corrigiu a cápsula defeituosa por `replace_body` autorizado). Matriz D01–D12: 12/12, restauração por SHA-256.

## Pendências

Reauditoria V1-04 em checkout separado; aceite de Juan. Publicação/tag/corte `1.0.0`: autorização própria (V1-05).
