---
title: AX-PHASE42-000 — Abertura da F42 (AX-STDLIB-RELEASE)
tier: archive
lang: pt
source: docs/project/auditoria-fase42/AX-PHASE42-000_ABERTURA.md
html: documentacao/arquivo/auditoria-fase42/ax-phase42-000-abertura/index.html
---

# AX-PHASE42-000 — Abertura da F42 (AX-STDLIB-RELEASE)

## Decisão e base

Em 2026-12-27, Juan autorizou a promoção da F41 por squash após o PASS dos gates no HEAD `51c962990560993ac1246061144b5f7b6096a67f` e a abertura da F42 na base promovida. Os jobs `smoke (3.11)`, `smoke (3.12)` e `full` passaram no workflow. O PR #5 promoveu `cc507f1028b4be0171b2b621437d035e011a942a` em `main` em `2026-12-27T22:13:52Z`. A árvore promovida `7a26a37a365b1171d1f3d641e07cebfc0e53bf51` é idêntica à do HEAD do PR. A F41 permanece `CLOSED_VERIFIED` conforme `docs/project/auditoria-fase41/AX-PHASE41-003_FECHAMENTO.md`.

F42 `IN_PROGRESS`, rodada 0. Branch `f42/exec`, worktree `/home/juan/work/AXIOM-0-f42`. F43–F44 permanecem `PLANNED`.

## Recorte

Biblioteca mínima usada por um novo consumidor local, wheel e OCI local reproduzíveis, instalação a frio em Linux x86_64 com CPython 3.11/3.12, SBOM, proveniência, política de compatibilidade e restore. C11 para o perfil local. Wasm apenas para o perfil puro testado. A promoção da F41 e a abertura local da F42 são as ações autorizadas nesta decisão.

Bytes e slices com vida útil explícita, buffer de 32 bytes, fila circular e mapa fixo com oito posições ou chaves, decimais exatos em centavos de 64 bits com escala 2. O exemplo obrigatório é um lote pequeno de reconciliação. O código deve preservar IR, ABI e wire, identidade, contratos e persistência das fases fechadas. O runner, a disponibilidade do espelho e o suporte efetivo devem constar da evidência, sem extrapolar a matriz.

## Gates de entrega

| Gate | Positivo | Recusa ou contraprova |
| --- | --- | --- |
| G42-STDLIB | Consumidor usa os cinco componentes instalados, com contagem e total exatos | Fronteiras observáveis de índices, lifetime, capacidade, escala e overflow preservam estado |
| G42-PROOF | PRE, POST, recursos e alvos registrados. Recibos e VCs coincidem semanticamente entre ambientes, com replay F39 preservado | Pós-condição falsa com testemunha, PRE inválida e VC ausente ou alterada |
| G42-INSTALL | Instalação a frio fora do checkout em CPython 3.11/3.12. Execução OCI local sem rede | Artefato ausente no espelho e recurso fora do suporte declarado recusam |
| G42-REPRO | Wheel e OCI com digests reproduzidos, manifesto de proveniência e SBOM | Insumo, identidade ou digest divergente são recusados |
| G42-TARGETS | Smoke executado em C11 e Wasm puro | Efeito fora do perfil puro, sem import autorizado, não executa |
| G42-COMPAT | Candidata executada e retorno à base anterior com dados de teste íntegros | Schema ou backup incompatível preserva a origem e não repete efeito |
| G42-FUBU | Exemplo a frio com artefato, manual, espelho e lock | Ausência de checkout, ajuste manual de lock ou fallback de rede fica observável |

Limite de três rodadas corretivas. O núcleo do AX-PLAN-001 é instalação limpa, estabilidade observável da prova e compatibilidade de projeto. O prompt detalhado congela o escopo, a matriz e as contraprovas. Publicação do release, mudança de suporte e abertura da F43 são decisões próprias.

## Baseline herdada e verificação da abertura

A baseline remota é o workflow do PR #5 acima, com os três jobs concluídos no HEAD autorizado. O delta de abertura registra estado, plano, superfícies documentais e asserts de status. A igualdade da árvore executável com a base promovida e os resultados da conferência após a abertura são vinculados ao HEAD de abertura no recibo local de promoção e abertura.
