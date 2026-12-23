---
title: AX-SEC-001: Adversarial Red-Team, ASan/UBSan Sanitizer & Performance Audit Report (AXIOM-0 v0.5.5)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-SEC-001_v0.5_Adversarial_RedTeam_Audit.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-sec-001-v0-5-adversarial-redteam-audit/index.html
---

# AX-SEC-001: Adversarial Red-Team, ASan/UBSan Sanitizer & Performance Audit Report (AXIOM-0 v0.5.5)

Audit Metadata * Artifact ID: AX-SEC-001 * Version: v0.5.5 (Phase 5 + Phase 5.5 Red-Team Complete) * Date: 2026-12-11 * Status: VALIDATED — 32/32 Automated Tests Passing (Phases 2 + 3 + 4 + 5 + 5.5 Red-Team + `ASan`/`UBSan` Sanitizer Gate) * Predecessors: `AX-GOV-001`, `AX-PLAN-001`, `AX-SPEC-004`, `AX-COMP-001`, `AX-RT-001`, `AX-SWARM-001` * Hardened Deployable Monorepo: `AX-PKG-001_v0.5.5_AXIOM0_OpenSource_Monorepo.zip` (54 files, 100% English audited)

## 1. Executive Summary (Honest Red-Team Findings)

Before proceeding to public GitHub deployment (Phase 6), AXIOM-0 `v0.4` was subjected to a hostile 7-front adversarial Red-Team audit with zero convenient mocks. Initial adversarial probing broke 20 of 21 attack vectors across C11 codegen, integer arithmetic UB, epistemic taint laundering, fail-closed SMT soundness, parser fuzzing, and Merkle cache hashing.

Every single one of the 20 discovered vulnerabilities was fixed at its architectural root in `v0.5.5`, verified under real `gcc -std=c11 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer`, and permanently locked into CI via `.github/workflows/ci.yml` (`asan-ubsan-redteam` job).

## 2. Vulnerability Ledger & Root-Cause Patches (20/20 Remediated)

| Front | # | Vulnerability Found in `v0.4` | Root-Cause Patch Applied in `v0.5.5` | Verification Test |
| --- | --- | --- | --- | --- |
| 1. C11 Injection | 1 | `VAL x); system("id"); ...` emitted raw C injection into `.c` | Replaced string substitution with AST-whitelisted expression compiler (`_compile_safe_c_expr` via Python `ast.parse`) + lexical blocking of `;`, `\`, quotes | `test_01_c11_injection_and_escape_immunity` ✓ |
| 1. C11 Injection | 2 | `@node #pwn */ #include <stdlib.h> /*` broke C comment header | Strict regex `^#[A-Za-z_][A-Za-z0-9_](0, 63)$` in `lexer_parser.py` + `_sanitize_comment` in `codegen_c.py` | `test_01_c11_injection_and_escape_immunity` ✓ |
| 1. C11 Injection | 3 | C11 reserved keywords (`return`, `sizeof`) & NUL control bytes accepted | Added `C_RESERVED_KEYWORDS` blocklist + ASCII control-character rejection in `AxiomLexer` | `test_01_c11_injection_and_escape_immunity` ✓ |
| 2. ASan / UBSan | 4 | `DIV` lacked `INT64_MIN / -1` guard (`SIGFPE` / C11 UB) | Added `ax_checked_div_i64` in `runtime/axiom_rt.h` trapping `AX_ERR_DIV_BY_ZERO` & `AX_ERR_ARITH_OVERFLOW` | `test_02_asan_ubsan_arena_boundaries_fbip_and_arith_ub` ✓ |
| 2. ASan / UBSan | 5 | `CONSTRUCT Fill[n, v]` cast signed `n < 0` to `size_t` (wraparound) | Added `ax_slice_new_i64` rejecting `signed_len < 0` and `len > SIZE_MAX / 8` before allocation | `test_02_asan_ubsan_arena_boundaries_fbip_and_arith_ub` ✓ |
| 2. ASan / UBSan | 6 | `ax_arena_alloc` vulnerable to `size + 63ULL` / `offset + aligned` 64-bit wrap | Rewrote bounds check as `size > SIZE_MAX - 63ULL` and `aligned > (capacity - offset)` | `test_02_asan_ubsan_arena_boundaries_fbip_and_arith_ub` ✓ |
| 2. ASan / UBSan | 7 | `VAL`, `MAP`, `FOLD` emitted raw signed C `+`/`-`/`*` (UBSan overflow) | Routed all scalar/SIMD arithmetic through `ax_sadd_i64`, `ax_ssub_i64`, `ax_smul_i64`, `ax_sneg_i64` with `ax_ovf` trap | `test_02_asan_ubsan_arena_boundaries_fbip_and_arith_ub` ✓ |
| 3. Taint & Caps | 8 | Taint `<Origin:Model>` laundered through `CONSTRUCT -> MAP -> FOLD -> CALL` | Implemented full transitive SSA taint propagation across all pure opcodes in `static_analyzer.py` | `test_03_taint_smuggling_and_swarm_escalation_blocked` ✓ |
| 3. Taint & Caps | 9 | Taint laundered across `?hole -> @fill` boundary | Marked `HOLE` outputs as tainted whenever any tainted arg enters; blocked tainted args into effectful `?holes` | `test_03_taint_smuggling_and_swarm_escalation_blocked` ✓ |
| 3. Taint & Caps | 10 | Multiple `?hole`/`@fill` calls bypassed parent `BUDGET` (`Calls`/`Latency`) & `CAPS` | Added transitive `Calls` & `Latency` accumulation across `INFER` + `HOLE` + `@fill` and `hole.caps <= parent.caps` check | `test_03_taint_smuggling_and_swarm_escalation_blocked` ✓ |
| 4. SMT Soundness | 11 | Non-linear `a * b` raised unhandled `ValueError` | Wrapped solver in `SMTUnknownError` fail-closed handler returning `REJECTED` (`SMT_UNKNOWN_FAIL_CLOSED`) | `test_04_smt_fail_closed_zero_false_positives` ✓ |
| 4. SMT Soundness | 12 | Disjunctive `OR` in `POST` crashed with `SympifyError` | Added top-level `OR` splitter + exact De Morgan negation (`NOT(A OR B) = NOT A AND NOT B`) | `test_04_smt_fail_closed_zero_false_positives` ✓ |
| 4. SMT Soundness | 13 | `INV:` clauses in `SPEC` were silently ignored (false `PROVED`) | Unified `POST:` and `INV:` verification loop in `verify_node_smt` | `test_04_smt_fail_closed_zero_false_positives` ✓ |
| 4. SMT Soundness | 14 | MILP `domain_bound=10^9` produced false `PROVED` for `x <= 2_000_000_000` | Switched MILP to unbounded domain `Bounds(-inf, +inf)` with `c = 0`; accepts UNSAT strictly on `status == 2` | `test_04_smt_fail_closed_zero_false_positives` ✓ |
| 5. Fuzzing & L0 | 15 | SSA use-before-definition / forward cycles accepted | Added strict SSA DAG definition tracking (`defined_regs`) in `static_analyzer.py` | `test_05_parser_fuzzing_ssa_cycles_and_l0_bitflip_corruption` ✓ |
| 5. Fuzzing & L0 | 16 | Duplicate SSA register assignments (`%0` twice) accepted | Added duplicate SSA definition rejection (`SSA_WELLFORMED_CHECK`) | `test_05_parser_fuzzing_ssa_cycles_and_l0_bitflip_corruption` ✓ |
| 5. Fuzzing & L0 | 17 | Malformed `@infer` confidence float (`Conf>=abc`) caused unhandled `ValueError` | Converted to `SyntaxErrorAxiom` + enforced `[0.0, 1.0]` range + strict `L0` framing (`40 + length == len(blob)`) | `test_05_parser_fuzzing_ssa_cycles_and_l0_bitflip_corruption` ✓ |
| 6. Merkle Cache | 18 | Critical Collision: `@fill` key hashed only `i.op` (`ADD [x,1] == ADD [x,2]`) | Added `compute_fill_merkle_hash` with full De Bruijn normalization of `op`, `args`, and `ret_expr` | `test_06_merkle_cache_zero_semantic_collisions` ✓ |
| 6. Merkle Cache | 19 | Changing `@node BUDGET` (`Latency` / `Mem`) collided in cache | Included canonical sorted `BUDGET` directly in `compute_node_merkle_hash` | `test_06_merkle_cache_zero_semantic_collisions` ✓ |
| 6. Merkle Cache | 20 | Changing `@infer PROMPT` / `MODEL` / `FALLBACK` collided in cache | Included full `@type`, `@cap`, `@infer`, `?hole`, `@node`, `@fill`, and `force_cow` in `compute_program_merkle_key` | `test_06_merkle_cache_zero_semantic_collisions` ✓ |

## 3. Empirical Validation Results (`32/32` Tests & Hardware Benchmarks)

### Automated Test Output (Phases 2 + 3 + 4 + 5 + 5.5 Red-Team)

```
[FRONT 1: C11-INJ]   Blocked 8/8 parser/codegen attacks + direct AST bypass ✓
  [FRONT 2: ASAN/UBSAN] 8/8 memory/UB stress cases (Budget-1/Exact/+1, SIZE_MAX, n=-5, INT64_MAX+1, INT64_MIN/-1, DIV/0) PASSED with 0 sanitizer errors ✓
  [FRONT 3: TAINT/CAP] Blocked slice laundering, ?hole laundering, transitive BUDGET bypass & Worker cap escalation ✓
  [FRONT 4: SMT SOUND] Non-linear fail-closed, >10^9 witness, OR POST, INV check, chained DIV & contradiction PASSED ✓
  [FRONT 5: FUZZ & L0] Survived 130 fuzz cases, SSA cycles/dups & 1-bit L0 flips with 0 unhandled crashes ✓
  [FRONT 6: MERKLE]    7/7 critical mutations produced distinct keys + alpha-equivalence preserved ✓
  [FRONT 7: PERF/LOAD] FBIP=16384B (1 alloc, 12367 ns/call) vs CoW=98304B (6 allocs, 13696 ns/call) -> 1.11x faster & 6.0x less RAM | 5,000x ELF load: 0 leaks ✓
  [SMT PROVED]  #settle_tx (#h_10f89075d335) via HiGHS-QF_LIA-Exact in 32.97 ms (2 obligations)
  [SMT WITNESS] Caught negative payout bug in 13.94 ms:
!AXIOM-DELTA v0.1
STATUS:   REJECTED
TARGET:   @node #settle_tx (#h_617686dd00c9)
STAGE:    SMT_SPEC_CHECK (HiGHS-QF_LIA-Exact)
VIOLATED: POST[0] -> (v >= 0)
WITNESS:  {'amount': 1, 'fee': 0, 'discount': 2}
ACTUAL:   v = -1
REPAIR_HOLE:
  ?hole #patch_settle_tx_post0
    IN:   [amount: Int64, fee: Int64, discount: Int64]
    OUT:  Int64
    MUST: v >= 0
  [SMT DIV]     Unsafe DIV rejected (count=0 witness); guarded DIV PROVED ✓
  [STATIC]      Capability DENY, Epistemic Taint, and BUDGET Latency checks PASSED ✓

  [NATIVE EXEC] Cold build 197.05 ms | Exec 152551 ns | Result=4500
  [GATE SAFETY] Low-confidence (74%) & Prompt-Injection blocked with 0 capability leaks ✓
  [MERKLE O(1)] Cold=210.61 ms -> Alpha-Equiv Disk Hit=2.683 ms | Mem Hit=3.160 ms (< 5ms DoD ✓)
  [FBIP + SIMD] Result=385 | FBIP In-Place=2, CoW=1 ✓
  [ARENA TRAP]  512B alloc inside 128B BUDGET trapped cleanly (MEM_BUDGET_EXCEEDED, 0 SIGSEGV) ✓
  [HOLE + OVF]  Swarm @fill inlined natively & 64-bit signed overflow trapped cleanly ✓
  [LOCAL @infer] LlamaCpp (.gbnf + logprobs) & Ollama HTTP adapters verified end-to-end ✓
  [CLI E2E]     `axiomc run` executed native binary & emitted !AXIOM-TELEMETRY ✓

  [ASSUME-GUARANTEE] Architect #release_escrow PROVED modularly (12 obligations) before Workers ran; task slice=236 chars ✓
  [SWARM ZERO-TRUST] 3/3 holes converged in 492.65 ms | Blocked 1 Cap-Attack + 1 SMT-Bug -> Auto-Repaired & Native Exec=49950 ✓
  [AXIOM LENS]       Contract-Only view & Full De-SSA FBIP/Epistemic Heatmap verified ✓
  [BIDIR LENS EDIT]  Human tightened ensure (v<=25000) -> Stale BODY invalidated (#h_8346cde05d5f -> #h_040cf91c448a) & ?hole emitted ✓
  [STANDALONE ELF]   `./axiom build -o` produced native ELF (16376 B); direct OS exec -> val=11850 ✓

  [WHEEL BUILD] Built axiom0-0.5.5-py3-none-any.whl (50785 B) with bundled C11 runtime + Primer + GBNF ✓
  [OUT-OF-TREE] Installed `.whl` outside repo -> `primer`, `grammar`, `check --json` & C11 `run` (val=420) ✓
  [OSS INFRA]   Verified all 22 packaging, licensing, CI (incl. ASan/UBSan job) & MkDocs files ✓
  [BENCH SUITE] `benchmarks/run_benchmarks.py --quick` executed cleanly ✓
  [100% ENGLISH] Audited 45 repository files — 0 non-English strings found ✓
```

### Reproducible Benchmark Output (`benchmarks/run_benchmarks.py`)

```
=== 1. TOKEN DENSITY BENCHMARK ===
  Rust: 223 tokens | AXIOM-0 L2: 134 tokens (+39.9% vs Rust, 36 opcode bytes)
=== 2. O(1) MERKLE CACHE ===
  Cold: 264.91 ms | Cross-Agent Disk Hit: 1.806 ms
=== 3. SILICON THROUGHPUT (10,000,000 TX) ===
  Python: 2,738,802 tx/s | AXIOM-0 C11: 432,048,530 tx/s (157.8x speedup ✓)
```

## 4. Packaging & GitHub Release Readiness

- PEP-427 Python Wheel Verified Out-of-Tree: `axiom0-0.5.5-py3-none-any.whl` embeds `axiom_rt.h`, `AXIOM_PRIMER.txt`, and `axiom0_v0.1.gbnf` inside `axiomc/data/`, passing `axiom primer`, `axiom grammar`, `axiom check --json`, and native C11 `axiom run` from an isolated directory outside the repository.

- CI/CD Hardened (`.github/workflows/ci.yml`): Includes Multi-OS matrix (Ubuntu/macOS/Windows) plus dedicated `asan-ubsan-redteam` sanitizer gate.

- 100% English Audit: All 54 files in `AX-PKG-001_v0.5.5_AXIOM0_OpenSource_Monorepo.zip` audited with zero non-English leftovers.
