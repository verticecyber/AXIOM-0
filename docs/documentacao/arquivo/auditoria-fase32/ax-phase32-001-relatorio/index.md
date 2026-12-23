---
title: AX-PHASE32-001 — Entrega da Fase 32 (AX-NEGOTIATE)
tier: archive
lang: pt
source: docs/project/auditoria-fase32/AX-PHASE32-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase32/ax-phase32-001-relatorio/index.html
---

# AX-PHASE32-001 — Entrega da Fase 32 (AX-NEGOTIATE)

Base: Fases 26–31 `CLOSED_VERIFIED` (F31 em `6164fcd74b519910e2fab93360af87148f65d949`, promoção em `0fca30d`) Estado: Fase 32 `CLOSED_VERIFIED` por reauditoria peer independente R2 do HEAD `69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2` (veredito: `AX-PHASE32-002_VEREDITO_PEER_R2.md`); Fase 33 PLANNED.

## Escopo entregue (`axiomc/negotiation.py`)

Máquina de estados de negociação formal `!AXIOM-MSG v0.3` in-process — canal autenticado modelado por flag (`authenticated_channel=True`), com delegação axucan2 da Fase 24; transporte mTLS real (handshake TLS/validação de certificado) fora do escopo da Fase 32 — estendendo o ciclo de vida do `?hole` com cinco frames tipados e assinados — `MSG_PROPOSE_SPEC`, `MSG_CHALLENGE_SPEC`, `MSG_COUNTER_BUDGET`, `MSG_ESCALATE_UNCERTAIN`, `MSG_ACCEPT_POLICY` (wire types `0x30`–`0x34` em `axiomc/net_swarm.py`, codificáveis via `encode_negotiation_frame`):

- PROPOSE_SPEC: o arquiteto envia o `!AXIOM-CONTEXT v0.1` assinado do alvo (`OPEN → PROPOSED`).

- CHALLENGE_SPEC (zero-trust, anti-bluff): o worker submete `challenge_kind ∈ {WITNESS_OVERFLOW_REQUIRED, PRE_POST_CONTRADICTION, BUDGET_LOWER_BOUND_UNSAT}` com testemunha concreta (artefato `.smt2` do worker é descartado: nunca confiado, nunca persistido no registro aceito; a decisão usa sempre a obrigação derivada da spec). O arquiteto reexecuta a obrigação no seu próprio Z3 (timeout ≤ 2s): testemunha satisfazendo PRE com POST só satisfazível fora do Int64 (overflow), `PRE ∧ POST` insatisfatível (contradição), ou lower bound de `DECREASES` recomputado acima do `Steps` orçado. Refutação não confirmada ⇒ `ERR_INVALID_CHALLENGE_PROOF`, strike contra a quota do worker (sessão `BLOCKED` ao esgotar) — rejeição fail-closed de bluff.

- COUNTER_BUDGET: fill que passa 100% em PRE⇒POST (provado) mas pede envelope maior, com evidência de telemetria/DECREASES para decisão explícita do arquiteto.

- ESCALATE_UNCERTAIN: pedido estruturado `?ask` (`question_schema`, `finite_options`, `blocking_ambiguity`) suspendendo a síntese até desambiguação assinada.

- ACCEPT_POLICY: revisão assinada do arquiteto (novo PRE/POST/ orçamento) registrada no journal com a prova motivadora, ou rejeição encerrando a delegação (`CLOSED_REJECTED` terminal).

Benchmark determinístico interno (`evals/run_negotiation_evals.py`, sem claim empírica de LLM): quatro contratos defeituosos/ambíguos negociados pela API real, medindo detecção formal e economia de tokens vs baseline de retry cego. Suíte dedicada: `tests/adversarial/test_phase32_negotiation_suite.py`.

Fora de escopo (sem redefinição): tiers/status das Fases 26/27, briefing/journal das Fases 30/31, spans LSP da Fase 29.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega original foi `READY_FOR_REAUDIT`; a promoção não foi autoassinada.

## Fechamento (reauditoria peer R2)

A Fase 32 foi aprovada por reauditoria peer independente (R2) sobre o HEAD `69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2` e fechada `CLOSED_VERIFIED` nesta publicação; veredito integral arquivado em `AX-PHASE32-002_VEREDITO_PEER_R2.md` (clone completo, venv `--require-hashes`, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4). Evidência do peer sobre `69a8cb8`: suítes F32+F31+F30+F29+F26+F27+F28 113 OK; make test 426 + 293 OK, zero skips; F24+F26 54 OK sob `-W error::ResourceWarning`. O complemento obrigatório de fechamento foi aplicado na promoção: precisão de claims (sessão in-process, `authenticated_channel=True`, mTLS real fora de escopo), descarte do `.smt2` do worker (nunca confiado nem persistido no registro aceito), tipos estritos/envelope fechado com strike limpo, aderência a PRE e guarda Int64/QF_BV no lower bound de `DECREASES`, e timeout/unknown do Z3 fail-closed — tudo travado por contraprovas aditivas na suíte F32 (contagens acima das do veredito R2 vêm só dessas contraprovas).

Limites declarados do veredito R2, sem suavização: sem canal mTLS real (sessão in-process com `authenticated_channel=True` declarado); Pages não verificado; resíduos declarados (forja in-process, fluxo opaco/reexportação) fora do critério.
