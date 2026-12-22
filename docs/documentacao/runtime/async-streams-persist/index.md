---
title: Structured @async Concurrency, Streams & Transactional Persistence (v0.10.0)
tier: reference
lang: pt
source: docs/async-streams-persist.md
html: documentacao/runtime/async-streams-persist/index.html
---

# Structured @async Concurrency, Streams & Transactional Persistence (v0.10.0)

AXIOM-0 v0.10.0 closes Gaps 3 & 4 under the isolated @async profile without touching the frozen @core:

- Structured Concurrency (SPAWN / AWAIT + BUDGET: [Tasks handles MUST be awaited exactly once before RET (orphan tasks and double-awaits are statically rejected by STRUCTURED_CONCURRENCY_CHECK).

- Native C11 executes real POSIX pthreads with isolated child arenas and automatic structured pthread_join cleanup on early error returns (0 orphan threads, 0 ASan/LSan leaks).

- Typed Bounded Streams with Static Backpressure (CHAN_NEW / SEND / RECV + BUDGET: [Queue
