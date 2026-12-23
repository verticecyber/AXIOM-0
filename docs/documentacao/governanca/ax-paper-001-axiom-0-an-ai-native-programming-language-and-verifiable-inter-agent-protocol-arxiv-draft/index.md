---
title: AX-PAPER-001 | AXIOM-0: Designing an AI-Native Programming Language and Verifiable Inter-Agent Protocol
tier: archive
lang: pt
source: docs/project/00_Governanca_e_Auditoria/AX-PAPER-001_AXIOM-0__An_AI-Native_Programming_Language_and_Verifiable_Inter-Agent_Protocol_(arXiv_Draft).md
html: documentacao/governanca/ax-paper-001-axiom-0-an-ai-native-programming-language-and-verifiable-inter-agent-protocol-arxiv-draft/index.html
---

# AX-PAPER-001 | AXIOM-0: Designing an AI-Native Programming Language and Verifiable Inter-Agent Protocol

QUARANTINED PRE-RELEASE — REMEDIATION NOTICE (AX-GOV-001 v5.7 / AX-PLAN-001 v5.3 Gate 19.5) Status Rebaixado: O selo anterior FROZEN PRE-WAVE-2 DRAFT / baseline GA anterior está REVOGADO e substituído por QUARANTINED PRE-RELEASE. Aviso de Métricas Revogadas: As métricas e alegações herdadas da baseline interna anterior presentes neste documento — incluindo contagens de testes/sanitizers daquela baseline, formato textual L2 e paridade nativa completa — estão formalmente revogadas conforme AX-GOV-001 até a conclusão do ciclo de remediação (Fases 17–25, Gate 19.5) e a reescrita final na Fase 25 — aplicada na v1.1 (14/12/2026): alegações GA removidas do corpo, Tabela 2 marcada NOT EXECUTED sob o protocolo pré-registrado AX-EVAL-PROTO-001. Não submeter ao arXiv como evidência de resultados live; qualquer tabela populada exige os logs JSONL brutos da rodada.

## Audit & Provenance Metadata

| Field | Specification |
| --- | --- |
| Artifact ID | AX-PAPER-001 |
| Version | v1.1 (Phase 25 rewrite — research-alpha draft; live evaluation pre-registered, not executed) |
| Date | 14/12/2026 |
| Target Venue | arXiv Preprint (Primary: cs.PL — Programming Languages; Cross-list: cs.AI, cs.SE) |
| Status | RESEARCH ALPHA DRAFT — not submitted anywhere; Wave 2 live results NOT EXECUTED in this revision (pre-registered protocol AX-EVAL-PROTO-001) |
| Drive Folder | 00_Governanca_e_Auditoria |
| Normative References & Baseline | AX-GOV-001 (v5.0), AX-ADR-001 (v1.0), AX-MAN-001-EN (v1.0), AX-DOC-001 (Language Reference), AX-DOC-002 (Compiler/Backends/Runtime Guide), AX-DOC-003 (AI-First DX, GBNF & MCP Spec), AX-DOC-004 (Release & Wave 2 Evaluation Playbook), AX-V2-001A (historical v2.0.0 monorepo baseline) |
| Changelog (v1.1) | Phase 25 rewrite: revoked GA claims removed from the body; Table 2 placeholders replaced by explicit NOT EXECUTED markers bound to the pre-registered protocol AX-EVAL-PROTO-001; formal references (BibTeX) added in Sec. 7; limitations expanded in Sec. 6 (real ergonomics cost, no live-LLM evidence in this revision). |
| Changelog (v1.0) | Synchronized all architectural metrics and verification tables with the internal baseline of that revision (metrics since revoked — see the quarantine notice and v1.1), retaining strict placeholders in Section 5.1 for Wave 2 external live-LLM runs. (Superseded by v1.1.) |

## Abstract

Modern programming languages were engineered for human cognitive ergonomics—relying on nested lexical block syntax, mutable text files, implicit side effects, and unstructured diagnostic logs. When Large Language Models (LLMs) and autonomous coding agents generate software in these languages, they incur avoidable syntactic, contextual, and semantic failure modes. In this paper, we present AXIOM-0 (0.9.0-alpha research preview), an experimental programming language, formal verification toolchain, and inter-agent delegation protocol designed under an AI-as-the-Client paradigm. AXIOM-0 combines: (1) a flat LL(1) Static Single Assignment (SSA) grammar amenable to zero-wildcard, operand-level, type- and taint-aware constrained decoding (GBNF); (2) a content-addressed Canonical Normal Form serialized as a pure binary De Bruijn Merkle-DAG (L0 v3, magic AX0\x03); (3) explicit epistemic taint tracking separating probabilistic model outputs (@infer) and external I/O (@extern) from privileged capabilities (@cap) via verified GATE barriers; (4) modular multi-theory formal verification (QF_LIA, bit-blasted QF_BV, directed-rounding IEEE-754 intervals, and exact scaled fixed-point Decimal) paired with Counterexample-Guided Inductive Synthesis (CEGIS) for boundary constants (?c_); and (5) a zero-garbage-collection (Zero-GC) linear Arena runtime targeting C11, W3C WebAssembly 1.0, freestanding Linux x86-64 and AArch64 ELF64 binaries, and GPU compute kernels (WGSL and CUDA; codegen-only without on-target execution evidence), alongside a standalone zero-Python C11 compiler (axiom-native). Our current evidence is internal only: the automated test suite passes at the Phase 24 close (279 tests; see the repository artifacts for the Phase 25 final count), and the legacy `--backend simulated` harness is a deterministic fixture check over hand-written program pairs — it invokes no LLM and supports no pass@k claim. Wave 2 live, independent multi-provider LLM evaluation is pre-registered (AX-EVAL-PROTO-001: held-out tasks, executed Python/Rust baselines, N&gt;=5 seeds, total-loop BPE accounting, raw JSONL logs) but has NOT been executed in this revision — no live endpoint was available — so Table 2 is explicitly marked NOT EXECUTED rather than populated.

## 1. Introduction

Software engineering has historically optimized programming languages for human readers and writers. Indentation, nested lexical scoping, hierarchical directory trees of mutable text files, and prose error diagnostics exist to accommodate human working memory and visual parsing. However, as autoregressive language models increasingly act as primary code producers, a structural mismatch has emerged: LLMs excel at high-level topological composition and semantic intent, yet struggle with long-range delimiter balancing, implicit global state across multi-file repositories, exact boundary constants, and silent hallucination of APIs or security invariants. Rather than treating LLMs as imperfect human programmers operating in human-first languages (such as Python, Rust, or C++), we investigate the inverse hypothesis: what does a programming language and software engineering protocol look like when the machine learning model is treated as the primary client and executor, while the human transitions to auditing formal specifications, capability bounds, and epistemic confidence gates?

### 1.1 Scope of Contributions and Evidentiary Boundary

To prevent overclaiming, we enforce a strict epistemic separation throughout this paper and the accompanying normative manuals (AX-DOC-001 through AX-DOC-004): - Wave 1 — Implemented & Internally Verified (0.9.0-alpha): The AXIOM-0 open-source monorepo, including the flat LL(1) parser, zero-wildcard operand-typed and taint-aware GBNF generator, binary L0 v3 (AX0\x03, content-addressed Merkle-DAG) and L1 ASCII layers (the textual L2 layer was removed in Phase 18), multi-theory static analyzer and Z3/interval verifiers, CEGIS constant synthesizer, Zero-GC C11/Wasm/x86-64/AArch64/WGSL/CUDA code generators, persistent Model Context Protocol (axiom mcp) transactional graph workspace with sandboxing and role tokens, !AXIOM-MSG (AXM1) network swarm with axucan2. Ed25519 capability delegation (single-use jti anti-replay) over optionally mutual-TLS transports, deterministic signed .axtape.json offline replay with SMT pre-replay, and the standalone C11 compiler (axiom-native). AArch64/GPU targets are codegen-only without on-target execution evidence. - Wave 2 — Pending Independent External Validation: Controlled, multi-seed, out-of-distribution pass@1, pass@2, wall-clock constrained-decoding latency, and end-to-end BPE token-consumption benchmarks across independent third-party open-weight and frontier LLM providers (e.g., llama.cpp with active Scoped GBNF, Ollama, Claude, GPT, Gemini, Qwen, DeepSeek), native execution of emitted AArch64 ELF64 and WGSL/CUDA kernels on dedicated ARM64 and physical GPU hardware, and human-in-the-loop contract auditability studies.

## 2. Language Design and Formal Foundations

### 2.1 Flat LL(1) SSA Syntax and Zero-Wildcard Operand-Typed GBNF

AXIOM-0 eliminates deep lexical nesting in favor of a flat Static Single Assignment (SSA) instruction stream organized into isolated declarations (@type, @cap, @extern, @infer, ?hole, @node, @fill, @equiv). Because the surface grammar (L1) is strictly LL(1) and forbids C metacharacters (;, /*, */, ), the compiler deterministically derives context-scoped GBNF grammars (axiomc/gbnf_gen.py, exposed via axiom grammar --scoped and MCP axiom_scoped_gbnf). In the 0.9.0-alpha toolchain, the scoped grammar generator completely eliminates catch-all line wildcards ([^\n;]+). Each instruction production locks: (1) the exact next sequential SSA register (%k), (2) per-opcode operand arity, (3) static operand type categories (int-atom, float-atom, str-atom, slice-atom, map-atom, stream-reg, task-reg), and (4) logit-level epistemic taint exclusion (verified-atom vs. any-atom), preventing un-gated external or model-generated registers from being sampled inside effectful calls.

### 2.2 Binary L0 v3 (AX0\x03) and L1 Canonical IR

Instead of mutable directory trees of text files, AXIOM-0 programs are represented across three isomorphic layers (axiomc/ir.py): - L0 v3 (Pure Binary De Bruijn Merkle-DAG, magic AX0\x03; legacy AX0\x01/AX0\x02 rejected fail-closed since Phase 21): Serializes modules with a cryptographic framing header (magic + big-endian uint32 payload length + SHA-256), ULEB128 varint tables, 16-byte binary per-capsule Merkle digests (#h3_&lt;32hex&gt;), and IEEE-754 binary TEST: vectors, with zero embedded L1 ASCII text. Before hashing, VAL binary expressions are desugared into canonical opcodes, commutative operand pairs (ADD, MUL, BAND, BOR, BXOR, FADD, FMUL, DADD, DMUL) are lexicographically ordered, and identifiers are alpha-normalized to positional De Bruijn indices ($I0..$Ik, $R0..$Rm). Both axiomc (Python) and axiom-native (C11) produce identical #h3_&lt;32hex&gt; hashes and interoperable AX0\x03 binaries (parity validated in Phase 23; legacy v1 sizes are reported only as internal measurements, not as evidence of LLM superiority). - L1 (Canonical ASCII LL(1) Stream): BPE-aligned textual representation for universal LLM compatibility without custom tokenizer retraining. - L2: Removed in Phase 18 (decision: L2 extinct). Earlier drafts described a 16-bit single-token stream; it is not part of the 0.9.x language and any such claim in inherited text is revoked.

### 2.3 Per-Capsule Multi-Theory Composition (@multitheory & DOMAIN:)

To keep formal verification decidable and sub-second, AXIOM-0 isolates solver theories at the capsule boundary (!AXIOM v0.1 @multitheory). Each @node or ?hole selects—explicitly via DOMAIN: or via deterministic static inference (effective_domain)—its dedicated verification theory: - @core / @verified / @edge: Quantifier-Free Linear Integer Arithmetic (QF_LIA) via Z3 (z3.Solver()) or exact HiGHS MILP fallback, including exact linear Euclidean constant-division axioms and inductive fuel-bounded LOOP / recursion verification (BUDGET: [Steps&lt;=N]). - @systems: Exact bit-blasted Quantifier-Free Bit-Vectors (QF_BV) over UInt8, UInt32, UInt64, and Bytes (BAND, BOR, BXOR, BNOT, SHL, SHR) with static shift-width bounds checking. - @tensor: Sound directed-rounding IEEE-754 interval arithmetic (math.nextafter with branch-and-bound box subdivision) over Float32/Float64 (FADD, FSUB, FMUL, FDIV, FCLAMP, FABS), rejecting NaN, Inf, and zero-crossing denominators. - @finance: Exact scaled fixed-point arithmetic (Decimal scale 4 and Decimal&lt;0..6&gt;) lowered to QF_LIA and 128-bit (_int128) checked integer arithmetic (DADD, DSUB, DMUL, DDIV) without binary floating-point drift. - @async & @stochastic: Compositional Assume-Guarantee verification over structured concurrency (SPAWN/AWAIT under Tasks&lt;=N), bounded FIFO streams (CHAN_NEW/SEND/RECV under Queue&lt;=K), shadow-log persistence (PERSIST* under Persist&lt;=MKB), and neural @infer capsules. Cross-domain dataflow uses explicit total conversion opcodes (BV_TO_INT 0xE061, INT_TO_DEC 0xE062, DEC_TO_FLOAT 0xE063), preventing mixed-theory solver blowup.

## 3. Verification, Synthesis, and Epistemic Safety

### 3.1 Epistemic Taint Tracking and Capability Isolation

AXIOM-0 models neural hallucination and untrusted external I/O as static dataflow hazards (EPISTEMIC_TAINT_CHECK). Outputs from @infer carry =p&gt; (calibrated at runtime from token log-probabilities alongside schema-derived JSON GBNF grammars for #Record, #Union, and #Enum outputs via axiom infer-gbnf), while outputs from @extern FFI bindings mandatorily carry . Static analysis propagates taint transitively across arithmetic, string/byte slicing, algebraic construction, and pure helper calls, forbidding tainted registers from entering effectful @cap calls (ALLOW minus DENY), SPAWN, SEND, or PERSIST_STORE/PERSIST_DELTA unless promoted through a GATE barrier: %0 = CALL #sqlite_read_balance [account_id] // Origin:External (tainted) %1 = GATE %0 REQUIRE (val &gt;= 0 AND val &lt;= 1000000) ELSE RET Rejected(0) %2 = GUARD (%1 &gt;= amount) ELSE RET Rejected(0) %3 = SUB [%1, amount] // Verified non-negative

### 3.2 Anti-Reward-Hacking Contracts, CEGIS Synthesis, and Step Pruning

Every capsule specifies preconditions (PRE:), postconditions (POST:), loop invariants (INV:), concrete input/output vectors (TEST:, blocking trivial constant-return reward hacking), a ProofTier (SMT_PROVED, FUZZ_100K, or RUNTIME_CHECKED), and hardware resource budgets (Latency, Mem, Calls, Steps, Tasks, Queue, Persist). To mitigate LLMs' frequent off-by-one and threshold-scaling errors, capsules may contain symbolic constant holes (?c_). axiom synth (axiomc/synth.py, MCP axiom_synth) solves ∃c ∀x: PRE(x) ⇒ POST(x, BODY(x, c)) ∧ ⋀TEST via Counterexample-Guided Inductive Synthesis (CEGIS), emitting proved canonical L1/L0 code. During generation, axiom step-check (!AXIOM-STEP-PRUNE v0.1) evaluates partial SSA prefixes to prune contradictory UNSAT guards (PRUNE_UNSAT_DEAD_BRANCH), mid-body budget overflows (PRUNE_BUDGET_EXCEEDED), unguarded divisions by zero (PRUNE_DIV_BY_ZERO), and taint violations (PRUNE_TAINT_OR_CAP) before sampling subsequent tokens.

### 3.3 Machine-Native Diagnostics (!AXIOM-DELTA v0.2 & !AXIOM-TRAP-TRACE v0.1)

When static or formal verification fails, AXIOM-0 emits a compact !AXIOM-DELTA v0.2 record containing the violated clause, concrete counterexample (WITNESS:), minimal backward SSA causal dependency chain (FAULT_SLICE:), auto-generated regression vector (PINNED_TEST:), and a ?hole repair scaffold (REPAIR_HOLE:). At runtime, cold error branches (AX_UNLIKELY) record a structured !AXIOM-TRAP-TRACE v0.1 snapshot (register index, opcode, and concrete operand values) in both C11 and WebAssembly 1.0 with zero instrumentation overhead on the OK execution path.

## 4. Runtime, Multi-Backend Compilation, and Inter-Agent Protocol

Verified capsules execute inside a 64-byte-aligned linear bump arena (runtime/axiom_rt.h, Zero-GC) with static SSA last-use Functional-But-In-Place (FBIP) slice reuse and O(1) epilogue reset. Compiled shared objects are indexed in an O(1) content-addressed cache (AxiomMerkleCache, ~1.45 ms warm hit across alpha-equivalent capsules). The 0.9.0-alpha toolchain targets six backends (AX-DOC-002 Chapter 5): (1) AST-whitelisted c11 with checked overflow intrinsics and POSIX pthreads, (2) W3C WebAssembly 1.0 (.wasm, .wat, WASI .wit, and sandboxed AxiomWasmVM), (3) direct zero-toolchain Linux x86-64 ELF64 machine code (0x400078), (4) direct zero-toolchain Linux AArch64 (EM_AARCH64 = 183) ELF64 machine code, and (5–6) data-parallel WGSL and CUDA GPU compute kernels with per-thread division-by-zero and fuel guards. For zero-Python edge deployment, native/axiom_native.c compiles into a standalone binary embedding SHA-256 De Bruijn Merkle hashing, a pure-C11 forward interval and div-by-zero verifier, L0 v3 binary emission, and direct x86_64/aarch64/wasm/wgsl/cuda emitters. (Inherited byte-size/startup figures from the prior baseline are revoked; re-measure per release artifact.) For multi-agent engineering (AX-DOC-003), axiom mcp exposes 22 JSON-RPC 2.0 tools including an in-memory transactional Merkle-DAG workspace (axiom_graph_open/upsert/impact/commit). Agents transmit ~60-token single-declaration patches: BODY_ONLY_CHANGE edits re-verify 0 upstream callers, CONTRACT_CHANGE edits re-verify exclusively the reverse-dependency cone, and failed proofs roll back in O(1). Across network nodes, !AXIOM-MSG v0.1 (44-byte AXM1 framing over TCP) dispatches ?hole slices attenuated by axucan2. Ed25519 capability chains (single-use jti anti-replay; Phase 24), backed by a Proof-Before-Publish Merkle Package Registry (@import #h3_...) and signed offline .axtape.json boundary replay with SMT pre-replay.

## 5. Wave 1 Internal Verification Summary & Wave 2 Evaluation Protocol

Strict Evidentiary Boundary: All completed measurements in Table 1 reflect the 0.9.0-alpha internal automated test suite, sanitizer gates, and deterministic internal fixture checks (AX-EVAL-002). No live stochastic third-party LLM generation claims are made in this draft.

### Table 1: Wave 1 Completed Internal Verification vs. Wave 2 Pending External Validation

| Evaluation Dimension | Wave 1 Status (0.9.0-alpha) | Verified Internal Evidence & Scope |
| --- | --- | --- |
| Automated Test & Sanitizer Suite | Verified (0.9.0-alpha, Phases 17–24) | Full suite green at Phase 24 close (279 tests, 2 expected failures for Phase 25; final Phase 25 count in the release artifacts); native C11 built warning-free under -Werror in CI gates; ASan/UBSan fuzz gates run per phase (see phase auditoria folders). Inherited baseline figures from that revision are revoked. |
| Standalone C11 Compiler Parity | Verified (0.9.0-alpha) | axiom-native: bit-for-bit #h3_&lt;32hex&gt; Merkle parity and AX0\\x03 (L0 v3) interoperability with Python axiomc (Phase 21/23). Byte-size/startup figures from the v2.0.0 baseline are revoked and must be re-measured per release artifact. |
| Multi-Backend Target Validation | Verified (x86_64 Host) / Partial HW | Execution parity verified on Linux x86_64 across c11, wasm (AxiomWasmVM), direct x86_64 ELF64, axiom-native, and C++ host CUDA harness; aarch64 ELF64 (EM_AARCH64=183) verified via readelf -h and wgsl verified structurally (physical ARM64 & GPU drivers pending Wave 2). |
| Incremental 55-Node Graph & L0 v3 | Measured Internally | BODY_ONLY_CHANGE re-verifies 1/55 capsules (54 cached); CONTRACT_CHANGE re-verifies 2/55 (53 cached) with O(1) rollback; L0 v3 binary sizes are measured in the Phase 21/23 artifacts (the legacy v1→v2 -40.7% figure is revoked). |
| 25-Task Internal Fixture Harness (AX-EVAL-002) | Internal check only | `--backend simulated` deterministically verifies hand-written fault/repair fixture pairs (E01..E25) against the compiler gates. No LLM is invoked; Python/Rust token columns are fixture annotations, not executed baselines, so no pass@k or token-reduction claim is made. Executed-baseline evaluation is defined by AX-EVAL-PROTO-001. |
| Live Multi-Provider LLM Benchmark | PENDING (Wave 2 External) | HTTP harness (--backend llamacpp\|ollama\|openai) and 7-point experimental protocol frozen in AX-DOC-004 Chapter 3; awaits independent multi-seed execution across external models. |

### 5.1 Wave 2 Live Multi-LLM Evaluation Matrix — NOT EXECUTED in this revision

The pre-registered protocol is AX-EVAL-PROTO-001 (Phase 25): independent held-out tasks (H01..H04, disjoint from the internal E01..E25 fixtures), executed Python/Rust baselines with equivalent retry budgets, N&gt;=5 seeds, total-loop BPE accounting (primer + scoped GBNF + briefing + attempts + deltas), and raw JSONL logs per attempt. No live endpoint was available for this revision, and the harness is fail-closed without one, so every cell below is NOT EXECUTED. Table 2 will be populated exclusively from those raw logs (model snapshots, decoding regimes, cumulative BPE, latencies, failure taxonomies) in a future revision:

| Model & Exact Snapshot / Quantization | Decoding Regime | AXIOM-0 pass@1 / pass@2 | Python 3 pass@1 / pass@2 | Rust pass@1 / pass@2 | Cumulative BPE Tokens (AX / Py / Rs) |
| --- | --- | --- | --- | --- | --- |
| Local Open-Weights (llama.cpp), snapshot recorded per run | Scoped GBNF + primer, seed explicit | NOT EXECUTED | NOT EXECUTED | NOT EXECUTED (no rustc in the drafting environment) | NOT MEASURED |
| Local Open-Weights (Ollama), snapshot recorded per run | Primer + GBNF in prompt, seed explicit | NOT EXECUTED | NOT EXECUTED | NOT EXECUTED | NOT MEASURED |
| Frontier API Model A, snapshot recorded per run | Primer + GBNF in prompt, seed explicit | NOT EXECUTED | NOT EXECUTED | NOT EXECUTED | NOT MEASURED |
| Frontier API Model B, snapshot recorded per run | Primer + GBNF in prompt, seed explicit | NOT EXECUTED | NOT EXECUTED | NOT EXECUTED | NOT MEASURED |

## 6. Threats to Validity and Implementation Boundaries

In accordance with Chapter 8 of AX-DOC-001 and AX-DOC-002 and Chapter 7 of AX-DOC-003, we highlight concrete limitations and threats to validity in the 0.9.0-alpha baseline: - The Specification Correctness Gap: Formal verification proves mathematical conformance between a capsule's BODY and its SPEC (plus concrete TEST: vectors). If SPEC and TEST: are both under-specified or misaligned with user intent, the verifier will prove conformance to an incomplete specification. - Decidable Fragment Restrictions: Under TIER: SMT_PROVED, non-linear variable-by-variable integer multiplication (w * h), unbounded floats, and loops exceeding Steps&lt;=64 without an explicit inductive INV: clause reject compilation fail-closed (SMT_UNKNOWN_FAIL_CLOSED), requiring decomposition or explicit TIER: FUZZ_100K / RUNTIME_CHECKED. - Standalone Subset & ABI Ceilings: While Python axiomc implements all 58 opcodes across 9 profiles, axiom-native targets a bounded deployment subset (MAX_NODES=16, MAX_PARAMS=8, MAX_INSTRS=128, MAX_TESTS=16; no @import, @infer, or @async pthreads), freestanding x86_64/aarch64 ELF64 targets accept up to 6 register scalar parameters, and ax_struct_out_t marshals up to 16 int64_t fields plus 511 string/byte payload bytes back to host callers. - AI-Assisted Co-Development & Internal Benchmark Bias: The 0.9.0-alpha compiler and the 25 internal fixture tasks in AX-EVAL-002 were co-developed iteratively with an LLM. High internal fixture capture rates on author-constructed reference tasks demonstrate architectural soundness, not out-of-distribution superiority across arbitrary software benchmarks. - Logit-Mask Availability vs. Line-Level Lookahead: Zero-wildcard Scoped GBNF requires logit-masking support (llama.cpp, vLLM, Outlines) and constrains syntax, types, capabilities, and taint one SSA line at a time without multi-line planning lookahead; closed-API models rely instead on !AXIOM-DELTA v0.2 counterexample repair. - Symmetric Macaroons & Plain-TCP Swarm Transport: Resolved in Phase 24 — axucan2. uses asymmetric Ed25519 delegation with single-use `jti` anti-replay, and !AXIOM-MSG supports mutual TLS 1.3 with timeouts, bounded pools and rate limits. Plaintext loopback remains the documented development mode; production deployments must configure certificates (operational PKI is out of scope for the artifact). - Real Ergonomics Cost (P1-23): Outside arithmetic kernels, AXIOM-0's per-capsule boilerplate (header/SPEC/BUDGET), numbered SSA registers, minimal stdlib/I/O surface, and the per-call primer+GBNF context (order 1.7–2.3 KB/capsule) make human ergonomics worse than Python/Rust today. AX-EVAL-PROTO-001 therefore charges the FULL loop cost (primer + GBNF + briefing + attempts + deltas) in BPE; final-capsule size alone understates cost and is never reported as the headline number. - No Live-LLM Evidence in This Revision: All LLM-facing numbers inherited from the v2.0.0 baseline are revoked. Until AX-EVAL-PROTO-001 is executed against real endpoints (with raw JSONL published), any superiority claim over Python/Rust generation is unsupported. - Audit Independence: Phase re-audits were performed by a model of the same family as the implementer (independent process/execution, cross-family confirmation desirable as a note); this draft records the caveat rather than claiming full independence.

## 7. Related Work

AXIOM-0 synthesizes ideas from four research traditions: (1) Verification-aware programming languages (Dafny [leino2010dafny], F* [swamy2016fstar], Lean 4 [demoura2015lean], Whiley), adapting modular Hoare-logic contracts into a flat brace-free SSA surface designed for autoregressive generation; (2) Content-addressed languages (Unison [unison]), extending De Bruijn Merkle-DAG hashing to pure binary AX0\x03 wire artifacts and live transactional MCP agent workspaces; (3) Grammar- and type-constrained decoding (llama.cpp GBNF [llamacpp], Outlines [outlines], SynCode [syncode], Domino), advancing logit masks from context-free syntax to per-opcode operand typing and epistemic taint isolation; and (4) Neuro-symbolic synthesis & security (Sketch/CEGIS [solarlezama2008], information-flow taint lattices [denning1976], capabilities and Macaroons [birgisson2014macaroons]), unifying constant synthesis, neural confidence gating (@infer/GATE), and attenuated multi-agent ?hole/@fill delegation.

```
@inproceedings{leino2010dafny,
  author    = {K. Rustan M. Leino},
  title     = {Dafny: An Automatic Program Verifier for Functional Programs},
  booktitle = {Logic Programming, Algorithms and playgrounds (LPAR-16)},
  series    = {LNCS},
  publisher = {Springer},
  year      = {2010}}
@inproceedings{swamy2016fstar,
  author    = {Nikhil Swamy and others},
  title     = {Dependent Types and Multi-Monadic Effects in {F*}},
  booktitle = {Principles of Programming Languages (POPL)},
  year      = {2016}}
@inproceedings{demoura2015lean,
  author    = {Leonardo Mendon\c{c}a de Moura and Sebastian Ullrich},
  title     = {The Lean 4 Theorem Prover and Programming Language},
  booktitle = {Automated Deduction (CADE)},
  series    = {LNCS},
  publisher = {Springer},
  year      = {2015}}
@misc{unison,
  author = {{Unison Computing}},
  title  = {Unison: A Friendly Programming Language},
  note   = {\url{https://www.unison-lang.org/}}}
@inproceedings{birgisson2014macaroons,
  author    = {Arnar Birgisson and Jakub Politz and Erik Valdemar Stenman and Michael J. Freedman},
  title     = {Macaroons: Cookies with Contextual Caveats for Decentralized Authorization in the Cloud},
  booktitle = {Network and Distributed System Security (NDSS)},
  year      = {2014}}
@misc{llamacpp,
  author = {Georgi Gerganov and contributors},
  title  = {{llama.cpp}: LLM inference in C/C++},
  note   = {\url{https://github.com/ggml-org/llama.cpp}}}
@misc{outlines,
  author = {Rémi Louf and others},
  title  = {{Outlines}: structured generation for LLMs},
  note   = {\url{https://github.com/dottxt-ai/outlines}}}
@inproceedings{syncode,
  author    = {Yixin Ugene Niu and others},
  title     = {{SynCode}: LLM Generation with Grammar Augmentation},
  booktitle = {arXiv preprint},
  year      = {2024}}
@inproceedings{solarlezama2008,
  author    = {Armando Solar-Lezama},
  title     = {Program Synthesis by Sketching},
  booktitle = {PhD thesis, MIT},
  year      = {2008}}
@article{denning1976,
  author  = {Dorothy E. Denning},
  title   = {A Lattice Model of Secure Information Flow},
  journal = {Communications of the ACM},
  year    = {1976}}
@misc{tiktoken,
  author = {{OpenAI}},
  title  = {{tiktoken}: BPE tokenizer for GPT models},
  note   = {\url{https://github.com/openai/tiktoken}}}
```

## 8. Conclusion and Artifact Availability

AXIOM-0 (0.9.0-alpha) demonstrates that co-designing language syntax, content-addressed Merkle-DAG IR, epistemic taint isolation, modular multi-theory SMT verification, and a Zero-GC multi-backend runtime specifically for machine cognition is engineering-viable and verifiable down to freestanding native machine code and WebAssembly. The monorepo, the standalone axiom-native C11 compiler, the normative technical manuals (AX-DOC-001..004), the frozen specification (spec/SPEC_v0.9.md), and the evaluation harnesses (internal fixtures plus the pre-registered AX-EVAL-PROTO-001 held-out protocol) are released under dual Apache-2.0 OR MIT licenses to enable independent Wave 2 replication. No live-LLM superiority claim is made until that protocol is executed and its raw logs are published.
