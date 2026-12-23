---
title: AX-DOC-003: AXIOM-0 AI-First DX, GBNF & Inter-Agent MCP Protocol Specification (v2.0.0 GA)
tier: archive
lang: pt
source: docs/project/02_Especificacoes_Tecnicas/AX-DOC-003_v2.0.0_AI_First_DX_GBNF_and_InterAgent_MCP_Protocol_Spec.md
html: documentacao/referencia-ax/ax-doc-003-v2-0-0-ai-first-dx-gbnf-and-interagent-mcp-protocol-spec/index.html
---

Quarentena v2.0.0 — claims históricas não vigentes

Este documento pertence à baseline `v2.0.0` rebaixada pela auditoria adversarial externa e pela Fase 17 (`AX-TRUTH`). Números e claims aqui (ex.: "GA", contagens de testes) são registro histórico, não o estado atual. Estado vigente: página de Status e `REMEDIATION_STATUS_v0.9.0-alpha.md`.

QUARANTINED PRE-RELEASE — REMEDIATION NOTICE (AX-GOV-001 v5.7 / AX-PLAN-001 v5.3 Gate 19.5) Status Rebaixado: O selo anterior FROZEN (BASELINE v2.0.0 GA) está REVOGADO e substituído por QUARANTINED PRE-RELEASE. Aviso de Métricas Revogadas: As métricas e alegações herdadas da baseline interna v2.0.0 presentes neste documento — incluindo 116/116 testes, 0 ASan, 130+ fuzz, formato textual L2 e paridade nativa completa — estão formalmente revogadas conforme AX-GOV-001 até a conclusão do ciclo de remediação (Fases 17–25, Gate 19.5) e a reescrita final na Fase 25. Não utilizar este documento como referência de produção ou evidência de GA.

# AX-DOC-003: AXIOM-0 AI-First DX, GBNF & Inter-Agent MCP Protocol Specification (v2.0.0 GA)

## Audit & Provenance Metadata

| Field | Specification |
| --- | --- |
| Artifact ID | AX-DOC-003 |
| Version | v2.0.0 (Official AI-First DX, GBNF & Inter-Agent Protocol Spec — Phase D3) |
| Date | 12/12/2026 |
| Status | QUARANTINED PRE-RELEASE (Revogado conforme AX-GOV-001 até reescrita final na Fase 25) |
| Repository Target Path | docs/protocols/ai-dx-gbnf-mcp-swarm.md |
| Predecessor Artifacts & Source Baseline | AX-GOV-001 (v4.8), AX-PLAN-002 (v1.0), AX-DOC-001 (v2.0.0), AX-DOC-002 (v2.0.0), AX-V2-001A (v2.0.0 GA Monorepo), AX-V2-001B (120-File Plaintext Snapshot) |
| Audited Compiler Source Modules | axiomc/mcp_server.py, axiomc/graph_workspace.py, axiomc/gbnf_gen.py, axiomc/step_checker.py, axiomc/infer_bridge.py, axiomc/query_index.py, axiomc/swarm.py, axiomc/net_swarm.py, axiomc/ucan.py, axiomc/registry.py, axiomc/replay.py, axiomc/lsp_server.py, axiomc/lens.py, spec/AXIOM_PRIMER.txt, AGENTS.md, llms.txt |
| Validation Evidence | 116/116 automated tests passing in 142.46s (0 warnings -Werror, 0 ASan/UBSan/LSan leaks); MCP warm check &lt; 0.1 ms in-RAM memoization and &lt; 5 ms incremental 55-node graph upsert; 25/25 deterministic multi-domain harness tasks (AX-EVAL-002) |
| Changelog (v2.0.0) | Initial publication of the complete AI-First DX, zero-wildcard operand-typed GBNF, incremental !AXIOM-STEP-PRUNE v0.1, 22-tool axiom mcp JSON-RPC 2.0 protocol, live transactional Merkle-DAG workspace, !AXIOM-MSG v0.1 (AXM1), axucan1. HMAC-SHA256 Macaroon delegation, Merkle Registry, .axtape.json replay, LSP, and AXIOM Lens specifications. |

## Chapter 1: AI-Native Developer Experience (DX) Architecture

Conventional developer tooling (IDEs, whole-file text diffs, unstructured compiler stderr logs, and mutable package managers) assumes a human typist reading and rewriting prose source files. When autonomous coding agents use these anthropocentric workflows, they incur quadratic context-window bloat from re-emitting unchanged functions, waste sampling compute on syntactically or type-invalid tokens, and suffer silent regressions across loosely coupled files.

AXIOM-0 v2.0.0 GA replaces file-centric text loops with a stateful, cryptographically indexed AI-First Developer Experience (DX) built on four architectural pillars:

- Zero-Shot Cognitive Bootloading (!AXIOM-PRIMER v0.1): A self-contained 896-character (289 BPE sub-token) system prompt (axiom primer / axiom://primer) sufficient to teach an un-finetuned LLM/SLM the complete flat LL(1) core grammar, total control flow, epistemic GATE rule, and ?hole/@fill contract discipline.

- Low-Token Semantic Merkle Discovery (axiom query): Workspace indexing by alpha-equivalent De Bruijn Merkle hash (#h_&lt;12hex&gt;) emitting deduplicated ~20-token capsule cards instead of loading raw source files into context.

- Stateful Graph Interaction (axiom mcp + AxiomGraphWorkspace): Persistent in-memory Merkle-DAG workspaces accepting ~60-token surgical single-declaration patches (axiom_graph_upsert), re-verifying exclusively the affected reverse-dependency cone, and rolling back in O(1) on any contract violation.

- Generation-Time Verification (Scoped GBNF + !AXIOM-STEP-PRUNE): Shifting type checking, capability enforcement, epistemic taint isolation, budget accounting, and SMT dead-branch detection from post-generation batch errors into token-level logit masks and line-by-line solver pruning.

## 1.1. Cognitive Bootloading (!AXIOM-PRIMER, AGENTS.md, llms.txt)

Agents entering an AXIOM-0 repository discover three standardized entrypoints:

- spec/AXIOM_PRIMER.txt (exposed via CLI axiom primer and MCP resource axiom://primer): Fits in &lt; 300 BPE tokens and defines the module header (!AXIOM v0.1 ), top-level declarations (@type, @cap, @node, @infer, ?hole, @fill), flat SSA capsule layout, and the four non-negotiable invariants (total flow via GUARD/MATCH, mandatory GATE before CALL on , top-down ?hole decomposition, and zero hidden side effects outside CAPS). AGENTS.md: Directs autonomous coding agents (Claude Code, Gemini CLI, OpenAI Codex, Cursor, custom MCP clients) to connect to axiom mcp, mutate graphs via axiom_graph_upsert, constrain local decoders via axiom_scoped_gbnf + axiom_step_check, synthesize constants via axiom_synth, and deploy via axiom-native. llms.txt: Provides a machine-parsable sitemap of the specification, runtime header, grammar, and verification entrypoints. ## 1.2. Low-Token Semantic Capsule Discovery (axiomc/query_index.py) index_workspace(root_dir) recursively scans .ax files (excluding .git, pycache, build, dist, .axiom_cache), computes each @node and ?hole's canonical #h_&lt;12hex&gt; Merkle digest, and deduplicates alpha-equivalent implementations across the entire repository—recording alternate names in aliases and file locations in source_files. CapsuleIndexEntry.format_compact_card() renders each unique capsule in a single ~20-token line: #h_5d3c3d63d4cc | @node #settle_tx | IN:[Int64,Int64,Int64] -&gt; Union[...] | CAPS:[#Ledger] | TIER:SMT_PROVED | PRE:amount &gt; 0... POST:(OUT is Approved...  query_capsules supports conjunctive filtering across six orthogonal axes: in_filter (--in "Int64,Int64"): Exact positional arity and case-insensitive substring match per non-capability input parameter type.

- out_filter (--out "Decimal"): Case-insensitive substring match on OUT: type.

- caps_filter (--caps "#Ledger" or --caps "none" / "pure" / "[]"): Filters strictly pure capsules (CAPS: []) or capsules holding all specified capabilities.

- tier_filter (--tier "SMT_PROVED"): Exact match on ProofTier.

- spec_filter (--spec "OUT&gt;=0"): Whitespace-insensitive algebraic substring match across PRE: and POST: clauses.

- hash_filter (--hash "#h_5d3c"): Prefix match on canonical Merkle ID.

## 1.3. Wave 1 Internal Validation vs. Wave 2 External Validation Boundary

In strict adherence to scientific precision, all DX, constrained-decoding, and distributed protocol claims in this specification separate Wave 1 validated internal mechanisms from Wave 2 pending external benchmarks:

| Protocol / Subsystem | Wave 1: Validated Internal Baseline (v2.0.0 GA) | Wave 2: Pending Independent External Validation |
| --- | --- | --- |
| Persistent axiom mcp (22 Tools) | All 22 tools and 2 resources verified over both newline-delimited JSON-RPC and Content-Length: stdio framing; SHA-256 memoized warm axiom_check measured at &lt; 0.1 ms (0.057 ms) with zero cross-request state leakage. | Long-running multi-hour soak testing under concurrent multi-IDE / multi-agent MCP client multiplexing (Claude Desktop, Cursor, Gemini CLI, Zed). |
| Live Graph Workspace (axiom_graph_*) | Verified on 55-capsule dependency graphs (E25 in AX-EVAL-002): BODY_ONLY_CHANGE re-verifies 1/55 capsules (54 skipped from proof cache); contract-breaking upserts roll back atomically in O(1). | Empirical token-billing and latency measurements on 500+ capsule enterprise graphs driven by live frontier LLMs over multi-turn refactoring sessions. |
| Zero-Wildcard Typed GBNF & Step Pruning | Grammatically eliminates [^\\n;]+ wildcards; verified in E23 and E24 (AX-EVAL-002) to block type errors, un-gated taint leaks into CALL/SEND/PERSIST_*, mid-body budget breaches, and contradictory UNSAT GUARD branches. | End-to-end tokens/second (tok/s) logit-masking overhead profiling inside live llama.cpp, vLLM, SGLang, and Outlines token samplers across 3B–70B open-weight models. |
| Distributed !AXIOM-MSG & axucan1. Macaroons | Verified over real multi-threaded loopback TCP sockets (44-byte AXM1 SHA-256 framing), blocking tampered HMAC-SHA256 tokens, stripped attenuations, audience spoofing, expired TTLs, and capability escalations across 5 verification gates. | Deployment over untrusted WAN networks requiring mTLS / QUIC transport encryption and asymmetric public-key (Ed25519 did:key) UCAN signatures when root keys cannot be shared between verifier and issuer. |

## Chapter 2: Persistent Model Context Protocol (axiom mcp) — Complete 22-Tool Specification

AxiomMCPServer (axiomc/mcp_server.py) implements a persistent, hot-cached Model Context Protocol (MCP) server conforming to JSON-RPC 2.0 and protocolVersion: "2024-11-05".

## 2.1. JSON-RPC 2.0 Lifecycle & Adaptive Dual Stdio Framing

Different MCP hosts use one of two framing conventions over stdin/stdout. AxiomMCPServer.serve_stdio() detects and mirrors the client's framing per message on the same binary stream: - Standard MCP Newline-Delimited JSON-RPC: A single UTF-8 JSON object terminated by \n ({...}\n). The server responds with {...}\n and flushes immediately. - LSP-Style Content-Length: Header Framing: Content-Length: \r\n\r\n. The server consumes headers up to the blank line, reads payload bytes, and frames its response with Content-Length: \r\n\r\n.

### Handshake & Error Envelope Rules

- initialize -&gt; Returns {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}, "resources": {}}, "serverInfo": {"name": "axiom-mcp", "version": "2.0.0"}}.

- notifications/initialized -&gt; Notification (no id); acknowledged silently (None response).

- tools/list -&gt; Returns {"tools": MCP_TOOLS_SPEC} (22 tool definitions with JSON Schema inputSchema).

- tools/call -&gt; Dispatches params.name with params.arguments. Every tool call returns both MCP text content (content: [{"type": "text", "text": " "}]) and structured payload (structuredContent: ), setting isError: true whenever str(payload.get("status", "")).startswith(("REJECTED", "PRUNE_")) and false otherwise. Standard JSON-RPC error codes: -32700 (JSON parse error), -32601 (unknown method or unknown tool name), -32602 (unknown resource URI), -32000 (unhandled internal exception). ## 2.2. Embedded MCP Resources (resources/list & resources/read) | Resource URI | Name | MIME Type | Backing Source |
| --- | --- | --- | --- |
| axiom://primer | AXIOM-0 Zero-Shot Cognitive Bootloader | text/plain | spec/AXIOM_PRIMER.txt (289 BPE tokens) |
| axiom://grammar | AXIOM-0 Strict LL(1) GBNF Grammar | text/plain | spec/axiom0_v0.1.gbnf (Full baseline .gbnf) | ## 2.3. Normative Schemas for All 22 axiom mcp Tools ### Group A: Core Verification, Execution, Equivalence, Projection & Discovery (7 Tools) axiom_check — Verify AXIOM-0 source (LL(1), CAPS/BUDGET/Taint, SMT & TEST: vectors) with SHA-256 RAM memoization. Input Arguments: source: string (required). structuredContent (PROVED): {"status": "PROVED", "capsules": [{"target": "#id", "hash": "#h_...", "tier": "SMT_PROVED", "engine": "Z3-SMT", "obligations": int, "tests_passed": int}], "cache_hit": bool, "elapsed_ms": float}. structuredContent (REJECTED): {"status": "REJECTED", "stage": "LL1_SYNTAX" | "STATIC_BOUNDARY" | "SMT_SPEC_CHECK", "error" | "deltas" | "delta": ..., "cache_hit": false} (isError: true). axiom_run — Compile/fetch from hot O(1) AxiomMerkleCache, execute native Zero-GC C11 binary, and return !AXIOM-TELEMETRY. Input Arguments: source: string (required), node?: string (defaults to prog.nodes[0]), int_args?: integer[], str_arg?: string. structuredContent: {"tag": int, "err_code": int, "val": int, "cache_hit": bool, "elapsed_ms": float, "telemetry": string} (includes !AXIOM-TRAP-TRACE v0.1 [C11] inside telemetry whenever tag != 0 and a cold-path trap fired). axiom_equiv — Prove mathematical input-output equivalence between two @node capsules via differential SMT or FUZZ_100K. Input Arguments: source: string (required), node_a: string (required), node_b: string (required). structuredContent: {"status": "EQUIV_PROVED" | "NOT_EQUIVALENT" | "REJECTED", "engine": string, "witness": object | null, "delta": string | null}. axiom_smt2 — Export standalone executable SMT-LIB2 (.smt2) proof obligations per capsule. Input Arguments: source: string (required). structuredContent: {"smtlib2": {"&lt;#node_name&gt;": "", ...}}. axiom_lens — Render human-auditable AXIOM Lens projection (Contract-Only or Full De-SSA with epistemic/FBIP annotations). Input Arguments: source: string (required), contracts_only?: boolean (default false). structuredContent: {"lens": string}. axiom_query — Query workspace .ax files via Semantic Merkle Index for compact ~20-token capsule cards. Input Arguments: root_dir: string (required), in_types?: string, out_type?: string, caps?: string, tier?: string, spec?: string, hash_prefix?: string. structuredContent: {"count": int, "cards": string[], "entries": CapsuleIndexEntry[]}. axiom_transcode — Losslessly transcode AXIOM-0 between L0 v1, pure-binary L0 v2 (AX0\x02), canonical L1, and L2 token streams. Input Arguments: source: string (required), to: "l0" | "l0v2" | "l1" | "l2" (required). structuredContent: to="l1" -&gt; {"l1": string} to="l0" -&gt; {"l0_bytes": int, "sha256": string} to="l0v2" -&gt; {"l0v2_bytes": int, "magic": "AX0\x02", "sha256": string} to="l2" -&gt; {"l2": {"&lt;#node&gt;": {"tokens": string[], "opcode_bytes": int}}} ### Group B: Multi-Backend Silicon, WebAssembly & GPU Compilation (5 Tools) (Note: Every compilation tool runs self._tool_check first and returns the REJECTED delta payload with isError: true if formal verification fails.) - axiom_build_wasm — Verify and compile AXIOM-0 source to W3C WebAssembly 1.0 (.wasm), .wat, and WASI 0.2 .wit. - Input Arguments: source: string (required). - structuredContent: {"status": "BUILT", "wasm_bytes_len": int, "wasm_base64": string, "sha256": string, "exports": string[], "imports": [[mod, field, arity], ...], "wat": string, "wit": string}. - axiom_run_wasm — Verify, compile to WebAssembly 1.0, execute on sandboxed AxiomWasmVM, and return !AXIOM-TELEMETRY [WASM_VM]. - Input Arguments: source: string (required), node?: string, int_args?: integer[]. - structuredContent: {"status": "OK" | "REJECTED", "tag": int, "err_code": int, "val": int, "wasm_ops": int, "telemetry": string}. - axiom_build_x86_64 — Verify and directly emit a standalone static Linux x86-64 ELF64 binary with zero external GCC/AS/LD. - Input Arguments: source: string (required). - structuredContent: {"status": "BUILT", "arch": "x86_64-linux-elf64", "elf_bytes_len": int, "code_size_bytes": int, "entry_vaddr": "0x400078", "sha256": string, "elf_base64": string, "exports": string[]}. - axiom_build_aarch64 — Verify and directly emit a standalone static Linux AArch64 (ARM64 EM_AARCH64=183) ELF64 binary with zero external GCC/AS/LD. - Input Arguments: source: string (required). - structuredContent: {"status": "BUILT", "arch": "aarch64-linux-elf64", "elf_bytes_len": int, "code_size_bytes": int, "instruction_count": int, "entry_vaddr": "0x400078", "sha256": string, "elf_base64": string, "exports": string[]}. - axiom_emit_gpu — Verify and emit a bounds-checked, fuel-guarded WebGPU WGSL or NVIDIA CUDA data-parallel compute kernel. - Input Arguments: source: string (required), target: "wgsl" | "cuda" (required). - structuredContent: {"status": "EMITTED", "target": "wgsl" | "cuda", "kernel_name": string, "node_merkle_hash": string, "workgroup_size": 64, "sha256": string, "source_code": string}. ### Group C: Constrained Decoding, Early Pruning & Symbolic CEGIS Synthesis (4 Tools) axiom_scoped_gbnf — Generate zero-wildcard, operand-typed, epistemic-taint-aware Scoped GBNF grammar for the next SSA step.

- Input Arguments: source: string (required), target?: string (#node or ?hole name), defined_regs?: string[] (prefix of already-emitted registers, e.g. ["%0", "%1"]).

- structuredContent: {"gbnf": string}.

- axiom_infer_gbnf — Derive strict type-directed JSON/scalar .gbnf grammar for structured @infer Record/Union/Enum outputs.

- Input Arguments: source: string (required), infer_name?: string (defaults to first @infer).

- structuredContent: {"status": "OK", "infer_name": string, "out_type": string, "gbnf": string} (or {"status": "REJECTED", "error": ...}).

- axiom_synth — Synthesize exact integer constants for ?c_ holes via Counterexample-Guided Inductive Synthesis (CEGIS).

- Input Arguments: source: string (required), node?: string.

- structuredContent: {"status": "SYNTHESIZED_PROVED" | "UNSAT_NO_SOLUTION", "node_name": string, "bindings": {"?c_...": int}, "cegis_rounds": int, "elapsed_ms": float, "merkle_hash": string, "synthesized_l1": string, "receipt": string, "error": string | null}.

- axiom_step_check — Run incremental step-by-step verification and early UNSAT / budget / div0 / taint pruning on a partial capsule body.

- Input Arguments: source: string (required), candidate_line?: string, node?: string, include_next_gbnf?: boolean (default false).

- structuredContent: {"status": "STEP_OK" | "PRUNE_SYNTAX" | "PRUNE_TAINT_OR_CAP" | "PRUNE_BUDGET_EXCEEDED" | "PRUNE_DIV_BY_ZERO" | "PRUNE_UNSAT_DEAD_BRANCH", "node_name": string, "step_index": int, "path_feasible": bool, "elapsed_ms": float, "remaining_budget": object, "defined_regs": string[], "tainted_regs": string[], "witness": object | null, "prune_reason": string | null, "next_scoped_gbnf": string, "receipt": string} (isError: true on any PRUNE_* status).

### Group D: Live Transactional Semantic Graph Workspace (4 Tools)

- axiom_graph_open — Open an in-memory transactional Merkle-DAG workspace for incremental ~60-token patching.

- Input Arguments: source?: string (initial .ax program; opens empty workspace if omitted), profile?: string (default "@core"), workspace_id?: string (auto-generates "ws_&lt;10hex&gt;" if omitted).

- structuredContent: {"status": "OPEN_PROVED" | "OPEN_WITH_ERRORS" | "OPEN_EMPTY", "workspace_id": string, "profile": string, "counts": {"types": int, "caps": int, "externs": int, "infers": int, "holes": int, "nodes": int}, "verified_nodes": int, "graph_merkle_root": "#g_&lt;16hex&gt;", "elapsed_ms": float, "error"?: string | null}.

- axiom_graph_upsert — Surgically insert or update a single declaration (@type, @cap, @extern, @infer, ?hole, @node, @fill, @equiv), re-verifying ONLY affected capsules with atomic O(1) rollback.

- Input Arguments: workspace_id: string (required), declaration_l1: string (required), transactional?: boolean (default true).

- structuredContent: {"status": "APPLIED_PROVED" | "REJECTED_ROLLED_BACK", "workspace_id": string, "target": string, "kind": string, "change_kind": "NEW" | "UNCHANGED" | "BODY_ONLY_CHANGE" | "CONTRACT_CHANGE" | "SYNTAX_ERROR", "merkle_hash": string, "reverified_nodes": string[], "skipped_cached_nodes": int, "total_nodes": int, "elapsed_ms": float, "delta": string | null}.

- axiom_graph_impact — Compute exact direct/transitive reverse dependency cone and BODY_ONLY_CHANGE vs. CONTRACT_CHANGE blast radius without mutating workspace state.

- Input Arguments: workspace_id: string (required), target: string (required), proposed_declaration_l1?: string.

- structuredContent: {"status": "OK", "target": string, "kind": string, "change_kind": string, "direct_dependents": string[], "transitive_dependents": string[], "nodes_to_reverify": string[], "nodes_unaffected": string[]}.

- axiom_graph_commit — Verify 100% proved workspace integrity and atomically persist canonical .ax (L1) and .l0 artifacts to disk.

- Input Arguments: workspace_id: string (required), out_ax_path?: string, out_l0_path?: string.

- structuredContent: {"status": "COMMITTED" | "REJECTED_UNPROVED", "workspace_id": string, "graph_merkle_root": "#g_&lt;16hex&gt;", "total_nodes": int, "l0_size_bytes": int, "out_ax_path": string | null, "out_l0_path": string | null, "error": string | null}.

### Group E: Merkle Package Registry & Offline Deterministic Replay (2 Tools)

- axiom_pkg_publish — Enforce Proof-Before-Publish and store an AXIOM-0 module in a content-addressed Merkle Package Registry.

- Input Arguments: source: string (required), registry_dir?: string.

- structuredContent: {"status": "PUBLISHED", "package_id": "#pkg_&lt;16hex&gt;", "l0_sha256": string, "capsules": ["#h_...", ...]} (or {"status": "REJECTED", "error": ...}).

- axiom_replay_verify — Cryptographically verify and deterministically replay an ExecutionTape JSON offline across C11 and WebAssembly 1.0.

- Input Arguments: tape_json: string (required), targets?: string[] (default ["c11", "wasm"]).

- structuredContent: {"status": "VERIFIED_DETERMINISTIC", "node_name": string, "node_merkle_hash": string, "tape_merkle_root": string, "events_replayed": int, "targets_verified": string[], "outcome": {"tag": int, "err_code": int, "val": int}, "receipt": string} (or {"status": "REJECTED", "error": ...}). (Note on MCP_TOOLS_SPEC audit parity: All 22 tool names and parameter schemas above match MCP_TOOLS_SPEC and AxiomMCPServer.handle_request in axiomc/mcp_server.py line-for-line; multi-agent Swarm orchestration is exposed as the Python API SwarmOrchestrator / AxiomDistributedSwarmClient documented in Chapter 6.)

## Chapter 3: Live Transactional Semantic Graph Workspace (axiomc/graph_workspace.py)

## 3.1. In-Memory Merkle-DAG State & Proof Memoization

AxiomGraphWorkspace maintains eight live symbol dictionaries in memory (types, caps, externs, infers, holes, nodes, fills, equivs) alongside a fine-grained formal proof cache: proof_cache[node_name] -&gt; (node_merkle_hash, deps_contract_signature, SMTProofResult) - compute_graph_merkle_root(): Sorts all @node entries by name, formats "#name:#h&lt;12hex&gt;", joins with "|", and returns "#g_" + SHA256(... )[:16]. - compute_contract_fingerprint(decl): Hashes exclusively a declaration's external contract—for @node, IN:, OUT:, CAPS:, BUDGET:, DOMAIN:, TIER:, PRE:, POST:, and INV:—deliberately excluding TEST:, BODY:, and RET. - _deps_contract_sig(node): Hashes the sorted (ref_name, compute_contract_fingerprint(ref_decl)) pairs of every #Id referenced by node.

## 3.2. Surgical Single-Declaration Patching & Change Classification

When an agent invokes axiom_graph_upsert(workspace_id, declaration_l1) with a ~60-token declaration snippet (omitting the !AXIOM module header is supported; parse_single_declaration synthesizes !AXIOM v0.1 automatically and enforces len(found) == 1), compute_impact classifies the edit into one of four deterministic categories: | change_kind | Trigger Condition | nodes_to_reverify Blast Radius | | --- | --- | --- | | UNCHANGED | compute_node_merkle_hash(old) == compute_node_merkle_hash(new) (for @node) or identical contract fingerprint (for @type/@cap/@extern/@infer/?hole). | 0 capsules ([] — instant O(1) cache hit). | | BODY_ONLY_CHANGE | Updated @node has a new #h... Merkle hash, but compute_contract_fingerprint(old) == compute_contract_fingerprint(new) (or @fill supplied for ?hole). | 1 capsule ([target_name] only — 0 callers invalidated, regardless of how many upstream capsules call target_name). | | NEW | Target identifier did not previously exist in the workspace. | [target_name] (for @node) or reverse-dependency cone [d for d in transitive_dependents if d in nodes]. | | CONTRACT_CHANGE | External signature, CAPS:, BUDGET:, DOMAIN:, TIER:, RULE:, or PRE:/POST:/INV: changed on @node, @type, @cap, @extern, @infer, or ?hole. | sorted({target_name} | transitive_reverse_dependents) — re-verifies target_name plus every direct and transitive dependent in the reverse call/type/cap cone, leaving all unrelated graph branches untouched (skipped_cached_nodes). |

## 3.3. Reverse-Cone Verification, Cycle Detection & O(1) Atomic Rollback

During upsert(..., transactional=True): - The previous object pointer in the target dictionary (prev_slot = self.nodes.get(name)) is saved in a local reference (O(1), zero deep-copy overhead). - The new declaration object is installed in the live dictionary. - _verify_node_set(impact.nodes_to_reverify) runs full static boundary analysis (analyze_node_static), formal SMT verification (verify_node_smt), and incremental call/spawn cycle detection (CALL_GRAPH_CYCLE_CHECK, permitting self-recursion while rejecting multi-node cycles) across the affected cone—skipping any node whose (merkle_hash, deps_contract_sig) already matches _proof_cache. - Atomic Rollback Guarantee: If syntax parsing, static analysis, SMT verification, @equiv, or cycle checking fails on any node in nodes_to_reverify, _rollback() immediately restores prev_slot (or pops the newly inserted key if prev_slot is None) and returns status = "REJECTED_ROLLED_BACK" with the exact !AXIOM-DELTA report, leaving compute_graph_merkle_root() bit-for-bit identical to its pre-upsert state. - Atomic File Commit (commit): Re-verifies any dirty nodes not yet in _proof_cache, serializes canonical L1 (.ax) and binary L0 (.l0) to PID-suffixed temporary files ({path}.tmp.{pid}), and atomically swaps them into place via POSIX os.replace.

## Chapter 4: Zero-Wildcard Operand-Typed & Taint-Aware Scoped GBNF (axiomc/gbnf_gen.py)

## 4.1. Elimination of the [^\n;]+ Wildcard

Early grammar-constrained decoding templates constrain only top-level keywords while leaving instruction arguments as permissive wildcards (expr ::= [^\n;]+), allowing models to emit arity errors, type mismatches (ADD [amt, str_note]), out-of-scope registers (%99), unauthorized capabilities, or un-gated tainted variables inside CALL. generate_scoped_gbnf(prog, target_name, defined_regs) (axiomc/gbnf_gen.py) completely eliminates [^\n;]+. Every production down to individual operand slots is enumerated dynamically from the live symbol table inferred by infer_scope_types_and_taint: - Sequential SSA Register Locking: Given regs_in_scope (either the existing BODY prefix or defined_regs), the grammar hard-locks the next instruction's left-hand side to the exact next positional register next_reg = f"%{len(regs_in_scope)}": root ::= instr-line | ret-line instr-line ::= " " "%2" " = " instr-rhs nl ret-line ::= " RET " value-atom nl - Per-Type Operand Partitions: Every in-scope parameter and SSA register is classified into disjoint grammatical categories: - int-atom (Int64, Bool, Decimal, UInt8/32/64, integer refinement @type, plus domain-appropriate num-lit) - float-atom (Float32, Float64, plus float-lit) - str-atom (Str parameters/registers, plus str-lit) - slice-atom, map-atom, len-atom (Str | Bytes | Slice | Map), stream-reg (Stream), and task-reg (currently open, un-awaited linear Task handles) - Exact Per-Opcode Arity & Domain Gating: - Binary integer ops (ADD, SUB, MUL, DIV, EQ, LT, GT, STATE_DELTA) require " [" int-atom ", " int-atom "]". - @systems bitwise ops (BAND..SHR, BNOT) are emitted only when eff_prof == "@systems". - @tensor ops (FADD..FDIV, FABS, ternary FCLAMP "[" float-atom ", " float-atom ", " float-atom "]") are emitted only when eff_prof == "@tensor". - @finance ops (DADD..DDIV) are emitted only when eff_prof == "@finance". - LOOP is emitted only when BUDGET: [Steps&lt;=N] has N &gt; 0. - Collection/string rules (LEN, CONCAT, FIND, SLICE, PARSE_INT, BYTES_VIEW, FOLD, UPDATE_LINEAR) are emitted only when at least one compatible source register (str_all, map_all, slice_all) is currently in scope. - @async rules (SPAWN, AWAIT, CHAN_NEW, SEND, RECV, PERSIST_*) are gated individually by Tasks &gt; 0, live_tasks, Queue &gt; 0, stream_all, and Persist &gt;= 8B. Once %t is consumed by AWAIT [%t], infer_scope_types_and_taint removes %t from live_tasks, making double-await grammatically ungeneratable on subsequent lines.

## 4.2. Logit-Mask Epistemic Taint & Capability Locking

infer_scope_types_and_taint computes sym_tainted[sym] -&gt; bool across the prefix: - True for / inputs, INFER outputs, CALL #extern outputs, and any instruction consuming at least one tainted symbol; - False for untainted inputs and any register produced by GATE. The generator partitions operand productions into any-atom (tainted or verified, permitted in pure computation and INFER) versus verified-atom / verified-int-atom (strictly untainted symbols + numeric literals): - Capability Whitelisting: allowed-call enumerates (ALLOW minus DENY) operations on CAPS: handles, authorized @extern bindings, sub-nodes #nd satisfying nd.caps &lt;= target_caps, and #self (iff has_fuel). If allowed_calls is empty, CALL is omitted from instr-rhs entirely (instr-rhs ::= pure-instr). - Taint Exclusion at Logit Time: CALL, SPAWN, HOLE, SEND (value slot), PERSIST_STORE (value slot), and PERSIST_DELTA (delta slot) accept exclusively verified-arg-list / verified-int-atom: call-instr ::= "CALL " allowed-call " [" verified-arg-list? "]" Consequently, if %0 = INFER #slm [note] is tainted, the token "%0" has zero probability mass inside CALL v.Pay [...] until %1 = GATE %0 REQUIRE (Conf&gt;=0.95 ...) ELSE RET ... produces untainted "%1".

## 4.3. Schema-Derived Structured @infer GBNF (axiomc/infer_bridge.py)

For neuro-symbolic @infer calls running inside a capsule at runtime, generate_return_gbnf(decl, type_map) compiles the target AXIOM-0 @type into an exact JSON-subset grammar for LlamaCppBackend: - RECORD (Record[score: Int64, flag: Bool, reason: Str]): root ::= "{" ws "\"score\":" ws field-0 "," ws "\"flag\":" ws field-1 "," ws "\"reason\":" ws field-2 ws "}" field-0 ::= "-"? [0-9]{1,12} field-1 ::= "0" | "1" field-2 ::= "\"" [^"\\n]{0,128} "\"" ws ::= [ \t]* - ENUM (Enum[Low, Medium, High]): root ::= "\"Low\"" | "\"Medium\"" | "\"High\"" - UNION (Union[Ok: Int64, Reason: Str, Empty]): root ::= "{" "\"Ok\":" "-"? [0-9]{1,12} "}" | "{" "\"Reason\":" "\"" [^"\\n]{0,128} "\"" "}" | "\"Empty\""

## Chapter 5: Incremental Step Verification & Early UNSAT Pruning (!AXIOM-STEP-PRUNE v0.1)

Grammar masking guarantees syntactic, type, capability, and taint validity per line, but cannot by itself detect semantic path contradictions (e.g., PRE: x &gt;= 100 followed by %0 = GUARD (x &gt;= 250) and %1 = GUARD (x &lt;= 120)), cumulative multi-line budget exhaustion, or unguarded division by zero. check_partial_step(source, candidate_line, node_name, include_next_gbnf) (axiomc/step_checker.py) closes this gap in &lt; 2–5 ms per generated line:

## 5.1. Partial SSA Prefix Evaluation Algorithm

- Surgical Capsule Splicing: Locates the target @node block boundaries inside multi-node files, splices candidate_line before RET (or synthesizes a temporary RET if BODY: is still open), and parses via parse_l1 -&gt; rejects immediately with PRUNE_SYNTAX on SyntaxErrorAxiom.

- Scoped GBNF / Taint / Register-Order Validation: Validates candidate_line against validate_line_against_scoped_gbnf on the preceding SSA prefix -&gt; rejects with PRUNE_TAINT_OR_CAP on out-of-sequence %k, domain violation, arity/type mismatch, unauthorized CALL, or un-gated taint leak.

- Cumulative Mid-Body Budget Accounting: Sums Calls (across @cap and @extern), Tasks (SPAWN), Queue (CHAN_NEW), and transitive Latency (@infer + @extern) across the prefix, computing remaining_budget -&gt; rejects immediately with PRUNE_BUDGET_EXCEEDED the instant any budget counter drops below 0.

- Incremental Symbolic Feasibility & Div0 Check: Conjoins PRE: + @type RULE: + prefix GUARD conditions + GATE REQUIRE inequalities into an incremental QF_LIA constraint set (_check_sat_with_disjunctions via Z3 or HiGHS):

- At any DIV [num, den], checks SAT(assumptions AND den == 0) -&gt; if SAT, prunes immediately with PRUNE_DIV_BY_ZERO and returns the exact witness.

- After extending assumptions with the new step, checks SAT(assumptions) -&gt; if UNSAT, the instruction created a contradictory dead branch; prunes immediately with PRUNE_UNSAT_DEAD_BRANCH.

- Next-Step Handoff (STEP_OK): Returns path_feasible = True, a concrete satisfying witness, remaining_budget, defined_regs, tainted_regs, and (when include_next_gbnf = True) the freshly generated next_scoped_gbnf locked to %(k+1).

## 5.2. Reference Integration Loop for Constrained LLM Samplers

1. Call MCP `axiom_scoped_gbnf(source, target="#fn", defined_regs=[])` -&gt; gbnf_0 (locked to %0 or RET) 2. Sample 1 line `L_k` from LLM (llama.cpp / vLLM / Outlines) using grammar `gbnf_k` 3. If `L_k` starts with "RET ": append `L_k` and run final `axiom_check(source)` -&gt; DONE 4. Call MCP `axiom_step_check(source, candidate_line=L_k, node="#fn", include_next_gbnf=True)` - If status == "STEP_OK": commit `L_k` to prefix; set `gbnf_{k+1} = res.next_scoped_gbnf`; goto 2 - If status.startswith("PRUNE_"): backtrack line `L_k` (feed `res.prune_reason` or resample beam)

## Chapter 6: Zero-Trust Multi-Agent Swarm, !AXIOM-MSG, UCAN Delegation & Replay

## 6.1. Compositional Assume-Guarantee ?hole / @fill Orchestration (axiomc/swarm.py)

SwarmOrchestrator separates high-level architectural specification from untrusted worker synthesis: - Architect Blueprint Proof: Before any worker is contacted, the orchestrator proves the Architect's @node capsules modularly using only ?hole contracts (PRE: proven at HOLE call sites; POST: assumed on HOLE outputs). - Least-Context Zero-Trust Slicing (extract_minimal_hole_slice_l1): Each worker receives only its target ?hole signature/contract and the @cap declarations explicitly listed in that ?hole's CAPS:. Workers never see sibling holes, proprietary @node bodies, or ungranted capabilities. - Parallel Multi-Attempt Verification & !AXIOM-DELTA Self-Repair: ThreadPoolExecutor dispatches open holes concurrently (max_attempts = 3), passing each candidate @fill through LL1_SYNTAX_CHECK, analyze_node_static, and verify_node_smt. On rejection, the exact !AXIOM-DELTA report is fed back to the worker on attempt + 1; once all holes pass, AxiomMerkleCache.build_verified fuses the merged AST into a native Zero-GC C11 binary and emits !AXIOM-SWARM-RECEIPT v0.1.

## 6.2. Binary Network Protocol !AXIOM-MSG v0.1 (axiomc/net_swarm.py)

For distributed multi-node agent swarms and P2P capsule replication over TCP sockets (AxiomWorkerNodeServer and AxiomDistributedSwarmClient), every message uses a deterministic 44-byte big-endian binary header (struct.Struct("&gt;4sBBHI32s"), max payload 16 MB): | Byte Offset | Width | Type | Field | Description | | --- | --- | --- | --- | --- | | 0..3 | 4 B | ASCII | magic | Exact magic bytes AXM1 (0x41 0x58 0x4D 0x31) | | 4 | 1 B | uint8 | msg_type | Frame type opcode (table below) | | 5 | 1 B | uint8 | flags | Reserved transport flags (0x00 in v0.1) | | 6..7 | 2 B | uint16 | stream_id | Multiplexed attempt / request correlation ID (&gt;H) | | 8..11 | 4 B | uint32 | payload_len | Canonical UTF-8 JSON payload byte length (&lt;= 16,777,216) | | 12..43 | 32 B | bytes32 | sha256 | SHA-256(payload_bytes) verified fail-closed before json.loads |

### !AXIOM-MSG v0.1 Message Type Opcodes & Five-Gate Architect Enforcement

- 0x01 MSG_HELLO / 0x02 MSG_HELLO_ACK: DID & capability handshake (architect_did, node_did, holes_supported).

- 0x10 MSG_DISPATCH_HOLE: Architect dispatches {hole_name, hole_slice_l1, scoped_gbnf, ucan_token, attempt, delta_feedback}.

- 0x11 MSG_SUBMIT_FILL: Remote worker returns {hole_name, worker_did, agent_id, attempt, fill_l1, ucan_token}.

- 0x12 MSG_DELTA_REJECT / 0x13 MSG_FILL_ACCEPTED: Architect sends !AXIOM-DELTA rejection for next-turn repair or final acceptance (fill_merkle_hash, proved_node_hash).

- 0x20 MSG_REGISTRY_PUSH / 0x21 MSG_REGISTRY_PULL / 0x22 MSG_REGISTRY_DATA: P2P base64-encoded L0 capsule/package replication (p2p_push_l0 / p2p_pull_l0), verified cryptographically via ingest_verified_l0_bytes before storage.

- 0x7F MSG_ERROR: Protocol/routing error frame. Every incoming MSG_SUBMIT_FILL must pass 5 sequential Zero-Trust gates on the Architect node before fusion: Gate 0 (UCAN_MACAROON_CRYPTO_CHECK), Gate 1 (LL1_SYNTAX_CHECK), Gate 2 (UCAN_CAPABILITY_ATTENUATION_CHECK), Gate 3 (Static Boundary & Epistemic Taint), and Gate 4 (Formal SMT Proof).

## 6.3. Delegable Chained HMAC-SHA256 Macaroons (axucan1. — axiomc/ucan.py)

When an Architect delegates a ?hole across intermediate orchestrators to a sub-worker, authority is attenuated cryptographically without contacting a central auth server (alg: "AX-MACAROON-HMAC-SHA256", wire format "axucan1." + base64url_nopad(canonical_json)): - Chained Macaroon Signature Construction: - Root signature: sig_0 = HMAC-SHA256(root_key, canonical_root_bytes(version, alg, token_id, iss, root_aud, iat, root_caveat)). - Each delegation hop i (attenuate_ucan) consumes only sig_{i-1} (never needing root_key): sig_i = HMAC-SHA256(sig_{i-1}, canonical_step_bytes(aud_i, caveat_i)), discarding sig_{i-1} so intermediate holders cannot strip appended caveats. - Strict Monotonic Attenuation Invariants (verify_ucan_chain): Recomputes the HMAC chain in constant time (hmac.compare_digest), verifies token.aud == tail_aud == expected_aud, checks now_ts &lt;= eff_exp (TOKEN_EXPIRED), and enforces across every hop 0..k: - 1. step.caps is a subset of eff_caps (CAPABILITY_ESCALATION blocked); - 2. eff_deny is a subset of step.deny (DENY_REMOVAL_FORBIDDEN — denied operations can only grow, never shrink); - 3. step.allow is a subset of eff_allow (ALLOW_ESCALATION blocked); - 4. step.target_holes is a subset of eff_holes (HOLE_SCOPE_ESCALATION blocked); - 5. step.exp &lt;= eff_exp (TTL_EXTENSION_FORBIDDEN); - 6. For every resource key bk (Mem, Persist, Calls, Latency, Steps), step.budget[bk] &lt;= eff_budget[bk] (BUDGET_ESCALATION blocked).

## 6.4. Content-Addressed Merkle Registry, Offline .axtape.json Replay, LSP & Lens

- Immutable Merkle Registry (axiomc/registry.py): Forbids mutable package names or version ranges. @import #h_&lt;12hex&gt; [AS #alias] and @import #pkg_&lt;16hex&gt; pin exact cryptographic content. publish() enforces Proof-Before-Publish (analyze_program_static + verify_program_smt), while fetch_capsule / fetch_package and AxiomRemoteRegistryClient (GET /v1/index, GET /v1/capsule/, GET /v1/package/, POST /v1/publish) recompute both the 256-bit L0 SHA-256 and the De Bruijn #h_... capsule hash on every load, raising RegistryIntegrityError on any 1-bit tampering or hash spoofing.

- Deterministic Record & Offline Replay (axiomc/replay.py): record_execution captures non-deterministic boundary crossings (INFER value + token_logprobs, EXTERN FFI returns, and CAP calls) into a genesis-anchored ("0"*64) SHA-256 hash chain sealed under tape_merkle_root alongside the full embedded program_l0_hex. replay_execution verifies every link in the event hash chain and replays the capsule 100% offline (0 LLM calls, 0 DB/FFI calls, 0 network sockets) across both C11 Native and WebAssembly 1.0, raising ReplayDivergenceError if any boundary call order, argument, return value, or telemetry counter diverges by 1 bit.

- Real-Time LSP (axiomc/lsp_server.py) & Bidirectional AXIOM Lens (axiomc/lens.py): axiom lsp serves textDocument/publishDiagnostics (axiom-ll1, axiom-static, axiom-smt), Markdown Merkle hover cards (textDocument/hover), and 1-click REPAIR_HOLE code actions (textDocument/codeAction). axiom lens renders De-SSA human audit views (--contracts-only or full body with [FBIP 0-Copy In-Place] and [Promoted -&gt; Origin:Verified] annotations), while axiom lens --reanchor parses human edits to require/ensure/budget: clauses, re-runs Z3/HiGHS, marks unchanged or still-valid capsules REANCHORED_PROVED, and automatically emits ?hole #name_resynth contracts for capsules whose bodies no longer satisfy tightened human specifications.

## Chapter 7: Known DX, GBNF & Distributed Protocol Limitations (v2.0.0 GA)

In accordance with strict scientific reporting, integrators building on AXIOM-0 v2.0.0 GA's AI-First DX and distributed protocols must account for the following boundaries: - Line-Level Scoped GBNF Horizon vs. Whole-Body Lookahead: - generate_scoped_gbnf constrains one SSA instruction line (instr-line | ret-line) at a time so type, register-index, Task liveness, and epistemic taint masks update dynamically after each instruction. It does not encode multi-line lookahead (e.g., guaranteeing at %0 that an open SPAWN task will eventually be awaited before RET); linear task completion and global POST: satisfaction are enforced by axiom_step_check and final axiom_check. - While generate_scoped_gbnf covers core arithmetic, domain arithmetic (@systems, @tensor, @finance), conversions, GUARD, LOOP, LEN/CONCAT/FIND/SLICE/PARSE_INT/BYTES_VIEW, FOLD, UPDATE_LINEAR, @async, INFER/GATE, HOLE, and CALL, complex multi-field CONSTRUCT #Record [...] and multi-arm MATCH lines are validated via axiom_step_check / full axiom0_v0.1.gbnf rather than enumerated in pure-instr of gbnf_gen.py. - Symmetric Keyed HMAC-SHA256 Macaroons (axucan1.) vs. Public-Key Ed25519 UCANs: - axiomc/ucan.py implements zero-dependency chained HMAC-SHA256 Macaroons (AX-MACAROON-HMAC-SHA256), where the Architect node mints the root token with its secret root_key, remote workers/orchestrators attenuate tokens without knowing root_key, and the same Architect verifies the returned token chain. In open multi-organization federations where a third-party node (distinct from the root issuer) must verify tokens without sharing a symmetric secret, asymmetric Ed25519 (did:key) signatures are required (planned for Wave 2). - Plain TCP Socket Framing in !AXIOM-MSG v0.1 & HTTP Registry: - AxiomWorkerNodeServer (net_swarm.py) and AxiomRegistryHTTPServer (registry.py) use Python standard-library ThreadingTCPServer and ThreadingHTTPServer without built-in TLS termination. Although AXM1 SHA-256 framing, Merkle #h_... verification, and axucan1. HMAC chains provide integrity and capability authentication against payload tampering, production deployments across untrusted WAN links must tunnel !AXIOM-MSG and Registry HTTP traffic over mTLS, WireGuard, or SSH/QUIC to guarantee confidentiality and replay protection at the transport layer. - Offline .axtape.json Wasm Parity Scope on Low-Confidence @infer Rejections: - In replay_execution (axiomc/replay.py), C11 replays all boundary outcomes including low-confidence @infer rejections (err_code 1002, 1008, 1011). Because the Wasm 1.0 import ABI ((import "axiom:infer" ... (param i64) (result i64))) passes scalar i64 values rather than full ax_infer_res_t logprob structs, replay_execution automatically skips the secondary wasm target check solely when expected_outcome.err_code in (1002, 1008, 1011), verifying full bit-for-bit c11 === wasm parity on all other outcomes. - Graph Workspace Commit Format Default: - AxiomGraphWorkspace.commit(out_l0_path=...) currently writes encode_l0_binary (AX0\x01) for backward compatibility with AxiomMerkleRegistry; callers persisting pure-binary AX0\x02 artifacts invoke encode_l0_v2_binary(ws.to_program_ast()) or axiom transcode --to l0v2.
