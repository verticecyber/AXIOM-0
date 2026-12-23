---
title: AX-PHASE29-001 — Entrega da Fase 29 (AX-DIAGNOSTICS)
tier: archive
lang: pt
source: docs/project/auditoria-fase29/AX-PHASE29-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase29/ax-phase29-001-relatorio/index.html
---

# AX-PHASE29-001 — Entrega da Fase 29 (AX-DIAGNOSTICS)

Base: Fases 26–28 `CLOSED_VERIFIED` (F28 em `7338103d46ce3e9a419f85e536a15f20e19a4bd5`, promoção em `e23d095`) Estado: Fase 29 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 30 PLANNED.

## Escopo entregue (`axiomc/lsp_server.py`, sem mudar vereditos)

- Spans reais por classe: sintaxe cobre o token ofensor exato (opcode desconhecido localizado pelo nome na linha do erro); erro estático de campo cobre exatamente os caracteres do campo desconhecido na sua linha — em `PROJECT` (localizado pela instrução parseada) e em `CONSTRUCT` (token do campo presente a mais; na ausência sem campo correspondente, a instrução `CONSTRUCT` inteira) — com a linha do nó alvo só como fallback final; violação SMT de contrato cobre a cláusula `POST:` inteira (da coluna do `P` ao fim da linha); PRE insatisfatível/vacuoso cobre a cláusula `PRE:` inteira.

- Códigos estáveis fechados: `AX-LSP-SYN-001` (sintaxe/opcode desconhecido), `AX-LSP-STATIC-001` (estático, incl. campo de Record desconhecido), `AX-LSP-SMT-001` (violação de contrato/POST), `AX-LSP-SMT-002` (PRE insatisfatível/vacuoso). Diagnóstico informativo de tier (Fase 26/N-04) preservado sem código novo.

- Witness estruturado: diagnósticos SMT com `WITNESS:`/`ACTUAL:` carregam `data.witness` (dict parseado) e `data.actual_out`.

- Code actions nomeadas (conjunto fechado), aplicadas por efeito: `REPAIR_HOLE` scaffold (mantido e parseável: insere a declaração `?hole` completa após o cabeçalho, suprimida se o hole já existir); `Replace unknown opcode with '<suggestion>'` (opcode válido mais próximo em `VALID_OPCODES`, distância de edição ≤ 2, empate alfabético); `Rename unknown Record field '<x>' to '<suggestion>'` (campo válido mais próximo do tipo declarado); `Insert PINNED_TEST from witness` (insere a linha exata `TEST: [<inputs>] => <saída observada>` após a linha do `POST:`, suprimida quando essa linha já está presente).

Fixtures A–G: A (opcode `ADDX`), B (campo `taxes` em `PROJECT`, com decoy), C (POST falso com witness `{'x': 0}`/actual `0`), D (PRE vacuoso), E (`taxes` em `CONSTRUCT` com campo ausente correspondente e rename), F (só campo ausente em `CONSTRUCT`: range na instrução, sem rename) e G (campo extra em `CONSTRUCT`: token do campo, sem rename) travam ranges numéricos, códigos exatos e a aplicação de cada `WorkspaceEdit` com re-diagnóstico do texto resultante (B-06), acrescidas de regressões de span de sintaxe, CRLF do PINNED_TEST e colunas UTF-16. Suíte dedicada: `tests/adversarial/test_phase29_lsp_diagnostics_suite.py`.

Fora de escopo (sem redefinição): completion, hover enriquecido, diagnóstico informativo de tier e o formato textual dos deltas.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega não promove a fase.
