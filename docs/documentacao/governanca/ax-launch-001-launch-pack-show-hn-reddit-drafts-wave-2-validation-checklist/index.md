---
title: AX-LAUNCH-001 | Launch Pack: Show HN, Reddit Drafts & Wave 2 Validation Checklist
tier: archive
lang: pt
source: docs/project/00_Governanca_e_Auditoria/AX-LAUNCH-001_Launch_Pack__Show_HN__Reddit_Drafts___Wave_2_Validation_Checklist.md
html: documentacao/governanca/ax-launch-001-launch-pack-show-hn-reddit-drafts-wave-2-validation-checklist/index.html
---

# AX-LAUNCH-001 | Launch Pack: Show HN, Reddit Drafts & Wave 2 Validation Checklist

QUARANTINED PRE-RELEASE — REMEDIATION NOTICE (AX-GOV-001 v5.7 / AX-PLAN-001 v5.3 Gate 19.5) Status Rebaixado: O selo anterior FROZEN PRE-WAVE-2 LAUNCH PACK / BASELINE v2.0.0 GA está REVOGADO e substituído por QUARANTINED PRE-RELEASE. Aviso de Métricas Revogadas: As métricas e alegações herdadas da baseline interna v2.0.0 presentes neste documento — incluindo 116/116 testes, 0 ASan, 130+ fuzz, formato textual L2 e paridade nativa completa — estão formalmente revogadas conforme AX-GOV-001 até a conclusão do ciclo de remediação (Fases 17–25, Gate 19.5) e a reescrita final na Fase 25. Publicação externa (Show HN, Reddit, GitHub/PyPI) permanece estritamente bloqueada até CLOSED_VERIFIED na Fase 25.

## Audit & Provenance Metadata

| Field | Specification |
| --- | --- |
| Artifact ID | AX-LAUNCH-001 |
| Version | v1.0 (Synchronized with AXIOM-0 v2.0.0 GA CLI & AX-DOC-004 Playbook) |
| Date | 12/12/2026 |
| Status | QUARANTINED PRE-RELEASE (Revogado conforme AX-GOV-001 v5.7 até reescrita final na Fase 25) |
| Drive Folder | 00_Governanca_e_Auditoria |
| Principle | Zero hype, reproducible evidence only. All [TBD — Wave 2] placeholders must be populated with real local & third-party LLM outputs generated via Section 4 before publishing. |
| Predecessor Artifacts | AX-GOV-001 (v5.0), AX-PAPER-001 (v1.0), AX-MAN-001-EN (v1.0), AX-DOC-004 (v2.0.0), AX-V2-001A (v2.0.0 GA Monorepo) |
| Changelog (v1.0) | Added AX-GOV-001 audit header, aligned technical metrics in all community drafts with v2.0.0 GA (80,360 B axiom-native 2.0.0, 116/116 tests, 22 MCP tools, L0 v2 AX0\\x02), and updated Section 4 commands to match the exact Makefile, unittest, and evals/run_live_llm_evals.py (--endpoint, --json &gt; ...) CLI interface. |

## 1. Hacker News — Show HN Draft

Title: Show HN: AXIOM-0 – An AI-native programming language with flat LL(1) syntax, typed GBNF, and SMT verification

Hi HN,

I've been building AXIOM-0 (v2.0.0 GA, dual MIT/Apache-2.0), an experimental programming language, formal verification toolchain, and inter-agent protocol designed around an "AI-as-the-Client" premise: instead of making LLMs write human-ergonomic languages (Python, Rust, C++), what does a language look like when engineered directly for constrained decoding, modular formal proof, and deterministic execution?

Repo: [GITHUB_URL] arXiv Preprint (cs.PL): [ARXIV_URL] Documentation (Language, Compiler/Runtime, MCP/GBNF, Playbook): [DOCS_URL] FUBU Manifesto: [MANIFESTO_URL]

Key architectural choices in v2.0.0 GA: - Flat LL(1) SSA syntax with zero deep brace nesting, enabling zero-wildcard, operand-level, type- and taint-aware GBNF constrained decoding (`axiom grammar --scoped`) plus line-by-line UNSAT dead-branch pruning (`axiom step-check`). - Content-addressed Merkle-DAG IR (`L0 v2` pure binary `AX0\x02` with De Bruijn alpha-normalization, `-40.7%` smaller than textual L0 on a 55-capsule DAG) instead of mutable text files. Agents patch single capsules (~60 tokens) via a 22-tool transactional MCP server (`axiom mcp`); body-only edits re-verify 0 callers, and contract breaches roll back in O(1). - Explicit epistemic taint: outputs from neural models (`@infer`) or external C/WASI FFI (`@extern`) carry taint and cannot reach privileged capabilities (`@cap`) without crossing a verified `GATE` barrier. - Per-capsule multi-theory verification (`@multitheory`: `QF_LIA` via Z3/HiGHS, bit-blasted `QF_BV` for `@systems`, IEEE-754 directed-rounding intervals for `@tensor`, exact 128-bit `Decimal<S>` for `@finance`, and structured `@async` pthreads/streams/shadow-log persistence) + CEGIS constant synthesis (`?c_<name>` via `axiom synth`). - Zero-GC linear Arena runtime (`runtime/axiom_rt.h`) targeting C11, WebAssembly 1.0 (`.wasm`/`.wat`/`.wit`), freestanding Linux `x86-64` and `AArch64` ELF64 machine code, and `WGSL`/`CUDA` kernels — plus a standalone `80.4 KB` stripped zero-Python C11 compiler (`axiom-native 2.0.0`, `< 2 ms` cold startup) with bit-for-bit `#h_...` Merkle hash parity.

Independent Multi-LLM Eval (25 multi-domain tasks, E01..E25): [TBD — Wave 2: Paste real multi-seed pass@1, pass@2, BPE prompt+completion token counts, and wall-clock latencies from local llama.cpp (+ Scoped GBNF), Ollama, Claude, and GPT vs. Python 3 and Rust here.]

Honest limitations & boundaries (documented in Chapter 8 of the manuals): 1. Verification proves conformance between `BODY` and `SPEC` (+ `TEST:` vectors) — if `SPEC` is weak or misaligned with intent, the solver proves a flawed requirement. 2. Co-developed iteratively with an LLM (Gemini). Our Wave 1 baseline (116/116 automated tests, 0 `-Werror` warnings, 0 ASan/UBSan/LSan leaks, 25/25 deterministic CI fault captures) proves internal consistency, not universal superiority. 3. `TIER: SMT_PROVED` restricts arithmetic to decidable fragments (e.g., non-linear `w * h` rejects fail-closed and requires decomposition or `TIER: FUZZ_100K` / `RUNTIME_CHECKED`). 4. Zero-wildcard `Scoped GBNF` requires logit-masking access (`llama.cpp` / `vLLM`); closed API models rely on `!AXIOM-DELTA v0.2` (`WITNESS` + backward SSA `FAULT_SLICE`) counterexample repair.

Would appreciate critical feedback — especially from compiler, PL, and formal-methods folks trying to break the verifier or replicate the eval harness on local models. 

## 2. Reddit — r/ProgrammingLanguages Draft

Title: AXIOM-0 (v2.0.0): A flat LL(1), content-addressed (Merkle-DAG) SSA language designed for machine synthesis and modular multi-theory verification

I'd appreciate critical feedback from r/ProgrammingLanguages on the architecture of AXIOM-0 (dual MIT / Apache-2.0) — an experimental language built around an "AI-as-the-Client" hypothesis, where autoregressive models generate/patch flat SSA capsules and humans audit formal specifications, capability envelopes, and epistemic taint gates.

Core PL & compiler design choices: 1. Flat LL(1) SSA Capsules & Total Flow: No nested lexical blocks, nulls, or stack-unwinding exceptions. Every `@node` declares `IN:`, `OUT:`, `CAPS:`, `BUDGET:` (`Latency`, `Mem`, `Calls`, `Steps`, `Tasks`, `Queue`, `Persist`), and `SPEC:` (`PRE:`, `POST:`, `INV:`, `TEST:`). Iteration and self-recursion require explicit `BUDGET: [Steps<=N]` fuel proven via inductive invariants or exact bounded unrolling. 2. Tri-Layer Isomorphic IR & Pure Binary `L0 v2` (`AX0\x02`): Inspired by Unison, capsules desugar `VAL` expressions, sort commutative operands, and alpha-normalize identifiers to De Bruijn indices (`$I0..`, `$R0..`) before computing a `#h_<12hex>` Merkle digest. Both the Python reference compiler (`axiomc`) and the standalone 80 KB C11 compiler (`axiom-native`) produce bit-for-bit identical hashes and `AX0\x02` binaries (`0xE000..0xE063` 16-bit L2 opcodes). 3. Per-Capsule Multi-Theory Isolation (`@multitheory` + `DOMAIN:`): Rather than exposing an undecidable mixed global solver, each capsule dispatches to an isolated theory (`QF_LIA`, bit-blasted `QF_BV`, directed-rounding IEEE-754 intervals, or scaled 128-bit `Decimal<0..6>`) connected by total conversion opcodes (`BV_TO_INT`, `INT_TO_DEC`, `DEC_TO_FLOAT`). 4. Epistemic Taint Lattice: Neural calls (`@infer`) and FFI calls (`@extern`) return `<Origin:Model>` and `<Origin:External>` tainted values. Static analysis blocks direct or transitive flow into `@cap` operations, `SPAWN`, `SEND`, or `PERSIST_*` unless cleared by a `GATE`. 5. Zero-GC FBIP Arena Runtime & 6 Targets: Static SSA last-use analysis enables in-place slice mutation inside a 64-byte-aligned linear bump arena (`axiom_rt.h`), compiling to C11, WebAssembly 1.0, direct Linux `x86-64` and `AArch64` (`EM_AARCH64=183`) ELF64, and `WGSL`/`CUDA` kernels.

Links: [GITHUB_URL] | [ARXIV_URL] | [LANGUAGE_REF_URL]

Known limitations: Specification correctness gap, fail-closed rejection of non-linear integer polynomials under `SMT_PROVED`, 6-register scalar arg ceiling on freestanding ELF64 targets, fixed 16-slot/511B C-to-Python struct return marshaling (`ax_struct_out_t`), and research-prototype stdlib scope. Happy to dive into the IR normalization, solver trade-offs, or GBNF generation! 

## 3. Reddit — r/LocalLLaMA Draft

Title: AXIOM-0: An AI-native language with operand-level typed/taint-aware GBNF, early UNSAT pruning, and a 22-tool MCP graph workspace

For folks running local coding models (`llama.cpp` / `Ollama` / `vLLM`): I just finished the v2.0.0 baseline of AXIOM-0 (MIT/Apache-2.0), an experimental language and MCP toolchain designed specifically around the failure modes of smaller/local open-weight models.

What it does differently for local inference: - Zero-Wildcard Operand-Typed & Taint-Aware GBNF (`axiom grammar --scoped` / MCP `axiom_scoped_gbnf`): Eliminates `[^\n;]+` wildcards. At every SSA line `%k = ...`, the generated `.gbnf` restricts logits to exact operand arities, compatible in-scope register types (e.g., `Str` registers are grammatically excluded from `ADD`), granted `@cap` operations, and epistemic taint rules (`<Origin:Model|External>` registers cannot be sampled inside `CALL` arguments until promoted by `GATE`). - Schema-Derived JSON GBNF for `@infer` (`axiom infer-gbnf`): Automatically compiles algebraic `#Record`, `#Union`, and `#Enum` types into strict `.gbnf` grammars for `llama-server` with token-logprob confidence calibration. - Line-by-Line Early UNSAT & Budget Pruning (`axiom step-check` / `!AXIOM-STEP-PRUNE v0.1`): Evaluates partial SSA prefixes mid-generation to prune contradictory `GUARD` dead branches, mid-body budget breaches, and unguarded `DIV` by zero before wasting tokens. - 22-Tool Transactional MCP Graph Workspace (`axiom mcp`): Local models don't have to burn context re-emitting 500-line files. `axiom_graph_upsert` patches a single capsule (~60 tokens) in RAM, re-verifies only affected dependents in `< 5 ms`, and rolls back atomically on failure. - CEGIS Constant Synthesis (`axiom synth`): Models emit `?c_scale` / `?c_threshold` symbolic holes instead of guessing edge constants; the solver synthesizes exact proved integers.

Local Eval Results (`llama-server` + Scoped GBNF vs. unconstrained Python 3 / Rust across 25 tasks): [TBD — Wave 2: Insert real local model metrics (e.g., Qwen2.5-Coder-7B / 14B, Llama-3.1-8B) from `evals/run_live_llm_evals.py --backend llamacpp` and `--backend ollama` here.]

Repo & reproducible eval harness: [GITHUB_URL] 

## 4. Wave 2 — Independent Local & Multi-Provider Validation Checklist (100% Synchronized with v2.0.0 GA)

Execute this checklist on an independent workstation immediately after unpacking AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip (every command matches Makefile, evals/run_live_llm_evals.py, and AX-DOC-004 verbatim):

### Step 1: Unpack Monorepo & Set Up Isolated Environment

mkdir -p axiom0_v2 && cd axiom0_v2 unzip ../AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip

python3 --version && gcc --version python3 -m venv .venv source .venv/bin/activate python -m pip install --upgrade pip wheel setuptools build twine python -m pip install ".[smt]"

axiom --version

## Expected: axiom 2.0.0

### Step 2: Compile Standalone axiom-native 2.0.0 & Run ASan/UBSan/LSan Gate

# Build stripped production autonomous C11 compiler (&lt; 150 KB ceiling; ~80.4 KB on Linux x86_64) make native-compiler ls -lh ./axiom-native ./axiom-native --version

## Build & execute sanitizer-instrumented binary (0 warnings -Werror, 0 leaks/UB)

gcc -std=c11 -O1 -g -fno-omit-frame-pointer \ -fsanitize=address,undefined -Wall -Wextra -Werror \ native/axiom_native.c -o axiom-native-asan

ASAN_OPTIONS="detect_leaks=1:halt_on_error=1" \ UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1" \ ./axiom-native-asan check examples/numeric_fuel_domains/multi_domain_showcase.ax --json

rm -f axiom-native-asan

### Step 3: Reproduce Full Wave 1 Test Suite (116 Tests), Evals, Showcase & Out-of-Tree Wheel

# 1. Full 116-test automated verification suite + Adversarial Red-Team gate make test make redteam

## 2. Deterministic Wave 1 CI benchmarks (10-task core + 25-task multi-domain + Phase 16 showcase)

make evals make live-evals make showcase

## 3. Out-of-tree PEP-427 Wheel packaging verification

make wheel ls -lh dist/axiom0-2.0.0-py3-none-any.whl

### Step 4: Execute Real Wave 2 Multi-Provider Live LLM Benchmarks (AX-EVAL-002 — Non-Simulated)

Run evals/run_live_llm_evals.py against real local and external inference endpoints using --json &gt; .json: # 4A. Local llama.cpp Server with Native GBNF Constrained Decoding

## (Start server first: ./llama-server -m --host 127.0.0.1 --port 8080 -c 4096 --temp 0.0)

PYTHONDONTWRITEBYTECODE=1 python3 -B evals/run_live_llm_evals.py \ --backend llamacpp \ --endpoint http://127.0.0.1:8080/completion \ --model qwen2.5-coder-7b-instruct-q4_k_m \ --json &gt; wave2_llamacpp_qwen25_7b.json

## 4B. Local Ollama Runner (record exact digest with: ollama show qwen2.5-coder:14b)

PYTHONDONTWRITEBYTECODE=1 python3 -B evals/run_live_llm_evals.py \ --backend ollama \ --endpoint http://127.0.0.1:11434/api/generate \ --model qwen2.5-coder:14b \ --json &gt; wave2_ollama_qwen25_14b.json

## 4C. External OpenAI-Compatible Frontier API Endpoint

export OPENAI_API_KEY="sk-..." PYTHONDONTWRITEBYTECODE=1 python3 -B evals/run_live_llm_evals.py \ --backend openai \ --endpoint https://api.openai.com/v1/chat/completions \ --model gpt-4o-2024-11-20 \ --json &gt; wave2_openai_gpt4o.json

### Step 5: Close the Scientific Loop (AX-DOC-004 Section 3.3 Provenance Rules)

Bring the raw wave2_*.json artifacts back along with exact model digests/quantizations, sampling seeds/temperatures, cumulative BPE token counts, and unsolved failure taxonomies to populate: - Section 5.1 (Table 2) of AX-PAPER-001 prior to arXiv cs.PL submission; - The [TBD — Wave 2] benchmark blocks in Sections 1 and 3 above prior to posting on Hacker News and Reddit.
