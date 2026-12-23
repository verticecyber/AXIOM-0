---
title: Design — Fase 25 (AX-EVAL-REAL)
tier: archive
lang: pt
source: docs/project/auditoria-fase25/AX-PHASE25-000_DESIGN.md
html: documentacao/arquivo/auditoria-fase25/ax-phase25-000-design/index.html
---

# Design — Fase 25 (AX-EVAL-REAL)

Baseline: `daff1aa` (Fase 24 `CLOSED_VERIFIED`). IDs: P0-26, P0-29, P0-30, P1-23, P1-27. Ambiente desta entrega: sem endpoint LLM (nenhuma env), sem `rustc`, sem wheel `tiktoken` para o Python 3.14 local — tudo isso é declarado, nunca simulado-como-real.

## Decisões

- Simulado honesto (P0-26). `run_v2_eval_suite(backend="simulated")` vira checagem interna de fixtures: relatório com `mode="simulated_internal"`, `empirical_claim=False`, sem `pass_at_1_pct`/`pass_at_2_pct` e sem reduções vs Python/Rust (baselines inventados). Sobrevivem, renomeados e rotulados como fixture: captura de defeitos injetados à mão e reparo-fixture. Caso legado `run_evals.py`: chaves renomeadas para `axiom_fixture_repair_pct` e anotações de fixture; testes das Fases 7/16 e showcase migram como setup declarado (comportamento do compilador intacto; só a alegação empírica sai).

- Vivo fail-closed (P0-26/P1-27). Backend != simulated exige endpoint — sem endpoint, erro explícito, sem cair no reparo hardcoded. Os três adaptadores (llamacpp/ollama/openai) recebem primer + GBNF escopado + `seed`; nenhum caminho ignora o protocolo.

- Primer auto-gerado (P0-29). `generate_primer_text()` em `axiomc/resources.py` deriva perfis/opcodes das tabelas do `lexer_parser` (9 perfis, 58 opcodes em 5 grupos) na ordem canônica do IR; `get_primer_text()` retorna o texto gerado (nunca o arquivo possivelmente velho). `spec/AXIOM_PRIMER.txt` e `axiomc/data/AXIOM_PRIMER.txt` são regenerados iguais ao gerador. Sem a frase proibida: `@import` documentado.

- Freeze (P0-29). `spec/SPEC_v0.9.md` = cópia congelada da Semantic Draft com cabeçalho FROZEN (versão/data/baseline; mudança exige nova fase). O freeze note v0.1 aponta para ela.

- Held-out + baselines executados (P0-26/P1-23). `evals/heldout_eval.py`: 4 tarefas novas (H01..H04, disjuntas de E01..E25), braços axiom/python/rust com esforço e retries equivalentes (2 tentativas), N&gt;=5 seeds exigidos para alegação, baselines Python executados via subprocess e Rust via `rustc` quando presente (ausente = `unavailable`, nunca número inventado). Custo BPE total do loop (primer+GBNF+prompt+respostas+deltas) via `evals/bpe_counter.py` (tiktoken `cl100k_base` quando disponível; indisponível = campo nulo + bloqueio de alegação). Logs JSONL brutos por tentativa. `pass_at_*_pct` só sai quando transporte real + contador real + seeds&gt;=5; senão contagens brutas com `blocked_reasons`.

- Protocolo pré-registrado + paper (P0-30). `AX-EVAL-PROTO-001` publicado antes de qualquer run; paper com Tabela 2 marcada NOT EXECUTED (sem TBD), referências formais (BibTeX), limitações (ergonomia P1-23, fora de escopo 0.9.x) e remoção das alegações GA herdadas ainda presentes no corpo.

- Testes offline honestos. Transporte/contador injetados são rotulados `injected` no relatório/log — provam mecânica, nunca evidência empírica.

## Migrações declaradas

- `tests/test_phase7_dx_evals_suite.py`, `tests/test_phase16_v2_ga_suite.py`, `examples/v2_ga/run_phase16_showcase.py`: chaves de relatório renomeadas (asserções de comportamento do compilador preservadas).

- Matriz congelada: só remoção dos 2 `@expectedFailure` da F25.
