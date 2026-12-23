---
title: Veredito Peer R2 — Fase 25 (AX-EVAL-REAL) — APROVADA
tier: archive
lang: pt
source: docs/project/auditoria-fase25/AX-PHASE25-001_VEREDITO_PEER_R2.md
html: documentacao/arquivo/auditoria-fase25/ax-phase25-001-veredito-peer-r2/index.html
---

# Veredito Peer R2 — Fase 25 (AX-EVAL-REAL) — APROVADA

Arquivado em 2026-12-14 a partir do veredito de re-auditoria peer (rodada 2), sobre `8103b9ca072bb882163e3ae021a1925c36b04b71` ("Phase 25 round 2 READY_FOR_REAUDIT"), sobre `1626d45` (R1 `REJECTED_WITH_BLOCKERS`, um bloqueador P0-26). Diff R1→R2 conferido pelo auditor: exatamente 3 arquivos (`evals/run_live_llm_evals.py`, suíte F25, `docs/project/auditoria-fase25/PROMPT_VALIDACAO_F25.md`). Executor: Muse Ember. Auditor peer independente, confiança zero. Ambiente: Python 3.12.3, z3 4.13.4, cryptography 44.0.0, venv zerado com `--require-hashes` OK; sem rustc/tiktoken/endpoint LLM real. Ressalva de linhagem: mesma família de modelo executor/auditor — independência de processo e execução; confirmação cross-family completa desejável como nota posterior, não bloqueio.

VEREDITO FINAL: APROVADA — recomendada `CLOSED_VERIFIED`, encerrando o ciclo de remediação Fases 17–25.

## Números brutos (reexecutados, confiança zero)

- Matriz congelada + suíte F25: 52 testes OK em 31,9s, zero expected failures.

- Suíte completa do zero: 297 testes OK em 378,7s, zero expected failures — confere com o declarado pelo executor. A matriz congelada está inteira verde.

## Bloqueador P0-26 (R1) — FECHADO, com variantes próprias

Servidor HTTP falso local próprio (ollama), além do endpoint morto:

| Cenário | live_runs | solved | pass_at_* | empirical_claim |
| --- | --- | --- | --- | --- |
| Endpoint morto `127.0.0.1:9` | 0 (21 tentadas, 21 transport_error) | 0 | ausentes | False |
| Fake só-lixo (42 requests, 2 tentativas) | 21 | 0 | ausentes | False |
| HTTP 500 | 0 (21 transport_error) | 0 | ausentes | False |
| JSON inválido | 0 (21 transport_error) | 0 | ausentes | False |
| Controle positivo (reparos) | 21 | 21 | 100.0 / 100.0 | True |
| Parcial (5 de 21 reparos) | 21 | 5 | 23.8 / 23.8 | True |

Em todos: `internal_special_tasks=4`, `internal_special_solved=4` reportados à parte, nunca no denominador. Denominador live = 21 standard, sempre. `blocked_reasons` presente e correto nos casos bloqueados. Timeout: o cliente usa `timeout=60` e qualquer exceção de transporte vira `transport_error` (mesmo caminho provado por 500/JSON inválido/conexão recusada); servidor lento de 3s responde lixo e cai no caso só-lixo — o timeout puro (21×60s) não foi esperado (limitação declarada).

## Veredito por ID

- P0-26 APROVADO (rodada 2): nenhum caminho executado emite pass@k sem LLM resolvendo tarefa standard via HTTP real; especiais fora do denominador.

- P0-29, P0-30, P1-23, P1-27: aprovados na R1, sem reabertura; regressão completa verde cobre os caminhos.

## Pendências externas honestas (não bloqueantes)

Runs live sob o AX-EVAL-PROTO-001 com endpoint LLM real, braço Rust com `rustc` e contagem `cl100k` com tiktoken continuam pendência de execução externa, declarados como `unavailable`/`null` pelo código — que se recusa a fingir, que é o critério da fase. O held-out publicado no repo exige tarefas novas não publicadas para runs live futuros valerem como held-out em sentido estrito.

## Promoção

Fase 25 promovida a `CLOSED_VERIFIED` com base neste veredito (2026-12-14, sobre `8103b9c`), encerrando o ciclo de remediação Fases 17–25 e declarando as pendências de execução externa acima. A rodada 1 (`REJECTED_WITH_BLOCKERS`, um bloqueador P0-26) está arquivada em `AX-PHASE25-001_VEREDITO_PEER_R1.md` como histórico.
