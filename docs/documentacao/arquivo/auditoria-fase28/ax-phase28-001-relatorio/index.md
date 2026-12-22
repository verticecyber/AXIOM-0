---
title: AX-PHASE28-001 — Entrega da Fase 28 (AX-FIRST-CONTACT)
tier: archive
lang: pt
source: docs/project/auditoria-fase28/AX-PHASE28-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase28/ax-phase28-001-relatorio/index.html
---

# AX-PHASE28-001 — Entrega da Fase 28 (AX-FIRST-CONTACT)

Base: Fases 26/27 `CLOSED_VERIFIED` (F27 em `24abd7e95567764ebd880d17c78b354cded1df7a`, promoção em `ffb9357`) Estado: Fase 28 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 29 PLANNED.

## Escopo entregue

- F-04 — `./axiom` executável: o arquivo já estava em modo git `100755`; a entrega trava o critério com regressão (modo no índice + primeiro comando do README, `./axiom check examples/numeric_fuel_domains/finance_settlement.ax`, executado numa simulação fiel de checkout limpo: árvore copiada fresca com o venv à frente no PATH, equivalente ao passo `pip install -e ".[smt,dev]"` do quickstart).

- F-05 — recibos tipados: `format_typed_value` em `axiomc/telemetry.py`, encadeado pelo Merkle cache (`out_type` do nó) e espelhado no recibo Wasm (`axiomc/wasm_vm.py`, `out_type` passado por CLI/MCP). Decimal decodifica na escala declarada com o cru separado (`value=115.00, raw=11500`); Float64 decodifica dos bits IEEE-754 com os bits crus separados (`value=0.5, raw=4602678819172646912`); demais tipos mantêm `value == raw`. `steps=` vira `fuel=<executado>/<orçamento>` nos dois recibos e LATENCY passa a declarar `wall-clock invoke`. Conferido nos recibos das quatro cápsulas @core/@systems/@finance/@tensor (fuel loop, packet header, finance settlement, tensor norm).

- F-07 — SSA semântico: os 11 exemplos de domínio da lista fechada (allowlist declarada vazia) foram renomeados de registradores numéricos `%<d>` para nomes semânticos por nó (ex.: `%balance_raw`, `%invoice_amount`, `%sum_result`); nenhum token `%<d>` resta fora de literais string e os 11 arquivos parseiam/valida­m. Travado por teste com a lista duplicada.

- F-08 — mapa de versões: `## Versions at a glance` logo após os badges e antes do quickstart no README, com os rótulos exatos `Syntax: !AXIOM v0.1`, `Specification: SPEC v0.9` (link relativo para `spec/SPEC_v0.9.md`), `Package: 0.9.0-alpha` (`0.9.0a0`) e o caminho em três passos (escrever → checar → interpretar); links relativos conferidos por teste.

Fora de escopo (sem redefinição): patch estruturado (Fase 31), tiers/ status (Fases 26/27), spans LSP (Fase 29), cabeçalho v1.0 (Fase 30).

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Suíte dedicada (`tests/adversarial/test_phase28_first_contact_suite.py`): modo/execução limpa, unidade dos recibos, recibos das quatro cápsulas, lista fechada SSA e mapa de versões. Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega não promove a fase.
