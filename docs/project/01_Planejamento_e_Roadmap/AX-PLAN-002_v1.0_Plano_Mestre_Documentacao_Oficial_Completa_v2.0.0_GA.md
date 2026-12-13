<!-- Exported from Google Drive: AX-PLAN-002_v1.0_Plano_Mestre_Documentacao_Oficial_Completa_v2.0.0_GA | modified 2026-12-12T22:23:31.637Z | text export, formatting simplified -->

# AX-PLAN-002: Plano Mestre Faseado da Documentação Oficial Completa — AXIOM-0 v2.0.0 GA
# Metadados de Auditoria
| Campo | Especificação |
| --- | --- |
| ID do Artefato | AX-PLAN-002 |
| Versão | v1.0 |
| Data de Emissão | 12/12/2026 |
| Status | FROZEN (BASELINE DE EXECUÇÃO DOCUMENTAL — FASES D1 A D4) |
| Pasta no Google Drive | 01_Planejamento_e_Roadmap |
| Governança & Roadmap Base | AX-GOV-001 (v4.5) \| AX-PLAN-001 (v4.4) \| AX-ADR-001 (v1.0) |
| Artefatos Predecessores / Baseline de Código | AX-MAN-001 \| AX-MAN-001-EN \| AX-V2-001 \| AX-EVAL-002 \| AX-V2-001A (Monorepo v2.0.0 GA, 120 arquivos) \| AX-V2-001B (Snapshot Texto Puro v2.0.0 GA) |
| Evidência de Validação da Baseline | Suíte acumulada 116/116 testes aprovados em 142,46s (0 warnings -Werror, 0 leaks ASan/UBSan/LSan), compilador C11 axiom-native 2.0.0 (80.360 B / 78,48 KB stripped, startup 1,784 ms) e harness determinístico AX-EVAL-002 (25/25 tarefas). |
| Resumo de Alterações (Changelog v1.0) | Estruturação do plano faseado exclusivo em 4 turnos independentes (Fases D1 a D4, artefatos AX-DOC-001 a AX-DOC-004) para redação sem compressão da documentação oficial em Inglês técnico da Release v2.0.0 GA. |

# 1. Objetivo, Padrão de Engenharia e Critério Científico Estrito
Este plano governa a produção da Documentação Oficial Completa da AXIOM-0 v2.0.0 GA, projetada para publicação direta no repositório Open-Source (axiom-lang/axiom0), no portal MkDocs / ReadTheDocs e como referência normativa para engenheiros de sistemas, pesquisadores em métodos formais e agentes autônomos de codificação.

Para impedir qualquer perda de profundidade técnica, o trabalho é dividido em 4 fases executáveis (D1, D2, D3 e D4), obedecendo à regra operacional estrita de 1 Fase = 1 Turno Completo Dedicado, sem resumos, sem omissões (...) e sem truncamento de tabelas ou especificações.
## 1.1. Padrão Internacional de Qualidade Técnica
- Idioma e Estilo: 100% do conteúdo dos quatro volumes (AX-DOC-001 a AX-DOC-004) será redigido em Inglês técnico formal, seguindo o rigor estrutural de referências industriais como The Rust Reference / Rustonomicon, Zig Language Reference e LLVM Language Reference Manual.
- Rastreabilidade Direta ao Código-Fonte (v2.0.0 GA): Nenhuma sintaxe, flag, opcode, layout de memória ou ferramenta MCP pode ser documentada de memória; toda afirmação técnica deve refletir fielmente os 120 arquivos congelados em AX-V2-001A / AX-V2-001B.
- Exemplos Executáveis e Verificáveis: Todos os fragmentos .ax, comandos CLI e payloads JSON-RPC incluídos nos manuais devem ser sintaticamente válidos sob o parser LL(1) e compatíveis com axiom check.
## 1.2. Critério Científico Estrito ("Regra de Ouro" — Zero Marketing / Zero Hipérbole)
Em todas as quatro fases, é estritamente proibido o uso de linguagem promocional, adjetivos superlativos não quantificados ou extrapolação de resultados. Cada volume aplicará obrigatoriamente três salvaguardas científicas:

- Separação Epistêmica Explícita (Wave 1 Internal Validated Baseline vs. Wave 2 External Validation Pending):
- O que está empiricamente provado na Baseline Interna (Onda 1 — v2.0.0 GA):
- Passagem integral de 116/116 testes automatizados (unitários, integração multi-backend e regressão adversarial Red-Team) sob gcc -std=c11 -Wall -Wextra -Werror e sanitizers ASan/UBSan/LSan com zero erros ou vazamentos.
- Identidade bit-a-bit de hash Merkle #h_... e interoperabilidade do grafo binário puro L0 v2 (AX0\x02, -40,7% de tamanho no grafo de 55 cápsulas) entre axiomc (Python) e axiom-native 2.0.0 (C11, 80.360 bytes stripped, 1,784 ms cold startup) nos perfis e construções suportados.
- Geração e validação dos 6 alvos de compilação: c11 (execução nativa Zero-GC Arena), wasm (execução na AxiomWasmVM com paridade bit-a-bit contra C11), x86_64 (execução direta ELF64 Linux em silício x86-64), aarch64 (validação estrutural binária ELF64 EM_AARCH64 = 183 via readelf -h), wgsl (validação estrutural do compute shader) e cuda (execução funcional via harness C++ host).
- Operação das 22 ferramentas do servidor axiom mcp (incluindo workspace transacional em grafo vivo com rollback O(1), GBNF tipada zero-wildcard e poda !AXIOM-STEP-PRUNE).
- Execução do harness evals/run_live_llm_evals.py em modo --backend simulated determinístico de CI (25/25 tarefas multi-domínio com 100,0% de captura estática de falhas injetadas, 100,0% de convergência dos pares de reparo e medição estática de densidade de tokens L2 vs. implementações de referência em Python 3 e Rust).
- O que aguarda validação externa independente (Onda 2 — Wave 2 External Live Benchmarks):
- Medição estatística independente de pass@1, pass@2, latência fim a fim de decodificação restrita e consumo real de tokens de entrada/saída com LLMs e SLMs vivos de terceiros (llama.cpp com GBNF ativa, Ollama, OpenAI, Anthropic, Gemini, Qwen, DeepSeek) sob múltiplas temperaturas e seeds.
- Execução nativa dos binários aarch64 em hardware ARM64 físico (ou QEMU user-mode qemu-aarch64) e execução em GPU dedicada dos kernels WGSL (WebGPU runtime) e CUDA (nvcc em hardware NVIDIA).
- Operação distribuída do protocolo !AXIOM-MSG sobre redes WAN hostis com transporte TLS/QUIC autenticando múltiplos nós remotos.
- Capítulo Obrigatório Known Limitations & Implementation Boundaries em Todos os Manuais:
- Documentação explícita e honesta de todos os limites estáticos, restrições de subconjunto (especialmente entre axiomc completo e axiom-native autônomo em C11), tetos de buffers da ABI e fragmentos indecidíveis que requerem ProofTier alternativo (FUZZ_100K ou RUNTIME_CHECKED).
- Precisão Terminológica:
- Substituir qualquer alegação genérica (ex.: "elimina todos os bugs") pela garantia formal exata (ex.: "garante ausência de divisão por zero, estouro de Int64 não tratado e violação de POST: linear dentro do domínio QF_LIA para cápsulas aprovadas em TIER: SMT_PROVED").
# 2. Matriz Executiva das 4 Fases de Documentação (AX-DOC-001 a AX-DOC-004)
| Fase / Turno | Código no Drive | Título Oficial do Volume (100% Inglês Técnico) | Pasta no Google Drive | Destino Equivalente no GitHub / MkDocs | Módulos-Fonte da Baseline v2.0.0 GA Auditados |
| --- | --- | --- | --- | --- | --- |
| Fase D1 (Turno 1) | AX-DOC-001 | AX-DOC-001_v2.0.0_AXIOM0_Language_Reference_Manual |  | docs/reference/language-reference.md | spec/axiom0_v0.1.gbnf, ast_nodes.py, lexer_parser.py, static_analyzer.py, smt_verifier.py, multi_theory.py, synth.py, ir.py |
| Fase D2 (Turno 2) | AX-DOC-002 | AX-DOC-002_v2.0.0_Compiler_Backends_and_Runtime_Architecture_Guide |  | docs/architecture/compiler-backends-runtime.md | ir.py, runtime/axiom_rt.h, codegen_c.py, codegen_wasm.py, wasm_vm.py, codegen_x86_64.py, codegen_aarch64.py, codegen_gpu.py, merkle_cache.py, telemetry.py, cli.py, native/axiom_native.c |
| Fase D3 (Turno 3) | AX-DOC-003 | AX-DOC-003_v2.0.0_AI_First_DX_GBNF_and_InterAgent_MCP_Protocol_Spec |  | docs/protocols/ai-dx-gbnf-mcp-swarm.md | mcp_server.py, graph_workspace.py, gbnf_gen.py, step_checker.py, infer_bridge.py, query_index.py, swarm.py, net_swarm.py, ucan.py, registry.py, replay.py, lsp_server.py, lens.py |
| Fase D4 (Turno 4) | AX-DOC-004 | AX-DOC-004_v2.0.0_OpenSource_Release_Verification_and_Operations_Playbook |  | docs/operations/release-and-evals-playbook.md & RELEASE_NOTES_v2.0.0.md | Makefile, Dockerfile, pyproject.toml, setup.py, MANIFEST.in, mkdocs.yml, .github/workflows/*.yml, evals/run_evals.py, evals/run_live_llm_evals.py, tests/test_*.py, RELEASE_CHECKLIST_v2.0.0.md |

# 3. Detalhamento Estrutural Completo por Fase
## 3.1. Fase D1 — AXIOM-0 Language Reference Manual (AX-DOC-001)
- Código do Documento no Drive: AX-DOC-001_v2.0.0_AXIOM0_Language_Reference_Manual
- Pasta Destino no Drive: 02_Especificacoes_Tecnicas
- Sumário Detalhado (Capítulos e Subseções):
- Chapter 1: Scope, Computational Model & Epistemic Architecture
- 1.1. Flat Linear SSA, Single-Assignment Invariants & Absence of Exceptions/Nulls/Implicit Mutation
- 1.2. Separation of Contract (SPEC + BUDGET + CAPS) from Mechanics (BODY)
- 1.3. Verification Assurance Boundary: Wave 1 Internal Formal Proofs vs. Wave 2 External Validation
- Chapter 2: Lexical Rules & Complete Formal LL(1) Grammar
- 2.1. Character Encoding (Strict UTF-8), Whitespace, Comments & Forbidden Injection Tokens (;, /*, */, Backslashes)
- 2.2. Module Header (!AXIOM v0.1 <profile>) & Top-Level Declarations (@import, @type, @cap, @extern, @infer, ?hole, @node, @fill, @equiv)
- 2.3. Complete Normative EBNF / GBNF Grammar Productions (Synchronized with spec/axiom0_v0.1.gbnf)
- Chapter 3: Type System & Algebraic Data Model
- 3.1. Scalar Primitives (Int64, Bool, UInt8, UInt32, UInt64, Float32, Float64) & Representation Widths
- 3.2. Exact Fixed-Point Types (Decimal default scale 4 and Decimal<S> for S in 0..6)
- 3.3. Refinement Types (@type #Name, BASE:, RULE: Predicate Injection into SMT PRE/POST)
- 3.4. Algebraic Data Types: Product Record[...], Tagged Union[...], Enum[...] & Exhaustive MATCH Rules
- 3.5. Arena-Scoped Composite & Handle Types (Str, Bytes, List/Slice, Map, Stream, Task, Persist)
- Chapter 4: Domain Profiles & @multitheory Composition
- 4.1. Profile Isolation Rules (PROFILE_ISOLATION_CHECK) across @core, @edge, @verified, @systems, @tensor, @finance, @stochastic, and @async
- 4.2. Multi-Theory Modules (!AXIOM v0.1 @multitheory), Explicit DOMAIN: Clauses & Deterministic Domain Inference (effective_domain)
- 4.3. Total Cross-Domain Conversion Opcodes (BV_TO_INT, INT_TO_DEC, DEC_TO_FLOAT) & Overflow Semantics
- Chapter 5: Complete Instruction Set Reference (L1 Mnemonics & L2 Hex Opcodes 0xE000..0xE063)
- 5.1. Master Opcode Specification Table (Hex ID, <AX_*> Token, L1 Syntax, Input/Output Types, Profile Scope, Static Checks, Runtime Error Codes)
- 5.2. Value, Arithmetic, Bitwise, Float & Decimal Instructions (CONST, VAL, ADD..GT, BAND..SHR, FADD..FABS, DADD..DDIV, STATE_DELTA)
- 5.3. Algebraic Construction, Projection & FBIP Linear Update (CONSTRUCT, PROJECT, UPDATE_LINEAR)
- 5.4. Total Control Flow & Fuel-Bounded Iteration/Recursion (GUARD, MATCH, LOOP [...] WHILE (...) STEP [...] YIELD ..., Self-CALL, RET)
- 5.5. Higher-Order Pure Collection Operators (MAP, PAR_MAP, FILTER, FOLD in Affine/Threshold Mode and #node Operator Mode)
- 5.6. Total String & Byte-View Instructions (LEN, SLICE, CONCAT, FIND, PARSE_INT, BYTES_VIEW)
- 5.7. Structured @async Concurrency, Bounded Streams & Transactional Persistence (SPAWN, AWAIT, CHAN_NEW, SEND, RECV, PERSIST_LOAD, PERSIST_STORE, PERSIST_DELTA)
- Chapter 6: Specifications (SPEC), Resource Envelopes (BUDGET), ProofTier & Symbolic Synthesis (?c_)
- 6.1. Preconditions (PRE:), Postconditions (POST:), Inductive Loop Invariants (INV:) & Mandatory Concrete TEST: Vectors
- 6.2. Resource Budgets (Latency, Mem, Calls, Steps, Tasks, Queue, Persist, Tokens) — Static vs. Runtime Enforcement
- 6.3. Verification Tiers (SMT_PROVED, FUZZ_100K, RUNTIME_CHECKED) & Differential Equivalence (@equiv #old #new)
- 6.4. Symbolic Constant Holes (?c_<ident>) & CEGIS Synthesis Semantics (EXISTS ?c FORALL inputs)
- Chapter 7: Capability Security (@cap) & Epistemic Taint Isolation (@infer, @extern, GATE)
- 7.1. Capability Declarations (ALLOW: / DENY:), Explicit CAPS: Grants & Transitive Callee Containment
- 7.2. Neural Cognitive Nodes (@infer: <Origin:Model, Conf>=p>, MODEL:, PROMPT:, VERIFY:, FALLBACK:)
- 7.3. Foreign Function Bindings (@extern: CAP:, OP:, ABI: C|WASI, SYMBOL:, Mandatory OUT: <Type><Origin:External>)
- 7.4. Transitive Taint Propagation Lattice & Mandatory GATE Promotion Barriers (Scalar & Multi-Field #Record Gates)
- 7.5. Complete Annotated Executable Programs across Domains
- Chapter 8: Known Language Limitations & Decidability Boundaries (v2.0.0 GA)
- 8.1. Non-Linear Integer Arithmetic (w * h) Fail-Closed Behavior under SMT_PROVED
- 8.2. Expression Grammar Restrictions, String Escape Hygiene & Fixed Nesting Rules
- 8.3. Differences Between Full Language Grammar (axiomc) and Standalone Subset (axiom-native)
- Verificação de Aderência ao Código Real: Conferência cruzada integral com axiomc/ast_nodes.py, axiomc/lexer_parser.py, axiomc/static_analyzer.py, axiomc/smt_verifier.py, axiomc/multi_theory.py, axiomc/synth.py, axiomc/ir.py e spec/axiom0_v0.1.gbnf.
- Critérios Objetivos de Aceite (DoD — Fase D1):
- 100% dos opcodes (0xE000..0xE063), tipos, perfis e declarações documentados em Inglês técnico sem omissões;
- Exemplos de código completos e compatíveis com axiom check;
- Capítulo 8 detalhando honestamente todas as fronteiras de decidibilidade e restrições sintáticas.
## 3.2. Fase D2 — Compiler, Backends & Runtime Architecture Guide (AX-DOC-002)
- Código do Documento no Drive: AX-DOC-002_v2.0.0_Compiler_Backends_and_Runtime_Architecture_Guide
- Pasta Destino no Drive: 02_Especificacoes_Tecnicas
- Sumário Detalhado (Capítulos e Subseções):
- Chapter 1: Compiler Architecture & Dual-Implementation Matrix
- 1.1. Modular Pipeline Overview: Lexer/Parser -> Static Boundary Analyzer -> Multi-Theory Formal Verifier -> Canonical IR -> Multi-Backend Codegen
- 1.2. Reference Toolchain (axiomc Python + Z3/HiGHS + GCC) vs. Autonomous Single-Binary Compiler (native/axiom_native.c, 80,360 B stripped, zero Python/GCC)
- 1.3. Exact Feature & Capacity Comparison Table (axiomc vs. axiom-native 2.0.0)
- Chapter 2: Tri-Layer Isomorphic IR (L0 v2, L1, L2) & Merkle Content Addressing
- 2.1. Canonical Normal Form Desugaring (VAL a + b -> ADD [a, b]), Commutative Argument Ordering & De Bruijn Alpha-Normalization ($I0..$Ik, $R0..$Rm)
- 2.2. Capsule Merkle Digest (#h_<12hex>) Payload Specification & Cross-Implementation Bit-for-Bit Parity (ir.py === ax_compute_node_hash)
- 2.3. Pure Binary L0 v2 (AX0\x02) Wire Specification: 40-Byte Header (Magic + Big-Endian Length + 256-Bit SHA-256), Varint Sections, IEEE-754 Binary TEST: Vectors & uint16 Opcode Stream
- 2.4. Bidirectional L2 Token Stream Codec (encode_l2_stream / decode_l2_stream) & O(1) Disk/Memory Compilation Cache (AxiomMerkleCache)
- Chapter 3: Formal Verification Internals
- 3.1. Static Boundary Passes: SSA Dominance, Type/Field Validation, MATCH Exhaustiveness, DAG Acyclicity, Capability Containment, Taint Isolation & Structured Concurrency
- 3.2. QF_LIA Verification via z3.Solver() & SciPy HiGHS MILP Fallback, Including Exact Linear Euclidean Division Axioms & .smt2 Generation
- 3.3. Bit-Blasted QF_BV Solver (@systems), Directed-Rounding IEEE-754 Interval Branch-and-Bound (@tensor) & Scaled Fixed-Point Lowering (@finance)
- 3.4. Pure-C11 Interval Propagation & Division-by-Zero Verifier inside axiom-native (NATIVE_FORMAL_INTERVAL_CHECK, NATIVE_FORMAL_DIV_ZERO_CHECK)
- Chapter 4: Zero-GC Arena Runtime (runtime/axiom_rt.h) & FBIP Memory Architecture
- 4.1. 64-Byte Aligned Linear Arena (ax_arena_t), Bump Allocation, Budget Trapping (AX_ERR_MEM_BUDGET_EXCEEDED) & O(1) Epilogue Reset
- 4.2. Static SSA Last-Use Liveness (compute_ssa_last_uses) & Functional-But-In-Place Mutation (ax_slice_update_inplace vs. ax_slice_update_cow)
- 4.3. Polymorphic Structured Output Buffer (ax_struct_out_t), Strict UTF-8 Validator (ax_utf8_validate), ax_bytes_t & Arena Hash/Linear Map (ax_map_t)
- 4.4. POSIX pthreads Trampolines with Early-Exit Structured Join Cleanup, Bounded Ring-Buffer Streams (ax_stream_t) & Atomic Shadow-Log Persistence (ax_persist_region_t + ax_tx_log_t)
- Chapter 5: Code Generation Backends (c11, wasm, x86_64, aarch64, wgsl, cuda)
- 5.1. AST-Whitelisted C11/SIMD Codegen (codegen_c.py): Metacharacter Prevention, Checked Overflow Intrinsics & __int128 Decimal Helpers
- 5.2. W3C WebAssembly 1.0 Binary Encoder (codegen_wasm.py) & Sandboxed Interpreter (wasm_vm.py): Linear Memory Header Map [0..127], Capability-Scoped Imports, .wat & WASI .wit
- 5.3. Direct Linux x86-64 ELF64 Machine-Code Emitter (codegen_x86_64.py & ax_emit_x86_64_elf): 0x400078 _start, SysV AMD64 ABI, Hardware jo Overflow & r12 Fuel Register
- 5.4. Direct Linux AArch64 (ARM64) ELF64 Machine-Code Emitter (codegen_aarch64.py & ax_emit_aarch64_elf): EM_AARCH64 = 183, 32-Bit ARMv8-A Encodings, AAPCS64 Frames, x19 Fuel & SVC #0
- 5.5. Data-Parallel GPU Compute Kernels (codegen_gpu.py & ax_emit_gpu_direct): WebGPU WGSL (@compute @workgroup_size(64)) & NVIDIA CUDA (extern "C" __global__) with Per-Thread Fuel & Div0 Guards
- Chapter 6: Complete CLI (axiom) & Autonomous Compiler (axiom-native 2.0.0) Manual
- 6.1. Complete Reference of All axiom Subcommands, Arguments, Environment Variables (AXIOM_REGISTRY_DIR) & Exit Statuses
- 6.2. Complete Reference of axiom-native Standalone Binary Commands & Workflows
- Chapter 7: Machine-Native Diagnostics, Telemetry & Error Codes
- 7.1. !AXIOM-DELTA v0.2 Diagnostic Specification (WITNESS:, Backward SSA FAULT_SLICE:, PINNED_TEST:, REPAIR_HOLE:)
- 7.2. !AXIOM-TELEMETRY v0.1 & Cold-Path Zero-Overhead !AXIOM-TRAP-TRACE v0.1 (C11 & Wasm Parity)
- 7.3. Complete Normative Table of Tags (0..3) and Error Codes (1001..1021)
- Chapter 8: Known Backend & Runtime Limitations (v2.0.0 GA)
- 8.1. axiom-native Static Table Bounds (MAX_NODES=16, MAX_PARAMS=8, MAX_INSTRS=128, MAX_TESTS=16) and Unsupported Constructs (@import, @infer, @async pthreads)
- 8.2. Direct ELF64 (x86_64 / aarch64) 6-Scalar-Parameter Ceiling & Silicon Execution Validation Scope (readelf vs. Physical ARM64 Host)
- 8.3. ax_struct_out_t Fixed Marshaling Capacity (16 int64_t Slots + 512-Byte String Buffer) and AX_TX_MAX_WRITES = 128
- Verificação de Aderência ao Código Real: Conferência direta contra axiomc/ir.py, runtime/axiom_rt.h, axiomc/codegen_*.py, axiomc/wasm_vm.py, axiomc/merkle_cache.py, axiomc/telemetry.py, axiomc/cli.py e native/axiom_native.c.
- Critérios Objetivos de Aceite (DoD — Fase D2):
- Layouts binários (AX0\x02, offsets Wasm 0..128, headers ELF64, structs C11) documentados ao nível de byte;
- Tabela completa de códigos de erro 1001..1021 e todos os subcomandos da CLI;
- Matriz honesta comparando axiomc vs. axiom-native 2.0.0 e status de validação em hardware de cada um dos 6 backends.
## 3.3. Fase D3 — AI-First DX, GBNF & Inter-Agent MCP Protocol Specification (AX-DOC-003)
- Código do Documento no Drive: AX-DOC-003_v2.0.0_AI_First_DX_GBNF_and_InterAgent_MCP_Protocol_Spec
- Pasta Destino no Drive: 02_Especificacoes_Tecnicas
- Sumário Detalhado (Capítulos e Subseções):
- Chapter 1: AI-Native Developer Experience (DX) Architecture
- 1.1. Cognitive Bootloading (!AXIOM-PRIMER, 289 BPE Sub-Tokens) & Repository Manifests (llms.txt, AGENTS.md)
- 1.2. Low-Token Semantic Capsule Discovery (axiom query: Alpha-Equivalent Deduplication & ~20-Token Cards)
- 1.3. Stateful Graph Interaction vs. Anthropocentric Full-File Regeneration
- Chapter 2: Persistent Model Context Protocol (axiom mcp) — Complete 22-Tool Specification
- 2.1. JSON-RPC 2.0 (protocolVersion: "2024-11-05") Lifecycle & Dual Stdio Framing (Newline-Delimited JSON & LSP-Style Content-Length:)
- 2.2. Embedded MCP Resources (axiom://primer, axiom://grammar)
- 2.3. Normative Schemas (Request Arguments, structuredContent Fields & isError Semantics) for All 22 Tools:
- Core Verification, Execution & Query: axiom_check, axiom_run, axiom_query, axiom_equiv, axiom_lens, axiom_transcode
- Multi-Backend Compilation: axiom_build_wasm, axiom_run_wasm, axiom_build_x86_64, axiom_build_aarch64, axiom_emit_gpu
- Constrained Decoding & Neuro-Symbolic Synthesis: axiom_scoped_gbnf, axiom_infer_gbnf, axiom_synth, axiom_step_check
- Live Transactional Graph Workspace: axiom_graph_open, axiom_graph_upsert, axiom_graph_impact, axiom_graph_commit
- Swarm, Registry & Deterministic Replay: axiom_swarm, axiom_pkg_publish, axiom_replay_verify
- Chapter 3: Live Transactional Semantic Graph Workspace (axiomc/graph_workspace.py)
- 3.1. In-Memory Merkle-DAG State Machine & Graph Merkle Root Computation
- 3.2. Surgical Single-Declaration Patching (~60 Tokens) & Change Classification (NEW_DECL, NO_OP_IDENTICAL, BODY_ONLY_CHANGE, CONTRACT_CHANGE)
- 3.3. Reverse-Dependency Impact Cone Re-Verification & O(1) Atomic Rollback on Contract Breach
- Chapter 4: Zero-Wildcard Operand-Typed & Taint-Aware Scoped GBNF (axiomc/gbnf_gen.py)
- 4.1. Elimination of the [^\n;]+ Wildcard: Exact Per-Opcode Operand Arity & Type Category Productions (int-atom, float-atom, str-atom, slice-atom, map-atom, stream-reg, task-reg)
- 4.2. Logit-Mask Epistemic Taint Isolation: verified-atom vs. any-atom Filtering on CALL, SPAWN, SEND, PERSIST_STORE, and PERSIST_DELTA
- 4.3. Dynamic Next-Register Locking (%k), Linear Task Await Tracking & Budget/Profile Opcode Gating
- 4.4. Automatic Schema-Derived JSON GBNF for Structured @infer (generate_return_gbnf for #Record, #Union, #Enum)
- Chapter 5: Incremental Step Verification & Early UNSAT Pruning (!AXIOM-STEP-PRUNE v0.1)
- 5.1. Partial SSA Prefix Evaluation Algorithm (check_partial_step)
- 5.2. Prune Verdicts (STEP_OK, PRUNE_SYNTAX, PRUNE_TAINT_OR_CAP, PRUNE_BUDGET_EXCEEDED, PRUNE_DIV_BY_ZERO, PRUNE_UNSAT_DEAD_BRANCH) & Next-Step Scoped GBNF Handoff
- 5.3. Reference Loop for Integrating llama.cpp / Outlines / vLLM with axiom_step_check
- Chapter 6: Zero-Trust Multi-Agent Swarm, !AXIOM-MSG, UCAN Delegation & Replay
- 6.1. Compositional Assume-Guarantee ?hole / @fill Orchestration & Minimal Zero-Trust Task Slices (extract_minimal_hole_slice_l1)
- 6.2. Binary Network Protocol !AXIOM-MSG v0.1: 44-Byte AXM1 Wire Header, Message Types (HELLO, DISPATCH_HOLE, SUBMIT_FILL, DELTA_REJECT, PULL_L0, PUSH_L0) & P2P Capsule Replication
- 6.3. Keyless Chained HMAC-SHA256 Macaroons (axucan1.): Monotonic Attenuation Invariants across caps, allow, deny, budget, target_holes, and exp
- 6.4. Content-Addressed Merkle Registry (@import #h_..., Proof-Before-Publish, Dual Hash Verification) & Offline .axtape.json Record/Replay
- 6.5. Real-Time LSP Server (axiom lsp) & Bidirectional Human Audit Projection (AXIOM Lens)
- Chapter 7: Known DX, GBNF & Distributed Protocol Limitations (v2.0.0 GA)
- 7.1. Scoped GBNF Line-Level Scope vs. Multi-Line Lookahead & External Tokenizer Alignment
- 7.2. Symmetric HMAC-SHA256 Macaroons vs. Asymmetric Ed25519 Public-Key UCANs & Plain TCP vs. mTLS/QUIC Transport
- 7.3. Wave 2 Live Constrained-Decoding Latency Profiling Requirements
- Verificação de Aderência ao Código Real: Conferência integral contra axiomc/mcp_server.py, axiomc/graph_workspace.py, axiomc/gbnf_gen.py, axiomc/step_checker.py, axiomc/infer_bridge.py, axiomc/query_index.py, axiomc/swarm.py, axiomc/net_swarm.py, axiomc/ucan.py, axiomc/registry.py, axiomc/replay.py, axiomc/lsp_server.py e axiomc/lens.py.
- Critérios Objetivos de Aceite (DoD — Fase D3):
- Especificação exata das 22 ferramentas MCP com todos os parâmetros JSON reais do código;
- Especificação completa das gramáticas GBNF tipadas, do protocolo binário AXM1 de 44 bytes e da cadeia axucan1.;
- Limitações criptográficas e de rede (HMAC simétrico vs. chave pública; TCP local vs. TLS) explicitadas sem ambiguidade.
## 3.4. Fase D4 — Open-Source Release, Packaging & Operations Playbook (AX-DOC-004)
- Código do Documento no Drive: AX-DOC-004_v2.0.0_OpenSource_Release_Verification_and_Operations_Playbook
- Pasta Destino no Drive: 01_Planejamento_e_Roadmap
- Sumário Detalhado (Capítulos e Subseções):
- Chapter 1: Reproducible Build & Installation Guide (Linux, macOS & Docker)
- 1.1. Toolchain Prerequisites, Optional [smt] / [docs] / [dev] Extras & Virtual Environment Setup
- 1.2. Building the Out-of-Tree PEP-427 Wheel (axiom0-2.0.0-py3-none-any.whl) & Verifying Bundled Resources (axiom_rt.h, axiom_native.c, AXIOM_PRIMER.txt, axiom0_v0.1.gbnf)
- 1.3. Compiling & Stripping the Standalone Zero-Toolchain Binary (make native-compiler -> axiom-native)
- 1.4. Reproducible Container Build & Execution (Dockerfile)
- Chapter 2: Quality Assurance, Sanitizer Hardening & Red-Team Audit Reproduction
- 2.1. Executing the Full 116-Test Suite (make test) & Targeted Phase/Red-Team Suites (make redteam)
- 2.2. Running AddressSanitizer, UndefinedBehaviorSanitizer, and LeakSanitizer Gates on Both axiom-native and Generated Standalone C11 ELFs (Including 1,000-Iteration Continuous Load Tests)
- 2.3. Repository Hygiene Audits: Zero-Warning -Werror Gate, 100% English-Only Source Audit & L0 v2 Bit-Flip Tamper Checks
- Chapter 3: Empirical Benchmark & Wave 2 External LLM Evaluation Protocol
- 3.1. Reproducing Wave 1 Deterministic CI Benchmarks (evals/run_evals.py 10-Task Suite & evals/run_live_llm_evals.py --backend simulated 25-Task Multi-Domain Suite)
- 3.2. Step-by-Step Guide to Running Wave 2 Live External Benchmarks:
- Local llama.cpp Server (--backend llamacpp --endpoint http://127.0.0.1:8080/completion) with Scoped GBNF Enforcement
- Local Ollama Runner (--backend ollama --model <tag>)
- OpenAI / Anthropic / vLLM Compatible Endpoints (--backend openai --endpoint <url> --model <id> + OPENAI_API_KEY)
- 3.3. Scientific Methodology & Reporting Checklist for Wave 2 Publications (Recording Exact Model Digests, Quantization, Context Window, BPE Tokenizer Used, Cold vs. Warm Latency, Raw pass@1 vs. Post-Delta pass@2, and Failure Taxonomy)
- Chapter 4: Git, GitHub Releases, PyPI & GitHub Pages Deployment Playbook
- 4.1. Extracting AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip, Initializing Clean Git History, Verifying .gitignore & Creating Annotated/Signed Tag v2.0.0
- 4.2. Configuring GitHub Repository Settings, Actions Permissions, Multi-OS CI (ci.yml), GitHub Pages MkDocs (docs.yml) & Automated Tag Release (release.yml)
- 4.3. Publishing axiom0 2.0.0 to TestPyPI and Production PyPI + Attaching Signed Release Assets (whl, sdist, axiom-native-linux-x86_64, SHA256SUMS)
- Chapter 5: Official GitHub Release Notes (AXIOM-0 v2.0.0 GA — Ready to Publish)
- 5.1. Complete Copy-Paste Markdown Release Notes for GitHub Tag v2.0.0 (Written with Strict Scientific Precision: Zero Hype, Exact Validated Capabilities, Wave 1 Internal Metrics vs. Wave 2 External Benchmark Invitation, Checksums & Quickstart)
- Chapter 6: Post-Release Governance, Vulnerability Handling & Wave 2 Roadmap
- 6.1. SECURITY.md Triage Workflow & Backwards-Compatibility Guarantees for AX0\x02 and @core Opcodes
- 6.2. Structured Roadmap for Wave 2 Community & Hardware Validation (Physical ARM64 Runners, GPU CI Runners, Public Multi-Model Leaderboard)
- Verificação de Aderência ao Código Real: Conferência direta contra Makefile, Dockerfile, pyproject.toml, setup.py, MANIFEST.in, mkdocs.yml, .github/workflows/ci.yml, .github/workflows/docs.yml, .github/workflows/release.yml, evals/run_evals.py, evals/run_live_llm_evals.py e RELEASE_CHECKLIST_v2.0.0.md.
- Critérios Objetivos de Aceite (DoD — Fase D4):
- 100% dos comandos make, python3, gcc, docker, git, gh e twine testáveis e fiéis aos arquivos reais do monorepo v2.0.0 GA;
- Protocolo experimental completo para execução honesta e auditável da Onda 2 com LLMs externos;
- Release Notes oficiais v2.0.0 GA prontas para colar no GitHub cumprindo rigorosamente a Regra de Ouro científica.
# 4. Protocolo de Execução Turno a Turno e Controle de Qualidade
Para garantir máxima densidade técnica e zero degradação ao longo da escrita:

- Execução Isolada (1 Fase = 1 Turno): Cada volume (AX-DOC-001 a AX-DOC-004) será criado como um Google Doc dedicado em sua respectiva pasta oficial no Google Drive e integralmente redigido em Inglês técnico naquele turno único, apenas após autorização explícita do usuário.
- Checklist de Revisão Pré-Entrega em Cada Turno:
- O texto está 100% em Inglês técnico, sem resumos, placeholders ou seções abreviadas?
- Todos os nomes de funções, flags, opcodes hexadecimais, códigos de erro e schemas batem com o snapshot AX-V2-001B (v2.0.0 GA)?
- A Regra de Ouro científica foi respeitada (zero marketing, distinção explícita entre validação interna Onda 1 e validação externa pendente Onda 2, mais capítulo de limitações reais)?
- O artefato foi salvo na pasta correta do Drive e catalogado na Tabela Mestre de AX-GOV-001?
- Gatilho de Início: Execução aguardando aprovação formal do plano (ok para iniciar a Fase D1 — AX-DOC-001).
