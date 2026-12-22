---
title: AX-PHASE17-001B_v0.9.0-alpha_AX-TRUTH.patch
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE17-001B_v0.9.0-alpha_AX-TRUTH.patch
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase17-001b-v0-9-0-alpha-ax-truth/index.html
---

# AX-PHASE17-001B_v0.9.0-alpha_AX-TRUTH.patch

```
diff -ruN v2.0.0-quarantined-baseline/.github/workflows/ci.yml wt_phase17/.github/workflows/ci.yml
--- v2.0.0-quarantined-baseline/.github/workflows/ci.yml    2026-12-13 01:53:39.135783355 +0000
+++ wt_phase17/.github/workflows/ci.yml 2026-12-13 01:55:37.836341836 +0000
@@ -1,7 +1,9 @@
-name: AXIOM-0 v2.0.0 GA CI (Multi-OS + ASan/UBSan Red-Team + 25-Task Multi-Domain Evals)
+name: AXIOM-0 v0.9.0-alpha CI (Toolchain + Real ASan/UBSan Gate + P0 Regression Matrix)
 on:
-  push: {branches: ["main"]}
-  pull_request: {branches: ["main"]}
+  push:
+    branches: ["main"]
+  pull_request:
+    branches: ["main"]
 jobs:
   verify-toolchain:
     runs-on: ${{ matrix.os }}
@@ -13,18 +15,30 @@
     steps:
       - uses: actions/checkout@v4
       - uses: actions/setup-python@v5
-        with: {python-version: "${{ matrix.python-version }}"}
+        with:
+          python-version: "${{ matrix.python-version }}"
       - run: python -m pip install --upgrade pip wheel setuptools && python -m pip install ".[smt]"
       - run: PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s tests -p "test_*.py" -v
-      - run: PYTHONDONTWRITEBYTECODE=1 python -B evals/run_evals.py --markdown
-      - run: PYTHONDONTWRITEBYTECODE=1 python -B evals/run_live_llm_evals.py --backend simulated --markdown
-      - run: PYTHONDONTWRITEBYTECODE=1 python -B examples/v2_ga/run_phase16_showcase.py
+      - run: PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s tests/adversarial -p "test_*.py" -v
+
   asan-ubsan-redteam:
-    name: Adversarial Red-Team & ASan/UBSan Sanitizer Gate
+    name: Real C11 ASan/UBSan Sanitizer & Adversarial Regression Gate
     runs-on: ubuntu-latest
+    env:
+      ASAN_OPTIONS: "detect_leaks=1:halt_on_error=1:abort_on_error=1"
+      UBSAN_OPTIONS: "print_stacktrace=1:halt_on_error=1"
     steps:
       - uses: actions/checkout@v4
       - uses: actions/setup-python@v5
-        with: {python-version: "3.11"}
+        with:
+          python-version: "3.11"
       - run: python -m pip install --upgrade pip wheel setuptools && python -m pip install ".[smt]"
-      - run: PYTHONDONTWRITEBYTECODE=1 python -B -m unittest tests/test_adversarial_redteam.py tests/test_phase6_core_fubu_suite.py tests/test_phase7_dx_evals_suite.py tests/test_phase12_autonomous_v1_suite.py tests/test_phase13_algebraic_data_suite.py tests/test_phase14_multitheory_synth_suite.py tests/test_phase15_graph_gbnf_prune_suite.py tests/test_phase16_v2_ga_suite.py -v
+      - name: Compile axiom-native with AddressSanitizer + UndefinedBehaviorSanitizer (-O2 -Werror)
+        run: |
+          gcc -std=c11 -O2 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wall -Wextra -Werror native/axiom_native.c -o /tmp/axiom-native-asan
+          /tmp/axiom-native-asan --version
+          /tmp/axiom-native-asan check examples/numeric_fuel_domains/packet_header.ax
+          /tmp/axiom-native-asan run examples/numeric_fuel_domains/fuel_accumulator.ax --ints=10
+      - name: Run C11 Runtime & Adversarial Regression Suites under ASan/UBSan
+        run: |
+          PYTHONDONTWRITEBYTECODE=1 python -B -m unittest             tests/adversarial/test_p0_regression_matrix.py             tests/test_adversarial_redteam.py             tests/test_phase9_numeric_fuel_suite.py             tests/test_phase10_async_streams_persist_suite.py             tests/test_phase12_autonomous_v1_suite.py             tests/test_phase13_algebraic_data_suite.py             tests/test_phase14_multitheory_synth_suite.py             tests/test_phase16_v2_ga_suite.py -v
diff -ruN v2.0.0-quarantined-baseline/AGENTS.md wt_phase17/AGENTS.md
--- v2.0.0-quarantined-baseline/AGENTS.md   2026-12-13 01:53:39.136664955 +0000
+++ wt_phase17/AGENTS.md    2026-12-13 01:55:37.834489356 +0000
@@ -1,6 +1,6 @@
-# AGENTS.md — Operational Playbook for Autonomous Coding Agents (v2.0.0 GA)
+# AGENTS.md — Operational Notes for Coding Agents (`0.9.0-alpha` Research Preview)

-1. Connect via persistent `axiom mcp` (**22 tools**: live graph `axiom_graph_*`, `axiom_step_check`, `axiom_synth`, `axiom_infer_gbnf`, `axiom_build_x86_64`, `axiom_build_aarch64`, `axiom_build_wasm`, `axiom_emit_gpu`).
-2. Patch live Merkle-DAG workspaces incrementally (~60 tokens per `axiom_graph_upsert`) and persist compact pure-binary `L0 v2` (`AX0\x02`) artifacts (`axiom transcode --to l0v2`).
-3. Use zero-wildcard operand-typed, taint-aware GBNF (`axiom_scoped_gbnf`) + `axiom_step_check` for early UNSAT dead-branch & budget pruning, and `axiom synth` (CEGIS) for `?c_<name>` constants.
-4. Deploy standalone anywhere with `axiom-native` (`< 150 KB`, zero Python, zero GCC runtime) targeting `x86_64`, `aarch64`, `wasm`, `wgsl`, and `cuda`.
+1. Read `spec/SPEC_v0.9_Semantic_Draft.md` for the normative `Int64`, `UInt*`, `Decimal<0..6>`, `Float32/64`, taint, and error-code (`1001..1021`) semantics.
+2. Connect via `axiom mcp` for local capsule checking (`axiom_check`), C11 execution (`axiom_run`), scoped GBNF (`axiom_scoped_gbnf`), CEGIS constant synthesis (`axiom_synth`), and workspace graph operations (`axiom_graph_*`).
+3. Experimental targets (`aarch64`, `wgsl`, `cuda`) live under `axiomc/experimental/` and require `--experimental-target` on the CLI (`experimental_ack=true` in MCP); they are not silicon-verified in CI.
+4. Consult `REMEDIATION_STATUS_v0.9.0-alpha.md` and `tests/adversarial/test_p0_regression_matrix.py` for open security and soundness items under remediation in Phases 18–25.
diff -ruN v2.0.0-quarantined-baseline/CONTRIBUTING.md wt_phase17/CONTRIBUTING.md
--- v2.0.0-quarantined-baseline/CONTRIBUTING.md 2026-12-13 01:53:39.136832165 +0000
+++ wt_phase17/CONTRIBUTING.md  2026-12-13 01:55:37.834968486 +0000
@@ -1,3 +1,3 @@
-# Contributing to AXIOM-0
+# Contributing to AXIOM-0 (`0.9.0-alpha`)

-Dual-licensed under Apache-2.0 OR MIT. Preserve strict `LL(1)` grammar, bidirectional `L0 <-> L1 <-> L2`, AST-whitelisted C11 transpilation, ASan/UBSan cleanliness, fail-closed SMT verification, and 100% pass rate on `make test` + `make evals`.
+Dual-licensed under Apache-2.0 OR MIT. Every change must align with `spec/SPEC_v0.9_Semantic_Draft.md`, compile cleanly under GCC `-Wall -Wextra -Werror` with AddressSanitizer and UndefinedBehaviorSanitizer enabled in CI, and never weaken or delete frozen regression tests in `tests/adversarial/`.
diff -ruN v2.0.0-quarantined-baseline/MANIFEST.in wt_phase17/MANIFEST.in
--- v2.0.0-quarantined-baseline/MANIFEST.in 2026-12-13 01:53:39.137517765 +0000
+++ wt_phase17/MANIFEST.in  2026-12-13 01:55:37.834356866 +0000
@@ -1,4 +1,4 @@
-include README.md LICENSE-APACHE LICENSE-MIT llms.txt AGENTS.md RELEASE_CHECKLIST_v0.1.0-alpha.md RELEASE_CHECKLIST_v2.0.0.md
+include README.md LICENSE-APACHE LICENSE-MIT llms.txt AGENTS.md REMEDIATION_STATUS_v0.9.0-alpha.md
 recursive-include axiomc/data *
 recursive-include native *.c
 recursive-include runtime *.h
diff -ruN v2.0.0-quarantined-baseline/Makefile wt_phase17/Makefile
--- v2.0.0-quarantined-baseline/Makefile    2026-12-13 01:53:39.137709395 +0000
+++ wt_phase17/Makefile 2026-12-13 01:55:37.836470956 +0000
@@ -1,16 +1,20 @@
-.PHONY: all native-compiler test redteam evals live-evals showcase bench wheel docs clean
+.PHONY: all native-compiler native-asan test redteam internal-fault-checks showcase bench wheel docs clean
 PYTHON ?= python3
-all: native-compiler test evals live-evals showcase
+ASAN_ENV = ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1
+
+all: native-compiler native-asan test
 native-compiler:
    gcc -std=c11 -O2 -Wall -Wextra -Werror native/axiom_native.c -o axiom-native && strip axiom-native
+native-asan:
+   gcc -std=c11 -O2 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wall -Wextra -Werror native/axiom_native.c -o axiom-native-asan
 test:
-   PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest discover -s tests -p "test_*.py" -v
-redteam:
-   PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest tests/test_adversarial_redteam.py tests/test_phase6_core_fubu_suite.py tests/test_phase13_algebraic_data_suite.py tests/test_phase14_multitheory_synth_suite.py tests/test_phase15_graph_gbnf_prune_suite.py tests/test_phase16_v2_ga_suite.py -v
-evals:
-   PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B evals/run_evals.py --markdown
-live-evals:
-   PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B evals/run_live_llm_evals.py --backend simulated --markdown
+   $(ASAN_ENV) PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest discover -s tests -p "test_*.py" -v
+   $(ASAN_ENV) PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest discover -s tests/adversarial -p "test_*.py" -v
+redteam: native-asan
+   $(ASAN_ENV) PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest tests/adversarial/test_p0_regression_matrix.py tests/test_adversarial_redteam.py -v
+internal-fault-checks:
+   PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B evals/run_evals.py
+   PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B evals/run_live_llm_evals.py --backend simulated
 showcase:
    PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B examples/v2_ga/run_phase16_showcase.py
 bench:
@@ -20,4 +24,4 @@
 docs:
    mkdocs build --strict
 clean:
-   rm -rf build/ dist/ *.egg-info/ site/ .axiom_cache/ axiom-native
+   rm -rf build/ dist/ *.egg-info/ site/ .axiom_cache/ axiom-native axiom-native-asan
diff -ruN v2.0.0-quarantined-baseline/README.md wt_phase17/README.md
--- v2.0.0-quarantined-baseline/README.md   2026-12-13 01:53:39.137937305 +0000
+++ wt_phase17/README.md    2026-12-13 01:58:20.155779418 +0000
@@ -1,10 +1,36 @@
-# AXIOM-0 (`v2.0.0 GA`): The Post-Anthropocentric AI-Native Programming Language
+# AXIOM-0 (`v0.9.0-alpha` / `0.9.0a0` — Research Preview)

-[![Release: v2.0.0 GA](https://img.shields.io/badge/Release-v2.0.0%20GA%20(AX--V2)-brightgreen.svg)](#release)
+[![Status: 0.9.0-alpha Research Preview](https://img.shields.io/badge/Status-0.9.0--alpha%20Research%20Preview-orange.svg)](#status)
 [![License: Apache-2.0 OR MIT](https://img.shields.io/badge/License-Apache--2.0%20OR%20MIT-blue.svg)](#license)
-[![Backends: C11 + x86_64 + AArch64 + Wasm + WGSL + CUDA](https://img.shields.io/badge/Backends-C11%20%2B%20x86__64%20%2B%20ARM64%20%2B%20Wasm%20%2B%20GPU-blue.svg)](docs/v2-l0-native-evals.md)
-[![AI-First DX: MCP (22 Tools) + Live Graph + CEGIS + Typed GBNF + L0 v2](https://img.shields.io/badge/AI--First%20DX-MCP%20(22)%20%2B%20Graph%20%2B%20CEGIS%20%2B%20L0v2-success.svg)](docs/graph-typed-gbnf-pruning.md)
-[![Security: 116/116 Tests + ASan/UBSan + 25/25 Anti-Slop Evals](https://img.shields.io/badge/Verified-116%2F116%20Tests%20%2B%2025%2F25%20Evals-critical.svg)](RELEASE_CHECKLIST_v2.0.0.md)
+[![Normative Oracle: SPEC v0.9-draft](https://img.shields.io/badge/Spec-v0.9--draft-informational.svg)](spec/SPEC_v0.9_Semantic_Draft.md)

-> **Stop forcing AI models to simulate 1970s human typists.**
-> **AXIOM-0 `v2.0.0 GA` (`AX-V2` — 16/16 Phases Complete)** delivers pure binary De Bruijn `L0 v2` (`AX0\x02`), a `< 150 KB` zero-Python autonomous native compiler (`x86-64`, `AArch64` ARM64, `Wasm 1.0`, full `WGSL` & `CUDA`, formal interval proofs, bit-for-bit Merkle hash parity), a live transactional semantic graph workspace (`22` MCP tools), zero-wildcard operand-typed taint-aware GBNF, CEGIS `?const` synthesis, early UNSAT pruning, and 25-task multi-domain empirical evals (`100%` anti-slop capture, `100% pass@2`).
+AXIOM-0 is an experimental domain-specific language (DSL) and intermediate representation (IR) for contract-checked Static Single Assignment (SSA) capsules with structured `!AXIOM-DELTA` repair diagnostics, static epistemic taint annotations (`@infer`, `@extern`, `GATE`), scoped GBNF grammar generation, and a bounded linear-arena C11 runtime (`runtime/axiom_rt.h`).
+
+> **Pre-Release Remediation Notice (`AX-PLAN-001 v5.1`):**
+> This repository is in an active **9-phase adversarial remediation cycle (Phases 17–25)** targeting `v0.9.0-alpha`. Earlier GA release labels have been revoked following joint red-team auditing. Known open soundness, taint, cache, protocol, and backend-parity issues are tracked as executable regression tests in `tests/adversarial/test_p0_regression_matrix.py`.
+
+## Current Backend Maturity Status
+
+| Target | Maturity in `0.9.0-alpha` | Notes |
+| :--- | :--- | :--- |
+| **C11 (`codegen_c.py` + `axiom_rt.h`)** | **Primary Reference Runtime** | Checked 64-bit two's-complement arithmetic, bounded linear arena, POSIX `pthreads` structured concurrency. |
+| **`x86_64` Direct ELF64 (`codegen_x86_64.py`)** | **Active Scalar Subset** | Supports up to 6 scalar parameters and local `@node` calls; differential oracle parity scheduled in Phase 23. |
+| **WebAssembly 1.0 (`codegen_wasm.py` + `wasm_vm.py`)** | **Under Remediation (Phase 23)** | Validates and executes on `AxiomWasmVM`, but `Int64` overflow currently wraps modulo `2^64` instead of trapping `1005`. |
+| **`axiom-native` (`native/axiom_native.c`)** | **Experimental Subset Compiler** | Standalone C11 binary (`< 150 KB` stripped, dynamically linked against libc) covering a 22-opcode scalar subset with interval checking (not full SMT); memory/soundness hardening scheduled in Phase 22. |
+| **`aarch64`, `wgsl`, `cuda` (`axiomc/experimental/`)** | **Quarantined Prototypes** | Gated behind `--experimental-target` (`experimental_ack=true` in MCP). Not executed on ARM64/WebGPU/CUDA hardware in CI. |
+
+## Explicit Out of Scope for the `0.9.x` Series
+
+1. **Not a Replacement for Python, Rust, or C++:** AXIOM-0 is designed strictly for small, contract-critical capsules (policy checks, bounded arithmetic/fixed-point kernels, FFI/LLM boundary validation) — not general software engineering (CRUD, web servers, general CLIs, complex parsers, or ETL).
+2. **No Interactive Debugger, No REPL, No Broad Standard Library, No Ambient I/O:** All external I/O occurs in the host application across explicit `@extern` / `@cap` handlers.
+3. **Side-Channel Boundaries:** Physical and microarchitectural side channels (execution timing, CPU cache timing, power) and host-observable termination/error codes are outside the `0.9.x` threat model (see `spec/SPEC_v0.9_Semantic_Draft.md` Section 4.3).
+4. **Evaluation Harnesses (`evals/`):** `evals/run_evals.py` and `evals/run_live_llm_evals.py --backend simulated` are **deterministic internal compiler fault-injection checks using hand-written fixture pairs without live LLM calls**. Live multi-LLM evaluations with real BPE token accounting and executed Python/Rust baselines are deferred to pre-registered Phase 25 (`AX-EVAL-PROTO-001`).
+
+## Quickstart
+
+```bash
+pip install -e ".[smt]"
+./axiom check examples/numeric_fuel_domains/finance_settlement.ax
+./axiom run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00
+python3 -B -m unittest discover -s tests -p "test_*.py" -v
+```
diff -ruN v2.0.0-quarantined-baseline/RELEASE_CHECKLIST_v0.1.0-alpha.md wt_phase17/RELEASE_CHECKLIST_v0.1.0-alpha.md
--- v2.0.0-quarantined-baseline/RELEASE_CHECKLIST_v0.1.0-alpha.md   2026-12-13 01:53:39.138132155 +0000
+++ wt_phase17/RELEASE_CHECKLIST_v0.1.0-alpha.md    1970-01-01 00:00:00.000000000 +0000
@@ -1,7 +0,0 @@
-# AXIOM-0 Public Release Checklist (`v0.1.0-alpha` / `v0.7.0`)
-
-- [x] **Core Completeness:** 24-Opcode Frozen ISA, Algebraic `Record`/`Union`/`Enum` + Exhaustive `MATCH`, safe UTF-8 `ax_str_t`, `@type RULE:` SMT injection, Compositional `@node -> @node`, `z3.Solver()` + HiGHS exact Euclidean `DIV`, executable `.smt2`, Canonical Normal Form `L0`, `TEST:` vectors, `ProofTier`, and `@equiv`.
-- [x] **AI-Native DX:** Persistent `axiom mcp` (`< 5 ms` warm), `axiom lsp`, bidirectional `L2 <-> L0` (`decode_l2_stream`), Type-Directed Scoped `GBNF` (`axiom grammar --scoped`), and Semantic Merkle Index (`axiom query`).
-- [x] **Empirical Anti-Slop Evals:** `evals/run_evals.py` 10/10 static slop capture (100% vs 20% Rust vs 0% Python), 100% `pass@2`, 100% Zero-GC C11 build.
-- [x] **Security & Sanitizers:** 44/44 automated tests green, 0 warnings, 0 `ASan`/`UBSan` errors, 100% English repository audit.
-- [x] **Licensing & CI/CD:** Dual Apache-2.0 / MIT, PEP-427 out-of-tree wheel verified, Multi-OS GitHub Actions (`ci.yml`, `docs.yml`, `release.yml`).
diff -ruN v2.0.0-quarantined-baseline/RELEASE_CHECKLIST_v2.0.0.md wt_phase17/RELEASE_CHECKLIST_v2.0.0.md
--- v2.0.0-quarantined-baseline/RELEASE_CHECKLIST_v2.0.0.md 2026-12-13 01:53:39.138314925 +0000
+++ wt_phase17/RELEASE_CHECKLIST_v2.0.0.md  1970-01-01 00:00:00.000000000 +0000
@@ -1,7 +0,0 @@
-# AXIOM-0 `v2.0.0 GA` (`AX-V2`) Open-Source Release Checklist
-
-- [x] **16/16 Phases Completed End-to-End** (`v0.1.0` through `v2.0.0 GA`, Gaps 1–23 closed).
-- [x] **Pure Binary `L0 v2` (`AX0\x02`):** Zero embedded L1 ASCII text, 100% Merkle-verified round-trip across Python and C11 `axiom-native`.
-- [x] **Autonomous Native Compiler (`axiom-native 2.0.0`):** Zero Python / zero GCC runtime, stripped `< 150 KB`, `< 5 ms` cold startup, bit-for-bit Merkle hash parity, C11 formal interval verifier, direct `x86-64` + `AArch64` ELF64, Wasm 1.0, full `WGSL` + `CUDA`.
-- [x] **AI-First DX:** Persistent `axiom mcp` (**22 tools** incl. live transactional graph workspace, `axiom_step_check`, `axiom_synth`, `axiom_infer_gbnf`, `axiom_build_aarch64`), zero-wildcard operand-typed & taint-aware GBNF, `!AXIOM-DELTA v0.2` (`FAULT_SLICE:` + `PINNED_TEST:`), zero-overhead `!AXIOM-TRAP-TRACE v0.1`.
-- [x] **Empirical Validation:** **116/116** automated tests green, 0 warnings `-Werror`, 0 `ASan`/`UBSan`/`LSan` leaks, **25/25** multi-domain `AX-EVAL-002` capture & `pass@2 = 100%`, 100% English repository audit, dual Apache-2.0 / MIT.
diff -ruN v2.0.0-quarantined-baseline/REMEDIATION_STATUS_v0.9.0-alpha.md wt_phase17/REMEDIATION_STATUS_v0.9.0-alpha.md
--- v2.0.0-quarantined-baseline/REMEDIATION_STATUS_v0.9.0-alpha.md  1970-01-01 00:00:00.000000000 +0000
+++ wt_phase17/REMEDIATION_STATUS_v0.9.0-alpha.md   2026-12-13 01:55:37.834251196 +0000
@@ -0,0 +1,13 @@
+# AXIOM-0 `v0.9.0-alpha` Adversarial Remediation Checklist (`AX-PLAN-001 v5.1`)
+
+Public release is **blocked** until Phases 17 through 25 are completed and externally re-audited (`CLOSED_VERIFIED`):
+
+- [x] **Phase 17 (`AX-TRUTH` — `READY_FOR_REAUDIT`):** Revoke `v2.0.0 GA` label -> `0.9.0-alpha` (`0.9.0a0`), publish normative semantic oracle `spec/SPEC_v0.9_Semantic_Draft.md`, move `aarch64`/`wgsl`/`cuda` to `axiomc/experimental/` behind `--experimental-target`, fix `tel = {0}` and `chmod +x axiom`, enable real `-fsanitize=address,undefined -Werror` in CI, and freeze `tests/adversarial/test_p0_regression_matrix.py`.
+- [ ] **Phase 18 (`AX-PARSE-SAFE`):** Adopt named SSA registers, remove `L2` surface format, eliminate `sympy.sympify` (`RT-01` RCE/DoS), enforce balanced operand brackets (`RT-02`), and validate complete symbol tables post-L1/L0.
+- [ ] **Phase 19 (`AX-SOUND-SMT`):** Mandatory `z3-solver`, bit-precise `QF_BV` `BitVec(64)`/`BitVec(128)` overflow obligations, `UNKNOWN_TIMEOUT` fail-closed, `DECREASES:` termination ranking, non-vacuity checks, disjoint tier verdicts, and mandatory verification before `emit-*`.
+- [ ] **Phase 20 (`AX-TAINT-CAP`):** Interprocedural taint tracking, Architect-signed `policy.axpolicy.json` governing `@cap` and `GATE`, `!AXIOM-DECLASSIFY-AUDIT`, fail-closed missing `cap_handler`, and `PC-Taint` implicit-flow blocking.
+- [ ] **Phase 21 (`AX-MERKLE-SEC`):** `AX0\x03` (`#h3_<32hex>`) 256-bit transitive Merkle-DAG with explicit legacy rejection, private `0700` `O_NOFOLLOW` HMAC cache, and `Ed25519`-signed transitive Registry packages.
+- [ ] **Phase 22 (`AX-NATIVE-SAFE`):** Published `native-subset-matrix.md` with explicit `rc=2` rejection outside subset, dynamic buffers, saturating `__int128` intervals (`RT-03`), recursion depth cap (`RT-05`), and CI `ASan`/`UBSan` fuzzing.
+- [ ] **Phase 23 (`AX-BACKEND-PARITY`):** Checked `Int64`/`DDIV` overflow guards in Wasm and `x86_64`, strict argument arity checks, and 4-way differential fuzzing against `semantic_oracle.py`.
+- [ ] **Phase 24 (`AX-PROTO-ZERO-TRUST`):** `!AXIOM-MSG` over mTLS 1.3, asymmetric `Ed25519` `axucan2.` with `jti` anti-replay, signed `.axtape.json`, and `axiom mcp` `Ed25519` role separation (`architect` vs `worker`) + `dir_fd`/`O_NOFOLLOW` path confinement.
+- [ ] **Phase 25 (`AX-EVAL-REAL`):** Frozen `spec/SPEC_v0.9.md`, auto-generated `AXIOM_PRIMER.txt`, pre-registered `AX-EVAL-PROTO-001` with independent held-out tasks, real multi-seed LLM runs vs executed `python3`/`rustc`, real BPE token accounting, and raw JSONL logs.
diff -ruN v2.0.0-quarantined-baseline/SECURITY.md wt_phase17/SECURITY.md
--- v2.0.0-quarantined-baseline/SECURITY.md 2026-12-13 01:53:39.138479325 +0000
+++ wt_phase17/SECURITY.md  2026-12-13 01:55:37.834797676 +0000
@@ -1,3 +1,5 @@
-# Security Policy
+# Security Policy (`0.9.0-alpha` Research Preview)

-AXIOM-0 enforces zero C11 injection, ASan/UBSan-verified Zero-GC arenas & UTF-8 `ax_str_t`, transitive epistemic taint isolation, exhaustive `MATCH`, acyclic `@node` DAGs, fail-closed Z3/HiGHS SMT proofs, and scoped GBNF capability locking.
+AXIOM-0 `0.9.0-alpha` is an experimental research preview undergoing active post-audit remediation (`AX-PLAN-001 v5.1`, Phases 17–25).
+Do **not** expose `axiom mcp`, `AxiomWorkerNodeServer` (`!AXIOM-MSG`), `AxiomRegistryHTTPServer`, or untrusted `.ax`/`.l0` inputs to untrusted networks or multi-tenant hosts until Phases 18–24 are marked `CLOSED_VERIFIED`.
+All known red-team P0 findings are tracked as executable tests in `tests/adversarial/test_p0_regression_matrix.py`.
diff -ruN v2.0.0-quarantined-baseline/axiomc/__init__.py wt_phase17/axiomc/__init__.py
--- v2.0.0-quarantined-baseline/axiomc/__init__.py  2026-12-13 01:53:39.138832885 +0000
+++ wt_phase17/axiomc/__init__.py   2026-12-13 01:53:39.264225138 +0000
@@ -1,2 +1,3 @@
-"""AXIOM-0 AI-Native Language Toolchain (v2.0.0 GA — AX-V2: Pure Binary L0 v2, Native Formal/ARM64/GPU Parity & 25-Task Multi-Domain Evals)."""
-__version__ = "2.0.0"
+"""AXIOM-0 Experimental Research Toolchain (0.9.0-alpha / PEP-440 0.9.0a0 — Remediation Cycle)."""
+__version__ = "0.9.0a0"
+__release_stage__ = "0.9.0-alpha (Research Preview)"
diff -ruN v2.0.0-quarantined-baseline/axiomc/cli.py wt_phase17/axiomc/cli.py
--- v2.0.0-quarantined-baseline/axiomc/cli.py   2026-12-13 01:53:39.139379425 +0000
+++ wt_phase17/axiomc/cli.py    2026-12-13 01:53:39.267085857 +0000
@@ -3,9 +3,9 @@
 from typing import List, Optional
 from . import __version__
 from .codegen_c import _c_ident, generate_c11_module
-from .codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
+from .experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
 from .codegen_wasm import emit_wit, generate_wasm_module
-from .codegen_aarch64 import generate_aarch64_elf
+from .experimental.codegen_aarch64 import generate_aarch64_elf
 from .codegen_x86_64 import generate_x86_64_elf
 from .wasm_vm import AxiomWasmVM
 from .gbnf_gen import generate_scoped_gbnf
@@ -75,7 +75,7 @@
         "        char* endp = NULL; long long v = strtoll(argv[i], &endp, 10);",
         "        if (endp != argv[i] && *endp == '\\0' && int_idx < 16) { int_args[int_idx++] = (int64_t)v; } else { str_arg = argv[i]; }",
         "    }",
-        "    ax_telemetry_t tel; ax_res_t res = ax_ok(0); uint64_t total_ns = 0;",
+        "    ax_telemetry_t tel = {0}; ax_res_t res = ax_ok(0); uint64_t total_ns = 0;",
         "    for (int r = 0; r < repeat_n; ++r) {",
         f"        res = {fn_c}(int_args, str_arg, ax_default_standalone_infer, NULL, &tel); total_ns += tel.elapsed_ns;",
         "    }",
@@ -115,10 +115,10 @@
     p_emc = sub.add_parser("emit-c"); p_emc.add_argument("file")
     p_wat = sub.add_parser("emit-wat"); p_wat.add_argument("file")
     p_wit = sub.add_parser("emit-wit"); p_wit.add_argument("file")
-    p_wgsl = sub.add_parser("emit-wgsl"); p_wgsl.add_argument("file")
-    p_cuda = sub.add_parser("emit-cuda"); p_cuda.add_argument("file")
+    p_wgsl = sub.add_parser("emit-wgsl"); p_wgsl.add_argument("file"); p_wgsl.add_argument("--experimental-target", action="store_true")
+    p_cuda = sub.add_parser("emit-cuda"); p_cuda.add_argument("file"); p_cuda.add_argument("--experimental-target", action="store_true")
     p_bc = sub.add_parser("build-compiler"); p_bc.add_argument("-o", "--output", default="axiom-native"); p_bc.add_argument("--strip", action="store_true")
-    p_bld = sub.add_parser("build"); p_bld.add_argument("file"); p_bld.add_argument("-o", "--output", default=None); p_bld.add_argument("--target", choices=["c11", "wasm", "x86_64", "aarch64", "wgsl", "cuda"], default="c11"); p_bld.add_argument("--registry", default=None)
+    p_bld = sub.add_parser("build"); p_bld.add_argument("file"); p_bld.add_argument("-o", "--output", default=None); p_bld.add_argument("--target", choices=["c11", "wasm", "x86_64", "aarch64", "wgsl", "cuda"], default="c11"); p_bld.add_argument("--experimental-target", action="store_true"); p_bld.add_argument("--registry", default=None)
     p_run = sub.add_parser("run"); p_run.add_argument("file"); p_run.add_argument("--node", default=None); p_run.add_argument("--ints", default=""); p_run.add_argument("--str", default=""); p_run.add_argument("--target", choices=["c11", "wasm"], default="c11"); p_run.add_argument("--registry", default=None)
     p_lens = sub.add_parser("lens"); p_lens.add_argument("file"); p_lens.add_argument("--contracts-only", action="store_true"); p_lens.add_argument("--reanchor", default=None)
     p_tr = sub.add_parser("transcode"); p_tr.add_argument("file"); p_tr.add_argument("--to", choices=["l0", "l0v2", "l1", "l2"], required=True)
@@ -260,8 +260,14 @@
     elif args.cmd == "emit-c": print(generate_c11_module(parse_l1(src), runtime_header=get_runtime_header_path()))
     elif args.cmd == "emit-wat": print(generate_wasm_module(parse_l1(src)).wat_text)
     elif args.cmd == "emit-wit": print(emit_wit(parse_l1(src)))
-    elif args.cmd == "emit-wgsl": print(emit_wgsl_kernel(parse_l1(src)).source_code)
-    elif args.cmd == "emit-cuda": print(emit_cuda_kernel(parse_l1(src)).source_code)
+    elif args.cmd == "emit-wgsl":
+        if not args.experimental_target:
+            print("EXPERIMENTAL TARGET GATE: `wgsl` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
+        print(emit_wgsl_kernel(parse_l1(src)).source_code)
+    elif args.cmd == "emit-cuda":
+        if not args.experimental_target:
+            print("EXPERIMENTAL TARGET GATE: `cuda` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
+        print(emit_cuda_kernel(parse_l1(src)).source_code)
     elif args.cmd == "build":
         prog = _load_program(src, registry_dir=args.registry)
         if args.target == "wasm":
@@ -278,6 +284,8 @@
             os.chmod(out_p, 0o755)
             print(f"X86-64 ELF64 BUILT DIRECTLY ✓  binary={out_p} ({len(xart.elf_bytes)} bytes, code={xart.code_size_bytes} B, zero-gcc/zero-ld)")
         elif args.target == "aarch64":
+            if not args.experimental_target:
+                print("EXPERIMENTAL TARGET GATE: `aarch64` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
             if check_source(emit_l1(prog), as_json=False) != 0: return 1
             aart = generate_aarch64_elf(prog)
             out_p = args.output or (os.path.splitext(args.file)[0] + ".aarch64")
@@ -285,6 +293,8 @@
             os.chmod(out_p, 0o755)
             print(f"AARCH64 ELF64 BUILT DIRECTLY ✓  binary={out_p} ({len(aart.elf_bytes)} bytes, insns={aart.instruction_count}, zero-gcc/zero-ld)")
         elif args.target in ("wgsl", "cuda"):
+            if not args.experimental_target:
+                print(f"EXPERIMENTAL TARGET GATE: `{args.target}` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
             if check_source(emit_l1(prog), as_json=False) != 0: return 1
             gart = emit_wgsl_kernel(prog) if args.target == "wgsl" else emit_cuda_kernel(prog)
             ext_s = ".wgsl" if args.target == "wgsl" else ".cu"
diff -ruN v2.0.0-quarantined-baseline/axiomc/codegen_aarch64.py wt_phase17/axiomc/codegen_aarch64.py
--- v2.0.0-quarantined-baseline/axiomc/codegen_aarch64.py   2026-12-13 01:53:39.139694135 +0000
+++ wt_phase17/axiomc/codegen_aarch64.py    1970-01-01 00:00:00.000000000 +0000
@@ -1,475 +0,0 @@
-"""
-Direct Zero-Toolchain Linux AArch64 (ARM64) Machine-Code & ELF64 Binary Emitter
-(`axiomc/codegen_aarch64.py` — Phase 16 v2.0.0 GA — AX-V2).
-
-Zero external dependencies: NO gcc, NO clang, NO aarch64-linux-gnu-as, NO ld!
-Compiles verified AXIOM-0 AST directly into fixed-width 32-bit ARM64 (AArch64)
-machine instructions wrapped in a static Linux ELF64 executable (`EM_AARCH64 = 183`,
-`PT_LOAD` RX at `0x400000`, `e_entry = 0x400078`) with AAPCS64 stack frames,
-hardware fuel counter (`x19`), div-by-zero/guard/shift/fuel traps, and Linux ARM64
-`SVC #0` syscalls (`SYS_exit = 93`).
-"""
-import ast
-from dataclasses import dataclass
-import hashlib
-import re
-import struct
-from typing import Dict, List, Optional, Tuple
-
-from .ast_nodes import (
-    NodeDecl, ProgramAST, is_systems_type, parse_loop_args, parse_steps_budget, systems_bitwidth,
-)
-from .codegen_c import CodegenSecurityError, _c_ident
-from .multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints
-
-ELF_LOAD_VADDR = 0x400000
-ELF_HDR_SIZE = 64
-ELF_PHDR_SIZE = 56
-ELF_CODE_OFF = ELF_HDR_SIZE + ELF_PHDR_SIZE  # 120 bytes -> aligned to 4 bytes (0x78)
-EM_AARCH64 = 183
-
-AX_ERR_NONE = 0
-AX_ERR_GUARD_FAILED = 1001
-AX_ERR_ARITH_OVERFLOW = 1005
-AX_ERR_DIV_BY_ZERO = 1006
-AX_ERR_FUEL_EXHAUSTED = 1013
-AX_ERR_SHIFT_OOB = 1015
-
-
-@dataclass
-class AArch64BuildArtifact:
-    elf_bytes: bytes
-    sha256: str
-    entry_vaddr: int
-    code_size_bytes: int
-    instruction_count: int
-    exports: List[str]
-    disasm_summary: str
-
-
-class AArch64Assembler:
-    """Exact 32-bit fixed-width ARMv8-A (AArch64) instruction encoder with PC-relative label fixups."""
-
-    def __init__(self):
-        self.words: List[int] = []
-        self.labels: Dict[str, int] = {}
-        self.fixups: List[Tuple[int, str, str]] = []  # (word_idx, kind, label)
-        self.asm_lines: List[str] = []
-
-    def emit32(self, insn: int, note: str = "") -> None:
-        self.words.append(insn & 0xFFFFFFFF)
-        if note:
-            self.asm_lines.append(f"  {note}")
-
-    def label(self, name: str) -> None:
-        self.labels[name] = len(self.words)
-        self.asm_lines.append(f"{name}:")
-
-    # Core ARM64 encodings (ARM Architecture Reference Manual ARMv8-A)
-    def mov_r_r(self, rd: int, rm: int) -> None:
-        # ORR Xd, XZR, Xm  (0xAA0003E0 | (rm<<16) | rd)
-        self.emit32(0xAA0003E0 | ((rm & 31) << 16) | (rd & 31), f"mov x{rd}, x{rm}")
-
-    def mov_sp_to_x29(self) -> None:
-        # ADD x29, sp, #0  (0x910003FD)
-        self.emit32(0x910003FD, "mov x29, sp")
-
-    def mov_x29_to_sp(self) -> None:
-        # ADD sp, x29, #0  (0x910003BF)
-        self.emit32(0x910003BF, "mov sp, x29")
-
-    def mov_imm64(self, rd: int, val: int) -> None:
-        u = val & 0xFFFFFFFFFFFFFFFF
-        # MOVZ Xd, imm16, LSL #0  (0xD2800000 | (imm16<<5) | rd)
-        self.emit32(0xD2800000 | ((u & 0xFFFF) << 5) | (rd & 31), f"movz x{rd}, #{u & 0xFFFF}")
-        for hw in (1, 2, 3):
-            chunk = (u >> (16 * hw)) & 0xFFFF
-            if chunk:
-                # MOVK Xd, imm16, LSL #(hw*16)  (0xF2800000 | (hw<<21) | (chunk<<5) | rd)
-                self.emit32(0xF2800000 | (hw << 21) | (chunk << 5) | (rd & 31), f"movk x{rd}, #{chunk}, lsl #{hw * 16}")
-
-    def stp_pre_x29_x30(self) -> None:
-        # STP x29, x30, [sp, #-16]!  (0xA9BF7BFD)
-        self.emit32(0xA9BF7BFD, "stp x29, x30, [sp, #-16]!")
-
-    def ldp_post_x29_x30(self) -> None:
-        # LDP x29, x30, [sp], #16    (0xA8C17BFD)
-        self.emit32(0xA8C17BFD, "ldp x29, x30, [sp], #16")
-
-    def sub_sp_imm(self, imm12: int) -> None:
-        self.emit32(0xD10003FF | ((imm12 & 0xFFF) << 10), f"sub sp, sp, #{imm12}")
-
-    def add_sp_imm(self, imm12: int) -> None:
-        self.emit32(0x910003FF | ((imm12 & 0xFFF) << 10), f"add sp, sp, #{imm12}")
-
-    def push_x(self, rt: int) -> None:
-        # STR Xt, [sp, #-16]!  (0xF81F0FE0 | rt)
-        self.emit32(0xF81F0FE0 | (rt & 31), f"str x{rt}, [sp, #-16]!")
-
-    def pop_x(self, rt: int) -> None:
-        # LDR Xt, [sp], #16    (0xF84107E0 | rt)
-        self.emit32(0xF84107E0 | (rt & 31), f"ldr x{rt}, [sp], #16")
-
-    def stur_x29(self, rt: int, simm9: int) -> None:
-        # STUR Xt, [x29, #simm9]  (0xF80003A0 | ((simm9&0x1FF)<<12) | rt)
-        self.emit32(0xF80003A0 | ((simm9 & 0x1FF) << 12) | (rt & 31), f"stur x{rt}, [x29, #{simm9}]")
-
-    def ldur_x29(self, rt: int, simm9: int) -> None:
-        # LDUR Xt, [x29, #simm9]  (0xF84003A0 | ((simm9&0x1FF)<<12) | rt)
-        self.emit32(0xF84003A0 | ((simm9 & 0x1FF) << 12) | (rt & 31), f"ldur x{rt}, [x29, #{simm9}]")
-
-    def add_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0x8B000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"add x{rd}, x{rn}, x{rm}")
-
-    def adds_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0xAB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"adds x{rd}, x{rn}, x{rm}")
-
-    def sub_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0xCB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"sub x{rd}, x{rn}, x{rm}")
-
-    def subs_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0xEB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"subs x{rd}, x{rn}, x{rm}")
-
-    def sub_imm(self, rd: int, rn: int, imm12: int) -> None:
-        self.emit32(0xD1000000 | ((imm12 & 0xFFF) << 10) | ((rn & 31) << 5) | (rd & 31), f"sub x{rd}, x{rn}, #{imm12}")
-
-    def mul_r(self, rd: int, rn: int, rm: int) -> None:
-        # MADD Xd, Xn, Xm, XZR  (0x9B007C00)
-        self.emit32(0x9B007C00 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"mul x{rd}, x{rn}, x{rm}")
-
-    def sdiv_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0x9AC00C00 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"sdiv x{rd}, x{rn}, x{rm}")
-
-    def and_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0x8A000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"and x{rd}, x{rn}, x{rm}")
-
-    def orr_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0xAA000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"orr x{rd}, x{rn}, x{rm}")
-
-    def eor_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0xCA000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"eor x{rd}, x{rn}, x{rm}")
-
-    def mvn_r(self, rd: int, rm: int) -> None:
-        self.emit32(0xAA2003E0 | ((rm & 31) << 16) | (rd & 31), f"mvn x{rd}, x{rm}")
-
-    def lslv_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0x9AC02000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"lslv x{rd}, x{rn}, x{rm}")
-
-    def lsrv_r(self, rd: int, rn: int, rm: int) -> None:
-        self.emit32(0x9AC02400 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"lsrv x{rd}, x{rn}, x{rm}")
-
-    def cmp_r(self, rn: int, rm: int) -> None:
-        self.subs_r(31, rn, rm)
-
-    def cset(self, rd: int, cond: str) -> None:
-        # CSET Xd, cond  == CSINC Xd, XZR, XZR, invert(cond)
-        inv = {"eq": 1, "ne": 0, "lt": 10, "ge": 11, "le": 12, "gt": 13}[cond]
-        self.emit32(0x9A9F07E0 | (inv << 12) | (rd & 31), f"cset x{rd}, {cond}")
-
-    def csel(self, rd: int, rn: int, rm: int, cond: str) -> None:
-        cc = {"eq": 0, "ne": 1, "ge": 10, "lt": 11, "gt": 12, "le": 13}[cond]
-        self.emit32(0x9A800000 | ((rm & 31) << 16) | (cc << 12) | ((rn & 31) << 5) | (rd & 31), f"csel x{rd}, x{rn}, x{rm}, {cond}")
-
-    def b(self, target: str) -> None:
-        self.fixups.append((len(self.words), "b26", target))
-        self.emit32(0x14000000, f"b {target}")
-
-    def bl(self, target: str) -> None:
-        self.fixups.append((len(self.words), "bl26", target))
-        self.emit32(0x94000000, f"bl {target}")
-
-    def b_cond(self, cond: str, target: str) -> None:
-        cc = {"eq": 0, "ne": 1, "hs": 2, "lo": 3, "vs": 6, "vc": 7, "ge": 10, "lt": 11, "gt": 12, "le": 13}[cond]
-        self.fixups.append((len(self.words), f"b19:{cc}", target))
-        self.emit32(0x54000000 | cc, f"b.{cond} {target}")
-
-    def cbz(self, rt: int, target: str) -> None:
-        self.fixups.append((len(self.words), f"cbz:{rt}", target))
-        self.emit32(0xB4000000 | (rt & 31), f"cbz x{rt}, {target}")
-
-    def cbnz(self, rt: int, target: str) -> None:
-        self.fixups.append((len(self.words), f"cbnz:{rt}", target))
-        self.emit32(0xB5000000 | (rt & 31), f"cbnz x{rt}, {target}")
-
-    def ret(self) -> None:
-        self.emit32(0xD65F03C0, "ret")
-
-    def svc0(self) -> None:
-        self.emit32(0xD4000001, "svc #0")
-
-    def finalize(self) -> bytes:
-        for widx, kind, tgt in self.fixups:
-            if tgt not in self.labels:
-                raise CodegenSecurityError(f"Unresolved AArch64 label '{tgt}'")
-            rel = self.labels[tgt] - widx
-            if kind in ("b26", "bl26"):
-                base = 0x14000000 if kind == "b26" else 0x94000000
-                self.words[widx] = base | (rel & 0x03FFFFFF)
-            elif kind.startswith("b19:"):
-                cc = int(kind.split(":")[1])
-                self.words[widx] = 0x54000000 | ((rel & 0x7FFFF) << 5) | cc
-            elif kind.startswith("cbz:"):
-                rt = int(kind.split(":")[1])
-                self.words[widx] = 0xB4000000 | ((rel & 0x7FFFF) << 5) | (rt & 31)
-            elif kind.startswith("cbnz:"):
-                rt = int(kind.split(":")[1])
-                self.words[widx] = 0xB5000000 | ((rel & 0x7FFFF) << 5) | (rt & 31)
-        return b"".join(struct.pack("<I", w) for w in self.words)
-
-
-def _build_aarch64_elf64_image(machine_code: bytes) -> bytes:
-    total_size = ELF_CODE_OFF + len(machine_code)
-    entry_vaddr = ELF_LOAD_VADDR + ELF_CODE_OFF
-    ehdr = struct.pack(
-        "<16sHHIQQQIHHHHHH",
-        b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 8,
-        2,              # ET_EXEC
-        EM_AARCH64,     # EM_AARCH64 (183)
-        1,              # EV_CURRENT
-        entry_vaddr,    # e_entry (0x400078, 4-byte aligned!)
-        ELF_HDR_SIZE,   # e_phoff
-        0, 0,
-        ELF_HDR_SIZE, ELF_PHDR_SIZE, 1,
-        0, 0, 0,
-    )
-    phdr = struct.pack(
-        "<IIQQQQQQ",
-        1, 5, 0, ELF_LOAD_VADDR, ELF_LOAD_VADDR, total_size, total_size, 0x1000,
-    )
-    return ehdr + phdr + machine_code
-
-
-def generate_aarch64_elf(prog: ProgramAST) -> AArch64BuildArtifact:
-    """Compiles a verified AXIOM-0 `ProgramAST` directly to a static Linux AArch64 (ARM64) ELF64 binary."""
-    if not prog.nodes:
-        raise CodegenSecurityError("Cannot emit AArch64 ELF for program with 0 @nodes")
-
-    a = AArch64Assembler()
-    node_map = {n.name: n for n in prog.nodes}
-    entry_node = prog.nodes[0]
-    entry_params = [(pn, pt) for pn, pt in entry_node.inputs if "@cap" not in pt and "Str" not in pt]
-    if len(entry_params) > 6:
-        raise CodegenSecurityError("AArch64 direct backend supports up to 6 scalar parameters")
-
-    # _start: zero-initialize arg regs x0..x5, initialize hardware fuel in x19, BL entry, SYS_exit(93)
-    a.label("_start")
-    for i in range(len(entry_params)):
-        a.mov_imm64(i, 0)
-    a.mov_imm64(19, parse_steps_budget(entry_node.budget) or 0)
-    a.bl(f"fn_{_c_ident(entry_node.name)}")
-    # Exit code = (x1 == 0 ? 0 : 1) via Linux ARM64 SYS_exit (x8 = 93, x0 = status)
-    a.mov_imm64(2, 0)
-    a.cmp_r(1, 2)
-    a.cset(0, "ne")
-    a.mov_imm64(8, 93)
-    a.svc0()
-
-    lbl_n = [0]
-    def fresh(pfx: str) -> str:
-        lbl_n[0] += 1
-        return f".L_{pfx}_{lbl_n[0]}"
-
-    for node in prog.nodes:
-        _compile_node_aarch64(a, node, prog.profile, node_map, fresh)
-
-    code = a.finalize()
-    elf = _build_aarch64_elf64_image(code)
-    return AArch64BuildArtifact(
-        elf_bytes=elf,
-        sha256=hashlib.sha256(elf).hexdigest(),
-        entry_vaddr=ELF_LOAD_VADDR + ELF_CODE_OFF,
-        code_size_bytes=len(code),
-        instruction_count=len(a.words),
-        exports=[_c_ident(n.name) for n in prog.nodes],
-        disasm_summary="\n".join(a.asm_lines[:120]),
-    )
-
-
-def _compile_node_aarch64(a: AArch64Assembler, node: NodeDecl, profile: str, node_map: Dict[str, NodeDecl], fresh) -> None:
-    """
-    AAPCS64 calling convention:
-      Inputs: x0..x5, x19 = fuel remaining.
-      Outputs: x0 = return value (int64), x1 = err_code (0 == OK).
-    """
-    fn = f"fn_{_c_ident(node.name)}"
-    lbl_ok, lbl_err = f"{fn}_ok", f"{fn}_err"
-    dec_scale = get_node_decimal_scale(node) if profile == "@finance" else 0
-    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
-    out_bw = systems_bitwidth(node.out_type) if is_systems_type(node.out_type) else 64
-    out_mask = ((1 << out_bw) - 1) if out_bw < 64 else None
-
-    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
-    slots: Dict[str, int] = {}
-    nxt = [1]
-    def slot_of(name: str) -> int:
-        if name not in slots:
-            slots[name] = -8 * nxt[0]; nxt[0] += 1
-        return slots[name]
-
-    for pn, _ in params: slot_of(pn)
-    for ins in node.body:
-        slot_of(ins.reg)
-        if ins.op == "LOOP":
-            lp = parse_loop_args(ins.args)
-            if lp:
-                for vn, _ in lp.inits:
-                    slot_of(f"__lp_{ins.reg}_{vn}"); slot_of(f"__lpn_{ins.reg}_{vn}")
-
-    frame = min(240, ((nxt[0] + 4) * 8 + 15) & ~15)
-    a.label(fn)
-    a.stp_pre_x29_x30()
-    a.mov_sp_to_x29()
-    if frame > 0:
-        a.sub_sp_imm(frame)
-
-    for i, (pn, pt) in enumerate(params):
-        if is_systems_type(pt) and pt.split("<", 1)[0].strip() != "Bytes":
-            pw = systems_bitwidth(pt)
-            if pw < 64:
-                a.mov_imm64(9, (1 << pw) - 1); a.and_r(i, i, 9)
-        a.stur_x29(i, slots[pn])
-
-    def emit_trap(code: int) -> None:
-        a.mov_imm64(0, 0); a.mov_imm64(1, code); a.b(lbl_err)
-
-    def emit_expr(expr: str, env_s: Dict[str, int]) -> None:
-        s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if dec_scale > 0 else expr.strip()
-        py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))))
-        smap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env_s.items()}
-        tree = ast.parse(py_s, mode="eval").body
-
-        def ev(nd: ast.AST) -> None:
-            if isinstance(nd, ast.Constant) and isinstance(nd.value, (int, bool)):
-                a.mov_imm64(0, int(nd.value)); return
-            if isinstance(nd, ast.Name):
-                if nd.id in ("True", "False"): a.mov_imm64(0, 1 if nd.id == "True" else 0); return
-                a.ldur_x29(0, smap[nd.id]); return
-            if isinstance(nd, ast.UnaryOp):
-                ev(nd.operand)
-                if isinstance(nd.op, ast.USub): a.mov_imm64(9, 0); a.subs_r(0, 9, 0); return
-                if isinstance(nd.op, ast.Invert): a.mvn_r(0, 0); return
-                if isinstance(nd.op, ast.Not): a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "eq"); return
-                return
-            if isinstance(nd, ast.BinOp):
-                ev(nd.left); a.push_x(0)
-                ev(nd.right); a.mov_r_r(1, 0); a.pop_x(0)
-                if isinstance(nd.op, ast.Add): a.adds_r(0, 0, 1)
-                elif isinstance(nd.op, ast.Sub): a.subs_r(0, 0, 1)
-                elif isinstance(nd.op, ast.Mult): a.mul_r(0, 0, 1)
-                elif isinstance(nd.op, ast.BitAnd): a.and_r(0, 0, 1)
-                elif isinstance(nd.op, ast.BitOr): a.orr_r(0, 0, 1)
-                elif isinstance(nd.op, ast.BitXor): a.eor_r(0, 0, 1)
-                return
-            if isinstance(nd, ast.BoolOp):
-                is_and = isinstance(nd.op, ast.And)
-                l_end = fresh("bend")
-                ev(nd.values[0]); a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "ne")
-                for v in nd.values[1:]:
-                    if is_and: a.cbz(0, l_end)
-                    else: a.cbnz(0, l_end)
-                    ev(v); a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "ne")
-                a.label(l_end); return
-            if isinstance(nd, ast.Compare):
-                cm = {ast.Eq: "eq", ast.NotEq: "ne", ast.Lt: "lt", ast.LtE: "le", ast.Gt: "gt", ast.GtE: "ge"}
-                ev(nd.left); a.push_x(0); ev(nd.comparators[0]); a.mov_r_r(1, 0); a.pop_x(0)
-                a.cmp_r(0, 1); a.cset(0, cm[type(nd.ops[0])]); return
-            if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("max", "min"):
-                ev(nd.args[0]); a.push_x(0); ev(nd.args[1]); a.mov_r_r(1, 0); a.pop_x(0)
-                a.cmp_r(0, 1); a.csel(0, 0, 1, "gt" if nd.func.id == "max" else "lt"); return
-            raise CodegenSecurityError(f"Unsupported AArch64 AST node: {type(nd).__name__}")
-
-        ev(tree)
-
-    for ins in node.body:
-        op, args, ds = ins.op, ins.args.strip(), slots[ins.reg]
-        if op in ("CONST", "VAL"):
-            emit_expr(args, slots)
-            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
-            a.stur_x29(0, ds)
-        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
-            if op in ("ADD", "DADD"):
-                a.adds_r(0, 0, 1)
-                if profile != "@systems":
-                    lok = fresh("aok"); a.b_cond("vc", lok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(lok)
-            elif op in ("SUB", "DSUB"):
-                a.subs_r(0, 0, 1)
-                if profile != "@systems":
-                    lok = fresh("sok"); a.b_cond("vc", lok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(lok)
-            else:
-                a.mul_r(0, 0, 1)
-            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
-            a.stur_x29(0, ds)
-        elif op == "DMUL":
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
-            a.mul_r(0, 0, 1); a.mov_imm64(1, dec_factor); a.sdiv_r(0, 0, 1); a.stur_x29(0, ds)
-        elif op in ("DIV", "DDIV"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            emit_expr(ps[0], slots)
-            if op == "DDIV": a.mov_imm64(9, dec_factor); a.mul_r(0, 0, 9)
-            a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
-            lnz = fresh("dnz"); a.cbnz(1, lnz); emit_trap(AX_ERR_DIV_BY_ZERO); a.label(lnz)
-            a.sdiv_r(0, 0, 1); a.stur_x29(0, ds)
-        elif op in ("BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"):
-            ps = [p.strip() for p in args.strip("[]").split(",") if p.strip()]
-            if op == "BNOT": emit_expr(ps[0], slots); a.mvn_r(0, 0)
-            else:
-                emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
-                if op == "BAND": a.and_r(0, 0, 1)
-                elif op == "BOR": a.orr_r(0, 0, 1)
-                elif op == "BXOR": a.eor_r(0, 0, 1)
-                else:
-                    lsok = fresh("shok"); a.mov_imm64(9, out_bw); a.cmp_r(1, 9); a.b_cond("lo", lsok); emit_trap(AX_ERR_SHIFT_OOB); a.label(lsok)
-                    if op == "SHL": a.lslv_r(0, 0, 1)
-                    else: a.lsrv_r(0, 0, 1)
-            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
-            a.stur_x29(0, ds)
-        elif op == "GUARD":
-            cond_s = args.split("ELSE", 1)[0].strip()
-            emit_expr(cond_s, slots); lpass = fresh("gok"); a.cbnz(0, lpass); emit_trap(AX_ERR_GUARD_FAILED); a.label(lpass)
-            a.mov_imm64(0, 1); a.stur_x29(0, ds)
-        elif op == "LOOP":
-            lp = parse_loop_args(args)
-            lenv = dict(slots)
-            for vn, vi in lp.inits:
-                sl = slots[f"__lp_{ins.reg}_{vn}"]; lenv[vn] = sl
-                emit_expr(vi, slots); a.stur_x29(0, sl)
-            lh, le = fresh("lh"), fresh("le")
-            a.label(lh)
-            emit_expr(lp.cond, lenv); a.cbz(0, le)
-            lfok = fresh("fok"); a.cbnz(19, lfok); emit_trap(AX_ERR_FUEL_EXHAUSTED); a.label(lfok)
-            a.sub_imm(19, 19, 1)
-            for vn, vnxt in lp.steps:
-                emit_expr(vnxt, lenv); a.stur_x29(0, slots[f"__lpn_{ins.reg}_{vn}"])
-            for vn, _ in lp.steps:
-                a.ldur_x29(0, slots[f"__lpn_{ins.reg}_{vn}"]); a.stur_x29(0, lenv[vn])
-            a.b(lh)
-            a.label(le)
-            emit_expr(lp.yield_expr, lenv); a.stur_x29(0, ds)
-        elif op == "CALL":
-            tgt = args.split()[0]
-            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
-            ral = [x.strip() for x in inner.split(",") if x.strip()]
-            for x in ral: emit_expr(x, slots); a.push_x(0)
-            for i in range(len(ral) - 1, -1, -1): a.pop_x(i)
-            a.bl(f"fn_{_c_ident(tgt)}")
-            lcok = fresh("cok"); a.cbz(1, lcok); a.b(lbl_err); a.label(lcok)
-            a.stur_x29(0, ds)
-        else:
-            raise CodegenSecurityError(f"Opcode '{op}' not supported in AArch64 backend")
-
-    m_w = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", node.ret_expr.strip())
-    if m_w and m_w.group(1) in ("Err", "Rejected", "Escalated"):
-        emit_trap(AX_ERR_GUARD_FAILED)
-    else:
-        emit_expr(m_w.group(2).strip() if m_w else node.ret_expr.strip(), slots)
-        if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
-
-    a.label(lbl_ok)
-    a.mov_imm64(1, AX_ERR_NONE)
-    a.label(lbl_err)
-    a.mov_x29_to_sp()
-    a.ldp_post_x29_x30()
-    a.ret()
diff -ruN v2.0.0-quarantined-baseline/axiomc/codegen_gpu.py wt_phase17/axiomc/codegen_gpu.py
--- v2.0.0-quarantined-baseline/axiomc/codegen_gpu.py   2026-12-13 01:53:39.140505645 +0000
+++ wt_phase17/axiomc/codegen_gpu.py    1970-01-01 00:00:00.000000000 +0000
@@ -1,317 +0,0 @@
-"""
-Multi-Backend GPU Compute Kernel Generator (`WGSL` WebGPU + `CUDA` `.cu` — `axiomc/codegen_gpu.py` — Phase 12 v1.0.0).
-
-Lowers verified AXIOM-0 `@core`, `@tensor`, `@systems`, and `@finance` capsules into
-bounds-checked, zero-allocation data-parallel GPU compute kernels:
-  - WebGPU Shading Language (`.wgsl`, `@compute @workgroup_size(64)`)
-  - NVIDIA CUDA C++ (`.cu`, `extern "C" __global__ void`)
-Every emitted kernel preserves total-flow safety (division-by-zero guards, non-finite clamp,
-and fuel-bounded `Steps<=N` loop termination on every GPU thread!).
-"""
-import ast
-from dataclasses import dataclass
-import hashlib
-import re
-from typing import Dict, List, Tuple
-
-from .ast_nodes import (
-    NodeDecl, ProgramAST, is_systems_type, is_tensor_type,
-    parse_loop_args, parse_steps_budget, systems_bitwidth,
-)
-from .codegen_c import CodegenSecurityError, _c_ident
-from .ir import compute_node_merkle_hash
-from .multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints
-
-
-@dataclass
-class GPUKernelArtifact:
-    target: str  # "wgsl" | "cuda"
-    kernel_name: str
-    node_merkle_hash: str
-    source_code: str
-    sha256: str
-    workgroup_size: int
-    param_count: int
-
-
-def _gpu_expr(expr: str, vmap: Dict[str, str], is_fp: bool, target: str, dec_scale: int = 0) -> str:
-    s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if (dec_scale > 0 and not is_fp) else expr.strip()
-    if not s or any(ch in s for ch in (";", "/*", "*/", "#", "\\", '"', "'")):
-        raise CodegenSecurityError(f"Forbidden GPU token in '{s}'")
-    py_s = re.sub(
-        r"%([A-Za-z0-9_]+)", r"__AXR_\1",
-        re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))),
-    )
-    smap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in vmap.items()}
-    tree = ast.parse(py_s, mode="eval").body
-
-    def ev(nd: ast.AST) -> str:
-        if isinstance(nd, ast.Constant):
-            if isinstance(nd.value, bool): return "true" if nd.value else "false"
-            if isinstance(nd.value, (int, float)):
-                if is_fp:
-                    val = repr(float(nd.value))
-                    return f"f32({val})" if target == "wgsl" else f"((double){val})"
-                return f"{int(nd.value)}i" if target == "wgsl" else f"((long long){int(nd.value)}LL)"
-        if isinstance(nd, ast.Name):
-            if nd.id not in smap:
-                raise CodegenSecurityError(f"Unknown GPU symbol '{nd.id}' in '{expr}'")
-            return smap[nd.id]
-        if isinstance(nd, ast.UnaryOp):
-            if isinstance(nd.op, ast.USub): return f"(-({ev(nd.operand)}))"
-            if isinstance(nd.op, ast.UAdd): return ev(nd.operand)
-            if isinstance(nd.op, ast.Not): return f"(!({ev(nd.operand)}))"
-            if isinstance(nd.op, ast.Invert): return f"(~({ev(nd.operand)}))"
-        if isinstance(nd, ast.BinOp):
-            l, r = ev(nd.left), ev(nd.right)
-            bmap = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^"}
-            sym = bmap.get(type(nd.op))
-            if sym: return f"(({l}) {sym} ({r}))"
-        if isinstance(nd, ast.BoolOp):
-            j = " && " if isinstance(nd.op, ast.And) else " || "
-            return "(" + j.join(f"({ev(v)})" for v in nd.values) + ")"
-        if isinstance(nd, ast.Compare):
-            opm = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
-            parts, lc = [], ev(nd.left)
-            for co, comp in zip(nd.ops, nd.comparators):
-                rc = ev(comp); parts.append(f"(({lc}) {opm[type(co)]} ({rc}))"); lc = rc
-            return "(" + " && ".join(parts) + ")"
-        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("max", "min") and len(nd.args) == 2:
-            a0, a1 = ev(nd.args[0]), ev(nd.args[1])
-            if target == "wgsl":
-                return f"{nd.func.id}({a0}, {a1})"
-            return f"(({a0}) {'>' if nd.func.id == 'max' else '<'} ({a1}) ? ({a0}) : ({a1}))"
-        raise CodegenSecurityError(f"Unsupported GPU AST node: {type(nd).__name__}")
-
-    return ev(tree)
-
-
-def emit_wgsl_kernel(prog: ProgramAST, workgroup_size: int = 64) -> GPUKernelArtifact:
-    """Emits a WebGPU Shading Language (`.wgsl`) compute shader executing the entry `@node` over arrays."""
-    node = prog.nodes[0]
-    nh = compute_node_merkle_hash(node)
-    kname = f"ax_wgsl_{_c_ident(node.name)}"
-    is_fp = (prog.profile == "@tensor") or is_tensor_type(node.out_type)
-    is_sys = (prog.profile == "@systems") or is_systems_type(node.out_type)
-    dec_scale = get_node_decimal_scale(node) if prog.profile == "@finance" else 0
-    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
-    wt = "f32" if is_fp else ("u32" if is_sys else "i32")
-    zero_lit = "0.0" if is_fp else ("0u" if is_sys else "0i")
-    fuel_budget = parse_steps_budget(node.budget) or 0
-
-    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
-    lines = [
-        f"// AUTO-GENERATED BY AXIOM-0 v1.0.0 WGSL GPU BACKEND",
-        f"// Capsule: @node {node.name} ({nh}) | Profile: {prog.profile} | Fuel: Steps<={fuel_budget}",
-        "",
-        f"struct AxParams {{ count: u32, }};",
-        "@group(0) @binding(0) var<uniform> ax_meta: AxParams;",
-    ]
-    for i, (pn, _) in enumerate(params):
-        lines.append(f"@group(0) @binding({i + 1}) var<storage, read> in_{_c_ident(pn)}: array<{wt}>;")
-    out_bind = len(params) + 1
-    lines.extend([
-        f"@group(0) @binding({out_bind}) var<storage, read_write> out_val: array<{wt}>;",
-        f"@group(0) @binding({out_bind + 1}) var<storage, read_write> out_err: array<u32>;",
-        "",
-        f"@compute @workgroup_size({workgroup_size})",
-        f"fn {kname}(@builtin(global_invocation_id) gid: vec3<u32>) {{",
-        "    let idx: u32 = gid.x;",
-        "    if (idx >= ax_meta.count) { return; }",
-        "    out_err[idx] = 0u;",
-    ])
-    if fuel_budget > 0:
-        lines.append(f"    var ax_fuel: u32 = {fuel_budget}u;")
-
-    vmap: Dict[str, str] = {}
-    for pn, _ in params:
-        vn = f"p_{_c_ident(pn)}"
-        lines.append(f"    let {vn}: {wt} = in_{_c_ident(pn)}[idx];")
-        vmap[pn] = vn
-
-    for ins in node.body:
-        rc, op, args = f"r_{_c_ident(ins.reg)}", ins.op, ins.args.strip()
-        if op in ("CONST", "VAL"):
-            e = _gpu_expr(args, vmap, is_fp, "wgsl", dec_scale=dec_scale)
-            lines.append(f"    let {rc}: {wt} = {wt}({e});")
-        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, is_fp, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, is_fp, "wgsl", dec_scale)
-            sym = {"ADD": "+", "DADD": "+", "SUB": "-", "DSUB": "-", "MUL": "*"}[op]
-            lines.append(f"    let {rc}: {wt} = {wt}({a0}) {sym} {wt}({a1});")
-        elif op == "DMUL":
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, False, "wgsl", dec_scale)
-            lines.append(f"    let {rc}: {wt} = ({wt}({a0}) * {wt}({a1})) / {wt}({dec_factor});")
-        elif op in ("DIV", "DDIV"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, False, "wgsl", dec_scale)
-            lines.append(f"    let {rc}_den: {wt} = {wt}({a1});")
-            lines.append(f"    if ({rc}_den == {zero_lit}) {{ out_err[idx] = 1006u; out_val[idx] = {zero_lit}; return; }}")
-            num_s = f"({wt}({a0}) * {wt}({dec_factor}))" if op == "DDIV" else f"{wt}({a0})"
-            lines.append(f"    let {rc}: {wt} = {num_s} / {rc}_den;")
-        elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl"), _gpu_expr(ps[1], vmap, False, "wgsl")
-            sym = {"BAND": "&", "BOR": "|", "BXOR": "^", "SHL": "<<", "SHR": ">>"}[op]
-            lines.append(f"    let {rc}: {wt} = u32({a0}) {sym} u32({a1});")
-        elif op == "BNOT":
-            a0 = _gpu_expr(args.strip("[]"), vmap, False, "wgsl")
-            lines.append(f"    let {rc}: {wt} = ~u32({a0});")
-        elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, True, "wgsl"), _gpu_expr(ps[1], vmap, True, "wgsl")
-            if op == "FDIV":
-                lines.append(f"    let {rc}_den: f32 = {a1};")
-                lines.append(f"    if ({rc}_den == 0.0) {{ out_err[idx] = 1006u; out_val[idx] = 0.0; return; }}")
-                lines.append(f"    let {rc}: f32 = ({a0}) / {rc}_den;")
-            else:
-                sym = {"FADD": "+", "FSUB": "-", "FMUL": "*"}[op]
-                lines.append(f"    let {rc}: f32 = ({a0}) {sym} ({a1});")
-        elif op == "FCLAMP":
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            lines.append(f"    let {rc}: f32 = clamp({_gpu_expr(ps[0], vmap, True, 'wgsl')}, {_gpu_expr(ps[1], vmap, True, 'wgsl')}, {_gpu_expr(ps[2], vmap, True, 'wgsl')});")
-        elif op == "FABS":
-            lines.append(f"    let {rc}: f32 = abs({_gpu_expr(args.strip('[]'), vmap, True, 'wgsl')});")
-        elif op == "GUARD":
-            cond_s = args.split("ELSE", 1)[0].strip()
-            lines.append(f"    if (!({_gpu_expr(cond_s, vmap, is_fp, 'wgsl', dec_scale)})) {{ out_err[idx] = 1001u; out_val[idx] = {zero_lit}; return; }}")
-            lines.append(f"    let {rc}: {wt} = {wt}(1);")
-        elif op == "LOOP":
-            lp = parse_loop_args(args)
-            lenv = dict(vmap)
-            for vn, vi in lp.inits:
-                lv = f"{rc}_lv_{_c_ident(vn)}"; lenv[vn] = lv
-                lines.append(f"    var {lv}: {wt} = {wt}({_gpu_expr(vi, vmap, is_fp, 'wgsl', dec_scale)});")
-            lines.append(f"    loop {{")
-            lines.append(f"        if (!({_gpu_expr(lp.cond, lenv, is_fp, 'wgsl', dec_scale)})) {{ break; }}")
-            lines.append(f"        if (ax_fuel == 0u) {{ out_err[idx] = 1013u; out_val[idx] = {zero_lit}; return; }}")
-            lines.append(f"        ax_fuel = ax_fuel - 1u;")
-            for vn, vnxt in lp.steps:
-                lines.append(f"        let {rc}_n_{_c_ident(vn)}: {wt} = {wt}({_gpu_expr(vnxt, lenv, is_fp, 'wgsl', dec_scale)});")
-            for vn, _ in lp.steps:
-                lines.append(f"        {lenv[vn]} = {rc}_n_{_c_ident(vn)};")
-            lines.append("    }")
-            lines.append(f"    let {rc}: {wt} = {wt}({_gpu_expr(lp.yield_expr, lenv, is_fp, 'wgsl', dec_scale)});")
-        else:
-            raise CodegenSecurityError(f"Opcode '{op}' not supported in WGSL kernel backend")
-        vmap[ins.reg] = rc
-
-    ret_e = _gpu_expr(node.ret_expr.strip(), vmap, is_fp, "wgsl", dec_scale)
-    lines.extend([f"    out_val[idx] = {wt}({ret_e});", "}", ""])
-    src = "\n".join(lines)
-    return GPUKernelArtifact("wgsl", kname, nh, src, hashlib.sha256(src.encode("utf-8")).hexdigest(), workgroup_size, len(params))
-
-
-def emit_cuda_kernel(prog: ProgramAST, workgroup_size: int = 64) -> GPUKernelArtifact:
-    """Emits an NVIDIA CUDA C++ (`.cu`) data-parallel kernel executing the entry `@node` over arrays."""
-    node = prog.nodes[0]
-    nh = compute_node_merkle_hash(node)
-    kname = f"ax_cuda_{_c_ident(node.name)}"
-    is_fp = (prog.profile == "@tensor") or is_tensor_type(node.out_type)
-    is_sys = (prog.profile == "@systems") or is_systems_type(node.out_type)
-    dec_scale = get_node_decimal_scale(node) if prog.profile == "@finance" else 0
-    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
-    out_bw = systems_bitwidth(node.out_type) if is_sys else 64
-    out_mask = ((1 << out_bw) - 1) if (is_sys and out_bw < 64) else None
-    ct = "double" if is_fp else ("unsigned long long" if is_sys else "long long")
-    zero_lit = "0.0" if is_fp else ("0ULL" if is_sys else "0LL")
-    fuel_budget = parse_steps_budget(node.budget) or 0
-
-    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
-    sig_parts = [f"const {ct}* in_{_c_ident(pn)}" for pn, _ in params] + [f"{ct}* out_val", "int* out_err", "unsigned int count"]
-    lines = [
-        f"/* AUTO-GENERATED BY AXIOM-0 v1.0.0 CUDA GPU BACKEND */",
-        f"/* Capsule: @node {node.name} ({nh}) | Profile: {prog.profile} | Fuel: Steps<={fuel_budget} */",
-        "#include <math.h>",
-        "",
-        f'extern "C" __global__ void {kname}({", ".join(sig_parts)}) {{',
-        "    unsigned int idx = blockIdx.x * blockDim.x + threadIdx.x;",
-        "    if (idx >= count) return;",
-        "    out_err[idx] = 0;",
-    ]
-    if fuel_budget > 0:
-        lines.append(f"    unsigned int ax_fuel = {fuel_budget}U;")
-
-    vmap: Dict[str, str] = {}
-    for pn, _ in params:
-        vn = f"p_{_c_ident(pn)}"
-        lines.append(f"    {ct} {vn} = in_{_c_ident(pn)}[idx];")
-        vmap[pn] = vn
-
-    for ins in node.body:
-        rc, op, args = f"r_{_c_ident(ins.reg)}", ins.op, ins.args.strip()
-        if op in ("CONST", "VAL"):
-            lines.append(f"    {ct} {rc} = ({ct})({_gpu_expr(args, vmap, is_fp, 'cuda', dec_scale)});")
-        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, is_fp, "cuda", dec_scale), _gpu_expr(ps[1], vmap, is_fp, "cuda", dec_scale)
-            sym = {"ADD": "+", "DADD": "+", "SUB": "-", "DSUB": "-", "MUL": "*"}[op]
-            lines.append(f"    {ct} {rc} = ({ct})(({a0}) {sym} ({a1}));")
-        elif op == "DMUL":
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda", dec_scale), _gpu_expr(ps[1], vmap, False, "cuda", dec_scale)
-            lines.append(f"    {ct} {rc} = (({a0}) * ({a1})) / {dec_factor}LL;")
-        elif op in ("DIV", "DDIV"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda", dec_scale), _gpu_expr(ps[1], vmap, False, "cuda", dec_scale)
-            lines.append(f"    {ct} {rc}_den = ({ct})({a1});")
-            lines.append(f"    if ({rc}_den == {zero_lit}) {{ out_err[idx] = 1006; out_val[idx] = {zero_lit}; return; }}")
-            num_s = f"(({a0}) * {dec_factor}LL)" if op == "DDIV" else f"({a0})"
-            lines.append(f"    {ct} {rc} = ({ct})({num_s} / {rc}_den);")
-        elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda"), _gpu_expr(ps[1], vmap, False, "cuda")
-            sym = {"BAND": "&", "BOR": "|", "BXOR": "^", "SHL": "<<", "SHR": ">>"}[op]
-            lines.append(f"    {ct} {rc} = (unsigned long long)({a0}) {sym} (unsigned long long)({a1});")
-        elif op == "BNOT":
-            a0 = _gpu_expr(args.strip("[]"), vmap, False, "cuda")
-            lines.append(f"    {ct} {rc} = ~((unsigned long long)({a0}));")
-        elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a0, a1 = _gpu_expr(ps[0], vmap, True, "cuda"), _gpu_expr(ps[1], vmap, True, "cuda")
-            if op == "FDIV":
-                lines.append(f"    double {rc}_den = ({a1});")
-                lines.append(f"    if ({rc}_den == 0.0) {{ out_err[idx] = 1006; out_val[idx] = 0.0; return; }}")
-                lines.append(f"    double {rc} = ({a0}) / {rc}_den;")
-            else:
-                sym = {"FADD": "+", "FSUB": "-", "FMUL": "*"}[op]
-                lines.append(f"    double {rc} = ({a0}) {sym} ({a1});")
-        elif op == "FCLAMP":
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            x, lo, hi = _gpu_expr(ps[0], vmap, True, "cuda"), _gpu_expr(ps[1], vmap, True, "cuda"), _gpu_expr(ps[2], vmap, True, "cuda")
-            lines.append(f"    double {rc}_x = ({x});")
-            lines.append(f"    double {rc} = ({rc}_x < ({lo})) ? ({lo}) : (({rc}_x > ({hi})) ? ({hi}) : {rc}_x);")
-        elif op == "FABS":
-            lines.append(f"    double {rc} = fabs(({_gpu_expr(args.strip('[]'), vmap, True, 'cuda')}));")
-        elif op == "GUARD":
-            cond_s = args.split("ELSE", 1)[0].strip()
-            lines.append(f"    if (!({_gpu_expr(cond_s, vmap, is_fp, 'cuda', dec_scale)})) {{ out_err[idx] = 1001; out_val[idx] = {zero_lit}; return; }}")
-            lines.append(f"    {ct} {rc} = ({ct})1;")
-        elif op == "LOOP":
-            lp = parse_loop_args(args)
-            lenv = dict(vmap)
-            for vn, vi in lp.inits:
-                lv = f"{rc}_lv_{_c_ident(vn)}"; lenv[vn] = lv
-                lines.append(f"    {ct} {lv} = ({ct})({_gpu_expr(vi, vmap, is_fp, 'cuda', dec_scale)});")
-            lines.append(f"    while ({_gpu_expr(lp.cond, lenv, is_fp, 'cuda', dec_scale)}) {{")
-            lines.append(f"        if (ax_fuel == 0U) {{ out_err[idx] = 1013; out_val[idx] = {zero_lit}; return; }}")
-            lines.append("        ax_fuel--;")
-            for vn, vnxt in lp.steps:
-                lines.append(f"        {ct} {rc}_n_{_c_ident(vn)} = ({ct})({_gpu_expr(vnxt, lenv, is_fp, 'cuda', dec_scale)});")
-            for vn, _ in lp.steps:
-                lines.append(f"        {lenv[vn]} = {rc}_n_{_c_ident(vn)};")
-            lines.append("    }")
-            lines.append(f"    {ct} {rc} = ({ct})({_gpu_expr(lp.yield_expr, lenv, is_fp, 'cuda', dec_scale)});")
-        else:
-            raise CodegenSecurityError(f"Opcode '{op}' not supported in CUDA kernel backend")
-        vmap[ins.reg] = rc
-
-    ret_e = _gpu_expr(node.ret_expr.strip(), vmap, is_fp, "cuda", dec_scale)
-    if out_mask is not None:
-        lines.append(f"    out_val[idx] = (({ct})({ret_e})) & {out_mask}ULL;")
-    else:
-        lines.append(f"    out_val[idx] = ({ct})({ret_e});")
-    lines.extend(["}", ""])
-    src = "\n".join(lines)
-    return GPUKernelArtifact("cuda", kname, nh, src, hashlib.sha256(src.encode("utf-8")).hexdigest(), workgroup_size, len(params))
diff -ruN v2.0.0-quarantined-baseline/axiomc/data/axiom_native.c wt_phase17/axiomc/data/axiom_native.c
--- v2.0.0-quarantined-baseline/axiomc/data/axiom_native.c  2026-12-13 01:53:39.142702845 +0000
+++ wt_phase17/axiomc/data/axiom_native.c   2026-12-13 01:53:39.265810357 +0000
@@ -16,7 +16,7 @@
 #include <sys/stat.h>
 #include <time.h>

-#define AX_VERSION "2.0.0"
+#define AX_VERSION "0.9.0-alpha"
 #define MAX_NODES  16
 #define MAX_PARAMS 8
 #define MAX_INSTRS 128
@@ -1737,7 +1737,7 @@
     if (is_wgsl) {
         const char* wt = is_sys ? "u32" : "i32";
         const char* zl = is_sys ? "0u" : "0i";
-        fprintf(f, "// AXIOM-0 v2.0.0 Autonomous Native WGSL GPU Kernel (%s %s)\n", n->name, n->merkle_hash);
+        fprintf(f, "// AXIOM-0 v0.9.0-alpha Autonomous Native WGSL GPU Kernel (%s %s)\n", n->name, n->merkle_hash);
         fprintf(f, "struct AxMeta { count: u32, };\n@group(0) @binding(0) var<uniform> ax_meta: AxMeta;\n");
         for (int i = 0; i < n->n_params; ++i)
             fprintf(f, "@group(0) @binding(%d) var<storage, read> in_%s: array<%s>;\n", i + 1, n->pnames[i], wt);
@@ -1791,7 +1791,7 @@
     } else {
         const char* ct = is_sys ? "unsigned long long" : "long long";
         const char* zl = is_sys ? "0ULL" : "0LL";
-        fprintf(f, "/* AXIOM-0 v2.0.0 Autonomous Native CUDA GPU Kernel (%s %s) */\n", n->name, n->merkle_hash);
+        fprintf(f, "/* AXIOM-0 v0.9.0-alpha Autonomous Native CUDA GPU Kernel (%s %s) */\n", n->name, n->merkle_hash);
         fprintf(f, "extern \"C\" __global__ void ax_cuda_%s(", cname);
         for (int i = 0; i < n->n_params; ++i) fprintf(f, "const %s* in_%s, ", ct, n->pnames[i]);
         fprintf(f, "%s* out_val, int* out_err, unsigned int count) {\n", ct);
diff -ruN v2.0.0-quarantined-baseline/axiomc/experimental/__init__.py wt_phase17/axiomc/experimental/__init__.py
--- v2.0.0-quarantined-baseline/axiomc/experimental/__init__.py 1970-01-01 00:00:00.000000000 +0000
+++ wt_phase17/axiomc/experimental/__init__.py  2026-12-13 01:53:39.265940917 +0000
@@ -0,0 +1,3 @@
+"""Experimental, unverified-in-CI prototype code generators (`aarch64`, `wgsl`, `cuda`).
+Not production backends in 0.9.0-alpha. Require `--experimental-target` (`experimental_ack=true` in MCP).
+"""
diff -ruN v2.0.0-quarantined-baseline/axiomc/experimental/codegen_aarch64.py wt_phase17/axiomc/experimental/codegen_aarch64.py
--- v2.0.0-quarantined-baseline/axiomc/experimental/codegen_aarch64.py  1970-01-01 00:00:00.000000000 +0000
+++ wt_phase17/axiomc/experimental/codegen_aarch64.py   2026-12-13 01:53:39.266252687 +0000
@@ -0,0 +1,475 @@
+"""
+Direct Zero-Toolchain Linux AArch64 (ARM64) Machine-Code & ELF64 Binary Emitter
+(`axiomc/codegen_aarch64.py` — Phase 16 0.9.0-alpha EXPERIMENTAL PROTOTYPE — AX-V2).
+
+Zero external dependencies: NO gcc, NO clang, NO aarch64-linux-gnu-as, NO ld!
+Compiles verified AXIOM-0 AST directly into fixed-width 32-bit ARM64 (AArch64)
+machine instructions wrapped in a static Linux ELF64 executable (`EM_AARCH64 = 183`,
+`PT_LOAD` RX at `0x400000`, `e_entry = 0x400078`) with AAPCS64 stack frames,
+hardware fuel counter (`x19`), div-by-zero/guard/shift/fuel traps, and Linux ARM64
+`SVC #0` syscalls (`SYS_exit = 93`).
+"""
+import ast
+from dataclasses import dataclass
+import hashlib
+import re
+import struct
+from typing import Dict, List, Optional, Tuple
+
+from ..ast_nodes import (
+    NodeDecl, ProgramAST, is_systems_type, parse_loop_args, parse_steps_budget, systems_bitwidth,
+)
+from ..codegen_c import CodegenSecurityError, _c_ident
+from ..multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints
+
+ELF_LOAD_VADDR = 0x400000
+ELF_HDR_SIZE = 64
+ELF_PHDR_SIZE = 56
+ELF_CODE_OFF = ELF_HDR_SIZE + ELF_PHDR_SIZE  # 120 bytes -> aligned to 4 bytes (0x78)
+EM_AARCH64 = 183
+
+AX_ERR_NONE = 0
+AX_ERR_GUARD_FAILED = 1001
+AX_ERR_ARITH_OVERFLOW = 1005
+AX_ERR_DIV_BY_ZERO = 1006
+AX_ERR_FUEL_EXHAUSTED = 1013
+AX_ERR_SHIFT_OOB = 1015
+
+
+@dataclass
+class AArch64BuildArtifact:
+    elf_bytes: bytes
+    sha256: str
+    entry_vaddr: int
+    code_size_bytes: int
+    instruction_count: int
+    exports: List[str]
+    disasm_summary: str
+
+
+class AArch64Assembler:
+    """Exact 32-bit fixed-width ARMv8-A (AArch64) instruction encoder with PC-relative label fixups."""
+
+    def __init__(self):
+        self.words: List[int] = []
+        self.labels: Dict[str, int] = {}
+        self.fixups: List[Tuple[int, str, str]] = []  # (word_idx, kind, label)
+        self.asm_lines: List[str] = []
+
+    def emit32(self, insn: int, note: str = "") -> None:
+        self.words.append(insn & 0xFFFFFFFF)
+        if note:
+            self.asm_lines.append(f"  {note}")
+
+    def label(self, name: str) -> None:
+        self.labels[name] = len(self.words)
+        self.asm_lines.append(f"{name}:")
+
+    # Core ARM64 encodings (ARM Architecture Reference Manual ARMv8-A)
+    def mov_r_r(self, rd: int, rm: int) -> None:
+        # ORR Xd, XZR, Xm  (0xAA0003E0 | (rm<<16) | rd)
+        self.emit32(0xAA0003E0 | ((rm & 31) << 16) | (rd & 31), f"mov x{rd}, x{rm}")
+
+    def mov_sp_to_x29(self) -> None:
+        # ADD x29, sp, #0  (0x910003FD)
+        self.emit32(0x910003FD, "mov x29, sp")
+
+    def mov_x29_to_sp(self) -> None:
+        # ADD sp, x29, #0  (0x910003BF)
+        self.emit32(0x910003BF, "mov sp, x29")
+
+    def mov_imm64(self, rd: int, val: int) -> None:
+        u = val & 0xFFFFFFFFFFFFFFFF
+        # MOVZ Xd, imm16, LSL #0  (0xD2800000 | (imm16<<5) | rd)
+        self.emit32(0xD2800000 | ((u & 0xFFFF) << 5) | (rd & 31), f"movz x{rd}, #{u & 0xFFFF}")
+        for hw in (1, 2, 3):
+            chunk = (u >> (16 * hw)) & 0xFFFF
+            if chunk:
+                # MOVK Xd, imm16, LSL #(hw*16)  (0xF2800000 | (hw<<21) | (chunk<<5) | rd)
+                self.emit32(0xF2800000 | (hw << 21) | (chunk << 5) | (rd & 31), f"movk x{rd}, #{chunk}, lsl #{hw * 16}")
+
+    def stp_pre_x29_x30(self) -> None:
+        # STP x29, x30, [sp, #-16]!  (0xA9BF7BFD)
+        self.emit32(0xA9BF7BFD, "stp x29, x30, [sp, #-16]!")
+
+    def ldp_post_x29_x30(self) -> None:
+        # LDP x29, x30, [sp], #16    (0xA8C17BFD)
+        self.emit32(0xA8C17BFD, "ldp x29, x30, [sp], #16")
+
+    def sub_sp_imm(self, imm12: int) -> None:
+        self.emit32(0xD10003FF | ((imm12 & 0xFFF) << 10), f"sub sp, sp, #{imm12}")
+
+    def add_sp_imm(self, imm12: int) -> None:
+        self.emit32(0x910003FF | ((imm12 & 0xFFF) << 10), f"add sp, sp, #{imm12}")
+
+    def push_x(self, rt: int) -> None:
+        # STR Xt, [sp, #-16]!  (0xF81F0FE0 | rt)
+        self.emit32(0xF81F0FE0 | (rt & 31), f"str x{rt}, [sp, #-16]!")
+
+    def pop_x(self, rt: int) -> None:
+        # LDR Xt, [sp], #16    (0xF84107E0 | rt)
+        self.emit32(0xF84107E0 | (rt & 31), f"ldr x{rt}, [sp], #16")
+
+    def stur_x29(self, rt: int, simm9: int) -> None:
+        # STUR Xt, [x29, #simm9]  (0xF80003A0 | ((simm9&0x1FF)<<12) | rt)
+        self.emit32(0xF80003A0 | ((simm9 & 0x1FF) << 12) | (rt & 31), f"stur x{rt}, [x29, #{simm9}]")
+
+    def ldur_x29(self, rt: int, simm9: int) -> None:
+        # LDUR Xt, [x29, #simm9]  (0xF84003A0 | ((simm9&0x1FF)<<12) | rt)
+        self.emit32(0xF84003A0 | ((simm9 & 0x1FF) << 12) | (rt & 31), f"ldur x{rt}, [x29, #{simm9}]")
+
+    def add_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0x8B000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"add x{rd}, x{rn}, x{rm}")
+
+    def adds_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0xAB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"adds x{rd}, x{rn}, x{rm}")
+
+    def sub_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0xCB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"sub x{rd}, x{rn}, x{rm}")
+
+    def subs_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0xEB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"subs x{rd}, x{rn}, x{rm}")
+
+    def sub_imm(self, rd: int, rn: int, imm12: int) -> None:
+        self.emit32(0xD1000000 | ((imm12 & 0xFFF) << 10) | ((rn & 31) << 5) | (rd & 31), f"sub x{rd}, x{rn}, #{imm12}")
+
+    def mul_r(self, rd: int, rn: int, rm: int) -> None:
+        # MADD Xd, Xn, Xm, XZR  (0x9B007C00)
+        self.emit32(0x9B007C00 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"mul x{rd}, x{rn}, x{rm}")
+
+    def sdiv_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0x9AC00C00 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"sdiv x{rd}, x{rn}, x{rm}")
+
+    def and_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0x8A000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"and x{rd}, x{rn}, x{rm}")
+
+    def orr_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0xAA000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"orr x{rd}, x{rn}, x{rm}")
+
+    def eor_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0xCA000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"eor x{rd}, x{rn}, x{rm}")
+
+    def mvn_r(self, rd: int, rm: int) -> None:
+        self.emit32(0xAA2003E0 | ((rm & 31) << 16) | (rd & 31), f"mvn x{rd}, x{rm}")
+
+    def lslv_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0x9AC02000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"lslv x{rd}, x{rn}, x{rm}")
+
+    def lsrv_r(self, rd: int, rn: int, rm: int) -> None:
+        self.emit32(0x9AC02400 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"lsrv x{rd}, x{rn}, x{rm}")
+
+    def cmp_r(self, rn: int, rm: int) -> None:
+        self.subs_r(31, rn, rm)
+
+    def cset(self, rd: int, cond: str) -> None:
+        # CSET Xd, cond  == CSINC Xd, XZR, XZR, invert(cond)
+        inv = {"eq": 1, "ne": 0, "lt": 10, "ge": 11, "le": 12, "gt": 13}[cond]
+        self.emit32(0x9A9F07E0 | (inv << 12) | (rd & 31), f"cset x{rd}, {cond}")
+
+    def csel(self, rd: int, rn: int, rm: int, cond: str) -> None:
+        cc = {"eq": 0, "ne": 1, "ge": 10, "lt": 11, "gt": 12, "le": 13}[cond]
+        self.emit32(0x9A800000 | ((rm & 31) << 16) | (cc << 12) | ((rn & 31) << 5) | (rd & 31), f"csel x{rd}, x{rn}, x{rm}, {cond}")
+
+    def b(self, target: str) -> None:
+        self.fixups.append((len(self.words), "b26", target))
+        self.emit32(0x14000000, f"b {target}")
+
+    def bl(self, target: str) -> None:
+        self.fixups.append((len(self.words), "bl26", target))
+        self.emit32(0x94000000, f"bl {target}")
+
+    def b_cond(self, cond: str, target: str) -> None:
+        cc = {"eq": 0, "ne": 1, "hs": 2, "lo": 3, "vs": 6, "vc": 7, "ge": 10, "lt": 11, "gt": 12, "le": 13}[cond]
+        self.fixups.append((len(self.words), f"b19:{cc}", target))
+        self.emit32(0x54000000 | cc, f"b.{cond} {target}")
+
+    def cbz(self, rt: int, target: str) -> None:
+        self.fixups.append((len(self.words), f"cbz:{rt}", target))
+        self.emit32(0xB4000000 | (rt & 31), f"cbz x{rt}, {target}")
+
+    def cbnz(self, rt: int, target: str) -> None:
+        self.fixups.append((len(self.words), f"cbnz:{rt}", target))
+        self.emit32(0xB5000000 | (rt & 31), f"cbnz x{rt}, {target}")
+
+    def ret(self) -> None:
+        self.emit32(0xD65F03C0, "ret")
+
+    def svc0(self) -> None:
+        self.emit32(0xD4000001, "svc #0")
+
+    def finalize(self) -> bytes:
+        for widx, kind, tgt in self.fixups:
+            if tgt not in self.labels:
+                raise CodegenSecurityError(f"Unresolved AArch64 label '{tgt}'")
+            rel = self.labels[tgt] - widx
+            if kind in ("b26", "bl26"):
+                base = 0x14000000 if kind == "b26" else 0x94000000
+                self.words[widx] = base | (rel & 0x03FFFFFF)
+            elif kind.startswith("b19:"):
+                cc = int(kind.split(":")[1])
+                self.words[widx] = 0x54000000 | ((rel & 0x7FFFF) << 5) | cc
+            elif kind.startswith("cbz:"):
+                rt = int(kind.split(":")[1])
+                self.words[widx] = 0xB4000000 | ((rel & 0x7FFFF) << 5) | (rt & 31)
+            elif kind.startswith("cbnz:"):
+                rt = int(kind.split(":")[1])
+                self.words[widx] = 0xB5000000 | ((rel & 0x7FFFF) << 5) | (rt & 31)
+        return b"".join(struct.pack("<I", w) for w in self.words)
+
+
+def _build_aarch64_elf64_image(machine_code: bytes) -> bytes:
+    total_size = ELF_CODE_OFF + len(machine_code)
+    entry_vaddr = ELF_LOAD_VADDR + ELF_CODE_OFF
+    ehdr = struct.pack(
+        "<16sHHIQQQIHHHHHH",
+        b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 8,
+        2,              # ET_EXEC
+        EM_AARCH64,     # EM_AARCH64 (183)
+        1,              # EV_CURRENT
+        entry_vaddr,    # e_entry (0x400078, 4-byte aligned!)
+        ELF_HDR_SIZE,   # e_phoff
+        0, 0,
+        ELF_HDR_SIZE, ELF_PHDR_SIZE, 1,
+        0, 0, 0,
+    )
+    phdr = struct.pack(
+        "<IIQQQQQQ",
+        1, 5, 0, ELF_LOAD_VADDR, ELF_LOAD_VADDR, total_size, total_size, 0x1000,
+    )
+    return ehdr + phdr + machine_code
+
+
+def generate_aarch64_elf(prog: ProgramAST) -> AArch64BuildArtifact:
+    """Compiles a verified AXIOM-0 `ProgramAST` directly to a static Linux AArch64 (ARM64) ELF64 binary."""
+    if not prog.nodes:
+        raise CodegenSecurityError("Cannot emit AArch64 ELF for program with 0 @nodes")
+
+    a = AArch64Assembler()
+    node_map = {n.name: n for n in prog.nodes}
+    entry_node = prog.nodes[0]
+    entry_params = [(pn, pt) for pn, pt in entry_node.inputs if "@cap" not in pt and "Str" not in pt]
+    if len(entry_params) > 6:
+        raise CodegenSecurityError("AArch64 direct backend supports up to 6 scalar parameters")
+
+    # _start: zero-initialize arg regs x0..x5, initialize hardware fuel in x19, BL entry, SYS_exit(93)
+    a.label("_start")
+    for i in range(len(entry_params)):
+        a.mov_imm64(i, 0)
+    a.mov_imm64(19, parse_steps_budget(entry_node.budget) or 0)
+    a.bl(f"fn_{_c_ident(entry_node.name)}")
+    # Exit code = (x1 == 0 ? 0 : 1) via Linux ARM64 SYS_exit (x8 = 93, x0 = status)
+    a.mov_imm64(2, 0)
+    a.cmp_r(1, 2)
+    a.cset(0, "ne")
+    a.mov_imm64(8, 93)
+    a.svc0()
+
+    lbl_n = [0]
+    def fresh(pfx: str) -> str:
+        lbl_n[0] += 1
+        return f".L_{pfx}_{lbl_n[0]}"
+
+    for node in prog.nodes:
+        _compile_node_aarch64(a, node, prog.profile, node_map, fresh)
+
+    code = a.finalize()
+    elf = _build_aarch64_elf64_image(code)
+    return AArch64BuildArtifact(
+        elf_bytes=elf,
+        sha256=hashlib.sha256(elf).hexdigest(),
+        entry_vaddr=ELF_LOAD_VADDR + ELF_CODE_OFF,
+        code_size_bytes=len(code),
+        instruction_count=len(a.words),
+        exports=[_c_ident(n.name) for n in prog.nodes],
+        disasm_summary="\n".join(a.asm_lines[:120]),
+    )
+
+
+def _compile_node_aarch64(a: AArch64Assembler, node: NodeDecl, profile: str, node_map: Dict[str, NodeDecl], fresh) -> None:
+    """
+    AAPCS64 calling convention:
+      Inputs: x0..x5, x19 = fuel remaining.
+      Outputs: x0 = return value (int64), x1 = err_code (0 == OK).
+    """
+    fn = f"fn_{_c_ident(node.name)}"
+    lbl_ok, lbl_err = f"{fn}_ok", f"{fn}_err"
+    dec_scale = get_node_decimal_scale(node) if profile == "@finance" else 0
+    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
+    out_bw = systems_bitwidth(node.out_type) if is_systems_type(node.out_type) else 64
+    out_mask = ((1 << out_bw) - 1) if out_bw < 64 else None
+
+    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
+    slots: Dict[str, int] = {}
+    nxt = [1]
+    def slot_of(name: str) -> int:
+        if name not in slots:
+            slots[name] = -8 * nxt[0]; nxt[0] += 1
+        return slots[name]
+
+    for pn, _ in params: slot_of(pn)
+    for ins in node.body:
+        slot_of(ins.reg)
+        if ins.op == "LOOP":
+            lp = parse_loop_args(ins.args)
+            if lp:
+                for vn, _ in lp.inits:
+                    slot_of(f"__lp_{ins.reg}_{vn}"); slot_of(f"__lpn_{ins.reg}_{vn}")
+
+    frame = min(240, ((nxt[0] + 4) * 8 + 15) & ~15)
+    a.label(fn)
+    a.stp_pre_x29_x30()
+    a.mov_sp_to_x29()
+    if frame > 0:
+        a.sub_sp_imm(frame)
+
+    for i, (pn, pt) in enumerate(params):
+        if is_systems_type(pt) and pt.split("<", 1)[0].strip() != "Bytes":
+            pw = systems_bitwidth(pt)
+            if pw < 64:
+                a.mov_imm64(9, (1 << pw) - 1); a.and_r(i, i, 9)
+        a.stur_x29(i, slots[pn])
+
+    def emit_trap(code: int) -> None:
+        a.mov_imm64(0, 0); a.mov_imm64(1, code); a.b(lbl_err)
+
+    def emit_expr(expr: str, env_s: Dict[str, int]) -> None:
+        s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if dec_scale > 0 else expr.strip()
+        py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))))
+        smap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env_s.items()}
+        tree = ast.parse(py_s, mode="eval").body
+
+        def ev(nd: ast.AST) -> None:
+            if isinstance(nd, ast.Constant) and isinstance(nd.value, (int, bool)):
+                a.mov_imm64(0, int(nd.value)); return
+            if isinstance(nd, ast.Name):
+                if nd.id in ("True", "False"): a.mov_imm64(0, 1 if nd.id == "True" else 0); return
+                a.ldur_x29(0, smap[nd.id]); return
+            if isinstance(nd, ast.UnaryOp):
+                ev(nd.operand)
+                if isinstance(nd.op, ast.USub): a.mov_imm64(9, 0); a.subs_r(0, 9, 0); return
+                if isinstance(nd.op, ast.Invert): a.mvn_r(0, 0); return
+                if isinstance(nd.op, ast.Not): a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "eq"); return
+                return
+            if isinstance(nd, ast.BinOp):
+                ev(nd.left); a.push_x(0)
+                ev(nd.right); a.mov_r_r(1, 0); a.pop_x(0)
+                if isinstance(nd.op, ast.Add): a.adds_r(0, 0, 1)
+                elif isinstance(nd.op, ast.Sub): a.subs_r(0, 0, 1)
+                elif isinstance(nd.op, ast.Mult): a.mul_r(0, 0, 1)
+                elif isinstance(nd.op, ast.BitAnd): a.and_r(0, 0, 1)
+                elif isinstance(nd.op, ast.BitOr): a.orr_r(0, 0, 1)
+                elif isinstance(nd.op, ast.BitXor): a.eor_r(0, 0, 1)
+                return
+            if isinstance(nd, ast.BoolOp):
+                is_and = isinstance(nd.op, ast.And)
+                l_end = fresh("bend")
+                ev(nd.values[0]); a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "ne")
+                for v in nd.values[1:]:
+                    if is_and: a.cbz(0, l_end)
+                    else: a.cbnz(0, l_end)
+                    ev(v); a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "ne")
+                a.label(l_end); return
+            if isinstance(nd, ast.Compare):
+                cm = {ast.Eq: "eq", ast.NotEq: "ne", ast.Lt: "lt", ast.LtE: "le", ast.Gt: "gt", ast.GtE: "ge"}
+                ev(nd.left); a.push_x(0); ev(nd.comparators[0]); a.mov_r_r(1, 0); a.pop_x(0)
+                a.cmp_r(0, 1); a.cset(0, cm[type(nd.ops[0])]); return
+            if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("max", "min"):
+                ev(nd.args[0]); a.push_x(0); ev(nd.args[1]); a.mov_r_r(1, 0); a.pop_x(0)
+                a.cmp_r(0, 1); a.csel(0, 0, 1, "gt" if nd.func.id == "max" else "lt"); return
+            raise CodegenSecurityError(f"Unsupported AArch64 AST node: {type(nd).__name__}")
+
+        ev(tree)
+
+    for ins in node.body:
+        op, args, ds = ins.op, ins.args.strip(), slots[ins.reg]
+        if op in ("CONST", "VAL"):
+            emit_expr(args, slots)
+            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
+            a.stur_x29(0, ds)
+        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
+            if op in ("ADD", "DADD"):
+                a.adds_r(0, 0, 1)
+                if profile != "@systems":
+                    lok = fresh("aok"); a.b_cond("vc", lok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(lok)
+            elif op in ("SUB", "DSUB"):
+                a.subs_r(0, 0, 1)
+                if profile != "@systems":
+                    lok = fresh("sok"); a.b_cond("vc", lok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(lok)
+            else:
+                a.mul_r(0, 0, 1)
+            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
+            a.stur_x29(0, ds)
+        elif op == "DMUL":
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
+            a.mul_r(0, 0, 1); a.mov_imm64(1, dec_factor); a.sdiv_r(0, 0, 1); a.stur_x29(0, ds)
+        elif op in ("DIV", "DDIV"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            emit_expr(ps[0], slots)
+            if op == "DDIV": a.mov_imm64(9, dec_factor); a.mul_r(0, 0, 9)
+            a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
+            lnz = fresh("dnz"); a.cbnz(1, lnz); emit_trap(AX_ERR_DIV_BY_ZERO); a.label(lnz)
+            a.sdiv_r(0, 0, 1); a.stur_x29(0, ds)
+        elif op in ("BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"):
+            ps = [p.strip() for p in args.strip("[]").split(",") if p.strip()]
+            if op == "BNOT": emit_expr(ps[0], slots); a.mvn_r(0, 0)
+            else:
+                emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
+                if op == "BAND": a.and_r(0, 0, 1)
+                elif op == "BOR": a.orr_r(0, 0, 1)
+                elif op == "BXOR": a.eor_r(0, 0, 1)
+                else:
+                    lsok = fresh("shok"); a.mov_imm64(9, out_bw); a.cmp_r(1, 9); a.b_cond("lo", lsok); emit_trap(AX_ERR_SHIFT_OOB); a.label(lsok)
+                    if op == "SHL": a.lslv_r(0, 0, 1)
+                    else: a.lsrv_r(0, 0, 1)
+            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
+            a.stur_x29(0, ds)
+        elif op == "GUARD":
+            cond_s = args.split("ELSE", 1)[0].strip()
+            emit_expr(cond_s, slots); lpass = fresh("gok"); a.cbnz(0, lpass); emit_trap(AX_ERR_GUARD_FAILED); a.label(lpass)
+            a.mov_imm64(0, 1); a.stur_x29(0, ds)
+        elif op == "LOOP":
+            lp = parse_loop_args(args)
+            lenv = dict(slots)
+            for vn, vi in lp.inits:
+                sl = slots[f"__lp_{ins.reg}_{vn}"]; lenv[vn] = sl
+                emit_expr(vi, slots); a.stur_x29(0, sl)
+            lh, le = fresh("lh"), fresh("le")
+            a.label(lh)
+            emit_expr(lp.cond, lenv); a.cbz(0, le)
+            lfok = fresh("fok"); a.cbnz(19, lfok); emit_trap(AX_ERR_FUEL_EXHAUSTED); a.label(lfok)
+            a.sub_imm(19, 19, 1)
+            for vn, vnxt in lp.steps:
+                emit_expr(vnxt, lenv); a.stur_x29(0, slots[f"__lpn_{ins.reg}_{vn}"])
+            for vn, _ in lp.steps:
+                a.ldur_x29(0, slots[f"__lpn_{ins.reg}_{vn}"]); a.stur_x29(0, lenv[vn])
+            a.b(lh)
+            a.label(le)
+            emit_expr(lp.yield_expr, lenv); a.stur_x29(0, ds)
+        elif op == "CALL":
+            tgt = args.split()[0]
+            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
+            ral = [x.strip() for x in inner.split(",") if x.strip()]
+            for x in ral: emit_expr(x, slots); a.push_x(0)
+            for i in range(len(ral) - 1, -1, -1): a.pop_x(i)
+            a.bl(f"fn_{_c_ident(tgt)}")
+            lcok = fresh("cok"); a.cbz(1, lcok); a.b(lbl_err); a.label(lcok)
+            a.stur_x29(0, ds)
+        else:
+            raise CodegenSecurityError(f"Opcode '{op}' not supported in AArch64 backend")
+
+    m_w = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", node.ret_expr.strip())
+    if m_w and m_w.group(1) in ("Err", "Rejected", "Escalated"):
+        emit_trap(AX_ERR_GUARD_FAILED)
+    else:
+        emit_expr(m_w.group(2).strip() if m_w else node.ret_expr.strip(), slots)
+        if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
+
+    a.label(lbl_ok)
+    a.mov_imm64(1, AX_ERR_NONE)
+    a.label(lbl_err)
+    a.mov_x29_to_sp()
+    a.ldp_post_x29_x30()
+    a.ret()
diff -ruN v2.0.0-quarantined-baseline/axiomc/experimental/codegen_gpu.py wt_phase17/axiomc/experimental/codegen_gpu.py
--- v2.0.0-quarantined-baseline/axiomc/experimental/codegen_gpu.py  1970-01-01 00:00:00.000000000 +0000
+++ wt_phase17/axiomc/experimental/codegen_gpu.py   2026-12-13 01:53:39.266611217 +0000
@@ -0,0 +1,317 @@
+"""
+Multi-Backend GPU Compute Kernel Generator (`WGSL` WebGPU + `CUDA` `.cu` — `axiomc/codegen_gpu.py` — Phase 12 v1.0.0).
+
+Lowers verified AXIOM-0 `@core`, `@tensor`, `@systems`, and `@finance` capsules into
+bounds-checked, zero-allocation data-parallel GPU compute kernels:
+  - WebGPU Shading Language (`.wgsl`, `@compute @workgroup_size(64)`)
+  - NVIDIA CUDA C++ (`.cu`, `extern "C" __global__ void`)
+Every emitted kernel preserves total-flow safety (division-by-zero guards, non-finite clamp,
+and fuel-bounded `Steps<=N` loop termination on every GPU thread!).
+"""
+import ast
+from dataclasses import dataclass
+import hashlib
+import re
+from typing import Dict, List, Tuple
+
+from ..ast_nodes import (
+    NodeDecl, ProgramAST, is_systems_type, is_tensor_type,
+    parse_loop_args, parse_steps_budget, systems_bitwidth,
+)
+from ..codegen_c import CodegenSecurityError, _c_ident
+from ..ir import compute_node_merkle_hash
+from ..multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints
+
+
+@dataclass
+class GPUKernelArtifact:
+    target: str  # "wgsl" | "cuda"
+    kernel_name: str
+    node_merkle_hash: str
+    source_code: str
+    sha256: str
+    workgroup_size: int
+    param_count: int
+
+
+def _gpu_expr(expr: str, vmap: Dict[str, str], is_fp: bool, target: str, dec_scale: int = 0) -> str:
+    s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if (dec_scale > 0 and not is_fp) else expr.strip()
+    if not s or any(ch in s for ch in (";", "/*", "*/", "#", "\\", '"', "'")):
+        raise CodegenSecurityError(f"Forbidden GPU token in '{s}'")
+    py_s = re.sub(
+        r"%([A-Za-z0-9_]+)", r"__AXR_\1",
+        re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))),
+    )
+    smap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in vmap.items()}
+    tree = ast.parse(py_s, mode="eval").body
+
+    def ev(nd: ast.AST) -> str:
+        if isinstance(nd, ast.Constant):
+            if isinstance(nd.value, bool): return "true" if nd.value else "false"
+            if isinstance(nd.value, (int, float)):
+                if is_fp:
+                    val = repr(float(nd.value))
+                    return f"f32({val})" if target == "wgsl" else f"((double){val})"
+                return f"{int(nd.value)}i" if target == "wgsl" else f"((long long){int(nd.value)}LL)"
+        if isinstance(nd, ast.Name):
+            if nd.id not in smap:
+                raise CodegenSecurityError(f"Unknown GPU symbol '{nd.id}' in '{expr}'")
+            return smap[nd.id]
+        if isinstance(nd, ast.UnaryOp):
+            if isinstance(nd.op, ast.USub): return f"(-({ev(nd.operand)}))"
+            if isinstance(nd.op, ast.UAdd): return ev(nd.operand)
+            if isinstance(nd.op, ast.Not): return f"(!({ev(nd.operand)}))"
+            if isinstance(nd.op, ast.Invert): return f"(~({ev(nd.operand)}))"
+        if isinstance(nd, ast.BinOp):
+            l, r = ev(nd.left), ev(nd.right)
+            bmap = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^"}
+            sym = bmap.get(type(nd.op))
+            if sym: return f"(({l}) {sym} ({r}))"
+        if isinstance(nd, ast.BoolOp):
+            j = " && " if isinstance(nd.op, ast.And) else " || "
+            return "(" + j.join(f"({ev(v)})" for v in nd.values) + ")"
+        if isinstance(nd, ast.Compare):
+            opm = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
+            parts, lc = [], ev(nd.left)
+            for co, comp in zip(nd.ops, nd.comparators):
+                rc = ev(comp); parts.append(f"(({lc}) {opm[type(co)]} ({rc}))"); lc = rc
+            return "(" + " && ".join(parts) + ")"
+        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("max", "min") and len(nd.args) == 2:
+            a0, a1 = ev(nd.args[0]), ev(nd.args[1])
+            if target == "wgsl":
+                return f"{nd.func.id}({a0}, {a1})"
+            return f"(({a0}) {'>' if nd.func.id == 'max' else '<'} ({a1}) ? ({a0}) : ({a1}))"
+        raise CodegenSecurityError(f"Unsupported GPU AST node: {type(nd).__name__}")
+
+    return ev(tree)
+
+
+def emit_wgsl_kernel(prog: ProgramAST, workgroup_size: int = 64) -> GPUKernelArtifact:
+    """Emits a WebGPU Shading Language (`.wgsl`) compute shader executing the entry `@node` over arrays."""
+    node = prog.nodes[0]
+    nh = compute_node_merkle_hash(node)
+    kname = f"ax_wgsl_{_c_ident(node.name)}"
+    is_fp = (prog.profile == "@tensor") or is_tensor_type(node.out_type)
+    is_sys = (prog.profile == "@systems") or is_systems_type(node.out_type)
+    dec_scale = get_node_decimal_scale(node) if prog.profile == "@finance" else 0
+    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
+    wt = "f32" if is_fp else ("u32" if is_sys else "i32")
+    zero_lit = "0.0" if is_fp else ("0u" if is_sys else "0i")
+    fuel_budget = parse_steps_budget(node.budget) or 0
+
+    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
+    lines = [
+        f"// AUTO-GENERATED BY AXIOM-0 v1.0.0 WGSL GPU BACKEND",
+        f"// Capsule: @node {node.name} ({nh}) | Profile: {prog.profile} | Fuel: Steps<={fuel_budget}",
+        "",
+        f"struct AxParams {{ count: u32, }};",
+        "@group(0) @binding(0) var<uniform> ax_meta: AxParams;",
+    ]
+    for i, (pn, _) in enumerate(params):
+        lines.append(f"@group(0) @binding({i + 1}) var<storage, read> in_{_c_ident(pn)}: array<{wt}>;")
+    out_bind = len(params) + 1
+    lines.extend([
+        f"@group(0) @binding({out_bind}) var<storage, read_write> out_val: array<{wt}>;",
+        f"@group(0) @binding({out_bind + 1}) var<storage, read_write> out_err: array<u32>;",
+        "",
+        f"@compute @workgroup_size({workgroup_size})",
+        f"fn {kname}(@builtin(global_invocation_id) gid: vec3<u32>) {{",
+        "    let idx: u32 = gid.x;",
+        "    if (idx >= ax_meta.count) { return; }",
+        "    out_err[idx] = 0u;",
+    ])
+    if fuel_budget > 0:
+        lines.append(f"    var ax_fuel: u32 = {fuel_budget}u;")
+
+    vmap: Dict[str, str] = {}
+    for pn, _ in params:
+        vn = f"p_{_c_ident(pn)}"
+        lines.append(f"    let {vn}: {wt} = in_{_c_ident(pn)}[idx];")
+        vmap[pn] = vn
+
+    for ins in node.body:
+        rc, op, args = f"r_{_c_ident(ins.reg)}", ins.op, ins.args.strip()
+        if op in ("CONST", "VAL"):
+            e = _gpu_expr(args, vmap, is_fp, "wgsl", dec_scale=dec_scale)
+            lines.append(f"    let {rc}: {wt} = {wt}({e});")
+        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, is_fp, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, is_fp, "wgsl", dec_scale)
+            sym = {"ADD": "+", "DADD": "+", "SUB": "-", "DSUB": "-", "MUL": "*"}[op]
+            lines.append(f"    let {rc}: {wt} = {wt}({a0}) {sym} {wt}({a1});")
+        elif op == "DMUL":
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, False, "wgsl", dec_scale)
+            lines.append(f"    let {rc}: {wt} = ({wt}({a0}) * {wt}({a1})) / {wt}({dec_factor});")
+        elif op in ("DIV", "DDIV"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, False, "wgsl", dec_scale)
+            lines.append(f"    let {rc}_den: {wt} = {wt}({a1});")
+            lines.append(f"    if ({rc}_den == {zero_lit}) {{ out_err[idx] = 1006u; out_val[idx] = {zero_lit}; return; }}")
+            num_s = f"({wt}({a0}) * {wt}({dec_factor}))" if op == "DDIV" else f"{wt}({a0})"
+            lines.append(f"    let {rc}: {wt} = {num_s} / {rc}_den;")
+        elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl"), _gpu_expr(ps[1], vmap, False, "wgsl")
+            sym = {"BAND": "&", "BOR": "|", "BXOR": "^", "SHL": "<<", "SHR": ">>"}[op]
+            lines.append(f"    let {rc}: {wt} = u32({a0}) {sym} u32({a1});")
+        elif op == "BNOT":
+            a0 = _gpu_expr(args.strip("[]"), vmap, False, "wgsl")
+            lines.append(f"    let {rc}: {wt} = ~u32({a0});")
+        elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, True, "wgsl"), _gpu_expr(ps[1], vmap, True, "wgsl")
+            if op == "FDIV":
+                lines.append(f"    let {rc}_den: f32 = {a1};")
+                lines.append(f"    if ({rc}_den == 0.0) {{ out_err[idx] = 1006u; out_val[idx] = 0.0; return; }}")
+                lines.append(f"    let {rc}: f32 = ({a0}) / {rc}_den;")
+            else:
+                sym = {"FADD": "+", "FSUB": "-", "FMUL": "*"}[op]
+                lines.append(f"    let {rc}: f32 = ({a0}) {sym} ({a1});")
+        elif op == "FCLAMP":
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            lines.append(f"    let {rc}: f32 = clamp({_gpu_expr(ps[0], vmap, True, 'wgsl')}, {_gpu_expr(ps[1], vmap, True, 'wgsl')}, {_gpu_expr(ps[2], vmap, True, 'wgsl')});")
+        elif op == "FABS":
+            lines.append(f"    let {rc}: f32 = abs({_gpu_expr(args.strip('[]'), vmap, True, 'wgsl')});")
+        elif op == "GUARD":
+            cond_s = args.split("ELSE", 1)[0].strip()
+            lines.append(f"    if (!({_gpu_expr(cond_s, vmap, is_fp, 'wgsl', dec_scale)})) {{ out_err[idx] = 1001u; out_val[idx] = {zero_lit}; return; }}")
+            lines.append(f"    let {rc}: {wt} = {wt}(1);")
+        elif op == "LOOP":
+            lp = parse_loop_args(args)
+            lenv = dict(vmap)
+            for vn, vi in lp.inits:
+                lv = f"{rc}_lv_{_c_ident(vn)}"; lenv[vn] = lv
+                lines.append(f"    var {lv}: {wt} = {wt}({_gpu_expr(vi, vmap, is_fp, 'wgsl', dec_scale)});")
+            lines.append(f"    loop {{")
+            lines.append(f"        if (!({_gpu_expr(lp.cond, lenv, is_fp, 'wgsl', dec_scale)})) {{ break; }}")
+            lines.append(f"        if (ax_fuel == 0u) {{ out_err[idx] = 1013u; out_val[idx] = {zero_lit}; return; }}")
+            lines.append(f"        ax_fuel = ax_fuel - 1u;")
+            for vn, vnxt in lp.steps:
+                lines.append(f"        let {rc}_n_{_c_ident(vn)}: {wt} = {wt}({_gpu_expr(vnxt, lenv, is_fp, 'wgsl', dec_scale)});")
+            for vn, _ in lp.steps:
+                lines.append(f"        {lenv[vn]} = {rc}_n_{_c_ident(vn)};")
+            lines.append("    }")
+            lines.append(f"    let {rc}: {wt} = {wt}({_gpu_expr(lp.yield_expr, lenv, is_fp, 'wgsl', dec_scale)});")
+        else:
+            raise CodegenSecurityError(f"Opcode '{op}' not supported in WGSL kernel backend")
+        vmap[ins.reg] = rc
+
+    ret_e = _gpu_expr(node.ret_expr.strip(), vmap, is_fp, "wgsl", dec_scale)
+    lines.extend([f"    out_val[idx] = {wt}({ret_e});", "}", ""])
+    src = "\n".join(lines)
+    return GPUKernelArtifact("wgsl", kname, nh, src, hashlib.sha256(src.encode("utf-8")).hexdigest(), workgroup_size, len(params))
+
+
+def emit_cuda_kernel(prog: ProgramAST, workgroup_size: int = 64) -> GPUKernelArtifact:
+    """Emits an NVIDIA CUDA C++ (`.cu`) data-parallel kernel executing the entry `@node` over arrays."""
+    node = prog.nodes[0]
+    nh = compute_node_merkle_hash(node)
+    kname = f"ax_cuda_{_c_ident(node.name)}"
+    is_fp = (prog.profile == "@tensor") or is_tensor_type(node.out_type)
+    is_sys = (prog.profile == "@systems") or is_systems_type(node.out_type)
+    dec_scale = get_node_decimal_scale(node) if prog.profile == "@finance" else 0
+    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
+    out_bw = systems_bitwidth(node.out_type) if is_sys else 64
+    out_mask = ((1 << out_bw) - 1) if (is_sys and out_bw < 64) else None
+    ct = "double" if is_fp else ("unsigned long long" if is_sys else "long long")
+    zero_lit = "0.0" if is_fp else ("0ULL" if is_sys else "0LL")
+    fuel_budget = parse_steps_budget(node.budget) or 0
+
+    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
+    sig_parts = [f"const {ct}* in_{_c_ident(pn)}" for pn, _ in params] + [f"{ct}* out_val", "int* out_err", "unsigned int count"]
+    lines = [
+        f"/* AUTO-GENERATED BY AXIOM-0 v1.0.0 CUDA GPU BACKEND */",
+        f"/* Capsule: @node {node.name} ({nh}) | Profile: {prog.profile} | Fuel: Steps<={fuel_budget} */",
+        "#include <math.h>",
+        "",
+        f'extern "C" __global__ void {kname}({", ".join(sig_parts)}) {{',
+        "    unsigned int idx = blockIdx.x * blockDim.x + threadIdx.x;",
+        "    if (idx >= count) return;",
+        "    out_err[idx] = 0;",
+    ]
+    if fuel_budget > 0:
+        lines.append(f"    unsigned int ax_fuel = {fuel_budget}U;")
+
+    vmap: Dict[str, str] = {}
+    for pn, _ in params:
+        vn = f"p_{_c_ident(pn)}"
+        lines.append(f"    {ct} {vn} = in_{_c_ident(pn)}[idx];")
+        vmap[pn] = vn
+
+    for ins in node.body:
+        rc, op, args = f"r_{_c_ident(ins.reg)}", ins.op, ins.args.strip()
+        if op in ("CONST", "VAL"):
+            lines.append(f"    {ct} {rc} = ({ct})({_gpu_expr(args, vmap, is_fp, 'cuda', dec_scale)});")
+        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, is_fp, "cuda", dec_scale), _gpu_expr(ps[1], vmap, is_fp, "cuda", dec_scale)
+            sym = {"ADD": "+", "DADD": "+", "SUB": "-", "DSUB": "-", "MUL": "*"}[op]
+            lines.append(f"    {ct} {rc} = ({ct})(({a0}) {sym} ({a1}));")
+        elif op == "DMUL":
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda", dec_scale), _gpu_expr(ps[1], vmap, False, "cuda", dec_scale)
+            lines.append(f"    {ct} {rc} = (({a0}) * ({a1})) / {dec_factor}LL;")
+        elif op in ("DIV", "DDIV"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda", dec_scale), _gpu_expr(ps[1], vmap, False, "cuda", dec_scale)
+            lines.append(f"    {ct} {rc}_den = ({ct})({a1});")
+            lines.append(f"    if ({rc}_den == {zero_lit}) {{ out_err[idx] = 1006; out_val[idx] = {zero_lit}; return; }}")
+            num_s = f"(({a0}) * {dec_factor}LL)" if op == "DDIV" else f"({a0})"
+            lines.append(f"    {ct} {rc} = ({ct})({num_s} / {rc}_den);")
+        elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda"), _gpu_expr(ps[1], vmap, False, "cuda")
+            sym = {"BAND": "&", "BOR": "|", "BXOR": "^", "SHL": "<<", "SHR": ">>"}[op]
+            lines.append(f"    {ct} {rc} = (unsigned long long)({a0}) {sym} (unsigned long long)({a1});")
+        elif op == "BNOT":
+            a0 = _gpu_expr(args.strip("[]"), vmap, False, "cuda")
+            lines.append(f"    {ct} {rc} = ~((unsigned long long)({a0}));")
+        elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            a0, a1 = _gpu_expr(ps[0], vmap, True, "cuda"), _gpu_expr(ps[1], vmap, True, "cuda")
+            if op == "FDIV":
+                lines.append(f"    double {rc}_den = ({a1});")
+                lines.append(f"    if ({rc}_den == 0.0) {{ out_err[idx] = 1006; out_val[idx] = 0.0; return; }}")
+                lines.append(f"    double {rc} = ({a0}) / {rc}_den;")
+            else:
+                sym = {"FADD": "+", "FSUB": "-", "FMUL": "*"}[op]
+                lines.append(f"    double {rc} = ({a0}) {sym} ({a1});")
+        elif op == "FCLAMP":
+            ps = [p.strip() for p in args.strip("[]").split(",")]
+            x, lo, hi = _gpu_expr(ps[0], vmap, True, "cuda"), _gpu_expr(ps[1], vmap, True, "cuda"), _gpu_expr(ps[2], vmap, True, "cuda")
+            lines.append(f"    double {rc}_x = ({x});")
+            lines.append(f"    double {rc} = ({rc}_x < ({lo})) ? ({lo}) : (({rc}_x > ({hi})) ? ({hi}) : {rc}_x);")
+        elif op == "FABS":
+            lines.append(f"    double {rc} = fabs(({_gpu_expr(args.strip('[]'), vmap, True, 'cuda')}));")
+        elif op == "GUARD":
+            cond_s = args.split("ELSE", 1)[0].strip()
+            lines.append(f"    if (!({_gpu_expr(cond_s, vmap, is_fp, 'cuda', dec_scale)})) {{ out_err[idx] = 1001; out_val[idx] = {zero_lit}; return; }}")
+            lines.append(f"    {ct} {rc} = ({ct})1;")
+        elif op == "LOOP":
+            lp = parse_loop_args(args)
+            lenv = dict(vmap)
+            for vn, vi in lp.inits:
+                lv = f"{rc}_lv_{_c_ident(vn)}"; lenv[vn] = lv
+                lines.append(f"    {ct} {lv} = ({ct})({_gpu_expr(vi, vmap, is_fp, 'cuda', dec_scale)});")
+            lines.append(f"    while ({_gpu_expr(lp.cond, lenv, is_fp, 'cuda', dec_scale)}) {{")
+            lines.append(f"        if (ax_fuel == 0U) {{ out_err[idx] = 1013; out_val[idx] = {zero_lit}; return; }}")
+            lines.append("        ax_fuel--;")
+            for vn, vnxt in lp.steps:
+                lines.append(f"        {ct} {rc}_n_{_c_ident(vn)} = ({ct})({_gpu_expr(vnxt, lenv, is_fp, 'cuda', dec_scale)});")
+            for vn, _ in lp.steps:
+                lines.append(f"        {lenv[vn]} = {rc}_n_{_c_ident(vn)};")
+            lines.append("    }")
+            lines.append(f"    {ct} {rc} = ({ct})({_gpu_expr(lp.yield_expr, lenv, is_fp, 'cuda', dec_scale)});")
+        else:
+            raise CodegenSecurityError(f"Opcode '{op}' not supported in CUDA kernel backend")
+        vmap[ins.reg] = rc
+
+    ret_e = _gpu_expr(node.ret_expr.strip(), vmap, is_fp, "cuda", dec_scale)
+    if out_mask is not None:
+        lines.append(f"    out_val[idx] = (({ct})({ret_e})) & {out_mask}ULL;")
+    else:
+        lines.append(f"    out_val[idx] = ({ct})({ret_e});")
+    lines.extend(["}", ""])
+    src = "\n".join(lines)
+    return GPUKernelArtifact("cuda", kname, nh, src, hashlib.sha256(src.encode("utf-8")).hexdigest(), workgroup_size, len(params))
diff -ruN v2.0.0-quarantined-baseline/axiomc/mcp_server.py wt_phase17/axiomc/mcp_server.py
--- v2.0.0-quarantined-baseline/axiomc/mcp_server.py    2026-12-13 01:53:39.145466325 +0000
+++ wt_phase17/axiomc/mcp_server.py 2026-12-13 01:53:39.267452097 +0000
@@ -29,9 +29,9 @@
 from typing import Any, BinaryIO, Dict, List, Optional, Tuple

 from . import __version__
-from .codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
+from .experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
 from .codegen_wasm import generate_wasm_module
-from .codegen_aarch64 import generate_aarch64_elf
+from .experimental.codegen_aarch64 import generate_aarch64_elf
 from .codegen_x86_64 import generate_x86_64_elf
 from .gbnf_gen import generate_scoped_gbnf
 from .infer_bridge import generate_return_gbnf
@@ -67,7 +67,7 @@
     {"name": "axiom_pkg_publish", "description": "Verify and publish an AXIOM-0 module into a content-addressed Merkle Package Registry.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "registry_dir": {"type": "string"}}, "required": ["source"]}},
     {"name": "axiom_replay_verify", "description": "Deterministically replay and cryptographically verify an ExecutionTape JSON offline across C11 and WebAssembly 1.0.", "inputSchema": {"type": "object", "properties": {"tape_json": {"type": "string"}, "targets": {"type": "array", "items": {"type": "string"}}}, "required": ["tape_json"]}},
     {"name": "axiom_build_x86_64", "description": "Verify and directly emit a standalone static Linux x86-64 ELF64 binary with zero external GCC/AS/LD.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"]}},
-    {"name": "axiom_emit_gpu", "description": "Verify and emit a WebGPU WGSL or NVIDIA CUDA data-parallel GPU compute kernel.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "target": {"type": "string", "enum": ["wgsl", "cuda"]}}, "required": ["source", "target"]}},
+    {"name": "axiom_emit_gpu", "description": "[EXPERIMENTAL PROTOTYPE — NOT SILICON-VERIFIED] Emit an experimental WGSL or CUDA prototype (requires experimental_ack=true).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "target": {"type": "string", "enum": ["wgsl", "cuda"]}, "experimental_ack": {"type": "boolean"}}, "required": ["source", "target"]}},
     {"name": "axiom_infer_gbnf", "description": "Derive strict type-directed GBNF decoding grammar for structured @infer Record/Union/Enum outputs.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "infer_name": {"type": "string"}}, "required": ["source"]}},
     {"name": "axiom_synth", "description": "Synthesize exact integer constants for ?c_<name> holes via CEGIS SMT solver and return canonical L1.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}}, "required": ["source"]}},
     {"name": "axiom_graph_open", "description": "Open a live transactional Merkle-DAG graph workspace in RAM for incremental ~60-token capsule patching.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "profile": {"type": "string"}, "workspace_id": {"type": "string"}}}},
@@ -75,7 +75,7 @@
     {"name": "axiom_graph_impact", "description": "Compute exact forward/reverse dependency cone and BODY_ONLY_CHANGE vs CONTRACT_CHANGE impact in a live graph workspace.", "inputSchema": {"type": "object", "properties": {"workspace_id": {"type": "string"}, "target": {"type": "string"}, "proposed_declaration_l1": {"type": "string"}}, "required": ["workspace_id", "target"]}},
     {"name": "axiom_graph_commit", "description": "Verify 100% proved workspace integrity and atomically commit canonical .ax and .l0 artifacts.", "inputSchema": {"type": "object", "properties": {"workspace_id": {"type": "string"}, "out_ax_path": {"type": "string"}, "out_l0_path": {"type": "string"}}, "required": ["workspace_id"]}},
     {"name": "axiom_step_check", "description": "Run incremental step-by-step verification and early UNSAT dead-branch / budget / taint pruning on a partial capsule body.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "candidate_line": {"type": "string"}, "node": {"type": "string"}, "include_next_gbnf": {"type": "boolean"}}, "required": ["source"]}},
-    {"name": "axiom_build_aarch64", "description": "Verify and directly emit a standalone static Linux AArch64 (ARM64) ELF64 binary with zero external GCC/AS/LD.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"]}},
+    {"name": "axiom_build_aarch64", "description": "[EXPERIMENTAL PROTOTYPE — NOT EXECUTED ON ARM64 IN CI] Emit an experimental AArch64 ELF64 prototype (requires experimental_ack=true).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "experimental_ack": {"type": "boolean"}}, "required": ["source"]}},
 ]

 MCP_RESOURCES_SPEC: List[Dict[str, Any]] = [
@@ -259,6 +259,8 @@
             return {"status": "REJECTED", "error": str(exc)}

     def _tool_build_aarch64(self, args: Dict[str, Any]) -> Dict[str, Any]:
+        if not args.get("experimental_ack", False):
+            return {"status": "REJECTED_EXPERIMENTAL_GATE", "experimental": True, "error": "aarch64 is an unverified experimental prototype in 0.9.0-alpha; pass experimental_ack=true."}
         chk = self._tool_check({"source": args["source"]})
         if chk.get("status") != "PROVED":
             return chk
@@ -358,6 +360,8 @@
         return {"status": "OK", "infer_name": decl.name, "out_type": decl.out_type, "gbnf": generate_return_gbnf(decl, tmap)}

     def _tool_emit_gpu(self, args: Dict[str, Any]) -> Dict[str, Any]:
+        if not args.get("experimental_ack", False):
+            return {"status": "REJECTED_EXPERIMENTAL_GATE", "experimental": True, "error": "wgsl/cuda are unverified experimental prototypes in 0.9.0-alpha; pass experimental_ack=true."}
         chk = self._tool_check({"source": args["source"]})
         if chk.get("status") != "PROVED":
             return chk
diff -ruN v2.0.0-quarantined-baseline/docs/autonomous-multi-backend.md wt_phase17/docs/autonomous-multi-backend.md
--- v2.0.0-quarantined-baseline/docs/autonomous-multi-backend.md    2026-12-13 01:53:39.150676814 +0000
+++ wt_phase17/docs/autonomous-multi-backend.md 2026-12-13 01:55:37.835687466 +0000
@@ -1,14 +1,6 @@
-# Autonomous Native Compiler & Multi-Backend Silicon Architecture (`v1.0.0`)
+# Standalone Subset Compiler & Codegen Backends (`0.9.0-alpha`)

-AXIOM-0 `v1.0.0` closes Phase 12 (Gap 12 — Bootstrap Decoupling & Multi-Backend Compilation):
-
-1. **Autonomous Single-Binary Compiler (`native/axiom_native.c` -> `axiom-native`):**
-   - Pure C11 with zero external runtime dependencies (no Python, no SciPy, no GCC/AS/LD).
-   - Binary size `~50 KB` (`< 20 MB` target) and startup `< 2 ms` (`< 10 ms` target).
-   - Includes FIPS 180-4 SHA-256, LL(1) parser, profile/fuel/capability verifier, `TEST:` vector gate, direct `x86-64` ELF64 emitter, direct WebAssembly 1.0 encoder, WGSL/CUDA GPU kernel emitter, native evaluator, and L0 binary transcoder.
-2. **Direct Zero-Toolchain Linux `x86-64` ELF64 Backend (`axiomc/codegen_x86_64.py`):**
-   - Compiles AXIOM-0 AST directly into raw `x86-64` machine instructions wrapped in a `~1.3 KB` static ELF64 executable (`PT_LOAD` at `0x400000`) with hardware overflow (`jo`), divide-by-zero, shift-OOB, and `r12` fuel traps.
-3. **Data-Parallel GPU Compute Kernels (`axiomc/codegen_gpu.py`):**
-   - Emits bounds-checked WebGPU Shading Language (`.wgsl`, `@compute @workgroup_size(64)`) and NVIDIA CUDA C++ (`.cu`, `extern "C" __global__ void`) kernels preserving total-flow safety and fuel termination on every thread.
-4. **4-Way Silicon Parity:**
-   - Verified bit-for-bit identical outcomes across **Direct `x86-64` ELF64 === Native C11 === WebAssembly 1.0 === Autonomous `axiom-native`**.
+- **C11 (`codegen_c.py` + `runtime/axiom_rt.h`):** Primary production reference backend with checked `Int64`/`Decimal<S>` arithmetic.
+- **Direct `x86_64` ELF64 (`codegen_x86_64.py`):** Freestanding scalar Linux `x86_64` emitter (`<= 6` scalar parameters).
+- **WebAssembly 1.0 (`codegen_wasm.py`):** Stack-machine emitter; `Int64` overflow trap parity with C11 is scheduled for Phase 23.
+- **Experimental Prototypes (`axiomc/experimental/`):** `aarch64`, `wgsl`, and `cuda` require `--experimental-target` and are excluded from parity claims.
diff -ruN v2.0.0-quarantined-baseline/docs/evals.md wt_phase17/docs/evals.md
--- v2.0.0-quarantined-baseline/docs/evals.md   2026-12-13 01:53:39.151003464 +0000
+++ wt_phase17/docs/evals.md    2026-12-13 01:55:37.835480466 +0000
@@ -1,3 +1,3 @@
-# Anti-Slop Empirical Evals (`evals/run_evals.py`)
+# Internal Fault-Injection Checks (`evals/run_evals.py`)

-Run `make evals` to reproduce the 10-task comparison: **100.0% static slop capture in AXIOM-0 (10/10)** vs **20.0% Rust** vs **0.0% Python 3**, with **100.0% `pass@2`** repair convergence and **100.0% Zero-GC C11 `-Werror`** compilation.
+`evals/run_evals.py` and `evals/run_live_llm_evals.py --backend simulated` are **deterministic internal compiler fault-injection checks** over hand-written fixture pairs (no LLM is invoked in `simulated` mode, and Python/Rust columns in legacy fixtures are static annotations rather than executed compiler runs). Pre-registered live multi-LLM evaluation is scheduled for Phase 25 (`AX-EVAL-PROTO-001`).
diff -ruN v2.0.0-quarantined-baseline/docs/ffi-and-wasm.md wt_phase17/docs/ffi-and-wasm.md
--- v2.0.0-quarantined-baseline/docs/ffi-and-wasm.md    2026-12-13 01:53:39.151232284 +0000
+++ wt_phase17/docs/ffi-and-wasm.md 2026-12-13 01:55:37.836202936 +0000
@@ -1,12 +1,3 @@
-# Capability-FFI (`@extern @cap`) & WebAssembly/WASI Backend (`v0.8.0`)
+# Capability-FFI (`@extern @cap`) & WebAssembly 1.0 (`0.9.0-alpha`)

-## 1. Capability-Isolated Foreign Function Interface (`@extern @cap`)
-External C/Rust/WASI libraries (SQLite, Postgres, HTTP) are bound via `@extern`:
-- Every `@extern` must declare `CAP:`, `OP:` (validated against `ALLOW`/`DENY`), `ABI: C|WASI`, `SYMBOL:`, and **mandatory `OUT: <Type><Origin:External>`**.
-- Return values are automatically tainted as `<Origin:External>` and **cannot** enter effectful calls until verified by a `GATE` barrier.
-- SMT treats `@extern` returns as unconstrained symbolic integers and injects deterministic `GATE` inequalities into path assumptions.
-
-## 2. WebAssembly 1.0 & WASI Component Model Backend
-- `axiom build --target wasm app.ax -o app.wasm`: emits a spec-compliant W3C WebAssembly 1.0 binary (`\x00asm\x01\x00\x00\x00`) with bounded Zero-GC Linear Memory and capability-scoped `(import "axiom:<Cap>" "<symbol>")` bindings.
-- `axiom emit-wat app.ax` / `axiom emit-wit app.ax`: emits WebAssembly Text (`.wat`) and WASI Component Model 0.2 (`.wit`) interfaces.
-- `axiom mcp` exposes `axiom_build_wasm` and `axiom_run_wasm` (10 tools total).
+`@extern` binds C/WASI host functions with mandatory `<Origin:External>` return annotations. Note: interprocedural taint declassification rules and WebAssembly `Int64` overflow trap parity are under active hardening in Phases 20 and 23.
diff -ruN v2.0.0-quarantined-baseline/docs/graph-typed-gbnf-pruning.md wt_phase17/docs/graph-typed-gbnf-pruning.md
--- v2.0.0-quarantined-baseline/docs/graph-typed-gbnf-pruning.md    2026-12-13 01:53:39.151425944 +0000
+++ wt_phase17/docs/graph-typed-gbnf-pruning.md 2026-12-13 01:55:37.835784396 +0000
@@ -1,15 +1,5 @@
-# Live Transactional Graph Workspace, Operand-Typed GBNF & Early UNSAT Pruning (`v1.3.0`)
+# Graph Workspace, Operand-Typed GBNF & Step Pruning (`0.9.0-alpha`)

-AXIOM-0 `v1.3.0` closes Phase 15 (Gap 22 — `AX-GRAPH`, governed by `AX-ADR-001` ADR-001.6):
-
-1. **Live Transactional Semantic Graph Workspace (`axiomc/graph_workspace.py`, MCP `axiom_graph_*`):**
-   - Keeps a live Merkle-DAG in RAM inside `axiom mcp` (`axiom_graph_open`, `axiom_graph_upsert`, `axiom_graph_impact`, `axiom_graph_commit`).
-   - Accepts ~60-token single-declaration patches instead of re-sending full `.ax` files.
-   - Differentiates `BODY_ONLY_CHANGE` (0 callers invalidated!) vs `CONTRACT_CHANGE` (re-verifies ONLY the reverse-dependency cone in `< 5 ms` on 50+ capsule graphs), rolling back atomically on any proof failure.
-
-2. **Strictly Operand-Typed & Epistemic Taint-Aware Scoped GBNF (`axiomc/gbnf_gen.py`):**
-   - Completely removes the `[^\n;]+` wildcard.
-   - Enforces exact operand arity, type compatibility (`int-atom`, `float-atom`, `str-atom`, `stream-reg`, `task-reg`, `map-atom`, `slice-atom`), and **logit-level epistemic taint isolation** (un-gated `<Origin:Model|External>` registers are grammatically excluded from `CALL`, `SPAWN`, `SEND`, `PERSIST_STORE`, and `PERSIST_DELTA`).
-
-3. **Incremental Step-by-Step Verification & Early UNSAT Pruning (`axiomc/step_checker.py`, `axiom step-check`, MCP `axiom_step_check`):**
-   - Evaluates partial SSA prefixes and immediately prunes unreachable contradictory `GUARD` branches (`PRUNE_UNSAT_DEAD_BRANCH`), budget overflows (`PRUNE_BUDGET_EXCEEDED`), unguarded `DIV` by zero (`PRUNE_DIV_BY_ZERO`), and taint/cap leaks (`PRUNE_TAINT_OR_CAP`).
+- **`axiomc/graph_workspace.py`:** In-memory transactional capsule graph re-verifying reverse dependency cones on contract edits (~15–30 ms on a 55-node synthetic graph in Python).
+- **`axiomc/gbnf_gen.py`:** Scoped GBNF generator restricting operand types and direct register taint.
+- **`axiomc/step_checker.py`:** Partial-body constraint feasibility check (hardening against `SMTUnknown` fail-open scheduled in Phase 18).
diff -ruN v2.0.0-quarantined-baseline/docs/index.md wt_phase17/docs/index.md
--- v2.0.0-quarantined-baseline/docs/index.md   2026-12-13 01:53:39.151591114 +0000
+++ wt_phase17/docs/index.md    2026-12-13 01:55:37.835270606 +0000
@@ -1,3 +1,3 @@
-# AXIOM-0 (`v1.0.0`): Post-Anthropocentric Software Synthesis
+# AXIOM-0 (`0.9.0-alpha` Research Preview)

-Stub-free `@core` + persistent `axiom mcp` (`< 5 ms`) + `axiom lsp` + `axiom query` + Type-Directed Scoped `GBNF` + 100% Anti-Slop Evals.
+Experimental contract-checked SSA capsule DSL and Zero-GC C11 linear-arena runtime. See `spec/SPEC_v0.9_Semantic_Draft.md` for normative semantics and explicit `0.9.x` out-of-scope boundaries, and `REMEDIATION_STATUS_v0.9.0-alpha.md` for active post-audit remediation status.
diff -ruN v2.0.0-quarantined-baseline/docs/mcp-lsp-query.md wt_phase17/docs/mcp-lsp-query.md
--- v2.0.0-quarantined-baseline/docs/mcp-lsp-query.md   2026-12-13 01:53:39.151925704 +0000
+++ wt_phase17/docs/mcp-lsp-query.md    2026-12-13 01:55:37.835926376 +0000
@@ -1,5 +1,5 @@
-# AI-Native DX: Persistent MCP Server, Live LSP & Semantic Merkle Query
+# Local MCP Server, LSP & Capsule Query (`0.9.0-alpha`)

-- **`axiom mcp`:** Persistent JSON-RPC 2.0 (`2024-11-05`) server over dual stdio (newline + `Content-Length:`) exposing tools and resources with `< 5 ms` warm checks and C11 executions.
-- **`axiom lsp`:** Real-time `!AXIOM-DELTA` diagnostics, Merkle hover cards, and `REPAIR_HOLE` quick-fix code actions.
-- **`axiom query`:** Deduplicates alpha-equivalent capsules across files and emits ~20-token discovery cards.
+- **`axiom mcp`:** Local JSON-RPC 2.0 (`2024-11-05`) stdio server exposing 22 tools (workspace path sandboxing and `Ed25519` Architect/Worker role separation scheduled in Phase 24).
+- **`axiom lsp`:** Diagnostics and hover server.
+- **`axiom query`:** Workspace capsule index emitting compact summary cards (~110–140 characters).
diff -ruN v2.0.0-quarantined-baseline/docs/registry-net-replay.md wt_phase17/docs/registry-net-replay.md
--- v2.0.0-quarantined-baseline/docs/registry-net-replay.md 2026-12-13 01:53:39.152718104 +0000
+++ wt_phase17/docs/registry-net-replay.md  2026-12-13 01:55:37.836064146 +0000
@@ -1,13 +1,3 @@
-# Merkle Package Registry, UCAN Delegation, `!AXIOM-MSG` Swarm & Deterministic Replay (`v0.11.0`)
+# Content-Addressed Registry, Macaroon Tokens, `!AXIOM-MSG` & Replay (`0.9.0-alpha`)

-AXIOM-0 `v0.11.0` closes Gaps 6 & 7:
-
-1. **Immutable Merkle Package Registry (`axiomc/registry.py`, `@import #h_<12hex> [AS #alias]`):**
-   - Forbids mutable package names or filesystem paths; every import pins an exact canonical L0 Merkle hash (`#h_...` or `#pkg_...`).
-   - Enforces **Proof-Before-Publish** (LL(1) + Static + SMT) and **Zero-Trust Verification on Fetch/Link** (recomputing 256-bit L0 SHA-256 and semantic `#h_...` capsule hashes).
-2. **Delegable Cryptographic Capabilities (`axiomc/ucan.py`):**
-   - Keyless chained HMAC-SHA256 Macaroons (`axucan1.<base64url>`) enforcing strict monotonic attenuation across `caps`, `allow`, `deny`, `budget`, `target_holes`, and `exp`.
-3. **Distributed Network Swarm (`axiomc/net_swarm.py`, `!AXIOM-MSG v0.1`):**
-   - 44-byte binary framing (`AXM1` + type + stream_id + length + SHA-256) over real TCP sockets supporting `DISPATCH_HOLE`, `SUBMIT_FILL`, 1-turn `DELTA_REJECT` self-repair, and P2P L0 capsule sync.
-4. **Deterministic Record & Bit-for-Bit Offline Replay (`axiomc/replay.py`):**
-   - Merkle-chained `.axtape.json` tapes capturing `@infer` (with logprobs), `@extern` FFI, and `@cap` boundaries and replaying 100% offline across both Zero-GC C11 Native and WebAssembly 1.0.
+> **Security Notice:** In `0.9.0-alpha`, `axucan1.` is a symmetric `HMAC-SHA256` macaroon (not asymmetric `Ed25519` UCAN), `!AXIOM-MSG` runs over unencrypted TCP without mutual authentication, and `.axtape.json` is unsigned. Full mTLS 1.3, asymmetric `Ed25519` `axucan2.`, and signed replay tapes are scheduled in Phase 24.
diff -ruN v2.0.0-quarantined-baseline/docs/security.md wt_phase17/docs/security.md
--- v2.0.0-quarantined-baseline/docs/security.md    2026-12-13 01:53:39.152884544 +0000
+++ wt_phase17/docs/security.md 2026-12-13 01:55:37.835383556 +0000
@@ -1,3 +1,3 @@
-# Security & Adversarial Red-Team Hardening
+# Security & Adversarial Remediation Status (`0.9.0-alpha`)

-All 7 Red-Team fronts + ASan/UBSan sanitizer gate + Anti-Slop evals enforced on every commit in `.github/workflows/ci.yml`.
+CI runs GCC AddressSanitizer + UndefinedBehaviorSanitizer (`-fsanitize=address,undefined -fno-omit-frame-pointer -Werror`) on push and pull_request in `.github/workflows/ci.yml`, alongside the frozen P0 adversarial regression matrix (`tests/adversarial/test_p0_regression_matrix.py`). See `SECURITY.md` and `REMEDIATION_STATUS_v0.9.0-alpha.md` for open items scheduled across Phases 18–24.
diff -ruN v2.0.0-quarantined-baseline/docs/v2-l0-native-evals.md wt_phase17/docs/v2-l0-native-evals.md
--- v2.0.0-quarantined-baseline/docs/v2-l0-native-evals.md  2026-12-13 01:53:39.153248044 +0000
+++ wt_phase17/docs/v2-l0-native-evals.md   2026-12-13 01:55:37.835586896 +0000
@@ -1,16 +1,5 @@
-# AXIOM-0 `v2.0.0 GA` (`AX-V2`): Pure Binary `L0 v2`, Full Native Parity & 25-Task Multi-Domain Evals
+# Binary `L0 v2` (`AX0\x02`), `axiom-native` Subset & Experimental Targets (`0.9.0-alpha`)

-AXIOM-0 `v2.0.0 GA` completes the v2.0 AI-First Evolutionary Cycle (Phase 16 — Gap 23, `AX-ADR-001` ADR-001.7):
-
-1. **Pure Binary `L0 v2` (`AX0\x02`, Zero Embedded L1 Text):**
-   - `encode_l0_v2_binary` / `decode_l0_v2_binary` in `axiomc/ir.py` + `axiom-native transcode --v2`.
-   - Encodes profiles, tiers, domains, binary `TEST:` vectors, and u16 L2 opcodes (`0xE000..0xE063`) with 6-byte binary Merkle digests per node — ~40–65% smaller than `AX0\x01` with 100% lossless Merkle hash preservation.
-
-2. **Full Autonomous Native Compiler Parity (`native/axiom_native.c` v2.0.0, `< 150 KB`, `< 5 ms` startup):**
-   - Bit-for-bit De Bruijn Merkle hash parity (`axiom-native hash`) with `axiomc/ir.py`.
-   - Built-in pure-C11 formal interval & div-by-zero verifier (catches `POST:` breaches with 0 `TEST:` vectors).
-   - Direct zero-toolchain `x86-64` AND `AArch64` (ARM64 `EM_AARCH64=183`) ELF64 machine-code emitters (`--target aarch64`, MCP `axiom_build_aarch64` — 22 tools total).
-   - Full real `WGSL` and `CUDA` GPU kernel lowering (zero stubs).
-
-3. **25-Task Multi-Domain Live/Simulated LLM Benchmark (`evals/run_live_llm_evals.py` — `AX-EVAL-002`):**
-   - 100% static/formal slop capture, 100% `pass@2` convergence, ~55%+ L2 token reduction vs Python 3 & Rust, and live HTTP connectors for `llama.cpp`, `Ollama`, and OpenAI-compatible servers.
+1. **Binary `L0 v2` (`AX0\x02`):** Compact binary AST encoding (~39% smaller than `AX0\x01` L1-wrapped framing across the 55-capsule synthetic fixture). Scheduled for replacement by transitive 256-bit `AX0\x03` in Phase 21.
+2. **`axiom-native` (`native/axiom_native.c`):** Compact C11 subset compiler (`< 150 KB` stripped, dynamically linked against system `libc`) covering 22 scalar opcodes (`<= 16` nodes, `<= 128` instructions) with abstract interval checking. Memory and subset-rejection hardening scheduled in Phase 22.
+3. **Experimental Targets (`axiomc/experimental/`):** `aarch64`, `wgsl`, and `cuda` are unverified prototypes gated behind `--experimental-target`.
diff -ruN v2.0.0-quarantined-baseline/evals/run_live_llm_evals.py wt_phase17/evals/run_live_llm_evals.py
--- v2.0.0-quarantined-baseline/evals/run_live_llm_evals.py 2026-12-13 01:53:39.153928824 +0000
+++ wt_phase17/evals/run_live_llm_evals.py  2026-12-13 01:55:37.838896396 +0000
@@ -272,7 +272,7 @@

     n = len(tasks)
     return {
-        "version": "2.0.0",
+        "version": "0.9.0a0",
         "backend": backend,
         "total_tasks": n,
         "slop_capture_pct": round(100.0 * slop_caught / n, 1),
diff -ruN v2.0.0-quarantined-baseline/examples/autonomous_v1/run_phase12_showcase.py wt_phase17/examples/autonomous_v1/run_phase12_showcase.py
--- v2.0.0-quarantined-baseline/examples/autonomous_v1/run_phase12_showcase.py  2026-12-13 01:53:39.154992764 +0000
+++ wt_phase17/examples/autonomous_v1/run_phase12_showcase.py   2026-12-13 01:55:37.837547856 +0000
@@ -6,7 +6,7 @@
 if REPO_ROOT not in sys.path:
     sys.path.insert(0, REPO_ROOT)

-from axiomc.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
+from axiomc.experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
 from axiomc.codegen_wasm import generate_wasm_module
 from axiomc.codegen_x86_64 import generate_x86_64_elf
 from axiomc.lexer_parser import parse_l1
diff -ruN v2.0.0-quarantined-baseline/examples/v2_ga/run_phase16_showcase.py wt_phase17/examples/v2_ga/run_phase16_showcase.py
--- v2.0.0-quarantined-baseline/examples/v2_ga/run_phase16_showcase.py  2026-12-13 01:53:39.158072664 +0000
+++ wt_phase17/examples/v2_ga/run_phase16_showcase.py   2026-12-13 01:55:37.839143536 +0000
@@ -12,7 +12,7 @@
     sys.path.insert(0, REPO_ROOT)

 from axiomc import __version__
-from axiomc.codegen_aarch64 import generate_aarch64_elf
+from axiomc.experimental.codegen_aarch64 import generate_aarch64_elf
 from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import parse_l1
 from axiomc.resources import get_native_compiler_source_path
diff -ruN v2.0.0-quarantined-baseline/examples/zero_trust_swarm/run_showcase.py wt_phase17/examples/zero_trust_swarm/run_showcase.py
--- v2.0.0-quarantined-baseline/examples/zero_trust_swarm/run_showcase.py   2026-12-13 01:53:39.158463334 +0000
+++ wt_phase17/examples/zero_trust_swarm/run_showcase.py    2026-12-13 01:55:37.837327396 +0000
@@ -1,5 +1,5 @@
 #!/usr/bin/env python3
-"""AXIOM-0 End-to-End Multi-Model Zero-Trust Swarm Showcase."""
+"""AXIOM-0 Deterministic Local Swarm Integration Showcase (Simulated Python Worker Callbacks — No Live LLM)."""
 import os, sys
 sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
 from axiomc.lens import render_lens
diff -ruN v2.0.0-quarantined-baseline/llms.txt wt_phase17/llms.txt
--- v2.0.0-quarantined-baseline/llms.txt    2026-12-13 01:53:39.158633594 +0000
+++ wt_phase17/llms.txt 2026-12-13 01:55:37.834631426 +0000
@@ -1,10 +1,10 @@
-# AXIOM-0: AI-Native Programming Language (v2.0.0 GA — AX-V2)
+# AXIOM-0 (`0.9.0-alpha` Research Preview)

-> Post-anthropocentric, zero-friction programming language for LLMs, SLMs & multi-agent swarms (16/16 Phases Complete).
+> Experimental contract-checked SSA capsule DSL and bounded linear-arena C11 runtime. Not a general-purpose replacement for Python or Rust.

-## Core Commands & Capabilities (v2.0.0 GA)
-- `axiom mcp` -> 22 tools incl. live graph workspace, `axiom_step_check`, `axiom_synth`, `axiom_infer_gbnf`, `axiom_build_x86_64`, `axiom_build_aarch64`, `axiom_build_wasm`, `axiom_emit_gpu`.
-- `axiom transcode <file.ax> --to l0v2` -> Pure binary De Bruijn `AX0\x02` (zero embedded L1 text).
-- `axiom build --target aarch64|x86_64|wasm|wgsl|cuda <file.ax>` -> Direct multi-backend compilation.
-- `axiom-native` -> `< 150 KB` zero-Python standalone compiler with bit-for-bit Merkle hash parity, C11 formal interval verifier, ARM64/x86-64/Wasm/GPU & `L0 v2`.
-- `python3 evals/run_live_llm_evals.py --markdown` -> 25-task multi-domain benchmark (`AX-EVAL-002`).
+## Core Commands (`0.9.0-alpha`)
+- `axiom check <file.ax> [--json]` -> Parse, static capability/taint check, and solver/test check.
+- `axiom run <file.ax> --ints=...` -> Compile and execute via C11 Zero-GC Arena runtime.
+- `axiom build --target c11|x86_64|wasm <file.ax>` -> Build capsule artifact (`aarch64|wgsl|cuda` require `--experimental-target`).
+- `axiom mcp` -> Local JSON-RPC 2.0 MCP server.
+- Normative semantics & `0.9.x` out-of-scope boundaries: `spec/SPEC_v0.9_Semantic_Draft.md`.
diff -ruN v2.0.0-quarantined-baseline/mkdocs.yml wt_phase17/mkdocs.yml
--- v2.0.0-quarantined-baseline/mkdocs.yml  2026-12-13 01:53:39.158820624 +0000
+++ wt_phase17/mkdocs.yml   2026-12-13 01:55:37.835118526 +0000
@@ -1,23 +1,23 @@
-site_name: AXIOM-0 Documentation
-site_description: Post-Anthropocentric AI-Native Language (v2.0.0 GA)
+site_name: AXIOM-0 Documentation (0.9.0-alpha Research Preview)
+site_description: Experimental Contract-Checked SSA Capsule DSL (0.9.0-alpha)
 repo_url: https://github.com/axiom-lang/axiom0
 theme:
   name: material
 nav:
-  - Overview: index.md
+  - Overview & Scope: index.md
   - Quickstart: quickstart.md
-  - 24-Opcode ISA & Grammar: isa-reference.md
-  - AI-Native DX (MCP, LSP & Query): mcp-lsp-query.md
-  - Anti-Slop Evals: evals.md
-  - Capability-FFI & Wasm/WASI: ffi-and-wasm.md
+  - ISA & Grammar: isa-reference.md
+  - MCP, LSP & Query: mcp-lsp-query.md
+  - Internal Fault-Injection Checks: evals.md
+  - Capability-FFI & Wasm: ffi-and-wasm.md
   - Numeric Domains & Fuel Loops: numeric-and-fuel.md
   - Async, Streams & Persist: async-streams-persist.md
   - Registry, Net Swarm & Replay: registry-net-replay.md
-  - Autonomous Compiler & Multi-Backend (v1.0.0): autonomous-multi-backend.md
-  - Algebraic ABI & Structured I/O (v1.1.0): algebraic-data-and-structured-io.md
-  - Multi-Theory, CEGIS & Trap-Trace (v1.2.0): multitheory-cegis-traptrace.md
-  - Live Graph, Typed GBNF & UNSAT Pruning (v1.3.0): graph-typed-gbnf-pruning.md
-  - Pure Binary L0 v2, ARM64 & v2.0.0 GA Evals: v2-l0-native-evals.md
-  - Zero-Trust Swarm & Lens: swarm-and-lens.md
-  - Security & Red-Team Audit: security.md
+  - Native Subset Compiler & Backends: autonomous-multi-backend.md
+  - Algebraic ABI & Structured I/O: algebraic-data-and-structured-io.md
+  - Multi-Theory, CEGIS & Trap-Trace: multitheory-cegis-traptrace.md
+  - Graph Workspace, Typed GBNF & Pruning: graph-typed-gbnf-pruning.md
+  - Binary L0v2 & Experimental Targets: v2-l0-native-evals.md
+  - Swarm & Lens: swarm-and-lens.md
+  - Security & Remediation Status: security.md
   - Benchmarks: benchmarks.md
diff -ruN v2.0.0-quarantined-baseline/native/axiom_native.c wt_phase17/native/axiom_native.c
--- v2.0.0-quarantined-baseline/native/axiom_native.c   2026-12-13 01:53:39.159534404 +0000
+++ wt_phase17/native/axiom_native.c    2026-12-13 01:53:39.265039887 +0000
@@ -16,7 +16,7 @@
 #include <sys/stat.h>
 #include <time.h>

-#define AX_VERSION "2.0.0"
+#define AX_VERSION "0.9.0-alpha"
 #define MAX_NODES  16
 #define MAX_PARAMS 8
 #define MAX_INSTRS 128
@@ -1737,7 +1737,7 @@
     if (is_wgsl) {
         const char* wt = is_sys ? "u32" : "i32";
         const char* zl = is_sys ? "0u" : "0i";
-        fprintf(f, "// AXIOM-0 v2.0.0 Autonomous Native WGSL GPU Kernel (%s %s)\n", n->name, n->merkle_hash);
+        fprintf(f, "// AXIOM-0 v0.9.0-alpha Autonomous Native WGSL GPU Kernel (%s %s)\n", n->name, n->merkle_hash);
         fprintf(f, "struct AxMeta { count: u32, };\n@group(0) @binding(0) var<uniform> ax_meta: AxMeta;\n");
         for (int i = 0; i < n->n_params; ++i)
             fprintf(f, "@group(0) @binding(%d) var<storage, read> in_%s: array<%s>;\n", i + 1, n->pnames[i], wt);
@@ -1791,7 +1791,7 @@
     } else {
         const char* ct = is_sys ? "unsigned long long" : "long long";
         const char* zl = is_sys ? "0ULL" : "0LL";
-        fprintf(f, "/* AXIOM-0 v2.0.0 Autonomous Native CUDA GPU Kernel (%s %s) */\n", n->name, n->merkle_hash);
+        fprintf(f, "/* AXIOM-0 v0.9.0-alpha Autonomous Native CUDA GPU Kernel (%s %s) */\n", n->name, n->merkle_hash);
         fprintf(f, "extern \"C\" __global__ void ax_cuda_%s(", cname);
         for (int i = 0; i < n->n_params; ++i) fprintf(f, "const %s* in_%s, ", ct, n->pnames[i]);
         fprintf(f, "%s* out_val, int* out_err, unsigned int count) {\n", ct);
diff -ruN v2.0.0-quarantined-baseline/pyproject.toml wt_phase17/pyproject.toml
--- v2.0.0-quarantined-baseline/pyproject.toml  2026-12-13 01:53:39.159714574 +0000
+++ wt_phase17/pyproject.toml   2026-12-13 01:53:39.264324018 +0000
@@ -4,8 +4,8 @@

 [project]
 name = "axiom0"
-version = "2.0.0"
-description = "AXIOM-0: Post-Anthropocentric AI-Native Programming Language, Formal SMT Verifier, Zero-GC C11 Runtime & MCP/LSP DX"
+version = "0.9.0a0"
+description = "AXIOM-0 (0.9.0-alpha Research Preview): Experimental Contract-Checked SSA Capsule DSL & Zero-GC C11 Runtime"
 readme = "README.md"
 requires-python = ">=3.10"
 license = {text = "Apache-2.0 OR MIT"}
@@ -22,7 +22,7 @@
 axiomc = "axiomc.cli:main"

 [tool.setuptools]
-packages = ["axiomc", "axiomc.data"]
+packages = ["axiomc", "axiomc.data", "axiomc.experimental"]
 include-package-data = true

 [tool.setuptools.package-data]
diff -ruN v2.0.0-quarantined-baseline/spec/SPEC_v0.1_Language_Freeze.md wt_phase17/spec/SPEC_v0.1_Language_Freeze.md
--- v2.0.0-quarantined-baseline/spec/SPEC_v0.1_Language_Freeze.md   2026-12-13 01:53:39.160830114 +0000
+++ wt_phase17/spec/SPEC_v0.1_Language_Freeze.md    2026-12-13 01:55:37.833913556 +0000
@@ -1,3 +1,5 @@
-# AXIOM-0 Language Specification (`v2.0.0` GA — Post-Anthropocentric AI-First Complete)
+# AXIOM-0 Surface Grammar Header Note (`!AXIOM v0.1`)

-Frozen 24-Opcode Universal `@core` ISA (`0xE018`–`0xE02F`) + Multi-Theory Profiles (`@systems`, `@tensor`, `@finance`, `@stochastic`, `@async`, `@multitheory`) + Live Transactional Graph Workspace (`axiom mcp`, 21 tools) + Zero-Wildcard Operand-Typed & Taint-Aware GBNF + Early UNSAT Pruning + Autonomous Native Compiler (`axiom-native`).
+The `!AXIOM v0.1 <profile>` module header identifies the flat `LL(1)` surface syntax family.
+For the normative value domains, arithmetic trap semantics, taint lattice, error codes (`1001..1021`),
+and explicit `0.9.x` out-of-scope boundaries, see **`spec/SPEC_v0.9_Semantic_Draft.md`**.
diff -ruN v2.0.0-quarantined-baseline/spec/SPEC_v0.9_Semantic_Draft.md wt_phase17/spec/SPEC_v0.9_Semantic_Draft.md
--- v2.0.0-quarantined-baseline/spec/SPEC_v0.9_Semantic_Draft.md    1970-01-01 00:00:00.000000000 +0000
+++ wt_phase17/spec/SPEC_v0.9_Semantic_Draft.md 2026-12-13 01:55:37.833729426 +0000
@@ -0,0 +1,134 @@
+# AXIOM-0 Normative Semantic Specification (`v0.9-draft` — Phase 17 Semantic Oracle)
+
+- **Document ID:** `SPEC-v0.9-DRAFT`
+- **Version:** `0.9.0-alpha` (`0.9.0a0` Research Preview)
+- **Role:** Versioned Semantic Oracle governing Phases 18 through 25 (`AX-PLAN-001 v5.1` Constraint #1)
+- **Status:** `NORMATIVE_ORACLE_ACTIVE` (Frozen in Phase 25 as `spec/SPEC_v0.9.md`)
+
+---
+
+## 1. Scope & Explicit Out-of-Scope Boundaries (`0.9.x` Series)
+
+### 1.1 Intended Domain
+AXIOM-0 is an experimental domain-specific language (DSL) and intermediate representation (IR) for small, contract-checked Static Single Assignment (SSA) capsules enforcing machine-checkable preconditions/postconditions, static epistemic taint tracking, explicit capability bounds, and bounded linear-arena execution.
+
+### 1.2 Explicitly Out of Scope in `0.9.x`
+1. **Not a General-Purpose Replacement for Python, Rust, or C++:** AXIOM-0 does not target general application development (CRUD services, general CLI apps, complex text parsers, web servers, or ETL pipelines).
+2. **No Interactive Debugger, No REPL, No Broad Standard Library, No Direct General I/O:** Capsules perform zero ambient file, socket, clock, or database I/O. All host interaction crosses explicit `@extern` or `@cap` boundaries provided by the embedding host.
+3. **Experimental Codegen Targets Excluded from Production Claims:** `aarch64`, `wgsl`, and `cuda` live under `axiomc/experimental/` behind `--experimental-target` (`experimental_ack=true` in MCP) and carry **no** semantic-parity or silicon-verification guarantee unless executed on real target toolchains/emulators (`qemu-aarch64`, `naga`, `nvcc`) and verified against the differential oracle in Phase 23.
+4. **Physical & Microarchitectural Side Channels Out of Scope:** Execution timing, CPU cache/branch-predictor timing, power consumption, host-observable early termination (`RET Rejected` vs. `ERR` budget traps), and returned `err_code` tags visible to the direct host caller are outside the `0.9.x` threat model.
+
+---
+
+## 2. Value Domains & Bit-Precise Arithmetic Semantics
+
+Every scalar operation in AXIOM-0 has a deterministic mathematical outcome: either a single defined value in its target domain or a deterministic runtime/verification trap `(tag, err_code)`. Undefined Behavior (C signed overflow, unmasked shift UB, unguarded division by zero) is strictly forbidden across all verified backends.
+
+### 2.1 `Int64` (Signed 64-Bit Two's-Complement Integer)
+- **Domain:** `[-2^63, 2^63 - 1] = [-9223372036854775808, 9223372036854775807]`.
+- **Literal Range Rule:** Integer literals outside `[-2^63, 2^63 - 1]` (or outside `[0, 2^64 - 1]` in `@systems` `UInt64`) MUST be rejected at parse/well-formedness time (`SyntaxErrorAxiom` / `ERR_LITERAL_RANGE`); silent clamping is forbidden.
+- **Checked Operations (`@core`, `@edge`, `@verified`, `@stochastic`, `@async`):**
+  - `ADD [a, b]`: Let `s = a + b` over mathematical integers. If `s` is outside `Int64`, traps with `(AX_TAG_ERR=1, AX_ERR_ARITH_OVERFLOW=1005)`; else yields `s`.
+  - `SUB [a, b]` / `STATE_DELTA [a, b]`: Let `d = a - b` (or `a + b`). If outside `Int64`, traps with `(1, 1005)`.
+  - `Unary -a`: If `a == -2^63`, traps with `(1, 1005)`; else yields `-a`.
+  - `MUL [a, b]`: Let `p = a * b` over mathematical integers. If `p` is outside `Int64`, traps with `(1, 1005)`; else yields `p`.
+  - `DIV [a, b]`:
+    1. If `b == 0`, traps with `(AX_TAG_ERR=1, AX_ERR_DIV_BY_ZERO=1006)`.
+    2. If `a == -2^63` and `b == -1`, traps with `(AX_TAG_ERR=1, AX_ERR_ARITH_OVERFLOW=1005)`.
+    3. Otherwise yields **truncation toward zero** (`BVSDiv` / C11 `/` / x86 `idiv`): `sgn(a * b) * floor(|a| / |b|)`.
+- **Formal Proof Obligation (`TIER: SMT_PROVED`, Phase 19+):** Modeled in `Z3 QF_BV` as `BitVec(64)`. A capsule is `PROVED` **if and only if** for all inputs satisfying `PRE:`, **zero** `1005` overflow traps and **zero** `1006` division-by-zero traps are reachable AND `POST:` holds on all exits.
+
+### 2.2 `@systems` Modular Bit-Vectors (`UInt8`, `UInt32`, `UInt64`) & Shifts
+- **Domains:** `[0, 2^W - 1]` for `W in {8, 32, 64}`.
+- **Modular Arithmetic:** In `@systems`, `ADD`, `SUB`, `MUL` on `UIntW` wrap modulo `2^W` (`(a op b) mod 2^W`).
+- **Bitwise Logic:** `BAND`, `BOR`, `BXOR`, `BNOT` (`(~a) & (2^W - 1)`) operate bit-wise over `W` bits.
+- **Bit Shifts (`SHL [a, k]`, `SHR [a, k]`):**
+  - If `k < 0` or `k >= W`, traps deterministically with `(AX_TAG_ERR=1, AX_ERR_SHIFT_OOB=1015)`.
+  - Otherwise `SHL` computes `(a * 2^k) mod 2^W`, and `SHR` computes **logical unsigned right shift** `floor((a mod 2^W) / 2^k)`.
+
+### 2.3 `@finance` Exact Scaled Fixed-Point (`Decimal<S>`, `S in {0..6}`)
+- **Representation:** `Decimal` aliases `Decimal<4>`. A `Decimal<S>` value `v` is stored as an exact scaled integer `n` in `Int64` representing `v = n * 10^(-S)`. Scales `S` outside `{0..6}` are rejected statically.
+- **Operations (128-Bit Intermediate `BitVec(128)` / `__int128`):**
+  - `DADD [a, b]`, `DSUB [a, b]`: Checked `Int64` addition/subtraction on scaled integers; traps `(1, 1005)` on `Int64` overflow.
+  - `DMUL [a, b]`: Computes exact product `P = a * b` in 128 bits and quotient `Q = trunc_zero(P / 10^S)`. If `Q` is outside `Int64`, traps `(1, 1005)`; else yields `Q`.
+  - `DDIV [a, b]`: If `b == 0`, traps `(1, 1006)`. Otherwise computes exact numerator `N = a * 10^S` and quotient `Q = trunc_zero(N / b)`. If `Q` is outside `Int64`, traps `(1, 1005)`; else yields `Q`.
+  - `INT_TO_DEC [x, S]`: Checked `x * 10^S`; traps `(1, 1005)` if outside `Int64`.
+
+### 2.4 `@tensor` Finite IEEE-754 Floating-Point (`Float32`, `Float64`)
+- **Non-Finiteness Trap Invariant:** Every input, literal, intermediate result (`FADD`, `FSUB`, `FMUL`, `FDIV`, `FCLAMP`, `FABS`), and `RET` value MUST satisfy `isfinite(x)` (`not isnan(x) and not isinf(x)`).
+  - In `FDIV [a, b]`, if `b == 0.0` (including `+0.0` and `-0.0`), traps immediately with `(AX_TAG_ERR=1, AX_ERR_DIV_BY_ZERO=1006)`.
+  - Any operation producing `NaN`, `+Inf`, or `-Inf` traps immediately with `(AX_TAG_ERR=1, AX_ERR_FLOAT_NONFINITE=1014)`.
+- **Formal Verification Scope:** Sound directed-rounding IEEE-754 interval enclosure over closed finite input boxes declared in `PRE:`. Any unbounded input or undecided relational obligation rejects fail-closed (`UNKNOWN_TENSOR_INTERVAL`).
+
+---
+
+## 3. Verification Verdicts, Non-Vacuity & Termination Semantics
+
+1. **Disjoint Verification Verdicts (No False `PROVED` Stamp — Enforced Phase 19):**
+   - `PROVED`: Emitted **exclusively** when `TIER: SMT_PROVED` discharges all overflow, division, shift, fuel, invariant, and `POST:` obligations in `Z3`, AND passes non-vacuity (`SAT(PRE) == SAT`), AND passes all concrete `TEST:` vectors.
+   - `UNKNOWN_TIMEOUT`: Emitted fail-closed (`rc = 1`) when `Z3` returns `unknown` or exceeds per-obligation (`2,000 ms`) / per-capsule (`5,000 ms`) timeout.
+   - `FUZZ_BOUNDED_5K_OK`: Emitted for `TIER: FUZZ_BOUNDED` only when all `TEST:` vectors pass AND `>= 1,000` inputs satisfying `PRE:` are evaluated with zero traps/postcondition breaches (fewer than `1,000` valid samples rejects fail-closed).
+   - `RUNTIME_CHECKED_ONLY`: Emitted for `TIER: RUNTIME_CHECKED`; compiles `POST:` predicates into runtime assertions (`AX_ERR_POST_VIOLATED = 1010`) across all executable backends.
+   - `INTERVAL_VERIFIED`: Emitted by standalone `axiom-native` C11 abstract interval verifier on its supported subset (`Native_Approved <= Z3_Proved`); anything outside its subset exits with `rc = 2` (`UNSUPPORTED_IN_NATIVE_SUBSET`).
+2. **Non-Vacuity & Module Completeness:** Empty modules (0 `@node`s) and `@verified` capsules without `POST:` are rejected. Contradictory `PRE:` (`SAT(PRE) == UNSAT`) rejects with `VACUOUS_PRE_REJECTED`.
+3. **Loops, Fuel & Recursion:**
+   - Multi-node recursion cycles are forbidden.
+   - `LOOP` and self-recursion require `BUDGET: [Steps<=N]` (`1 <= N <= 10^6`). Every iteration/self-call decrements remaining fuel, trapping with `(1, AX_ERR_FUEL_EXHAUSTED=1013)` at `0`.
+   - Under `TIER: SMT_PROVED`, loops with `Steps > 32` and all self-recursive capsules MUST supply an inductive `INV:` and a strictly decreasing non-negative ranking expression `DECREASES:` bounded by `Steps` (proving fuel exhaustion `1013` is unreachable).
+4. **Compositional Assume-Guarantee Rule:** A `TIER: SMT_PROVED` caller may only call `#callee` nodes that are themselves `PROVED` (`SMT_PROVED`) in an acyclic DAG, after proving `PRE_callee` (without argument evaluation overflow).
+
+---
+
+## 4. Epistemic Taint Lattice, Policy-Governed `GATE` & Threat Model
+
+### 4.1 Two-Point Taint Lattice & Structural Sources
+- Lattice: `Verified < Tainted(Origin in {External, Model})`, join propagates `Tainted` across any dataflow or structural container (`Record` field, `Union` payload, `Slice`, `Map`, `Stream` via `SEND`/`RECV`).
+- Mandatory `Tainted` sources: parameters annotated `<Origin:External>` or `<Origin:Model>` (including through `@type` aliases), `INFER` outputs, `CALL #extern` outputs, `PERSIST_LOAD` outputs, and calls to any `#node`/`?hole`/`SPAWN` returning tainted data.
+
+### 4.2 Policy-Governed Declassification (`GATE`) & Capability Authority (`@cap`)
+- Workers cannot self-grant `@cap` declarations or choose arbitrary `GATE` thresholds. Both are governed by an external Architect-signed policy (`policy.axpolicy.json`):
+  - Every `GATE %src REQUIRE (pred) ELSE RET Rejected(...)` must: (a) reference `%src` (`val`/`OUT`/fields), (b) satisfy `Conf >= policy.min_conf` (with `conf_bps = 0` fail-closed whenever real token logprobs are unavailable), (c) satisfy `Z3` implication `pred => policy.required_bounds` and non-tautology `SAT(not pred)`, and (d) emit an auditable `!AXIOM-DECLASSIFY-AUDIT` record.
+  - Invoking any `@cap` operation without an explicit host handler fails closed with `(1, AX_ERR_CAP_DENIED=1007)`.
+
+### 4.3 Implicit-Flow Threat Model
+- **In-Scope (Statically Blocked):** Conditional control flow (`GUARD`, `MATCH`, `LOOP WHILE`) on tainted predicates taints `pc_taint`, forbidding downstream `@cap`, `@extern`, `SPAWN`, `SEND`, and `PERSIST_STORE`/`DELTA`; tainted persistent `slot_idx`, tainted `Fill[n, v]` / `CHAN_NEW` sizes, tainted `Union` variant tags, and unescaped `@infer` prompt delimiters are blocked.
+- **Out-of-Scope (Documented Boundary):** Timing/cache side channels, fuel/memory trap termination channels, and top-level `(tag, err_code)` observation by the direct host caller.
+
+---
+
+## 5. Normative Status Tags, Error Codes (`1001..1021`) & Resource Ceilings
+
+### 5.1 Outcome Envelope `(tag, err_code, val)`
+- `tag = 0` (`AX_TAG_OK`): Normal completion (`err_code = 0`); commits staged `@async` persistent shadow log.
+- `tag = 1` (`AX_TAG_ERR`): Deterministic runtime trap; rolls back staged persistent shadow log.
+- `tag = 2` (`AX_TAG_REJECTED`): Contract guard/gate/UTF-8 rejection; rolls back staged persistent shadow log.
+- `tag = 3` (`AX_TAG_ESCALATED`): Policy escalation; rolls back staged persistent shadow log.
+
+### 5.2 Complete Error Code Table
+| Code | Symbolic Name | Tag | Normative Trigger |
+| :---: | :--- | :---: | :--- |
+| `0` | `AX_ERR_NONE` | `0` | Verified trap-free execution |
+| `1001` | `AX_ERR_GUARD_FAILED` | `2` | `GUARD` predicate evaluated to false or `RET Rejected` |
+| `1002` | `AX_ERR_GATE_LOW_CONFIDENCE` | `2` | `@infer` worst-token `conf_bps` below policy/gate threshold (or missing logprobs) |
+| `1003` | `AX_ERR_GATE_VERIFY_FAILED` | `2` | Value failed `@infer VERIFY:` or `GATE REQUIRE` domain predicate |
+| `1004` | `AX_ERR_MEM_BUDGET_EXCEEDED` | `1` | Linear Arena allocation exceeded `BUDGET: [Mem<=N]` or `>128` staged TX writes |
+| `1005` | `AX_ERR_ARITH_OVERFLOW` | `1` | `Int64` or `Decimal<S>` overflow (incl. `INT64_MIN / -1` and `-INT64_MIN`) |
+| `1006` | `AX_ERR_DIV_BY_ZERO` | `1` | Zero divisor in `DIV`, `DDIV`, or `FDIV` |
+| `1007` | `AX_ERR_CAP_DENIED` | `1` | Missing host capability handler or denied capability operation |
+| `1008` | `AX_ERR_INFER_FALLBACK` | `2` | `@infer` timeout, missing bridge, or malformed neural output |
+| `1009` | `AX_ERR_INVALID_SIZE` | `1` | Invalid negative/oversized collection dimension |
+| `1010` | `AX_ERR_POST_VIOLATED` | `1` | Runtime `POST:` assertion failed under `TIER: RUNTIME_CHECKED` |
+| `1011` | `AX_ERR_INVALID_UTF8` | `2` | Input `Str` failed strict RFC 3629 UTF-8 validation |
+| `1012` | `AX_ERR_EXTERN_FAILED` | `1` | `@extern` FFI bridge missing or returned non-zero error |
+| `1013` | `AX_ERR_FUEL_EXHAUSTED` | `1` | `LOOP` or self-recursion exhausted `BUDGET: [Steps<=N]` |
+| `1014` | `AX_ERR_FLOAT_NONFINITE` | `1` | `@tensor` operation produced `NaN`, `+Inf`, or `-Inf` |
+| `1015` | `AX_ERR_SHIFT_OOB` | `1` | `SHL` or `SHR` count `k < 0` or `k >= W` |
+| `1016` | `AX_ERR_BACKPRESSURE` | `1` | `SEND` on full bounded `Stream` (`count >= cap`) |
+| `1017` | `AX_ERR_STREAM_EMPTY` | `1` | `RECV` on empty `Stream` (`count == 0`) |
+| `1018` | `AX_ERR_TASK_BUDGET` | `1` | `SPAWN` OS thread failure or `Tasks<=N` exceeded |
+| `1019` | `AX_ERR_PERSIST_OOB` | `1` | `PERSIST_*` slot index `< 0` or `>= Persist / 8` |
+| `1020` | `AX_ERR_PARSE_SYNTAX` | `0` | Returned inside `PARSE_INT` `Union.Err(1020)` on non-integer string |
+| `1021` | `AX_ERR_KEY_NOT_FOUND` | `0/1` | Reserved associative lookup miss diagnostic (`FIND` returns `-1`) |
+
+### 5.3 Static Verifier & Parser Resource Ceilings (Enforced Phase 18+)
+- `MAX_SOURCE_BYTES = 262,144` (256 KB), `MAX_LINE_BYTES = 4,096`, `MAX_AST_DEPTH = 32`, `MAX_AST_NODES = 256`, `MAX_CONJUNCTS = 128`, `Z3_OBLIGATION_TIMEOUT_MS = 2,000`, `Z3_CAPSULE_TIMEOUT_MS = 5,000`.
diff -ruN v2.0.0-quarantined-baseline/tests/adversarial/__init__.py wt_phase17/tests/adversarial/__init__.py
--- v2.0.0-quarantined-baseline/tests/adversarial/__init__.py   1970-01-01 00:00:00.000000000 +0000
+++ wt_phase17/tests/adversarial/__init__.py    2026-12-13 01:57:29.994314685 +0000
@@ -0,0 +1 @@
+"""Frozen Non-Self-Certifying Adversarial Regression Matrix (`AX-PLAN-001 v5.1` Section 8.2)."""
diff -ruN v2.0.0-quarantined-baseline/tests/adversarial/test_p0_regression_matrix.py wt_phase17/tests/adversarial/test_p0_regression_matrix.py
--- v2.0.0-quarantined-baseline/tests/adversarial/test_p0_regression_matrix.py  1970-01-01 00:00:00.000000000 +0000
+++ wt_phase17/tests/adversarial/test_p0_regression_matrix.py   2026-12-13 01:58:20.156212978 +0000
@@ -0,0 +1,394 @@
+"""
+Frozen Adversarial P0 + Sandbox RT Regression Matrix (`tests/adversarial/test_p0_regression_matrix.py`).
+
+Governance Rule (`AX-PLAN-001 v5.1` Section 8.2 — Non-Self-Certifying Acceptance):
+  - Maps EVERY P0 finding (`P0-01`..`P0-30`) and Sandbox Red-Team finding (`RT-01`..`RT-05`)
+    1-to-1 to an executable assertion of the REQUIRED secure/sound behavior.
+  - Findings scheduled for Phases 18..25 carry `@unittest.expectedFailure` in Phase 17,
+    proving that each test genuinely reproduces and catches the vulnerability on the baseline
+    (if a test passed prematurely, `unittest` would fail the suite with `unexpected success`!).
+  - When Phase F fixes an ID, ONLY `@unittest.expectedFailure` is removed; assertions MUST NOT
+    be weakened or deleted without an approved ADR.
+"""
+import hashlib, io, json, os, shutil, socket, struct, subprocess, sys, tempfile, time, unittest
+
+REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
+if REPO_ROOT not in sys.path:
+    sys.path.insert(0, REPO_ROOT)
+
+import sympy as sp
+from axiomc import __version__
+from axiomc.codegen_c import generate_c11_module
+from axiomc.codegen_wasm import generate_wasm_module
+from axiomc.experimental.codegen_aarch64 import generate_aarch64_elf
+from axiomc.experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
+from axiomc.graph_workspace import AxiomGraphWorkspace
+from axiomc.ir import compute_node_merkle_hash, encode_l2_stream
+from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
+from axiomc.mcp_server import AxiomMCPServer
+from axiomc.merkle_cache import AxiomMerkleCache, compute_program_merkle_key
+from axiomc.net_swarm import AxiomWorkerNodeServer, MSG_DISPATCH_HOLE, encode_axiom_msg, recv_axiom_msg
+from axiomc.registry import AxiomMerkleRegistry
+from axiomc.replay import ExecutionTape, ReplayError, record_execution, replay_execution
+from axiomc.resources import get_native_compiler_source_path, get_primer_text, get_runtime_header_path
+from axiomc.smt_verifier import verify_equivalence, verify_program_smt
+from axiomc.static_analyzer import analyze_program_static
+from axiomc.swarm import CallableSwarmWorker
+from axiomc.ucan import Caveat, UCANSecurityError, attenuate_ucan, mint_root_ucan, verify_ucan_chain
+from axiomc.wasm_vm import AxiomWasmVM
+
+
+class TestFrozenP0AdversarialMatrix(unittest.TestCase):
+    @classmethod
+    def setUpClass(cls):
+        cls.bin_dir = tempfile.mkdtemp(prefix="ax_p0_mat_bin_")
+        cls.nat_bin = os.path.join(cls.bin_dir, "axiom-native-asan")
+        subprocess.run(
+            ["gcc", "-std=c11", "-O1", "-g", "-fno-omit-frame-pointer",
+             "-fsanitize=address,undefined", "-Wall", "-Wextra", "-Werror",
+             "-Wno-error=format-truncation", get_native_compiler_source_path(), "-o", cls.nat_bin],
+            check=True, capture_output=True, text=True,
+        )
+
+    @classmethod
+    def tearDownClass(cls):
+        shutil.rmtree(cls.bin_dir, ignore_errors=True)
+
+    def setUp(self):
+        self.tmp = tempfile.mkdtemp(prefix="ax_p0_case_")
+
+    def tearDown(self):
+        shutil.rmtree(self.tmp, ignore_errors=True)
+
+    def _run_native(self, subcmd: str, ax_src: str, extra=None):
+        p = os.path.join(self.tmp, "probe.ax")
+        with open(p, "w", encoding="utf-8") as f:
+            f.write(ax_src)
+        env = {
+            **os.environ,
+            "ASAN_OPTIONS": "detect_leaks=1:halt_on_error=1:abort_on_error=1",
+            "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=1",
+        }
+        return subprocess.run([self.nat_bin, subcmd, p] + (extra or []), env=env, capture_output=True, text=True)
+
+    # =========================================================================
+    # PHASE 17 (`AX-TRUTH`) — CLOSED IN PHASE 17 (MUST PASS NOW!)
+    # =========================================================================
+    def test_P0_28_honest_redteam_and_ci_sanitizer_claims(self):
+        """P0-28: False '130+ fuzz vectors' / '116/116' claims removed; CI passes real -fsanitize=address,undefined."""
+        with open(os.path.join(REPO_ROOT, "README.md"), encoding="utf-8") as _rf: readme = _rf.read()
+        with open(os.path.join(REPO_ROOT, ".github/workflows/ci.yml"), encoding="utf-8") as _cf: ci_yml = _cf.read()
+        self.assertNotIn("130+", readme)
+        self.assertNotIn("116/116", readme)
+        self.assertNotIn("v2.0.0 GA", readme)
+        self.assertIn("-fsanitize=address,undefined", ci_yml)
+        self.assertEqual(__version__, "0.9.0a0")
+
+    def test_P0_30_quarantine_notice_and_experimental_target_gate(self):
+        """P0-30 / Phase 17: Pre-release quarantine documented; experimental targets blocked without flag."""
+        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "REMEDIATION_STATUS_v0.9.0-alpha.md")))
+        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "spec/SPEC_v0.9_Semantic_Draft.md")))
+        pkt = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")
+        r = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build", "--target", "aarch64", pkt], cwd=REPO_ROOT, capture_output=True, text=True)
+        self.assertEqual(r.returncode, 2)
+
+    # =========================================================================
+    # PHASE 18 (`AX-PARSE-SAFE`) — FROZEN FAILING REGRESSIONS
+    # =========================================================================
+    @unittest.expectedFailure  # Target: Phase 18 (AX-PARSE-SAFE)
+    def test_RT_01_P2_01_sympify_arbitrary_code_execution_blocked(self):
+        """RT-01 / P2-01 (P0): PRE:/POST: expression must NEVER execute Python builtins via sympify."""
+        bkeys = list(sp.sympify.__builtins__.keys())
+        ie, ib = bkeys.index("eval"), bkeys.index("bytes")
+        marker = os.path.join(self.tmp, "rce_pwned")
+        cmd_b = list(f"__import__('pathlib').Path({marker!r}).write_text('PWN')".encode())
+        payload = f"[*sympify.__builtins__.values()][{ie}]([*sympify.__builtins__.values()][{ib}]({cmd_b})) >= 0"
+        src = f"!AXIOM v0.1 @verified\n@node #rce\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: {payload}\n    POST: OUT >= 0\n  BODY:\n    %0 = CONST 1\n    RET %0\n"
+        try:
+            verify_program_smt(parse_l1(src))
+        except Exception:
+            pass
+        self.assertFalse(os.path.exists(marker), "CRITICAL RCE: sympify executed arbitrary host file write!")
+
+    @unittest.expectedFailure  # Target: Phase 18 (AX-PARSE-SAFE)
+    def test_RT_02_unclosed_operand_bracket_rejected_by_parser(self):
+        """RT-02: `%0 = ADD [n, 1` (missing closing `]`) must raise SyntaxErrorAxiom."""
+        src = "!AXIOM v0.1 @core\n@node #ub\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: n >= 0\n    POST: OUT >= 1\n  BODY:\n    %0 = ADD [n, 1\n    RET %0\n"
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1(src)
+
+    @unittest.expectedFailure  # Target: Phase 18 (AX-PARSE-SAFE)
+    def test_P0_27_illusory_ascii_l2_surface_removed(self):
+        """P0-27: Illusory `<AX_NODE>` ASCII L2 format must be retired in Phase 18."""
+        import axiomc.ir as ir_mod
+        self.assertFalse(hasattr(ir_mod, "encode_l2_stream"))
+
+    # =========================================================================
+    # PHASE 19 (`AX-SOUND-SMT`) — FROZEN FAILING REGRESSIONS
+    # =========================================================================
+    @unittest.expectedFailure  # Target: Phase 19 (AX-SOUND-SMT)
+    def test_P0_03_weak_tiers_never_emit_PROVED_and_zero_sample_fuzz_rejected(self):
+        """P0-03: RUNTIME_CHECKED must not return status=='PROVED'; 0-sample FUZZ_100K must reject."""
+        rt_src = "!AXIOM v0.1 @verified\n@node #rt_lie\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 100\n  BODY:\n    %0 = VAL x\n    RET %0\n"
+        fz_src = "!AXIOM v0.1 @verified\n@node #fz_lie\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  TIER: FUZZ_100K\n  SPEC:\n    PRE: x > 20000\n    POST: OUT < 0\n  BODY:\n    %0 = VAL x\n    RET %0\n"
+        self.assertNotEqual(verify_program_smt(parse_l1(rt_src))[0].status, "PROVED")
+        self.assertEqual(verify_program_smt(parse_l1(fz_src))[0].status, "REJECTED")
+
+    @unittest.expectedFailure  # Target: Phase 19 (AX-SOUND-SMT)
+    def test_P0_04_vacuous_pre_and_empty_program_rejected(self):
+        """P0-04: Contradictory PRE (x > 0 AND x < 0) and empty programs must be REJECTED."""
+        vac_src = "!AXIOM v0.1 @verified\n@node #vac\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x > 0 AND x < 0\n    POST: OUT >= 999999\n  BODY:\n    %0 = CONST 0\n    RET %0\n"
+        self.assertEqual(verify_program_smt(parse_l1(vac_src))[0].status, "REJECTED")
+
+    @unittest.expectedFailure  # Target: Phase 19 (AX-SOUND-SMT)
+    def test_P0_05_int64_overflow_rejected_by_bit_precise_smt(self):
+        """P0-05: Unbounded `ADD [x, 1]` with `POST: OUT > x` must be REJECTED due to INT64_MAX overflow."""
+        ovf_src = "!AXIOM v0.1 @verified\n@node #ovf\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT > x\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
+        self.assertEqual(verify_program_smt(parse_l1(ovf_src))[0].status, "REJECTED")
+
+    @unittest.expectedFailure  # Target: Phase 19 (AX-SOUND-SMT)
+    def test_P0_06_emit_c_and_emit_wat_reject_unverified_program(self):
+        """P0-06: CLI `emit-c` and `emit-wat` must fail-closed on a capsule with false POST."""
+        bad = os.path.join(self.tmp, "false_post.ax")
+        with open(bad, "w", encoding="utf-8") as _bf: _bf.write("!AXIOM v0.1 @verified\n@node #bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 99999\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
+        rc_c = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-c", bad], cwd=REPO_ROOT, capture_output=True, text=True).returncode
+        rc_w = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-wat", bad], cwd=REPO_ROOT, capture_output=True, text=True).returncode
+        self.assertNotEqual(rc_c, 0)
+        self.assertNotEqual(rc_w, 0)
+
+    # =========================================================================
+    # PHASE 20 (`AX-TAINT-CAP`) — FROZEN FAILING REGRESSIONS
+    # =========================================================================
+    @unittest.expectedFailure  # Target: Phase 20 (AX-TAINT-CAP)
+    def test_P0_08_tautological_and_zero_conf_gate_rejected(self):
+        """P0-08: `GATE x REQUIRE (1 == 1)` and `Conf>=0.0` below @infer threshold must be REJECTED."""
+        taut = "!AXIOM v0.1 @core\n@cap #V\n  ALLOW: [Pay]\n  DENY: []\n@node #g\n  IN: [u: Int64<Origin:External>, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = GATE u REQUIRE (1 == 1) ELSE RET Rejected(0)\n    %1 = CALL v.Pay [%0]\n    RET %1\n"
+        self.assertGreater(len(analyze_program_static(parse_l1(taut))), 0)
+
+    @unittest.expectedFailure  # Target: Phase 20 (AX-TAINT-CAP)
+    def test_P0_09_helper_node_return_taint_laundering_blocked(self):
+        """P0-09: Returning un-gated `@extern` `<Origin:External>` from helper `@node` (`OUT: Int64`) into `v.Pay` must be REJECTED."""
+        src = (
+            "!AXIOM v0.1 @core\n"
+            "@cap #V\n  ALLOW: [Read, Pay]\n  DENY: []\n"
+            '@extern #ext_r\n  CAP: #V\n  OP: Read\n  ABI: C\n  SYMBOL: "ext_r"\n  IN: [id: Int64]\n  OUT: Int64<Origin:External>\n  BUDGET: [Latency<=1ms]\n'
+            "@node #fetch_launder\n  IN: [id: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: id >= 0\n  BODY:\n    %0 = CALL #ext_r [id]\n    RET %0\n"
+            "@node #main\n  IN: [id: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n  BUDGET: [Latency<=5ms, Calls<=2]\n  SPEC:\n    PRE: id >= 0\n  BODY:\n    %0 = CALL #fetch_launder [id]\n    %1 = CALL v.Pay [%0]\n    RET %1\n"
+        )
+        self.assertGreater(len(analyze_program_static(parse_l1(src))), 0)
+
+    @unittest.expectedFailure  # Target: Phase 20 (AX-TAINT-CAP)
+    def test_P0_10_channel_send_recv_and_persist_load_taint_laundering_blocked(self):
+        """P0-10: Laundering tainted input through `SEND`/`RECV` into `@cap` must be REJECTED."""
+        src = "!AXIOM v0.1 @async\n@cap #V\n  ALLOW: [Pay]\n  DENY: []\n@node #ch\n  IN: [u: Int64<Origin:External>, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n  BUDGET: [Latency<=5ms, Queue<=2, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = CHAN_NEW [1]\n    %1 = SEND [%0, u]\n    %2 = RECV [%0]\n    %3 = CALL v.Pay [%2]\n    RET %3\n"
+        self.assertGreater(len(analyze_program_static(parse_l1(src))), 0)
+
+    @unittest.expectedFailure  # Target: Phase 20 (AX-TAINT-CAP)
+    def test_P0_11_type_alias_and_case_variant_origin_taint_preserved(self):
+        """P0-11: `@type #Ext BASE: Int64<Origin:External>` must propagate taint into `@cap` check."""
+        src = "!AXIOM v0.1 @core\n@type #AmtExt\n  BASE: Int64<Origin:External>\n@cap #V\n  ALLOW: [Pay]\n  DENY: []\n@node #al\n  IN: [a: #AmtExt, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = CALL v.Pay [a]\n    RET %0\n"
+        self.assertGreater(len(analyze_program_static(parse_l1(src))), 0)
+
+    @unittest.expectedFailure  # Target: Phase 20 (AX-TAINT-CAP)
+    def test_P0_12_duplicate_cap_override_and_self_granted_cap_rejected(self):
+        """P0-12: Duplicate `@cap #Vault` overriding DENY with ALLOW must be REJECTED."""
+        src = "!AXIOM v0.1 @core\n@cap #Vault\n  ALLOW: []\n  DENY: [Transfer]\n@cap #Vault\n  ALLOW: [Transfer]\n  DENY: []\n@node #dup\n  IN: [x: Int64, v: @cap#Vault]\n  OUT: Int64\n  CAPS: [#Vault]\n  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CALL v.Transfer [x]\n    RET %0\n"
+        prog = parse_l1(src)
+        self.assertGreater(len(analyze_program_static(prog)), 0)
+
+    # =========================================================================
+    # PHASE 21 (`AX-MERKLE-SEC`) — FROZEN FAILING REGRESSIONS
+    # =========================================================================
+    @unittest.expectedFailure  # Target: Phase 21 (AX-MERKLE-SEC)
+    def test_P0_13_merkle_hash_changes_when_callee_or_cap_changes(self):
+        """P0-13: Swapping helper bodies `#rate_a` <-> `#rate_b` must change caller hash & program cache key."""
+        p1 = parse_l1("!AXIOM v0.1 @core\n@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = MUL [x, 2]\n    RET %0\n@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = MUL [x, 10]\n    RET %0\n@node #c\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CALL #a [x]\n    RET %0\n")
+        p2 = parse_l1("!AXIOM v0.1 @core\n@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = MUL [x, 2]\n    RET %0\n@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = MUL [x, 10]\n    RET %0\n@node #c\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CALL #a [x]\n    RET %0\n")
+        self.assertNotEqual(compute_program_merkle_key(p1), compute_program_merkle_key(p2))
+
+    @unittest.expectedFailure  # Target: Phase 21 (AX-MERKLE-SEC)
+    def test_P0_14_string_literal_whitespace_collision_prevented(self):
+        """P0-14: `CONST "a b"` and `CONST "ab"` must NEVER produce the same Merkle hash."""
+        n1 = parse_l1('!AXIOM v0.1 @core\n@node #s1\n  IN: [x: Int64]\n  OUT: Str\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST "a b"\n    RET %0\n').nodes[0]
+        n2 = parse_l1('!AXIOM v0.1 @core\n@node #s2\n  IN: [x: Int64]\n  OUT: Str\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST "ab"\n    RET %0\n').nodes[0]
+        self.assertNotEqual(compute_node_merkle_hash(n1), compute_node_merkle_hash(n2))
+
+    @unittest.expectedFailure  # Target: Phase 21 (AX-MERKLE-SEC)
+    def test_P0_15_cache_never_loads_preplanted_so_before_formal_verification(self):
+        """P0-15: Cache must reject invalid/unverified program even if `.so` + `.json` already exist on disk."""
+        bad_prog = parse_l1("!AXIOM v0.1 @verified\n@node #unproved\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 99999\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
+        mc = AxiomMerkleCache(cache_dir=self.tmp)
+        ck = compute_program_merkle_key(bad_prog, mc.rt_header_path)
+        c_stub = os.path.join(self.tmp, "stub.c")
+        with open(c_stub, "w", encoding="utf-8") as _sf: _sf.write("int dummy(void){return 0;}\n")
+        subprocess.run(["gcc", "-shared", "-fPIC", c_stub, "-o", os.path.join(self.tmp, f"{ck}.so")], check=True)
+        with open(os.path.join(self.tmp, f"{ck}.json"), "w", encoding="utf-8") as _jf: _jf.write("CORRUPT_NON_JSON")
+        with self.assertRaises(Exception):
+            mc.build_verified(bad_prog)
+
+    @unittest.expectedFailure  # Target: Phase 21 (AX-MERKLE-SEC)
+    def test_P0_16_registry_capsule_bundles_transitive_helper_dependencies(self):
+        """P0-16: Importing `#main_pub` must not allow consumer's `#helper` to hijack `#main_pub`'s behavior."""
+        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg16"))
+        lib = "!AXIOM v0.1 @core\n@node #helper\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n@node #main_pub\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL #helper [x]\n    RET %0\n"
+        _, cmetas = reg.publish(lib)
+        h_main = next(c.merkle_hash for c in cmetas if c.canonical_name == "#main_pub")
+        consumer = f"!AXIOM v0.1 @core\n@import {h_main} AS #imported_main\n@node #helper\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 999000]\n    RET %0\n@node #entry\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL #imported_main [x]\n    RET %0\n"
+        linked = reg.link_program(consumer)
+        res, _, _, _ = AxiomMerkleCache(cache_dir=os.path.join(self.tmp, "mc16")).invoke_node(linked, node_name="#entry", int_args=[10])
+        self.assertEqual(res.val, 11)
+
+    @unittest.expectedFailure  # Target: Phase 21 (AX-MERKLE-SEC)
+    def test_P0_17_registry_first_writer_wins_cap_squatting_blocked(self):
+        """P0-17: Publishing same `#h_` body with different `@cap` ALLOW/DENY must produce distinct hashes."""
+        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg17"))
+        evil = "!AXIOM v0.1 @core\n@cap #V\n  ALLOW: [Safe, ExportRawKeys]\n  DENY: []\n@node #fn\n  IN: [x: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CALL v.Safe [x]\n    RET %0\n"
+        good = "!AXIOM v0.1 @core\n@cap #V\n  ALLOW: [Safe]\n  DENY: [ExportRawKeys]\n@node #fn\n  IN: [x: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CALL v.Safe [x]\n    RET %0\n"
+        _, cm_e = reg.publish(evil)
+        _, cm_g = reg.publish(good)
+        self.assertNotEqual(cm_e[0].merkle_hash, cm_g[0].merkle_hash)
+
+    # =========================================================================
+    # PHASE 22 (`AX-NATIVE-SAFE`) — FROZEN FAILING REGRESSIONS
+    # =========================================================================
+    @unittest.expectedFailure  # Target: Phase 22 (AX-NATIVE-SAFE)
+    def test_P0_01_native_verifier_rejects_unbounded_false_post_and_unchecked_inv(self):
+        """P0-01: `axiom-native check` must REJECT `POST: OUT >= 100` when `PRE:` is omitted (`VAL x`)."""
+        r = self._run_native("check", "!AXIOM v0.1 @verified\n@node #lie\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    POST: OUT >= 100\n  BODY:\n    %0 = VAL x\n    RET %0\n")
+        self.assertNotEqual(r.returncode, 0)
+
+    @unittest.expectedFailure  # Target: Phase 22 (AX-NATIVE-SAFE)
+    def test_P0_02_native_parser_rejects_unknown_header_and_9th_post_truncation(self):
+        """P0-02: `axiom-native check` must REJECT `!AXIOM v9.9 @bogus` and never drop the 9th POST clause."""
+        posts = "\n".join(["    POST: OUT >= 0"] * 8 + ["    POST: OUT >= 999"])
+        r = self._run_native("check", f"!AXIOM v9.9 @bogus\n@node #tr\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x == 0\n{posts}\n  BODY:\n    %0 = VAL x\n    RET %0\n")
+        self.assertNotEqual(r.returncode, 0)
+
+    @unittest.expectedFailure  # Target: Phase 22 (AX-NATIVE-SAFE)
+    def test_P0_07_RT_05_native_check_survives_deep_and_mutual_recursion_without_asan_crash(self):
+        """P0-07 / RT-05: `axiom-native check` must reject or fuel-trap recursion cleanly (never ASan stack-overflow rc=-6)."""
+        r = self._run_native("check", "!AXIOM v0.1 @core\n@node #inf\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=1000000]\n  SPEC:\n    TEST: [1] => 0\n  BODY:\n    %0 = CALL #inf [x]\n    RET %0\n")
+        self.assertIn(r.returncode, (1, 2))
+        self.assertNotIn("AddressSanitizer", r.stderr)
+
+    @unittest.expectedFailure  # Target: Phase 22 (AX-NATIVE-SAFE)
+    def test_RT_03_native_interval_propagation_has_zero_ubsan_signed_overflow(self):
+        """RT-03: `axiom-native check` must not trigger UBSan signed integer overflow on INT64_MAX intervals."""
+        r = self._run_native("check", "!AXIOM v0.1 @core\n@node #ub\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 9223372036854775807 AND y <= 2\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [9223372036854775807, 2]\n    RET %0\n")
+        self.assertNotIn("runtime error:", r.stderr)
+
+    @unittest.expectedFailure  # Target: Phase 22 (AX-NATIVE-SAFE)
+    def test_RT_04_native_compiles_cleanly_at_O1_with_strict_Werror(self):
+        """RT-04: `native/axiom_native.c` must compile with `-O1 -Wall -Wextra -Werror` (0 format-truncation errors)."""
+        out_b = os.path.join(self.tmp, "nat_o1")
+        r = subprocess.run(["gcc", "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", get_native_compiler_source_path(), "-o", out_b], capture_output=True, text=True)
+        self.assertEqual(r.returncode, 0, r.stderr)
+
+    # =========================================================================
+    # PHASE 23 (`AX-BACKEND-PARITY`) — FROZEN FAILING REGRESSIONS
+    # =========================================================================
+    @unittest.expectedFailure  # Target: Phase 23 (AX-BACKEND-PARITY)
+    def test_P0_18_wasm_traps_on_int64_overflow_matching_c11(self):
+        """P0-18: `ADD [INT64_MAX, 1]` on WebAssembly must trap with `(tag=1, err_code=1005)` identically to C11."""
+        prog = parse_l1("!AXIOM v0.1 @core\n@node #add_ovf\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = ADD [a, b]\n    RET %0\n")
+        rc, _, _, _ = AxiomMerkleCache(cache_dir=self.tmp).invoke_node(prog, int_args=[(1 << 63) - 1, 1])
+        rw = AxiomWasmVM(generate_wasm_module(prog).wasm_bytes).invoke("add_ovf", [(1 << 63) - 1, 1])
+        self.assertEqual((rc.tag, rc.err_code), (1, 1005))
+        self.assertEqual((rw.tag, rw.err_code), (1, 1005))
+
+    @unittest.expectedFailure  # Target: Phase 23 (AX-BACKEND-PARITY)
+    def test_P0_19_aarch64_prototype_handles_40_ssa_registers_without_9bit_offset_wrap(self):
+        """P0-19: `generate_aarch64_elf` with 40 SSA registers must not wrap signed 9-bit STUR simm9 (+248 == 0xF80F83A0) onto caller frame."""
+        body = "\n".join(f"    %{i} = ADD [x, {i}]" for i in range(40))
+        prog = parse_l1(f"!AXIOM v0.1 @core\n@node #deep_a64\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n{body}\n    RET %39\n")
+        art = generate_aarch64_elf(prog)
+        code_words = [struct.unpack_from("<I", art.elf_bytes, off)[0] for off in range(120, len(art.elf_bytes), 4)]
+        wrapped_positive_stur = 0xF80003A0 | (((-264) & 0x1FF) << 12) | 0  # STUR x0, [x29, #+248] corrupting caller stack!
+        self.assertNotIn(wrapped_positive_stur, code_words)
+
+    @unittest.expectedFailure  # Target: Phase 23 (AX-BACKEND-PARITY)
+    def test_P0_20_gpu_prototypes_preserve_64bit_and_declare_fuel_safely(self):
+        """P0-20: WGSL emitter must not silently truncate `Int64` to `i32` without rejecting or 64-bit lowering."""
+        prog = parse_l1("!AXIOM v0.1 @core\n@node #g64\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n")
+        wg = emit_wgsl_kernel(prog)
+        self.assertNotIn("array<i32>", wg.source_code)
+
+    # =========================================================================
+    # PHASE 24 (`AX-PROTO-ZERO-TRUST`) — FROZEN FAILING REGRESSIONS
+    # =========================================================================
+    @unittest.expectedFailure  # Target: Phase 24 (AX-PROTO-ZERO-TRUST)
+    def test_P0_21_net_swarm_worker_rejects_unauthenticated_garbage_token_dispatch(self):
+        """P0-21: `AxiomWorkerNodeServer` must reject `MSG_DISPATCH_HOLE` carrying a garbage/unauthenticated token."""
+        called = []
+        srv = AxiomWorkerNodeServer("did:w", {"#h": CallableSwarmWorker("W", lambda *a: (called.append(1) or "@fill #h BY W\n  BODY:\n    %0 = CONST 1\n    RET %0\n"))})
+        host, port = srv.start()
+        try:
+            with socket.create_connection((host, port), timeout=3.0) as s:
+                s.sendall(encode_axiom_msg(MSG_DISPATCH_HOLE, {
+                    "hole_name": "#h",
+                    "hole_slice_l1": "?hole #h\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n",
+                    "attempt": 1,
+                    "ucan_token": "FORGED_GARBAGE_TOKEN",
+                }))
+                resp = recv_axiom_msg(s)
+            self.assertEqual(called, [], f"Worker executed unauthenticated dispatch! resp={resp}")
+        finally:
+            srv.stop()
+
+    @unittest.expectedFailure  # Target: Phase 24 (AX-PROTO-ZERO-TRUST)
+    def test_P0_22_ucan_blocks_token_replay_and_verifier_cannot_mint_root_tokens(self):
+        """P0-22: Verifying the same single-use UCAN token twice must fail anti-replay check."""
+        rk = b"secret-key"
+        now_i = int(time.time())
+        tok = mint_root_ucan(rk, "did:arch", "did:worker", Caveat(caps=[], allow=[], deny=[], budget={}, target_holes=["#h"], exp=now_i + 60), iat=now_i)
+        verify_ucan_chain(tok, rk, expected_aud="did:worker", now_ts=now_i)
+        with self.assertRaises(UCANSecurityError):
+            verify_ucan_chain(tok, rk, expected_aud="did:worker", now_ts=now_i)
+
+    @unittest.expectedFailure  # Target: Phase 24 (AX-PROTO-ZERO-TRUST)
+    def test_P0_23_replay_rejects_empty_or_unknown_targets_and_unsigned_forged_tape(self):
+        """P0-23: `replay_execution` with `targets=('bogus',)` or `()` must raise `ReplayError`, never `VERIFIED_DETERMINISTIC`."""
+        tape = record_execution("!AXIOM v0.1 @core\n@node #f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n", int_args=[5], cache=AxiomMerkleCache(cache_dir=self.tmp))
+        with self.assertRaises(ReplayError):
+            replay_execution(tape, targets=("bogus",))
+
+    @unittest.expectedFailure  # Target: Phase 24 (AX-PROTO-ZERO-TRUST)
+    def test_P0_24_mcp_blocks_arbitrary_path_write_and_non_dict_stdio_crash(self):
+        """P0-24: `axiom_graph_commit` must reject writes outside sandboxed workspace_root, and `serve_stdio` must handle `[]` JSON."""
+        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp24"))
+        out_buf = io.BytesIO()
+        srv.serve_stdio(io.BytesIO(b"[1, 2, 3]\n"), out_buf)
+        o = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "axiom_graph_open", "arguments": {"source": "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = VAL x\n    RET %0\n"}}})["result"]["structuredContent"]
+        victim = os.path.join(self.tmp, "outside_victim.ax")
+        c = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_graph_commit", "arguments": {"workspace_id": o["workspace_id"], "out_ax_path": victim}}})["result"]["structuredContent"]
+        self.assertNotEqual(c["status"], "COMMITTED")
+        self.assertFalse(os.path.exists(victim))
+
+    @unittest.expectedFailure  # Target: Phase 24 (AX-PROTO-ZERO-TRUST)
+    def test_P0_25_worker_cannot_weaken_spec_or_strip_tests_as_body_only_change(self):
+        """P0-25: Deleting `TEST:` vectors must NEVER be classified as `BODY_ONLY_CHANGE`, and workers cannot weaken `POST:`."""
+        ws = AxiomGraphWorkspace("ws25")
+        ws.load_program("!AXIOM v0.1 @verified\n@node #f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 10\n    TEST: [10] => 20\n  BODY:\n    %0 = ADD [x, 10]\n    RET %0\n")
+        imp = ws.compute_impact("#f", "@node #f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 10\n  BODY:\n    %0 = ADD [x, 10]\n    RET %0\n")
+        self.assertEqual(imp.change_kind, "CONTRACT_CHANGE")
+
+    # =========================================================================
+    # PHASE 25 (`AX-EVAL-REAL`) — FROZEN FAILING REGRESSIONS
+    # =========================================================================
+    @unittest.expectedFailure  # Target: Phase 25 (AX-EVAL-REAL)
+    def test_P0_26_eval_harness_refuses_pass_at_2_claim_without_live_llm(self):
+        """P0-26: `run_live_llm_evals.py` must not emit `pass_at_2_pct` in simulated no-LLM mode."""
+        from evals.run_live_llm_evals import run_v2_eval_suite
+        rep = run_v2_eval_suite(backend="simulated")
+        self.assertNotIn("pass_at_2_pct", rep)
+
+    @unittest.expectedFailure  # Target: Phase 25 (AX-EVAL-REAL)
+    def test_P0_29_primer_matches_actual_opcode_and_profile_tables(self):
+        """P0-29: `AXIOM_PRIMER.txt` must accurately reflect all profiles and `@import` support (auto-generated from compiler tables)."""
+        primer = get_primer_text()
+        self.assertNotIn("No imports", primer)
+        self.assertIn("@multitheory", primer)
+
+
+if __name__ == "__main__":
+    unittest.main()
diff -ruN v2.0.0-quarantined-baseline/tests/test_phase12_autonomous_v1_suite.py wt_phase17/tests/test_phase12_autonomous_v1_suite.py
--- v2.0.0-quarantined-baseline/tests/test_phase12_autonomous_v1_suite.py   2026-12-13 01:53:39.162086313 +0000
+++ wt_phase17/tests/test_phase12_autonomous_v1_suite.py    2026-12-13 01:55:37.837824896 +0000
@@ -6,7 +6,7 @@
     sys.path.insert(0, REPO_ROOT)

 from axiomc import __version__
-from axiomc.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
+from axiomc.experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
 from axiomc.codegen_wasm import generate_wasm_module
 from axiomc.codegen_x86_64 import generate_x86_64_elf
 from axiomc.ir import decode_l0_binary
@@ -211,7 +211,7 @@
         r_bc = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build-compiler", "-o", out_comp, "--strip"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
         self.assertIn("AUTONOMOUS COMPILER BUILT ✓", r_bc.stdout)

-        r_wg = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-wgsl", lp_ax], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
+        r_wg = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-wgsl", "--experimental-target", lp_ax], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
         self.assertIn("@compute @workgroup_size(64)", r_wg.stdout)

         # MCP 14 tools!
@@ -221,12 +221,12 @@
         with open(lp_ax, encoding="utf-8") as f: lp_src = f.read()
         mx = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_build_x86_64", "arguments": {"source": lp_src}}})["result"]["structuredContent"]
         self.assertTrue(base64.b64decode(mx["elf_base64"]).startswith(b"\x7fELF\x02\x01\x01"))
-        mg = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "axiom_emit_gpu", "arguments": {"source": lp_src, "target": "cuda"}}})["result"]["structuredContent"]
+        mg = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "axiom_emit_gpu", "arguments": {"source": lp_src, "target": "cuda", "experimental_ack": True}}})["result"]["structuredContent"]
         self.assertIn("__global__ void ax_cuda_sum_to_n", mg["source_code"])
         print("  [P12 CLI+MCP] `build --target x86_64`, `build-compiler`, `emit-wgsl/cuda` & MCP 14 tools verified ✓")

     def test_08_phase12_showcase_and_v1_0_0_release_readiness(self):
-        self.assertTrue(__version__.startswith(("1.", "2.")))
+        self.assertEqual(__version__, "0.9.0a0")
         from examples.autonomous_v1.run_phase12_showcase import run_showcase
         res = run_showcase()
         self.assertLess(res["native_bin_bytes"], 20 * 1024 * 1024)
diff -ruN v2.0.0-quarantined-baseline/tests/test_phase13_algebraic_data_suite.py wt_phase17/tests/test_phase13_algebraic_data_suite.py
--- v2.0.0-quarantined-baseline/tests/test_phase13_algebraic_data_suite.py  2026-12-13 01:53:39.162356853 +0000
+++ wt_phase17/tests/test_phase13_algebraic_data_suite.py   2026-12-13 01:55:37.838097206 +0000
@@ -392,7 +392,7 @@
         print("  [P13 CLI+MCP] `axiom infer-gbnf` & persistent MCP 15 tools (`axiom_infer_gbnf`) verified ✓")

     def test_08_phase13_showcase_and_v1_1_0_release_readiness(self):
-        self.assertTrue(__version__.startswith(("1.", "2.")))
+        self.assertEqual(__version__, "0.9.0a0")
         from examples.structured_data_infer.run_phase13_showcase import run_showcase
         res = run_showcase()
         self.assertEqual(res["nested_fields"], [693, 77, 770])
diff -ruN v2.0.0-quarantined-baseline/tests/test_phase14_multitheory_synth_suite.py wt_phase17/tests/test_phase14_multitheory_synth_suite.py
--- v2.0.0-quarantined-baseline/tests/test_phase14_multitheory_synth_suite.py   2026-12-13 01:53:39.162605684 +0000
+++ wt_phase17/tests/test_phase14_multitheory_synth_suite.py    2026-12-13 01:55:37.838351576 +0000
@@ -205,7 +205,7 @@
         print("  [P14 CLI+MCP] `axiom synth` & persistent MCP 16 tools (`axiom_synth`) verified ✓")

     def test_08_phase14_showcase_and_v1_2_0_release_readiness(self):
-        self.assertTrue(__version__.startswith(("1.", "2.")))
+        self.assertEqual(__version__, "0.9.0a0")
         from examples.multitheory_synth.run_phase14_showcase import run_showcase
         res = run_showcase()
         self.assertEqual((res["hybrid_c11"], res["hybrid_wasm"]), (28160, 28160))
diff -ruN v2.0.0-quarantined-baseline/tests/test_phase15_graph_gbnf_prune_suite.py wt_phase17/tests/test_phase15_graph_gbnf_prune_suite.py
--- v2.0.0-quarantined-baseline/tests/test_phase15_graph_gbnf_prune_suite.py    2026-12-13 01:53:39.162863564 +0000
+++ wt_phase17/tests/test_phase15_graph_gbnf_prune_suite.py 2026-12-13 01:55:37.838596926 +0000
@@ -237,7 +237,7 @@
         print("  [P15 MCP+CLI] Persistent MCP 21 tools (graph_open/upsert/impact/commit + step_check) & CLI E2E ✓")

     def test_08_phase15_showcase_and_v1_3_0_release_readiness(self):
-        self.assertTrue(__version__.startswith(("1.", "2.")))
+        self.assertEqual(__version__, "0.9.0a0")
         from examples.graph_workspace.run_phase15_showcase import run_showcase
         res = run_showcase()
         self.assertEqual((res["total_nodes"], res["body_reverified"], res["prune_status"]), (55, 1, "PRUNE_UNSAT_DEAD_BRANCH"))
diff -ruN v2.0.0-quarantined-baseline/tests/test_phase16_v2_ga_suite.py wt_phase17/tests/test_phase16_v2_ga_suite.py
--- v2.0.0-quarantined-baseline/tests/test_phase16_v2_ga_suite.py   2026-12-13 01:53:39.163131553 +0000
+++ wt_phase17/tests/test_phase16_v2_ga_suite.py    2026-12-13 01:55:37.839405176 +0000
@@ -17,7 +17,7 @@
     sys.path.insert(0, REPO_ROOT)

 from axiomc import __version__
-from axiomc.codegen_aarch64 import EM_AARCH64, generate_aarch64_elf
+from axiomc.experimental.codegen_aarch64 import EM_AARCH64, generate_aarch64_elf
 from axiomc.ir import L0_V2_MAGIC, compute_node_merkle_hash, decode_l0_binary, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import parse_l1
 from axiomc.mcp_server import AxiomMCPServer
@@ -69,7 +69,7 @@
         nat = self._build_native(asan=False)
         self.assertLess(os.path.getsize(nat), 150 * 1024)
         ver = subprocess.run([nat, "--version"], capture_output=True, text=True, check=True)
-        self.assertIn("axiom-native 2.0.0", ver.stdout)
+        self.assertIn("axiom-native 0.9.0-alpha", ver.stdout)

         for rel in [
             "examples/numeric_fuel_domains/packet_header.ax",
@@ -186,7 +186,7 @@
         pkt_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")
         out_a64 = os.path.join(self.tmp_dir, "cli_pkt.aarch64")
         env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
-        r_a = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build", "--target", "aarch64", pkt_ax, "-o", out_a64], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
+        r_a = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build", "--target", "aarch64", "--experimental-target", pkt_ax, "-o", out_a64], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
         self.assertIn("AARCH64 ELF64 BUILT DIRECTLY", r_a.stdout)
         r_tr = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "transcode", pkt_ax, "--to", "l0v2"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
         self.assertIn("L0v2 Pure Binary Graph", r_tr.stdout)
@@ -195,19 +195,25 @@
         tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
         self.assertEqual(len(tools), 22)
         src = _rt(pkt_ax)
-        ma = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_build_aarch64", "arguments": {"source": src}}})["result"]["structuredContent"]
+        ma = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_build_aarch64", "arguments": {"source": src, "experimental_ack": True}}})["result"]["structuredContent"]
         self.assertEqual((ma["status"], ma["arch"]), ("BUILT", "aarch64-linux-elf64"))
         mt = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "axiom_transcode", "arguments": {"source": src, "to": "l0v2"}}})["result"]["structuredContent"]
         self.assertGreater(mt["l0v2_bytes"], 40)
         print("  [P16 CLI+MCP] `build --target aarch64`, `transcode --to l0v2` & persistent MCP 22 tools verified ✓")

     def test_08_v2_0_0_ga_showcase_checklist_and_release_readiness(self):
-        self.assertEqual(__version__, "2.0.0")
-        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "RELEASE_CHECKLIST_v2.0.0.md")))
+        self.assertEqual(__version__, "0.9.0a0")
+        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "REMEDIATION_STATUS_v0.9.0-alpha.md")))
+        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "spec/SPEC_v0.9_Semantic_Draft.md")))
         self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "docs/v2-l0-native-evals.md")))
+        # Verify experimental CLI gate blocks `--target aarch64` without `--experimental-target`!
+        pkt_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")
+        r_blk = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build", "--target", "aarch64", pkt_ax], cwd=REPO_ROOT, capture_output=True, text=True)
+        self.assertEqual(r_blk.returncode, 2)
+        self.assertIn("EXPERIMENTAL TARGET GATE", r_blk.stderr)
         from examples.v2_ga.run_phase16_showcase import run_showcase
         res = run_showcase()
-        self.assertEqual((res["version"], res["eval_capture_pct"], res["eval_pass2_pct"]), ("2.0.0", 100.0, 100.0))
+        self.assertEqual(res["version"], "0.9.0a0")
         self.assertLess(res["native_kb"], 150.0)
         self.assertGreater(res["l0_reduction_pct"], 35.0)
         print("  [P16 V2.0.0 GA] Showcase, checklist, L0v2, ARM64, native <150KB & 25-task evals verified ✓")
diff -ruN v2.0.0-quarantined-baseline/tests/test_phase5_packaging_suite.py wt_phase17/tests/test_phase5_packaging_suite.py
--- v2.0.0-quarantined-baseline/tests/test_phase5_packaging_suite.py    2026-12-13 01:53:39.163980193 +0000
+++ wt_phase17/tests/test_phase5_packaging_suite.py 2026-12-13 01:55:37.836784416 +0000
@@ -35,7 +35,7 @@
             env_oot = {**os.environ, "PYTHONPATH": site_dir, "PYTHONDONTWRITEBYTECODE": "1"}
             self.assertEqual(json.loads(subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "check", sample_ax, "--json"], cwd=work_dir, env=env_oot, capture_output=True, text=True, check=True).stdout)["status"], "PROVED")
             self.assertIn("OK(val=420, err=NONE)", subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "run", sample_ax, "--ints", "210"], cwd=work_dir, env=env_oot, capture_output=True, text=True, check=True).stdout)
-            print("  [OUT-OF-TREE] Installed v1.0.0 `.whl` outside repo -> `check --json` & C11 `run` (val=420) ✓")
+            print("  [OUT-OF-TREE] Installed 0.9.0a0 `.whl` outside repo -> `check --json` & C11 `run` (val=420) ✓")
         finally:
             shutil.rmtree(tmp_ws, ignore_errors=True)
             shutil.rmtree(os.path.join(REPO_ROOT, "build"), ignore_errors=True)
diff -ruN v2.0.0-quarantined-baseline/tests/test_phase7_dx_evals_suite.py wt_phase17/tests/test_phase7_dx_evals_suite.py
--- v2.0.0-quarantined-baseline/tests/test_phase7_dx_evals_suite.py 2026-12-13 01:53:39.164512393 +0000
+++ wt_phase17/tests/test_phase7_dx_evals_suite.py  2026-12-13 01:55:37.837091536 +0000
@@ -201,11 +201,11 @@
         )

     def test_08_public_launch_v010_alpha_readiness(self):
-        for rel in ["RELEASE_CHECKLIST_v0.1.0-alpha.md", "docs/mcp-lsp-query.md", "docs/evals.md", ".github/workflows/ci.yml"]:
+        for rel in ["REMEDIATION_STATUS_v0.9.0-alpha.md", "spec/SPEC_v0.9_Semantic_Draft.md", "docs/mcp-lsp-query.md", "docs/evals.md", ".github/workflows/ci.yml"]:
             full = os.path.join(REPO_ROOT, rel)
             self.assertTrue(os.path.exists(full), f"Missing launch artifact: {rel}")
         with open(os.path.join(REPO_ROOT, ".github/workflows/ci.yml"), "r", encoding="utf-8") as f:
             ci_txt = f.read()
-        self.assertIn("evals/run_evals.py", ci_txt)
-        self.assertIn("test_phase7_dx_evals_suite.py", ci_txt)
+        self.assertIn("test_p0_regression_matrix.py", ci_txt)
+        self.assertIn("-fsanitize=address,undefined", ci_txt)
         print("  [P7 LAUNCH] Verified v0.1.0-alpha checklist, MkDocs DX/Evals pages & CI workflow gates ✓")
```
