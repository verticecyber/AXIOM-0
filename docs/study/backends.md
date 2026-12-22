---
title: Backends
tier: normative
lang: en
source: docs/study/backends.html
html: study/backends.html
---

Machine

    Evidence4 min

# Backends

One reference runtime. Everything else is labeled by how much of it has actually executed.

Source · README.md · backend maturity

| Target | In 0.9.0-alpha | Do not assume |
| C11 + axiom_rt.h | Primary. Checked 64-bit arithmetic, bounded arena. | A second silent semantics. |
| x86_64 ELF64 | Active scalar subset, local calls. Differential parity closed in phase 23. | Bit-for-bit identity with C11 beyond that evidence. |
| WebAssembly | Active. Int64 overflow and div-by-zero trap like C11. | Bit-for-bit parity. One documented DDIV case fails closed when an intermediate leaves Int64. |
| axiom-native | Experimental 22-opcode subset. Phase 22 closed its memory-safety gate. | That its check equals axiomc. It is not the oracle. |
| aarch64, WGSL, CUDA | Quarantined behind --experimental-target. | Silicon. |

Phase 21 (AX-MERKLE-SEC) closed content-addressed identity on 65d479f. Callers should bind to the callee's digest, not to the spelling of its name. A shared short digest is not a proof that two capsules behave the same, and this page is not a verifier.

    [PreviousAbstention](abstention.html)
    [NextAgents](agents.html)
