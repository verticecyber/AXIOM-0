---
title: Multi-Theory Numeric Domains & Fuel-Bounded Loops (`v0.9.0`)
tier: reference
lang: pt
source: docs/numeric-and-fuel.md
html: documentacao/linguagem/numeric-and-fuel/index.html
---

# Multi-Theory Numeric Domains & Fuel-Bounded Loops (`v0.9.0`)

AXIOM-0 keeps `@core` minimal and canonical while enabling specialized numeric domains via isolated `@profile` modules:

- `@systems` (`QF_BV` Bit-Vectors): `UInt8`, `UInt32`, `UInt64`, `Bytes` (Zero-GC arena byte slices), and bitwise ops `BAND`, `BOR`, `BXOR`, `BNOT`, `SHL`, `SHR` verified by an exact bit-blasted `QF_BV` solver with static shift-bounds checking and `.smt2` export.

- `@tensor` (IEEE-754 Intervals): `Float32`, `Float64`, `FADD`, `FSUB`, `FMUL`, `FDIV`, `FCLAMP`, `FABS` verified by directed-rounding interval arithmetic (`nextafter`) with branch-and-bound subdivision proving absence of `NaN`, `Inf`, and division-by-zero.

- `@finance` (Exact Fixed-Point Decimal): `Decimal` (default scale `4`) and `Decimal<S>` (`S` in `0..6`) with `DADD`, `DSUB`, `DMUL`, `DDIV` lowered to exact scaled integer arithmetic in `QF_LIA` and 128-bit overflow-checked C11 / WebAssembly 1.0 with zero IEEE-754 penny drift.

- Fuel-Bounded Loops & Recursion (`BUDGET: [Steps<=N]`): Deterministic `LOOP [v: init] WHILE (cond) STEP [v: next] YIELD expr` and fuel-bounded self-recursion proved to terminate by construction (inductive `INV:` proof or exact bounded unrolling) and trapped with `AX_ERR_FUEL_EXHAUSTED` (1013) on both C11 and WebAssembly 1.0.
