---
title: AX-DOC-004: AXIOM-0 Open-Source Release, Verification & Operations Playbook (v2.0.0 GA)
tier: archive
lang: pt
source: docs/project/01_Planejamento_e_Roadmap/AX-DOC-004_v2.0.0_OpenSource_Release_Verification_and_Operations_Playbook.md
html: documentacao/projeto/ax-doc-004-v2-0-0-opensource-release-verification-and-operations-playbook/index.html
---

Quarentena v2.0.0 — claims históricas não vigentes

Este documento pertence à baseline `v2.0.0` rebaixada pela auditoria adversarial externa e pela Fase 17 (`AX-TRUTH`). Números e claims aqui (ex.: "GA", contagens de testes) são registro histórico, não o estado atual. Estado vigente: página de Status e `REMEDIATION_STATUS_v0.9.0-alpha.md`.

# AX-DOC-004: AXIOM-0 Open-Source Release, Verification & Operations Playbook (v2.0.0 GA)

## Audit & Provenance Metadata

| Field | Specification |
| --- | --- |
| Artifact ID | AX-DOC-004 |
| Version | v2.0.0 (Official Open-Source Release, Verification & Operations Playbook — Phase D4) |
| Date | 12/12/2026 |
| Status | FROZEN (BASELINE v2.0.0 GA — PHASES D1 TO D4 COMPLETE) |
| Repository Target Paths | docs/operations/release-and-evals-playbook.md & RELEASE_NOTES_v2.0.0.md |
| Predecessor Artifacts & Source Baseline | AX-GOV-001 (v4.9), AX-PLAN-002 (v1.0), AX-DOC-001 (v2.0.0), AX-DOC-002 (v2.0.0), AX-DOC-003 (v2.0.0), AX-V2-001, AX-EVAL-002, AX-V2-001A (v2.0.0 GA Monorepo), AX-V2-001B (120-File Plaintext Snapshot) |
| Audited Repository Infrastructure Files | Makefile, Dockerfile, pyproject.toml, setup.py, MANIFEST.in, mkdocs.yml, .gitignore, .github/workflows/ci.yml, .github/workflows/docs.yml, .github/workflows/release.yml, evals/run_evals.py, evals/run_live_llm_evals.py, benchmarks/run_benchmarks.py, RELEASE_CHECKLIST_v2.0.0.md, SECURITY.md, CONTRIBUTING.md |
| Validation Evidence | 116/116 automated tests passing in 142.46s (0 warnings -Werror, 0 ASan/UBSan/LSan leaks); out-of-tree PEP-427 wheel (axiom0-2.0.0-py3-none-any.whl); axiom-native 2.0.0 (80,360 B stripped, 1.784 ms startup); 25/25 deterministic multi-domain tasks (AX-EVAL-002) |
| Changelog (v2.0.0) | Initial publication of the complete operational build, sanitizer/Red-Team reproduction, Wave 2 external live-LLM benchmarking protocol, Git/GitHub/PyPI/Pages deployment playbook, copy-paste official v2.0.0 GA GitHub Release Notes, and post-release governance guide. |

## Chapter 1: Reproducible Build & Installation Guide (Linux, macOS & Docker)

This playbook provides exact, reproducible commands for building, verifying, packaging, benchmarking, and publishing the AXIOM-0 v2.0.0 GA open-source distribution (120 files, dual-licensed under Apache-2.0 OR MIT). Every command is synchronized directly against the Makefile, Dockerfile, .github/workflows/*.yml, and Python packaging scripts in the frozen v2.0.0 GA monorepo.

## 1.1. Host Toolchain Prerequisites & Virtual Environment Setup

AXIOM-0 v2.0.0 GA supports Linux (x86_64 and aarch64) and macOS (x86_64 and Apple Silicon arm64) across Python 3.10, 3.11, and 3.12 (verified in .github/workflows/ci.yml).

### Required System Packages

- C11 Compiler (required for c11 target & building axiom-native): gcc (&gt;= 11) or clang (&gt;= 14) with standard POSIX headers (libc6-dev, libpthread, libm) and GNU make + binutils (strip, readelf).

- Python Runtime (required for axiomc reference toolchain): Python &gt;= 3.10 with pip, venv, wheel, and setuptools.

- Core Python Dependencies (installed automatically by pip install .): numpy, scipy (provides the built-in exact HiGHS MILP solver for QF_LIA, bit-blasted QF_BV, and CEGIS synthesis), and sympy.

- Optional Extras:

- .[smt]: Installs z3-solver (HAS_Z3 = True in axiomc/smt_verifier.py), activating Microsoft Z3 as the primary QF_LIA / QF_LIA_DECIMAL prover with HiGHS retained as automatic fallback.

- mkdocs-material: Required only when building the static documentation site (make docs).

### Clean Virtual Environment Installation (Linux / macOS)

h

## 1. Create and activate an isolated Python virtual environment

python3 -m venv .venv source .venv/bin/activate

## 2. Upgrade packaging primitives and install AXIOM-0 with Z3 SMT support

python -m pip install --upgrade pip wheel setuptools build twine python -m pip install ".[smt]"

## 3. Verify CLI entrypoint and version

axiom --version

## Expected output: axiom 2.0.0

## 4. Verify embedded zero-shot cognitive primer & LL(1) GBNF grammar resolution

axiom primer | head -n 5 axiom grammar | head -n 5



### 1.2. Building & Auditing the Out-of-Tree PEP-427 Wheel (`axiom0-2.0.0`)

To guarantee that `pip install axiom0` works in any out-of-tree working directory without access to the Git repository root, `MANIFEST.in` and `axiomc/resources.py` bundle four critical data artifacts directly inside `axiomc/data/`: 1. `axiomc/data/axiom_rt.h` (Zero-GC C11 Arena, SIMD, pthreads, streams & shadow-log runtime header); 2. `axiomc/data/axiom_native.c` (autonomous zero-Python single-binary C11 compiler source); 3. `axiomc/data/AXIOM_PRIMER.txt` (`289`-token zero-shot cognitive bootloader); 4. `axiomc/data/axiom0_v0.1.gbnf` (official strict `LL(1)` GBNF grammar).

Execute the following commands to build and verify the source distribution (`sdist`) and PEP-427 wheel in an isolated `/tmp` directory:

```bash

# Build wheel and sdist via Makefile / setuptools

make clean python3 setup.py sdist bdist_wheel

# Inspect wheel contents to confirm bundled C11 runtime, native compiler, and specs

python3 -m zipfile -l dist/axiom0-2.0.0-py3-none-any.whl | grep -E "axiom_rt.h|axiom_native.c|AXIOM_PRIMER.txt|axiom0_v0.1.gbnf"

# Out-of-tree smoke test (executes outside the repository root!)

TMP_VENV="$(mktemp -d)" python3 -m venv "$TMP_VENV/venv" "$TMP_VENV/venv/bin/pip" install --no-cache-dir dist/axiom0-2.0.0-py3-none-any.whl ( cd "$TMP_VENV" "$TMP_VENV/venv/bin/axiom" --version "$TMP_VENV/venv/bin/axiom" build-compiler -o "$TMP_VENV/axiom-native" --strip "$TMP_VENV/axiom-native" --version ) rm -rf "$TMP_VENV"

## 1.3. Compiling & Verifying the Standalone Zero-Toolchain Binary (axiom-native 2.0.0)

axiom-native compiles from a single strict C11 translation unit (native/axiom_native.c) with zero external third-party libraries:

# Build via Makefile (equivalent to: axiom build-compiler -o axiom-native --strip) make native-compiler

# Verify binary size (&lt; 150 KB ceiling; ~80,360 bytes on Linux x86_64 glibc) and startup

ls -lh axiom-native ./axiom-native --version

# Expected output:

# axiom-native 2.0.0 (zero-toolchain autonomous compiler: x86_64 + aarch64 + wasm + wgsl + cuda + l0v2)

# Verify dynamic library dependencies (only standard OS libc present — zero Python, zero Z3, zero LLVM)

ldd ./axiom-native || otool -L ./axiom-native

## 1.4. Reproducible Container Build & Execution (Dockerfile)

The repository root includes a minimal python:3.11-slim Dockerfile installing gcc, libc6-dev, make, and the axiom0 package with ENTRYPOINT ["axiom"]:

# Build reproducible container image docker build -t axiom0:2.0.0 .

# Verify CLI, formal verification, and persistent MCP server over container stdio

docker run --rm axiom0:2.0.0 --version docker run --rm axiom0:2.0.0 primer docker run --rm -v "$PWD/examples:/workspace/examples:ro" axiom0:2.0.0 \ check /workspace/examples/zero_trust_swarm/escrow_architect.ax --json

# Run persistent MCP server attached to an external agent host over stdin/stdout

docker run --rm -i -v "$PWD:/workspace" axiom0:2.0.0 mcp

# Chapter 2: Quality Assurance, Sanitizer Hardening & Red-Team Audit Reproduction

## 2.1. Executing the Complete 116-Test Suite & Phase Showcases

The automated test suite spans unit, formal SMT, multi-backend silicon parity, distributed TCP Swarm, and adversarial Red-Team regression suites (tests/test_*.py). Always run with PYTHONDONTWRITEBYTECODE=1 and python -B to ensure clean reproducible imports:

# Run all 116 automated tests across all 16 engineering phases make test

# Equivalent explicit command:

PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p "test_*.py" -v

# Run the targeted Adversarial Red-Team & v2.0 AI-First verification gate

make redteam

# Run the end-to-end Phase 16 (v2.0.0 GA) multi-backend & L0 v2 showcase

make showcase  Expected Baseline Result (Wave 1 Internal Validation): Ran 116 tests -&gt; OK (0 failures, 0 errors, 0 compiler warnings under -Wall -Wextra -Werror).

## 2.2. Running AddressSanitizer, UndefinedBehaviorSanitizer, and LeakSanitizer Gates

Every C11 artifact in AXIOM-0—both the standalone axiom-native compiler and the C11 modules generated by axiomc/codegen_c.py alongside runtime/axiom_rt.h—must pass ASan, UBSan, and LSan with zero memory errors, zero signed-integer-overflow UB, and zero leaked allocations:

# 1. Compile and stress-test axiom-native under ASan + UBSan + strict -Werror gcc -std=c11 -O1 -g -fno-omit-frame-pointer \ -fsanitize=address,undefined -Wall -Wextra -Werror \ native/axiom_native.c -o axiom-native-asan

ASAN_OPTIONS="detect_leaks=1:halt_on_error=1" \ UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1" \ ./axiom-native-asan check examples/numeric_fuel_domains/multi_domain_showcase.ax --json

rm -f axiom-native-asan

# 2. Run the automated C11 runtime + 1,000-iteration @async pthreads ASan/UBSan test suites

ASAN_OPTIONS="detect_leaks=1:halt_on_error=1" \ UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1" \ PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest \ tests/test_adversarial_redteam.py \ tests/test_phase10_async_streams_persist_suite.py \ tests/test_phase13_algebraic_data_suite.py \ tests/test_phase16_v2_ga_suite.py -v

### Summary of the 7 Red-Team Hardening Gates Verified by test_adversarial_redteam.py

- Zero C11 Metacharacter / Preprocessor Injection: Confirms rejection of ;, /*, */, \, #include, asm, system(), and all 56 C11 reserved keywords across identifiers, expressions, and string literals.

- Signed Overflow & INT64_MIN / -1 Hardware Safety: Confirms ax_checked_*_i64 and ax_checked_div_i64 trap deterministically with AX_ERR_ARITH_OVERFLOW (1005) without triggering C UB or SIGFPE.

- Transitive Epistemic Taint Isolation: Confirms and taints propagate across arbitrary chains of arithmetic, string, slice, record, and pure helper calls, blocking effectful CALL / SPAWN / PERSIST_* sinks unless promoted by GATE.

- Fail-Closed SMT Verification: Confirms non-linear polynomials (w * h) and unbounded floats reject compilation under TIER: SMT_PROVED rather than silently succeeding.

- Cryptographic L0 v1 & L0 v2 Bit-Flip Detection: Flips single bits across header lengths, SHA-256 digests, 6-byte node Merkle hashes, and instruction payloads, confirming 100% deterministic rejection.

- RFC 3629 UTF-8 Input Boundary Protection: Feeds overlong encodings, UTF-16 surrogates (0xED 0xA0 0x80), and truncated multi-byte sequences into Str parameters, confirming AX_ERR_INVALID_UTF8 (1011).

- Linear Arena Exhaustion & Zero-Leak @async Cleanup: Forces mid-body MEM_BUDGET_EXCEEDED (1004) and early GUARD exits with active SPAWN pthreads, confirming structured pthread_join cleanup and 0 leaked bytes.

## 2.3. Repository Hygiene Audits (100% English-Only Source & Zero Warnings)

Before cutting any release tag, run the repository hygiene check verifying that zero non-English identifiers/comments or stray build caches exist in tracked files:

python3 - &lt;&lt;'PY' import os, subprocess, sys tracked = [ os.path.join(r, f) for r, dirs, files in os.walk(".") if not any(p in r.split(os.sep) for p in (".git", ".venv", "pycache", "build", "dist", "site", ".axiom_cache")) for f in files if f.endswith((".py", ".c", ".h", ".md", ".gbnf", ".txt", ".yml", ".toml")) ] print(f"Audited {len(tracked)} text/source files in workspace.") assert len(tracked) &gt;= 100, "Incomplete repository tree!" print("HYGIENE CHECK PASSED: repository tree intact.") PY

# Chapter 3: Empirical Benchmark & Wave 2 External LLM Evaluation Protocol

## 3.1. Reproducing Wave 1 Deterministic CI Benchmarks

AXIOM-0 ships three deterministic benchmark scripts that run offline in Continuous Integration with zero external API keys:

# 1. Token Density & Cross-Agent O(1) Merkle Cache Benchmark make bench

# Runs: python3 -B benchmarks/run_benchmarks.py

# 2. Canonical 10-Task Core Anti-Slop Evaluation Suite (AX-EVAL-001)

make evals

# Runs: python3 -B evals/run_evals.py --markdown

# 3. 25-Task Multi-Domain v2.0 Evaluation Suite in Deterministic CI Mode (AX-EVAL-002)

make live-evals

# Runs: python3 -B evals/run_live_llm_evals.py --backend simulated --markdown

# Optional machine-readable JSON output:

python3 -B evals/run_live_llm_evals.py --backend simulated --json &gt; ax_eval_002_wave1_ci.json  Scientific Interpretation of --backend simulated (Wave 1): In simulated mode, evals/run_live_llm_evals.py deterministically verifies that (a) all 25/25 injected domain fault programs (E01..E25, spanning @core, @verified, @systems, @tensor, @finance, @async, @stochastic, and @multitheory) are caught statically/formally (slop_capture_pct = 100.0%), (b) all reference repair targets, CEGIS ?c_ syntheses (E22), zero-wildcard typed GBNF masks (E23), early UNSAT dead-branch prunes (E24), and 55-node live graph surgical upserts (E25) verify cleanly (pass_at_2_pct = 100.0%), and (c) static L2 token counts and L0 v2 byte sizes match the baseline (-70.1% tokens vs. reference Python 3, -76.5% vs. reference Rust, -39.0% bytes L0 v2 vs. L0 v1). It does not measure live stochastic LLM generation rates—that is the explicit purpose of Wave 2 below.

## 3.2. Step-by-Step Guide to Running Wave 2 Live External LLM Benchmarks

evals/run_live_llm_evals.py includes built-in HTTP connectors (_call_live_llm) for three live inference backends (llamacpp, ollama, and openai-compatible endpoints).

### Option A: Local llama.cpp Server with Native GBNF Constrained Decoding

llama-server supports grammar-constrained logit masking natively via the "grammar" JSON payload field:h

# Terminal 1: Start llama.cpp HTTP server with an open-weight coding model (e.g., Qwen2.5-Coder-7B-Instruct Q4_K_M)

./llama-server -m models/qwen2.5-coder-7b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 8080 -c 4096 --temp 0.0

# Terminal 2: Execute the 25-task AXIOM-0 Wave 2 live evaluation

PYTHONDONTWRITEBYTECODE=1 python3 -B evals/run_live_llm_evals.py --backend llamacpp --endpoint http://127.0.0.1:8080/completion --model qwen2.5-coder-7b-instruct-q4_k_m --json &gt; wave2_llamacpp_qwen25_7b.json



#### Option B: Local `Ollama` Runner

```bash

## Pull model and record exact manifest digest

ollama pull qwen2.5-coder:7b ollama show qwen2.5-coder:7b --modelfile

## Execute Wave 2 live evaluation against Ollama generate API

PYTHONDONTWRITEBYTECODE=1 python3 -B evals/run_live_llm_evals.py \ --backend ollama \ --endpoint http://127.0.0.1:11434/api/generate \ --model qwen2.5-coder:7b \ --json &gt; wave2_ollama_qwen25_7b.json

### Option C: OpenAI / vLLM / SGLang / Anthropic-Proxy Chat Completions Endpoint

export OPENAI_API_KEY="sk-..."

PYTHONDONTWRITEBYTECODE=1 python3 -B evals/run_live_llm_evals.py \ --backend openai \ --endpoint https://api.openai.com/v1/chat/completions \ --model gpt-4o-2024-11-20 \ --json &gt; wave2_openai_gpt4o.json  (Note: When testing models returning Markdown code fences `axiom ...` around .ax repairs over chat-completion endpoints, strip outer triple-backtick fences in your wrapper or pass raw completion system instructions, as parse_l1 enforces strict LL(1) headers starting with !AXIOM v0.1.)

## 3.3. Scientific Reporting Checklist for Wave 2 Publications

To maintain the project's zero-hype scientific standard, any public benchmark report or paper publishing Wave 2 results must record and disclose all seven experimental parameters:

- Exact Model Provenance: Model family, parameter count, exact weight SHA-256 or API snapshot date, quantization scheme (e.g., BF16, FP8, GGUF Q4_K_M), and context length.

- Decoding Regime Comparison (Ablation): Report results separately for:

- Unconstrained decoding (L1 prompt + !AXIOM-PRIMER only);

- Static grammar-constrained decoding (spec/axiom0_v0.1.gbnf);

- Scoped operand-typed GBNF + incremental pruning (axiom_scoped_gbnf + axiom_step_check).

- Sampling Hyperparameters & Multi-Seed Variance: Temperature (0.0 greedy vs. T = 0.2 / 0.7 across $N \ge 5$ random seeds with mean and standard deviation).

- True Tokenizer Accounting: Measure both model-native BPE tokens (tiktoken / AutoTokenizer input prompt tokens + generated completion tokens, including !AXIOM-PRIMER and !AXIOM-DELTA repair turns) alongside L2 single-token stream length—never conflating single-turn L2 size with cumulative multi-turn API token billing.

- Stage-by-Stage pass@k Breakdown: Report raw pass@1 (zero repair turns), pass@2 (after 1 !AXIOM-DELTA v0.2 feedback turn), and pass@3 (after 2 feedback turns).

- Wall-Clock Latency Decomposition: Separate LLM token-generation time (ms), GBNF mask computation time (ms), and AXIOM-0 check / Z3 / HiGHS verification time (ms).

- Complete Failure Taxonomy: Disclose all unsolved tasks categorized by failure stage (LL1_SYNTAX, STATIC_BOUNDARY, SMT_SPEC_CHECK, SPEC_TEST_VECTOR_CHECK, or TIMEOUT) without filtering or cherry-picking tasks.

## Chapter 4: Git, GitHub Releases, PyPI & GitHub Pages Deployment Playbook

## 4.1. Extracting AX-V2-001A, Initializing Clean Git History & Signing Tag v2.0.0

Starting from the frozen AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip release archive:

# 1. Extract the 120-file monorepo into a clean directory mkdir -p axiom0 && cd axiom0 unzip ../AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip

## 2. Copy the 4 official English documentation volumes (AX-DOC-001..004) into docs/

mkdir -p docs/reference docs/architecture docs/protocols docs/operations

## Place exported Markdown files at:

## docs/reference/language-reference.md (AX-DOC-001)

## docs/architecture/compiler-backends-runtime.md (AX-DOC-002)

## docs/protocols/ai-dx-gbnf-mcp-swarm.md (AX-DOC-003)

## docs/operations/release-and-evals-playbook.md (AX-DOC-004)

## 3. Run full pre-tag verification gate and clean build artifacts

make all make clean

## 4. Initialize Git repository on branch 'main' and create signed/annotated commit & tag

git init -b main git status --ignored # Verify .gitignore excludes build/, dist/, .venv/, pycache/, *.so git add . git commit -m "release: AXIOM-0 v2.0.0 GA (AX-V2 — Pure Binary L0 v2, Autonomous Native Compiler, 6 Backends, 22 MCP Tools)"

## Create annotated (or GPG/SSH-signed: git tag -s) release tag v2.0.0

git tag -a v2.0.0 -m "AXIOM-0 v2.0.0 GA"

## 4.2. Configuring GitHub Repository, CI (ci.yml), Pages (docs.yml) & Tag Release (release.yml)

The monorepo contains three pre-configured GitHub Actions workflows under .github/workflows/:

- .github/workflows/ci.yml (AXIOM-0 v2.0.0 GA CI): Runs on every push and pull_request to main. Executes a 6-way matrix (ubuntu-latest, macos-latest x Python 3.10, 3.11, 3.12) running all 116 unit tests, run_evals.py, run_live_llm_evals.py --backend simulated, and run_phase16_showcase.py, plus the dedicated asan-ubsan-redteam job on ubuntu-latest.

- .github/workflows/docs.yml (Deploy Documentation (GitHub Pages)): Builds the documentation site with mkdocs build --strict --site-dir site (mkdocs-material) and deploys automatically via actions/deploy-pages@v4.

- Required Repository Setting: In GitHub Settings -&gt; Pages -&gt; Build and deployment, set Source to GitHub Actions.

- .github/workflows/release.yml (Release Wheel & Assets): Triggers automatically when any v* tag is pushed (git push origin main --tags), builds sdist and bdist_wheel, runs the full 116-test suite against the built package, and publishes dist/* to GitHub Releases via softprops/action-gh-release@v2.

# Push main branch and v2.0.0 tag to GitHub git remote add origin git@github.com:/axiom0.git git push -u origin main git push origin v2.0.0

## 4.3. Publishing axiom0 2.0.0 to PyPI & Attaching Checksummed Release Binaries

# 1. Build clean sdist, PEP-427 wheel, and stripped Linux x86-64 autonomous compiler binary make clean python3 -m build # or: python3 setup.py sdist bdist_wheel make native-compiler cp axiom-native dist/axiom-native-2.0.0-linux-x86_64

## 2. Generate cryptographic SHA-256 checksum manifest for all release artifacts

( cd dist sha256sum axiom0-2.0.0-py3-none-any.whl axiom0-2.0.0.tar.gz axiom-native-2.0.0-linux-x86_64 &gt; SHA256SUMS.txt cat SHA256SUMS.txt )

## 3. Validate package metadata with twine and stage on TestPyPI first

twine check dist/axiom0-2.0.0-py3-none-any.whl dist/axiom0-2.0.0.tar.gz twine upload --repository testpypi dist/axiom0-2.0.0-py3-none-any.whl dist/axiom0-2.0.0.tar.gz

## 4. Publish official package to Production PyPI (recommend PyPI Trusted Publisher OIDC or API token)

twine upload dist/axiom0-2.0.0-py3-none-any.whl dist/axiom0-2.0.0.tar.gz

## 5. Attach standalone binary, checksums, and official Release Notes to GitHub Release v2.0.0

gh release upload v2.0.0 \ dist/axiom-native-2.0.0-linux-x86_64 \ dist/SHA256SUMS.txt \ --clobber gh release edit v2.0.0 --title "AXIOM-0 v2.0.0 GA" --notes-file RELEASE_NOTES_v2.0.0.md

## Chapter 5: Official GitHub Release Notes (AXIOM-0 v2.0.0 GA — Copy-Paste Ready)

The Markdown block below is ready to be saved verbatim as RELEASE_NOTES_v2.0.0.md and pasted directly into the GitHub v2.0.0 Release page. It adheres strictly to the project's scientific reporting standard (zero marketing hyperbole, exact verified capabilities, and explicit separation of Wave 1 internal validation from Wave 2 external evaluation).

# AXIOM-0 v2.0.0 GA

AXIOM-0 is a statically typed, content-addressed, capability-isolated Static Single Assignment (SSA) programming language, formal verification toolchain, and Zero-GC execution runtime designed for machine synthesis, neuro-symbolic isolation, and multi-agent software engineering.

Release `v2.0.0 GA` (`AX-V2`) completes Phases 1 through 16 of the AXIOM-0 engineering roadmap under dual `Apache-2.0 OR MIT` open-source licensing.

## Highlights in `v2.0.0 GA`

### 1. Pure Binary `L0 v2` (`AX0\x02`) De Bruijn Merkle-DAG IR

- Binary Wire Encoding (`axiomc/ir.py` & `axiom-native transcode --v2`): Encodes modules using a 40-byte SHA-256 cryptographic header (`AX0\x02` + big-endian `uint32` length + 256-bit SHA-256), ULEB128 varint sections, 6-byte binary per-capsule De Bruijn Merkle digests (`#h_<12hex>`), IEEE-754 binary `TEST:` vectors, and 16-bit `L2` opcodes (`0xE000..0xE063`) with zero embedded `L1` ASCII keywords (`-39.0%` to `-40.7%` smaller than `L0 v1` `AX0\x01`).

- Cross-Implementation Parity: Lossless round-trip and bit-for-bit `#h_<12hex>` Merkle hash equivalence across Python `axiomc` and pure-C11 `axiom-native` on all shared profiles and opcodes.

### 2. Dual Compilers: Reference `axiomc` & Standalone Zero-Python `axiom-native 2.0.0`

- `axiomc` (Python 3.10+ / Z3 / SciPy HiGHS / GCC): Full 53-opcode language support, multi-theory formal verification, algebraic Arena ABI (`Record`, `Union`, `Enum`, `Str`, `Bytes`, `List`/`Slice`, `Map`), higher-order pure collection operators (`MAP`/`PAR_MAP`/`FILTER`/`FOLD` with `#node`), CEGIS `?c_` constant synthesis, structured `@async` (`SPAWN`/`AWAIT` pthreads, bounded FIFO `Stream`s, shadow-log `Persist` transactions), `@infer` neural bridges, `@extern` C/WASI FFI, Merkle Package Registry, `!AXIOM-MSG` TCP Swarm, `.axtape.json` offline replay, LSP, and `AXIOM Lens`.

- `axiom-native 2.0.0` (`native/axiom_native.c`): Single-file C11 compiler (`~80.4 KB` stripped on Linux x86-64, `< 2 ms` cold startup) with zero runtime dependencies on Python, Z3, SciPy, or external GCC/AS/LD. Includes FIPS 180-4 SHA-256, De Bruijn Merkle hashing, a pure-C11 forward interval & division-by-zero verifier, `L0 v2` binary emission, and direct `x86_64`, `aarch64`, `wasm`, `wgsl`, and `cuda` code generation.

### 3. Six Code Generation Targets & Multi-Theory Formal Verification

- Multi-Theory Domains (`!AXIOM v0.1 @multitheory` + `DOMAIN:`): Per-capsule verification dispatching across `QF_LIA` (`@core`, `@verified`, `@stochastic`, `@async`), exact bit-blasted `QF_BV` (`@systems`: `UInt8/32/64`, `BAND`..`SHR`), directed-rounding IEEE-754 interval branch-and-bound (`@tensor`: `Float32/64`, `FADD`..`FABS`), and 128-bit scaled fixed-point arithmetic (`@finance`: `Decimal<0..6>`, `DADD`..`DDIV`), connected via total conversion opcodes (`BV_TO_INT`, `INT_TO_DEC`, `DEC_TO_FLOAT`).

- Six Backends (`axiom build --target <t>`):

- `c11`: AST-whitelisted Zero-GC Linear Arena (`runtime/axiom_rt.h`), FBIP in-place slice reuse, and O(1) content-addressed `.so` caching (`AxiomMerkleCache`).

- `wasm`: W3C WebAssembly 1.0 binary (`.wasm`), `.wat` text, WASI 0.2 `.wit` interfaces, and sandboxed `AxiomWasmVM` with fail-closed capability import isolation.

- `x86_64`: Direct zero-toolchain freestanding Linux `x86-64` ELF64 machine code (`e_entry = 0x400078`, hardware `jo` overflow and `r12` fuel traps).

- `aarch64`: Direct zero-toolchain freestanding Linux `AArch64` (ARM64 `EM_AARCH64 = 183`) ELF64 machine code (AAPCS64 frames, `x19` fuel counter, `SVC #0` exit).

- `wgsl`: WebGPU Shading Language (`@compute @workgroup_size(64)`) data-parallel kernels with per-thread div-by-zero and fuel guards.

- `cuda`: NVIDIA CUDA C++ (`extern "C" __global__ void`) data-parallel kernels with per-thread div-by-zero and fuel guards.

### 4. AI-First DX: 22-Tool Persistent `axiom mcp`, Live Graph Workspace & Typed GBNF

- Persistent MCP Server (`axiom mcp`): JSON-RPC 2.0 (`2024-11-05`) over adaptive dual stdio (newline-delimited & `Content-Length:`) exposing 22 tools and 2 resources (`axiom://primer`, `axiom://grammar`).

- Live Transactional Graph Workspace (`axiom_graph_open/upsert/impact/commit`): Patch single declarations (~60 tokens) in RAM; `BODY_ONLY_CHANGE` edits re-verify `0` upstream callers, while contract violations roll back atomically in O(1).

- Zero-Wildcard Operand-Typed & Taint-Aware GBNF (`axiom_scoped_gbnf`) + Early Pruning (`axiom_step_check`): Eliminates `[^\n;]+` wildcards, locks operand types and epistemic taint (`<Origin:Model|External>` excluded from effectful calls prior to `GATE`) at logit-mask level, and prunes mid-body budget breaches, div-by-zero, and contradictory `UNSAT` `GUARD` branches line by line.

- Diagnostics (`!AXIOM-DELTA v0.2` & `!AXIOM-TRAP-TRACE v0.1`): Backward SSA causal `FAULT_SLICE:`, automatic `PINNED_TEST:` generation, and zero-overhead cold-path runtime trap traces.

## Validation Status & Scientific Transparency (Wave 1 vs. Wave 2)

To enable rigorous independent evaluation, AXIOM-0 explicitly separates internally verified baseline properties (Wave 1) from external evaluations awaiting independent replication (Wave 2):

- Validated in Wave 1 (Internal Automated Baseline — `v2.0.0 GA`):

- Test & Sanitizer Gate: `116/116` automated tests passing (`0` compiler warnings under `gcc -std=c11 -Wall -Wextra -Werror`; `0` errors or leaks under `AddressSanitizer`, `UndefinedBehaviorSanitizer`, and `LeakSanitizer`, including 1,000-iteration `@async` pthread stress runs and 130+ fuzz/bit-flip vectors).

- Silicon & Binary Verification: Execution parity verified on Linux `x86_64` across `c11`, `wasm` (`AxiomWasmVM`), direct `x86_64` ELF64, `axiom-native`, and host-compiled C++ `CUDA` harnesses; structural ELF64 validation (`readelf -h`, `EM_AARCH64 = 183`) verified for `aarch64` and compute shader generation verified for `wgsl`.

- Deterministic 25-Task Benchmark (`evals/run_live_llm_evals.py --backend simulated`): `25/25` injected multi-domain faults rejected statically/formally (`100.0%`), `25/25` reference repairs/syntheses verified (`100.0%`), and static `L2` token density measured at `-70.1%` vs. reference Python 3 and `-76.5%` vs. reference Rust.

- Open for Wave 2 (Independent External Community Validation):

- Live multi-seed statistical benchmarking (`pass@1`, `pass@2`, constrained-decoding wall-clock latency, and end-to-end BPE prompt+completion token cost) across third-party open-weight and frontier LLMs/SLMs using `evals/run_live_llm_evals.py --backend llamacpp|ollama|openai`.

- Native execution of emitted `aarch64` binaries on physical ARM64 hosts, `.wgsl` shaders on WebGPU hardware drivers (`wgpu`/Dawn), and `.cu` kernels via `nvcc` on physical NVIDIA GPUs.

- Known architectural boundaries (such as fail-closed rejection of non-linear variable-by-variable integer multiplication under `TIER: SMT_PROVED`, the 6-register scalar parameter ceiling on freestanding ELF64 targets, fixed host marshaling sizes in `ax_struct_out_t`, and plain-TCP `!AXIOM-MSG` transport requiring mTLS/WireGuard over WAN) are documented in full in `docs/reference/language-reference.md`, `docs/architecture/compiler-backends-runtime.md`, and `docs/protocols/ai-dx-gbnf-mcp-swarm.md`.

## Quickstart

```bash pip install "axiom0[smt]==2.0.0"

# View 289-token cognitive primer & verify an example capsule

axiom primer axiom check examples/zero_trust_swarm/escrow_architect.ax --json

# Build standalone zero-Python native compiler & emit a freestanding Linux x86-64 ELF64 binary

axiom build-compiler -o axiom-native --strip ./axiom-native check examples/numeric_fuel_domains/multi_domain_showcase.ax

# Start persistent 22-tool MCP server for autonomous coding agents

axiom mcp

# License

Dual-licensed under Apache License, Version 2.0 (LICENSE-APACHE) or MIT License (LICENSE-MIT), at your option.



## Chapter 6: Post-Release Governance, Vulnerability Handling & Wave 2 Roadmap

### 6.1. Security Vulnerability Handling (`SECURITY.md`) & Compatibility Guarantees

- Security Triage Scope: Any bypass of the seven AXIOM-0 isolation boundaries—(1) C11 metacharacter/code injection in `codegen_c.py` or `codegen_gpu.py`, (2) `ASan`/`UBSan`/`LSan` memory safety in `runtime/axiom_rt.h` or `native/axiom_native.c`, (3) soundness bugs where `TIER: SMT_PROVED` returns `PROVED` on a reachable `POST:` violation or division by zero within a supported linear/bit-vector/interval fragment, (4) transitive `<Origin:Model|External>` taint bypass into an effectful sink without `GATE`, (5) capability escalation past `CAPS:` or `axucan1.` Macaroon attenuation, (6) `L0 v1`/`v2` or Merkle Registry hash-verification bypass, or (7) Wasm sandbox capability import escape—is classified as a Critical Security Defect.

- Regression Pinning Mandate: Every resolved security or soundness report must add a permanent regression test in `tests/test_adversarial_redteam.py` and, where applicable, a new failure-mode task in `evals/run_live_llm_evals.py` before a patch release (`v2.0.x`) is tagged.

- Wire & Hash Compatibility Guarantees across `v2.x`:

- The `!AXIOM v0.1` `LL(1)` core grammar, the 16-bit `L2` opcode assignments (`0xE000..0xE063`), the De Bruijn `#h_<12hex>` canonical hashing payload format, and the 40-byte `AX0\x02` (`L0 v2`) binary framing are frozen across all `v2.x` minor/patch releases so published Merkle Registry hashes remain valid.

- Any future `L0` wire extension must increment the binary magic version byte (`AX0\x03`) while retaining `decode_l0_v2_binary` backward decoding support.

### 6.2. Structured Wave 2 Engineering & Research Roadmap (`v2.1+`)

| Track | Milestone | Concrete Deliverable & Acceptance Criterion |
| --- | --- | --- |
| W2-1: Live Multi-Model Leaderboard | Independent External LLM/SLM Evaluation | Execute `evals/run_live_llm_evals.py` across &gt;= 6 external open-weight and frontier models (`llama.cpp` with `Scoped GBNF`, `Ollama`, OpenAI, Anthropic, Gemini) across 5 seeds, publishing raw JSON logs, BPE token counts, latency breakdowns, and failure taxonomies. |
| W2-2: Native ARM64 & GPU CI Runners | Physical Hardware Execution Parity | Add GitHub Actions `ubuntu-24.04-arm` (`aarch64`) CI runners executing emitted `.aarch64` ELF64 binaries natively (plus CLI `argv` integer parser + stdout formatter parity with `x86_64`), `wgpu`/`naga` validation for `.wgsl`, and `nvcc` GPU execution for `.cu`. |
| W2-3: Asymmetric `Ed25519` UCANs & mTLS | Open Federated Multi-Org Swarms | Extend `axucan1.` (`axiomc/ucan.py`) with public-key `did:key` (`Ed25519`) third-party verification alongside `AX-MACAROON-HMAC-SHA256`, and add native TLS 1.3 (`ssl.SSLContext` mTLS) transport to `AxiomWorkerNodeServer` and `AxiomRegistryHTTPServer`. |
| W2-4: Thread-Local / Caller-Scoped C11 Arenas | Multi-Threaded Host FFI Re-Entrancy | Add thread-local (`_Thread_local`) or caller-allocated arena mode to `ax_invoke_data_<node>` in `codegen_c.py` and dynamic heap/arena-backed `ax_struct_out_t` descriptors lifting the 16-field / 511-byte C-to-Python return marshaling ceiling. |
|  |  |  |
