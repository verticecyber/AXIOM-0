---
title: Veredito Peer R1 — Fase 25 (AX-EVAL-REAL) — REPROVADA (histórico)
tier: archive
lang: pt
source: docs/project/auditoria-fase25/AX-PHASE25-001_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase25/ax-phase25-001-veredito-peer-r1/index.html
---

# Veredito Peer R1 — Fase 25 (AX-EVAL-REAL) — REPROVADA (histórico)

Arquivado em 2026-12-14 a partir do veredito de re-auditoria peer (rodada 1) sobre `1626d454235230c5a4ced1bb242d2550b50b563a` ("Phase 25 READY_FOR_REAUDIT"), sobre `daff1aa`, 24 arquivos. Ambiente do auditor: Python 3.12.3, z3 4.13.4, cryptography 44.0.0, venv zerado com `--require-hashes` OK; sem rustc, sem tiktoken. Este veredito está superado pela rodada corretiva sobre `8103b9c`, aprovada na R2 (`AX-PHASE25-001_VEREDITO_PEER_R2.md`). Mantido como histórico.

VEREDITO FINAL (R1): REPROVADA — `REJECTED_WITH_BLOCKERS`. Não recomendada `CLOSED_VERIFIED`.

## Números brutos (R1)

- Matriz congelada + suíte F25: 49 testes OK, zero expected failures (matriz inteira verde pela primeira vez — confere).

- Suíte completa: 294 testes, 1 falha (`test_phase7` `test_07`, capture 90≠100) sob carga paralela dos PoCs do auditor; rerun isolado OK. Flake declarado pelo auditor, não bloqueio.

- `--validate-refs`: axiom/Python executados e verdes nas 4 tarefas; Rust `ok: null`, rustc unavailable em todas. Honesto.

- CLI vivo sem endpoint: rc=2, JSON unavailable, nenhuma alegação.

## Bloqueador — P0-26 REPROVADO

Endpoint inalcançável emitia alegação empírica fabricada pelas tarefas especiais não-LLM:

```
run_v2_eval_suite(backend='ollama', endpoint='http://127.0.0.1:9', model='x')
# -> mode=live_http, empirical_claim=True, live_runs=25,
#    solved_at_1_runs=0, solved_within_k_runs=4,
#    pass_at_1_pct=0.0, pass_at_2_pct=16.0
#    solved rows: E22/E23/E24/E25 solved_at=2, llm_generated=False
```

Nenhum LLM respondeu (transporte morto), mas o relatório declarava `empirical_claim=True` e `pass_at_2_pct=16.0`, vindos das 4 tarefas especiais (cegis/typed_gbnf/unsat_prune/graph) contadas em `runs_total`/`solved_within_k` no caminho live. Correção localizada exigida pelo auditor: no caminho live, só tarefas standard com transporte bem-sucedido entram em runs/pass@k (ou especiais reportadas separadas, fora do denominador); transporte 100% falho ⇒ sem chaves `pass_at_*` e `empirical_claim=False`. Teste novo exigido: endpoint inalcançável e endpoint falso que só devolve lixo, ambos sem pass@k. (Aplicado na R2 sobre `8103b9c` e aprovado.)

## Aprovados na R1 (sem reabertura na R2)

- P0-29: primer gerado byte-idêntico aos 2 arquivos, 9 perfis / 58 opcodes das tabelas, drift via monkeypatch ⇒ `RuntimeError`, `@import`/`@multitheory` presentes.

- P0-30: paper sem TBD/GA/116/116 vigentes (menções revogadas marcadas), Tabela 2 NOT EXECUTED, protocolo pré-registrado declarado; `SPEC_v0.9.md` FROZEN com sufixo byte-idêntico ao draft.

- P1-23: BPE total no JSONL (primer 252 + GBNF 271 só no braço axiom com contador injetado, `prompt_sha256` presente); sem contador, campos null, `counter_mode=unavailable`, alegação bloqueada.

- P1-27: servidor falso capturou payloads dos 3 adaptadores: seed explícito e temperatura 0 em todos, grammar nativa no llama.cpp, primer+GBNF no prompt dos demais; nenhum caminho cru.

- Held-out: baseline adulterado falha de verdade (axiom e Python); portões bloqueiam pass@k com transporte injetado / contador injetado / 3 seeds (`blocked_reasons` completos); seeds&lt;5 sem flag levanta; retry equivalente axiom/Python solved na 2ª tentativa, 2 chamadas por tarefa em cada braço executável.

- Simulado: sem pass@k em topo nem linhas, `simulated_internal`, `empirical_claim=False`, sem reduções vs baselines.

- Diff de asserções: só migrações declaradas + remoção dos 2 `@expectedFailure`; valores preservados.

## Limitações declaradas na R1

Sem rustc/tiktoken/endpoint live: braço Rust e contagem `cl100k` real não executados — declarados `unavailable`/`null` pelo código, comportamento correto e não reprovação. Held-out H01–H04 está no repo público (custódia do protocolo futuro precisa de tarefas novas não publicadas). Mesma família de modelo do executor: independência de processo e execução.
