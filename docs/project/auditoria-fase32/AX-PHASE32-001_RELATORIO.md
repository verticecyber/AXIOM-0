# AX-PHASE32-001 — Entrega da Fase 32 (AX-NEGOTIATE)

**Base:** Fases 26–31 `CLOSED_VERIFIED` (F31 em `6164fcd74b519910e2fab93360af87148f65d949`, promoção em `0fca30d`)
**Estado:** Fase 32 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 33 PLANNED.

## Escopo entregue (`axiomc/negotiation.py`)

Máquina de estados de negociação formal sobre o canal autenticado
mTLS 1.3 + axucan2 (Fase 24), estendendo o ciclo de vida do `?hole`
com cinco frames tipados e assinados — `MSG_PROPOSE_SPEC`,
`MSG_CHALLENGE_SPEC`, `MSG_COUNTER_BUDGET`, `MSG_ESCALATE_UNCERTAIN`,
`MSG_ACCEPT_POLICY` (wire types `0x30`–`0x34` em `axiomc/net_swarm.py`,
codificáveis via `encode_negotiation_frame`):

- **PROPOSE_SPEC:** o arquiteto envia o `!AXIOM-CONTEXT v0.1` assinado
  do alvo (`OPEN → PROPOSED`).
- **CHALLENGE_SPEC (zero-trust, anti-bluff):** o worker submete
  `challenge_kind ∈ {WITNESS_OVERFLOW_REQUIRED,
  PRE_POST_CONTRADICTION, BUDGET_LOWER_BOUND_UNSAT}` com testemunha
  concreta ou artefato `.smt2` (registrado para auditoria, nunca
  confiado: a decisão usa sempre a obrigação derivada da spec). O
  arquiteto reexecuta a obrigação no seu próprio Z3 (timeout ≤ 2s): testemunha satisfazendo PRE com POST
  só satisfazível fora do Int64 (overflow), `PRE ∧ POST` insatisfatível
  (contradição), ou lower bound de `DECREASES` recomputado acima do
  `Steps` orçado. Refutação não confirmada ⇒
  `ERR_INVALID_CHALLENGE_PROOF`, strike contra a quota do worker
  (sessão `BLOCKED` ao esgotar) — rejeição fail-closed de bluff.
- **COUNTER_BUDGET:** fill que passa 100% em PRE⇒POST (provado) mas
  pede envelope maior, com evidência de telemetria/DECREASES para
  decisão explícita do arquiteto.
- **ESCALATE_UNCERTAIN:** pedido estruturado `?ask`
  (`question_schema`, `finite_options`, `blocking_ambiguity`)
  suspendendo a síntese até desambiguação assinada.
- **ACCEPT_POLICY:** revisão assinada do arquiteto (novo PRE/POST/
  orçamento) registrada no journal com a prova motivadora, ou
  rejeição encerrando a delegação (`CLOSED_REJECTED` terminal).

Benchmark determinístico interno (`evals/run_negotiation_evals.py`,
sem claim empírica de LLM): quatro contratos defeituosos/ambíguos
negociados pela API real, medindo detecção formal e economia de
tokens vs baseline de retry cego. Suíte dedicada:
`tests/adversarial/test_phase32_negotiation_suite.py`.

Fora de escopo (sem redefinição): tiers/status das Fases 26/27,
briefing/journal das Fases 30/31, spans LSP da Fase 29.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc
15.2.0, Z3 4.13.4. Os números finais da árvore publicada são
reportados no relatório de entrega da rodada.

A entrega não promove a fase.
