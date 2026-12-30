---
title: AX-V1-001 — Relatório da candidata 1.0.0rc1
tier: archive
lang: pt
source: docs/project/auditoria-v1/AX-V1-001_RELATORIO.md
html: documentacao/arquivo/auditoria-v1/ax-v1-001-relatorio/index.html
---

# AX-V1-001 — Relatório da candidata 1.0.0rc1

Candidata local `READY_FOR_REAUDIT` (checkpoint interno V1-04). Base: F44 promovida em `main` `442fb354271941689a1f67a5997ad6cdee24c1f1` (árvore `570bade2d17d40c8c39d1243ecf7b47022a7fca4`, pai F43 `a0fc9ead8807d6db8b7ffe9af3b3d192613e70c3`). Candidato executável de versão `c5b7b95fe6eed201b07f298d1c6b6d0af3b611d1` (árvore `70a5d34b35bab9a8456bdc0e8ca1744c809880f7`); o HEAD documental é provado por delta executável vazio sobre esse candidato.

## G1 — Baseline e insumos

Identidades conferidas (ZIP F44 641/641 somas OK, recibo do gate `40ffdec8…`, predecessor `cf17205b…`, OCI base pinada presente, locks/runtime verificados sobre o mirror). Descoberta local 669 + 536, igual à CI do HEAD promovido. Contraprova G1: wheel adulterado na cópia do mirror recusa (`wheel hash outside lock: z3-solver`) antes do uso.

## G2 — Empacotamento 1.0.0rc1

Versão derivada de `pyproject.toml` em todo o gate F42 (`Dockerfile.f42` recebe o nome do wheel por build-arg; tags OCI derivadas). Wheel reproduzível em dois builds do mesmo SHA, installs frios 3.11/3.12 fora do checkout, OCI offline sem rede como UID 65534, compat F41→candidata→restore, SBOM/proveniência verificados. Evidência em `logs/gate42-v1.log` e builds.json do pacote.

## G3 — Operação e recuperação

Gate integral F44 PASS no candidato (recibo `status.json` com as 20 etapas, replay `dfd5efaa…`, suítes 3.11/3.12, regressões F38–F43/históricas e `make test`). Sessões frias novas sobre o wheel candidato: política (1 e 9 completam, 10 recusa `TOOL_NOT_AUTHORIZED` antes de reserva/efeito, via upgrade F40) e manutenção (agente B corrigiu a cápsula de contagem defeituosa derivada do wheel candidato somente por `replace_body` autorizado; regressão vermelha no defeituoso e verde no corrigido). Matriz D01–D12 reexecutada: 12/12 detectados com restauração por SHA-256.

## Pendências

Reauditoria V1-04 em checkout separado sobre este SHA (parecer incluído no pacote) e, depois, aceite de Juan da candidata. Publicação, tag e corte `1.0.0` são atos posteriores com autorização própria (V1-05).
