# Algebraic Arena ABI, Higher-Order Collections & Structured I/O (`v1.1.0`)

AXIOM-0 `v1.1.0` closes Phase 13 (Gaps 17 & 18 — `AX-DATA`, governed by `AX-ADR-001`):

1. **Polymorphic Zero-GC Arena ABI (`ax_struct_out_t`, Nested `Record`s, `Map<K,V>`, `Str`, `Bytes`, `List<T>`):**
   - `@type` `Record` structs now emit real C11 typed fields (`ax_str_t`, `ax_bytes_t`, `ax_i64_slice_t`, `ax_map_t`, nested `ax_rec_<Sub>_t`, `ax_union_t`).
   - `@node` capsules return composite `Record`, `Str`, `Bytes`, `List`, and `Map` values via Zero-GC Arena handles with zero heap allocations and 0 ASan/UBSan/LSan leaks.
2. **Total String & Bytes Primitives (`0xE05A`–`0xE05F`):**
   - `LEN`, `SLICE`, `CONCAT`, `FIND`, `PARSE_INT` (total `Union[Ok: Int64, Err: Int64]` without exceptions), and `BYTES_VIEW` with lossless bidirectional `L0 <-> L1 <-> L2` transcoding.
3. **Higher-Order Pure Collections (`MAP`/`PAR_MAP`/`FILTER`/`FOLD` with `#node`):**
   - Accepts any statically verified pure `@node` (`CAPS: []`), enforcing `HIGHER_ORDER_PURITY_CHECK` and `HIGHER_ORDER_ARITY_CHECK`, Assume-Guarantee SMT proofs, and bit-for-bit C11 === WebAssembly 1.0 execution.
4. **Structured `@infer` with Type-Derived GBNF (`axiom infer-gbnf`, MCP `axiom_infer_gbnf`):**
   - Automatically compiles `#Record`, `#Union`, and `#Enum` schemas into strict `.gbnf` grammars for zero-copy constrained decoding with multi-field logprob confidence calibration and `GATE` verification.
