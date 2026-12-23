---
title: Internal Fault-Injection Checks (`evals/run_evals.py`)
tier: reference
lang: pt
source: docs/evals.md
html: documentacao/verificacao/evals/index.html
---

# Internal Fault-Injection Checks (`evals/run_evals.py`)

`evals/run_evals.py` and `evals/run_live_llm_evals.py --backend simulated` are deterministic internal compiler fault-injection checks over hand-written fixture pairs (no LLM is invoked in `simulated` mode, and Python/Rust columns in legacy fixtures are static annotations rather than executed compiler runs). Pre-registered live multi-LLM evaluation was delivered in Phase 25 (`evals/heldout_eval.py`, protocol `AX-EVAL-PROTO-001`): independent held-out tasks, executed Python/Rust baselines, N&gt;=5 seeds, total-loop BPE accounting and raw JSONL logs. Live mode is fail-closed without an endpoint — simulated/internal runs emit no pass@k claim (P0-26).
