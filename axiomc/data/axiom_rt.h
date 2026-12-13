/*
 * AXIOM-0 Native Zero-GC Runtime Header (runtime/axiom_rt.h)
 * Artifact: AX-ASYNC-001 (v0.10.0 — Structured @async Concurrency, Streams & Transactional Persistence)
 * License: Dual Apache-2.0 OR MIT
 */

#ifndef AXIOM_RT_H
#define AXIOM_RT_H

#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <limits.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <pthread.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(__GNUC__) || defined(__clang__)
  #define AX_LIKELY(x)   __builtin_expect(!!(x), 1)
  #define AX_UNLIKELY(x) __builtin_expect(!!(x), 0)
  #define AX_INLINE      static inline __attribute__((always_inline))
  #define AX_ALIGN64     __attribute__((aligned(64)))
  #define AX_RESTRICT    __restrict__
#else
  #define AX_LIKELY(x)   (x)
  #define AX_UNLIKELY(x) (x)
  #define AX_INLINE      static inline
  #define AX_ALIGN64
  #define AX_RESTRICT
#endif

typedef enum {
    AX_TAG_OK        = 0,
    AX_TAG_ERR       = 1,
    AX_TAG_REJECTED  = 2,
    AX_TAG_ESCALATED = 3
} ax_tag_t;

typedef enum {
    AX_ERR_NONE                 = 0,
    AX_ERR_GUARD_FAILED         = 1001,
    AX_ERR_GATE_LOW_CONFIDENCE  = 1002,
    AX_ERR_GATE_VERIFY_FAILED   = 1003,
    AX_ERR_MEM_BUDGET_EXCEEDED  = 1004,
    AX_ERR_ARITH_OVERFLOW       = 1005,
    AX_ERR_DIV_BY_ZERO          = 1006,
    AX_ERR_CAP_DENIED           = 1007,
    AX_ERR_INFER_FALLBACK       = 1008,
    AX_ERR_INVALID_SIZE         = 1009,
    AX_ERR_POST_VIOLATED        = 1010,
    AX_ERR_INVALID_UTF8         = 1011,
    AX_ERR_EXTERN_FAILED        = 1012,
    AX_ERR_FUEL_EXHAUSTED       = 1013,
    AX_ERR_FLOAT_NONFINITE      = 1014,
    AX_ERR_SHIFT_OOB            = 1015,
    AX_ERR_BACKPRESSURE         = 1016,
    AX_ERR_STREAM_EMPTY         = 1017,
    AX_ERR_TASK_BUDGET          = 1018,
    AX_ERR_PERSIST_OOB          = 1019,
    AX_ERR_PARSE_SYNTAX         = 1020,
    AX_ERR_KEY_NOT_FOUND        = 1021
} ax_err_t;

typedef struct {
    int32_t tag;
    int32_t err_code;
    int64_t val;
} ax_res_t;

AX_INLINE ax_res_t ax_ok(int64_t v) { ax_res_t r = { AX_TAG_OK, AX_ERR_NONE, v }; return r; }
AX_INLINE ax_res_t ax_err(int32_t tag, int32_t code, int64_t detail) { ax_res_t r = { tag, code, detail }; return r; }

typedef struct {
    uint32_t has_trace;
    uint32_t err_code;
    int32_t  reg_idx;
    int32_t  _pad;
    char     reg_name[16];
    char     op_name[24];
    int64_t  op0;
    int64_t  op1;
    int64_t  detail;
} ax_trap_trace_t;

typedef struct {
    uint64_t elapsed_ns;
    uint64_t arena_budget_bytes;
    uint64_t arena_peak_bytes;
    uint64_t arena_alloc_calls;
    uint64_t fbip_inplace_hits;
    uint64_t fbip_copy_fallbacks;
    uint64_t guard_checks;
    uint64_t guard_trips;
    uint64_t gate_checks;
    uint64_t gate_trips;
    uint64_t infer_calls;
    uint64_t cap_calls;
    uint64_t extern_calls;
    uint64_t budget_traps;
    uint64_t steps_executed;
    uint64_t fuel_budget;
    uint64_t tasks_spawned;
    uint64_t tasks_awaited;
    uint64_t stream_sends;
    uint64_t stream_recvs;
    uint64_t tx_commits;
    uint64_t tx_rollbacks;
    ax_trap_trace_t trap;
} ax_telemetry_t;

AX_INLINE void ax_record_trap(ax_telemetry_t* tel, uint32_t err_code, int32_t reg_idx, const char* reg_name, const char* op_name, int64_t op0, int64_t op1, int64_t detail) {
    if (AX_UNLIKELY(!tel || tel->trap.has_trace)) return;
    tel->trap.has_trace = 1U; tel->trap.err_code = err_code; tel->trap.reg_idx = reg_idx;
    tel->trap.op0 = op0; tel->trap.op1 = op1; tel->trap.detail = detail;
    if (reg_name) { strncpy(tel->trap.reg_name, reg_name, 15); tel->trap.reg_name[15] = '\0'; }
    if (op_name)  { strncpy(tel->trap.op_name, op_name, 23);  tel->trap.op_name[23] = '\0'; }
}

AX_INLINE uint64_t ax_clock_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

typedef struct {
    uint8_t*        base;
    size_t          capacity;
    size_t          offset;
    size_t          peak;
    bool            overflowed;
    ax_telemetry_t* telemetry;
} ax_arena_t;

AX_INLINE void ax_arena_init(ax_arena_t* a, uint8_t* buf, size_t cap, ax_telemetry_t* tel) {
    a->base = buf; a->capacity = cap; a->offset = 0; a->peak = 0; a->overflowed = false; a->telemetry = tel;
    if (tel) tel->arena_budget_bytes = (uint64_t)cap;
}

AX_INLINE void* ax_arena_alloc(ax_arena_t* a, size_t size) {
    if (AX_UNLIKELY(size > (SIZE_MAX - 63ULL))) {
        a->overflowed = true; if (a->telemetry) a->telemetry->budget_traps++; return NULL;
    }
    size_t aligned = (size + 63ULL) & ~63ULL;
    if (AX_UNLIKELY(aligned > (a->capacity - a->offset))) {
        a->overflowed = true; if (a->telemetry) a->telemetry->budget_traps++; return NULL;
    }
    void* ptr = a->base + a->offset;
    a->offset += aligned;
    if (a->offset > a->peak) {
        a->peak = a->offset; if (a->telemetry) a->telemetry->arena_peak_bytes = (uint64_t)a->peak;
    }
    if (a->telemetry) a->telemetry->arena_alloc_calls++;
    return ptr;
}

AX_INLINE void ax_arena_reset(ax_arena_t* a) { a->offset = 0; a->overflowed = false; }

typedef struct { const uint8_t* ptr; size_t len; } ax_str_t;
typedef struct { uint8_t* data; size_t len; } ax_bytes_t;

AX_INLINE ax_bytes_t ax_bytes_new(ax_arena_t* a, size_t len) {
    ax_bytes_t b = { NULL, 0 };
    if (len == 0) return b;
    uint8_t* p = (uint8_t*)ax_arena_alloc(a, len);
    if (AX_UNLIKELY(!p)) return b;
    b.data = p; b.len = len; return b;
}

AX_INLINE bool ax_utf8_validate(const uint8_t* s, size_t len) {
    if (!s && len > 0) return false;
    size_t i = 0;
    while (i < len) {
        uint8_t c = s[i];
        if (c <= 0x7F) { i += 1; }
        else if ((c & 0xE0) == 0xC0) {
            if (i + 1 >= len) return false;
            uint8_t c1 = s[i + 1];
            if ((c1 & 0xC0) != 0x80 || c < 0xC2) return false;
            i += 2;
        } else if ((c & 0xF0) == 0xE0) {
            if (i + 2 >= len) return false;
            uint8_t c1 = s[i + 1], c2 = s[i + 2];
            if ((c1 & 0xC0) != 0x80 || (c2 & 0xC0) != 0x80) return false;
            if (c == 0xE0 && c1 < 0xA0) return false;
            if (c == 0xED && c1 >= 0xA0) return false;
            i += 3;
        } else if ((c & 0xF8) == 0xF0) {
            if (i + 3 >= len) return false;
            uint8_t c1 = s[i + 1], c2 = s[i + 2], c3 = s[i + 3];
            if ((c1 & 0xC0) != 0x80 || (c2 & 0xC0) != 0x80 || (c3 & 0xC0) != 0x80) return false;
            if (c == 0xF0 && c1 < 0x90) return false;
            if (c > 0xF4 || (c == 0xF4 && c1 > 0x8F)) return false;
            i += 4;
        } else { return false; }
    }
    return true;
}

AX_INLINE ax_str_t ax_str_from_cstr(const char* cstr) {
    if (!cstr) { ax_str_t empty = { (const uint8_t*)"", 0 }; return empty; }
    ax_str_t s = { (const uint8_t*)cstr, strlen(cstr) }; return s;
}

AX_INLINE int64_t ax_str_len_i64(ax_str_t s) { return (int64_t)s.len; }
AX_INLINE bool ax_str_eq(ax_str_t a, ax_str_t b) {
    if (a.len != b.len) return false;
    return (a.len == 0) ? true : (memcmp(a.ptr, b.ptr, a.len) == 0);
}

AX_INLINE ax_str_t ax_str_concat_arena(ax_arena_t* arena, ax_str_t a, ax_str_t b, bool* ok) {
    ax_str_t empty = { NULL, 0 };
    if (AX_UNLIKELY(a.len > (SIZE_MAX - b.len - 1ULL))) { *ok = false; return empty; }
    size_t total = a.len + b.len;
    uint8_t* buf = (uint8_t*)ax_arena_alloc(arena, total + 1ULL);
    if (AX_UNLIKELY(!buf)) { *ok = false; return empty; }
    if (a.len > 0) memcpy(buf, a.ptr, a.len);
    if (b.len > 0) memcpy(buf + a.len, b.ptr, b.len);
    buf[total] = '\0'; *ok = true;
    ax_str_t out = { buf, total }; return out;
}

/* =========================================================================
 * Phase 10: Hierarchical Transactional Persistent Memory & Bounded Streams
 * ========================================================================= */
#define AX_TX_MAX_WRITES 128

typedef struct {
    int64_t* slots;
    size_t   num_slots;
} ax_persist_region_t;

typedef struct {
    size_t  slot_idx[AX_TX_MAX_WRITES];
    int64_t new_val[AX_TX_MAX_WRITES];
    size_t  count;
    bool    overflowed;
} ax_tx_log_t;

AX_INLINE int32_t ax_persist_read(const ax_persist_region_t* pr, const ax_tx_log_t* tx, int64_t slot, int64_t* out_val) {
    if (AX_UNLIKELY(!pr || slot < 0 || (size_t)slot >= pr->num_slots)) return AX_ERR_PERSIST_OOB;
    if (tx) {
        for (size_t i = tx->count; i > 0; --i) {
            if (tx->slot_idx[i - 1] == (size_t)slot) {
                *out_val = tx->new_val[i - 1];
                return AX_ERR_NONE;
            }
        }
    }
    *out_val = pr->slots[(size_t)slot];
    return AX_ERR_NONE;
}

AX_INLINE int32_t ax_persist_stage(const ax_persist_region_t* pr, ax_tx_log_t* tx, int64_t slot, int64_t val) {
    if (AX_UNLIKELY(!pr || !tx || slot < 0 || (size_t)slot >= pr->num_slots)) return AX_ERR_PERSIST_OOB;
    if (AX_UNLIKELY(tx->count >= AX_TX_MAX_WRITES)) { tx->overflowed = true; return AX_ERR_MEM_BUDGET_EXCEEDED; }
    tx->slot_idx[tx->count] = (size_t)slot;
    tx->new_val[tx->count]  = val;
    tx->count++;
    return AX_ERR_NONE;
}

AX_INLINE void ax_tx_commit(ax_persist_region_t* pr, ax_tx_log_t* tx, ax_telemetry_t* tel) {
    if (!pr || !tx || tx->count == 0) return;
    for (size_t i = 0; i < tx->count; ++i) {
        pr->slots[tx->slot_idx[i]] = tx->new_val[i];
    }
    tx->count = 0;
    if (tel) tel->tx_commits++;
}

AX_INLINE void ax_tx_rollback(ax_tx_log_t* tx, ax_telemetry_t* tel) {
    if (!tx || tx->count == 0) return;
    tx->count = 0;
    if (tel) tel->tx_rollbacks++;
}

typedef struct {
    int64_t* buf;
    size_t   cap;
    size_t   head;
    size_t   tail;
    size_t   count;
} ax_stream_t;

AX_INLINE ax_stream_t* ax_stream_new(ax_arena_t* a, int64_t cap) {
    if (AX_UNLIKELY(cap <= 0 || (size_t)cap > (SIZE_MAX / sizeof(int64_t)))) return NULL;
    ax_stream_t* st = (ax_stream_t*)ax_arena_alloc(a, sizeof(ax_stream_t));
    if (AX_UNLIKELY(!st)) return NULL;
    int64_t* buf = (int64_t*)ax_arena_alloc(a, (size_t)cap * sizeof(int64_t));
    if (AX_UNLIKELY(!buf)) return NULL;
    st->buf = buf; st->cap = (size_t)cap; st->head = 0; st->tail = 0; st->count = 0;
    return st;
}

AX_INLINE int32_t ax_stream_send(ax_stream_t* st, int64_t val, int64_t* out_len, ax_telemetry_t* tel) {
    if (AX_UNLIKELY(!st || st->count >= st->cap)) {
        if (tel) tel->budget_traps++;
        return AX_ERR_BACKPRESSURE;
    }
    st->buf[st->tail] = val;
    st->tail = (st->tail + 1U == st->cap) ? 0U : (st->tail + 1U);
    st->count++;
    if (out_len) *out_len = (int64_t)st->count;
    if (tel) tel->stream_sends++;
    return AX_ERR_NONE;
}

AX_INLINE int32_t ax_stream_recv(ax_stream_t* st, int64_t* out_val, ax_telemetry_t* tel) {
    if (AX_UNLIKELY(!st || st->count == 0U)) {
        return AX_ERR_STREAM_EMPTY;
    }
    *out_val = st->buf[st->head];
    st->head = (st->head + 1U == st->cap) ? 0U : (st->head + 1U);
    st->count--;
    if (tel) tel->stream_recvs++;
    return AX_ERR_NONE;
}

typedef struct {
    pthread_t thread;
    ax_res_t* res_ptr;
    bool      active;
    bool      joined;
} ax_task_t;

AX_INLINE void ax_task_join_if_open(ax_task_t* t, ax_telemetry_t* tel) {
    if (t && t->active && !t->joined) {
        pthread_join(t->thread, NULL);
        t->joined = true;
        if (tel) tel->tasks_awaited++;
    }
}

typedef enum {
    AX_VAL_I64    = 0,
    AX_VAL_F64    = 1,
    AX_VAL_STR    = 2,
    AX_VAL_BYTES  = 3,
    AX_VAL_RECORD = 4,
    AX_VAL_UNION  = 5,
    AX_VAL_LIST   = 6,
    AX_VAL_MAP    = 7
} ax_val_kind_t;

typedef struct {
    int32_t kind;
    int32_t count;
    int64_t fields[16];
    size_t  str_len;
    char    str_buf[512];
} ax_struct_out_t;

typedef struct {
    int64_t value;
    int32_t conf_bps;
    int32_t status;
    int32_t field_count;
    int32_t _pad;
    int64_t fields[8];
    char    str_buf[256];
} ax_infer_res_t;
typedef void (*ax_infer_fn_t)(int32_t infer_id, const char* input_text, int64_t aux_arg, ax_infer_res_t* out_res);
typedef int64_t (*ax_cap_fn_t)(int32_t cap_id, int32_t op_id, int64_t arg0, int64_t arg1);
typedef int64_t (*ax_extern_fn_t)(int32_t extern_id, int64_t arg0, int64_t arg1, int64_t arg2, int32_t* out_status);
typedef int64_t (*ax_extern_struct_fn_t)(int32_t extern_id, const char* str_arg, int64_t arg0, int64_t arg1, ax_struct_out_t* out_struct, int32_t* out_status);

typedef struct {
    ax_arena_t*          arena;
    ax_telemetry_t*      telemetry;
    ax_infer_fn_t        infer_bridge;
    ax_cap_fn_t          cap_bridge;
    ax_extern_fn_t       extern_bridge;
    uint64_t             fuel_remaining;
    ax_persist_region_t* persist;
    ax_tx_log_t*         tx;
    ax_struct_out_t*     struct_out;
    ax_extern_struct_fn_t extern_struct_bridge;
} ax_ctx_t;

/* Strict-aliasing-safe IEEE-754 bit-cast helpers (`@tensor`) */
AX_INLINE int64_t ax_f64_to_bits(double d) {
    int64_t bits = 0; memcpy(&bits, &d, sizeof(bits)); return bits;
}
AX_INLINE double ax_bits_to_f64(int64_t bits) {
    double d = 0.0; memcpy(&d, &bits, sizeof(d)); return d;
}
AX_INLINE double ax_fclamp_f64(double x, double lo, double hi) {
    return (x < lo) ? lo : ((x > hi) ? hi : x);
}

/* UB-free unsigned Bit-Vector shift helpers (`@systems`) */
AX_INLINE uint64_t ax_bv_mask(uint32_t bw) {
    return (bw >= 64U) ? UINT64_MAX : ((1ULL << bw) - 1ULL);
}
AX_INLINE uint64_t ax_bv_shl(uint64_t a, uint64_t k, uint32_t bw, bool* err) {
    if (AX_UNLIKELY(k >= (uint64_t)bw)) { *err = true; return 0ULL; }
    return (a << k) & ax_bv_mask(bw);
}
AX_INLINE uint64_t ax_bv_shr(uint64_t a, uint64_t k, uint32_t bw, bool* err) {
    if (AX_UNLIKELY(k >= (uint64_t)bw)) { *err = true; return 0ULL; }
    return ((a & ax_bv_mask(bw)) >> k) & ax_bv_mask(bw);
}

/* Exact 128-bit Fixed-Point Decimal helpers (`@finance`) */
AX_INLINE int64_t ax_dec_mul_i64(int64_t a, int64_t b, int64_t scale, bool* ovf) {
#if defined(__SIZEOF_INT128__)
    __int128 prod = (__int128)a * (__int128)b;
    __int128 q = prod / (__int128)scale;
    if (AX_UNLIKELY(q > (__int128)INT64_MAX || q < (__int128)INT64_MIN)) { *ovf = true; return 0; }
    return (int64_t)q;
#else
    int64_t prod = 0;
    if (AX_UNLIKELY(__builtin_mul_overflow(a, b, &prod))) { *ovf = true; return 0; }
    return prod / scale;
#endif
}

AX_INLINE int32_t ax_dec_div_i64(int64_t a, int64_t b, int64_t scale, int64_t* out) {
    if (AX_UNLIKELY(b == 0)) return AX_ERR_DIV_BY_ZERO;
#if defined(__SIZEOF_INT128__)
    __int128 num = (__int128)a * (__int128)scale;
    __int128 q = num / (__int128)b;
    if (AX_UNLIKELY(q > (__int128)INT64_MAX || q < (__int128)INT64_MIN)) return AX_ERR_ARITH_OVERFLOW;
    *out = (int64_t)q;
    return AX_ERR_NONE;
#else
    int64_t num = 0;
    if (AX_UNLIKELY(__builtin_mul_overflow(a, scale, &num))) return AX_ERR_ARITH_OVERFLOW;
    if (AX_UNLIKELY(num == INT64_MIN && b == -1)) return AX_ERR_ARITH_OVERFLOW;
    *out = num / b;
    return AX_ERR_NONE;
#endif
}

AX_INLINE bool ax_checked_add_i64(int64_t a, int64_t b, int64_t* out) {
#if defined(__GNUC__) || defined(__clang__)
    return !__builtin_add_overflow(a, b, out);
#else
    if ((b > 0 && a > INT64_MAX - b) || (b < 0 && a < INT64_MIN - b)) return false;
    *out = a + b; return true;
#endif
}

AX_INLINE bool ax_checked_sub_i64(int64_t a, int64_t b, int64_t* out) {
#if defined(__GNUC__) || defined(__clang__)
    return !__builtin_sub_overflow(a, b, out);
#else
    if ((b < 0 && a > INT64_MAX + b) || (b > 0 && a < INT64_MIN + b)) return false;
    *out = a - b; return true;
#endif
}

AX_INLINE bool ax_checked_mul_i64(int64_t a, int64_t b, int64_t* out) {
#if defined(__GNUC__) || defined(__clang__)
    return !__builtin_mul_overflow(a, b, out);
#else
    *out = a * b; return true;
#endif
}

AX_INLINE int32_t ax_checked_div_i64(int64_t a, int64_t b, int64_t* out) {
    if (AX_UNLIKELY(b == 0)) return AX_ERR_DIV_BY_ZERO;
    if (AX_UNLIKELY(a == INT64_MIN && b == -1)) return AX_ERR_ARITH_OVERFLOW;
    *out = a / b; return AX_ERR_NONE;
}

AX_INLINE int64_t ax_sadd_i64(int64_t a, int64_t b, bool* ovf) {
    int64_t r = 0; if (AX_UNLIKELY(!ax_checked_add_i64(a, b, &r))) { *ovf = true; return 0; } return r;
}
AX_INLINE int64_t ax_ssub_i64(int64_t a, int64_t b, bool* ovf) {
    int64_t r = 0; if (AX_UNLIKELY(!ax_checked_sub_i64(a, b, &r))) { *ovf = true; return 0; } return r;
}
AX_INLINE int64_t ax_smul_i64(int64_t a, int64_t b, bool* ovf) {
    int64_t r = 0; if (AX_UNLIKELY(!ax_checked_mul_i64(a, b, &r))) { *ovf = true; return 0; } return r;
}
AX_INLINE int64_t ax_sneg_i64(int64_t a, bool* ovf) {
    if (AX_UNLIKELY(a == INT64_MIN)) { *ovf = true; return 0; } return -a;
}
AX_INLINE int64_t ax_max_i64(int64_t a, int64_t b) { return a > b ? a : b; }
AX_INLINE int64_t ax_min_i64(int64_t a, int64_t b) { return a < b ? a : b; }

typedef struct { int64_t* data; size_t len; } ax_i64_slice_t;

AX_INLINE ax_i64_slice_t ax_slice_new_i64(ax_arena_t* a, int64_t signed_len) {
    ax_i64_slice_t s = { NULL, 0 };
    if (AX_UNLIKELY(signed_len < 0)) { if (a && a->telemetry) a->telemetry->budget_traps++; return s; }
    if (signed_len == 0) return s;
    size_t len = (size_t)signed_len;
    if (AX_UNLIKELY(len > (SIZE_MAX / sizeof(int64_t)))) { if (a && a->telemetry) a->telemetry->budget_traps++; return s; }
    int64_t* p = (int64_t*)ax_arena_alloc(a, len * sizeof(int64_t));
    if (AX_UNLIKELY(!p)) return s;
    s.data = p; s.len = len; return s;
}

AX_INLINE ax_i64_slice_t ax_slice_new(ax_arena_t* a, size_t len) {
    if (AX_UNLIKELY(len > (size_t)INT64_MAX)) {
        ax_i64_slice_t s = { NULL, 0 }; if (a && a->telemetry) a->telemetry->budget_traps++; return s;
    }
    return ax_slice_new_i64(a, (int64_t)len);
}

AX_INLINE ax_i64_slice_t ax_slice_update_inplace(ax_ctx_t* ctx, ax_i64_slice_t s, int64_t signed_idx, int64_t new_val) {
    if (AX_LIKELY(signed_idx >= 0 && (size_t)signed_idx < s.len && s.data != NULL)) s.data[(size_t)signed_idx] = new_val;
    if (ctx && ctx->telemetry) ctx->telemetry->fbip_inplace_hits++;
    return s;
}

AX_INLINE ax_i64_slice_t ax_slice_update_cow(ax_ctx_t* ctx, ax_i64_slice_t s, int64_t signed_idx, int64_t new_val) {
    ax_i64_slice_t copy = ax_slice_new(ctx->arena, s.len);
    if (AX_UNLIKELY(!copy.data && s.len > 0)) return copy;
    if (s.len > 0 && s.data != NULL) memcpy(copy.data, s.data, s.len * sizeof(int64_t));
    if (AX_LIKELY(signed_idx >= 0 && (size_t)signed_idx < copy.len)) copy.data[(size_t)signed_idx] = new_val;
    if (ctx && ctx->telemetry) ctx->telemetry->fbip_copy_fallbacks++;
    return copy;
}

AX_INLINE ax_i64_slice_t ax_simd_map_affine_i64(ax_arena_t* a, ax_i64_slice_t src, int64_t scale, int64_t bias, bool inplace, bool* ovf) {
    if (AX_UNLIKELY(!src.data || src.len == 0)) return src;
    int64_t* AX_RESTRICT dst_ptr = inplace ? src.data : (int64_t*)ax_arena_alloc(a, src.len * sizeof(int64_t));
    if (AX_UNLIKELY(!dst_ptr)) { ax_i64_slice_t empty = { NULL, 0 }; return empty; }
    const int64_t* AX_RESTRICT src_ptr = src.data;
    size_t n = src.len;
    if (inplace) {
        for (size_t i = 0; i < n; ++i) dst_ptr[i] = ax_sadd_i64(ax_smul_i64(dst_ptr[i], scale, ovf), bias, ovf);
    } else {
        for (size_t i = 0; i < n; ++i) dst_ptr[i] = ax_sadd_i64(ax_smul_i64(src_ptr[i], scale, ovf), bias, ovf);
    }
    ax_i64_slice_t out = { dst_ptr, n }; return out;
}

AX_INLINE int64_t ax_simd_fold_sum_i64(ax_i64_slice_t src, int64_t init_acc, bool* ovf) {
    int64_t acc = init_acc; const int64_t* AX_RESTRICT p = src.data; size_t n = src.len;
    for (size_t i = 0; i < n; ++i) acc = ax_sadd_i64(acc, p[i], ovf);
    return acc;
}

AX_INLINE ax_i64_slice_t ax_filter_gt_i64(ax_arena_t* a, ax_i64_slice_t src, int64_t threshold) {
    ax_i64_slice_t out = ax_slice_new(a, src.len);
    if (AX_UNLIKELY(!out.data && src.len > 0)) return out;
    size_t w = 0;
    for (size_t i = 0; i < src.len; ++i) { if (src.data[i] > threshold) out.data[w++] = src.data[i]; }
    out.len = w; return out;
}

typedef struct { int32_t tag; int32_t _pad; int64_t payload; } ax_union_t;


/* =========================================================================
 * Phase 13 (v1.1.0): Total String/Bytes Primitives, Zero-GC Map & Arena ABI
 * ========================================================================= */
AX_INLINE ax_str_t ax_str_slice_arena(ax_arena_t* arena, ax_str_t s, int64_t start, int64_t end, bool* ok) {
    ax_str_t empty = { (const uint8_t*)"", 0 };
    int64_t slen = (int64_t)s.len;
    if (start < 0) start = 0;
    if (end > slen) end = slen;
    if (end <= start) { if (ok) *ok = true; return empty; }
    size_t n = (size_t)(end - start);
    uint8_t* buf = (uint8_t*)ax_arena_alloc(arena, n + 1ULL);
    if (AX_UNLIKELY(!buf)) { if (ok) *ok = false; return empty; }
    memcpy(buf, s.ptr + (size_t)start, n);
    buf[n] = '\0';
    if (ok) *ok = true;
    ax_str_t out = { buf, n };
    return out;
}

AX_INLINE int64_t ax_str_find_i64(ax_str_t hay, ax_str_t needle) {
    if (needle.len == 0) return 0LL;
    if (needle.len > hay.len || !hay.ptr || !needle.ptr) return -1LL;
    size_t limit = hay.len - needle.len;
    for (size_t i = 0; i <= limit; ++i) {
        if (memcmp(hay.ptr + i, needle.ptr, needle.len) == 0) return (int64_t)i;
    }
    return -1LL;
}

AX_INLINE ax_union_t ax_str_parse_i64(ax_str_t s) {
    ax_union_t err_syn = { 1, 0, AX_ERR_PARSE_SYNTAX };
    ax_union_t err_ovf = { 2, 0, AX_ERR_ARITH_OVERFLOW };
    if (!s.ptr || s.len == 0) return err_syn;
    size_t i = 0;
    bool neg = false;
    if (s.ptr[0] == '-') { neg = true; i = 1; }
    else if (s.ptr[0] == '+') { i = 1; }
    if (i >= s.len) return err_syn;
    uint64_t acc = 0ULL;
    uint64_t limit = neg ? ((uint64_t)INT64_MAX + 1ULL) : (uint64_t)INT64_MAX;
    for (; i < s.len; ++i) {
        uint8_t c = s.ptr[i];
        if (c < '0' || c > '9') return err_syn;
        uint64_t d = (uint64_t)(c - '0');
        if (acc > (limit - d) / 10ULL) return err_ovf;
        acc = acc * 10ULL + d;
    }
    int64_t val = neg ? (acc == ((uint64_t)INT64_MAX + 1ULL) ? INT64_MIN : -(int64_t)acc) : (int64_t)acc;
    ax_union_t ok_u = { 0, 0, val };
    return ok_u;
}

AX_INLINE ax_bytes_t ax_bytes_from_str(ax_arena_t* arena, ax_str_t s, bool* ok) {
    ax_bytes_t b = { NULL, 0 };
    if (s.len == 0) { if (ok) *ok = true; return b; }
    uint8_t* p = (uint8_t*)ax_arena_alloc(arena, s.len);
    if (AX_UNLIKELY(!p)) { if (ok) *ok = false; return b; }
    memcpy(p, s.ptr, s.len);
    b.data = p; b.len = s.len;
    if (ok) *ok = true;
    return b;
}

AX_INLINE ax_bytes_t ax_bytes_view(ax_bytes_t src, int64_t start, int64_t length) {
    ax_bytes_t out = { NULL, 0 };
    if (!src.data || start < 0 || length <= 0 || (size_t)start >= src.len) return out;
    size_t avail = src.len - (size_t)start;
    size_t take = ((size_t)length < avail) ? (size_t)length : avail;
    out.data = src.data + (size_t)start;
    out.len = take;
    return out;
}

AX_INLINE ax_bytes_t ax_bytes_concat_arena(ax_arena_t* arena, ax_bytes_t a, ax_bytes_t b, bool* ok) {
    ax_bytes_t out = { NULL, 0 };
    if (AX_UNLIKELY(a.len > SIZE_MAX - b.len)) { if (ok) *ok = false; return out; }
    size_t total = a.len + b.len;
    if (total == 0) { if (ok) *ok = true; return out; }
    uint8_t* p = (uint8_t*)ax_arena_alloc(arena, total);
    if (AX_UNLIKELY(!p)) { if (ok) *ok = false; return out; }
    if (a.len > 0 && a.data) memcpy(p, a.data, a.len);
    if (b.len > 0 && b.data) memcpy(p + a.len, b.data, b.len);
    out.data = p; out.len = total;
    if (ok) *ok = true;
    return out;
}

AX_INLINE ax_i64_slice_t ax_slice_sub_arena(ax_arena_t* arena, ax_i64_slice_t s, int64_t start, int64_t end, bool* ok) {
    ax_i64_slice_t empty = { NULL, 0 };
    int64_t slen = (int64_t)s.len;
    if (start < 0) start = 0;
    if (end > slen) end = slen;
    if (end <= start) { if (ok) *ok = true; return empty; }
    size_t n = (size_t)(end - start);
    ax_i64_slice_t out = ax_slice_new(arena, n);
    if (AX_UNLIKELY(!out.data)) { if (ok) *ok = false; return empty; }
    memcpy(out.data, s.data + (size_t)start, n * sizeof(int64_t));
    if (ok) *ok = true;
    return out;
}

AX_INLINE ax_i64_slice_t ax_slice_concat_arena(ax_arena_t* arena, ax_i64_slice_t a, ax_i64_slice_t b, bool* ok) {
    ax_i64_slice_t empty = { NULL, 0 };
    if (AX_UNLIKELY(a.len > SIZE_MAX - b.len)) { if (ok) *ok = false; return empty; }
    size_t total = a.len + b.len;
    if (total == 0) { if (ok) *ok = true; return empty; }
    ax_i64_slice_t out = ax_slice_new(arena, total);
    if (AX_UNLIKELY(!out.data)) { if (ok) *ok = false; return empty; }
    if (a.len > 0 && a.data) memcpy(out.data, a.data, a.len * sizeof(int64_t));
    if (b.len > 0 && b.data) memcpy(out.data + a.len, b.data, b.len * sizeof(int64_t));
    if (ok) *ok = true;
    return out;
}

typedef struct {
    int64_t* keys;
    int64_t* vals;
    size_t   len;
    size_t   cap;
} ax_map_t;

AX_INLINE ax_map_t ax_map_new(ax_arena_t* a, size_t cap) {
    ax_map_t m = { NULL, NULL, 0, 0 };
    size_t c = (cap < 4ULL) ? 4ULL : cap;
    int64_t* ks = (int64_t*)ax_arena_alloc(a, c * sizeof(int64_t));
    int64_t* vs = (int64_t*)ax_arena_alloc(a, c * sizeof(int64_t));
    if (AX_UNLIKELY(!ks || !vs)) return m;
    m.keys = ks; m.vals = vs; m.len = 0; m.cap = c;
    return m;
}

AX_INLINE ax_map_t ax_map_put_inplace(ax_arena_t* a, ax_map_t m, int64_t k, int64_t v, bool* ok) {
    for (size_t i = 0; i < m.len; ++i) {
        if (m.keys[i] == k) { m.vals[i] = v; if (ok) *ok = true; return m; }
    }
    if (m.len >= m.cap) {
        size_t ncap = (m.cap == 0) ? 8ULL : (m.cap * 2ULL);
        ax_map_t nm = ax_map_new(a, ncap);
        if (AX_UNLIKELY(!nm.keys)) { if (ok) *ok = false; return m; }
        if (m.len > 0) {
            memcpy(nm.keys, m.keys, m.len * sizeof(int64_t));
            memcpy(nm.vals, m.vals, m.len * sizeof(int64_t));
            nm.len = m.len;
        }
        m = nm;
    }
    m.keys[m.len] = k; m.vals[m.len] = v; m.len++;
    if (ok) *ok = true;
    return m;
}

AX_INLINE int64_t ax_map_find_i64(ax_map_t m, int64_t k) {
    for (size_t i = 0; i < m.len; ++i) {
        if (m.keys[i] == k) return m.vals[i];
    }
    return -1LL;
}

#ifdef __cplusplus
}
#endif

#endif /* AXIOM_RT_H */
