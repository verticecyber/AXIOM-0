<!-- Exported from Google Drive: AX-DOC-001_v2.0.0_AXIOM0_Language_Reference_Manual | modified 2026-12-13T14:21:43.250Z | text export, formatting simplified -->

# AX-DOC-001: AXIOM-0 Language Reference Manual (v2.0.0 GA)
QUARANTINED PRE-RELEASE — REMEDIATION NOTICE (AX-GOV-001 v5.7 / AX-PLAN-001 v5.3 Gate 19.5)
Status Rebaixado: O selo anterior FROZEN (BASELINE v2.0.0 GA) está REVOGADO e substituído por QUARANTINED PRE-RELEASE.
Aviso de Métricas Revogadas: As métricas e alegações herdadas da baseline interna v2.0.0 presentes neste documento — incluindo 116/116 testes, 0 ASan, 130+ fuzz, formato textual L2 e paridade nativa completa — estão formalmente revogadas conforme AX-GOV-001 até a conclusão do ciclo de remediação (Fases 17–25, Gate 19.5) e a reescrita final na Fase 25. Não utilizar este documento como referência de produção ou evidência de GA.

# Audit & Provenance Metadata
| Field | Specification |
| --- | --- |
| Artifact ID | AX-DOC-001 |
| Version | v2.0.0 (Official Language Reference Manual — Phase D1) |
| Date | 12/12/2026 |
| Status | QUARANTINED PRE-RELEASE (Revogado conforme AX-GOV-001 até reescrita final na Fase 25) |
| Repository Target Path | docs/reference/language-reference.md |
| Predecessor Artifacts & Source Baseline | AX-GOV-001 (v4.6), AX-PLAN-002 (v1.0), AX-SPEC-004, AX-ADR-001, AX-V2-001A (v2.0.0 GA Monorepo), AX-V2-001B (120-File Plaintext Snapshot) |
| Audited Compiler Source Modules | spec/axiom0_v0.1.gbnf, axiomc/ast_nodes.py, axiomc/lexer_parser.py, axiomc/static_analyzer.py, axiomc/smt_verifier.py, axiomc/multi_theory.py, axiomc/synth.py, axiomc/ir.py, runtime/axiom_rt.h, native/axiom_native.c |
| Validation Evidence | 116/116 automated test cases passing (0 compiler warnings under -Wall -Wextra -Werror, 0 AddressSanitizer / UndefinedBehaviorSanitizer / LeakSanitizer defects); 25/25 deterministic multi-domain harness tasks (evals/run_live_llm_evals.py --backend simulated) |
| Changelog (v2.0.0) | Initial publication of the complete normative language reference covering the LL(1) grammar, algebraic type system, @multitheory domain composition, full L1/L2 (0xE000..0xE063) instruction set, formal SPEC/BUDGET/ProofTier/CEGIS semantics, capability/taint isolation, and explicit decidability boundaries. |

# Chapter 1: Scope, Computational Model & Epistemic Architecture
AXIOM-0 is a statically typed, content-addressed, capability-isolated Static Single Assignment (SSA) programming language and intermediate representation (IR) family designed for machine synthesis, formal verification, and deterministic execution across native silicon, WebAssembly, and data-parallel GPU targets.

This manual is the normative reference for the AXIOM-0 language as implemented in the v2.0.0 GA reference toolchain (axiomc, Python 3.10+) and the standalone zero-dependency C11 compiler (axiom-native 2.0.0). Every production rule, type constraint, opcode encoding, static check, and runtime error code specified in this document corresponds directly to the frozen v2.0.0 GA source tree.
## 1.1. Flat Linear SSA, Total Control Flow & Value Semantics
AXIOM-0 eliminates syntactic and semantic constructs engineered for human text editing that introduce structural ambiguity or implicit state during autoregressive token generation:

- Flat Linear SSA Body: Every executable @node or @fill body consists of a flat sequence of single-assignment instructions (%k = <OPCODE> <operands>) terminated by a single RET <expr> statement. There are no nested lexical brace blocks, no mutable local variables, and no goto statements. Every %reg identifier may be defined at most once per body (SSA_WELLFORMED_CHECK) and must dominate all of its uses.
- Total Control Flow (Zero Exceptions, Zero Nulls): AXIOM-0 has no null / nil pointers and no stack-unwinding exception mechanism. Every partial operation is rendered total either by static proof obligations (e.g., proving divisor != 0 in SMT_TOTAL_DIV_CHECK), explicit early-exit precondition guards (GUARD (<cond>) ELSE RET <fallback>), total union return types (e.g., PARSE_INT returning an Ok / Err tagged union inspected by an exhaustive MATCH), or deterministic typed status tags (AX_TAG_OK, AX_TAG_ERR, AX_TAG_REJECTED, AX_TAG_ESCALATED).
- Functional-But-In-Place (FBIP) Arena Memory: Semantically, all composite values (Record, Union, Slice/List, Map, Str, Bytes) are immutable values. Physically, all dynamic allocations occur inside a capsule-scoped, 64-byte-aligned linear bump arena (ax_arena_t) bounded by BUDGET: [Mem<=NKB] with zero garbage collection (Zero-GC). When static liveness analysis (compute_ssa_last_uses) proves that an owned Slice register is at its last use, linear updates (UPDATE_LINEAR, MAP, PAR_MAP) mutate the underlying buffer in place; otherwise, the runtime performs an arena-allocated Copy-on-Write (CoW) fallback.
- Canonical Content Addressing (#h_<12hex>): Capsule identity is determined by semantic behavior rather than file path or identifier spelling. The IR canonicalizer (axiomc/ir.py and ax_compute_node_hash in native/axiom_native.c) desugars arithmetic VAL expressions into canonical opcodes, sorts commutative operand pairs, alpha-normalizes input parameters to positional De Bruijn indices ($I0, $I1, ...) and SSA registers to ($R0, $R1, ...), sorts CAPS and BUDGET keys lexicographically, and hashes the canonical representation with FIPS 180-4 SHA-256 to derive a 48-bit semantic identifier (#h_<12hex>).
## 1.2. Separation of Contract (SPEC + BUDGET + CAPS) from Mechanics (BODY)
Every computational unit (@node or ?hole) partitions externally visible guarantees from internal execution mechanics:

- Authority Envelope (CAPS:): Declares the exact set of @cap capability handles the capsule is permitted to exercise. A capsule with CAPS: [] is guaranteed to be pure (side-effect free) by static inspection (CAPABILITY_CHECK).
- Resource Envelope (BUDGET:): Declares static and runtime upper bounds on execution latency (Latency<=Nms), linear arena memory (Mem<=NKB), effectful calls (Calls<=N), loop/recursion fuel (Steps<=N), concurrent child tasks (Tasks<=N), stream buffer capacity (Queue<=K), persistent state capacity (Persist<=NKB), and neural token generation (Tokens<=N).
- Mathematical Specification (SPEC:): Declares preconditions (PRE:), postconditions (POST:), inductive loop or state invariants (INV:), and concrete input-output regression vectors (TEST: [in0, ...] => expected).
- Implementation Mechanics (BODY: + RET): Supplies the SSA instruction sequence whose behavior is checked against CAPS:, BUDGET:, and SPEC: prior to code generation. Because callers verify against a callee's contract rather than its body (Assume-Guarantee reasoning), modifying a capsule's BODY: without altering its contract fingerprint invalidates zero callers in the semantic dependency graph.
## 1.3. Verification Assurance Boundary: Wave 1 Internal Baseline vs. Wave 2 External Validation
In accordance with strict scientific reporting standards, users and evaluators of AXIOM-0 v2.0.0 GA must distinguish between properties verified within the Wave 1 internal baseline and properties awaiting Wave 2 independent external validation:

| Assurance Dimension | Wave 1: Validated Internal Baseline (v2.0.0 GA) | Wave 2: Pending Independent External Validation |
| --- | --- | --- |
| Toolchain & Memory Safety | 116/116 automated tests passing across axiomc and axiom-native 2.0.0; 0 warnings under gcc -std=c11 -Wall -Wextra -Werror; 0 memory errors or leaks under ASan/UBSan/LSan (including 1,000-iteration @async load tests and 130+ fuzz/bit-flip Red-Team vectors). | Independent third-party security audit and continuous Differential Fuzzing across non-x86 host compilers (MSVC, Apple Clang on physical Apple Silicon). |
| Formal Proof Soundness | Sound decision procedures within the supported decidable fragments: QF_LIA via z3.Solver() / SciPy HiGHS MILP (including exact linear Euclidean division axioms), bit-blasted QF_BV for @systems, directed-rounding IEEE-754 interval branch-and-bound (math.nextafter) for @tensor, and scaled __int128 fixed-point arithmetic for @finance. | Mechanized meta-theory soundness proof (e.g., in Lean 4 or Coq) of the Python/C11 lowering passes from ProgramAST to target machine code. |
| Backend Silicon Parity | Bit-for-bit execution parity verified on Linux x86-64 hosts across C11 Native (axiom_rt.h), WebAssembly 1.0 (AxiomWasmVM), direct x86-64 ELF64 (0x400078), autonomous axiom-native, and CUDA host-compiled C++ harnesses; binary structural verification (readelf -h, EM_AARCH64 = 183) for aarch64 ELF64 and shader AST generation for wgsl. | Native execution of generated aarch64 ELF64 binaries on physical ARM64 hardware (or qemu-aarch64), WebGPU driver execution (wgpu/Dawn) of .wgsl shaders, and nvcc PTX execution on physical NVIDIA GPUs. |
| Empirical LLM Synthesis | Deterministic reproduction of 25/25 multi-domain tasks (evals/run_live_llm_evals.py --backend simulated): 100.0% static/formal capture of injected faults, 100.0% repair pair convergence, and static L2 token count measurements (-70.1% vs. reference Python 3, -76.5% vs. reference Rust) and L0 v2 binary compression (-39.0% vs. L0 v1). | Statistically significant live sampling (pass@1, pass@2, wall-clock constrained-decoding latency, and actual BPE input/output token billing) across external third-party LLMs and SLMs (llama.cpp, Ollama, OpenAI, Anthropic, Gemini, Qwen, DeepSeek) across multiple temperatures and random seeds. |

# Chapter 2: Lexical Rules & Complete Formal LL(1) Grammar
AXIOM-0 L1 source files (.ax) are line-oriented UTF-8 streams engineered so that every construct is uniquely dispatched by its leading keyword token (LineToken.lead) with LL(1) lookahead (k = 1, zero backtracking).
## 2.1. Character Encoding, Whitespace, Comments & Metacharacter Hygiene
The lexer (AxiomLexer.tokenize in axiomc/lexer_parser.py) enforces four lexical invariants before parsing begins:

- Strict UTF-8 & Control Character Rejection: Source text must be valid UTF-8. Every ASCII control byte < 0x20 other than horizontal tab (\t, 0x09), line feed (\n, 0x0A), and carriage return (\r, 0x0D), as well as DEL (0x7F), is rejected immediately with SyntaxErrorAxiom (Forbidden ASCII control character). At runtime, incoming C strings passed to Str parameters are validated against RFC 3629 UTF-8 (ax_utf8_validate, rejecting overlong encodings, surrogates 0xD800..0xDFFF, and code points > U+10FFFF) and trap with AX_ERR_INVALID_UTF8 (1011) on failure.
- Line Tokenization & Comments: Leading and trailing spaces/tabs on each line are stripped (indentation carries zero semantic weight, though canonical emit_l1 uses 2-space clause indentation and 4-space instruction/spec indentation). Blank lines and lines whose stripped text begins with // or #  (hash followed by space, used in GBNF/header comments) are ignored. Every remaining line is split on its first whitespace run into (lead, rest).
- Identifier & Register Lexical Classes:
- Hash Identifiers (hash-id): Match ^#[A-Za-z_][A-Za-z0-9_]{0,63}$ (e.g., #settle_tx, #Ledger, #Order).
- Merkle Content References (merkle-ref): Match ^#(h_[0-9a-f]{12}|pkg_[0-9a-f]{16})$ (used exclusively in @import).
- Standard Identifiers (ident): Match ^[A-Za-z_][A-Za-z0-9_]{0,63}$ (used for parameter names, record fields, union/enum variants, capability operations, and budget keys).
- SSA Registers (reg): Match ^%[A-Za-z0-9_]{1,16}$ in the general parser (%0, %1, %acc), and strictly sequential ^%[0-9]+$ (%0, %1, ...) under constrained GBNF decoding.
- C11 Injection & Reserved-Keyword Blocking (_validate_expr_hygiene):
- Every expression, type annotation, budget item, and agent metadata string is scanned for C metacharacters. Semicolons (;), C comment delimiters (/*, */), backslashes (\), and single quotes (') are unconditionally forbidden in all contexts. Double quotes (") are forbidden everywhere except inside @infer PROMPT:, @extern SYMBOL:, and string-accepting opcodes (CONST, VAL, CONSTRUCT, CONCAT, FIND, SLICE, PARSE_INT, BYTES_VIEW, CALL, RET).
- C preprocessor directives (#include, #define, #undef, #pragma, #ifdef, #ifndef, #endif, #line, #error) and native escape symbols (asm, __asm, __asm__, __attribute__, system, popen, exec, execve, malloc, free, exit, abort) are rejected at parse time.
- No ident or hash-id stem (after stripping #) may collide with any C11 reserved keyword (auto, break, case, char, const, continue, default, do, double, else, enum, extern, float, for, goto, if, inline, int, long, register, restrict, return, short, signed, sizeof, static, struct, switch, typedef, union, unsigned, void, volatile, while, _Alignas, _Alignof, _Atomic, _Bool, _Complex, _Generic, _Imaginary, _Noreturn, _Static_assert, _Thread_local, typeof, __typeof__).
## 2.2. Module Header & Top-Level Declarations
Every .ax module must open with a mandatory header line specifying the grammar version (v0.1, frozen across the v1.x and v2.0.0 GA ISA) and the active module profile:t!AXIOM v0.1 


where `<profile>` is one of the nine valid profiles: `@core`, `@edge`, `@stochastic`, `@verified`, `@systems`, `@tensor`, `@finance`, `@async`, or `@multitheory`.

Following the header, a module contains one or more top-level declarations, each dispatched unambiguously by its `LL(1)` leading token:

| Leading Token | AST Node | Purpose |
| :--- | :--- | :--- |
| `@import` | `ImportDecl` | Links a verified capsule (`#h_<12hex> [AS #alias]`) or package (`#pkg_<16hex>`) from an immutable Merkle Package Registry. |
| `@type` | `TypeDecl` | Defines a refinement type (`BASE:` + `RULE:` predicates), algebraic `Record[...]`, tagged `Union[...]`, or `Enum[...]`. |
| `@cap` | `CapDecl` | Defines an authority capability token with explicit `ALLOW: [...]` and `DENY: [...]` operation lists. |
| `@extern` | `ExternDecl` | Binds a capability-checked C or WASI foreign function (`CAP:`, `OP:`, `ABI:`, `SYMBOL:`) returning mandatory `<Origin:External>` tainted data. |
| `@infer` | `InferDecl` | Binds a bounded neural inference step (`MODEL:`, `BUDGET:`, `PROMPT:`, `VERIFY:`, `FALLBACK:`) returning mandatory `<Origin:Model, Conf>=p>` tainted data. |
| `?hole` | `HoleDecl` | Declares an unimplemented architectural contract (`IN:`, `OUT:`, `CAPS:`, `BUDGET:`, `SPEC:`) for Zero-Trust multi-agent delegation. |
| `@node` | `NodeDecl` | Declares a complete verifiable capsule containing both contract (`IN:`, `OUT:`, `CAPS:`, `BUDGET:`, optional `DOMAIN:`/`TIER:`, `SPEC:`) and implementation (`BODY:` + `RET`). |
| `@fill` | `FillDecl` | Supplies an agent-attributed `BODY:` + `RET` implementation (`@fill #hole_id BY Agent[...]`) for a declared `?hole`. |
| `@equiv` | `EquivDecl` | Asserts mathematical input-output equivalence between two capsules (`@equiv #node_a #node_b`) checked via differential SMT or fuzzing. |

### 2.3. Complete Normative EBNF / GBNF Grammar Productions

The grammar below is the complete normative `LL(1)` specification of AXIOM-0 `v2.0.0 GA`, uniting the constrained-decoding baseline (`spec/axiom0_v0.1.gbnf`) with all domain-profile declarations and opcodes accepted by `AxiomLL1Parser` (`axiomc/lexer_parser.py`):

```ebnf
root         ::= header nl decl+
header       ::= "!AXIOM v0.1 " profile
profile      ::= "@core" | "@edge" | "@stochastic" | "@verified"
               | "@systems" | "@tensor" | "@finance" | "@async" | "@multitheory"
capsule-dom  ::= "@core" | "@edge" | "@stochastic" | "@verified"
               | "@systems" | "@tensor" | "@finance" | "@async"

decl         ::= ( import-decl | type-decl | cap-decl | extern-decl
                 | infer-decl  | hole-decl | node-decl | fill-decl | equiv-decl ) nl

import-decl  ::= "@import " ( capsule-ref (" AS " hash-id)? | package-ref ) nl
capsule-ref  ::= "#h_" hex12
package-ref  ::= "#pkg_" hex16

type-decl    ::= "@type " hash-id nl
                 "  BASE: " base-type-expr nl
                 ("  RULE: " bool-expr nl)*

cap-decl     ::= "@cap " hash-id nl
                 "  ALLOW: [" ident-list? "]" nl
                 "  DENY: [" ident-list? "]" nl

extern-decl  ::= "@extern " hash-id nl
                 "  CAP: " hash-id nl
                 "  OP: " ident nl
                 "  ABI: " ("C" | "WASI") nl
                 "  SYMBOL: \"" ident "\"" nl
                 "  IN: [" param-list? "]" nl
                 "  OUT: " type-expr "<Origin:External>" nl
                 "  BUDGET: [" budget-list "]" nl

infer-decl   ::= "@infer " hash-id nl
                 "  IN: [" param-list? "]" nl
                 "  OUT: " type-expr "<Origin:Model, Conf>=" conf-lit ">" nl
                 "  MODEL: " expr nl
                 "  BUDGET: [" budget-list "]" nl
                 "  PROMPT: " string-lit nl
                 "  VERIFY: " bool-expr nl
                 "  FALLBACK: " expr nl

node-decl    ::= "@node " hash-id nl
                 "  IN: [" param-list? "]" nl
                 "  OUT: " type-expr nl
                 "  CAPS: [" hash-id-list? "]" nl
                 "  BUDGET: [" budget-list? "]" nl
                 ("  DOMAIN: " capsule-dom nl)?
                 ("  TIER: " tier nl)?
                 spec-block
                 body-block

hole-decl    ::= "?hole " hash-id nl
                 "  IN: [" param-list? "]" nl
                 "  OUT: " type-expr nl
                 "  CAPS: [" hash-id-list? "]" nl
                 "  BUDGET: [" budget-list? "]" nl
                 ("  DOMAIN: " capsule-dom nl)?
                 ("  TIER: " tier nl)?
                 spec-block

fill-decl    ::= "@fill " hash-id " BY " agent-meta nl
                 body-block

equiv-decl   ::= "@equiv " hash-id " " hash-id nl

tier         ::= "SMT_PROVED" | "FUZZ_100K" | "RUNTIME_CHECKED"

spec-block   ::= "  SPEC:" nl
                 ("    PRE: " bool-expr nl)*
                 ("    POST: " bool-expr nl)*
                 ("    INV: " bool-expr nl)*
                 ("    TEST: [" literal-list? "] => " num-lit nl)*

body-block   ::= "  BODY:" nl
                 ("    " reg " = " opcode (" " instr-args)? nl)+
                 "    RET " ret-expr nl

opcode       ::= "CONST" | "VAL" | "CONSTRUCT" | "PROJECT" | "UPDATE_LINEAR"
               | "GUARD" | "MATCH" | "RET"
               | "MAP" | "FILTER" | "FOLD" | "PAR_MAP"
               | "CALL" | "STATE_DELTA" | "INFER" | "GATE" | "HOLE"
               | "ADD" | "SUB" | "MUL" | "DIV" | "EQ" | "LT" | "GT"
               | "LOOP"
               | "BAND" | "BOR" | "BXOR" | "BNOT" | "SHL" | "SHR"
               | "FADD" | "FSUB" | "FMUL" | "FDIV" | "FCLAMP" | "FABS"
               | "DADD" | "DSUB" | "DMUL" | "DDIV"
               | "SPAWN" | "AWAIT" | "CHAN_NEW" | "SEND" | "RECV"
               | "PERSIST_LOAD" | "PERSIST_STORE" | "PERSIST_DELTA"
               | "LEN" | "SLICE" | "CONCAT" | "FIND" | "PARSE_INT" | "BYTES_VIEW"
               | "BV_TO_INT" | "INT_TO_DEC" | "DEC_TO_FLOAT"

param-list   ::= param (", " param)*
param        ::= ident ": " param-type
param-type   ::= "@cap" hash-id | type-expr ("<Origin:" ("External" | "Model") ">")?

budget-list  ::= budget-item (", " budget-item)*
budget-item  ::= ident ("<=" | ">=" | "==") [A-Za-z0-9_.$]+

hash-id      ::= "#" [A-Za-z_][A-Za-z0-9_]*
hash-id-list ::= hash-id (", " hash-id)*
ident        ::= [A-Za-z_][A-Za-z0-9_]*
ident-list   ::= ident (", " ident)*
reg          ::= "%" [A-Za-z0-9_]+
conf-lit     ::= "0." [0-9]+ | "1.0"
num-lit      ::= "-"? ("0x" [0-9a-fA-F]+ | [0-9]+ ("." [0-9]+)?)
string-lit   ::= "\"" [^"\\\r\n]* "\""
nl           ::= "\n"

Note on optional clause ordering in @node and ?hole: AxiomLL1Parser._parse_node and _parse_hole accept DOMAIN: and TIER: in either relative order (DOMAIN: then TIER:, or TIER: then DOMAIN:), while emit_l1 always canonicalizes DOMAIN: before TIER:.
# Chapter 3: Type System & Algebraic Data Model
AXIOM-0 features a value-oriented algebraic type system without implicit narrowing/widening coercions, subtyping, or nullability. Every type maps deterministically to a stack scalar or an Arena-managed descriptor in runtime/axiom_rt.h.
## 3.1. Scalar Primitives & Representation Widths
| AXIOM-0 Type | Domain Profile | C11 Runtime Type | Wasm 1.0 Type | Bitwidth & Arithmetic Semantics |
| --- | --- | --- | --- | --- |
| Int64 |  | int64_t | i64 | Signed two's-complement 64-bit integer ([-2^63, 2^63 - 1]). Overflow in C11 and direct x86-64/AArch64 traps with AX_ERR_ARITH_OVERFLOW (1005), including INT64_MIN / -1 and -INT64_MIN. |
| Bool |  | int64_t (0LL / 1LL) | i64 (0 / 1) | Logical truth value represented canonically as 0 (false) or 1 (true). |
| UInt8 |  | int64_t (masked & 0xFFULL) | i64 (masked & 0xFF) | Unsigned 8-bit modular bit-vector ([0, 255]). Verified in QF_BV as (_ BitVec 8). |
| UInt32 |  | int64_t (masked & 0xFFFFFFFFULL) | i64 (masked & 0xFFFFFFFF) | Unsigned 32-bit modular bit-vector ([0, 2^32 - 1]). Verified in QF_BV as (_ BitVec 32). |
| UInt64 |  | int64_t (64-bit unsigned cast) | i64 | Unsigned 64-bit modular bit-vector ([0, 2^64 - 1]). Verified in QF_BV as (_ BitVec 64). |
| Float32 |  | double (f32 in WGSL) | f64 (bit-cast in i64 ABI) | Finite floating-point scalar. Any NaN or +/-Inf result traps immediately with AX_ERR_FLOAT_NONFINITE (1014). |
| Float64 |  | double | f64 (bit-cast in i64 ABI) | Finite IEEE-754 binary64 floating-point scalar. Marshaled across ax_res_t via strict-aliasing-safe ax_f64_to_bits / ax_bits_to_f64. |

## 3.2. Exact Fixed-Point Types (Decimal and Decimal<S>)
Under the @finance profile (or @multitheory capsules with DOMAIN: @finance), monetary and ledger quantities use exact base-10 fixed-point arithmetic (parse_decimal_scale in axiomc/ast_nodes.py):

- Decimal: Shorthand for Decimal<4> (4 fractional decimal digits; scaling factor $10^4 = 10,000$).
- Decimal<S>: Parameterized exact decimal where integer scale $S \in {0, 1, 2, 3, 4, 5, 6}$ (scaling factor $10^S$). Scales outside 0..6 are rejected at parse/type check.
- Representation & Zero-Drift Lowering: Decimal literals such as 19.99 or 0.05 are parsed via decimal.Decimal (ROUND_DOWN, zero binary floating-point intermediate) into exact scaled int64_t integers (1999 and 5 under Decimal<2>).
- DADD and DSUB perform checked 64-bit signed addition and subtraction.
- DMUL computes the exact 128-bit intermediate product ((__int128)a * (__int128)b) / 10^S (ax_dec_mul_i64) and traps with AX_ERR_ARITH_OVERFLOW (1005) if the quotient exceeds Int64.
- DDIV checks b == 0 (AX_ERR_DIV_BY_ZERO, 1006), computes ((__int128)a * 10^S) / (__int128)b (ax_dec_div_i64), and checks Int64 quotient bounds.
## 3.3. Refinement Types (@type with RULE:)
A @type declaration with a scalar BASE: and one or more RULE: predicates defines a refinement type whose predicates use the keyword self:

@type #BasisPoints
  BASE: Int64
  RULE: self >= 0 AND self <= 10000

During formal verification (axiomc/smt_verifier.py), refinement rules are injected automatically into the SMT proof obligation:

- For every input parameter rate: #BasisPoints, self is substituted with rate and conjoined to the capsule's PRE: assumptions (rate >= 0 AND rate <= 10000).
- When a capsule declares OUT: #BasisPoints, self is substituted with OUT and added as a mandatory POST: proof obligation (TYPE_RULE(#BasisPoints)), ensuring no capsule can return an unverified #BasisPoints value.
## 3.4. Algebraic Data Types: Record, Union, Enum & Exhaustive MATCH
AXIOM-0 supports three structural algebraic @type forms:

- Product Types (Record[field1: Type1, field2: Type2, ...]):

@type #LineItem
  BASE: Record[qty: Int64, unit_cents: Int64]

@type #InvoiceSummary
  BASE: Record[header: #LineItem, label: Str, total_cents: Int64]

- Records may contain scalar fields, Str, Bytes, List/Slice, Map, Union/Enum, or nested #Record types (codegen_c.py emits strongly typed C11 typedef struct { ... } ax_rec_<Name>_t;).
- CONSTRUCT #InvoiceSummary [header: %0, label: "INV-01", total_cents: %1] statically verifies (TYPE_CHECK) that the exact set of declared fields is supplied—neither missing nor extraneous fields are permitted.
- PROJECT [%rec, total_cents] extracts a named field with static field-existence verification.
- Tagged Sum Types (Union[VarA: TypeA, VarB: TypeB, UnitVar, ...]):

@type #SettlementResult
  BASE: Union[Approved: Int64, Rejected: Int64, ManualReview]

- Lowered to ax_union_t ({ int32_t tag; int32_t _pad; int64_t payload; }) in C11 and a (tag_local, payload_local) i64 pair in WebAssembly 1.0.
- Constructed via CONSTRUCT #SettlementResult.Approved(%net) or CONSTRUCT #SettlementResult.ManualReview.
- Enumerations (Enum[TagA, TagB, TagC]):

@type #RiskTier
  BASE: Enum[Low, Medium, High]

- A payload-free specialization of Union assigning deterministic sequential zero-based integer tags (0, 1, 2, ...).
- Exhaustive Pattern Matching (MATCH):
- MATCH %u [Approved(v) => v, Rejected(code) => 0, ManualReview => 0] inspects a Union, Enum, or PARSE_INT result (__ParseResult with variants Ok and Err).
- Static pass MATCH_EXHAUSTIVENESS_CHECK verifies that either every declared variant of the target sum type is covered explicitly or a wildcard arm _ => <expr> is present, and rejects any unknown variant names. Non-exhaustive MATCH instructions fail compilation prior to codegen.
## 3.5. Arena-Scoped Composite & Handle Types
| Type | C11 Representation | Wasm 1.0 Representation | Description |
| --- | --- | --- | --- |
| Str | ax_str_t { const uint8_t* ptr; size_t len; } | Byte length / literal evaluation | Immutable, UTF-8 validated byte sequence managed inside the Linear Arena (NUL-terminated on arena concatenation/slicing for C FFI safety). |
| Bytes | ax_bytes_t { uint8_t* data; size_t len; } | Arena slice (len << 32) \| ptr | Raw unaligned byte buffer in the Linear Arena (0..255 per element, no UTF-8 constraint). |
| List<T> / Slice | ax_i64_slice_t { int64_t* data; size_t len; } | Packed i64 handle (len << 32) \| ptr | Contiguous Arena-allocated 64-bit element array supporting FBIP in-place mutation (UPDATE_LINEAR, MAP, PAR_MAP) and FILTER/FOLD. |
| Map<K,V> / Map | ax_map_t { int64_t* keys; int64_t* vals; size_t len; size_t cap; } | Arena table [len, cap, k0, v0, ...] | Arena-allocated deterministic associative array mapping Int64 keys to Int64 values (CONSTRUCT Map[k: v], UPDATE_LINEAR, FIND, LEN). |
| Stream | ax_stream_t* (ring buffer in Arena) | Arena ring buffer [cap, head, tail, count, data...] | Bounded FIFO channel under @async (BUDGET: [Queue<=K]) supporting CHAN_NEW, SEND, and RECV. |
| Task | ax_task_t (POSIX pthread_t + child arena) | Synchronous child frame + (tag<<32)\|err pair | Linear structured-concurrency handle produced by SPAWN under @async (BUDGET: [Tasks<=N]); must be consumed exactly once by AWAIT. |
| Persist | ax_persist_region_t + ax_tx_log_t | Dedicated linear memory region + tx_log_base | Transactional persistent Int64 slot array (BUDGET: [Persist<=NKB]) surviving across invocations with atomic commit on OK and rollback on trap. |

# Chapter 4: Domain Profiles & @multitheory Composition
To keep the core verification kernel minimal and decidable, specialized numeric theories, stochastic model calls, and concurrency primitives are partitioned into domain profiles enforced by PROFILE_ISOLATION_CHECK (axiomc/static_analyzer.py).
## 4.1. Domain Profile Matrix
| Profile | Formal Verification Theory & Engine | Permitted Domain Types | Permitted Domain-Specific Opcodes |
| --- | --- | --- | --- |
| @core | QF_LIA (z3.Solver() / SciPy HiGHS MILP) |  | Core 33 opcodes (CONST, VAL, ADD..GT, CONSTRUCT, PROJECT, UPDATE_LINEAR, GUARD, MATCH, MAP, PAR_MAP, FILTER, FOLD, LEN..BYTES_VIEW, CALL, STATE_DELTA, HOLE, LOOP, RET) |
| @edge | QF_LIA + tight static memory/latency budget |  | Same as @core (intended for freestanding / microcontroller / Wasm edge targets) |
| @verified | QF_LIA (strict formal contracts & fuel proofs) |  | Same as @core |
| @stochastic | QF_LIA + Epistemic Taint & GATE assumptions |  | Core opcodes + @infer declarations, INFER, and confidence-checked GATE |
| @systems | QF_BV (HiGHS-QF_BV-BitBlasted + (set-logic QF_BV)) |  | Core opcodes + BAND, BOR, BXOR, BNOT, SHL, SHR (modular unsigned wrap on ADD/SUB/MUL) |
| @tensor | Directed-Rounding IEEE-754 Intervals (Interval-IEEE754, QF_NRA export) |  | Core control/guard/loop + FADD, FSUB, FMUL, FDIV, FCLAMP, FABS |
| @finance | Scaled Exact Fixed-Point QF_LIA (Z3-SMT-Decimal / HiGHS-QF_LIA-Decimal) |  | Core opcodes + DADD, DSUB, DMUL, DDIV |
| @async | Compositional Assume-Guarantee QF_LIA + Queue/Persist symbolic state |  | Core opcodes + SPAWN, AWAIT, CHAN_NEW, SEND, RECV, PERSIST_LOAD, PERSIST_STORE, PERSIST_DELTA |
| @multitheory | Per-capsule dispatch across all engines above |  | Union of all opcodes + cross-domain conversions BV_TO_INT, INT_TO_DEC, DEC_TO_FLOAT |


Under any single-domain module header (e.g., !AXIOM v0.1 @finance), using a type or opcode belonging to another specialized domain (such as BAND or UInt32 from @systems, FADD from @tensor, or SPAWN from @async) triggers an immediate static rejection at stage PROFILE_ISOLATION_CHECK. Note that Bytes is permitted in @core and all other profiles for zero-copy binary payload handling, whereas UInt8, UInt32, UInt64, and bitwise opcodes require @systems (or DOMAIN: @systems inside @multitheory).
## 4.2. Multi-Theory Modules (!AXIOM v0.1 @multitheory) & effective_domain Resolution
Declaring !AXIOM v0.1 @multitheory enables heterogeneous pipelines—for example, a @systems binary packet parser feeding a @stochastic neural classifier, a @finance decimal fee calculator, and an @async transactional ledger commit within a single DAG.

Each @node (or ?hole) in a @multitheory module resolves its active domain via effective_domain(node, prog.profile) (axiomc/ast_nodes.py):

- Explicit DOMAIN: Clause (Recommended): If the capsule specifies DOMAIN: <profile> (any valid profile except @multitheory), that profile governs type isolation, arithmetic semantics, and SMT solver dispatch for that capsule.
- Deterministic Static Inference (When DOMAIN: is Omitted in @multitheory): The compiler inspects the capsule's opcodes and parameter/return types in strict priority order:
- @async if any @async opcode (SPAWN..PERSIST_DELTA) or Stream/Task/Persist type is present;
- @systems if any bitwise opcode (BAND..SHR) or UInt8/UInt32/UInt64 type is present;
- @tensor if any floating-point opcode (FADD..FABS) or Float32/Float64 type is present;
- @finance if any decimal opcode (DADD..DDIV) or Decimal/Decimal<S> type is present;
- @stochastic if INFER is present;
- @core otherwise.

Across @node -> @node calls (CALL #callee [...] or SPAWN #callee [...]), compositional verification proves the caller satisfies #callee's PRE: in the caller's theory (applying #callee's decimal scaling if #callee is @finance) and injects #callee's POST: into the caller's path assumptions.
## 4.3. Total Cross-Domain Conversion Opcodes
To prevent silent representation corruption across theory boundaries inside @multitheory DAGs, AXIOM-0 provides three explicit total conversion opcodes (0xE061..0xE063):

- %r = BV_TO_INT [x] (0xE061, <AX_BV2INT>): Converts an unsigned masked @systems bit-vector value (UInt8, UInt32, or non-negative UInt64 within 0..INT64_MAX) into a signed @core Int64. Preserves exact integer identity in QF_LIA.
- %r = INT_TO_DEC [x, S] (0xE062, <AX_INT2DEC>): Converts an Int64 integer quantity x into a scaled Decimal<S> fixed-point representation ($x \times 10^S$, where $S \in 0..6$; defaults to the capsule's decimal scale or 2 if omitted). Performs checked multiplication (ax_smul_i64) and traps with AX_ERR_ARITH_OVERFLOW (1005) + !AXIOM-TRAP-TRACE on 64-bit overflow.
- %r = DEC_TO_FLOAT [d, S] (0xE063, <AX_DEC2F64>): Converts a scaled Decimal<S> integer d into an IEEE-754 Float64 (((double)d) / 10^S) for @tensor scoring or normalization pipelines.
# Chapter 5: Complete Instruction Set Reference (L1 & L2 0xE000..0xE063)
Every AXIOM-0 structural directive, register index %0..%15, and executable opcode has a bijective 16-bit hexadecimal code in the Unicode Private Use Area (0xE000..0xE063) defined in L2_HEX (axiomc/ir.py). Both L2 single-token streams (encode_l2_stream / decode_l2_stream) and pure-binary L0 v2 (AX0\x02) graphs encode instructions directly using these 16-bit opcodes.
## 5.1. Master L2 Structural & Executable Opcode Table (0xE000..0xE063)
### 5.1.1. Structural Directives & Positional Registers (0xE000..0xE017, 0xE030..0xE03F, 0xE059, 0xE060)
| Hex Code | L2 Token | L1 Keyword | Role in L2 / L0 v2 Stream |
| --- | --- | --- | --- |
| 0xE000 | <AX_EXTERN> | @extern | Capability-FFI foreign function declaration header |
| 0xE001 | <AX_TYPE> | @type | Algebraic or refinement type declaration header |
| 0xE002 | <AX_CAP> | @cap | Capability authority declaration header |
| 0xE003 | <AX_NODE> | @node | Verified capsule declaration header |
| 0xE004 | <AX_INFER> | @infer | Neural cognitive node declaration header |
| 0xE005 | <AX_HOLE> | ?hole | Unimplemented Swarm contract declaration header |
| 0xE006 | <AX_FILL> | @fill | Worker implementation block header |
| 0xE007 | <AX_IN> | IN: | Positional input signature ($I0:Type0 $I1:Type1 ...) |
| 0xE008 | <AX_OUT> | OUT: | Return type signature |
| 0xE009 | <AX_CAPS> | CAPS: | Granted capability set |
| 0xE010 | <AX_SPEC> | SPEC: | Formal specification block opener |
| 0xE011 | <AX_PRE> | PRE: | Precondition predicate clause |
| 0xE012 | <AX_POST> | POST: | Postcondition predicate clause |
| 0xE013 | <AX_INV> | INV: | Inductive loop / state invariant clause |
| 0xE014 | <AX_BUDGET> | BUDGET: | Static/runtime resource budget envelope |
| 0xE015 | <AX_BODY> | BODY: | Flat SSA instruction sequence opener |
| 0xE016 | <AX_TEST> | TEST: | Concrete anti-reward-hacking vector ([in,...]=>out) |
| 0xE017 | <AX_TIER> | TIER: | Verification tier (SMT_PROVED, FUZZ_100K, RUNTIME_CHECKED) |
| 0xE030..0xE03F | <R0>..<R15> | %0..%15 | De Bruijn positional SSA register tokens |
| 0xE059 | <AX_IMPORT> | @import | Content-addressed Merkle capsule/package import |
| 0xE060 | <AX_DOMAIN> | DOMAIN: | Per-capsule theory selector under @multitheory |


(Note: Hex range 0xE00A..0xE00F is intentionally reserved/unassigned in the v0.1..v2.0.0 ISA layout.)
### 5.1.2. Complete Executable Instruction Table (53 Opcodes)
| Hex | L2 Token | L1 Opcode | L1 Operand Syntax | Domain Scope | Output Type | Static / SMT Verification & Runtime Trap Codes |
| --- | --- | --- | --- | --- | --- | --- |
| 0xE018 | <AX_CONST> | CONST |  |  |  | Literal range check; traps 1005 (ARITH_OVERFLOW) or 1014 (FLOAT_NONFINITE) |
| 0xE019 | <AX_VAL> | VAL |  |  |  | Desugared to canonical ADD/SUB/MUL in L0 hash; traps 1005 / 1014 |
| 0xE01A | <AX_CONSTRUCT> | CONSTRUCT |  |  |  | TYPE_CHECK (exact Record fields / valid Union variant); traps 1004 (MEM_BUDGET_EXCEEDED) |
| 0xE01B | <AX_PROJECT> | PROJECT |  |  |  | TYPE_CHECK on Record field; out-of-bounds Slice/Bytes index returns 0 (total, no OOB read) |
| 0xE01C | <AX_UPD_LIN> | UPDATE_LINEAR |  |  |  | FBIP liveness check (0-copy in-place if last use, else Arena CoW); traps 1004 / 1005 |
| 0xE01D | <AX_MAP> | MAP |  |  |  | HIGHER_ORDER_PURITY_CHECK & ARITY_CHECK (1 param) + SMT Assume-Guarantee; traps 1004/1005 |
| 0xE01E | <AX_FILTER> | FILTER |  |  |  | HIGHER_ORDER_PURITY_CHECK (1 param, keeps elements where #pred_fn != 0); traps 1004 |
| 0xE01F | <AX_FOLD> | FOLD |  |  |  | HIGHER_ORDER_PURITY_CHECK & ARITY_CHECK (2 params (acc, x)); traps 1005 |
| 0xE020 | <AX_GT> | GT |  |  |  | Relational a > b; bounded [0, 1] in SMT |
| 0xE021 | <AX_GUARD> | GUARD |  |  |  | Adds <bool_expr> to subsequent SMT path assumptions; traps 1001 (GUARD_FAILED, tag REJECTED) or returns base case |
| 0xE022 | <AX_GATE> | GATE |  |  |  | EPISTEMIC_GATE_CHECK (Conf>=p mandatory for Model taint); clears taint; traps 1002 or 1003 |
| 0xE023 | <AX_MATCH> | MATCH |  |  |  | MATCH_EXHAUSTIVENESS_CHECK (all variants or _ required); symbolic path split per arm |
| 0xE024 | <AX_CALL> | CALL |  |  |  | CAPABILITY_CHECK, EPISTEMIC_TAINT_CHECK, BUDGET_ENVELOPE_CHECK, SMT PRE/POST; traps 1007/1012/1013 |
| 0xE025 | <AX_PAR> | PAR_MAP |  |  |  | Data-parallel deterministic MAP (requires CAPS: [] on #pure_fn); FBIP in-place capable |
| 0xE026 | <AX_STATE> | STATE_DELTA |  |  |  | Checked additive state transition state_val + delta_val; traps 1005 |
| 0xE027 | <AX_INFER_OP> | INFER |  |  |  | INFER_DECL_CHECK + latency budget accumulation; output tainted until GATE |
| 0xE028 | <AX_HOLE_OP> | HOLE |  |  |  | SWARM_HOLE_CHECK + CAPABILITY_CHECK + compositional SMT PRE/POST against ?hole contract |
| 0xE029 | <AX_ADD> | ADD |  |  |  | Commutative in L0 hash; checked overflow (1005) in @core, modular 2^W mask in @systems |
| 0xE02A | <AX_SUB> | SUB |  |  |  | Checked overflow (1005) in @core, modular 2^W two's-complement in @systems |
| 0xE02B | <AX_MUL> | MUL |  |  |  | Commutative in L0 hash; linear in SMT_PROVED; checked overflow (1005) in @core |
| 0xE02C | <AX_DIV> | DIV |  |  |  | SMT_TOTAL_DIV_CHECK proves b != 0 statically; runtime traps 1006 (DIV_BY_ZERO) or 1005 (INT64_MIN/-1) |
| 0xE02D | <AX_EQ> | EQ |  |  |  | Equality test a == b |
| 0xE02E | <AX_LT> | LT |  |  |  | Signed less-than test a < b |
| 0xE02F | <AX_RET> | RET |  |  |  | Terminates capsule body; commits pending @async persist TX on OK, rolls back on error |
| 0xE040 | <AX_LOOP> | LOOP |  |  |  | FUEL_BUDGET_CHECK + SMT inductive INV: or exact unrolling (<=64); traps 1013 (FUEL_EXHAUSTED) |
| 0xE041 | <AX_BAND> | BAND |  |  |  | Commutative; exact bvand in QF_BV |
| 0xE042 | <AX_BOR> | BOR |  |  |  | Commutative; exact bvor in QF_BV |
| 0xE043 | <AX_BXOR> | BXOR |  |  |  | Commutative; exact bvxor in QF_BV |
| 0xE044 | <AX_BNOT> | BNOT |  |  |  | Bitwise complement (~a) & mask(W); exact bvnot in QF_BV |
| 0xE045 | <AX_SHL> | SHL |  |  |  | BITVECTOR_SHIFT_CHECK (0 <= k < W); traps 1015 (SHIFT_OOB) |
| 0xE046 | <AX_SHR> | SHR |  |  |  | Logical unsigned right shift (bvlshr); BITVECTOR_SHIFT_CHECK (0 <= k < W); traps 1015 |
| 0xE047 | <AX_FADD> | FADD |  |  |  | Commutative; directed-rounding interval [rd_down(a.lo+b.lo), rd_up(a.hi+b.hi)]; traps 1014 |
| 0xE048 | <AX_FSUB> | FSUB |  |  |  | Directed-rounding interval [rd_down(a.lo-b.hi), rd_up(a.hi-b.lo)]; traps 1014 |
| 0xE049 | <AX_FMUL> | FMUL |  |  |  | Commutative; 4-corner directed-rounding interval product; traps 1014 |
| 0xE04A | <AX_FDIV> | FDIV |  |  |  | SMT_INTERVAL_SAFETY_CHECK rejects if 0.0 in [b.lo, b.hi]; traps 1006 (b == 0.0) or 1014 |
| 0xE04B | <AX_FCLAMP> | FCLAMP |  |  |  | Clamps x to [lo, hi]; traps 1014 if non-finite |
| 0xE04C | <AX_FABS> | FABS |  |  |  | Absolute value fabs(x); interval [0.0, max(\|lo\|,\|hi\|)] if 0 in x; traps 1014 |
| 0xE04D | <AX_DADD> | DADD |  |  |  | Commutative; exact scaled Int64 addition; traps 1005 |
| 0xE04E | <AX_DSUB> | DSUB |  |  |  | Exact scaled Int64 subtraction; traps 1005 |
| 0xE04F | <AX_DMUL> | DMUL |  |  |  | Commutative; 128-bit (a * b) / 10^S; linear Euclidean axiom in QF_LIA; traps 1005 |
| 0xE050 | <AX_DDIV> | DDIV |  |  |  | 128-bit (a * 10^S) / b; SMT_TOTAL_DIV_CHECK proves b != 0; traps 1006 or 1005 |
| 0xE051 | <AX_SPAWN> | SPAWN |  |  |  | STRUCTURED_CONCURRENCY_CHECK (Tasks<=N, non-recursive, callee.caps <= caps, untainted); traps 1018 |
| 0xE052 | <AX_AWAIT> | AWAIT |  |  |  | Linear single-consumption check (no double-await, no orphan task); joins pthread and propagates errors |
| 0xE053 | <AX_CHAN_NEW> | CHAN_NEW |  |  |  | STREAM_BACKPRESSURE_CHECK (1 <= capacity <= Queue); allocates FIFO in Arena; traps 1004 |
| 0xE054 | <AX_SEND> | SEND |  |  |  | SMT_STREAM_BACKPRESSURE_CHECK proves count < cap; traps 1016 (BACKPRESSURE) |
| 0xE055 | <AX_RECV> | RECV |  |  |  | SMT_STREAM_EMPTY_CHECK proves count > 0; traps 1017 (STREAM_EMPTY) |
| 0xE056 | <AX_PLOAD> | PERSIST_LOAD |  |  |  | PERSIST_REGION_CHECK (0 <= slot < Persist/8); reads staged TX log first (read-your-own-writes); traps 1019 |
| 0xE057 | <AX_PSTORE> | PERSIST_STORE |  |  |  | PERSIST_REGION_CHECK + EPISTEMIC_TAINT_CHECK (tainted write forbidden); stages write in shadow log; traps 1019/1004 |
| 0xE058 | <AX_PDELTA> | PERSIST_DELTA |  |  |  | Checked read + delta + stage into TX shadow log (atomic rollback on any failure); traps 1019/1005 |
| 0xE05A | <AX_LEN> | LEN |  |  |  | Total byte length of Str/Bytes, element count of Slice, or key count of Map |
| 0xE05B | <AX_SLICE> | SLICE |  |  |  | Total clamped sub-range [max(0,start), min(len,end)] allocated in Arena ("" / empty if end <= start); traps 1004 |
| 0xE05C | <AX_CONCAT> | CONCAT |  |  |  | Arena concatenation of two Str values, two Bytes buffers, or two Slices; traps 1004 |
| 0xE05D | <AX_FIND> | FIND |  |  |  | Total search: first byte offset of needle in Str (-1 if absent), or value for key in Map (-1 if absent) |
| 0xE05E | <AX_PARSE_INT> | PARSE_INT |  |  |  | Total base-10 integer parser (ax_str_parse_i64): returns Ok(val) (tag 0), Err(1020) syntax (tag 1), or Err(1005) overflow (tag 2) |
| 0xE05F | <AX_BYTES_VIEW> | BYTES_VIEW |  |  |  | Zero-copy clamped sub-view of Bytes (or Arena copy from Str + clamped sub-view); traps 1004 |
| 0xE061 | <AX_BV2INT> | BV_TO_INT |  |  |  | Total conversion from masked unsigned bit-vector to Int64 |
| 0xE062 | <AX_INT2DEC> | INT_TO_DEC |  |  |  | Checked scaling %int_val * 10^S; traps 1005 (ARITH_OVERFLOW) |
| 0xE063 | <AX_DEC2F64> | DEC_TO_FLOAT |  |  |  | Total scaling ((double)%dec_val) / 10^S |

## 5.2. Detailed Semantics of Key Instruction Families
### 5.2.1. Expressions inside VAL, GUARD, and SPEC
Inside VAL <expr>, GUARD (<cond>), and SPEC: clauses (PRE:, POST:, INV:), the AST-whitelisted expression compiler (_compile_safe_c_expr in axiomc/codegen_c.py) permits:

- Integer, boolean (True, False), and (in @tensor / @finance) decimal/floating-point literals;
- In-scope input parameter identifiers and previously defined SSA registers %k;
- Arithmetic operators +, - (unary and binary), *;
- Bitwise operators &, |, ^, ~ (in integer/bit-vector expressions);
- Chained or simple relational comparisons ==, !=, <, <=, >, >=;
- Short-circuit logical connectives AND, OR, NOT (uppercase keywords);
- Total two-argument built-ins max(a, b) and min(a, b).

Division (/) is intentionally excluded from inline VAL expressions so that every division goes through the explicit DIV, FDIV, or DDIV opcode where static non-zero denominator verification and !AXIOM-TRAP-TRACE operand capture are enforced.
### 5.2.2. Fuel-Bounded Iteration (LOOP) & Self-Recursion
AXIOM-0 forbids unbounded while (true) loops and unrestricted mutual recursion. Iteration and recursion must satisfy Termination by Construction:

- Structured LOOP (0xE040):

%0 = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + 2] YIELD acc

- Requires BUDGET: [Steps<=N] with $1 \le N \le 1,000,000$ (FUEL_BUDGET_CHECK).
- The STEP [...] clause must update the exact same set of state variables initialized in [v: init, ...] (LOOP_SYNTAX_CHECK). State updates are simultaneous (all next expressions are evaluated against the current iteration's state before mutating loop variables, preventing ordering bugs across backends).
- Formal Verification (axiomc/smt_verifier.py):
- Inductive Mode (when SPEC: includes an INV: clause mentioning any loop state variable): The solver proves (1) Base Case: PRE => INV(init), (2) Inductive Step: PRE /\ INV(state) /\ WHILE(state) => INV(step(state)), and (3) Exit Postcondition: PRE /\ INV(state) /\ NOT WHILE(state) => POST(YIELD).
- Bounded Symbolic Unrolling Mode (when no loop INV: is given and Steps <= 64): The solver symbolically unrolls up to Steps iterations, proving both that POST holds on every reachable exit and that WHILE(state) is unsatisfiable (UNSAT) after Steps iterations (SMT_LOOP_FUEL_EXHAUSTION_CHECK). If Steps > 64 without an INV: clause, verification fails closed (SMT_UNKNOWN_FAIL_CLOSED).
- Runtime Fuel Enforcement: Every loop back-edge decrements ctx->fuel_remaining (C11), HDR_FUEL_REM (Wasm), r12 (x86-64), x19 (AArch64), or ax_fuel (WGSL/CUDA). Reaching 0 traps deterministically with AX_ERR_FUEL_EXHAUSTED (1013).
- Fuel-Bounded Self-Recursion (CALL #self [...]):
- _detect_node_call_cycles rejects all multi-node call cycles (#a -> #b -> #a) and rejects self-recursion (#f -> #f) unless #f declares BUDGET: [Steps<=N] ($N \ge 1$).
- In a self-recursive @node, a base-case GUARD (n > 0) ELSE RET 0 returns AX_TAG_OK(val=0) directly when the guard condition is false, while each recursive CALL #f [...] decrements the shared fuel counter.
### 5.2.3. Higher-Order Pure Collection Operators (#node as Operator)
MAP, PAR_MAP, FILTER, and FOLD operate in two modes:

- Scalar Shorthand Mode: MAP [%xs, scale, bias] (computes $x \cdot \text{scale} + \text{bias}$ via auto-vectorizable ax_simd_map_affine_i64), FILTER [%xs, threshold] (retains $x > \text{threshold}$), and FOLD [%xs, init] (computes $\text{init} + \sum x$).
- First-Class Pure #node Mode (Phase 13 AX-DATA):

%1 = PAR_MAP [%0, #score_item]
%2 = FILTER [%1, #is_eligible]
%3 = FOLD [%2, 0, #accumulate_total]

- HIGHER_ORDER_NODE_CHECK verifies the target #node exists.
- HIGHER_ORDER_PURITY_CHECK enforces CAPS: [] on the target #node, guaranteeing deterministic lock-free parallel evaluation across SIMD, CPU threads, and Wasm.
- HIGHER_ORDER_ARITY_CHECK enforces exactly 1 non-capability parameter for MAP/PAR_MAP/FILTER and 2 parameters (acc, elem) for FOLD.
- SMT_HIGHER_ORDER_PRE_CHECK proves the callee's PRE: holds for every statically constructed slice element and propagates the callee's POST: onto each mapped/folded element symbol.
### 5.2.4. Structured @async Concurrency, Streams & Transactional Persistence
Capsules operating in @async (or DOMAIN: @async under @multitheory) enforce three structural invariants:

- Zero Orphan Tasks & Linear Await (SPAWN / AWAIT): Every SPAWN #worker [...] requires BUDGET: [Tasks<=N] ($1 \le N \le 64$), checks worker.caps <= parent.caps, and registers an open linear Task handle. Every open Task must be consumed by AWAIT [%t] before RET; leaving a task un-awaited or awaiting a handle twice is rejected statically at STRUCTURED_CONCURRENCY_CHECK. In generated C11, if an intermediate instruction exits early (e.g., via GUARD or DIV_BY_ZERO), the compiler-injected epilogue iterates ax_open_tasks and calls pthread_join on every active child thread before returning, preventing dangling stack-arena pointers or thread leaks.
- Static & Runtime Stream Backpressure (CHAN_NEW / SEND / RECV): CHAN_NEW [K] requires BUDGET: [Queue<=Q] ($1 \le K \le Q \le 4096$). During symbolic execution, the SMT verifier tracks FIFO occupancy (SMT_STREAM_BACKPRESSURE_CHECK and SMT_STREAM_EMPTY_CHECK), rejecting static overflows or empty reads before runtime.
- Atomic Shadow-Log Persistence (PERSIST_LOAD / PERSIST_STORE / PERSIST_DELTA): Requires BUDGET: [Persist<=MKB] ($8\text{ B} \le M \le 1\text{ MB}$, providing $M / 8$ Int64 slots). Mutations never overwrite durable memory directly during capsule execution; they append (slot_idx, new_val) entries to a 128-entry shadow transaction log (ax_tx_log_t) consulted by subsequent PERSIST_LOAD operations (read-your-own-writes). The wrapper ax_invoke_data_<node> commits the shadow log to persist_slots_buf if and only if the capsule returns AX_TAG_OK, and discards the log (ax_tx_rollback) on any ERR or REJECTED outcome.
# Chapter 6: Specifications (SPEC), Resource Envelopes (BUDGET), ProofTier & Symbolic Synthesis (?c_)
## 6.1. Formal Contracts (PRE:, POST:, INV:) & Anti-Reward-Hacking TEST: Vectors
A SPEC: block defines up to four clause kinds:

- PRE: <bool_expr>: Input domain assumptions. Multiple PRE: lines are conjoined. Callers of #node (via CALL, SPAWN, MAP, PAR_MAP) or ?hole (via HOLE) must mathematically prove the callee's PRE: at the call site (SMT_NODE_CALL_PRE_CHECK, SMT_HOLE_PRE_CHECK, SMT_SPAWN_PRE_CHECK, SMT_HIGHER_ORDER_PRE_CHECK).
- POST: <bool_expr>: Output guarantees over OUT and input parameters. For union-wrapped returns such as RET Approved(%3), conditional implication syntax (OUT is Approved(v)) => (v >= 0 AND v <= 20000) binds v to the Approved payload. Multiple POST: clauses and AND/OR boolean combinations are negated (PRE /\ Guards /\ ¬POST) and checked for unsatisfiability (UNSAT). If SAT, the solver extracts a concrete counterexample (WITNESS:), computes the backward SSA FAULT_SLICE:, and emits a PINNED_TEST: suggestion and REPAIR_HOLE: scaffold.
- INV: <bool_expr>: Inductive loop invariant (when referencing LOOP state variables) or capsule-level state invariant (checked identically to POST: when no matching LOOP variable is present).
- TEST: [in0, in1, ...] => expected: Concrete input-output regression vectors evaluated directly on the AST (_check_spec_test_vectors in axiomc/smt_verifier.py and ax_verify_program in native/axiom_native.c) before SMT proof acceptance. TEST: vectors prevent specification reward-hacking—for example, an agent satisfying a weak inequality POST: OUT >= 0 by emitting RET 0 for a fee-calculation capsule is immediately rejected at SPEC_TEST_VECTOR_CHECK when TEST: [100, 15] => 85 fails.
## 6.2. Resource Envelopes (BUDGET:)
| Budget Key | Syntax Example | Static Verification Enforcement | Runtime Enforcement |
| --- | --- | --- | --- |
| Latency | Latency<=40ms | Transitive sum of @infer, @extern, ?hole, CALL #node, and SPAWN #node latency budgets checked against parent Latency (BUDGET_ENVELOPE_CHECK & axiom_step_check). | Measured in nanoseconds via CLOCK_MONOTONIC (!AXIOM-TELEMETRY LATENCY:); used as HTTP socket timeout on @infer backends. |
| Mem | Mem<=64KB | Sizes static arena_buf (min 64 B, default 65536 B) and Wasm linear memory pages (global $arena_cap). | Checked on every 64-byte-aligned bump allocation (ax_arena_alloc); exceeding capacity returns NULL and traps with AX_ERR_MEM_BUDGET_EXCEEDED (1004). |
| Calls | Calls<=2 | Transitive count of effectful @cap, @extern, ?hole, and #node calls checked statically (BUDGET_ENVELOPE_CHECK & PRUNE_BUDGET_EXCEEDED). | Tracked in tel.cap_calls and tel.extern_calls. |
| Steps | Steps<=32 | Mandatory ($1 \le N \le 10^6$) whenever LOOP or self-recursion is used (FUEL_BUDGET_CHECK); bounds SMT loop unrolling. | Hardware/context fuel counter decremented per step; traps at 0 with AX_ERR_FUEL_EXHAUSTED (1013). |
| Tasks | Tasks<=4 | Mandatory ($1 \le N \le 64$) for @async SPAWN (STRUCTURED_CONCURRENCY_CHECK). | Caps ax_open_tasks[64]; pthread_create failure traps with AX_ERR_TASK_BUDGET (1018). |
| Queue | Queue<=16 | Mandatory ($1 \le K \le 4096$) for @async CHAN_NEW (STREAM_BACKPRESSURE_CHECK). | Ring-buffer full check in ax_stream_send traps with AX_ERR_BACKPRESSURE (1016). |
| Persist | Persist<=4KB | Mandatory ($8\text{ B} \le M \le 1\text{ MB}$) for PERSIST_* (PERSIST_REGION_CHECK); static slot bounds check [0, M/8 - 1]. | Runtime slot bounds check traps with AX_ERR_PERSIST_OOB (1019); >128 staged writes traps with 1004. |
| Tokens | Tokens<=64 | Checked for syntax hygiene in @infer declarations. | Bounds neural completion length (n_predict / num_predict) in @infer backends. |

## 6.3. Verification Tiers (TIER:) & Differential Equivalence (@equiv)
Every @node and ?hole defaults to TIER: SMT_PROVED. When a capsule intentionally uses non-linear integer arithmetic (e.g., multiplying two symbolic input variables w * h) that lies outside decidable QF_LIA, the author must declare an explicit lower tier rather than silently bypassing verification:

- TIER: SMT_PROVED (Default, Highest Assurance): Full fail-closed formal proof in QF_LIA, QF_BV, or Interval-IEEE754 plus all concrete TEST: vectors. Any undecidable or non-linear obligation raises SMTUnknownError and rejects the capsule (SMT_UNKNOWN_FAIL_CLOSED).
- TIER: FUZZ_100K: Executes all concrete TEST: vectors followed by deterministic seeded boundary + random property testing (5,000 trials per verification pass in _run_fuzz_tier_verification, sampling boundary values [-1000..10000] and uniform [-10000, 10000]) checking PRE => (no DIV_ZERO / FUEL trap /\ POST /\ INV /\ TYPE_RULE).
- TIER: RUNTIME_CHECKED: Executes all concrete TEST: vectors at compile time and compiles every POST: predicate directly into runtime C11 and WebAssembly assertions immediately prior to RET, trapping with AX_ERR_POST_VIOLATED (1010) if any output violates POST: at runtime.

Differential Equivalence (@equiv #node_a #node_b): Verifies (EQUIV_DECL_CHECK + verify_equivalence) that #node_a and #node_b have matching input arities and produce identical outputs for all inputs satisfying their preconditions (PRE_a /\ PRE_b /\ (OUT_a != OUT_b) is UNSAT in SMT, or 0 divergences across 2,000 differential trials if either capsule uses FUZZ_100K). If a divergence exists, the solver returns the exact distinguishing input WITNESS:.
## 6.4. Symbolic Constant Holes (?c_<ident>) & CEGIS Synthesis
Models frequently emit the correct algorithmic structure while miscalculating exact boundary constants, scaling factors, or affine offsets. AXIOM-0 supports first-class symbolic integer constant holes matching \?c_[A-Za-z0-9_]+ inside instruction operands and RET expressions (axiomc/synth.py):

!AXIOM v0.1 @verified

@node #tiered_fee
  IN: [units: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: units >= 0 AND units <= 100
    POST: OUT >= 10 AND OUT <= 510
    TEST: [0] => 10
    TEST: [4] => 30
  BODY:
    %0 = MUL [units, ?c_rate]
    %1 = ADD [%0, ?c_base]
    RET %1

Invoking axiom synth file.ax --emit-l1 (or MCP tool axiom_synth) executes Counterexample-Guided Inductive Synthesis (CEGIS) (synthesize_program_cegis, up to 12 rounds):

- Seeds linear constraints over ?c_* from concrete TEST: vectors (or 0-point POST: instantiations when TEST: is empty) and solves for integer ?c_* bindings in [-1000000, 1000000] via HiGHS MILP.
- Substitutes the candidate constants into the AST and invokes the full formal verify_node_smt prover over the entire PRE: domain.
- If verify_node_smt returns a counterexample WITNESS:, CEGIS instantiates POST: at that witness point, adds the new linear cut to the synthesis system, and repeats until either verify_node_smt returns PROVED (SYNTHESIZED_PROVED, emitting concrete canonical L1 and its final #h_... Merkle hash) or the problem is proved infeasible (UNSAT_NO_SOLUTION).
# Chapter 7: Capability Security (@cap) & Epistemic Taint Isolation (@infer, @extern, GATE)
## 7.1. Capability Declarations (@cap) & Transitive Containment
Side effects in AXIOM-0 are mediated by explicit capability declarations:t@cap #LedgerALLOW: [ReadBalance, CommitPayout]DENY: [DropTable, NetworkExternal]


Static pass `CAPABILITY_CHECK` enforces four rules:
1. **Explicit Grant:** Every `@cap` name listed in a capsule's `CAPS: [...]` must be declared in the module.
2. **Pure Capsule Isolation:** If `CAPS: []`, any direct effectful `CALL cap.Op [...]` or `@extern` call is rejected (`Pure capsule attempted effectful CALL`).
3. **`DENY` Precedence & `ALLOW` Whitelisting:** In every `CALL handle.Op [...]` or `@extern` binding (`OP: Op`), if `Op` appears in the granted capability's `DENY:` list, compilation fails—even if `Op` also appears in `ALLOW:`. Otherwise, `Op` must appear in `ALLOW:`.
4. **Transitive Callee Containment:** Whenever capsule `A` invokes `#B` via `CALL #B`, `SPAWN #B`, or `HOLE #B`, `A`'s `CAPS:` must be a superset of `#B`'s `CAPS:` ($\text{CAPS}(B) \subseteq \text{CAPS}(A)$). Privilege escalation through helper capsules or child threads is statically impossible.

### 7.2. Neural Cognitive Nodes (`@infer`)

`@infer` embeds a bounded stochastic LLM/SLM invocation directly into the typed dataflow graph:

```text
@type #RiskVerdict
  BASE: Record[score: Int64, category: Int64]

@infer #classify_claim
  IN: [claim_text: Str<Origin:External>]
  OUT: #RiskVerdict<Origin:Model, Conf>=0.95>
  MODEL: Capability[FraudSLM] & Latency<=35ms
  BUDGET: [Latency<=35ms, Tokens<=64]
  PROMPT: "Evaluate claim fraud score (0..100) and category (1..3)"
  VERIFY: OUT.score >= 0 AND OUT.score <= 100
  FALLBACK: 0

- Mandatory Taint & Confidence Annotation: The OUT: clause of every @infer must include <Origin:Model, Conf>=p> with $0.0 \le p \le 1.0$.
- Epistemic Prompt Sandboxing: build_epistemic_prompt (axiomc/infer_bridge.py) wraps untrusted runtime strings inside <AXIOM_UNTRUSTED_DATA>...</AXIOM_UNTRUSTED_DATA> delimiters with an explicit non-execution contract.
- Schema-Derived Constrained Decoding (axiom infer-gbnf): When OUT: references a #Record, #Union, or #Enum, generate_return_gbnf compiles the AXIOM-0 type definition into an exact JSON-like .gbnf grammar passed to llama.cpp so the model is grammatically constrained to emit well-typed fields.
- Worst-Token Certainty Calibration: calibrate_certainty_bps converts token log-probabilities into basis points (0..10000) using the minimum token probability across the completion ($\text{round}(\exp(\min_i \text{logprob}_i) \times 10000)$), preventing high average confidence from masking a single uncertain numeric token.
## 7.3. Capability-FFI Foreign Bindings (@extern)
@extern binds C (ABI: C) or WebAssembly System Interface (ABI: WASI) functions under capability control:

@extern #sqlite_fetch_limit
  CAP: #Ledger
  OP: ReadBalance
  ABI: C
  SYMBOL: "sqlite3_ax_fetch_limit"
  IN: [account_id: Int64]
  OUT: Int64<Origin:External>
  BUDGET: [Latency<=5ms]

- EXTERN_TAINT_MANDATORY enforces at both parse time and static analysis that every @extern OUT: type carries <Origin:External>.
- In WebAssembly 1.0 codegen, @extern bindings compile to capability-namespaced imports (import "axiom:<Cap>" "<symbol>" ...), and AxiomWasmVM refuses module instantiation (WasmCapabilityDeniedError) if any required capability import is withheld by the host sandbox.
## 7.4. Transitive Epistemic Taint Lattice & Mandatory GATE Promotion
AXIOM-0 tracks epistemic provenance across a two-level security lattice:

- Unverified (Tainted): Any parameter annotated with <Origin:External> or <Origin:Model>, any register produced by INFER (Origin:Model(Unverified)), any register produced by CALL #extern (Origin:External(Extern:#id)), and any register derived transitively from a tainted operand via arithmetic, bitwise, string, collection, CONSTRUCT, PROJECT, MATCH, LOOP, HOLE, CALL #pure_node, or SPAWN/AWAIT.
- Verified (Untainted): Parameters without Origin:External|Model, constants, and registers produced by a well-formed GATE instruction.

Static Taint Sinks (EPISTEMIC_TAINT_CHECK): Any attempt to pass a tainted register into an effectful CALL cap.Op, CALL #extern, effectful CALL #node / SPAWN #node / HOLE #hole (where callee CAPS is non-empty), PERSIST_STORE, or PERSIST_DELTA is rejected at compile time—and excluded from valid token continuations at generation time by generate_scoped_gbnf.

GATE Promotion Barrier (0xE022):

%2 = GATE %1 REQUIRE (Conf>=0.95 AND score <= 80 AND category >= 1) ELSE RET Rejected(0)

- EPISTEMIC_GATE_CHECK verifies that GATE includes non-empty REQUIRE (...) and ELSE ... clauses, and—whenever the source register carries Model taint—explicitly checks Conf>=p.
- At runtime, GATE verifies status == 0, checks conf_bps >= p * 10000 (trapping with AX_ERR_GATE_LOW_CONFIDENCE, 1002, tag AX_TAG_REJECTED on failure), and evaluates every domain inequality in REQUIRE over scalar (val / OUT / risk) or #Record field names (trapping with AX_ERR_GATE_VERIFY_FAILED, 1003 on failure).
- In the SMT verifier, every arithmetic inequality inside REQUIRE (...) (excluding Conf>=...) is injected as a proven path assumption on the promoted register/record fields, enabling downstream POST: and callee PRE: proofs to succeed mathematically.
## 7.5. Complete Annotated Multi-Domain Executable Program
The following complete module (!AXIOM v0.1 @multitheory) demonstrates @type, @cap, @extern, @infer, per-capsule DOMAIN: composition (@systems + @stochastic + @finance), cross-domain BV_TO_INT / INT_TO_DEC, GATE taint promotion, and concrete TEST: vectors. It is accepted by axiom check:

!AXIOM v0.1 @multitheory

@cap #SettlementVault
  ALLOW: [QueryLimit, CommitWire]
  DENY: [RawSocket, DropLedger]

@extern #fetch_account_tier
  CAP: #SettlementVault
  OP: QueryLimit
  ABI: C
  SYMBOL: "vault_fetch_tier"
  IN: [acct_id: Int64]
  OUT: Int64<Origin:External>
  BUDGET: [Latency<=5ms]

@infer #risk_oracle
  IN: [memo: Str<Origin:External>]
  OUT: Int64<Origin:Model, Conf>=0.95>
  MODEL: Capability[RiskSLM] & Latency<=20ms
  BUDGET: [Latency<=20ms, Tokens<=32]
  PROMPT: "Output integer fraud risk score in 0..100"
  VERIFY: OUT >= 0 AND OUT <= 100
  FALLBACK: 100

@node #extract_flags
  IN: [packet_hdr: UInt32]
  OUT: UInt32
  CAPS: []
  BUDGET: [Latency<=1ms, Mem<=4KB]
  DOMAIN: @systems
  SPEC:
    PRE: packet_hdr >= 0 AND packet_hdr <= 65535
    POST: OUT >= 0 AND OUT <= 15
    TEST: [0x00F4] => 15
    TEST: [0x002A] => 2
  BODY:
    %0 = SHR [packet_hdr, 4]
    %1 = BAND [%0, 0x0F]
    RET %1

@node #compute_net_settlement
  IN: [gross: Decimal<2>, fee_rate: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  DOMAIN: @finance
  SPEC:
    PRE: gross >= 10.00 AND gross <= 5000.00 AND fee_rate >= 0.00 AND fee_rate <= 0.10
    POST: OUT >= 0.00 AND OUT <= 5000.00
    TEST: [100.00, 0.05] => 95.00
  BODY:
    %0 = DMUL [gross, fee_rate]
    %1 = DSUB [gross, %0]
    RET %1

@node #authorize_transfer
  IN: [acct_id: Int64, hdr_word: Int64, units: Int64, memo: Str<Origin:External>, vault: @cap#SettlementVault]
  OUT: Int64
  CAPS: [#SettlementVault]
  BUDGET: [Latency<=40ms, Mem<=16KB, Calls<=2]
  DOMAIN: @stochastic
  SPEC:
    PRE: acct_id >= 1 AND hdr_word >= 0 AND hdr_word <= 255 AND units >= 10 AND units <= 1000
    POST: OUT >= 0
  BODY:
    %0 = CALL #extract_flags [hdr_word]
    %1 = BV_TO_INT [%0]
    %2 = CALL #fetch_account_tier [acct_id]
    %3 = GATE %2 REQUIRE (val >= 1 AND val <= 10) ELSE RET Rejected(0)
    %4 = INFER #risk_oracle [memo]
    %5 = GATE %4 REQUIRE (Conf>=0.95 AND risk <= 50) ELSE RET Rejected(0)
    %6 = INT_TO_DEC [units, 2]
    %7 = ADD [%6, %1]
    %8 = CALL vault.CommitWire [%7, %3]
    RET %7
# Chapter 8: Known Language Limitations & Decidability Boundaries (v2.0.0 GA)
In keeping with scientific transparency, developers and autonomous agents targeting AXIOM-0 v2.0.0 GA must account for the following implementation boundaries:
## 8.1. Decidability & Formal Verifier Boundaries (axiomc/smt_verifier.py & multi_theory.py)
- Non-Linear Integer Multiplication Fail-Closed Behavior under SMT_PROVED: In QF_LIA (@core, @verified, @finance, @stochastic, @async), multiplying two symbolic input variables (e.g., %0 = MUL [width, height] or DMUL [price, dynamic_rate] where both operands depend on non-constant inputs) produces a degree-2 polynomial. Because general non-linear integer arithmetic (QF_NIA) is undecidable, _solve_lia_milp and the DMUL Euclidean axiomatizer fail closed with SMT_UNKNOWN_FAIL_CLOSED (Non-linear arithmetic (degree 2)). Capsules requiring symbolic variable-by-variable multiplication must declare TIER: FUZZ_100K or TIER: RUNTIME_CHECKED, or move floating-point products to @tensor (Interval-IEEE754).
- Constant Shift Counts in QF_BV (@systems): While the C11, Wasm, x86-64, AArch64, and GPU backends execute dynamic shift counts (%r = SHL [a, %k]) with runtime AX_ERR_SHIFT_OOB (1015) trapping, verify_systems_qfbv requires the shift amount in SHL / SHR under TIER: SMT_PROVED to be an integer literal in [0, W - 1] so bit-blasted wiring remains purely linear (Non-constant shift rejected fail-closed in QF_BV).
- Bounded Float64 Inputs & OUT <op> const Postconditions in @tensor: verify_tensor_intervals requires every Float32/Float64 input parameter to be bounded to a finite closed interval [lo, hi] via PRE: or GUARD (SMT_INTERVAL_FINITENESS_CHECK), and requires POST: atoms in @tensor capsules to compare OUT against a numeric constant (OUT >= 0.0, OUT <= 1.0). Relational postconditions between OUT and symbolic float inputs (e.g., OUT >= x) are not supported by the 5-level interval branch-and-bound subdivider and fail closed.
- Loop Unrolling Threshold (Steps <= 64 without INV:): A LOOP with BUDGET: [Steps<=N] where $N > 64$ must supply an explicit inductive INV: clause over the loop state variables; unrolling beyond 64 steps without INV: fails closed to prevent exponential path blowup.
- Symbolic String & Collection Theory Scope: LEN, CONCAT, PROJECT, MAP, FILTER, and FOLD are tracked with exact symbolic element lengths/values when operating on literals or CONSTRUCT-ed slices/maps within the same capsule. When Str, Slice, or Map values arrive as unconstrained external inputs, SLICE and FIND introduce bounded opaque integer symbols (LEN >= 0, FIND >= -1) rather than solving full string-automata equations (QF_S).
## 8.2. Lexical & Syntactic Restrictions
- Single-Line Instruction & Clause Framing: Because AxiomLexer tokenizes line-by-line, multi-line expressions split across line breaks are not permitted; each PRE:, POST:, TEST:, and %reg = OP args instruction must reside on a single logical line.
- String Literal Escape Restrictions: To guarantee zero C11 string-escape injection by construction (_c_str_literal and _validate_expr_hygiene), string literals "..." cannot contain backslashes (\), embedded double quotes ("), semicolons (;), C comment markers (/*, */), #, or raw newlines. Binary payloads containing arbitrary bytes (0x00..0xFF, including 0x3B ; or 0x5C \) must be constructed using CONSTRUCT Bytes[0x3B, 0x5C, ...] rather than ASCII string literals.
- Comma Splitting in Flat CONSTRUCT #Record Literals: CONSTRUCT #Rec [f1: v1, f2: v2] parses field initializers as key: register_or_expr pairs; nested composite fields must be constructed in their own preceding SSA register (%0 = CONSTRUCT #Inner [...]) and passed by register reference (%1 = CONSTRUCT #Outer [inner: %0, ...]), preserving flat SSA linearity.
## 8.3. Language Subset Differences Between axiomc (Full Reference) and axiom-native 2.0.0 (Standalone C11 Binary)
While axiomc implements 100% of the AXIOM-0 v2.0.0 GA language specification documented in Chapters 2–7, the zero-dependency single-file C11 compiler (native/axiom_native.c, 80,360 bytes stripped) implements a static-memory systems subset designed for freestanding / air-gapped deployment
