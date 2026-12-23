---
title: AX-ASYNC-001: Phase 10 Completion Report — Structured `@async` Concurrency, Bounded Streams & Hierarchical Transactional Persistence (AXIOM-0 v0.10.0)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-ASYNC-001_v0.10.0_Phase10_Report_Async_Streams_Persist.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-async-001-v0-10-0-phase10-report-async-streams-persist/index.html
---

# AX-ASYNC-001: Phase 10 Completion Report — Structured `@async` Concurrency, Bounded Streams & Hierarchical Transactional Persistence (AXIOM-0 v0.10.0)

Audit Metadata * Artifact ID: AX-ASYNC-001 * Version: v0.10.0 (Phase 10 Complete) * Date: 2026-12-12 * Status: VALIDATED — 68/68 Automated Tests Passing in 46.288s (0 Warnings, 0 ASan/UBSan/LSan Errors, 100% English Audited) * Predecessors: `AX-GOV-001` (v2.5), `AX-PLAN-001` (v2.4), `AX-NUM-001` (v0.9.0), `AX-FFI-001` (v0.8.0), `AX-DX-001` (v0.7.0), `AX-CORE-001` (v0.6.0), `AX-SEC-001` (v0.5.5) * Monorepo Archive: `AX-ASYNC-001A_v0.10.0_AXIOM0_Monorepo.zip` (85 files, 196640 bytes) * Drive-as-Git Plaintext Snapshot: `AX-ASYNC-001B_v0.10.0_Source_Snapshot_Plaintext.md` (692385 bytes) * Validation Environment: Python 3.10.16, GCC 12.2.0 (`-std=c11 -O2/-O3 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -lm -pthread`), NumPy 1.26.3, SciPy 1.12.0, SymPy

## 1. Phase 10 Deliverables Validated (Gaps 3 & 4: `@async` Concurrency, Streams & Persistence)

| Component | Modules / Commands | Verified Behavior & Evidence |
| --- | --- | --- |
| Isolated `@async` Profile & Scoped GBNF | `ast_nodes.py`, `lexer_parser.py`, `ir.py` (`0xE051`..`0xE058`), `gbnf_gen.py`, `static_analyzer.py` | Keeps `@core` frozen; adds `Stream`, `Task`, `Persist` types and 8 L2 opcodes (`SPAWN`, `AWAIT`, `CHAN_NEW`, `SEND`, `RECV`, `PERSIST_LOAD`, `PERSIST_STORE`, `PERSIST_DELTA`) unlocked strictly by `BUDGET: [Tasks<=N, Queue<=K, Persist<=MKB]`. Lossless L0/L2 round-trip preserving exact Merkle hash. |
| Structured Concurrency (Real POSIX `pthreads`) | `static_analyzer.py`, `smt_verifier.py`, `runtime/axiom_rt.h`, `codegen_c.py`, `codegen_wasm.py` | Enforces linear `Task<T>` ownership (`STRUCTURED_CONCURRENCY_CHECK`: zero orphan tasks, zero double-await, `Tasks<=N` cap, child capability containment `callee.caps <= parent.caps`). Assume-Guarantee SMT proves `SPAWN` `PRE` and injects `AWAIT` `POST`. Native C11 runs real `pthread_create`/`pthread_join` with isolated child arenas and automatic structured cleanup on early error returns (verified under `ASan`/`UBSan` with 0 leaks). |
| Bounded FIFO Streams & Backpressure | `static_analyzer.py`, `smt_verifier.py`, `runtime/axiom_rt.h`, `codegen_c.py`, `codegen_wasm.py` | Static `Queue<=K` envelope (`STREAM_BACKPRESSURE_CHECK`), symbolic FIFO proof (`SMT_STREAM_BACKPRESSURE_CHECK`), Zero-GC Arena ring buffer (`ax_stream_t`) trapping deterministically with `AX_ERR_BACKPRESSURE` (1016) / `AX_ERR_STREAM_EMPTY` (1017) identically on C11 and WebAssembly 1.0. |
| Hierarchical Transactional Persistence | `runtime/axiom_rt.h` (`ax_persist_region_t`, `ax_tx_log_t`), `codegen_c.py`, `codegen_wasm.py`, `wasm_vm.py` | Separates ephemeral Linear Arena from durable Persistent Region (`BUDGET: [Persist<=MKB]`). All `PERSIST_STORE`/`PERSIST_DELTA` writes stage into a shadow transaction log with read-your-own-writes, committing atomically on `AX_TAG_OK` (`tx=1c/0r`) and rolling back atomically on any `GUARD`/`ERR`/`REJECTED` trap (`tx=0c/1r`) with 0 dirty writes. |
| 1,000-Call Continuous Load (`ASan`/`LSan` 0 Leaks) | `examples/async_streams_persist/lru_counter_service.ax`, `stream_pipeline.ax`, `run_phase10_showcase.py` | 1,000 continuous invocations under `gcc -fsanitize=address,undefined -pthread` produce exact persistent state (`slot[0] == 7000`) with 0 leaked bytes and bit-for-bit C11 Native === WebAssembly 1.0 parity across commit, rollback, and 200-call LRU load. |

## 2. Phase 10 Showcase Output (C11 Native `pthreads` === WebAssembly 1.0)

```
=== AXIOM-0 PHASE 10 SHOWCASE: Structured @async, Streams & Transactional Persistence ===

1. Stream Pipeline Tx1 (commit)   -> C11=90 | Wasm=90 (tasks=2/2, stream=2/2)
2. Stream Pipeline Tx2 (rollback) -> C11=REJECTED(rollbacks=1) | Wasm=REJECTED(rollbacks=1)
3. Stream Pipeline Tx3 (commit)   -> C11=120 | Wasm=120 (exact post-rollback persistence)

4. Long-Running LRU Service (200 calls across 4 slots) -> final slot value C11=250 | Wasm=250 (50 hits * 5 = 250)

!AXIOM-TELEMETRY v0.1
TARGET:      @node #ingest_batch (#h_af380d4f6c8b)
CACHE:       HIT_O1
OUTCOME:     OK(val=120, err=NONE)
LATENCY:     142201 ns (0.1422 ms)
ARENA_MEM:   128 / 8192 B (1.56% used, allocs=2, traps=0)
FBIP_REUSE:  inplace=0, cow=0 (100.0% zero-copy)
BOUNDARIES:  guards=0/2, gates=0/0, infer=0, caps=0, extern=0, tasks=2/2, stream=2/2, tx=1c/0r

!AXIOM-TELEMETRY v0.1 [WASM_VM]
TARGET:      @node #ingest_batch (WebAssembly 1.0)
OUTCOME:     OK(val=120, err=NONE)
LATENCY:     1494867 ns (1.4949 ms, wasm_ops=687)
ARENA_MEM:   64 / 8192 B (linear_pages=1)
BOUNDARIES:  guards=0/2, gates=0/0, extern=0, tasks=2/2, stream=2/2, tx=1c/0r
```

## 3. Raw Automated Test Execution Log (68/68 Passed, Zero Warnings)

### STDOUT

```
[REDTEAM 01: C11-INJ] Parser + direct AST bypass injection blocked ✓
  [REDTEAM 02: ASAN/UBSAN] Arena bounds, n=-5 & INT64_MIN/-1 trapped cleanly with 0 sanitizer errors ✓
  [REDTEAM 03: SMT & L0] Fail-closed non-linear, >10^9 witness & 1-bit L0 flip PASSED ✓

  [P10 ISOLATION] @async isolation, budget-scoped GBNF & L0/L2 round-trip (#h_af380d4f6c8b) ✓
  [P10 STRUCT]   Blocked orphan task, double-await, Tasks<=N overflow & child capability escalation ✓
  [P10 STREAM]   Static Queue<=K check, SMT backpressure proof & C11===Wasm traps (1016/1017) ✓
  [P10 SMT AG]   Assume-Guarantee SPAWN/AWAIT + FIFO stream PROVED; child PRE breach caught with WITNESS ✓
  [P10 PERSIST]  Atomic TX commit (105), rollback on GUARD (0 corruption) & post-rollback commit (150) C11===Wasm ✓
  [P10 CLEANUP]  Early-exit structured pthread_join cleanup under ASan/UBSan: 0 orphan threads, 0 leaks ✓
  [P10 LOAD 1K]  1,000 continuous invocations under ASan/UBSan (slot0=7000, 0 leaks, 0 sanitizer errors) ✓
=== AXIOM-0 PHASE 10 SHOWCASE: Structured @async, Streams & Transactional Persistence ===

1. Stream Pipeline Tx1 (commit)   -> C11=90 | Wasm=90 (tasks=2/2, stream=2/2)
2. Stream Pipeline Tx2 (rollback) -> C11=REJECTED(rollbacks=1) | Wasm=REJECTED(rollbacks=1)
3. Stream Pipeline Tx3 (commit)   -> C11=120 | Wasm=120 (exact post-rollback persistence)

4. Long-Running LRU Service (200 calls across 4 slots) -> final slot value C11=250 | Wasm=250 (50 hits * 5 = 250)

!AXIOM-TELEMETRY v0.1
TARGET:      @node #ingest_batch (#h_af380d4f6c8b)
CACHE:       HIT_O1
OUTCOME:     OK(val=120, err=NONE)
LATENCY:     157006 ns (0.1570 ms)
ARENA_MEM:   128 / 8192 B (1.56% used, allocs=2, traps=0)
FBIP_REUSE:  inplace=0, cow=0 (100.0% zero-copy)
BOUNDARIES:  guards=0/2, gates=0/0, infer=0, caps=0, extern=0, tasks=2/2, stream=2/2, tx=1c/0r

!AXIOM-TELEMETRY v0.1 [WASM_VM]
TARGET:      @node #ingest_batch (WebAssembly 1.0)
OUTCOME:     OK(val=120, err=NONE)
LATENCY:     1468650 ns (1.4687 ms, wasm_ops=687)
ARENA_MEM:   64 / 8192 B (linear_pages=1)
BOUNDARIES:  guards=0/2, gates=0/0, extern=0, tasks=2/2, stream=2/2, tx=1c/0r
  [P10 SHOW+CLI] Full Phase 10 showcase C11===Wasm parity + CLI check/run --target wasm E2E ✓
  [SMT PROVED]  #settle_tx (#h_6475edb9c383) via HiGHS-QF_LIA-Exact in 41.94 ms (2 obligations)
  [SMT WITNESS] Caught negative payout bug in 17.35 ms:
!AXIOM-DELTA v0.1
STATUS:   REJECTED
TARGET:   @node #settle_tx (#h_6a9a724dec60)
STAGE:    SMT_SPEC_CHECK (HiGHS-QF_LIA-Exact)
VIOLATED: POST[0] -> (v >= 0)
WITNESS:  {'amount': 1, 'fee': 0, 'discount': 2}
ACTUAL:   v = -1
REPAIR_HOLE:
  ?hole #patch_settle_tx_0
    IN:   [amount: Int64, fee: Int64, discount: Int64]
    OUT:  Int64
    MUST: v >= 0
  [SMT DIV]     Unsafe DIV rejected (count=0 witness); guarded DIV PROVED ✓
  [STATIC]      Capability DENY, Epistemic Taint, and BUDGET Latency checks PASSED ✓

  [NATIVE EXEC] Cold build 238.68 ms | Exec 77475 ns | Result=4500
  [GATE SAFETY] Low-confidence (74%) & Prompt-Injection blocked with 0 capability leaks ✓
  [MERKLE O(1)] Cold=213.56 ms -> Alpha-Equiv Disk Hit=1.953 ms | Mem Hit=2.623 ms (< 5ms DoD ✓)
  [FBIP + SIMD] Result=385 | FBIP In-Place=2, CoW=1 ✓
  [ARENA TRAP]  512B alloc inside 128B BUDGET trapped cleanly (MEM_BUDGET_EXCEEDED, 0 SIGSEGV) ✓
  [HOLE + OVF]  Swarm @fill inlined natively & 64-bit signed overflow trapped cleanly ✓
  [LOCAL @infer] LlamaCpp (.gbnf + logprobs) & Ollama HTTP adapters verified end-to-end ✓
  [CLI E2E]     `axiomc run` executed native binary & emitted !AXIOM-TELEMETRY ✓

  [ASSUME-GUARANTEE] Architect #release_escrow PROVED modularly (12 obligations) before Workers ran; task slice=236 chars ✓
  [SWARM ZERO-TRUST] 3/3 holes converged in 638.08 ms | Blocked 1 Cap-Attack + 1 SMT-Bug -> Auto-Repaired & Native Exec=49950 ✓
  [AXIOM LENS]       Contract-Only view & Full De-SSA FBIP/Epistemic Heatmap verified ✓
  [BIDIR LENS EDIT]  Human tightened ensure (v<=25000) -> Stale BODY invalidated (#h_4e0def27d8a2 -> #h_00b72b1e4d97) & ?hole emitted ✓
  [STANDALONE ELF]   `./axiom build -o` produced native ELF (16568 B); direct OS exec -> val=11850 ✓

  [WHEEL BUILD] Built axiom0-0.10.0-py3-none-any.whl with bundled C11 runtime + Primer + GBNF ✓
  [OUT-OF-TREE] Installed v0.10.0 `.whl` outside repo -> `check --json` & C11 `run` (val=420) ✓
  [100% ENGLISH] Audited 69 repository files — 0 non-English strings found ✓

  [P6 GAP 8A: RECORD] C11 `ax_rec_Order_t` struct, field check, SMT & ASan/UBSan exec=1150 ✓
  [P6 GAP 8B: MATCH]  Non-exhaustive MATCH blocked; exhaustive C11 `switch` dispatched (75, 90, 0) ✓
  [P6 GAP 8C: UTF-8]  Valid UTF-8 accepted; overlong 0xC0 0xAF rejected with INVALID_UTF8 ✓
  [P6 GAP 8D: @type]  `@type #PositiveBRL RULE: self >= 1` auto-injected into SMT PRE & OUT POST ✓
  [P6 GAP 9: @node]   Compositional `CALL #tax_calc` proved via Euclidean DIV + Assume-Guarantee, exec=2750, cycles blocked ✓
  [P6 GAP 10: SMT2]   Exported genuine executable SMT-LIB2 `(assert ...)` S-expressions & Z3 backend wired ✓
  [P6 FUBU 1: L0 CNF] `SUB [a,b]` === `VAL x-y` (#h_f58448d6c4c5) ✓
  [P6 FUBU 2A: TEST:] Lazy `CONST 0` caught by `TEST: [10000] => 100` & repaired to `DIV [gross, 100]` ✓
  [P6 FUBU 2B: TIER]  `TIER: FUZZ_100K` & `TIER: RUNTIME_CHECKED` verified ✓
  [P6 FUBU 2C: @equiv] Proved `#old_calc === #new_fast`; rejected buggy refactor witness={'x': 1, 'y': 0} ✓

  [P7 L2 BIDIR]   Lossless L1 -> L2 -> AST round-trip (#h_29232b38bfa6 == #h_29232b38bfa6) + tamper check ✓
  [P7 SCOPED GBNF] Locked regs (%0|%1), granted CAPS only, DENY excluded, pure ?hole CALL disabled ✓
  [P7 QUERY IDX]  Deduplicated alpha-equiv capsules across 3 files -> compact card: #h_dd690ec6d652 | @node #fee_a | IN:[Int64] -> Int64 | CAPS:[none] | TIER:SMT_PROVED | PRE:x >= 0 POST:OUT >= 0 ✓
  [P7 MCP HOT]    8 tools + 2 resources | Warm check=0.057ms, Warm C11 run=1.066ms (< 5ms DoD ✓), 0 state leakage ✓
  [P7 MCP STDIO]  Dual transport (newline JSON-RPC + Content-Length framing) verified ✓
  [P7 LSP LIVE]   publishDiagnostics (!AXIOM-DELTA), hover (#h_... card), codeAction (REPAIR_HOLE) & live clear ✓
  [P7 EVALS]      10/10 Slop Capture: AXIOM-0=100.0% vs Rust=20.0% vs Python=0.0% | pass@2=100.0% | C11=100.0% ✓
  [P7 LAUNCH]     Verified v0.1.0-alpha checklist, MkDocs DX/Evals pages & CI workflow gates ✓

  [P8 FFI PARSER] @extern LL(1), mandatory <Origin:External>, symbol hygiene, L0 round-trip & scoped GBNF ✓
  [P8 FFI TAINT]  Blocked DENY op, missing CAPS, and transitive <Origin:External> smuggling into @extern ✓
  [P8 FFI SMT]    Gated @extern mathematically PROVED; loose GATE bound caught with exact SMT WITNESS ✓
  [P8 C11 SQLITE] Real SQLite 3 FFI (50000->45800), corrupted row (-500) gated, ASan/UBSan clean ✓
  [P8 WASM/WIT]   Valid W3C Wasm 1.0 (687 B), 2 cap imports, WAT & WASI Component Model .wit ✓
  [P8 PARITY]     Bit-for-bit C11 Native === WebAssembly 1.0 parity (Record/Call=2750, Union=(75,90,0), Slice/SIMD=385) ✓
  [P8 WASM SANDBOX] Wasm+SQLite (50000->42500), missing import denied, corrupted row gated & 128B Arena trapped ✓
  [P8 CLI + MCP]  `build/run --target wasm`, `emit-wat`/`emit-wit` & MCP 10 tools (`axiom_build/run_wasm`) ✓

  [P9 ISOLATION] Profile isolation, scoped GBNF & L0/L2 round-trip (#h_117084e77c36) ✓
  [P9 QF_BV]     @systems bit-blasted QF_BV PROVED, buggy mask WITNESS caught, shift OOB blocked, Bytes XOR=255 ✓
  [P9 INTERVAL]  @tensor directed-rounding PROVED, FDIV-crossing-0.0, unbounded Inf & POST breach rejected ✓
  [P9 FINANCE]   @finance Decimal<2> PROVED (0.10+0.20==0.30 exact, invoice_split=28.75 C11===Wasm) ✓
  [P9 FUEL LOOP] Unbounded LOOP blocked, under-fuel WITNESS caught, inductive INV PROVED, runtime trap 1013 ✓
  [P9 RECURSION] Unbounded cycle rejected; Steps<=15 self-recursion C11===Wasm (21) + fuel trap 1013 ✓
=== AXIOM-0 PHASE 9 SHOWCASE: Multi-Theory Numeric Domains & Fuel-Bounded Loops ===

1. @systems  #parse_ipv4_ihl_bytes(0x4500) -> C11=20 B | Wasm=20 B | Engine=HiGHS-QF_BV-BitBlasted
2. @tensor   #safe_l1_norm(-2.5, 5.0)      -> C11=0.5 | Wasm=0.5 (bits=4602678819172646912) | Engine=Interval-IEEE754
3. @finance  #settle_vat_invoice(100.00)   -> C11=115.00 | Wasm=115.00 (0 penny drift) | Engine=HiGHS-QF_LIA-Decimal
4. Fuel LOOP #sum_to_n(10)                 -> C11=55 | Wasm=55 (steps=10/50)
   Fuel Trap #sum_to_n(60)                 -> C11=ERR(1013) | Wasm=ERR(1013)

!AXIOM-TELEMETRY v0.1
TARGET:      @node #sum_to_n (#h_920464192261)
CACHE:       HIT_O1
OUTCOME:     OK(val=55, err=NONE)
LATENCY:     130 ns (0.0001 ms)
ARENA_MEM:   0 / 4096 B (0.00% used, allocs=0, traps=0)
FBIP_REUSE:  inplace=0, cow=0 (100.0% zero-copy)
BOUNDARIES:  guards=0/0, gates=0/0, infer=0, caps=0, extern=0, steps=10/50

!AXIOM-TELEMETRY v0.1 [WASM_VM]
TARGET:      @node #sum_to_n (WebAssembly 1.0)
OUTCOME:     OK(val=55, err=NONE)
LATENCY:     1105504 ns (1.1055 ms, wasm_ops=455)
ARENA_MEM:   0 / 4096 B (linear_pages=1)
BOUNDARIES:  guards=0/0, gates=0/0, extern=0, steps=10/50
  [P9 PARITY]    Bit-for-bit C11 Native === WebAssembly 1.0 parity across @systems/@tensor/@finance/LOOP ✓
  [P9 ASAN+CLI]  ASan/UBSan -Werror 0 errors across @systems/@finance/LOOP + CLI Wasm Float64 E2E ✓
```

### STDERR (unittest summary)

```
OpenBLAS WARNING - could not determine the L2 cache size on this system, assuming 256k
OpenBLAS WARNING - could not determine the L2 cache size on this system, assuming 256k
test_01_c11_injection_blocked (test_adversarial_redteam.TestAxiomAdversarialRedTeam) ... ok
test_02_asan_ubsan_memory_and_arith_traps (test_adversarial_redteam.TestAxiomAdversarialRedTeam) ... ok
test_03_taint_launder_smt_fail_closed_and_l0_bitflip (test_adversarial_redteam.TestAxiomAdversarialRedTeam) ... ok
test_01_profile_isolation_scoped_gbnf_and_l0_l2_roundtrip (test_phase10_async_streams_persist_suite.TestAxiomPhase10AsyncStreamsPersist) ... ok
test_02_structured_concurrency_blocks_orphans_double_await_task_budget_and_cap_escalation (test_phase10_async_streams_persist_suite.TestAxiomPhase10AsyncStreamsPersist) ... ok
test_03_stream_backpressure_static_smt_and_runtime_trap_c11_wasm (test_phase10_async_streams_persist_suite.TestAxiomPhase10AsyncStreamsPersist) ... ok
test_04_smt_assume_guarantee_spawn_await_and_fifo_stream_proof (test_phase10_async_streams_persist_suite.TestAxiomPhase10AsyncStreamsPersist) ... ok
test_05_transactional_persist_commit_and_atomic_rollback_parity_c11_wasm (test_phase10_async_streams_persist_suite.TestAxiomPhase10AsyncStreamsPersist) ... ok
test_06_early_return_structured_task_join_cleanup_under_asan_ubsan (test_phase10_async_streams_persist_suite.TestAxiomPhase10AsyncStreamsPersist) ... ok
test_07_long_running_1000_iterations_continuous_load_asan_zero_leaks (test_phase10_async_streams_persist_suite.TestAxiomPhase10AsyncStreamsPersist) ... ok
test_08_phase10_showcase_bit_for_bit_parity_and_cli_e2e (test_phase10_async_streams_persist_suite.TestAxiomPhase10AsyncStreamsPersist) ... ok
test_01_ll1_parser_valid_and_invalid (test_phase2_suite.TestAxiomPhase2) ... ok
test_02_trilayer_isomorphic_roundtrip_and_l2 (test_phase2_suite.TestAxiomPhase2) ... ok
test_03_alpha_equivalence_merkle_hash (test_phase2_suite.TestAxiomPhase2) ... ok
test_04_smt_proves_valid_settlement_over_Z (test_phase2_suite.TestAxiomPhase2) ... ok
test_05_smt_catches_negative_payout_bug_and_emits_witness (test_phase2_suite.TestAxiomPhase2) ... ok
test_06_smt_total_div_safety_check (test_phase2_suite.TestAxiomPhase2) ... ok
test_07_static_capability_budget_and_epistemic_guards (test_phase2_suite.TestAxiomPhase2) ... ok
test_01_native_c11_hybrid_execution_and_telemetry (test_phase3_suite.TestAxiomPhase3) ... ok
test_02_epistemic_gate_blocks_low_confidence_and_prompt_injection (test_phase3_suite.TestAxiomPhase3) ... ok
test_03_merkle_cache_o1_hit_and_cross_model_alpha_equivalence (test_phase3_suite.TestAxiomPhase3) ... ok
test_04_fbip_static_liveness_cow_vs_inplace_and_simd_ops (test_phase3_suite.TestAxiomPhase3) ... ok
test_05_arena_budget_overflow_traps_cleanly_without_segfault (test_phase3_suite.TestAxiomPhase3) ... ok
test_06_swarm_hole_inlining_and_int64_overflow_protection (test_phase3_suite.TestAxiomPhase3) ... ok
test_07_llamacpp_and_ollama_http_connectors_with_gbnf_and_verify (test_phase3_suite.TestAxiomPhase3) ... ok
test_08_cli_build_and_run_telemetry_e2e (test_phase3_suite.TestAxiomPhase3) ... ok
test_01_compositional_architect_proof_before_any_worker_fills (test_phase4_suite.TestAxiomPhase4) ... ok
test_02_zero_trust_swarm_blocks_attack_and_math_bug_then_converges (test_phase4_suite.TestAxiomPhase4) ... ok
test_03_axiom_lens_contract_only_and_dessa_fbip_heatmap (test_phase4_suite.TestAxiomPhase4) ... ok
test_04_bidirectional_lens_human_spec_edit_invalidates_stale_body (test_phase4_suite.TestAxiomPhase4) ... ok
test_05_unified_cli_standalone_native_elf_binary_and_lens (test_phase4_suite.TestAxiomPhase4) ... ok
test_01_build_wheel_and_verify_bundled_runtime_and_grammar (test_phase5_packaging_suite.TestAxiomPhase5Packaging) ... ok
test_02_out_of_tree_wheel_install_and_cli_execution (test_phase5_packaging_suite.TestAxiomPhase5Packaging) ... ok
test_03_oss_governance_and_100pct_english_audit (test_phase5_packaging_suite.TestAxiomPhase5Packaging) ... ok
test_01_algebraic_record_struct_and_project_asan (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_02_algebraic_union_and_exhaustive_match (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_03_safe_utf8_ax_str_t_boundary (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_04_type_rule_auto_injected_into_smt (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_05_compositional_node_to_node_calls_and_cycle_rejection (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_06_executable_smtlib2_export_and_z3_wiring (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_07_canonical_normal_form_l0_eliminates_val_duality (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_08_spec_test_vectors_block_lazy_const0_reward_hacking (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_09_explicit_proof_tiers_fuzz_100k_and_runtime_checked (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_10_differential_refactoring_proof_equiv (test_phase6_core_fubu_suite.TestAxiomPhase6CoreFUBU) ... ok
test_01_bidirectional_l2_roundtrip_and_tamper_detection (test_phase7_dx_evals_suite.TestAxiomPhase7DXEvals) ... ok
test_02_type_directed_scoped_gbnf_locks_regs_and_caps (test_phase7_dx_evals_suite.TestAxiomPhase7DXEvals) ... ok
test_03_semantic_merkle_query_index_dedup_and_cards (test_phase7_dx_evals_suite.TestAxiomPhase7DXEvals) ... ok
test_04_mcp_server_hot_check_and_run_under_5ms_no_leakage (test_phase7_dx_evals_suite.TestAxiomPhase7DXEvals) ... ok
test_05_mcp_dual_stdio_transport_newline_and_content_length (test_phase7_dx_evals_suite.TestAxiomPhase7DXEvals) ... ok
test_06_lsp_server_live_diagnostics_hover_codeaction_and_clear (test_phase7_dx_evals_suite.TestAxiomPhase7DXEvals) ... ok
test_07_anti_slop_empirical_evals_10_tasks (test_phase7_dx_evals_suite.TestAxiomPhase7DXEvals) ... ok
test_08_public_launch_v010_alpha_readiness (test_phase7_dx_evals_suite.TestAxiomPhase7DXEvals) ... ok
test_01_extern_parser_mandatory_origin_l0_roundtrip_and_scoped_gbnf (test_phase8_ffi_wasm_suite.TestAxiomPhase8FFIWasm) ... ok
test_02_extern_capability_and_transitive_taint_isolation (test_phase8_ffi_wasm_suite.TestAxiomPhase8FFIWasm) ... ok
test_03_smt_proves_gated_extern_and_rejects_ungated_bounds (test_phase8_ffi_wasm_suite.TestAxiomPhase8FFIWasm) ... ok
test_04_real_sqlite3_capability_ffi_c11_native_and_asan (test_phase8_ffi_wasm_suite.TestAxiomPhase8FFIWasm) ... ok
test_05_wasm_binary_encoder_validator_wat_and_wasi_wit (test_phase8_ffi_wasm_suite.TestAxiomPhase8FFIWasm) ... ok
test_06_bit_for_bit_parity_c11_native_vs_wasm_all_core_ops (test_phase8_ffi_wasm_suite.TestAxiomPhase8FFIWasm) ... ok
test_07_wasm_sqlite_ffi_capability_isolation_and_arena_trap (test_phase8_ffi_wasm_suite.TestAxiomPhase8FFIWasm) ... ok
test_08_cli_wasm_targets_and_mcp_wasm_tools_e2e (test_phase8_ffi_wasm_suite.TestAxiomPhase8FFIWasm) ... ok
test_01_profile_isolation_scoped_gbnf_and_l0_l2_roundtrip (test_phase9_numeric_fuel_suite.TestAxiomPhase9NumericFuel) ... ok
test_02_systems_qfbv_proof_witness_shift_oob_and_bytes_arena (test_phase9_numeric_fuel_suite.TestAxiomPhase9NumericFuel) ... ok
test_03_tensor_interval_proof_divzero_nan_rejection_and_smt2 (test_phase9_numeric_fuel_suite.TestAxiomPhase9NumericFuel) ... ok
test_04_finance_exact_decimal_no_penny_drift_and_smt_proof (test_phase9_numeric_fuel_suite.TestAxiomPhase9NumericFuel) ... ok
test_05_fuel_bounded_loop_inductive_inv_unroll_exhaustion_and_trap (test_phase9_numeric_fuel_suite.TestAxiomPhase9NumericFuel) ... ok
test_06_fuel_bounded_self_recursion_and_unbounded_cycle_rejection (test_phase9_numeric_fuel_suite.TestAxiomPhase9NumericFuel) ... ok
test_07_bit_for_bit_parity_c11_native_vs_wasm_all_phase9_domains (test_phase9_numeric_fuel_suite.TestAxiomPhase9NumericFuel) ... ok
test_08_asan_ubsan_clean_and_cli_e2e (test_phase9_numeric_fuel_suite.TestAxiomPhase9NumericFuel) ... ok

----------------------------------------------------------------------
Ran 68 tests in 46.288s

OK
```

## 4. Complete `v0.10.0` Monorepo Inventory (85 Files, 100% English)

- `.github/workflows/ci.yml`

- `.github/workflows/docs.yml`

- `.github/workflows/release.yml`

- `.gitignore`

- `AGENTS.md`

- `CONTRIBUTING.md`

- `Dockerfile`

- `LICENSE-APACHE`

- `LICENSE-MIT`

- `MANIFEST.in`

- `Makefile`

- `README.md`

- `RELEASE_CHECKLIST_v0.1.0-alpha.md`

- `SECURITY.md`

- `axiom`

- `axiomc/__init__.py`

- `axiomc/ast_nodes.py`

- `axiomc/cli.py`

- `axiomc/codegen_c.py`

- `axiomc/codegen_wasm.py`

- `axiomc/data/AXIOM_PRIMER.txt`

- `axiomc/data/__init__.py`

- `axiomc/data/axiom0_v0.1.gbnf`

- `axiomc/data/axiom_rt.h`

- `axiomc/gbnf_gen.py`

- `axiomc/infer_bridge.py`

- `axiomc/ir.py`

- `axiomc/lens.py`

- `axiomc/lexer_parser.py`

- `axiomc/lsp_server.py`

- `axiomc/mcp_server.py`

- `axiomc/merkle_cache.py`

- `axiomc/multi_theory.py`

- `axiomc/query_index.py`

- `axiomc/resources.py`

- `axiomc/smt_verifier.py`

- `axiomc/static_analyzer.py`

- `axiomc/swarm.py`

- `axiomc/telemetry.py`

- `axiomc/wasm_vm.py`

- `benchmarks/run_benchmarks.py`

- `docs/async-streams-persist.md`

- `docs/benchmarks.md`

- `docs/evals.md`

- `docs/ffi-and-wasm.md`

- `docs/index.md`

- `docs/isa-reference.md`

- `docs/mcp-lsp-query.md`

- `docs/numeric-and-fuel.md`

- `docs/quickstart.md`

- `docs/security.md`

- `docs/swarm-and-lens.md`

- `evals/__init__.py`

- `evals/run_evals.py`

- `evals/tasks.py`

- `examples/async_streams_persist/lru_counter_service.ax`

- `examples/async_streams_persist/run_phase10_showcase.py`

- `examples/async_streams_persist/stream_pipeline.ax`

- `examples/capability_ffi_sqlite/ledger_ffi.ax`

- `examples/capability_ffi_sqlite/run_sqlite_ffi_demo.py`

- `examples/numeric_fuel_domains/finance_settlement.ax`

- `examples/numeric_fuel_domains/fuel_accumulator.ax`

- `examples/numeric_fuel_domains/packet_header.ax`

- `examples/numeric_fuel_domains/run_phase9_showcase.py`

- `examples/numeric_fuel_domains/tensor_norm.ax`

- `examples/zero_trust_swarm/escrow_architect.ax`

- `examples/zero_trust_swarm/run_showcase.py`

- `llms.txt`

- `mkdocs.yml`

- `pyproject.toml`

- `runtime/axiom_rt.h`

- `setup.py`

- `spec/AXIOM_PRIMER.txt`

- `spec/SPEC_v0.1_Language_Freeze.md`

- `spec/axiom0_v0.1.gbnf`

- `tests/test_adversarial_redteam.py`

- `tests/test_phase10_async_streams_persist_suite.py`

- `tests/test_phase2_suite.py`

- `tests/test_phase3_suite.py`

- `tests/test_phase4_suite.py`

- `tests/test_phase5_packaging_suite.py`

- `tests/test_phase6_core_fubu_suite.py`

- `tests/test_phase7_dx_evals_suite.py`

- `tests/test_phase8_ffi_wasm_suite.py`

- `tests/test_phase9_numeric_fuel_suite.py`
