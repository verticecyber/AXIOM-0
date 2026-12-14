# AXIOM-0 v0.9 — FROZEN LANGUAGE SPECIFICATION (Phase 25, AX-EVAL-REAL)

> **Status:** `FROZEN` as of 2026-12-14 on baseline `daff1aa` (Phases 17–24 `CLOSED_VERIFIED`). This file is the frozen copy of `spec/SPEC_v0.9_Semantic_Draft.md`; (amended 2026-12-14, post-cycle audit: `SMT_PROVED` requires a real `POST:` and at least one feasible normal exit — see §3) the draft remains the historical
> working document. Any semantic change to this specification requires a new
> remediation phase and a new freeze record — it must never be edited
> silently to match implementation drift (P0-29). The overview/freeze note
> lives in `spec/SPEC_v0.1_Language_Freeze.md`; the machine-checkable tables
> (profiles/opcodes) are the compiler tables from which `AXIOM_PRIMER.txt`
> is generated.

---

# AXIOM-0 Normative Semantic Specification (`v0.9-draft` — Phase 17 Semantic Oracle)

- **Document ID:** `SPEC-v0.9-DRAFT`
- **Version:** `0.9.0-alpha` (`0.9.0a0` Research Preview)
- **Role:** Versioned Semantic Oracle governing Phases 18 through 25 (`AX-PLAN-001 v5.1` Constraint #1)
- **Status:** `NORMATIVE_ORACLE_ACTIVE` (Frozen in Phase 25 as `spec/SPEC_v0.9.md`)

---

## 1. Scope & Explicit Out-of-Scope Boundaries (`0.9.x` Series)

### 1.1 Intended Domain
AXIOM-0 is an experimental domain-specific language (DSL) and intermediate representation (IR) for small, contract-checked Static Single Assignment (SSA) capsules enforcing machine-checkable preconditions/postconditions, static epistemic taint tracking, explicit capability bounds, and bounded linear-arena execution.

### 1.2 Explicitly Out of Scope in `0.9.x`
1. **Not a General-Purpose Replacement for Python, Rust, or C++:** AXIOM-0 does not target general application development (CRUD services, general CLI apps, complex text parsers, web servers, or ETL pipelines).
2. **No Interactive Debugger, No REPL, No Broad Standard Library, No Direct General I/O:** Capsules perform zero ambient file, socket, clock, or database I/O. All host interaction crosses explicit `@extern` or `@cap` boundaries provided by the embedding host.
3. **Experimental Codegen Targets Excluded from Production Claims:** `aarch64`, `wgsl`, and `cuda` live under `axiomc/experimental/` behind `--experimental-target` (`experimental_ack=true` in MCP) and carry **no** semantic-parity or silicon-verification guarantee unless executed on real target toolchains/emulators (`qemu-aarch64`, `naga`, `nvcc`) and verified against the differential oracle in Phase 23.
4. **Physical & Microarchitectural Side Channels Out of Scope:** Execution timing, CPU cache/branch-predictor timing, power consumption, host-observable early termination (`RET Rejected` vs. `ERR` budget traps), and returned `err_code` tags visible to the direct host caller are outside the `0.9.x` threat model.

---

## 2. Value Domains & Bit-Precise Arithmetic Semantics

Every scalar operation in AXIOM-0 has a deterministic mathematical outcome: either a single defined value in its target domain or a deterministic runtime/verification trap `(tag, err_code)`. Undefined Behavior (C signed overflow, unmasked shift UB, unguarded division by zero) is strictly forbidden across all verified backends.

### 2.1 `Int64` (Signed 64-Bit Two's-Complement Integer)
- **Domain:** `[-2^63, 2^63 - 1] = [-9223372036854775808, 9223372036854775807]`.
- **Literal Range Rule:** Integer literals outside `[-2^63, 2^63 - 1]` (or outside `[0, 2^64 - 1]` in `@systems` `UInt64`) MUST be rejected at parse/well-formedness time (`SyntaxErrorAxiom` / `ERR_LITERAL_RANGE`); silent clamping is forbidden.
- **Checked Operations (`@core`, `@edge`, `@verified`, `@stochastic`, `@async`):**
  - `ADD [a, b]`: Let `s = a + b` over mathematical integers. If `s` is outside `Int64`, traps with `(AX_TAG_ERR=1, AX_ERR_ARITH_OVERFLOW=1005)`; else yields `s`.
  - `SUB [a, b]` / `STATE_DELTA [a, b]`: Let `d = a - b` (or `a + b`). If outside `Int64`, traps with `(1, 1005)`.
  - `Unary -a`: If `a == -2^63`, traps with `(1, 1005)`; else yields `-a`.
  - `MUL [a, b]`: Let `p = a * b` over mathematical integers. If `p` is outside `Int64`, traps with `(1, 1005)`; else yields `p`.
  - `DIV [a, b]`:
    1. If `b == 0`, traps with `(AX_TAG_ERR=1, AX_ERR_DIV_BY_ZERO=1006)`.
    2. If `a == -2^63` and `b == -1`, traps with `(AX_TAG_ERR=1, AX_ERR_ARITH_OVERFLOW=1005)`.
    3. Otherwise yields **truncation toward zero** (`BVSDiv` / C11 `/` / x86 `idiv`): `sgn(a * b) * floor(|a| / |b|)`.
- **Formal Proof Obligation (`TIER: SMT_PROVED`, Phase 19+):** Modeled in `Z3 QF_BV` as `BitVec(64)`. A capsule is `PROVED` **if and only if** for all inputs satisfying `PRE:`, **zero** `1005` overflow traps and **zero** `1006` division-by-zero traps are reachable AND `POST:` holds on all exits.

### 2.2 `@systems` Modular Bit-Vectors (`UInt8`, `UInt32`, `UInt64`) & Shifts
- **Domains:** `[0, 2^W - 1]` for `W in {8, 32, 64}`.
- **Modular Arithmetic:** In `@systems`, `ADD`, `SUB`, `MUL` on `UIntW` wrap modulo `2^W` (`(a op b) mod 2^W`).
- **Bitwise Logic:** `BAND`, `BOR`, `BXOR`, `BNOT` (`(~a) & (2^W - 1)`) operate bit-wise over `W` bits.
- **Bit Shifts (`SHL [a, k]`, `SHR [a, k]`):**
  - If `k < 0` or `k >= W`, traps deterministically with `(AX_TAG_ERR=1, AX_ERR_SHIFT_OOB=1015)`.
  - Otherwise `SHL` computes `(a * 2^k) mod 2^W`, and `SHR` computes **logical unsigned right shift** `floor((a mod 2^W) / 2^k)`.

### 2.3 `@finance` Exact Scaled Fixed-Point (`Decimal<S>`, `S in {0..6}`)
- **Representation:** `Decimal` aliases `Decimal<4>`. A `Decimal<S>` value `v` is stored as an exact scaled integer `n` in `Int64` representing `v = n * 10^(-S)`. Scales `S` outside `{0..6}` are rejected statically.
- **Operations (128-Bit Intermediate `BitVec(128)` / `__int128`):**
  - `DADD [a, b]`, `DSUB [a, b]`: Checked `Int64` addition/subtraction on scaled integers; traps `(1, 1005)` on `Int64` overflow.
  - `DMUL [a, b]`: Computes exact product `P = a * b` in 128 bits and quotient `Q = trunc_zero(P / 10^S)`. If `Q` is outside `Int64`, traps `(1, 1005)`; else yields `Q`.
  - `DDIV [a, b]`: If `b == 0`, traps `(1, 1006)`. Otherwise computes exact numerator `N = a * 10^S` and quotient `Q = trunc_zero(N / b)`. If `Q` is outside `Int64`, traps `(1, 1005)`; else yields `Q`.
  - `INT_TO_DEC [x, S]`: Checked `x * 10^S`; traps `(1, 1005)` if outside `Int64`.

### 2.4 `@tensor` Finite IEEE-754 Floating-Point (`Float32`, `Float64`)
- **Non-Finiteness Trap Invariant:** Every input, literal, intermediate result (`FADD`, `FSUB`, `FMUL`, `FDIV`, `FCLAMP`, `FABS`), and `RET` value MUST satisfy `isfinite(x)` (`not isnan(x) and not isinf(x)`).
  - In `FDIV [a, b]`, if `b == 0.0` (including `+0.0` and `-0.0`), traps immediately with `(AX_TAG_ERR=1, AX_ERR_DIV_BY_ZERO=1006)`.
  - Any operation producing `NaN`, `+Inf`, or `-Inf` traps immediately with `(AX_TAG_ERR=1, AX_ERR_FLOAT_NONFINITE=1014)`.
- **Formal Verification Scope:** Sound directed-rounding IEEE-754 interval enclosure over closed finite input boxes declared in `PRE:`. Any unbounded input or undecided relational obligation rejects fail-closed (`UNKNOWN_TENSOR_INTERVAL`).

---

## 3. Verification Verdicts, Non-Vacuity & Termination Semantics

1. **Disjoint Verification Verdicts (No False `PROVED` Stamp — Enforced Phase 19):**
   - `PROVED`: Emitted **exclusively** when `TIER: SMT_PROVED` discharges all overflow, division, shift, fuel, invariant, and `POST:` obligations in `Z3`, AND passes non-vacuity (`SAT(PRE) == SAT`), AND admits at least one feasible normal exit (SAT of `PRE` ∧ path/`GUARD` conditions reaching `RET`), AND passes all concrete `TEST:` vectors. A capsule with no `POST:` (and no OUT type rules standing in for it) is never `PROVED` (post-cycle audit AX-A-001/002).
   - `UNKNOWN_TIMEOUT`: Emitted fail-closed (`rc = 1`) when `Z3` returns `unknown` or exceeds per-obligation (`2,000 ms`) / per-capsule (`5,000 ms`) timeout.
   - `FUZZ_BOUNDED_5K_OK`: Emitted for `TIER: FUZZ_BOUNDED` only when all `TEST:` vectors pass AND `>= 1,000` inputs satisfying `PRE:` are evaluated with zero traps/postcondition breaches (fewer than `1,000` valid samples rejects fail-closed).
   - `RUNTIME_CHECKED_ONLY`: Emitted for `TIER: RUNTIME_CHECKED`; compiles `POST:` predicates into runtime assertions (`AX_ERR_POST_VIOLATED = 1010`) across all executable backends.
   - `INTERVAL_VERIFIED`: Emitted by standalone `axiom-native` C11 abstract interval verifier on its supported subset (`Native_Approved <= Z3_Proved`); anything outside its subset exits with `rc = 2` (`UNSUPPORTED_IN_NATIVE_SUBSET`).
2. **Non-Vacuity & Module Completeness:** Empty modules (0 `@node`s) and any capsule claiming `SMT_PROVED` without `POST:` (or OUT type rules) are rejected. Contradictory `PRE:` (`SAT(PRE) == UNSAT`) rejects with `VACUOUS_PRE_REJECTED`; contradictory `GUARD`s leaving no feasible normal exit reject as vacuous paths.
3. **Loops, Fuel & Recursion:**
   - Multi-node recursion cycles are forbidden.
   - `LOOP` and self-recursion require `BUDGET: [Steps<=N]` (`1 <= N <= 10^6`). Every iteration/self-call decrements remaining fuel, trapping with `(1, AX_ERR_FUEL_EXHAUSTED=1013)` at `0`.
   - Under `TIER: SMT_PROVED`, loops with `Steps > 32` and all self-recursive capsules MUST supply an inductive `INV:` and a strictly decreasing non-negative ranking expression `DECREASES:` bounded by `Steps` (proving fuel exhaustion `1013` is unreachable).
4. **Compositional Assume-Guarantee Rule:** A `TIER: SMT_PROVED` caller may only call `#callee` nodes that are themselves `PROVED` (`SMT_PROVED`) in an acyclic DAG, after proving `PRE_callee` (without argument evaluation overflow).

---

## 4. Epistemic Taint Lattice, Policy-Governed `GATE` & Threat Model

### 4.1 Two-Point Taint Lattice & Structural Sources
- Lattice: `Verified < Tainted(Origin in {External, Model})`, join propagates `Tainted` across any dataflow or structural container (`Record` field, `Union` payload, `Slice`, `Map`, `Stream` via `SEND`/`RECV`).
- Mandatory `Tainted` sources: parameters annotated `<Origin:External>` or `<Origin:Model>` (including through `@type` aliases), `INFER` outputs, `CALL #extern` outputs, `PERSIST_LOAD` outputs, and calls to any `#node`/`?hole`/`SPAWN` returning tainted data.

### 4.2 Policy-Governed Declassification (`GATE`) & Capability Authority (`@cap`)
- Workers cannot self-grant `@cap` declarations or choose arbitrary `GATE` thresholds. Both are governed by an external Architect-signed policy (`policy.axpolicy.json`):
  - Every `GATE %src REQUIRE (pred) ELSE RET Rejected(...)` must: (a) reference `%src` (`val`/`OUT`/fields), (b) satisfy `Conf >= policy.min_conf` (with `conf_bps = 0` fail-closed whenever real token logprobs are unavailable), (c) satisfy `Z3` implication `pred => policy.required_bounds` and non-tautology `SAT(not pred)`, and (d) emit an auditable `!AXIOM-DECLASSIFY-AUDIT` record.
  - Invoking any `@cap` operation without an explicit host handler fails closed with `(1, AX_ERR_CAP_DENIED=1007)`.

### 4.3 Implicit-Flow Threat Model
- **In-Scope (Statically Blocked):** Conditional control flow (`GUARD`, `MATCH`, `LOOP WHILE`) on tainted predicates taints `pc_taint`, forbidding downstream `@cap`, `@extern`, `SPAWN`, `SEND`, and `PERSIST_STORE`/`DELTA`; tainted persistent `slot_idx`, tainted `Fill[n, v]` / `CHAN_NEW` sizes, tainted `Union` variant tags, and unescaped `@infer` prompt delimiters are blocked.
- **Out-of-Scope (Documented Boundary):** Timing/cache side channels, fuel/memory trap termination channels, and top-level `(tag, err_code)` observation by the direct host caller.

---

## 5. Normative Status Tags, Error Codes (`1001..1021`) & Resource Ceilings

### 5.1 Outcome Envelope `(tag, err_code, val)`
- `tag = 0` (`AX_TAG_OK`): Normal completion (`err_code = 0`); commits staged `@async` persistent shadow log.
- `tag = 1` (`AX_TAG_ERR`): Deterministic runtime trap; rolls back staged persistent shadow log.
- `tag = 2` (`AX_TAG_REJECTED`): Contract guard/gate/UTF-8 rejection; rolls back staged persistent shadow log.
- `tag = 3` (`AX_TAG_ESCALATED`): Policy escalation; rolls back staged persistent shadow log.

### 5.2 Complete Error Code Table
| Code | Symbolic Name | Tag | Normative Trigger |
| :---: | :--- | :---: | :--- |
| `0` | `AX_ERR_NONE` | `0` | Verified trap-free execution |
| `1001` | `AX_ERR_GUARD_FAILED` | `2` | `GUARD` predicate evaluated to false or `RET Rejected` |
| `1002` | `AX_ERR_GATE_LOW_CONFIDENCE` | `2` | `@infer` worst-token `conf_bps` below policy/gate threshold (or missing logprobs) |
| `1003` | `AX_ERR_GATE_VERIFY_FAILED` | `2` | Value failed `@infer VERIFY:` or `GATE REQUIRE` domain predicate |
| `1004` | `AX_ERR_MEM_BUDGET_EXCEEDED` | `1` | Linear Arena allocation exceeded `BUDGET: [Mem<=N]` or `>128` staged TX writes |
| `1005` | `AX_ERR_ARITH_OVERFLOW` | `1` | `Int64` or `Decimal<S>` overflow (incl. `INT64_MIN / -1` and `-INT64_MIN`) |
| `1006` | `AX_ERR_DIV_BY_ZERO` | `1` | Zero divisor in `DIV`, `DDIV`, or `FDIV` |
| `1007` | `AX_ERR_CAP_DENIED` | `1` | Missing host capability handler or denied capability operation |
| `1008` | `AX_ERR_INFER_FALLBACK` | `2` | `@infer` timeout, missing bridge, or malformed neural output |
| `1009` | `AX_ERR_INVALID_SIZE` | `1` | Invalid negative/oversized collection dimension |
| `1010` | `AX_ERR_POST_VIOLATED` | `1` | Runtime `POST:` assertion failed under `TIER: RUNTIME_CHECKED` |
| `1011` | `AX_ERR_INVALID_UTF8` | `2` | Input `Str` failed strict RFC 3629 UTF-8 validation |
| `1012` | `AX_ERR_EXTERN_FAILED` | `1` | `@extern` FFI bridge missing or returned non-zero error |
| `1013` | `AX_ERR_FUEL_EXHAUSTED` | `1` | `LOOP` or self-recursion exhausted `BUDGET: [Steps<=N]` |
| `1014` | `AX_ERR_FLOAT_NONFINITE` | `1` | `@tensor` operation produced `NaN`, `+Inf`, or `-Inf` |
| `1015` | `AX_ERR_SHIFT_OOB` | `1` | `SHL` or `SHR` count `k < 0` or `k >= W` |
| `1016` | `AX_ERR_BACKPRESSURE` | `1` | `SEND` on full bounded `Stream` (`count >= cap`) |
| `1017` | `AX_ERR_STREAM_EMPTY` | `1` | `RECV` on empty `Stream` (`count == 0`) |
| `1018` | `AX_ERR_TASK_BUDGET` | `1` | `SPAWN` OS thread failure or `Tasks<=N` exceeded |
| `1019` | `AX_ERR_PERSIST_OOB` | `1` | `PERSIST_*` slot index `< 0` or `>= Persist / 8` |
| `1020` | `AX_ERR_PARSE_SYNTAX` | `0` | Returned inside `PARSE_INT` `Union.Err(1020)` on non-integer string |
| `1021` | `AX_ERR_KEY_NOT_FOUND` | `0/1` | Reserved associative lookup miss diagnostic (`FIND` returns `-1`) |

### 5.3 Static Verifier & Parser Resource Ceilings (Enforced Phase 18+)
- `MAX_SOURCE_BYTES = 262,144` (256 KB), `MAX_LINE_BYTES = 4,096`, `MAX_AST_DEPTH = 32`, `MAX_AST_NODES = 256`, `MAX_CONJUNCTS = 128`, `Z3_OBLIGATION_TIMEOUT_MS = 2,000`, `Z3_CAPSULE_TIMEOUT_MS = 5,000`.

## 6. L0v3 Binary Identity, Cache & Signed Registry (Phase 21 `AX-MERKLE-SEC`)

### 6.1 Hash Layers
- **Intrinsic node identity**: `compute_node_merkle_hash` — alpha-normalized node payload (IN/OUT/CAPS/BUDGET/DOMAIN/TIER/PRE/POST/INV/DECREASES/TEST/BODY/RET), published as `#h3_<32hex>` (first 128 bits of SHA-256). `Latency` budget entries are informative metadata and never enter any hash. String literals canonicalize as `Q<len>:<content>` (byte length, content verbatim); register substitution and whitespace removal apply only outside literals, so `"a b"` and `"ab"` never collide.
- **Program identity**: `compute_program_hashes_v3` additionally binds the referenced `@cap` definitions, the transitive identities of callees (`CALL`/`SPAWN`/`MAP`/`FILTER`/`FOLD`/`PAR_MAP`), fill identities of used holes, and referenced `@extern`/`@infer`/`@type` definitions. Cyclic graphs use a deterministic `CYCLE:<name>` back-edge marker. Fill identity (`#f3_<32hex>`) binds the full hole contract, not only target/body/return.
- **Packages**: `#pkg3_<32hex>` = first 128 bits of SHA-256 over the L0v3 blob.

### 6.2 L0v3 Wire Format & Legacy Rejection
- Magic `AX0\x03`, `>I` payload length, SHA-256 of payload, then the pure-binary section layout (ULEB128 counts/strings, u16 opcodes, 16-byte intrinsic hash per node). Golden vectors live in `tests/golden/l0v3/`.
- Decoders are fail-closed: profile/tier/domain/ABI ids are strict (no laundering to defaults), every read is bounds-checked, ULEB128 is capped at 10 bytes/64 bits, trailing bytes are rejected, and the decoded AST must pass well-formedness validation. All decode failures raise `LegacyFormatUnsupportedError` (a `ValueError`).
- Legacy artifacts (`AX0\x01`, `AX0\x02`, `#h_<12hex>`, `#pkg_<16hex>`) are rejected at every public boundary (decoder dispatch, parser `@import`, registry fetch/ingest/link, cache manifests). There is no silent fallback or reinterpretation.

### 6.3 Compilation Cache (v3)
- Default directory `~/.cache/axiom0/v3` with mode `0700` (explicit dirs are tightened). Cache keys (`ax3_<32hex>`) are computed over transitive program hashes plus the operator policy hash.
- The per-directory HMAC secret (0600) and manifests are read with `O_NOFOLLOW`. On a hit, the `.so` bytes are read once, the HMAC is verified over exactly those bytes, and only a fresh private copy (0600, unlinked after load) is passed to `dlopen` — a pre-planted object is never executed.

### 6.4 Signed Registry Packages
- A capsule is the full transitive closure of its root; a package is the complete program. `link_program` hash-scopes imported names (`#nome__h3_<12hex>`) so consumer declarations cannot hijack imported behavior, and rewrites consumer references to the scoped root.
- Packages may be Ed25519-signed over SHA-256(blob) by a publisher/architect key. When an operator trust store (`trust_roots.json` + monotonic `revocations.json`, `axiomc/trust_store.py`) is configured for a registry, unsigned, unknown-signer, expired, wrong-role, revoked, or tampered packages are rejected fail-closed at publish and at fetch. Without a trust store, unsigned local-operator mode applies (the Phase 20 operator-channel semantics).

## 7. Native Subset & Fail-Closed Verifier (Phase 22 `AX-NATIVE-SAFE`)

Normative table: `docs/native-subset-matrix.md`. Summary:

- `axiom-native check|build|run` apply a subset gate before any verdict
  or emission: constructs outside the published subset (declarations
  beyond `@node`, `@cap` authority and effectful calls, unsupported
  opcodes/types/profiles, >6 integer parameters or call arguments,
  cyclic call graphs) are rejected with exit code `2` and
  `UNSUPPORTED_IN_NATIVE_SUBSET: <reason>`. Nothing outside the subset
  is silently dropped, truncated, or approximated. `hash`/`transcode`
  emit no verdict and are not gated, but parser hardening applies to
  every command.
- Parser hardening: header must be exactly `!AXIOM v0.1 @<known-profile>`;
  identifiers, registers, and call targets are charset-validated;
  every fixed-size field is length-checked (overflow is a syntax
  error, never a silent truncation — the 9th POST clause included);
  sources containing NUL bytes, invalid UTF-8, or exceeding 256 KiB are
  rejected before parsing. Integer literals outside
  `[−2^63, 2^63−1]` are rejected, never clamped (C11 side; the Python
  parser already enforces the same range).
- The `check` verdict is `INTERVAL_VERIFIED` (never unqualified
  `PROVED`, which is reserved for bit-precise SMT parity): every
  `POST`/`INV` atom must be decided true by `__int128` saturating
  interval analysis. Undecided atoms fail closed. `build`/`run` do not
  emit verdicts and execute LOOP programs under fuel.
- Resource bounds are explicit and fail clean: call depth ≤ 64 in the
  evaluator, fuel spent on every call hop, dynamic `ax_buf_t` in the
  L0 encoder, bounded label/fixup tables in the x86 emitter, and a
  hard word budget in the AArch64 emitter (overflow ⇒ build failure,
  never a truncated binary). Single-node emitters (AArch64/Wasm/GPU)
  reject multi-node programs with rc=2.

## 8. Backend Parity & Arity Contract (Phase 23 `AX-BACKEND-PARITY`)

- **Overflow parity**: `ADD`/`SUB`/`MUL`/`DADD`/`DSUB` trap `(1, 1005)`
  on Int64 overflow on every backend (C11, Wasm, x86_64) — never wrap.
  `DMUL` is exact in 128 bits everywhere (Wasm via limb `mul128`,
  x86_64/C11 via hardware/`__int128`): the quotient traps `(1, 1005)`
  iff it leaves Int64. `DDIV` is likewise exact on C11/x86_64/oracle;
  on Wasm (no i128 division in MVP) a scaling-overflow pre-check traps
  `(1, 1005)` when the intermediate `a*10^S` leaves Int64 even if the
  final quotient would fit — a documented fail-closed restriction of
  the Wasm leg (see `docs/project/auditoria-fase23/AX-PHASE23-001_RELATORIO.md`).
  `@systems` unsigned arithmetic wraps modulo 2^W by definition and
  never traps on overflow. `SHR` is the logical shift of §2.2 on every
  backend; shift counts outside `[0, W)` trap `(1, 1015)`.
- **Arity contract**: invoking a node requires exactly its scalar
  argument count (Union/Enum parameters consume two slots: tag +
  payload; `@cap`/`Str` parameters are not scalar). Python entry
  points (`AxiomMerkleCache.invoke_node`, structured invoke,
  `AxiomWasmVM.invoke`) raise `ValueError` on mismatch before
  executing — never out-of-bounds reads or silent zero-fill. Codegen
  backends reject over-wide signatures at emit time (x86_64: >6
  scalar params or CALL args; AArch64: >8).
- **Differential oracle**: `axiomc/semantic_oracle.py` evaluates nodes
  directly from the AST with exact integer semantics and the trap
  table above. The 4-way differential suite
  (`tests/adversarial/test_phase23_backend_parity_suite.py`) compares
  Oracle === C11 === Wasm === x86_64 ELF over >1,000 extreme cases
  and ≥2,000 generated programs; on traps it compares `(tag, err)`
  exactly and `val` only on success (trap-detail `val` conventions
  differ legitimately: x86_64 ELF traps carry `val=0`, C11/Wasm carry
  the guard instruction index).
- **Experimental backends** (AArch64/WGSL/CUDA) remain blocked from
  parity claims without real execution (qemu/naga/nvcc): codegen
  defects found by inspection are fixed (SP-relative AArch64 slots,
  WGSL 64-bit types, always-declared fuel), but no execution parity
  is asserted for them.

## 9. Authenticated Protocol, Capabilities & Tapes (Phase 24 `AX-PROTO-ZERO-TRUST`)

- **Capability tokens (axucan2)**: Ed25519-signed delegation chains
  (`axucan2.<payload>.<signature>`), each attenuation step signed by
  the current audience's key over the previous signature. Verifiers
  hold only public keys (`trusted_pubkeys` by DID, or the documented
  seed-derived shim) and can never mint. Every token carries a unique
  `jti` (`token_id`); a successful verification consumes it in the
  verifier's replay guard (single-use; entries expire with the
  token). Payloads are schema-strict (exact field types, no
  bool-as-int, no unknown keys). Attenuation may only narrrow:
  caps/allow ⊆ parent, deny ⊇ parent, holes ⊆ parent, expiry ≤
  parent, and budget keys must already exist in the parent with
  values ≤ parent. Fill enforcement counts **all** `CALL`s (local
  `#node` included) against `Calls`, and statically bounds total
  steps (LOOPs charged their declared Steps budget) and memory
  (register slots + literal text) against `Steps`/`Fuel`/`Mem` when
  present. Legacy `axucan1.` macaroons still verify for compatibility
  but minting always emits v2.
- **Swarm transport (`!AXIOM-MSG`)**: worker dispatch is authenticated
  **before** any worker execution — a server without a configured
  verifier refuses every dispatch (fail-closed); registry push/pull
  require a valid token whenever a verifier is configured. Optional
  mutual TLS 1.3 (`ssl_context` on server and client) wraps the
  socket before framing; plaintext remains the loopback dev mode.
  Framing is bounded (16 MiB cap, per-connection timeouts, bounded
  connection pool, per-connection dispatch rate limit) and malformed
  messages receive `MSG_ERROR` instead of killing the handler. The
  client mints a fresh token per attempt and validates that replies
  echo the requested hole/attempt/stream; accepted fills carry a
  `proof_digest` (SHA-256 of the exported SMT-LIB obligation).
- **Execution tapes**: `record_execution` can Ed25519-sign the tape
  Merkle root (`signing_key` + `signer_did`); `replay_execution`
  rejects empty/unknown target sets, verifies signatures when
  present or required (`require_signature`), and re-runs SMT
  verification on the decoded program before any backend replay —
  a tape can never be `VERIFIED_DETERMINISTIC` on zero backends or
  over an unprovable program.
- **MCP server**: graph commits are confined to `workspace_root`
  (realpath confinement, symlink escapes rejected); `transactional`
  is never caller-controlled; workspace ids cannot be clobbered.
  With role pubkeys configured, per-request axucan2 `role_token`s
  resolve to architect/worker — worker callers cannot apply
  `CONTRACT_CHANGE` upserts (spec weakening, TEST deletion) nor
  publish packages; without pubkeys the server runs in the legacy
  local-operator channel. `axiom_check` responses carry a verifiable
  proof artifact per capsule (`proofs[]`: exported SMT-LIB2 +
  `smt2_sha256`) instead of a bare `PROVED` string. Graph contract
  fingerprints include `TEST`/`DECREASES`, so deleting tests is a
  contract change by construction.
