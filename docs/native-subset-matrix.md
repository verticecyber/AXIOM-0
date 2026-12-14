# Native Subset Matrix — `axiom-native` (Phase 22 `AX-NATIVE-SAFE`)

Normative disposition of every construct for the autonomous C11
compiler (`native/axiom_native.c`). The subset is **fail-closed**:
anything not listed as supported is rejected, never silently dropped,
truncated, or approximated.

Dispositions per command:

- `check` — gate (rc=2) → interval verifier → `INTERVAL_VERIFIED` on success.
- `build` / `run` — gate (rc=2) → emit/evaluate. No interval verdict.
- `hash` / `transcode` — identity/encoding only; no gate, no verdict.
  Parser hardening (syntax, identifiers, limits, source hygiene) applies
  to **all** commands.

Exit codes: `0` success · `1` syntax / verification rejection ·
`2` `UNSUPPORTED_IN_NATIVE_SUBSET: <reason>` (gate).

## Declarations

| Construct | check | build/run | hash/transcode |
|---|---|---|---|
| Header `!AXIOM v0.1 @<profile>` (exact version, known profile, no trailing tokens) | required | required | required |
| Profiles `@core @verified @systems @finance` | ✅ | ✅ | ✅ (others parse, gate rejects) |
| Profiles `@edge @stochastic @tensor @async @multitheory` | rc=2 | rc=2 | parse only |
| `@node` | ✅ | ✅ | ✅ |
| `@type`, `@cap`, `@extern`, `@infer`, `?hole`, `@fill`, `@import`, `@equiv` | rc=2 | rc=2 | recorded, ignored by native model |
| Node `CAPS: [<nonempty>]` / `@cap`-typed parameter | rc=2 | rc=2 | recorded |
| Effectful `CALL v.<op>` / `CALL @<extern>` | rc=2 | rc=2 | recorded |
| Proof tier `SMT_PROVED` or omitted | ✅ | ✅ | ✅ |
| Proof tier `RUNTIME_CHECKED` / `FUZZ_*` | rc=2 | ✅ (no verdict emitted) | ✅ |

## Opcodes

| Group | Opcodes | Disposition |
|---|---|---|
| Supported | `CONST VAL ADD SUB MUL DIV EQ LT GT BAND BOR BXOR BNOT SHL SHR DADD DSUB DMUL DDIV GUARD LOOP CALL (#internal)` | ✅ all commands |
| Known but unsupported | `CONSTRUCT PROJECT UPDATE_LINEAR MAP FILTER FOLD PAR_MAP GATE MATCH INFER HOLE SPAWN AWAIT CHAN_NEW SEND RECV PERSIST_LOAD PERSIST_STORE PERSIST_DELTA LEN SLICE CONCAT FIND PARSE_INT BYTES_VIEW BV_TO_INT INT_TO_DEC DEC_TO_FLOAT` | rc=2 (check/build/run); parsed+recorded for hash/transcode |
| Unknown token | anything else | rc=1 syntax error |

## Types

| Type family | Disposition |
|---|---|
| `Int64`, `UInt8`, `UInt32`, `UInt64` (incl. `<Origin:…>` annotations) | ✅ |
| `Decimal<S>` (S = 0..6, scaled integer evaluation) | ✅ |
| `Float32`, `Float64`, `Str`, `Bytes`, `Stream`, `Task`, `Persist`, `List<…>`, `Map<…>`, Record/Union types (`#Type` aliases) | rc=2 |

## Structural limits (parser-enforced, never silent)

| Limit | Value | On excess |
|---|---|---|
| Source size | 256 KiB | rc=1 |
| Line length | 4096 bytes | rc=1 |
| Nodes / instructions per node | 16 / 128 | rc=1 |
| Params (declared) | 8 | rc=1 |
| Params / CALL args (subset) | 6 | rc=2 |
| PRE / POST / INV / DECREASES clauses per node | 8 each | rc=1 (9th POST is an error, never dropped) |
| TEST vectors per node | 16 | rc=1 |
| Expression / name field length | 255 / 63 chars | rc=1 |
| Call-graph | acyclic | cycle = rc=2 |
| Evaluator recursion depth | 64 | err 1013 (fuel) |
| Interval analysis top | ±10^12 (saturating `__int128`) | overflow beyond top ⇒ unknown, POST undecided |

Identifiers are validated everywhere (`#name`, parameter names,
registers, call targets): `[A-Za-z0-9_]` plus `#`/`%` prefixes and `.`
in effectful targets. NUL bytes and invalid UTF-8 (RFC 3629) in the
source are rejected before parsing. Integer literals outside
`[−2^63, 2^63−1]` are rejected at evaluation/verification (`ok=false`),
never clamped; `−9223372036854775808` is representable exactly.

## Verdict semantics (`check`)

- `INTERVAL_VERIFIED` is emitted only when **every** `POST` and `INV`
  clause atom is decided true by interval analysis over the final
  parameter/OUT intervals. Undecided atoms (top interval, unsupported
  atom form, unknown variable, loop variables) reject fail-closed —
  the historical “skip when unbounded” behavior is gone.
- At least one `POST` clause per node is required: zero-obligation
  verdicts (no `SPEC:`, empty `SPEC:`, PRE-only, INV-only, TEST-only)
  are rejected as vacuous (peer re-audit blocker 1, round 2).
- Division by a possibly-zero interval and out-of-range shifts reject.
  Arithmetic domains are `__int128` saturating (no signed-overflow UB).
- `TEST` vectors are evaluated with fuel; every `CALL` hop spends fuel
  and recursion depth is capped at 64.
- Loop invariants over loop-local variables are **not** decidable by
  this analysis: `check` rejects such programs (rc=1) even though
  `build`/`run` execute them correctly with fuel. This is intentional
  fail-closed behavior, documented here rather than papered over.

## Emitters

| Target | Nodes | Overflow behavior |
|---|---|---|
| x86-64 ELF (direct) | all | dynamic code buffer; label/fixup tables bounded (256/512) → clean build failure, never corruption |
| AArch64 ELF (direct) | **1** (`nodes[0]`) | >1 node = rc=2; >2048 words = build failure (never truncated ELF) |
| Wasm (direct) | **1** | >1 node = rc=2; code buffer bounds follow from parser limits (128 instrs) |
| WGSL / CUDA (direct) | **1** | >1 node = rc=2; identifiers sanitized (no raw injection into generated code) |
| L0v3 transcode | all (nodes only; decl sections zeroed, pre-existing) | dynamic `ax_buf_t` grows to fit; OOM = failure |

Receipt JSON (`check --json`) escapes all interpolated strings.
Generated-code identifiers are sanitized at emission as defense in
depth beyond parser validation.

## `@cap` in the native subset

Native `check`/`build`/`run` refuse `@cap` authority entirely (rc=2):
the autonomous compiler has no policy/taint/GATE machinery and must
never manufacture a verdict for effectful calls. The Python C11 path
fail-closes independently: generated code returns
`AX_ERR_CAP_DENIED (1007)` when no host `cap_bridge` is installed
(Phase 20), and the governed cache requires an operator policy.

## Fuzz discipline

`tests/test_native_subset_matrix.py` runs ≥5,000 deterministic mutated
vectors (byte flips, truncations, insertions, line duplication, splices)
against an ASan/UBSan build: every vector must exit `0|1|2` with no
sanitizer output and no timeout.
