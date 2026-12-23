---
title: AX-NUM-001: Phase 9 Completion Report — Multi-Theory Numeric Domains (`@systems`/`@tensor`/`@finance`) & Fuel-Bounded Loops (`BUDGET: [Steps<=N]`) (AXIOM-0 v0.9.0)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-NUM-001_v0.9.0_Phase9_Report_Numeric_and_Fuel.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-num-001-v0-9-0-phase9-report-numeric-and-fuel/index.html
---

# AX-NUM-001: Phase 9 Completion Report — Multi-Theory Numeric Domains (`@systems`/`@tensor`/`@finance`) & Fuel-Bounded Loops (`BUDGET: [Steps<=N]`) (AXIOM-0 v0.9.0)

Audit Metadata * Artifact ID: AX-NUM-001 * Version: v0.9.0 (Phase 9 Complete) * Date: 2026-12-11 * Status: VALIDATED — 60/60 Automated Tests Passing in 42.521s (0 Warnings, 0 ASan/UBSan Errors, 100% English Audited) * Predecessors: `AX-GOV-001` (v2.4), `AX-PLAN-001` (v2.3), `AX-FFI-001` (v0.8.0), `AX-DX-001` (v0.7.0), `AX-CORE-001` (v0.6.0), `AX-SEC-001` (v0.5.5) * Monorepo Archive: `AX-NUM-001A_v0.9.0_AXIOM0_Monorepo.zip` (80 files, 178969 bytes) * Drive-as-Git Plaintext Snapshot: `AX-NUM-001B_v0.9.0_Source_Snapshot_Plaintext.md` (616801 bytes) * Validation Environment: Python 3.10.16, GCC 12.2.0 (`-std=c11 -O2/-O3 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -lm`), NumPy 1.26.3, SciPy 1.12.0, SymPy

## 1. Phase 9 Deliverables Validated (Gaps 2 & 5: Numeric Domains & Fuel Termination)

| Component | Modules / Commands | Verified Behavior & Evidence |
| --- | --- | --- |
| Strict Profile Isolation & Scoped GBNF | `ast_nodes.py`, `lexer_parser.py`, `ir.py` (`0xE040`..`0xE050`), `static_analyzer.py`, `gbnf_gen.py` | Keeps `@core` frozen and isolates `@systems`, `@tensor`, and `@finance` types/opcodes statically (`PROFILE_ISOLATION_CHECK`). Scoped GBNF exposes only active-profile opcodes and unlocks `LOOP`/self-recursion only when `BUDGET: [Steps<=N]` is declared. Lossless L0/L2 round-trip preserving exact Merkle hash. |
| `@systems` (`QF_BV` Bit-Vectors & `Bytes`) | `axiomc/multi_theory.py` (`_BVSystem`, `verify_systems_qfbv`), `runtime/axiom_rt.h`, `codegen_c.py`, `codegen_wasm.py` | Exact bit-blasted `QF_BV` solver over `UInt8`/`UInt32`/`UInt64` + `Bytes` arena buffers (`BAND`, `BOR`, `BXOR`, `BNOT`, `SHL`, `SHR`), executable `(set-logic QF_BV)` export, static `BITVECTOR_SHIFT_CHECK` (`0 <= k < bitwidth`), and exact bit-level `WITNESS` on buggy bitmasks. |
| `@tensor` (Directed-Rounding IEEE-754 Intervals) | `axiomc/multi_theory.py` (`Interval`, `verify_tensor_intervals`), `codegen_c.py`, `codegen_wasm.py`, `wasm_vm.py` | Directed-rounding (`nextafter`) interval arithmetic with 32-box branch-and-bound subdivision proving absence of `NaN`, `Inf`, and `FDIV` crossing `0.0`; fail-closed on unbounded inputs; emits `(set-logic QF_NRA)` and native IEEE-754 `double` / Wasm 1.0 `f64` (`0x44`, `0x61`..`0x66`, `0x99`..`0xA5`, `0xBD`/`0xBF`) with runtime `AX_ERR_FLOAT_NONFINITE` (1014). |
| `@finance` (Exact Fixed-Point `Decimal<S>`) | `axiomc/multi_theory.py`, `smt_verifier.py`, `runtime/axiom_rt.h`, `codegen_c.py`, `codegen_wasm.py` | Exact scaled integer representation (`Decimal` default scale 4, `Decimal<0..6>`) with `DADD`/`DSUB`/`DMUL`/`DDIV`, Euclidean scaled-division axioms in `QF_LIA`, 128-bit overflow-checked C11 helpers (`ax_dec_mul_i64`/`ax_dec_div_i64`), zero penny drift (`0.10 + 0.20 == 0.30` exact). |
| Fuel-Bounded `LOOP` & Recursion (`Steps<=N`) | `static_analyzer.py`, `smt_verifier.py`, `runtime/axiom_rt.h`, `codegen_c.py`, `codegen_wasm.py`, `wasm_vm.py`, `telemetry.py` | `LOOP [v: init] WHILE (cond) STEP [v: next] YIELD expr` and self-recursion statically require `BUDGET: [Steps<=N]`. Verified via inductive `INV:` (base + step + exit) or exact bounded symbolic unrolling catching fuel exhaustion with `WITNESS:`. Runtime tracks `steps=X/N` in `!AXIOM-TELEMETRY` and traps deterministically with `AX_ERR_FUEL_EXHAUSTED` (1013). |
| Alpha-Equiv Merkle Cache Hash Aliasing | `codegen_c.py`, `merkle_cache.py` | Added canonical hash-addressed C11 entrypoints (`ax_invoke_ext_h_<hash12>`) so alpha-equivalent capsules with distinct names share the same O(1) compiled `.so` binary cleanly. |

## 2. Phase 9 Multi-Theory Showcase (Bit-for-Bit C11 Native === WebAssembly 1.0)

```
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
LATENCY:     109 ns (0.0001 ms)
ARENA_MEM:   0 / 4096 B (0.00% used, allocs=0, traps=0)
FBIP_REUSE:  inplace=0, cow=0 (100.0% zero-copy)
BOUNDARIES:  guards=0/0, gates=0/0, infer=0, caps=0, extern=0, steps=10/50

!AXIOM-TELEMETRY v0.1 [WASM_VM]
TARGET:      @node #sum_to_n (WebAssembly 1.0)
OUTCOME:     OK(val=55, err=NONE)
LATENCY:     1275158 ns (1.2752 ms, wasm_ops=452)
ARENA_MEM:   0 / 4096 B (linear_pages=1)
BOUNDARIES:  guards=0/0, gates=0/0, extern=0, steps=10/50
```

## 3. Raw Automated Test Execution Log (60/60 Passed, Zero Warnings)

### STDOUT

```
[REDTEAM 01: C11-INJ] Parser + direct AST bypass injection blocked ✓
  [REDTEAM 02: ASAN/UBSAN] Arena bounds, n=-5 & INT64_MIN/-1 trapped cleanly with 0 sanitizer errors ✓
  [REDTEAM 03: SMT & L0] Fail-closed non-linear, >10^9 witness & 1-bit L0 flip PASSED ✓
  [SMT PROVED]  #settle_tx (#h_6475edb9c383) via HiGHS-QF_LIA-Exact in 52.17 ms (2 obligations)
  [SMT WITNESS] Caught negative payout bug in 22.26 ms:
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

  [NATIVE EXEC] Cold build 246.56 ms | Exec 88713 ns | Result=4500
  [GATE SAFETY] Low-confidence (74%) & Prompt-Injection blocked with 0 capability leaks ✓
  [MERKLE O(1)] Cold=233.10 ms -> Alpha-Equiv Disk Hit=2.712 ms | Mem Hit=2.860 ms (< 5ms DoD ✓)
  [FBIP + SIMD] Result=385 | FBIP In-Place=2, CoW=1 ✓
  [ARENA TRAP]  512B alloc inside 128B BUDGET trapped cleanly (MEM_BUDGET_EXCEEDED, 0 SIGSEGV) ✓
  [HOLE + OVF]  Swarm @fill inlined natively & 64-bit signed overflow trapped cleanly ✓
  [LOCAL @infer] LlamaCpp (.gbnf + logprobs) & Ollama HTTP adapters verified end-to-end ✓
  [CLI E2E]     `axiomc run` executed native binary & emitted !AXIOM-TELEMETRY ✓

  [ASSUME-GUARANTEE] Architect #release_escrow PROVED modularly (12 obligations) before Workers ran; task slice=236 chars ✓
  [SWARM ZERO-TRUST] 3/3 holes converged in 751.18 ms | Blocked 1 Cap-Attack + 1 SMT-Bug -> Auto-Repaired & Native Exec=49950 ✓
  [AXIOM LENS]       Contract-Only view & Full De-SSA FBIP/Epistemic Heatmap verified ✓
  [BIDIR LENS EDIT]  Human tightened ensure (v<=25000) -> Stale BODY invalidated (#h_4e0def27d8a2 -> #h_00b72b1e4d97) & ?hole emitted ✓
  [STANDALONE ELF]   `./axiom build -o` produced native ELF (16568 B); direct OS exec -> val=11850 ✓

  [WHEEL BUILD] Built axiom0-0.9.0-py3-none-any.whl with bundled C11 runtime + Primer + GBNF ✓
  [OUT-OF-TREE] Installed v0.9.0 `.whl` outside repo -> `check --json` & C11 `run` (val=420) ✓
  [100% ENGLISH] Audited 66 repository files — 0 non-English strings found ✓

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
  [P7 MCP HOT]    8 tools + 2 resources | Warm check=0.068ms, Warm C11 run=1.527ms (< 5ms DoD ✓), 0 state leakage ✓
  [P7 MCP STDIO]  Dual transport (newline JSON-RPC + Content-Length framing) verified ✓
  [P7 LSP LIVE]   publishDiagnostics (!AXIOM-DELTA), hover (#h_... card), codeAction (REPAIR_HOLE) & live clear ✓
  [P7 EVALS]      10/10 Slop Capture: AXIOM-0=100.0% vs Rust=20.0% vs Python=0.0% | pass@2=100.0% | C11=100.0% ✓
  [P7 LAUNCH]     Verified v0.1.0-alpha checklist, MkDocs DX/Evals pages & CI workflow gates ✓

  [P8 FFI PARSER] @extern LL(1), mandatory <Origin:External>, symbol hygiene, L0 round-trip & scoped GBNF ✓
  [P8 FFI TAINT]  Blocked DENY op, missing CAPS, and transitive <Origin:External> smuggling into @extern ✓
  [P8 FFI SMT]    Gated @extern mathematically PROVED; loose GATE bound caught with exact SMT WITNESS ✓
  [P8 C11 SQLITE] Real SQLite 3 FFI (50000->45800), corrupted row (-500) gated, ASan/UBSan clean ✓
  [P8 WASM/WIT]   Valid W3C Wasm 1.0 (568 B), 2 cap imports, WAT & WASI Component Model .wit ✓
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
LATENCY:     100 ns (0.0001 ms)
ARENA_MEM:   0 / 4096 B (0.00% used, allocs=0, traps=0)
FBIP_REUSE:  inplace=0, cow=0 (100.0% zero-copy)
BOUNDARIES:  guards=0/0, gates=0/0, infer=0, caps=0, extern=0, steps=10/50

!AXIOM-TELEMETRY v0.1 [WASM_VM]
TARGET:      @node #sum_to_n (WebAssembly 1.0)
OUTCOME:     OK(val=55, err=NONE)
LATENCY:     1126833 ns (1.1268 ms, wasm_ops=452)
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
Ran 60 tests in 42.521s

OK
```

## 4. Complete `v0.9.0` Monorepo Inventory (80 Files, 100% English)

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

- `tests/test_phase2_suite.py`

- `tests/test_phase3_suite.py`

- `tests/test_phase4_suite.py`

- `tests/test_phase5_packaging_suite.py`

- `tests/test_phase6_core_fubu_suite.py`

- `tests/test_phase7_dx_evals_suite.py`

- `tests/test_phase8_ffi_wasm_suite.py`

- `tests/test_phase9_numeric_fuel_suite.py`
