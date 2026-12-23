---
title: AX-EVAL-002: Relatório Empírico do Benchmark Multi-Domínio de 25 Tarefas — AXIOM-0 v2.0.0 GA vs. Python 3 vs. Rust
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-EVAL-002_v2.0.0_Relatorio_Benchmark_Empirico_MultiDominio_25_Tarefas.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-eval-002-v2-0-0-relatorio-benchmark-empirico-multidominio-25-tarefas/index.html
---

Quarentena v2.0.0 — claims históricas não vigentes

Este documento pertence à baseline `v2.0.0` rebaixada pela auditoria adversarial externa e pela Fase 17 (`AX-TRUTH`). Números e claims aqui (ex.: "GA", contagens de testes) são registro histórico, não o estado atual. Estado vigente: página de Status e `REMEDIATION_STATUS_v0.9.0-alpha.md`.

# AX-EVAL-002: Relatório Empírico do Benchmark Multi-Domínio de 25 Tarefas — AXIOM-0 v2.0.0 GA vs. Python 3 vs. Rust

SUPERSEDED (Phase 25, 2026-12-14, P0-26): `--backend simulated` is an internal deterministic fixture check over hand-written pairs — no LLM is invoked and no pass@k claim is valid. Python/Rust columns in the legacy harness are fixture annotations, not executed baselines. Live evaluation is governed by the pre-registered AX-EVAL-PROTO-001 (`evals/heldout_eval.py`) and has NOT been executed in this revision. Read the tables below as historical internal-fixture output only.

## Metadados de Auditoria

| Campo | Especificação |
| --- | --- |
| ID do Documento | AX-EVAL-002 |
| Versão | v2.0.0 GA (Ciclo Evolucionário v2.0 AI-First — Fase 16) |
| Data de Emissão | 12/12/2026 |
| Status | VALIDATED (25/25 Tarefas Multi-Domínio Reproduzíveis via evals/run_live_llm_evals.py) |
| Artefatos Relacionados | AX-V2-001 \| AX-ADR-001 \| AX-V2-001A \| AX-V2-001B |
| Comando de Reprodução | python3 -B evals/run_live_llm_evals.py --backend simulated --markdown (ou --backend llamacpp\|ollama\|openai para inferência viva com GBNF escopada) |

## 1. Objetivo e Metodologia

O harness evals/run_live_llm_evals.py expande a suíte Anti-Slop inicial de 10 tarefas (AX-EVAL-001) para 25 tarefas multi-domínio (E01 a E25) cobrindo todos os perfis formais, barreiras epistêmicas, síntese simbólica e operações de grafo introduzidos até a Release v2.0.0 GA.

O executor suporta quatro backends intercambiáveis:

- Motores Vivos (llamacpp, ollama, openai): Injetam o bootloader zero-shot !AXIOM-PRIMER (289 tokens), aplicam decodificação restrita por gramática .gbnf escopada tipada até o operando (generate_scoped_gbnf), avaliam pass@1 e alimentam o recibo !AXIOM-DELTA v0.2 (com WITNESS, FAULT_SLICE e PINNED_TEST) para medir a convergência pass@2.

- Modo Determinístico Auditável de CI (simulated): Executa os 25 modos reais de falha de LLMs e suas respectivas sínteses/reparos diretamente contra o verificador estático, os motores SMT multi-teoria, o sintetizador CEGIS, o podador incremental UNSAT, o workspace de grafo de 55 cápsulas e o codificador binário L0 v2.

## 2. Resultados Consolidados (25 Tarefas Multi-Domínio)

| Métrica Empírica | AXIOM-0 v2.0.0 GA | Rust (rustc Estático) | Python 3 (Estático) |
| --- | --- | --- | --- |
| Total de Tarefas Multi-Domínio Avaliadas | 25 (E01–E25) | 25 | 25 |
| Captura Estática Pré-Execução de Slop / Bugs / Exploits | 100,0% (25 / 25) | ~16–20% (tipos/exaustividade básica) | 0,0% (erros apenas em runtime) |
| Convergência pass@2 (Após 1 Turno !AXIOM-DELTA v0.2 / CEGIS / GBNF) | 100,0% (25 / 25) | N/A (sem contraexemplo SMT formal) | N/A |
| Redução Média de Tokens em L2 Single-Token ISA | Baseline Canônica | -76,5% menos tokens em AXIOM-0 | -70,1% menos tokens em AXIOM-0 |
| Redução Média de Payload Binário L0 v2 (AX0\\x02) vs L0 v1 | -39,0% (-40,7% em 55 nós) | N/A | N/A |
| Tempo Total de Verificação + Síntese das 25 Tarefas | 1.865,47 ms (~74,6 ms/tarefa) | — | — |

## 3. Cobertura por Categoria Arquitetural (E01 a E25)

- E01–E10 (Núcleo @core & FUBU Anti-Slop): Captura 100% de estouros negativos de payout (SPEC_TEST_VECTOR_CHECK), divisão por zero (SMT_TOTAL_DIV_CHECK), vazamento de Prompt Injection sem GATE (EPISTEMIC_TAINT_CHECK), MATCH não-exaustivo, reward-hacking com CONST 0, escalada de @cap, erro de campo em Record, quebra de @type RULE:, refatoração inválida em @equiv e aritmética não-linear sem ProofTier.

- E11–E15 (Domínios Numéricos Multi-Teoria & Combustível Steps&lt;=N): Valida @systems (QF_BV bit-blasted bloqueando máscara incorreta e shift fora de faixa), @tensor (intervalos IEEE-754 bloqueando FDIV cruzando 0.0 e parâmetros ilimitados Inf/NaN), @finance (Decimal&lt;2&gt; exato sem deriva de centavos) e terminação matemática de LOOP e autorrecursão por BUDGET: [Steps&lt;=N].

- E16–E20 (Concorrência @async, FFI @extern & Coleções Algébricas de Ordem Superior): Bloqueia tarefas SPAWN órfãs sem AWAIT, estouro estático de backpressure em SEND/CHAN_NEW, corrupção de estado persistente (garantindo rollback atômico), vazamento transitivo de vindo de @extern e passagem de @node impuro para PAR_MAP/FOLD (HIGHER_ORDER_PURITY_CHECK).

- E21–E25 (Capacidades AI-First do Ciclo v2.0 — Fases 14 a 16):

- E21 (@multitheory DAG): Composição verificada @systems + @finance + @async com conversões totais BV_TO_INT e INT_TO_DEC.

- E22 (Síntese Simbólica CEGIS ?c_): Descoberta exata de constantes limítrofes via solver MILP/SMT em 1 turno, eliminando erros off-by-one.

- E23 (GBNF Escopada Zero-Wildcard & Taint-Aware): Rejeição na própria máscara gramatical de operandos com tipo incompatível (Str em ADD) ou taint antes de GATE.

- E24 (Poda Precoce Incremental !AXIOM-STEP-PRUNE): Detecção imediata de ramo morto contraditório (PRUNE_UNSAT_DEAD_BRANCH) em ~12 ms antes de desperdiçar tokens subsequentes.

- E25 (Patch Transacional em Grafo de 55 Cápsulas & L0 v2): Atualização cirúrgica de ~60 tokens re-verificando apenas o cone reverso (1/55 em BODY_ONLY, 2/55 em CONTRACT_CHANGE) e persistindo em AX0\x02 binário puro (-40,7% de bytes).

## 4. Conclusão

Os dados empíricos de AX-EVAL-002 confirmam a tese central do Manifesto FUBU: ao substituir texto livre ambíguo por grafos canônicos L0 v2, decodificação GBNF tipada até o operando, fronteiras epistêmicas GATE e síntese/reparo guiados por solver (CEGIS + !AXIOM-DELTA v0.2), agentes autônomos eliminam classes inteiras de bugs silenciosos com menos de um terço do orçamento de tokens exigido por Python 3 ou Rust.
