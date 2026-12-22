---
title: AX-PHASE31-001 — Entrega da Fase 31 (AX-EDIT-ALGEBRA)
tier: archive
lang: pt
source: docs/project/auditoria-fase31/AX-PHASE31-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase31/ax-phase31-001-relatorio/index.html
---

# AX-PHASE31-001 — Entrega da Fase 31 (AX-EDIT-ALGEBRA)

Base: Fases 26–30 `CLOSED_VERIFIED` (F30 em `1ed7f85ea11072268841b601761b01b628e9ef79`, promoção em `52dae88`) Estado: Fase 31 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 32 PLANNED.

## Escopo entregue

- Álgebra de edição verificada (`axiomc/edit_algebra.py`; CLI `axiom edit`; MCP `axiom_edit_*`): seis operadores tipados sobre cópias profundas do AST (entrada nunca mutada) — `replace_instr` (opcode válido + gates), `add_guard` (guarda total antes do registrador da fatia de falha), `replace_body` (só BODY/RET; IN/OUT/CAPS/BUDGET/SPEC/TEST congelados), `swap_callee` (referência `#node` ou `#h3_`, aridade/tipo de saída/ caps validados + regressão assume-guarantee), `tighten_post` (worker só se estritamente mais forte, provado no Z3; architect sempre) e `weaken_pre` (token Ed25519 de papel architect sobre o payload canônico + re-verificação do cone reverso de chamadores). Todo aceite passa por well-formedness, análise estática e gate de regressão (aceito antes ⇒ aceito depois, no alvo e no cone).

- Diff semântico (`!AXIOM-SEMANTIC-DIFF v0.1`): para toda edição aceita, `INPUT_DOMAIN_DELTA` (domínio simbólico no Z3 para Int64; witness concreto amostrado para guardas), `OUTPUT_EQUIVALENCE_ON_SHARED_OK` (via prover de equivalência existente), `CONTRACT_STRENGTH_DELTA` (implicações Z3 nos dois sentidos) e `BUDGET_DELTA`. Deltas de divisão por zero emitem `SUGGESTED_EDIT_OP: add_guard(...)` com o registrador culpado e a condição exata.

- Execução sombra (`axiomc/shadow_sim.py`; CLI `axiom simulate`; MCP `axiom_simulate`): cápsulas verificadas executam contra host simulado determinístico sintetizado das declarações do programa — handlers `@cap`/`@extern` simulados registram intenções e devolvem valores enlatados determinísticos, com handlers reais 100% desconectados. O recibo `!AXIOM-SHADOW-EFFECTS v0.1` lista a trilha ordenada de efeitos; invariantes de sessão (tetos de chamadas, ordem obrigatória, ausência de efeitos em caminho rejeitado, allowlists de política) são validadas e, limpas, emitem `shadow_clearance` assinado vinculado a `#h3_` + digest de política

- entradas do cenário, verificável por `verify_shadow_clearance`.

Fora de escopo (sem redefinição): negociação multi-agente (Fase 32), tiers/status das Fases 26/27, briefing/journal da Fase 30.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Suíte dedicada: `tests/adversarial/test_phase31_edit_algebra_suite.py` (seis operadores, autorização worker/architect e cone, diff semântico, sombra com clearance/order/ceiling/não-verificada). Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega não promove a fase.
