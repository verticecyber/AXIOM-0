---
title: Binary `L0 v2` (`AX0\x02`), `axiom-native` Subset & Experimental Targets (`0.9.0-alpha`)
tier: reference
lang: pt
source: docs/v2-l0-native-evals.md
html: documentacao/runtime/v2-l0-native-evals/index.html
---

# Binary `L0 v2` (`AX0\x02`), `axiom-native` Subset & Experimental Targets (`0.9.0-alpha`)

- Binary `L0 v2` (`AX0\x02`): Compact binary AST encoding (~39% smaller than `AX0\x01` L1-wrapped framing across the 55-capsule synthetic fixture). Scheduled for replacement by transitive 256-bit `AX0\x03` in Phase 21.

- `axiom-native` (`native/axiom_native.c`): Compact C11 subset compiler (`< 150 KB` stripped, dynamically linked against system `libc`) covering 22 scalar opcodes (`<= 16` nodes, `<= 128` instructions) with abstract interval checking. Memory and subset-rejection hardening scheduled in Phase 22.

- Experimental Targets (`axiomc/experimental/`): `aarch64`, `wgsl`, and `cuda` are unverified prototypes gated behind `--experimental-target`.
