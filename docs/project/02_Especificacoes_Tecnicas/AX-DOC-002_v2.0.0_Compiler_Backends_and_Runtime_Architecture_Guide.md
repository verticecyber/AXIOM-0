<!-- Exported from Google Drive: AX-DOC-002_v2.0.0_Compiler_Backends_and_Runtime_Architecture_Guide | modified 2026-12-13T14:21:41.263Z | text export, formatting simplified -->

QUARANTINED PRE-RELEASE — REMEDIATION NOTICE (AX-GOV-001 v5.7 / AX-PLAN-001 v5.3 Gate 19.5)Status Rebaixado: O selo anterior FROZEN (BASELINE v2.0.0 GA) está REVOGADO e substituído por QUARANTINED PRE-RELEASE.Aviso de Métricas Revogadas: As métricas e alegações herdadas da baseline interna v2.0.0 presentes neste documento — incluindo 116/116 testes, 0 ASan, 130+ fuzz, formato textual L2 e paridade nativa completa — estão formalmente revogadas conforme AX-GOV-001 até a conclusão do ciclo de remediação (Fases 17–25, Gate 19.5) e a reescrita final na Fase 25. Não utilizar este documento como referência de produção ou evidência de GA.

# AX-DOC-002: AXIOM-0 Compiler, Backends & Runtime Architecture Guide (v2.0.0 GA)
# Audit & Provenance Metadata
| Field | Specification |
| --- | --- |
| Artifact ID | AX-DOC-002 |
| Version | v2.0.0 (Official Architecture, Backends & Runtime Guide — Phase D2) |
| Date | 12/12/2026 |
| Status | QUARANTINED PRE-RELEASE (Revogado conforme AX-GOV-001 até reescrita final na Fase 25) |
| Repository Target Path | docs/architecture/compiler-backends-runtime.md |
| Predecessor Artifacts & Source Baseline | AX-GOV-001 (v4.7), AX-PLAN-002 (v1.0), AX-DOC-001 (v2.0.0), AX-V2-001, AX-V2-001A (v2.0.0 GA Monorepo), AX-V2-001B (120-File Plaintext Snapshot) |
| Audited Compiler Source Modules | axiomc/ir.py, runtime/axiom_rt.h, axiomc/codegen_c.py, axiomc/codegen_wasm.py, axiomc/wasm_vm.py, axiomc/codegen_x86_64.py, axiomc/codegen_aarch64.py, axiomc/codegen_gpu.py, axiomc/merkle_cache.py, axiomc/telemetry.py, axiomc/cli.py, native/axiom_native.c |
| Validation Evidence | 116/116 automated tests passing in 142.46s (0 warnings -Werror, 0 ASan/UBSan/LSan leaks); axiom-native 2.0.0 (80,360 bytes stripped, 1.784 ms cold startup, bit-for-bit #h_... Merkle parity with axiomc); 25/25 deterministic multi-domain harness tasks (AX-EVAL-002) |
| Changelog (v2.0.0) | Initial publication of the complete compiler, IR (L0 v2 AX0\x02), Zero-GC Arena runtime (axiom_rt.h), six-backend codegen (c11, wasm, x86_64, aarch64, wgsl, cuda), CLI/axiom-native manual, !AXIOM-DELTA v0.2 / !AXIOM-TRAP-TRACE v0.1 diagnostics, and explicit backend/ABI implementation limits. |

# Chapter 1: Compiler Architecture & Dual-Implementation Matrix
AXIOM-0 v2.0.0 GA provides two interoperable compiler implementations sharing an identical canonical Merkle hash algorithm (#h_<12hex>), identical L0 v2 (AX0\x02) wire framing, and identical runtime error codes (1001..1021):

- axiomc (Full Reference Toolchain — Python 3.10+ / Z3 / SciPy HiGHS / GCC): Implements 100% of the AXIOM-0 v2.0.0 GA specification, including full multi-theory SMT verification, CEGIS ?c_ synthesis, algebraic Arena ABI, @async POSIX pthreads/streams/persistence, @infer neural bridges, @extern C/WASI FFI, Merkle Package Registry, !AXIOM-MSG network Swarm, deterministic .axtape.json replay, LSP, and the 22-tool persistent axiom mcp daemon.
- axiom-native 2.0.0 (Autonomous Zero-Toolchain Single-Binary Compiler — Pure C11): Compiled from native/axiom_native.c (axiomc/data/axiom_native.c in PEP-427 wheels) into a single stripped 80,360-byte (78.48 KB) native executable with 1.784 ms cold startup and zero runtime dependencies on Python, Z3, SciPy, GCC, as, or ld. Designed for air-gapped sandboxes, edge nodes, and embedded agent containers.
## 1.1. End-to-End Verification & Codegen Pipeline
Every build or execution request in axiomc passes through five sequential fail-closed stages. No target code is emitted or executed unless Stages 1–3 succeed completely:

[L1 .ax / L0 v1 / L0 v2 / L2 Stream]
        │
        ▼
Stage 1: Strict LL(1) Lexer & Parser (axiomc/lexer_parser.py | ax_parse_source)
        │  Enforces UTF-8 hygiene, blocks 56 C11 keywords & metacharacters (; /* */ \ ')
        ▼
Stage 2: Static Boundary & Taint Analyzer (axiomc/static_analyzer.py)
        │  Enforces SSA dominance, profile isolation, MATCH exhaustiveness, DAG acyclicity,
        │  capability containment (ALLOW/DENY), transitive epistemic taint, & @async linearity
        ▼
Stage 3: Multi-Theory Formal Verifier (axiomc/smt_verifier.py + multi_theory.py | ax_verify_program)
        │  1. Concrete anti-reward-hacking TEST: vector evaluation
        │  2. ProofTier dispatch: SMT_PROVED (QF_LIA / QF_BV / Interval-IEEE754) | FUZZ_100K | RUNTIME_CHECKED
        │  3. Emits !AXIOM-DELTA v0.2 (WITNESS + FAULT_SLICE + PINNED_TEST + REPAIR_HOLE) on failure
        ▼
Stage 4: Canonical Normal Form & Merkle Cache Lookup (axiomc/ir.py + merkle_cache.py)
        │  Desugars VAL, sorts commutative operands, De Bruijn normalizes ($I0.., $R0..),
        │  computes #h_<12hex> and program key ax_<16hex> (O(1) RAM/Disk .so hit in ~1.45 ms)
        ▼
Stage 5: Multi-Backend Target Emission
        ├── c11     : AST-whitelisted Zero-GC C11 + SIMD + pthreads (codegen_c.py + axiom_rt.h)
        ├── wasm    : W3C WebAssembly 1.0 (.wasm) + .wat + WASI .wit + AxiomWasmVM (codegen_wasm.py)
        ├── x86_64  : Direct freestanding Linux x86-64 ELF64 machine code at 0x400078 (codegen_x86_64.py)
        ├── aarch64 : Direct freestanding Linux ARM64 ELF64 (EM_AARCH64=183) at 0x400078 (codegen_aarch64.py)
        ├── wgsl    : WebGPU Shading Language (@compute @workgroup_size(64)) (codegen_gpu.py)
        └── cuda    : NVIDIA CUDA C++ (extern "C" __global__ void) (codegen_gpu.py)
## 1.2. Wave 1 Internal Validation vs. Wave 2 External Validation Boundary
| Subsystem / Backend | Wave 1: Validated Internal Baseline (v2.0.0 GA) | Wave 2: Pending Independent External Validation |
| --- | --- | --- |
| c11 + axiom_rt.h | Compiled with gcc -std=c11 -O3 -Wall -Wextra -Werror and tested under -fsanitize=address,undefined (ASan/UBSan/LSan) across 116/116 tests + 1,000-iteration @async pthread stress runs with 0 leaks. | Cross-compiler validation under clang-18, musl-gcc static linking, Windows MSVC/MinGW, and macOS Apple Silicon clang. |
| wasm + AxiomWasmVM | Binary .wasm magic/section validation, fail-closed import isolation (WasmCapabilityDeniedError), and bit-for-bit execution parity against C11 in AxiomWasmVM. | Execution and throughput benchmarking inside external production Wasm/WASI runtimes (wasmtime, wasmer, V8, browser WebAssembly engines). |
| x86_64 Direct ELF64 | Executed directly as freestanding Linux x86-64 binaries (0 libc) on x86-64 hosts; verified bit-for-bit parity across overflow (1005), div-by-zero (1006), shift-OOB (1015), guard (1001), and r12 fuel (1013) traps. | Execution across diverse Linux kernel security profiles (seccomp-bpf, SELinux) and hardware microarchitectures (AMD Zen 4/5, Intel Xeon). |
| aarch64 Direct ELF64 | Binary ELF64 header and program-header structural verification (readelf -h, EM_AARCH64 = 183, e_entry = 0x400078, 4-byte aligned ARMv8-A encodings) in both axiomc and axiom-native. | Native silicon execution on physical ARM64 Linux hosts (AWS Graviton, Ampere Altra, Apple M-series Linux VMs) and qemu-aarch64 user-mode emulation. |
| wgsl & cuda GPU Kernels | CUDA kernels functionally compiled and executed via a host C++ thread-grid emulation harness verifying per-thread div0 (1006), guard (1001), and fuel (1013) traps; WGSL compute shaders validated structurally. | Compilation with NVIDIA nvcc and execution on physical CUDA GPUs; WebGPU validation with naga / tint and execution on wgpu / Dawn GPU drivers. |
| axiom-native 2.0.0 | Verified 0 warnings -Werror, 0 ASan/UBSan defects, 80,360 B stripped size, 1.784 ms startup, 100% bit-for-bit #h_... Merkle parity and L0 v2 (AX0\x02) round-trip interoperability with Python axiomc. | Fuzzing of the C11 parser (ax_parse_source) under libFuzzer / AFL++ with 10M+ mutated .ax and .l0 inputs. |

## 1.3. Exact Feature & Capacity Matrix: axiomc vs. axiom-native 2.0.0
| Capability | axiomc (Python Reference Toolchain) | axiom-native 2.0.0 (Standalone C11 Binary) |
| --- | --- | --- |
| Runtime Dependencies | Python 3.10+, NumPy/SciPy/SymPy (+ optional z3-solver), gcc (for c11 target only) | Zero (libc/libm only; zero Python, zero Z3, zero external gcc/as/ld) |
| Capsule / AST Capacity | Unbounded (heap-allocated Python AST) | Static C11 bounds: MAX_NODES=16, MAX_PARAMS=8, MAX_INSTRS=128, MAX_TESTS=16, MAX_CAPS=8, MAX_LVARS=8, MAX_NAME=64, MAX_EXPR=256 |
| Supported Profiles | All 9 (@core, @edge, @stochastic, @verified, @systems, @tensor, @finance, @async, @multitheory) | @core, @edge, @verified, @systems, @finance, @tensor (scalar subset), @multitheory |
| Supported Opcodes | All 53 executable opcodes (0xE018..0xE063) | 22 core/bitwise/decimal/control opcodes (CONST, VAL, ADD, SUB, MUL, DIV, EQ, LT, GT, BAND, BOR, BXOR, BNOT, SHL, SHR, DADD, DSUB, DMUL, DDIV, GUARD, LOOP, CALL #node) |
| Formal Verification | Full QF_LIA (Z3/HiGHS), bit-blasted QF_BV, directed-rounding IEEE-754 Intervals, inductive LOOP INV:, FUZZ_100K, @equiv, CEGIS ?c_ | Pure-C11 forward interval propagation ([-10^12, 10^12]), NATIVE_FORMAL_DIV_ZERO_CHECK, NATIVE_FORMAL_INTERVAL_CHECK (POST: bounds with 0 TEST:s), BITVECTOR_SHIFT_CHECK, FUEL_BUDGET_CHECK, CAPABILITY_CHECK, concrete TEST: gate |
| De Bruijn Merkle Hash | compute_node_merkle_hash (#h_<12hex>) | ax_compute_node_hash (#h_<12hex>, 100% bit-for-bit identical on shared subset) |
| Binary L0 Formats | L0 v1 (AX0\x01) encode/decode + L0 v2 (AX0\x02) encode/decode + L2 stream encode/decode | L0 v1 (AX0\x01) encode + L0 v2 (AX0\x02) encode (transcode --v2, 100% readable by axiomc) |
| Codegen Targets | c11 (.so / standalone ELF), wasm (+ .wat/.wit), x86_64, aarch64, wgsl, cuda | Direct x86_64 ELF64, direct aarch64 ELF64, direct wasm 1.0, wgsl, cuda + built-in Zero-GC AST interpreter (axiom-native run) |
| AI-First DX Servers | axiom mcp (22 tools), axiom lsp, axiom query, axiom pkg, axiom record/replay | axiom-native primer, axiom-native check --json, axiom-native hash |

# Chapter 2: Tri-Layer Isomorphic IR (L0 v2, L1, L2) & Merkle Content Addressing
AXIOM-0 represents every program across three lossless, isomorphic layers implemented in axiomc/ir.py:

- L1 (Universal ASCII LL(1) Stream): Human- and LLM-readable .ax text format.
- L2 (Single-Token PUA Stream): Compact sequence of Private Use Area tokens (0xE000..0xE063, <AX_*>, <R0>..<R15>) eliminating multi-token keyword fragmentation.
- L0 (Cryptographic Merkle-DAG Binary): Tamper-evident binary serialization in two versions: legacy canonical-text envelope L0 v1 (AX0\x01) and pure-binary De Bruijn graph L0 v2 (AX0\x02).
## 2.1. Canonical Normal Form & De Bruijn Alpha-Normalization
Before computing a capsule's Merkle hash (compute_node_merkle_hash in axiomc/ir.py and ax_compute_node_hash in native/axiom_native.c), the compiler normalizes the capsule AST so superficial stylistic differences produce the exact same digest:

- VAL Desugaring (_desugar_val_to_canonical_ops):
- Integer constant VAL 42 is rewritten to CONST 42.
- Compound linear expressions VAL a + b, VAL a - b, and VAL a * b (including nested binary trees, via temporary registers %_c0, %_c1, ... in Python) are lowered into explicit ADD [a, b], SUB [a, b], and MUL [a, b] instructions. Thus %0 = VAL x + y and %0 = ADD [x, y] produce identical L0 hashes.
- De Bruijn Positional Alpha-Normalization:
- Input parameter names are replaced in declaration order by $I0, $I1, ..., $I(k-1) (longest-identifier-first regex boundary substitution).
- SSA destination registers are replaced in instruction order by $R0, $R1, ..., $R(m-1).
- All internal whitespace is stripped. Renaming amount to val_x, #settle_tx to #other_name, or %3 to %9 leaves the capsule hash invariant.
- Commutative Operand Sorting:
- For every instruction whose opcode is in COMMUTATIVE_OPS = {"ADD", "MUL", "BAND", "BOR", "BXOR", "FADD", "FMUL", "DADD", "DMUL"}, the two normalized operands [p0, p1] are sorted lexicographically (if p0 > p1: swap(p0, p1)). Consequently, ADD [b, a] ([$I1,$I0]) canonicalizes to ADD([$I0,$I1]), matching ADD [a, b].
## 2.2. Capsule Merkle Digest (#h_<12hex>) Payload Specification
The exact UTF-8 byte string hashed by FIPS 180-4 SHA-256 to derive #h_<first_12_hex_chars> (48 bits / 6 raw bytes) is the pipe-delimited canonical record:tNODE|IN:,|OUT:<out_type>|CAPS:<sorted_caps>|BUDGET:,|DOMAIN:|TIER:|PRE:<c_pre0>;<c_pre1>|POST:<c_post0>|INV:<c_inv0>|TEST:[in0]=>exp0;[in1]=>exp1|BODY:();()|RET:<c_ret>


* `CAPS:` items are sorted lexicographically (`sorted(node.caps)`).
* `BUDGET:` key-constraint pairs are sorted lexicographically by key (`Calls<=1,Latency<=40ms,Mem<=16KB`).
* `DOMAIN:` is the explicit `node.domain` string or `""` when omitted.
* `TIER:` defaults to `"SMT_PROVED"` when omitted in `L1`.
* For `@fill` blocks in Zero-Trust Swarms, `compute_fill_merkle_hash` hashes `FILL|TARGET:<hole_name>|BODY:<canon_ops>|RET:<canon_ret>` to produce `#f_<12hex>`.

### 2.3. Pure Binary `L0 v2` (`AX0\x02`) Wire Specification (Byte-Level Layout)

Introduced in Phase 16 (`v2.0.0 GA`), `L0 v2` eliminates embedded `L1` ASCII keywords entirely, reducing multi-capsule graph size by `39.0%` to `40.7%` compared to `L0 v1` (`AX0\x01`) while preserving 100% lossless AST & Merkle round-trip across `encode_l0_v2_binary` / `decode_l0_v2_binary` and `axiom-native transcode --v2`.

#### 2.3.1. Outer 40-Byte Cryptographic Envelope (Shared by `AX0\x01` and `AX0\x02`)

| Byte Offset | Width | Encoding | Field Description |
| :---: | :---: | :--- | :--- |
| `0..3` | `4 B` | Raw ASCII + version byte | Magic header: `AX0\x02` (`0x41 0x58 0x30 0x02`) for `L0 v2` (or `AX0\x01` for legacy `L0 v1`). |
| `4..7` | `4 B` | Big-endian `uint32` (`>I`) | Exact byte length `L` of the binary payload following byte `39`. Decoders reject immediately if `40 + L != len(blob)`. |
| `8..39` | `32 B` | Raw 256-bit SHA-256 | `SHA-256(payload[0..L-1])`. Checked fail-closed **before** parsing any varint or UTF-8 field; a 1-bit flip anywhere in the payload raises `ValueError("L0v2 Merkle SHA-256 integrity mismatch")`. |
| `40..40+L-1` | `L B` | Binary `L0 v2` sections | Structured binary payload specified below. |

#### 2.3.2. `L0 v2` Primitive Encodings & Payload Sections

* **Unsigned Varint (`uvar`):** Base-128 little-endian ULEB128 (`7` payload bits per byte, MSB `0x80` continuation bit).
* **Length-Prefixed String (`str`):** `uvar(byte_len)` followed by `byte_len` raw UTF-8 bytes.
* **Profile ID (`u8`):** `0=@core`, `1=@edge`, `2=@stochastic`, `3=@verified`, `4=@systems`, `5=@tensor`, `6=@finance`, `7=@async`, `8=@multitheory`. (For optional capsule `DOMAIN:`, `0 = None`, `1..9 = profile_id + 1`).
* **ProofTier ID (`u8`):** `0=SMT_PROVED`, `1=FUZZ_100K`, `2=RUNTIME_CHECKED`.

The payload (`offset 40`) consists of 10 sequential sections:

1. **Module Header (`2 B`):** `u8 version_id` (`0x01` for `v0.1`) + `u8 profile_id` (`0..8`).
2. **Imports Section:** `uvar(count)` followed by `(str(merkle_ref), str(alias_or_empty))` per `@import`.
3. **Types Section:** `uvar(count)` followed by `(str(name), str(base), uvar(n_rules), str(rule_0)...)` per `@type`.
4. **Capabilities Section:** `uvar(count)` followed by `(str(name), str_list(allow), str_list(deny))` per `@cap`.
5. **Externs Section:** `uvar(count)` followed by `(str(name), str(cap), str(op), u8 abi [0=C, 1=WASI], str(symbol), params, str(out_type), budget)` per `@extern`.
6. **Infers Section:** `uvar(count)` followed by `(str(name), params, str(out_type), float64_le min_conf, str(model_selector), budget, str(prompt), str(verify), str(fallback))` per `@infer`.
7. **Holes Section:** `uvar(count)` followed by `(str(name), params, str(out_type), str_list(caps), budget, u8 domain_tag, u8 tier_id, spec_block)` per `?hole`.
8. **Nodes Section:** `uvar(count)` followed by:
   * **`6 B` Embedded Binary Merkle Digest:** Raw 6 bytes of `#h_<12hex>` (`bytes.fromhex(nh[3:])`). On decode, `decode_l0_v2_binary` recomputes `compute_node_merkle_hash(nd)` and aborts on any mismatch;
   * `str(name)`, `params`, `str(out_type)`, `str_list(caps)`, `budget`, `u8 domain_tag`, `u8 tier_id`;
   * **Binary `spec_block`:** `str_list(pre)`, `str_list(post)`, `str_list(inv)`, `uvar(n_tests)`, where each `TestVector` encodes `uvar(n_inputs)` followed by tagged 9-byte numbers (`0x00 + int64_le` for integers, `0x01 + float64_le` for decimals/floats) and a 9-byte tagged `expected` value;
   * **Binary `body_block`:** `uvar(n_instrs)`, where each instruction encodes:
     * Register tag: `0x00 + uvar(reg_idx)` for numeric registers `%0, %1, ...` (`2 bytes` total for `%0..%127`), or `0x01 + str(reg_name)` for named registers;
     * Opcode: Big-endian `uint16` (`>H`) `L2` hex code (`0xE018..0xE063`);
     * Operands: `str(args)`;
   * Trailing `str(ret_expr)`.
9. **Fills Section:** `uvar(count)` followed by `(str(hole_name), str(agent_meta), body_block)` per `@fill`.
10. **Equivs Section:** `uvar(count)` followed by `(str(node_a), str(node_b))` per `@equiv`.

### 2.4. Bidirectional `L2` Codec & O(1) Compilation Cache (`AxiomMerkleCache`)

* **`encode_l2_stream` / `decode_l2_stream` (`axiomc/ir.py`):** Serializes any `NodeDecl` into a flat token array starting with `<AX_NODE> #h_<12hex> <AX_IN> $I0:Type ... <AX_BODY> (<Ri> <AX_OP> <norm_args>)+ <AX_RET> <ret>` plus its raw big-endian `uint16` opcode byte stream. `decode_l2_stream(..., verify_merkle=True)` reconstructs the full `NodeDecl` (recovering `CAPS`, `BUDGET`, `DOMAIN`, `TIER`, `SPEC`/`TEST:`, and `BODY`) and verifies that the reconstructed AST hashes back to the declared `#h_<12hex>` header token.
* **`AxiomMerkleCache` (`axiomc/merkle_cache.py`):** Computes a whole-program Merkle cache key `ax_<16hex>` (`compute_program_merkle_key`) incorporating:
  * Module version, profile, and `force_cow` flag (`AX_CACHE_V2000|...`);
  * Sorted `@type`, `@cap`, `@extern`, `@infer`, `?hole` declarations;
  * Each `@node`'s alpha-normalized `#h_<12hex>` digest and each `@fill`'s `#f_<12hex>` digest;
  * The first 12 hex characters of `SHA-256(runtime/axiom_rt.h)` (automatically invalidating cached `.so` artifacts whenever the C11 runtime header changes).
  * **Two-Level O(1) Lookup:** Checks in-process `self._loaded_libs[ck]` (`ctypes.CDLL` handle in RAM, `< 0.1 ms`), then on-disk `{cache_dir}/{ck}.so` + `{ck}.json` (`~1.455 ms`), compiling via `gcc -std=c11 -O3 -march=native -Wall -Wextra -Werror -shared -fPIC` with atomic `os.replace(tmp_so, so_p)` only on a cold miss. Because capsule hashes are alpha-normalized, an agent invoking a renamed copy of an already-verified capsule hits the existing compiled `.so` via its Merkle symbol export `ax_invoke_ext_h_<12hex>` without invoking `gcc`.

## Chapter 3: Formal Verification Internals

### 3.1. Static Boundary Passes (`axiomc/static_analyzer.py`)

`analyze_program_static` executes in linear time over the AST before invoking any mathematical solver, checking 14 deterministic stages:
1. `MERKLE_IMPORT_UNRESOLVED`: Ensures all `@import #h_...` / `#pkg_...` directives were linked via `AxiomMerkleRegistry.link_program()` prior to verification.
2. `EXTERN_TAINT_MANDATORY`: Confirms every `@extern` declares `<Origin:External>` on `OUT:`.
3. `CALL_GRAPH_CYCLE_CHECK`: Depth-first Tarjan/stack cycle detector over `CALL` and `SPAWN` edges; rejects all multi-node cycles and rejects self-loops unless `BUDGET: [Steps<=N]` ($N \ge 1$) is present.
4. `CAPABILITY_CHECK`: Validates declared `@cap` references, `CAPS: []` purity, `DENY` precedence over `ALLOW`, and transitive callee capability containment (`callee.caps <= caller.caps`).
5. `PROFILE_ISOLATION_CHECK`: Blocks cross-theory types and opcodes outside their authorized domain profile (`effective_domain`).
6. `FUEL_BUDGET_CHECK` & `LOOP_SYNTAX_CHECK`: Enforces `1 <= Steps <= 1,000,000` and exact init/step state-variable parity on `LOOP`.
7. `BITVECTOR_SHIFT_CHECK`: Rejects constant shift counts outside `[0, bitwidth - 1]`.
8. `STRUCTURED_CONCURRENCY_CHECK`: Enforces `1 <= Tasks <= 64`, forbids recursive `SPAWN`, forbids double-`AWAIT`, and rejects any orphan `Task` un-awaited at `RET`.
9. `STREAM_BACKPRESSURE_CHECK`: Enforces `1 <= Queue <= 4096` and `1 <= CHAN_NEW capacity <= Queue`.
10. `PERSIST_REGION_CHECK`: Enforces `8 B <= Persist <= 1 MB`, opcode arity, and static slot bounds `[0, Persist/8 - 1]`.
11. `SSA_WELLFORMED_CHECK`: Rejects duplicate register definitions and use-before-definition references in instructions and `RET`.
12. `HIGHER_ORDER_NODE_CHECK` / `PURITY_CHECK` / `ARITY_CHECK`: Enforces `CAPS: []` and exact arity (`1` or `2`) on `#node` arguments to `MAP`, `PAR_MAP`, `FILTER`, and `FOLD`.
13. `TYPE_CHECK` & `MATCH_EXHAUSTIVENESS_CHECK`: Verifies exact `Record` field sets, valid `Union`/`Enum` variants, and exhaustive `MATCH` coverage.
14. `EPISTEMIC_TAINT_CHECK`, `EPISTEMIC_GATE_CHECK` & `BUDGET_ENVELOPE_CHECK`: Tracks transitive taint across all dataflow edges, validates `GATE` confidence clauses, and checks transitive `Calls` and `Latency` sums against `BUDGET:`.

### 3.2. `QF_LIA` Symbolic Execution, Euclidean Division Axioms & Solver Dispatch (`smt_verifier.py`)

For `@core`, `@edge`, `@verified`, `@stochastic`, `@finance`, and `@async` capsules under `TIER: SMT_PROVED`:

1. **Path-Splitting Symbolic Execution (`_symbolic_execute_node`):** Represents integer/decimal parameters as exact `sympy.Symbol(..., integer=True)` terms. `VAL max(a, b)`, `VAL min(a, b)`, and multi-arm `MATCH` split the symbolic state into disjoint `(env, assumptions)` paths. `GUARD (cond)` conjoins `cond` to subsequent path assumptions.
2. **Total Division & Exact Linear Euclidean Axiomatization:**
   * At every `DIV [num, den]` or `DDIV [num, den]`, the verifier first checks satisfiability of `assumptions /\ (den == 0)` (`SMT_TOTAL_DIV_CHECK`). Any satisfying assignment immediately rejects the capsule with a `DIV_BY_ZERO` witness.
   * When `den` is proven non-zero and is a positive integer constant $k > 0$ (or for `DMUL` where the divisor is the constant decimal scaling factor $10^S$), integer division $q = \lfloor \text{num} / k \rfloor$ is axiomatized **linearly** in `QF_LIA` without non-linear multiplication:
     * If `num >= 0` is proven (`assumptions /\ (num < 0)` is `UNSAT`): $k \cdot q \le \text{num} \land k \cdot q \ge \text{num} - (k - 1) \land q \ge 0$.
     * Otherwise (signed truncation toward zero): $k \cdot q \le \text{num} + (k - 1) \land k \cdot q \ge \text{num} - (k - 1)$.
3. **Dual `QF_LIA` Solver Backend & `.smt2` Export:**
   * **Primary (`z3-solver` when installed, `HAS_Z3 = True`):** Translates SymPy linear expressions to `z3.Int` AST nodes (`_sympy_to_z3`) with a `2000 ms` fail-closed timeout per obligation.
   * **Built-in Fallback (SciPy `HiGHS` MILP, `HAS_Z3 = False`):** Lowers linear inequalities into exact integer linear programs (`scipy.optimize.milp` with `integrality = 1`, handling `!=` disjunctions via recursive branch splitting in `_check_sat_with_disjunctions`). Any polynomial of total degree $> 1$ or non-decisive solver status raises `SMTUnknownError` (`SMT_UNKNOWN_FAIL_CLOSED`).
   * **Auditable Proof Scripts (`axiom smt2`):** `export_smtlib2` emits standard `(set-logic QF_LIA)` SMT-LIB2 scripts for independent verification in external solvers (Z3, cvc5, Yices).

### 3.3. Bit-Blasted `QF_BV` (`@systems`) & Directed-Rounding Intervals (`@tensor`)

* **`_BVSystem` (`axiomc/multi_theory.py`):** Bit-blasts every `W`-bit unsigned variable (`W in {8, 32, 64}`) into `W` binary `{0, 1}` MILP variables (`b[0]` LSB .. `b[W-1]` MSB). `BAND`, `BOR`, `BXOR`, `BNOT`, ripple-carry `ADD`, two's-complement `SUB`, constant `SHL`/`SHR`, bitwise equality, and unsigned lexicographic `<` (`bv_ult_bit`) are encoded as exact linear 0/1 constraints solved by HiGHS MILP, accompanied by `(set-logic QF_BV)` SMT-LIB2 export.
* **`verify_tensor_intervals` (`axiomc/multi_theory.py`):** Tightens parameter intervals `[lo, hi]` from `PRE:` and `GUARD` clauses, rejects any unbounded parameter (`SMT_INTERVAL_FINITENESS_CHECK`), subdivides the input box across 5 branch-and-bound bisection passes (up to $2^5 = 32$ sub-boxes along widest dimensions), and evaluates every sub-box using IEEE-754 **directed rounding** (`math.nextafter(x, -math.inf)` for lower bounds, `math.nextafter(x, +math.inf)` for upper bounds). If any `FDIV` denominator interval contains `0.0`, or any intermediate/output interval becomes non-finite or breaches `POST:`, verification rejects with a concrete floating-point counterexample.

### 3.4. Pure-C11 Interval & Div-by-Zero Verifier in `axiom-native 2.0.0`

To ensure `axiom-native` never accepts unsafe code when running without Python/Z3/SciPy, `ax_verify_program` (`native/axiom_native.c`) implements a built-in static abstract interpreter in pure C11:
* Initializes every parameter to `[-10^12, +10^12]` (or `[0, 2^W - 1]` under `@systems`) and narrows intervals from `PRE:` inequalities (`>=`, `<=`, `==`, `>`, `<`) and `GUARD` conditions.
* Propagates intervals forward through `CONST`, `VAL`, `ADD`/`DADD`, `SUB`/`DSUB`, bounded `MUL`/`DMUL`, `DIV`/`DDIV`, `BAND`, and `SHL`/`SHR` (using `__int128` for scaled decimals).
* Rejects unguarded division by zero (`NATIVE_FORMAL_DIV_ZERO_CHECK`) whenever a `DIV`/`DDIV` divisor interval straddles `0` (`a1_lo <= 0 && a1_hi >= 0`), rejects out-of-bounds bit shifts (`BITVECTOR_SHIFT_CHECK`), and rejects `POST:` bound violations on `OUT` (`NATIVE_FORMAL_INTERVAL_CHECK`)—even when a capsule declares **zero** `TEST:` vectors.

## Chapter 4: Zero-GC Arena Runtime (`runtime/axiom_rt.h`) & FBIP Memory Architecture

`runtime/axiom_rt.h` is a single-header, strict C11 runtime (`_POSIX_C_SOURCE 200809L`) with zero dynamic `malloc`/`free` calls.

### 4.1. 64-Byte Aligned Linear Arena (`ax_arena_t`)

Every generated C11 capsule entrypoint `ax_invoke_data_<node>` declares a cache-line-aligned static buffer sized directly from the capsule's `BUDGET: [Mem<=N]` (`default 65,536 B`, `minimum 64 B`):

```c
static AX_ALIGN64 uint8_t arena_buf[65536];
ax_arena_t arena;
ax_arena_init(&arena, arena_buf, 65536ULL, &local_tel);

- O(1) Bump Allocation (ax_arena_alloc): Rounds every requested allocation size up to the next 64-byte boundary (aligned = (size + 63ULL) & ~63ULL) so every slice, string, byte buffer, and map array is aligned for AVX2 / AVX-512 / NEON vector loads.
- Deterministic Budget Trapping: Guards against integer wrap (size > SIZE_MAX - 63ULL) and checks aligned > (a->capacity - a->offset). On exhaustion, sets a->overflowed = true, increments telemetry->budget_traps, and returns NULL, causing the caller instruction to return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0) (1004).
- O(1) Epilogue Reclamation (ax_arena_reset): Resets a->offset = 0 in a single store upon capsule return—zero GC pauses, zero heap fragmentation, and zero memory leaks.
## 4.2. Static SSA Liveness & Functional-But-In-Place (FBIP) Mutation
compute_ssa_last_uses(body, ret_expr) (axiomc/codegen_c.py) computes the highest instruction index referencing each SSA register (len(body) if referenced in RET). When lowering UPDATE_LINEAR, MAP, or PAR_MAP on a Slice register src_reg:

- In-Place Zero-Copy Path (is_lu == True): If src_reg was allocated in the current capsule (src_reg in owned_slices), is not referenced by any subsequent instruction or RET (last_uses[src_reg] <= idx), and force_cow is False, codegen emits ax_slice_update_inplace (or ax_simd_map_affine_i64(..., inplace=true)), mutating src.data in place (0 bytes allocated) and incrementing tel.fbip_inplace_hits.
- Safe Copy-on-Write Fallback (is_lu == False): If src_reg remains live later in the capsule (or is borrowed), codegen emits ax_slice_update_cow, allocating a fresh slice in ctx->arena, copying src.len * 8 bytes, applying the update, and incrementing tel.fbip_copy_fallbacks.
## 4.3. Core Runtime Data Structures & Polymorphic Output ABI (ax_struct_out_t)
| C11 Struct / Type | Exact Layout in runtime/axiom_rt.h | Purpose |
| --- | --- | --- |
| ax_res_t | { int32_t tag; int32_t err_code; int64_t val; } (16 B) | Universal scalar return envelope (tag: 0..3, err_code: 0 or 1001..1021, val: scalar result or error detail). |
| ax_str_t | { const uint8_t* ptr; size_t len; } (16 B) | Immutable UTF-8 validated string slice (ax_utf8_validate enforced at capsule entry). |
| ax_bytes_t | { uint8_t* data; size_t len; } (16 B) | Mutable-in-arena raw byte buffer (ax_bytes_view performs O(1) clamped pointer+length slicing). |
| ax_i64_slice_t | { int64_t* data; size_t len; } (16 B) | Arena-backed 64-bit integer array (List<Int64> / Slice). |
| ax_union_t | { int32_t tag; int32_t _pad; int64_t payload; } (16 B) | Tagged algebraic sum value (Union, Enum, and PARSE_INT result). |
| ax_map_t | { int64_t* keys; int64_t* vals; size_t len; size_t cap; } (32 B) | Arena-backed associative map (ax_map_put_inplace doubles capacity inside the Arena when full). |
| ax_struct_out_t | { int32_t kind; int32_t count; int64_fields[16]; size_t str_len; char str_buf[512]; } (664 B) | Zero-heap host marshaling buffer populated at RET for composite outputs (AX_VAL_STR=2, AX_VAL_BYTES=3, AX_VAL_RECORD=4, AX_VAL_UNION=5, AX_VAL_LIST=6, AX_VAL_MAP=7), decoded in Python by AxiomMerkleCache.invoke_node_structured. |
| ax_infer_res_t | { int64_t value; int32_t conf_bps; int32_t status; int32_t field_count; int32_t _pad; int64_t fields[8]; char str_buf[256]; } (344 B) | Structured neural @infer callback output carrying worst-token certainty in basis points (0..10000) and up to 8 record fields + 255-byte UTF-8 string. |

## 4.4. POSIX pthreads Trampolines, Bounded Streams & Shadow-Log Persistence
- Isolated Child Thread Frames (SPAWN / AWAIT): For each SPAWN #callee site, codegen_c.py emits a dedicated stack-allocated frame ax_spfrm_<node>_<idx>_t containing its own 64-byte-aligned arena_buf (capped between 4 KB and 16 KB from #callee's Mem budget), its own ax_telemetry_t child_tel, bridge callbacks, typed arguments, and ax_res_t res. The parent records &r_k in ax_open_tasks[64], and every return statement inside the parent body is rewritten to run ax_task_join_if_open over all active tasks prior to stack-frame exit.
- Bounded Ring-Buffer Streams (ax_stream_t): Allocates { int64_t* buf; size_t cap, head, tail, count; } inside the Arena. ax_stream_send traps with AX_ERR_BACKPRESSURE (1016) when count >= cap; ax_stream_recv traps with AX_ERR_STREAM_EMPTY (1017) when count == 0.
- Transactional Shadow Log (ax_persist_region_t + ax_tx_log_t): persist_slots_buf is emitted as static AX_ALIGN64 int64_t so state endures across calls, while ax_tx_log_t (AX_TX_MAX_WRITES = 128 staged (slot_idx, new_val) entries) lives on the stack. ax_persist_read scans tx_log backward from count down to 1 before reading pr->slots[slot], delivering exact read-your-own-writes isolation. On res.tag == AX_TAG_OK, ax_tx_commit flushes staged writes atomically; on any trap or GUARD/GATE rejection, ax_tx_rollback discards tx_log in O(1).
# Chapter 5: The Six Code Generation Backends
## 5.1. Backend 1: AST-Whitelisted C11 / SIMD (axiomc/codegen_c.py)
- Defense-in-Depth Expression Lowering: Even after AxiomLL1Parser hygiene checks, _compile_safe_c_expr and _compile_safe_c_float_expr re-parse every expression via Python's ast.parse(..., mode="eval") and traverse an explicit AST node whitelist (Constant, Name, UnaryOp, BinOp, BoolOp, Compare, and 2-arg max/min Call), mapping symbols strictly through a pre-bound safe_map dictionary. Raw string interpolation of user identifiers into C11 source is impossible (_c_ident strips non-alphanumerics and prefixes leading digits with id_).
- UB-Free Signed Arithmetic: Every inline +, -, *, and unary - lowers to ax_sadd_i64, ax_ssub_i64, ax_smul_i64, and ax_sneg_i64 (backed by GCC/Clang __builtin_*_overflow intrinsics and explicit INT64_MIN checks), setting bool ax_ovf and trapping cleanly with AX_ERR_ARITH_OVERFLOW (1005) rather than triggering C signed-overflow Undefined Behavior.
## 5.2. Backend 2: W3C WebAssembly 1.0, .wat, WASI .wit & AxiomWasmVM (codegen_wasm.py & wasm_vm.py)
generate_wasm_module encodes spec-compliant W3C WebAssembly 1.0 binary modules (\x00asm\x01\x00\x00\x00) with Sections 1 (Type), 2 (Import), 3 (Function), 5 (Bounded Linear Memory), 6 (Globals: $arena_ptr = mut i32 128, $arena_cap = const i32), 7 (Export: "memory" + all @node functions), and 10 (Code), plus human-readable .wat and WASI Component Model 0.2 .wit (package axiom:capsule@1.0.0;).
### Reserved WebAssembly Linear Memory Header Map (Offsets 0..127, ARENA_BASE = 128)
| Byte Offset | Type | Symbolic Constant | Runtime Contents |
| --- | --- | --- | --- |
| 0..3 | i32 | HDR_TAG | Outcome tag (0=OK, 1=ERR, 2=REJECTED, 3=ESCALATED) |
| 4..7 | i32 | HDR_ERR | Error code (0 or 1001..1021) |
| 8..15 | i64 | HDR_VAL | 64-bit return value (or IEEE-754 f64 bit pattern / error detail) |
| 16..19 | i32 | HDR_GUARD_CHECKS | Count of GUARD evaluations |
| 20..23 | i32 | HDR_GUARD_TRIPS | Count of tripped GUARD early exits |
| 24..27 | i32 | HDR_GATE_CHECKS | Count of epistemic GATE evaluations |
| 28..31 | i32 | HDR_GATE_TRIPS | Count of rejected GATE barriers |
| 32..35 | i32 | HDR_EXTERN_CALLS | Count of capability-imported @extern invocations |
| 36..39 | i32 | HDR_ARENA_PEAK | Peak bytes allocated above ARENA_BASE (global 0 - 128) |
| 40..43 | i32 | HDR_STEPS_EXECUTED | Fuel steps consumed by LOOP and self-recursion |
| 44..47 | i32 | HDR_FUEL_BUDGET | Initial Steps<=N fuel budget (guards recursive entry reset) |
| 48..51 | i32 | HDR_FUEL_REM | Remaining step fuel counter |
| 52..55 | i32 | HDR_TASKS_SPAWNED | @async SPAWN counter |
| 56..59 | i32 | HDR_TASKS_AWAITED | @async AWAIT counter |
| 60..63 | i32 | HDR_STREAM_SENDS | @async SEND counter |
| 64..67 | i32 | HDR_STREAM_RECVS | @async RECV counter |
| 68..71 | i32 | HDR_TX_COMMITS | Persistent shadow-log atomic commit counter |
| 72..75 | i32 | HDR_TX_ROLLBACKS | Persistent shadow-log atomic rollback counter |
| 76..79 | i32 | HDR_TX_COUNT | Currently staged persistent writes (0..128) |
| 80..83 | i32 | HDR_TRAP_HAS | Cold-path !AXIOM-TRAP-TRACE active flag (0 or 1) |
| 84..87 | i32 | HDR_TRAP_REG | Instruction index of trapping SSA register |
| 88..95 | i64 | HDR_TRAP_OP0 | Concrete 64-bit first operand at trap site |
| 96..103 | i64 | HDR_TRAP_OP1 | Concrete 64-bit second operand at trap site |
| 104..107 | i32 | HDR_TRAP_OPC | Trapping opcode family tag (1=DIV, 2=GUARD, 3=LOOP) |
| 128..arena_cap-1 | u8[] | ARENA_BASE | 64-byte-aligned Zero-GC Linear Bump Arena (Slice handles pack (len << 32) \| ptr) |
| tx_log_base.. | 16B * 128 | WASM_TX_MAX_WRITES | Optional 2,048-byte shadow transaction log + persist_base durable slot array |

## 5.3. Backend 3: Direct Freestanding Linux x86-64 ELF64 (codegen_x86_64.py & ax_emit_x86_64_elf)
Emits raw x86-64 machine instructions directly into a static 120-byte ELF64 header (64 B Elf64_Ehdr with e_type=ET_EXEC (2), e_machine=EM_X86_64 (62) + 56 B Elf64_Phdr PT_LOAD PF_R|PF_X at p_vaddr = 0x400000, e_entry = 0x400078) with zero external assembler, linker, or libc:

- Freestanding _start (0x400078): Saves initial rsp in r13 ([r13] = argc, [r13+16+i*8] = argv[1+i]), aligns rsp to 16 bytes, parses up to 6 CLI decimal or 0x hexadecimal integer arguments via hand-assembled _ax_parse_i64 into System V AMD64 registers (rdi, rsi, rdx, rcx, r8, r9), loads BUDGET: [Steps<=N] into callee-saved hardware fuel register r12, invokes fn_<entry>, formats OK(val=..., err=0)\n / REJECTED(val=..., err=1001)\n / ERR(val=..., err=...)\n to stdout via Linux syscall (SYS_write = 1), and terminates via SYS_exit = 60 (exit code 0 iff err_code == 0, else 1).
- Hardware Trap Lowering: Capsule functions return (rax = value, rdx = err_code). Signed add, sub, imul, and neg check the CPU Overflow Flag (jno / trap 1005 on OF=1, bypassed for modular @systems); DIV/DDIV test divisor != 0 (1006) and INT64_MIN / -1 (1005) before cqo; idiv rcx; shifts verify rcx < bitwidth (1015) before shl/shr rax, cl; LOOP and self-CALL test r12 != 0 (1013) and execute dec r12.
## 5.4. Backend 4: Direct Freestanding Linux AArch64 (ARM64) ELF64 (codegen_aarch64.py & ax_emit_aarch64_elf)
Added in Phase 16 (v2.0.0 GA), AArch64Assembler encodes fixed-width 32-bit little-endian ARMv8-A instructions with PC-relative 26-bit (B, BL) and 19-bit (B.<cond>, CBZ, CBNZ) branch fixups into a 120-byte Linux ELF64 header (EM_AARCH64 = 183, PT_LOAD RX at 0x400000, 4-byte-aligned e_entry = 0x400078):

- AAPCS64 Calling Convention & Registers: Parameters arrive in x0..x5; x19 holds the hardware step fuel counter; functions establish 16-byte-aligned stack frames via stp x29, x30, [sp, #-16]!; mov x29, sp; sub sp, sp, #frame, spill locals via negative unscaled offsets stur xN, [x29, #-8*k] / ldur xN, [x29, #-8*k], and return (x0 = value, x1 = err_code).
- Hardware Flag & Syscall Lowering: Checked addition/subtraction use flag-setting adds / subs followed by b.vc (trapping with 1005 on V=1); division checks denominator via cbnz x1, .ok (1006) before sdiv x0, x0, x1; shifts compare shift amount against bitwidth with b.lo (1015) before lslv / lsrv; LOOP checks fuel with cbnz x19, .fok (1013) and decrements sub x19, x19, #1; _start exits via Linux ARM64 SYS_exit (movz x8, #93; svc #0) with exit status x0 = (x1 != 0).
## 5.5. Backends 5 & 6: Data-Parallel GPU Compute Kernels (WGSL & CUDA — codegen_gpu.py & ax_emit_gpu_direct)
Lowers verified @core, @systems, @tensor, and @finance capsules into zero-allocation data-parallel array kernels where each GPU thread (idx) processes element idx independently:

- WebGPU Shading Language (.wgsl): Emits @group(0) @binding(0) var<uniform> ax_meta: AxParams (count: u32), read-only storage buffers in_<param>: array<T> (T in {i32, u32, f32}), read-write output buffers out_val: array<T> and out_err: array<u32>, and @compute @workgroup_size(64) fn ax_wgsl_<node>(@builtin(global_invocation_id) gid: vec3<u32>).
- NVIDIA CUDA C++ (.cu): Emits extern "C" __global__ void ax_cuda_<node>(const T* in_p0, ..., T* out_val, int* out_err, unsigned int count) (T in {long long, unsigned long long, double}) using idx = blockIdx.x * blockDim.x + threadIdx.x.
- Per-Thread Total-Flow Safety: Every emitted WGSL and CUDA thread checks if (idx >= count) return;, initializes out_err[idx] = 0, guards every DIV/DDIV/FDIV denominator against 0 (writing out_err[idx] = 1006 and returning cleanly instead of hanging or poisoning warps), writes out_err[idx] = 1001 on GUARD rejection, and maintains a per-thread local ax_fuel counter on LOOP iterations (writing out_err[idx] = 1013 on fuel exhaustion so infinite GPU kernel hangs / watchdog resets are impossible).
# Chapter 6: Complete CLI (axiom) & Autonomous Compiler (axiom-native 2.0.0) Manual
## 6.1. Reference Toolchain CLI (axiom — axiomc/cli.py)
Global flag: axiom -V / axiom --version prints axiom 2.0.0. Environment variable AXIOM_REGISTRY_DIR overrides the default .axiom_registry directory when --registry is omitted. Every subcommand exits with status 0 on PROVED / OK and 1 on REJECTED / ERR.

| Subcommand & Arguments | Action & Output Specification |
| --- | --- |
| axiom primer | Writes the 289-token !AXIOM-PRIMER v0.1 zero-shot cognitive bootloader to stdout. |
| axiom grammar [--scoped <file.ax>] [--target <#id>] | Without --scoped, outputs the full static LL(1) .gbnf grammar. With --scoped, emits the zero-wildcard operand-typed, taint-aware GBNF scoped to <#id>. |
| axiom infer-gbnf <file.ax> [--infer <#id>] | Derives and prints the strict JSON/scalar .gbnf constrained-decoding grammar for a structured @infer declaration's OUT: schema (Record, Union, Enum, Bool, Str, Int64). |
| axiom check <file.ax> [--json] [--registry <dir>] | Links any @import refs, runs LL(1) parse + 14 static checks + multi-theory SMT & TEST: verification. Prints per-capsule PROVED receipts or JSON ({"status": "PROVED"\|"REJECTED", ...}). |
| axiom synth <file.ax> [--node <#id>] [--emit-l1] | Solves symbolic ?c_<name> integer constant holes via CEGIS. Prints !AXIOM-SYNTH-RECEIPT v0.1 (or concrete canonical .ax source when --emit-l1 is passed). |
| axiom step-check <file.ax> [--node <#id>] [--line "<ssa>"] [--json] | Evaluates a partial capsule body (optionally appending --line) for incremental GBNF/taint/budget validity and SMT path feasibility (STEP_OK vs. PRUNE_*). |
| axiom graph impact <file.ax> <#target> [--json] | Loads <file.ax> into AxiomGraphWorkspace and reports direct/transitive reverse dependents and nodes_to_reverify. |
| axiom graph upsert <file.ax> <patch.ax> [-o <out.ax>] [--l0 <out.l0>] [--json] | Surgically upserts the single declaration in <patch.ax>, re-verifies only affected nodes (rolling back on failure), and optionally commits .ax and .l0 atomically. |
| axiom equiv <file.ax> <#node_a> <#node_b> | Proves formal input-output equivalence between two capsules via differential SMT (EQUIV_PROVED) or emits a counterexample WITNESS:. |
| axiom smt2 <file.ax> | Exports standalone executable SMT-LIB2 (.smt2) proof obligation scripts (QF_LIA, QF_BV, QF_NRA) to stdout. |
| axiom build <file.ax> [-o <out>] [--target c11\|wasm\|x86_64\|aarch64\|wgsl\|cuda] [--registry <dir>] | Verifies and compiles <file.ax>: c11 without -o builds/fetches cached .so via AxiomMerkleCache; c11 -o bin builds a standalone -O3 native ELF with CLI --repeat=N benchmark driver; wasm, x86_64, aarch64, wgsl, and cuda emit .wasm, static ELF64 binaries, .wgsl, or .cu. |
| axiom build-compiler [-o axiom-native] [--strip] | Compiles bundled native/axiom_native.c with gcc -std=c11 -O2 -Wall -Wextra -Werror (and optional strip) into the standalone zero-Python compiler binary. |
| axiom run <file.ax> [--node <#id>] [--ints "a,b,.."] [--str "txt"] [--target c11\|wasm] [--registry <dir>] | Verifies, compiles/caches, executes the target capsule on Zero-GC C11 Native or sandboxed AxiomWasmVM, and prints !AXIOM-TELEMETRY v0.1 (+ !AXIOM-TRAP-TRACE v0.1 on trap). |
| axiom emit-c \| emit-wat \| emit-wit \| emit-wgsl \| emit-cuda <file.ax> | Emits generated C11 source, WebAssembly Text (.wat), WASI Component Model (.wit), WebGPU (.wgsl), or CUDA (.cu) source directly to stdout. |
| axiom lens <file.ax> [--contracts-only] [--reanchor <edited.lens>] | Renders the human-auditable De-SSA + epistemic/FBIP heatmap projection, or re-anchors human contract edits back into canonical L0/L1 (emitting ?hole scaffolds for invalidated bodies). |
| axiom transcode <file.ax> --to l0\|l0v2\|l1\|l2 | Transcodes <file.ax> losslessly to canonical L1, L0 v1 (AX0\x01), pure-binary L0 v2 (AX0\x02), or L2 single-token stream. |
| axiom query [<root_dir>] [--in "T1,T2"] [--out "T"] [--caps "#C\|none"] [--tier "SMT_PROVED"] [--spec "OUT>=0"] [--hash "#h_.."] [--json] | Indexes .ax files by alpha-equivalent Merkle hash and outputs deduplicated ~20-token capsule discovery cards. |
| axiom pkg publish\|resolve\|list\|verify [<target>] [--registry <dir>] [--json] | Manages the content-addressed Merkle Package Registry (Proof-Before-Publish, #h_ / #pkg_ resolution, and cryptographic store audit). |
| axiom record <file.ax> -o <tape.axtape.json> [--node <#id>] [--ints ".."] [--str ".."] [--registry <dir>] | Executes <file.ax> while recording all @infer, @extern, and @cap boundary crossings into a SHA-256 hash-chained .axtape.json execution tape. |
| axiom replay <tape.axtape.json> [--targets "c11,wasm"] | Verifies the tape's Merkle chain and replays execution 100% offline across C11 and WebAssembly 1.0, asserting bit-for-bit outcome parity. |
| axiom mcp | Starts the persistent JSON-RPC 2.0 (2024-11-05) Model Context Protocol server over dual stdio (22 tools + 2 resources). |
| axiom lsp | Starts the real-time Language Server Protocol daemon over Content-Length: stdio (diagnostics, Merkle hover cards, REPAIR_HOLE quick-fixes). |

## 6.2. Standalone Zero-Toolchain Compiler CLI (axiom-native 2.0.0 — native/axiom_native.c)
# Version & Cognitive Primer
./axiom-native --version
./axiom-native primer

# De Bruijn Merkle Hash Computation (100% bit-for-bit identical to Python axiomc)
./axiom-native hash program.ax

# Formal C11 Interval + Div0 + Shift + Fuel + TEST Verification (Text or JSON)
./axiom-native check program.ax
./axiom-native check program.ax --json

# Direct Zero-GCC / Zero-LD Multi-Backend Compilation
./axiom-native build program.ax --target x86_64  -o app.x86_64
./axiom-native build program.ax --target aarch64 -o app.aarch64
./axiom-native build program.ax --target wasm    -o app.wasm
./axiom-native build program.ax --target wgsl    -o app.wgsl
./axiom-native build program.ax --target cuda    -o app.cu

# Built-in Zero-GC Native Evaluator with Telemetry
./axiom-native run program.ax --ints=100,25

# Pure Binary L0 v2 (AX0\x02) & Legacy L0 v1 (AX0\x01) Transcoding
./axiom-native transcode program.ax --v2 -o program.l0v2
./axiom-native transcode program.ax -o program.l0
# Chapter 7: Machine-Native Diagnostics, Telemetry & Normative Error Codes
## 7.1. !AXIOM-DELTA (v0.1 / v0.2) Formal Rejection Protocol
Whenever compilation fails at Stage 2 (Static Boundary) or Stage 3 (Formal Verifier), AXIOM-0 emits a deterministic, low-token structured diagnostic designed for 1-turn autonomous repair rather than prose stack traces:

!AXIOM-DELTA v0.1
STATUS: REJECTED
TARGET: @node #avg (#h_7a4e12c9b018)
STAGE: SMT_TOTAL_DIV_CHECK (Z3-SMT)
VIOLATED: TotalFlow DIV safety -> (count != 0)
AT_REG: %0 = DIV [total, count]
WITNESS: {'total': 0, 'count': 0}
FAULT_SLICE: ['%0 = DIV [total, count]']
PINNED_TEST: TEST: [0, 0] => <EXPECTED_OUT> /* observed failing OUT=DIV_BY_ZERO; replace with expected */
REPAIR_HOLE:
  ?hole #guard_nonzero_0
    IN: [count: Int64]
    MUST: GUARD (count != 0) ELSE RET Err.DivByZero

- WITNESS:: Exact minimal input assignment extracted from the SMT/MILP model that triggers the fault.
- FAULT_SLICE: (Phase 14 v0.2 enrichment, compute_fault_slice): Backward SSA dataflow slice from the failing instruction or RET register (plus active GUARD instructions), stripping unrelated SSA computations so the repairing LLM attends strictly to the causal chain.
- PINNED_TEST: (auto_pin_witness_test): Pre-formatted TEST: regression line constructed from WITNESS: so the agent can permanently pin the edge case inside SPEC:.
- REPAIR_HOLE:: Ready-to-fill ?hole contract isolating the violated obligation.
## 7.2. !AXIOM-TELEMETRY v0.1 & Cold-Path Zero-Overhead !AXIOM-TRAP-TRACE v0.1
Every invocation via axiom run, AxiomMerkleCache.invoke_node, standalone C11 ELFs, or AxiomWasmVM returns a deterministic hardware telemetry receipt:

!AXIOM-TELEMETRY v0.1
TARGET: @node #checked_div (#h_3f9c08a1d4e2)
CACHE: HIT_O1
OUTCOME: ERR(val=0, err=DIV_BY_ZERO)
LATENCY: 412 ns (0.0004 ms)
ARENA_MEM: 0 / 65536 B (0.00% used, allocs=0, traps=0)
FBIP_REUSE: inplace=0, cow=0 (100.0% zero-copy)
BOUNDARIES: guards=0/0, gates=0/0, infer=0, caps=0, extern=0
!AXIOM-TRAP-TRACE v0.1 [C11]
TARGET: @node #checked_div (#h_3f9c08a1d4e2)
TRAP_STAGE: DIV_BY_ZERO (1006)
AT_REG: %0 = DIV
OPERANDS: op0=100, op1=0
DETAIL: 0

Zero-Overhead Cold-Path Instrumentation: ax_record_trap (runtime/axiom_rt.h) and Wasm HDR_TRAP_* stores (codegen_wasm.py) are placed exclusively inside AX_UNLIKELY(...) failure branches immediately preceding an early error return. On the normal OK execution path, !AXIOM-TRAP-TRACE v0.1 executes zero additional instructions and adds zero register pressure.
## 7.3. Complete Normative Status Tags (0..3) & Runtime Error Codes (1001..1021)
Synchronized identically across runtime/axiom_rt.h, axiomc/telemetry.py, axiomc/codegen_wasm.py, axiomc/codegen_x86_64.py, axiomc/codegen_aarch64.py, axiomc/codegen_gpu.py, and native/axiom_native.c:
### Status Tags (ax_tag_t)
- 0 — AX_TAG_OK (OK): Normal verified completion; commits any staged @async persistent writes.
- 1 — AX_TAG_ERR (ERR): Deterministic arithmetic, resource budget, FFI, or runtime postcondition trap; rolls back staged persistent writes.
- 2 — AX_TAG_REJECTED (REJECTED): Domain contract rejection triggered by GUARD, GATE, UTF-8 input validation, or RET Rejected(...); rolls back staged persistent writes.
- 3 — AX_TAG_ESCALATED (ESCALATED): Explicit policy escalation returned via RET Escalated(...); rolls back staged persistent writes.
### Error Codes (ax_err_t)
| Code | Symbolic Constant | Typical Tag | Trigger Condition |
| --- | --- | --- | --- |
| 0 | AX_ERR_NONE |  | Execution succeeded with zero traps. |
| 1001 | AX_ERR_GUARD_FAILED |  | Runtime GUARD (<cond>) ELSE RET ... condition evaluated to false (or unmatched MATCH / RET Rejected). |
| 1002 | AX_ERR_GATE_LOW_CONFIDENCE |  | @infer worst-token calibrated certainty conf_bps fell below GATE Conf>=p threshold (or @infer status != 0). |
| 1003 | AX_ERR_GATE_VERIFY_FAILED |  | Value or #Record field failed @infer VERIFY: or GATE REQUIRE (...) domain inequality. |
| 1004 | AX_ERR_MEM_BUDGET_EXCEEDED |  | Linear Arena bump allocation exceeded BUDGET: [Mem<=N] (or > 128 staged TX writes / negative slice length). |
| 1005 | AX_ERR_ARITH_OVERFLOW |  | Signed 64-bit integer or fixed-point Decimal<S> overflow (ADD, SUB, MUL, DIV INT64_MIN/-1, NEG INT64_MIN, DMUL, DDIV, INT_TO_DEC, PARSE_INT). |
| 1006 | AX_ERR_DIV_BY_ZERO |  | Zero denominator in DIV, FDIV, or DDIV (under RUNTIME_CHECKED or unverified external runner). |
| 1007 | AX_ERR_CAP_DENIED |  | Capability bridge denied operation or unresolved target node in axiom-native evaluator. |
| 1008 | AX_ERR_INFER_FALLBACK |  | @infer bridge missing, HTTP timeout exceeded BUDGET: [Latency<=Nms], or unparseable model output. |
| 1009 | AX_ERR_INVALID_SIZE |  | Invalid buffer/collection dimension parameter. |
| 1010 | AX_ERR_POST_VIOLATED |  | Runtime POST: assertion failed before RET in a TIER: RUNTIME_CHECKED capsule. |
| 1011 | AX_ERR_INVALID_UTF8 |  | Incoming Str byte buffer failed strict RFC 3629 UTF-8 validation (ax_utf8_validate). |
| 1012 | AX_ERR_EXTERN_FAILED |  | @extern FFI bridge missing (NULL), raised host exception, or returned non-zero status code. |
| 1013 | AX_ERR_FUEL_EXHAUSTED |  | LOOP or self-recursive CALL exhausted BUDGET: [Steps<=N] (fuel_remaining == 0). |
| 1014 | AX_ERR_FLOAT_NONFINITE |  | @tensor floating-point operation produced NaN, +Inf, or -Inf (!isfinite(x)). |
| 1015 | AX_ERR_SHIFT_OOB |  | @systems SHL or SHR shift count k < 0 or k >= bitwidth. |
| 1016 | AX_ERR_BACKPRESSURE |  | @async SEND attempted on a full bounded Stream (count >= cap). |
| 1017 | AX_ERR_STREAM_EMPTY |  | @async RECV attempted on an empty Stream (count == 0). |
| 1018 | AX_ERR_TASK_BUDGET |  | @async SPAWN failed OS thread creation (pthread_create != 0) or exceeded task budget. |
| 1019 | AX_ERR_PERSIST_OOB |  | @async PERSIST_LOAD / STORE / DELTA slot index < 0 or >= Persist_Bytes / 8. |
| 1020 | AX_ERR_PARSE_SYNTAX |  | Returned inside PARSE_INT ax_union_t (tag = 1, payload = 1020) on non-digit / empty input string (handled totally via MATCH). |
| 1021 | AX_ERR_KEY_NOT_FOUND |  | Reserved map/index lookup miss diagnostic code (FIND returns -1LL totally on miss). |

# Chapter 8: Known Backend & Runtime Limitations (v2.0.0 GA)
Developers deploying compiled AXIOM-0 artifacts in production must account for the following architectural limits in the v2.0.0 GA implementation:

- Direct Freestanding ELF64 (x86_64 & aarch64) 6-Parameter & Scalar Scope:
- Both direct machine-code backends pass arguments exclusively in CPU registers (rdi, rsi, rdx, rcx, r8, r9 on x86-64; x0..x5 on AArch64) without libc or dynamic heap allocation. Capsules with > 6 scalar parameters or composite Arena types (Str, Record, Union, Slice, Map, @async pthreads, @infer, @extern) are rejected with CodegenSecurityError on direct ELF64 targets and should be compiled via --target c11 or --target wasm.
- In codegen_aarch64.py, local stack-frame offset addressing uses unscaled 9-bit signed STUR/LDUR ([-256, +255], capping local stack frame allocation to 240 bytes / ~28 SSA slots per function), and _start zero-initializes x0..x5 for standalone exit-code verification rather than parsing argv strings in ARM64 assembly.
- In native/axiom_native.c, ax_emit_aarch64_elf and ax_emit_wasm_direct lower straight-line scalar/bitwise/decimal capsules (2,048 ARM64 instruction word buffer; 4,096-byte Wasm code buffer), whereas full control-flow/Arena Wasm modules and multi-node ARM64 call graphs are emitted by axiomc (codegen_wasm.py and codegen_aarch64.py).
- Static Re-Entrancy of Generated C11 arena_buf & persist_slots_buf:
- In generate_c11_module, the top-level host wrapper ax_invoke_data_<node> allocates static AX_ALIGN64 uint8_t arena_buf[N] in static BSS so large arenas (e.g., Mem<=1MB) never overflow the host OS thread stack. While @async child threads spawned inside a capsule receive independent per-task stack arenas (ax_spfrm_*), concurrent calls to the same top-level ax_invoke_data_<node> wrapper from multiple external host OS threads are not re-entrant without an external mutex (or invoking ax_node_<name>(ax_ctx_t*, ...) directly with caller-provided per-thread ax_arena_t instances).
- Fixed Host Marshaling Ceilings (ax_struct_out_t, ax_infer_res_t, AX_TX_MAX_WRITES):
- Inside a capsule's Arena, strings, byte buffers, slices, and maps can grow up to the full BUDGET: [Mem<=N] capacity. However, when returning a composite value across the C-to-Python FFI boundary via ax_struct_out_t, output marshaling is capped at 16 flattened int64_t fields (8 key-value pairs for Map), and 511 bytes (char str_buf[512]) for returned Str/Bytes payloads. Similarly, structured @infer C callbacks (ax_infer_res_t) support up to 8 scalar record fields and a 255-byte string field, and a single @async capsule invocation may stage at most AX_TX_MAX_WRITES = 128 persistent slot mutations before trapping with AX_ERR_MEM_BUDGET_EXCEEDED (1004).
- GPU Kernel (WGSL / CUDA) Numerical Precision & Single-Capsule Entry:
- emit_wgsl_kernel targets standard WebGPU 1.0 hardware without shader-f64 extensions, lowering @tensor floats to 32-bit f32 and @core/@finance integers to 32-bit i32/u32 (CUDA uses full 64-bit double, long long, and unsigned long long). Both GPU backends compile the module's entry @node (prog.nodes[0]) as a self-contained data-parallel kernel without device-side @node -> @node calls or Arena heap types.
