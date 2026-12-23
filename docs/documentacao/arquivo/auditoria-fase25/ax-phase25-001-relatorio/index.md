---
title: Relatório Técnico — Fase 25 (AX-EVAL-REAL) — `READY_FOR_REAUDIT`
tier: archive
lang: pt
source: docs/project/auditoria-fase25/AX-PHASE25-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase25/ax-phase25-001-relatorio/index.html
---

# Relatório Técnico — Fase 25 (AX-EVAL-REAL) — `READY_FOR_REAUDIT`

Baseline: `daff1aa` (Fase 24 `CLOSED_VERIFIED`). Status final: `READY_FOR_REAUDIT` — não promovido. Promoção somente após validação por outro modelo (`PROMPT_VALIDACAO_F25.md`). Design: `AX-PHASE25-000_DESIGN.md`. Ambiente: WSL/ext4, `.venv` do repo (Python 3.14), sem endpoint LLM configurado, sem `rustc`, sem wheel `tiktoken` para este Python — limitações executadas como `unavailable` fail-closed, nunca simuladas.

## 1. Mapa ID → correção → evidência executada

| ID | Correção | Evidência |
| --- | --- | --- |
| P0-26 | Modo `simulated` vira checagem interna de fixtures: sem `pass_at_1_pct`/`pass_at_2_pct`, sem reduções vs Python/Rust inventadas, `mode=simulated_internal`, `empirical_claim=False`. Vivo sem endpoint: `EvalUnavailableError` (sem cair no reparo hardcoded — provado com transporte que lança erro). `run_evals.py` renomeado para chaves de fixture rotuladas | Matriz `test_P0_26` verde; suíte F25: chaves ausentes no topo e nas linhas; transporte injetado ergue → `solved_at=None` com `transport_error`, nunca o `repaired_ax` |
| P0-29 | `generate_primer_text()` deriva 9 perfis/58 opcodes das tabelas do `lexer_parser` (ordem canônica do IR); `get_primer_text()` retorna o gerado; `spec/`+`axiomc/data/` regenerados idênticos (sha256 `91dbfccbbd88…`); `@import` documentado, sem a frase proibida. `spec/SPEC_v0.9.md` congelada (cabeçalho FROZEN + corpo byte-idêntico ao draft) | Matriz `test_P0_29` verde; suíte F25: todos os perfis/opcodes presentes, arquivos == gerador, guarda de drift levanta `RuntimeError` com opcode injetado, freeze confere por sufixo exato |
| P0-30 | AX-PAPER-001 v1.1: zero `TBD`, zero alegações "v2.0.0 GA"/métricas herdadas no corpo (resumo, §2.2 L0 v3, §4, Tabelas 1–2, §6, §8), Tabela 2 NOT EXECUTED vinculada ao AX-EVAL-PROTO-001, BibTeX formal (Dafny/F*/Lean/Unison/Macaroons/llama.cpp/Outlines/SynCode/CEGIS/Denning/tiktoken) | Suíte F25: greps de ausência + presença obrigatória |
| P1-23 | Custo total do loop cobrado por tentativa: `primer_bpe+gbnf_bpe+prompt_bpe+response_bpe+delta_bpe` + cumulativo por (tarefa,braço,seed); chars separados, nunca viram tokens | Suíte F25: JSONL com campos BPE&gt;0 no braço axiom; contador injetado rotulado; modo `unavailable` bloqueia alegação |
| P1-27 | `build_live_prompt` injeta primer+GBNF escopado em todos os adaptadores; `_call_live_llm(..., seed, temperature)` envia seed nos três backends (llama.cpp `seed`+`grammar`, Ollama `options.seed`, OpenAI `seed`); endpoint vazio levanta | Suíte F25: prompts capturados do transporte contêm primer+GBNF; `_call_live_llm` sem endpoint levanta nos 3 backends |
| Protocolo | `AX-EVAL-PROTO-001` pré-registrado + `evals/heldout_eval.py`: H01..H04 disjuntos de E01..E25, braços axiom/python/rust, ≤2 tentativas equivalentes, N≥5 seeds para alegação, baselines executados (Python subprocess real; Rust `unavailable` sem rustc), JSONL bruto por tentativa, `pass_at_*` só com transporte real+contador real+seeds≥5 | CLI `--validate-refs`: axiom/Python True nas 4 tarefas, Rust `None` (sem rustc); CLI sem endpoint: exit 2 `unavailable`; suíte F25: mecânica injetada rotulada, retry@2, gate de seeds |

## 2. Compatibilidade e migrações declaradas

- `run_v2_eval_suite` mantém assinatura; chaves do modo simulado mudam (`fixture_capture_pct`/`fixture_repair_pct` no lugar de `slop_capture_pct`/`pass_at_2_pct`; reduções removidas). Linhas do relatório: `pass_at_1/2` → `solved_at_attempt`, tokens py/rs → `*_annotation`.

- `run_eval_suite`: `axiom_pass2_pct` → `axiom_fixture_repair_pct`, `py/rust_capture_pct` → `*_fixture_annotation_pct`.

- Migrados como setup declarado (valores comportamentais intactos): `tests/test_phase7...test_07` (capture/repair/C11=100, anotações 0/20), `tests/test_phase16...test_06` (fixture 100/100, sem `pass_at_2_pct`), `examples/v2_ga/run_phase16_showcase.py`.

- `get_primer_text()` não lê mais o arquivo: retorna sempre o texto gerado (os dois arquivos versionados são a regeneração conferida por teste). Consumidores a jusante (CLI `primer`, MCP resource, swarm) recebem o texto novo automaticamente.

- `SPEC_v0.9_Semantic_Draft.md` permanece como histórico; a cópia congelada é `spec/SPEC_v0.9.md`.

## 3. Números brutos (execução desta entrega)

```
Matriz F25 (P0-26, P0-29):                                  Ran 2 tests   OK
Suíte test_phase25_eval_real_suite:                         Ran 15 tests  OK
Suíte completa (discover -s tests):                         Ran 294 tests OK
                                                            (expected failures=0)
validate-refs: axiom=True, python=True, rust=None (unavailable) nas H01..H04
heldout CLI sem endpoint: exit 2, status=unavailable (nenhuma alegação)
```

## 4. Limitações declaradas

- Nenhum run live executado: sem endpoint LLM neste ambiente. O caminho real está implementado e testado mecanicamente com transporte/contador injetados rotulados — evidência empírica continua pendente de execução externa sob o AX-EVAL-PROTO-001.

- Braço Rust indisponível sem `rustc` no ambiente (`unavailable` registrado; nenhum número inventado). Com toolchain presente, o braço compila e executa de verdade (`evals/baselines.py`).

- `tiktoken` indisponível para o Python 3.14 local (sdist sem wheel; build exige Rust): contador real = `unavailable`, campos BPE nulos e alegações bloqueadas por desenho. O código usa `cl100k_base` assim que o pacote existir no ambiente do operador.

- Tarefas held-out são aritméticas pequenas single-node (a ergonomia real fora de kernels é pior — P1-23 registrado como limitação e cobrado no custo total via primer/GBNF).

- Estimativas de tokens do modo simulado legado (`_est_tokens` em `run_evals.py`, `l2_tokens_est`) permanecem rotuladas como estimativa/anotação interna — nunca como BPE faturável.
