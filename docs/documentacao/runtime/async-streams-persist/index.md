---
title: Structured `@async` Concurrency, Streams & Transactional Persistence (`v0.10.0`)
tier: reference
lang: pt
source: docs/async-streams-persist.md
html: documentacao/runtime/async-streams-persist/index.html
---

# Structured `@async` Concurrency, Streams & Transactional Persistence (`v0.10.0`)

AXIOM-0 `v0.10.0` closes Gaps 3 & 4 under the isolated `@async` profile without touching the frozen `@core`:

- Structured Concurrency (`SPAWN` / `AWAIT` + `BUDGET: [Tasks<=N]`):

- Child tasks inherit and cannot exceed parent capabilities (`callee.caps <= parent.caps`) or task budgets.

- Linear `Task<T>` handles MUST be awaited exactly once before `RET` (orphan tasks and double-awaits are statically rejected by `STRUCTURED_CONCURRENCY_CHECK`).

- Native C11 executes real POSIX `pthreads` with isolated child arenas and automatic structured `pthread_join` cleanup on early error returns (0 orphan threads, 0 ASan/LSan leaks).

- Typed Bounded Streams with Static Backpressure (`CHAN_NEW` / `SEND` / `RECV` + `BUDGET: [Queue<=K]`):

- Fixed-capacity FIFO ring buffers allocated in the Zero-GC Linear Arena.

- Static SMT verifier proves queue safety (`SMT_STREAM_BACKPRESSURE_CHECK`); runtime traps deterministically with `AX_ERR_BACKPRESSURE` (1016) or `AX_ERR_STREAM_EMPTY` (1017).

- Hierarchical Transactional Memory (`PERSIST_LOAD` / `PERSIST_STORE` / `PERSIST_DELTA` + `BUDGET: [Persist<=NKB]`):

- Separates ephemeral per-call Linear Arena from durable Persistent Region slots surviving across invocations.

- All writes stage into a Zero-GC shadow transaction log (`ax_tx_log_t`) with read-your-own-writes; committed atomically only on `AX_TAG_OK`, rolled back atomically on any `GUARD`/`GATE`/`ERR`/`REJECTED` trap.
