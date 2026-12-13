# Internal Fault-Injection Checks (`evals/run_evals.py`)

`evals/run_evals.py` and `evals/run_live_llm_evals.py --backend simulated` are **deterministic internal compiler fault-injection checks** over hand-written fixture pairs (no LLM is invoked in `simulated` mode, and Python/Rust columns in legacy fixtures are static annotations rather than executed compiler runs). Pre-registered live multi-LLM evaluation is scheduled for Phase 25 (`AX-EVAL-PROTO-001`).
