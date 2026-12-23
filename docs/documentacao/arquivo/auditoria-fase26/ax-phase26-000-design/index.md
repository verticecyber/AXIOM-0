---
title: Design — Fase 26 (AX-TIER-FIDELITY)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-000_DESIGN.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-000-design/index.html
---

# Design — Fase 26 (AX-TIER-FIDELITY)

Baseline: `9b09cc2` (3ª emenda do roadmap aprovada pelo dono em 2026-12-15; abertura autorizada). Status máximo do executor: `READY_FOR_REAUDIT` — promoção só por re-auditoria externa.

## Divergência prompt × PLAN (registrada, PLAN vence)

O prompt de abertura ainda cita a "barreira E" e a não-promovibilidade enquanto F-02 estiver aberto. A 2ª/3ª emendas substituíram essa barreira pelo guard mínimo na própria Fase 26 (sem janela insegura). Vale o PLAN emendado: o guard entra na 26; promoção continua barrada pela regra geral (executor nunca fecha a própria fase) até a re-auditoria externa — não por uma janela de insegurança.

## Condições de abertura (conferidas)

- Emendas `946eee5`/`ccced89`/`9b09cc2` aprovadas pelo dono, incluindo listagem PLANNED no README/REMEDIATION e a regra do guard como escrita na 3ª emenda.

- Abertura em 15 dez autorizada pelo dono após validação peer da 3ª emenda sobre `9b09cc2`.

- Correção obrigatória 1 (README listar 27–29): já cumprida desde a 1ª emenda (linhas 103–106 conferidas no HEAD); nada órfão.

- Limpezas das ressalvas anteriores (stale "Fora de escopo", frase curinga LSP, PoC do guard nomeado): verificadas limpas na 3ª emenda; não reintroduzir.

## Escopo (PLAN §10 item 10 como emendado, A–G + B-01–B-06 + V2-01–V2-03)

- Varredura `PROVED` recursiva em `axiomc/**` + backend C, com teste automatizado e allowlist por ocorrência/contexto justificada; cada status com `PROVED` SMT-gated ou renomeado (`SYNTHESIZED_STATIC_ONLY`, `ALL_GATES_PASSED`).

- Guard mínimo F-02 (`NO_OUTPUT_PROPERTY`) na fonte do fuzz do verificador: recusa antes de aceitar/publicar nas cinco superfícies; Fase 27 herda sem redefinir.

- Definições fechadas na 26: `properties_checked` (avaliadas de fato) separado de `properties_instrumented` (compiladas); `assurance_kind` ∈ {formal, bounded_sampling, runtime_check} por cápsula; contadores por garantia/cápsula, nunca somados entre unidades distintas.

- Agregados homogêneo/misto + regra de lote: `PROVED` só todo formal; `VERIFIED_FUZZ_BOUNDED` homogêneo fuzz; `VERIFIED_RUNTIME_CHECKED` só com run observado (`properties_checked > 0`), senão `RUNTIME_GUARDED`; `VERIFIED_MIXED_TIERS` só com &gt;1 garantia distinta; `PARTIAL_REJECTED`/`INCONCLUSIVE_PARTIAL` com precedência sobre sucesso; graph_commit com `assurances_present` + regra explícita.

- Superfícies: MCP check/run/build/graph (status por cápsula, `verification_status` separado de `BUILT`, `proofs[]` só com obrigação SMT codificada — asserts presentes, reexecutável, hash conferido — resto em `verification_artifacts proved=false`), equivalência (`EQUIV_FUZZ_BOUNDED`), registry (`publish_status` aditivo + legado `status=PUBLISHED` depreciado, consumidor legado/novo), LSP (diagnóstico informativo de tier), CLI (agregado honesto), synth/swarm/net_swarm/lens (varredura), TLS ResourceWarning como subentrega separada não-mascarável.

- Docs gerada: regenerar `docs/documentacao/` nesta entrega (dono/momento declarados na emenda), antes de qualquer promoção.

## Fora de escopo

Semântica completa do F-02 além do guard (Fase 27), recibos/ quickstart/exemplos (Fase 28), spans LSP detalhados (Fase 29), remoção do campo legado `status`, qualquer `CLOSED_VERIFIED`.

## Ambiente

Z3 presente (matriz SMT); gcc presente (build tools testados); Node presente ou skip explícito só do teste JS do playground com ID registrado; contagem de skips sempre reportada numericamente.
