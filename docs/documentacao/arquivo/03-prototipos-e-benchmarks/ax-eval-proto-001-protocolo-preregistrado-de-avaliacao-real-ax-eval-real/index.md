---
title: AX-EVAL-PROTO-001 — Protocolo Pré-Registrado de Avaliação Real (Fase 25 `AX-EVAL-REAL`)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-EVAL-PROTO-001_Protocolo_PreRegistrado_de_Avaliacao_Real_(AX-EVAL-REAL).md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-eval-proto-001-protocolo-preregistrado-de-avaliacao-real-ax-eval-real/index.html
---

# AX-EVAL-PROTO-001 — Protocolo Pré-Registrado de Avaliação Real (Fase 25 `AX-EVAL-REAL`)

Pré-registro: publicado em 2026-12-14 junto da entrega da Fase 25, antes de qualquer run live. Este documento é a fonte normativa do protocolo executado por `evals/heldout_eval.py`. Mudanças posteriores exigem emenda versionada neste arquivo (nunca edição silenciosa). Baseline de código: `daff1aa` (Fases 17–24 `CLOSED_VERIFIED`).

## 1. Hipóteses (pré-registradas)

- H1 (captura): programas AXIOM-0 defeituosos são rejeitados nas barreiras estática/SMT ao menos tão confiavelmente quanto equivalentes Python/Rust são rejeitados por seus toolchains, nas tarefas held-out.

- H2 (reparo com feedback): com o mesmo orçamento de tentativas (2) e feedback equivalente, a taxa de tarefas resolvidas por modelos live não é inferior entre os braços (axiom/python/rust) além de ruído amostral.

- H3 (custo total): o custo cognitivo total do loop em tokens BPE (primer + GBNF escopado + briefing + todas as tentativas + deltas) é reportado por braço; nenhuma hipótese de superioridade econômica é afirmada antes dos runs — apenas medida.

Nenhuma hipótese é considerada testada por runs `simulated`/injetados: alegação só com transporte live real (ver §5 e §7).

## 2. Tarefas held-out (independentes)

Conjunto `H01..H04` em `evals/heldout_eval.py` (`heldout_tasks()`), autorado na Fase 25 e disjunto do conjunto interno `E01..E25` (`evals/tasks.py` + fixtures em `run_live_llm_evals.py`): IDs, programas e vetores distintos. Cada tarefa define: instrução em linguagem natural, rascunho defeituoso (braço axiom), implementações de referência python/rust/axiom e vetores de entrada/saída. As referências são executadas (`validate_reference_baselines`) para confirmar os vetores esperados antes de qualquer run com modelo.

## 3. Braços, esforço equivalente e retries

| Braço | Prompt | Feedback por tentativa falha | Tentativas |
| --- | --- | --- | --- |
| `axiom` | primer gerado (`get_primer_text()`) + GBNF escopado da tarefa + instrução + rascunho | detalhe do verificador (estático/SMT/vetor), truncado a 500 chars | ≤ 2 |
| `python` | instrução + contrato de I/O stdin→stdout | detalhe da execução (rc/stdout/stderr da ferramenta), truncado | ≤ 2 |
| `rust` | instrução + contrato de I/O stdin→stdout | detalhe de compilação/execução, truncado | ≤ 2 |

Esforço equivalente: mesmo número máximo de tentativas, mesmo orçamento de feedback, mesmos vetores de avaliação, mesmos seeds. Sem retry estruturado além do definido aqui; sem fallback silencioso para soluções de referência em caso de erro de transporte (tentativa marcada `fail` com o erro registrado).

## 4. Modelos, seeds e decodificação

- Backends HTTP: `llamacpp`, `ollama`, `openai` (compatível), via `evals.run_live_llm_evals._call_live_llm`.

- N ≥ 5 seeds por tarefa/braço (chaves `0..4` por padrão); run com menos seeds é recusado para qualquer alegação (`allow_small_seeds` só para testes de mecânica, rotulados).

- Temperatura padrão `0.0` e `seed` explícito em todos os adaptadores (llama.cpp: `seed`; Ollama: `options.seed`; OpenAI: `seed`). Mudanças de temperatura exigem emenda.

- Registro obrigatório por run: backend, modelo/snapshot declarado, seeds, versões (Python/z3/cryptography/rustc quando presente).

## 5. Contabilidade de tokens (custo total faturável)

Contador BPE real: `tiktoken` `cl100k_base` (`evals/bpe_counter.py`). Por tentativa registra-se: `primer_bpe`, `gbnf_bpe`, `prompt_bpe`, `response_bpe`, `delta_bpe` (feedback da tentativa anterior, já incluso no prompt — o campo existe para auditoria cruzada), e o custo cumulativo do loop `(tarefa, braço, seed)`. Caracteres são registrados em paralelo (`*_chars`) e nunca apresentados como tokens. Sem `tiktoken` instalado, os campos BPE são `null`, `counter_mode="unavailable"` e a alegação empírica é bloqueada — não se estima token por chars/4.

## 6. Logs brutos JSONL

Cada tentativa gera uma linha JSON (`log_path`) com: timestamp, `protocol`, tarefa/braço/seed/tentativa, backend/modelo, `prompt_sha256`, contagens, veredito (`pass|fail|unavailable`) e detalhe. Os logs brutos são o artefato primário; relatórios agregados devem ser recalculáveis a partir deles. Publicação de qualquer resultado exige anexar os JSONL da rodada.

## 7. Vereditos e portões de alegação

- Veredito por tarefa/braço/seed: `pass` somente se todos os vetores passam (axiom: gates estático+SMT e execução; python/rust: execução/compilação reais).

- `pass_at_1_pct`/`pass_at_k_pct` só são emitidos quando `claim_eligible`: transporte HTTP real e contador BPE real e N≥5 seeds e nenhum braço `unavailable`. Caso contrário o relatório traz contagens brutas + `blocked_reasons` e nenhuma chave `pass_at_*`.

- Ambiente sem endpoint/rustc/tiktoken produz `unavailable` explícito (exit 2 no CLI), jamais números simulados-como-reais.

## 8. Análise e reporte

Reportar por braço: runs, resolvidos@1, resolvidos@≤k, indisponíveis, custo BPE total do loop (soma das tentativas) e custo em chars separado. Sem seleção de seeds ("cherry-picking"): todos os seeds rodados entram. Limitações conhecidas (pré-registradas): tarefas aritméticas pequenas (single-node); ergonomia real do AXIOM-0 fora de kernels é pior que Python/Rust em boilerplate (P1-23) e isso entra no custo total via primer/GBNF por tentativa; `rustc` ausente no ambiente bloqueia o braço rust em vez de inventar resultados.

## 9. Como executar

```
# Validar referências executadas (python sempre; rust se houver rustc):
.venv/bin/python3 -m evals.heldout_eval --validate-refs

# Run live real (requer endpoint; primer+GBNF+seed em todos os adaptadores):
AXIOM_EVAL_ENDPOINT=<url> AXIOM_EVAL_MODEL=<modelo> \
.venv/bin/python3 -m evals.heldout_eval --backend openai --log runs.jsonl

# Legado interno (fixtures, sem LLM, sem alegação empírica):
.venv/bin/python3 -m evals.run_live_llm_evals --backend simulated
.venv/bin/python3 -m evals.run_evals
```
