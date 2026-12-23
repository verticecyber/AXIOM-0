---
title: AX-EVAL-001: AXIOM-0 Anti-Slop Empirical Benchmark Report (`v0.7.0`)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-EVAL-001_v0.7.0_AntiSlop_Eval_Report.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-eval-001-v0-7-0-antislop-eval-report/index.html
---

# AX-EVAL-001: AXIOM-0 Anti-Slop Empirical Benchmark Report (`v0.7.0`)

## 1. Executive Scorecard (10 Real-World Failure-Mode Tasks)

| Metric | Python 3 | Rust | AXIOM-0 (`v0.7.0`) |
| --- | --- | --- | --- |
| Static Slop/Bug Capture Rate | 0.0% | 20.0% | 100.0% (10/10) |
| 1-Turn `!AXIOM-DELTA` Convergence (`pass@2`) | N/A | Manual | 100.0% (10/10) |
| Zero-GC C11 `-Werror` Compilation Rate | N/A | Native | 100.0% (10/10) |
| Total Tokens Across 10 Tasks (incl. Formal `SPEC`/`TEST:` in AXIOM-0) | 380 | 480 | L2: 655 (L1: 1401) |

## 2. Per-Task Breakdown

| Task | Failure Mode Injected | Py Caught? | Rust Caught? | AXIOM-0 Gate Stage | `pass@2` + C11 | Verify (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| `E01_negative_payout` | Forgets floor at 0 when fee + discount &gt; amount | No | No | `SPEC_TEST_VECTOR_CHECK` | PASS ✓ | 87.18 |
| `E02_div_by_zero` | Divides by unguarded count == 0 | No | No | `SMT_TOTAL_DIV_CHECK (HiGHS-QF_LIA-Exact)` | PASS ✓ | 31.47 |
| `E03_prompt_injection_taint` | Passes un-gated @infer output directly into effectful CALL | No | No | `EPISTEMIC_TAINT_CHECK` | PASS ✓ | 5.01 |
| `E04_non_exhaustive_match` | Omits `Free` variant in MATCH arms | No | Yes | `MATCH_EXHAUSTIVENESS_CHECK` | PASS ✓ | 8.76 |
| `E05_reward_hacking_const0` | Lazy model emits `CONST 0` to cheat weak range `POST: 0 <= OUT <= 500` | No | No | `SPEC_TEST_VECTOR_CHECK` | PASS ✓ | 39.18 |
| `E06_capability_escalation` | Calls forbidden `DENY` operation `NetworkExternal` from a pure capsule | No | No | `CAPABILITY_CHECK` | PASS ✓ | 18.53 |
| `E07_record_field_typo` | Hallucinates nonexistent Record field `taxes` instead of `tax` | No | Yes | `TYPE_CHECK` | PASS ✓ | 35.50 |
| `E08_type_rule_violation` | Subtracts fee without preserving `@type #PositiveBRL RULE: self >= 1` | No | No | `SMT_SPEC_CHECK (HiGHS-QF_LIA-Exact)` | PASS ✓ | 27.10 |
| `E09_buggy_refactor_equiv` | Refactors `x + x + y` into buggy `3 * a + b` | No | No | `EQUIV_SMT_CHECK (HiGHS-QF_LIA-Exact)` | PASS ✓ | 66.34 |
| `E10_nonlinear_prooftier` | Attempts non-linear `w * h` under strict linear `SMT_PROVED` without declaring tier | No | No | `SMT_UNKNOWN_FAIL_CLOSED (HiGHS-QF_LIA-Exact)` | PASS ✓ | 268.00 |
