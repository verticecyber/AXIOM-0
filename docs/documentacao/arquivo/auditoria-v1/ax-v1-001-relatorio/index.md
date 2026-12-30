---
title: AX-V1-001 — Relatório da candidata 1.0.0rc1
tier: archive
lang: pt
source: docs/project/auditoria-v1/AX-V1-001_RELATORIO.md
html: documentacao/arquivo/auditoria-v1/ax-v1-001-relatorio/index.html
---

# AX-V1-001 — Relatório da candidata 1.0.0rc1

Candidata `READY_FOR_REAUDIT` (checkpoint V1-04). Base F44 promovida `442fb354` (árvore `570bade2…`). Candidato executável `c5b7b95f`, árvore `70a5d34b…`; HEAD documental com delta executável vazio provado.

## G1 — Baseline

ZIP F44 conferido (641 somas OK, recibo `40ffdec8…`, predecessor `cf17205b…`, base OCI pinada presente). Descoberta local 669 + 536 = CI do HEAD promovido. Contraprova: wheel adulterado recusa (`wheel hash outside lock`) antes do uso.

## G2 — Empacotamento

Versão derivada de `pyproject.toml` no gate F42 e no OCI (build-arg). Wheel reproduzível (2 builds, mesmo SHA), installs frios 3.11/3.12, OCI offline UID 65534, compat F41→candidata→ restore, SBOM/proveniência verificados.

## G3 — Operação

Gate integral F44 PASS (20 etapas, replay `dfd5efaa…`, suítes 3.11/3.12, regressões F38–F43/históricas, `make test` 653+520). Sessões frias novas sobre o wheel candidato: política (1 e 9 completam; 10 recusa `TOOL_NOT_AUTHORIZED` antes de reserva/ efeito, via upgrade F40) e manutenção (B corrigiu a cápsula de contagem defeituosa só por `replace_body` autorizado; regressão vermelha no defeituoso, verde no corrigido). Matriz D01–D12: 12/12 com restauração por SHA-256.

## Pendências

Reauditoria V1-04 em checkout separado (parecer no pacote) e aceite de Juan. Publicação/tag/corte `1.0.0` exigem autorização própria (V1-05).
