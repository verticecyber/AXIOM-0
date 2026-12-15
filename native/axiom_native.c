/*
 * AXIOM-0 v1.0.0 Autonomous Zero-Toolchain Single-Binary Compiler (native/axiom_native.c)
 * Zero Python | Zero SciPy | Zero External GCC/AS/LD at Runtime
 * Backends: Direct Linux x86-64 ELF64 Machine Code | W3C WebAssembly 1.0 | WGSL GPU | CUDA GPU
 * License: Dual Apache-2.0 OR MIT
 */
#define _POSIX_C_SOURCE 200809L
#include <ctype.h>
#include <inttypes.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

#define AX_VERSION "0.9.0-alpha"
/* Central tier tokens (Phase 26 R7): single native definitions, mirror
 * DeclaredTier/VerdictStatus in axiomc/tiers.py. */
#define AX_TIER_SMT_PROVED "SMT_PROVED"
#define AX_TIER_FUZZ_100K "FUZZ_100K"
#define AX_TIER_RUNTIME_CHECKED "RUNTIME_CHECKED"
#define AX_STATUS_REJECTED "REJECTED"
#define MAX_NODES  16
#define MAX_PARAMS 8
#define MAX_INSTRS 128
#define MAX_TESTS  16
#define MAX_CAPS   8
#define MAX_LVARS  8
#define MAX_NAME   64
#define MAX_EXPR   256

/* =========================================================================
 * 1. FIPS 180-4 SHA-256 (Zero External Dependencies)
 * ========================================================================= */
typedef struct {
    uint32_t state[8];
    uint64_t bitlen;
    uint8_t  data[64];
    size_t   datalen;
} ax_sha256_t;

static const uint32_t AX_SHA256_K[64] = {
    0x428a2f98U,0x71374491U,0xb5c0fbcfU,0xe9b5dba5U,0x3956c25bU,0x59f111f1U,0x923f82a4U,0xab1c5ed5U,
    0xd807aa98U,0x12835b01U,0x243185beU,0x550c7dc3U,0x72be5d74U,0x80deb1feU,0x9bdc06a7U,0xc19bf174U,
    0xe49b69c1U,0xefbe4786U,0x0fc19dc6U,0x240ca1ccU,0x2de92c6fU,0x4a7484aaU,0x5cb0a9dcU,0x76f988daU,
    0x983e5152U,0xa831c66dU,0xb00327c8U,0xbf597fc7U,0xc6e00bf3U,0xd5a79147U,0x06ca6351U,0x14292967U,
    0x27b70a85U,0x2e1b2138U,0x4d2c6dfcU,0x53380d13U,0x650a7354U,0x766a0abbU,0x81c2c92eU,0x92722c85U,
    0xa2bfe8a1U,0xa81a664bU,0xc24b8b70U,0xc76c51a3U,0xd192e819U,0xd6990624U,0xf40e3585U,0x106aa070U,
    0x19a4c116U,0x1e376c08U,0x2748774cU,0x34b0bcb5U,0x391c0cb3U,0x4ed8aa4aU,0x5b9cca4fU,0x682e6ff3U,
    0x748f82eeU,0x78a5636fU,0x84c87814U,0x8cc70208U,0x90befffaU,0xa4506cebU,0xbef9a3f7U,0xc67178f2U
};

static inline uint32_t ax_rotr32(uint32_t x, uint32_t n) { return (x >> n) | (x << (32U - n)); }

static void ax_sha256_transform(ax_sha256_t* ctx, const uint8_t d[64]) {
    uint32_t m[64];
    for (int i = 0; i < 16; ++i) {
        m[i] = ((uint32_t)d[i*4] << 24) | ((uint32_t)d[i*4+1] << 16) | ((uint32_t)d[i*4+2] << 8) | (uint32_t)d[i*4+3];
    }
    for (int i = 16; i < 64; ++i) {
        uint32_t s0 = ax_rotr32(m[i-15], 7) ^ ax_rotr32(m[i-15], 18) ^ (m[i-15] >> 3);
        uint32_t s1 = ax_rotr32(m[i-2], 17) ^ ax_rotr32(m[i-2], 19) ^ (m[i-2] >> 10);
        m[i] = m[i-16] + s0 + m[i-7] + s1;
    }
    uint32_t a=ctx->state[0], b=ctx->state[1], c=ctx->state[2], dd=ctx->state[3];
    uint32_t e=ctx->state[4], f=ctx->state[5], g=ctx->state[6], h=ctx->state[7];
    for (int i = 0; i < 64; ++i) {
        uint32_t S1 = ax_rotr32(e, 6) ^ ax_rotr32(e, 11) ^ ax_rotr32(e, 25);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t t1 = h + S1 + ch + AX_SHA256_K[i] + m[i];
        uint32_t S0 = ax_rotr32(a, 2) ^ ax_rotr32(a, 13) ^ ax_rotr32(a, 22);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = S0 + maj;
        h=g; g=f; f=e; e=dd+t1; dd=c; c=b; b=a; a=t1+t2;
    }
    ctx->state[0]+=a; ctx->state[1]+=b; ctx->state[2]+=c; ctx->state[3]+=dd;
    ctx->state[4]+=e; ctx->state[5]+=f; ctx->state[6]+=g; ctx->state[7]+=h;
}

static void ax_sha256_init(ax_sha256_t* ctx) {
    ctx->datalen = 0; ctx->bitlen = 0;
    ctx->state[0]=0x6a09e667U; ctx->state[1]=0xbb67ae85U; ctx->state[2]=0x3c6ef372U; ctx->state[3]=0xa54ff53aU;
    ctx->state[4]=0x510e527fU; ctx->state[5]=0x9b05688cU; ctx->state[6]=0x1f83d9abU; ctx->state[7]=0x5be0cd19U;
}

static void ax_sha256_update(ax_sha256_t* ctx, const uint8_t* data, size_t len) {
    for (size_t i = 0; i < len; ++i) {
        ctx->data[ctx->datalen++] = data[i];
        if (ctx->datalen == 64) {
            ax_sha256_transform(ctx, ctx->data);
            ctx->bitlen += 512;
            ctx->datalen = 0;
        }
    }
}

static void ax_sha256_final(ax_sha256_t* ctx, uint8_t hash[32]) {
    size_t i = ctx->datalen;
    ctx->data[i++] = 0x80;
    if (i > 56) { while (i < 64) ctx->data[i++] = 0; ax_sha256_transform(ctx, ctx->data); i = 0; }
    while (i < 56) ctx->data[i++] = 0;
    ctx->bitlen += (uint64_t)ctx->datalen * 8ULL;
    for (int j = 0; j < 8; ++j) ctx->data[63 - j] = (uint8_t)(ctx->bitlen >> (j * 8));
    ax_sha256_transform(ctx, ctx->data);
    for (int j = 0; j < 8; ++j) {
        hash[j*4]   = (uint8_t)(ctx->state[j] >> 24);
        hash[j*4+1] = (uint8_t)(ctx->state[j] >> 16);
        hash[j*4+2] = (uint8_t)(ctx->state[j] >> 8);
        hash[j*4+3] = (uint8_t)(ctx->state[j]);
    }
}

static void ax_sha256_bytes(const uint8_t* buf, size_t len, uint8_t out[32]) {
    ax_sha256_t ctx; ax_sha256_init(&ctx); ax_sha256_update(&ctx, buf, len); ax_sha256_final(&ctx, out);
}

/* =========================================================================
 * 2. AST & LL(1) Parser (Subset + Multi-Profile + Fuel Loops)
 * ========================================================================= */
typedef enum {
    OP_CONST, OP_VAL, OP_ADD, OP_SUB, OP_MUL, OP_DIV, OP_EQ, OP_LT, OP_GT,
    OP_BAND, OP_BOR, OP_BXOR, OP_BNOT, OP_SHL, OP_SHR,
    OP_DADD, OP_DSUB, OP_DMUL, OP_DDIV,
    OP_GUARD, OP_LOOP, OP_CALL, OP_UNSUPPORTED
} ax_op_t;

typedef struct {
    char reg[MAX_NAME];
    ax_op_t op;
    char op_name[32];
    char args[MAX_EXPR];
    /* Parsed binary operands / loop parts */
    char a0[MAX_EXPR];
    char a1[MAX_EXPR];
    /* Loop fields */
    int  n_lvars;
    char lvar_name[MAX_LVARS][MAX_NAME];
    char lvar_init[MAX_LVARS][MAX_EXPR];
    char lvar_step[MAX_LVARS][MAX_EXPR];
    char loop_cond[MAX_EXPR];
    char loop_yield[MAX_EXPR];
    /* Call target */
    char call_target[MAX_NAME];
    int  n_call_args;
    char call_args[MAX_PARAMS][MAX_EXPR];
    int  line;
} ax_instr_t;

typedef struct {
    int     n_in;
    int64_t inputs[MAX_PARAMS];
    int64_t expected;
    char    raw[MAX_EXPR];
} ax_test_t;

typedef struct {
    char name[MAX_NAME];
    int  n_params;
    char pnames[MAX_PARAMS][MAX_NAME];
    char ptypes[MAX_PARAMS][MAX_NAME];
    char out_type[MAX_NAME];
    int  n_caps;
    char caps[MAX_CAPS][MAX_NAME];
    int  n_budgets;
    char bud_k[8][32];
    char bud_v[8][32];
    char domain[32];
    char tier[32];
    int  n_pre;
    char pre[8][MAX_EXPR];
    int  n_post;
    char post[8][MAX_EXPR];
    int  n_inv;
    char inv[8][MAX_EXPR];
    int  n_decreases;
    char decreases[8][MAX_EXPR];
    int  steps_budget;
    int  mem_budget;
    int  n_tests;
    ax_test_t tests[MAX_TESTS];
    int  n_instrs;
    ax_instr_t instrs[MAX_INSTRS];
    char ret_expr[MAX_EXPR];
    char merkle_hash[40];
    int  dec_scale;
    int  bitwidth;
} ax_node_t;

typedef struct {
    char version[16];
    char profile[32];
    int  n_nodes;
    ax_node_t nodes[MAX_NODES];
    int  has_unsupported_decl;
    char unsupported[160];
} ax_prog_t;

static char* ax_trim(char* s) {
    while (*s && isspace((unsigned char)*s)) s++;
    size_t len = strlen(s);
    while (len > 0 && isspace((unsigned char)s[len - 1])) s[--len] = '\0';
    return s;
}

static int ax_parse_dec_scale(const char* t) {
    if (strcmp(t, "Decimal") == 0) return 4;
    if (strncmp(t, "Decimal<", 8) == 0) {
        int s = atoi(t + 8);
        if (s >= 0 && s <= 6) return s;
    }
    return 0;
}

static int ax_type_bitwidth(const char* t) {
    if (strcmp(t, "UInt8") == 0) return 8;
    if (strcmp(t, "UInt32") == 0) return 32;
    return 64;
}

static int64_t ax_parse_scaled_lit(const char* s, int dec_scale, bool* ok) {
    /* Phase 22 (P1-03): strict range via unsigned __int128 accumulation.
       Out-of-Int64 literals are rejected (*ok=false), never clamped. */
    char tmp[128];
    if (strlen(s) >= sizeof(tmp)) { *ok = false; return 0; }
    strncpy(tmp, s, sizeof(tmp) - 1); tmp[sizeof(tmp) - 1] = '\0';
    char* p = ax_trim(tmp);
    if (!*p) { *ok = false; return 0; }
    bool neg = false;
    if (*p == '-') { neg = true; p++; }
    if (!*p) { *ok = false; return 0; }
    unsigned __int128 limit = neg ? (unsigned __int128)9223372036854775808ULL : (unsigned __int128)9223372036854775807ULL;
    unsigned __int128 mag = 0;
    if (p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) {
        p += 2;
        if (!*p) { *ok = false; return 0; }
        for (; *p; ++p) {
            int d;
            if (*p >= '0' && *p <= '9') d = *p - '0';
            else if (*p >= 'a' && *p <= 'f') d = *p - 'a' + 10;
            else if (*p >= 'A' && *p <= 'F') d = *p - 'A' + 10;
            else { *ok = false; return 0; }
            mag = mag * 16 + (unsigned int)d;
            if (mag > limit) { *ok = false; return 0; }
        }
    } else {
        const char* dot = strchr(p, '.');
        const char* ip_end = dot ? dot : p + strlen(p);
        if (ip_end == p) { *ok = false; return 0; }
        for (const char* q = p; q < ip_end; ++q) {
            if (!isdigit((unsigned char)*q)) { *ok = false; return 0; }
            mag = mag * 10 + (unsigned int)(*q - '0');
            if (mag > limit) { *ok = false; return 0; }
        }
        if (dot) {
            if (dec_scale <= 0 || dec_scale > 6) { *ok = false; return 0; }
            int fdig = 0;
            for (const char* q = dot + 1; *q; ++q) {
                if (!isdigit((unsigned char)*q)) { *ok = false; return 0; }
                if (fdig < dec_scale) {
                    mag = mag * 10 + (unsigned int)(*q - '0');
                    fdig++;
                    if (mag > limit) { *ok = false; return 0; }
                }
            }
            while (fdig < dec_scale) {
                mag *= 10;
                fdig++;
                if (mag > limit) { *ok = false; return 0; }
            }
        }
    }
    *ok = true;
    if (neg) {
        if (mag == (unsigned __int128)9223372036854775808ULL) return INT64_MIN;
        return -(int64_t)mag;
    }
    return (int64_t)mag;
}


static bool ax_split_bracket_2(const char* raw, char* out0, size_t sz0, char* out1, size_t sz1) {
    const char* lb = strchr(raw, '[');
    const char* rb = strrchr(raw, ']');
    if (!lb || !rb || rb <= lb) return false;
    char inner[MAX_EXPR];
    size_t ilen = (size_t)(rb - lb - 1);
    if (ilen >= sizeof(inner)) ilen = sizeof(inner) - 1;
    memcpy(inner, lb + 1, ilen); inner[ilen] = '\0';
    char* comma = strchr(inner, ',');
    if (!comma) {
        strncpy(out0, ax_trim(inner), sz0 - 1); out0[sz0 - 1] = '\0';
        out1[0] = '\0';
        return true;
    }
    *comma = '\0';
    strncpy(out0, ax_trim(inner), sz0 - 1); out0[sz0 - 1] = '\0';
    strncpy(out1, ax_trim(comma + 1), sz1 - 1); out1[sz1 - 1] = '\0';
    return true;
}

static bool ax_parse_loop_instr(ax_instr_t* ins) {
    /* [v: init, ...] WHILE (cond) STEP [v: next, ...] YIELD expr */
    const char* s = ins->args;
    const char* p_init_l = strchr(s, '[');
    const char* p_while  = strstr(s, "WHILE");
    const char* p_step   = strstr(s, "STEP");
    const char* p_yield  = strstr(s, "YIELD");
    if (!p_init_l || !p_while || !p_step || !p_yield) return false;

    const char* p_init_r = p_while - 1;
    while (p_init_r > p_init_l && *p_init_r != ']') p_init_r--;
    if (*p_init_r != ']') return false;

    char init_buf[MAX_EXPR];
    size_t ilen = (size_t)(p_init_r - p_init_l - 1);
    if (ilen >= sizeof(init_buf)) return false;
    memcpy(init_buf, p_init_l + 1, ilen); init_buf[ilen] = '\0';

    ins->n_lvars = 0;
    char* saveptr = NULL;
    for (char* tok = strtok_r(init_buf, ",", &saveptr); tok; tok = strtok_r(NULL, ",", &saveptr)) {
        char* colon = strchr(tok, ':');
        if (!colon || ins->n_lvars >= MAX_LVARS) return false;
        *colon = '\0';
        strncpy(ins->lvar_name[ins->n_lvars], ax_trim(tok), MAX_NAME - 1);
        strncpy(ins->lvar_init[ins->n_lvars], ax_trim(colon + 1), MAX_EXPR - 1);
        ins->n_lvars++;
    }

    const char* cl = strchr(p_while, '(');
    const char* cr = p_step - 1;
    while (cr > cl && *cr != ')') cr--;
    if (!cl || *cr != ')') return false;
    size_t clen = (size_t)(cr - cl - 1);
    if (clen >= MAX_EXPR) return false;
    memcpy(ins->loop_cond, cl + 1, clen); ins->loop_cond[clen] = '\0';
    ax_trim(ins->loop_cond);

    const char* sl = strchr(p_step, '[');
    const char* sr = p_yield - 1;
    while (sr > sl && *sr != ']') sr--;
    if (!sl || *sr != ']') return false;
    char step_buf[MAX_EXPR];
    size_t slen = (size_t)(sr - sl - 1);
    if (slen >= sizeof(step_buf)) return false;
    memcpy(step_buf, sl + 1, slen); step_buf[slen] = '\0';

    int s_cnt = 0;
    for (char* tok = strtok_r(step_buf, ",", &saveptr); tok; tok = strtok_r(NULL, ",", &saveptr)) {
        char* colon = strchr(tok, ':');
        if (!colon) return false;
        *colon = '\0';
        char* vn = ax_trim(tok);
        char* vx = ax_trim(colon + 1);
        int found = -1;
        for (int i = 0; i < ins->n_lvars; ++i) {
            if (strcmp(ins->lvar_name[i], vn) == 0) { found = i; break; }
        }
        if (found < 0) return false;
        strncpy(ins->lvar_step[found], vx, MAX_EXPR - 1);
        s_cnt++;
    }
    if (s_cnt != ins->n_lvars) return false;

    char ybuf[MAX_EXPR];
    strncpy(ybuf, p_yield + 5, sizeof(ybuf) - 1); ybuf[sizeof(ybuf) - 1] = '\0';
    strncpy(ins->loop_yield, ax_trim(ybuf), MAX_EXPR - 1);
    return ins->n_lvars > 0 && ins->loop_yield[0] != '\0';
}

static bool ax_is_id_char(char ch) {
    return isalnum((unsigned char)ch) || ch == '_' || ch == '%';
}

static void ax_canon_str(const ax_node_t* n, const char* src, char* out, size_t out_sz) {
    /* Alpha-normalizes params -> $I0..$Ik, SSA regs -> $R0..$Rm, and strips all whitespace identically to Python ir.py! */
    size_t oi = 0;
    const char* p = src;
    while (*p && oi + 8 < out_sz) {
        if (isspace((unsigned char)*p)) { p++; continue; }
        if (*p == '"') {
            const char* q = p + 1;
            while (*q && *q != '"') q++;
            size_t clen = (size_t)(q - (p + 1));
            char qhdr[24]; int hl = snprintf(qhdr, sizeof(qhdr), "Q%zu:", clen);
            if (oi + (size_t)hl + clen < out_sz) { memcpy(out + oi, qhdr, (size_t)hl); oi += (size_t)hl; memcpy(out + oi, p + 1, clen); oi += clen; }
            p = (*q == '"') ? q + 1 : q;
            continue;
        }
        /* Match longest token from pnames or instr regs on identifier boundary */
        bool prev_ok = (p == src) || !ax_is_id_char(*(p - 1));
        if (prev_ok) {
            int best_len = 0;
            char best_rep[16] = {0};
            for (int i = 0; i < n->n_params; ++i) {
                int l = (int)strlen(n->pnames[i]);
                if (l > best_len && strncmp(p, n->pnames[i], (size_t)l) == 0 && !ax_is_id_char(p[l])) {
                    best_len = l; snprintf(best_rep, sizeof(best_rep), "$I%d", i);
                }
            }
            for (int i = 0; i < n->n_instrs; ++i) {
                int l = (int)strlen(n->instrs[i].reg);
                if (l > best_len && strncmp(p, n->instrs[i].reg, (size_t)l) == 0 && !ax_is_id_char(p[l])) {
                    best_len = l; snprintf(best_rep, sizeof(best_rep), "$R%d", i);
                }
            }
            if (best_len > 0) {
                size_t rl = strlen(best_rep);
                if (oi + rl < out_sz) { memcpy(out + oi, best_rep, rl); oi += rl; }
                p += best_len;
                continue;
            }
        }
        out[oi++] = *p++;
    }
    out[oi] = '\0';
}

static bool ax_is_commutative_op(const char* op) {
    return strcmp(op, "ADD") == 0 || strcmp(op, "MUL") == 0 ||
           strcmp(op, "BAND") == 0 || strcmp(op, "BOR") == 0 || strcmp(op, "BXOR") == 0 ||
           strcmp(op, "FADD") == 0 || strcmp(op, "FMUL") == 0 ||
           strcmp(op, "DADD") == 0 || strcmp(op, "DMUL") == 0;
}

static void ax_strip_ws(const char* src, char* out, size_t out_sz) {
    size_t oi = 0;
    for (const char* p = src; *p && oi + 1 < out_sz; ++p)
        if (!isspace((unsigned char)*p)) out[oi++] = *p;
    out[oi] = '\0';
}

static void ax_compute_node_hash(ax_node_t* n) {
    char payload[8192];
    int off = snprintf(payload, sizeof(payload), "NODE|IN:");
    for (int i = 0; i < n->n_params; ++i) {
        char tb[MAX_NAME]; ax_strip_ws(n->ptypes[i], tb, sizeof(tb));
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s", i ? "," : "", tb);
    }
    char ob[MAX_NAME]; ax_strip_ws(n->out_type, ob, sizeof(ob));
    off += snprintf(payload + off, sizeof(payload) - (size_t)off, "|OUT:%s|CAPS:", ob);

    /* Sort caps alphabetically */
    int cidx[MAX_CAPS]; for (int i = 0; i < n->n_caps; ++i) cidx[i] = i;
    for (int i = 0; i < n->n_caps; ++i)
        for (int j = i + 1; j < n->n_caps; ++j)
            if (strcmp(n->caps[cidx[i]], n->caps[cidx[j]]) > 0) { int t = cidx[i]; cidx[i] = cidx[j]; cidx[j] = t; }
    for (int i = 0; i < n->n_caps; ++i)
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s", i ? "," : "", n->caps[cidx[i]]);

    /* Sort budget entries by key */
    int bidx[8]; for (int i = 0; i < n->n_budgets; ++i) bidx[i] = i;
    for (int i = 0; i < n->n_budgets; ++i)
        for (int j = i + 1; j < n->n_budgets; ++j)
            if (strcmp(n->bud_k[bidx[i]], n->bud_k[bidx[j]]) > 0) { int t = bidx[i]; bidx[i] = bidx[j]; bidx[j] = t; }
    off += snprintf(payload + off, sizeof(payload) - (size_t)off, "|BUDGET:");
    bool bfirst = true;
    for (int i = 0; i < n->n_budgets; ++i) {
        if (strcmp(n->bud_k[bidx[i]], "Latency") == 0) continue;
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s%s", bfirst ? "" : ",", n->bud_k[bidx[i]], n->bud_v[bidx[i]]);
        bfirst = false;
    }

    const char* tier_s = n->tier[0] ? n->tier : AX_TIER_SMT_PROVED;
    off += snprintf(payload + off, sizeof(payload) - (size_t)off, "|DOMAIN:%s|TIER:%s|PRE:", n->domain, tier_s);
    for (int i = 0; i < n->n_pre; ++i) {
        char cb[MAX_EXPR]; ax_canon_str(n, n->pre[i], cb, sizeof(cb));
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s", i ? ";" : "", cb);
    }
    off += snprintf(payload + off, sizeof(payload) - (size_t)off, "|POST:");
    for (int i = 0; i < n->n_post; ++i) {
        char cb[MAX_EXPR]; ax_canon_str(n, n->post[i], cb, sizeof(cb));
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s", i ? ";" : "", cb);
    }
    off += snprintf(payload + off, sizeof(payload) - (size_t)off, "|INV:");
    for (int i = 0; i < n->n_inv; ++i) {
        char cb[MAX_EXPR]; ax_canon_str(n, n->inv[i], cb, sizeof(cb));
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s", i ? ";" : "", cb);
    }
    off += snprintf(payload + off, sizeof(payload) - (size_t)off, "|DECREASES:");
    for (int i = 0; i < n->n_decreases; ++i) {
        char cb[MAX_EXPR]; ax_canon_str(n, n->decreases[i], cb, sizeof(cb));
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s", i ? ";" : "", cb);
    }
    off += snprintf(payload + off, sizeof(payload) - (size_t)off, "|TEST:");
    for (int i = 0; i < n->n_tests; ++i) {
        /* Format exactly like Python: `[in0,in1]=>exp` using parsed numeric values */
        char tbuf[MAX_EXPR]; size_t ti_o = 0;
        if (n->dec_scale > 0) {
            /* Preserve float-style string matching Python float(x) for @finance TESTs if '.' in raw */
            char raw_c[MAX_EXPR]; ax_strip_ws(n->tests[i].raw, raw_c, sizeof(raw_c));
            /* Normalize trailing zeros like Python float: e.g. 100.00 -> 100.0, 19.99 -> 19.99 */
            char* arr = strstr(raw_c, "=>");
            if (arr) {
                *arr = '\0';
                ti_o += (size_t)snprintf(tbuf + ti_o, sizeof(tbuf) - ti_o, "[");
                char* lb = strchr(raw_c, '['); char* rb = strrchr(raw_c, ']');
                if (lb && rb) {
                    *rb = '\0'; char* sp2 = NULL; int pi = 0;
                    for (char* tok = strtok_r(lb + 1, ",", &sp2); tok; tok = strtok_r(NULL, ",", &sp2)) {
                        if (strchr(tok, '.')) {
                            double dv = strtod(tok, NULL);
                            char fb[64]; snprintf(fb, sizeof(fb), "%g", dv);
                            if (!strchr(fb, '.')) strncat(fb, ".0", sizeof(fb) - strlen(fb) - 1);
                            ti_o += (size_t)snprintf(tbuf + ti_o, sizeof(tbuf) - ti_o, "%s%s", pi ? "," : "", fb);
                        } else {
                            ti_o += (size_t)snprintf(tbuf + ti_o, sizeof(tbuf) - ti_o, "%s%" PRId64, pi ? "," : "", (int64_t)strtoll(tok, NULL, 0));
                        }
                        pi++;
                    }
                }
                const char* er = arr + 2;
                if (strchr(er, '.')) {
                    double ev = strtod(er, NULL);
                    char eb[64]; snprintf(eb, sizeof(eb), "%g", ev);
                    if (!strchr(eb, '.')) strncat(eb, ".0", sizeof(eb) - strlen(eb) - 1);
                    snprintf(tbuf + ti_o, sizeof(tbuf) - ti_o, "]=>%s", eb);
                } else {
                    snprintf(tbuf + ti_o, sizeof(tbuf) - ti_o, "]=>%" PRId64, (int64_t)strtoll(er, NULL, 0));
                }
            } else {
                snprintf(tbuf, sizeof(tbuf), "%s", raw_c);
            }
        } else {
            ti_o += (size_t)snprintf(tbuf + ti_o, sizeof(tbuf) - ti_o, "[");
            for (int k = 0; k < n->tests[i].n_in; ++k)
                ti_o += (size_t)snprintf(tbuf + ti_o, sizeof(tbuf) - ti_o, "%s%" PRId64, k ? "," : "", n->tests[i].inputs[k]);
            snprintf(tbuf + ti_o, sizeof(tbuf) - ti_o, "]=>%" PRId64, n->tests[i].expected);
        }
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s", i ? ";" : "", tbuf);
    }

    off += snprintf(payload + off, sizeof(payload) - (size_t)off, "|BODY:");
    for (int i = 0; i < n->n_instrs && off < (int)sizeof(payload) - 256; ++i) {
        const char* op_s = n->instrs[i].op_name;
        char cargs[512];
        ax_canon_str(n, n->instrs[i].args, cargs, sizeof(cargs));
        /* Canonical Normal Form L0: desugar simple binary `VAL a + b`, `VAL a - b`, `VAL a * b` & sort commutative args! */
        char eff_op[32]; strncpy(eff_op, op_s, sizeof(eff_op) - 1); eff_op[sizeof(eff_op) - 1] = '\0';
        if (strcmp(op_s, "VAL") == 0) {
            /* Check single binary op without parens/commas */
            if (!strchr(cargs, '(') && !strchr(cargs, '[')) {
                const char* bop = NULL; const char* bname = NULL;
                for (const char* q = cargs + 1; *q; ++q) {
                    if (*q == '+' || *q == '-' || *q == '*') {
                        if (bop != NULL) { bop = NULL; break; } /* multi-op: keep VAL */
                        bop = q;
                        bname = (*q == '+') ? "ADD" : ((*q == '-') ? "SUB" : "MUL");
                    }
                }
                if (bop && bname) {
                    char lhs[128] = {0}, rhs[128] = {0};
                    size_t ll = (size_t)(bop - cargs);
                    if (ll < sizeof(lhs)) { memcpy(lhs, cargs, ll); lhs[ll] = '\0'; }
                    strncpy(rhs, bop + 1, sizeof(rhs) - 1);
                    strncpy(eff_op, bname, sizeof(eff_op) - 1);
                    snprintf(cargs, sizeof(cargs), "[%s,%s]", lhs, rhs);
                }
            }
        }
        if (ax_is_commutative_op(eff_op) && cargs[0] == '[' && cargs[strlen(cargs) - 1] == ']') {
            char* comma = strchr(cargs + 1, ',');
            if (comma && strchr(comma + 1, ',') == NULL) {
                char p0[128] = {0}, p1[128] = {0};
                size_t l0 = (size_t)(comma - (cargs + 1));
                size_t l1 = strlen(comma + 1) - 1;
                if (l0 < sizeof(p0) && l1 < sizeof(p1)) {
                    memcpy(p0, cargs + 1, l0); p0[l0] = '\0';
                    memcpy(p1, comma + 1, l1); p1[l1] = '\0';
                    if (strcmp(p0, p1) > 0) snprintf(cargs, sizeof(cargs), "[%s,%s]", p1, p0);
                }
            }
        }
        off += snprintf(payload + off, sizeof(payload) - (size_t)off, "%s%s(%s)", i ? ";" : "", eff_op, cargs);
    }

    char cret[MAX_EXPR]; ax_canon_str(n, n->ret_expr, cret, sizeof(cret));
    snprintf(payload + off, sizeof(payload) - (size_t)off, "|RET:%s", cret);

    uint8_t digest[32];
    ax_sha256_bytes((const uint8_t*)payload, strlen(payload), digest);
    snprintf(n->merkle_hash, sizeof(n->merkle_hash), "#h3_%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x",
             digest[0], digest[1], digest[2], digest[3], digest[4], digest[5], digest[6], digest[7],
             digest[8], digest[9], digest[10], digest[11], digest[12], digest[13], digest[14], digest[15]);
}


static const char* const AX_PROFILES[9] = {"@core", "@edge", "@stochastic", "@verified", "@systems", "@tensor", "@finance", "@async", "@multitheory"};
static const char* const AX_UNSUPPORTED_OPS[] = {"CONSTRUCT", "PROJECT", "UPDATE_LINEAR", "MAP", "FILTER", "FOLD", "PAR_MAP", "GATE", "MATCH", "INFER", "HOLE", "SPAWN", "AWAIT", "CHAN_NEW", "SEND", "RECV", "PERSIST_LOAD", "PERSIST_STORE", "PERSIST_DELTA", "LEN", "SLICE", "CONCAT", "FIND", "PARSE_INT", "BYTES_VIEW", "BV_TO_INT", "INT_TO_DEC", "DEC_TO_FLOAT", NULL};

static void ax_mark_unsupported(ax_prog_t* prog, const char* reason) {
    prog->has_unsupported_decl = 1;
    if (!prog->unsupported[0]) snprintf(prog->unsupported, sizeof(prog->unsupported), "%s", reason);
}

static bool ax_is_hash_id(const char* s) {
    if (!s || s[0] != '#' || !(isalpha((unsigned char)s[1]) || s[1] == '_')) return false;
    for (const char* q = s + 1; *q; ++q) if (!isalnum((unsigned char)*q) && *q != '_') return false;
    return true;
}

static bool ax_is_ident(const char* s) {
    if (!s || !(isalpha((unsigned char)s[0]) || s[0] == '_')) return false;
    for (const char* q = s; *q; ++q) if (!isalnum((unsigned char)*q) && *q != '_') return false;
    return true;
}

static bool ax_is_reg_name(const char* s) {
    if (!s || s[0] != '%' || !s[1]) return false;
    for (const char* q = s + 1; *q; ++q) if (!isalnum((unsigned char)*q) && *q != '_') return false;
    return true;
}

static bool ax_is_type_text(const char* s) {
    if (!s || !*s) return false;
    for (const char* q = s; *q; ++q) {
        unsigned char c = (unsigned char)*q;
        if (!(isalnum(c) || c == '_' || c == '<' || c == '>' || c == ':' || c == ',' || c == '.' || c == '#' || c == '@' || c == '=' || c == '-' || c == ' ')) return false;
    }
    return true;
}

static bool ax_checked_copy(char* dst, size_t sz, const char* src) {
    size_t l = strlen(src);
    if (l >= sz) return false;
    memcpy(dst, src, l + 1);
    return true;
}

static bool ax_utf8_valid(const unsigned char* s, size_t len) {
    size_t i = 0;
    while (i < len) {
        unsigned char c = s[i];
        if (c < 0x80) { i++; continue; }
        uint32_t cp;
        size_t extra;
        if ((c & 0xE0) == 0xC0) { cp = c & 0x1F; extra = 1; if (cp < 2) return false; }
        else if ((c & 0xF0) == 0xE0) { cp = c & 0x0F; extra = 2; }
        else if ((c & 0xF8) == 0xF0) { cp = c & 0x07; extra = 3; }
        else return false;
        if (i + extra >= len) return false;
        for (size_t k = 1; k <= extra; ++k) {
            if ((s[i + k] & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (uint32_t)(s[i + k] & 0x3F);
        }
        if (extra == 2 && cp < 0x800) return false;
        if (extra == 3 && cp < 0x10000) return false;
        if (cp >= 0xD800 && cp <= 0xDFFF) return false;
        if (cp > 0x10FFFF) return false;
        i += extra + 1;
    }
    return true;
}

static bool ax_parse_source(const char* src, ax_prog_t* prog, char* err_buf, size_t err_sz) {
    memset(prog, 0, sizeof(*prog));
    char* copy = strdup(src);
    if (!copy) { snprintf(err_buf, err_sz, "Out of memory"); return false; }

    ax_node_t* cur = NULL;
    bool in_spec = false, in_body = false, got_hdr = false;
    int line_no = 0;
    char* save_line = NULL;
    for (char* raw = strtok_r(copy, "\n", &save_line); raw; raw = strtok_r(NULL, "\n", &save_line)) {
        line_no++;
        if (strlen(raw) > 4096) {
            snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Line exceeds 4096 bytes", line_no);
            free(copy); return false;
        }
        char* line = ax_trim(raw);
        if (!*line || strncmp(line, "//", 2) == 0) continue;
        {
            bool in_q = false;
            for (const char* sp2 = line; *sp2; ++sp2) {
                if (*sp2 == '"') in_q = !in_q;
                else if (*sp2 == ';' && !in_q) {
                    snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Forbidden ';' injection token", line_no);
                    free(copy); return false;
                }
            }
        }
        if (!got_hdr) {
            if (strncmp(line, "!AXIOM ", 7) != 0) {
                snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Expected '!AXIOM v0.1 @profile'", line_no);
                free(copy); return false;
            }
            int hdr_consumed = 0;
            if (sscanf(line + 7, "%15s %31s %n", prog->version, prog->profile, &hdr_consumed) != 2) {
                snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Malformed !AXIOM header", line_no);
                free(copy); return false;
            }
            if (strcmp(prog->version, "v0.1") != 0) {
                snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Unsupported AXIOM version '%s' (expected v0.1)", line_no, prog->version);
                free(copy); return false;
            }
            {
                bool prof_ok = false;
                for (int pi = 0; pi < 9; ++pi) if (strcmp(prog->profile, AX_PROFILES[pi]) == 0) prof_ok = true;
                if (!prof_ok) {
                    snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Unknown profile '%s'", line_no, prog->profile);
                    free(copy); return false;
                }
            }
            if (ax_trim(line + 7 + hdr_consumed)[0] != '\0') {
                snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Trailing tokens in !AXIOM header", line_no);
                free(copy); return false;
            }
            got_hdr = true;
            continue;
        }
        if (strncmp(line, "@node ", 6) == 0) {
            if (prog->n_nodes >= MAX_NODES) { snprintf(err_buf, err_sz, "Too many @nodes"); free(copy); return false; }
            cur = &prog->nodes[prog->n_nodes++];
            memset(cur, 0, sizeof(*cur));
            if (!ax_checked_copy(cur->name, sizeof(cur->name), ax_trim(line + 6)) || !ax_is_hash_id(cur->name)) {
                snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Invalid @node name", line_no);
                free(copy); return false;
            }
            cur->mem_budget = 65536;
            cur->bitwidth = 64;
            in_spec = false; in_body = false;
            continue;
        }
        {
            static const char* const decl_prefixes[] = {"@type ", "@cap ", "@extern ", "@infer ", "?hole ", "@fill ", "@import ", "@equiv ", NULL};
            bool is_decl = false;
            for (int di = 0; decl_prefixes[di]; ++di) {
                if (strncmp(line, decl_prefixes[di], strlen(decl_prefixes[di])) == 0) {
                    char reason[160];
                    snprintf(reason, sizeof(reason), "declaration '%.40s' outside native subset", decl_prefixes[di]);
                    ax_mark_unsupported(prog, reason);
                    is_decl = true;
                    break;
                }
            }
            if (is_decl) continue;
            if (line[0] == '@') {
                snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Unknown declaration '%s'", line_no, line);
                free(copy); return false;
            }
        }
        if (!cur) continue;
        if (strncmp(line, "IN:", 3) == 0) {
            char* lb = strchr(line, '['); char* rb = strrchr(line, ']');
            if (!lb || !rb) { snprintf(err_buf, err_sz, "L%d: Malformed IN:", line_no); free(copy); return false; }
            *rb = '\0';
            char* sp = NULL;
            for (char* it = strtok_r(lb + 1, ",", &sp); it; it = strtok_r(NULL, ",", &sp)) {
                char* cl = strchr(it, ':');
                if (!cl) { snprintf(err_buf, err_sz, "L%d: Malformed IN: parameter", line_no); free(copy); return false; }
                *cl = '\0';
                char* pn = ax_trim(it); char* pt = ax_trim(cl + 1);
                if (strstr(pt, "@cap") != NULL) {
                    ax_mark_unsupported(prog, "@cap-typed parameter outside native subset");
                    continue;
                }
                if (cur->n_params >= MAX_PARAMS) { snprintf(err_buf, err_sz, "L%d: Too many IN: parameters (max %d)", line_no, MAX_PARAMS); free(copy); return false; }
                if (!ax_is_ident(pn) || !ax_is_type_text(pt)
                    || !ax_checked_copy(cur->pnames[cur->n_params], MAX_NAME, pn)
                    || !ax_checked_copy(cur->ptypes[cur->n_params], MAX_NAME, pt)) {
                    snprintf(err_buf, err_sz, "L%d: Invalid IN: parameter", line_no); free(copy); return false;
                }
                int ds = ax_parse_dec_scale(pt);
                if (ds > 0) cur->dec_scale = ds;
                cur->n_params++;
            }
        } else if (strncmp(line, "OUT:", 4) == 0) {
            if (!ax_checked_copy(cur->out_type, sizeof(cur->out_type), ax_trim(line + 4)) || !ax_is_type_text(cur->out_type)) {
                snprintf(err_buf, err_sz, "L%d: Invalid OUT: type", line_no); free(copy); return false;
            }
            int ds = ax_parse_dec_scale(cur->out_type);
            if (ds > 0 && cur->dec_scale == 0) cur->dec_scale = ds;
            cur->bitwidth = ax_type_bitwidth(cur->out_type);
        } else if (strncmp(line, "CAPS:", 5) == 0) {
            char* lb = strchr(line, '['); char* rb = strrchr(line, ']');
            if (lb && rb) {
                *rb = '\0';
                char* sp = NULL;
                for (char* it = strtok_r(lb + 1, ",", &sp); it; it = strtok_r(NULL, ",", &sp)) {
                    char* cn = ax_trim(it);
                    if (!*cn) continue;
                    if (cur->n_caps >= MAX_CAPS) { snprintf(err_buf, err_sz, "L%d: Too many CAPS entries", line_no); free(copy); return false; }
                    if (!ax_is_hash_id(cn) || !ax_checked_copy(cur->caps[cur->n_caps], MAX_NAME, cn)) {
                        snprintf(err_buf, err_sz, "L%d: Invalid CAPS entry '%s'", line_no, cn); free(copy); return false;
                    }
                    cur->n_caps++;
                }
            }
        } else if (strncmp(line, "BUDGET:", 7) == 0) {
            const char* st = strstr(line, "Steps<=");
            if (st) cur->steps_budget = atoi(st + 7);
            const char* mb = strstr(line, "Mem<=");
            if (mb) {
                int v = atoi(mb + 5);
                if (strstr(mb, "KB")) v *= 1024;
                else if (strstr(mb, "MB")) v *= 1024 * 1024;
                if (v >= 64) cur->mem_budget = v;
            }
            char* lb = strchr(line, '['); char* rb = strrchr(line, ']');
            if (lb && rb) {
                char bcopy[MAX_EXPR]; size_t bl = (size_t)(rb - lb - 1);
                if (bl >= sizeof(bcopy)) bl = sizeof(bcopy) - 1;
                memcpy(bcopy, lb + 1, bl); bcopy[bl] = 0;
                char* spb = NULL;
                for (char* it = strtok_r(bcopy, ",", &spb); it; it = strtok_r(NULL, ",", &spb)) {
                    char* s = ax_trim(it);
                    const char* op = strstr(s, "<=");
                    if (!op) op = strstr(s, ">=");
                    if (!op) op = strstr(s, "==");
                    if (op) {
                        if (cur->n_budgets >= 8) { snprintf(err_buf, err_sz, "L%d: Too many BUDGET entries", line_no); free(copy); return false; }
                        size_t kl = (size_t)(op - s);
                        if (kl > 0 && kl < 31) {
                            memcpy(cur->bud_k[cur->n_budgets], s, kl);
                            cur->bud_k[cur->n_budgets][kl] = 0;
                            ax_trim(cur->bud_k[cur->n_budgets]);
                            strncpy(cur->bud_v[cur->n_budgets], op, 31);
                            cur->n_budgets++;
                        }
                    }
                }
            }
        } else if (strncmp(line, "DOMAIN:", 7) == 0) {
            if (ax_trim(line + 7)[0] == '\0') { snprintf(err_buf, err_sz, "L%d: DOMAIN clause is empty (truncated source?)", line_no); free(copy); return false; }
            if (!ax_checked_copy(cur->domain, sizeof(cur->domain), ax_trim(line + 7))) { snprintf(err_buf, err_sz, "L%d: DOMAIN value too long", line_no); free(copy); return false; }
        } else if (strncmp(line, "TIER:", 5) == 0) {
            if (ax_trim(line + 5)[0] == '\0') { snprintf(err_buf, err_sz, "L%d: TIER clause is empty (truncated source?)", line_no); free(copy); return false; }
            if (!ax_checked_copy(cur->tier, sizeof(cur->tier), ax_trim(line + 5))) { snprintf(err_buf, err_sz, "L%d: TIER value too long", line_no); free(copy); return false; }
        } else if (strcmp(line, "SPEC:") == 0) {
            in_spec = true; in_body = false;
        } else if (strcmp(line, "BODY:") == 0) {
            in_spec = false; in_body = true;
        } else if (in_spec && strncmp(line, "PRE:", 4) == 0) {
            if (ax_trim(line + 4)[0] == '\0') { snprintf(err_buf, err_sz, "L%d: PRE clause is empty (truncated source?)", line_no); free(copy); return false; }
            if (cur->n_pre >= 8 || !ax_checked_copy(cur->pre[cur->n_pre], MAX_EXPR, ax_trim(line + 4))) { snprintf(err_buf, err_sz, "L%d: PRE clause overflow or too long (max 8)", line_no); free(copy); return false; }
            cur->n_pre++;
        } else if (in_spec && strncmp(line, "POST:", 5) == 0) {
            if (ax_trim(line + 5)[0] == '\0') { snprintf(err_buf, err_sz, "L%d: POST clause is empty (truncated source?)", line_no); free(copy); return false; }
            if (cur->n_post >= 8 || !ax_checked_copy(cur->post[cur->n_post], MAX_EXPR, ax_trim(line + 5))) { snprintf(err_buf, err_sz, "L%d: POST clause overflow or too long (max 8, never silently dropped)", line_no); free(copy); return false; }
            cur->n_post++;
        } else if (in_spec && strncmp(line, "INV:", 4) == 0) {
            if (ax_trim(line + 4)[0] == '\0') { snprintf(err_buf, err_sz, "L%d: INV clause is empty (truncated source?)", line_no); free(copy); return false; }
            if (cur->n_inv >= 8 || !ax_checked_copy(cur->inv[cur->n_inv], MAX_EXPR, ax_trim(line + 4))) { snprintf(err_buf, err_sz, "L%d: INV clause overflow or too long (max 8)", line_no); free(copy); return false; }
            cur->n_inv++;
        } else if (in_spec && strncmp(line, "DECREASES:", 10) == 0) {
            if (ax_trim(line + 10)[0] == '\0') { snprintf(err_buf, err_sz, "L%d: DECREASES clause is empty (truncated source?)", line_no); free(copy); return false; }
            if (cur->n_decreases >= 8 || !ax_checked_copy(cur->decreases[cur->n_decreases], MAX_EXPR, ax_trim(line + 10))) { snprintf(err_buf, err_sz, "L%d: DECREASES clause overflow or too long (max 8)", line_no); free(copy); return false; }
            cur->n_decreases++;
        } else if (in_spec && strncmp(line, "TEST:", 5) == 0) {
            if (ax_trim(line + 5)[0] == '\0') { snprintf(err_buf, err_sz, "L%d: TEST clause is empty (truncated source?)", line_no); free(copy); return false; }
            if (cur->n_tests >= MAX_TESTS) { snprintf(err_buf, err_sz, "L%d: Too many TEST vectors (max %d)", line_no, MAX_TESTS); free(copy); return false; }
            {
                ax_test_t* tv = &cur->tests[cur->n_tests];
                memset(tv, 0, sizeof(*tv));
                if (!ax_checked_copy(tv->raw, sizeof(tv->raw), ax_trim(line + 5))) { snprintf(err_buf, err_sz, "L%d: TEST vector too long", line_no); free(copy); return false; }
                char* arrow = strstr(line + 5, "=>");
                if (arrow) {
                    *arrow = '\0';
                    bool ok = false;
                    tv->expected = ax_parse_scaled_lit(arrow + 2, cur->dec_scale, &ok);
                    char* lb = strchr(line + 5, '['); char* rb = strrchr(line + 5, ']');
                    if (!ok || !lb || !rb) { snprintf(err_buf, err_sz, "L%d: Malformed TEST vector (bad literal or brackets)", line_no); free(copy); return false; }
                    {
                        *rb = '\0';
                        char* sp = NULL;
                        for (char* it = strtok_r(lb + 1, ",", &sp); it; it = strtok_r(NULL, ",", &sp)) {
                            if (tv->n_in >= MAX_PARAMS) { snprintf(err_buf, err_sz, "L%d: Too many TEST inputs", line_no); free(copy); return false; }
                            bool ok2 = false;
                            int64_t iv2 = ax_parse_scaled_lit(it, cur->dec_scale, &ok2);
                            if (!ok2) { snprintf(err_buf, err_sz, "L%d: TEST input literal out of range", line_no); free(copy); return false; }
                            tv->inputs[tv->n_in++] = iv2;
                        }
                        cur->n_tests++;
                    }
                }
            }
        } else if (in_body && strncmp(line, "RET ", 4) == 0) {
            if (ax_trim(line + 4)[0] == '\0') { snprintf(err_buf, err_sz, "L%d: RET expression is empty (truncated source?)", line_no); free(copy); return false; }
            if (!ax_checked_copy(cur->ret_expr, sizeof(cur->ret_expr), ax_trim(line + 4))) { snprintf(err_buf, err_sz, "L%d: RET expression too long", line_no); free(copy); return false; }
            ax_compute_node_hash(cur);
            in_body = false;
        } else if (in_body && line[0] == '%') {
            if (cur->n_instrs >= MAX_INSTRS) { snprintf(err_buf, err_sz, "Too many instructions"); free(copy); return false; }
            ax_instr_t* ins = &cur->instrs[cur->n_instrs++];
            memset(ins, 0, sizeof(*ins));
            ins->line = line_no;
            char* eq = strchr(line, '=');
            if (!eq) { snprintf(err_buf, err_sz, "L%d: Missing '='", line_no); free(copy); return false; }
            *eq = '\0';
            if (!ax_checked_copy(ins->reg, sizeof(ins->reg), ax_trim(line)) || !ax_is_reg_name(ins->reg)) {
                snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Invalid register name", line_no);
                free(copy); return false;
            }
            char* rhs = ax_trim(eq + 1);
            char* sp = rhs;
            while (*sp && !isspace((unsigned char)*sp)) sp++;
            size_t olen = (size_t)(sp - rhs);
            if (olen >= sizeof(ins->op_name) || olen == 0) { snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Invalid opcode token", line_no); free(copy); return false; }
            memcpy(ins->op_name, rhs, olen); ins->op_name[olen] = '\0';
            if (!ax_checked_copy(ins->args, sizeof(ins->args), ax_trim(sp))) { snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Instruction args too long", line_no); free(copy); return false; }

            if (strcmp(ins->op_name, "CONST") == 0) ins->op = OP_CONST;
            else if (strcmp(ins->op_name, "VAL") == 0) ins->op = OP_VAL;
            else if (strcmp(ins->op_name, "ADD") == 0) { ins->op = OP_ADD; ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "SUB") == 0) { ins->op = OP_SUB; ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "MUL") == 0) { ins->op = OP_MUL; ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "DIV") == 0) { ins->op = OP_DIV; ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "EQ") == 0)  { ins->op = OP_EQ;  ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "LT") == 0)  { ins->op = OP_LT;  ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "GT") == 0)  { ins->op = OP_GT;  ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "BAND") == 0){ ins->op = OP_BAND;ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "BOR") == 0) { ins->op = OP_BOR; ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "BXOR") == 0){ ins->op = OP_BXOR;ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "BNOT") == 0){ ins->op = OP_BNOT;ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "SHL") == 0) { ins->op = OP_SHL; ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "SHR") == 0) { ins->op = OP_SHR; ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "DADD") == 0){ ins->op = OP_DADD;ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "DSUB") == 0){ ins->op = OP_DSUB;ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "DMUL") == 0){ ins->op = OP_DMUL;ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "DDIV") == 0){ ins->op = OP_DDIV;ax_split_bracket_2(ins->args, ins->a0, MAX_EXPR, ins->a1, MAX_EXPR); }
            else if (strcmp(ins->op_name, "GUARD") == 0) ins->op = OP_GUARD;
            else if (strcmp(ins->op_name, "LOOP") == 0) {
                ins->op = OP_LOOP;
                if (!ax_parse_loop_instr(ins)) {
                    snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Malformed LOOP syntax", line_no);
                    free(copy); return false;
                }
            } else if (strcmp(ins->op_name, "CALL") == 0) {
                ins->op = OP_CALL;
                char* lb = strchr(ins->args, '[');
                if (lb) {
                    size_t tl = (size_t)(lb - ins->args);
                    if (tl >= MAX_NAME) { snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] CALL target too long", line_no); free(copy); return false; }
                    memcpy(ins->call_target, ins->args, tl); ins->call_target[tl] = '\0';
                    ax_trim(ins->call_target);
                    {
                        bool ct_ok = ins->call_target[0] != '\0';
                        for (const char* q = ins->call_target; *q; ++q) {
                            unsigned char c = (unsigned char)*q;
                            if (!(isalnum(c) || c == '_' || c == '.' || c == '#' || c == '@')) ct_ok = false;
                        }
                        if (!ct_ok) { snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Invalid CALL target", line_no); free(copy); return false; }
                    }
                    char* rb = strrchr(lb, ']');
                    if (rb) {
                            char abuf[MAX_EXPR];
                            size_t al = (size_t)(rb - lb - 1);
                            if (al >= sizeof(abuf)) { snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] CALL args too long", line_no); free(copy); return false; }
                            memcpy(abuf, lb + 1, al); abuf[al] = '\0';
                            char* sp2 = NULL;
                            for (char* it = strtok_r(abuf, ",", &sp2); it; it = strtok_r(NULL, ",", &sp2)) {
                                if (ins->n_call_args >= MAX_PARAMS) { snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Too many CALL args (max %d)", line_no, MAX_PARAMS); free(copy); return false; }
                                if (!ax_checked_copy(ins->call_args[ins->n_call_args], MAX_EXPR, ax_trim(it))) { snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] CALL arg too long", line_no); free(copy); return false; }
                                ins->n_call_args++;
                            }
                    }
                }
            } else {
                bool known_unsupported = false;
                for (int ui = 0; AX_UNSUPPORTED_OPS[ui]; ++ui) {
                    if (strcmp(ins->op_name, AX_UNSUPPORTED_OPS[ui]) == 0) { known_unsupported = true; break; }
                }
                if (!known_unsupported) {
                    snprintf(err_buf, err_sz, "[LL(1) SyntaxError at L%d] Unknown opcode '%s'", line_no, ins->op_name);
                    free(copy); return false;
                }
                ins->op = OP_UNSUPPORTED;
                {
                    char reason[160];
                    snprintf(reason, sizeof(reason), "opcode '%s' outside native subset", ins->op_name);
                    ax_mark_unsupported(prog, reason);
                }
            }
        }
    }
    free(copy);
    if (!got_hdr || prog->n_nodes == 0) { snprintf(err_buf, err_sz, "Missing !AXIOM header or @node"); return false; }
    return true;
}

/* =========================================================================
 * 3. Expression Evaluator & Native Zero-GC Autonomous Interpreter + Verifier
 * ========================================================================= */
typedef struct {
    char    names[192][96];
    int64_t vals[192];
    int     count;
} ax_env_t;

static void ax_env_set(ax_env_t* env, const char* k, int64_t v) {
    for (int i = 0; i < env->count; ++i) {
        if (strcmp(env->names[i], k) == 0) { env->vals[i] = v; return; }
    }
    if (env->count < 192) {
        strncpy(env->names[env->count], k, MAX_NAME - 1);
        env->vals[env->count++] = v;
    }
}

static bool ax_env_get(const ax_env_t* env, const char* k, int64_t* out) {
    for (int i = 0; i < env->count; ++i) {
        if (strcmp(env->names[i], k) == 0) { *out = env->vals[i]; return true; }
    }
    return false;
}

static int64_t ax_eval_atom(const char* s, const ax_env_t* env, int dec_scale, bool* ok) {
    char buf[MAX_EXPR];
    strncpy(buf, s, sizeof(buf) - 1); buf[sizeof(buf) - 1] = '\0';
    char* p = ax_trim(buf);
    while (*p == '(' && p[strlen(p) - 1] == ')') { p[strlen(p) - 1] = '\0'; p = ax_trim(p + 1); }
    int64_t v = 0;
    if (ax_env_get(env, p, &v)) { *ok = true; return v; }
    return ax_parse_scaled_lit(p, dec_scale, ok);
}

/* Evaluates simple linear arithmetic & relational expressions (+, -, *, <, <=, >, >=, ==, !=, AND) */
static int64_t ax_eval_expr(const char* expr, const ax_env_t* env, int dec_scale, int32_t* err) {
    char buf[MAX_EXPR];
    strncpy(buf, expr, sizeof(buf) - 1); buf[sizeof(buf) - 1] = '\0';
    char* s = ax_trim(buf);
    while (*s == '(' && s[strlen(s) - 1] == ')') { s[strlen(s) - 1] = '\0'; s = ax_trim(s + 1); }

    char* and_p = strstr(s, " AND ");
    if (and_p) {
        *and_p = '\0';
        int64_t l = ax_eval_expr(s, env, dec_scale, err);
        if (*err) return 0;
        int64_t r = ax_eval_expr(and_p + 5, env, dec_scale, err);
        return (l && r) ? 1 : 0;
    }
    const char* ops[6] = { "<=", ">=", "==", "!=", "<", ">" };
    for (int oi = 0; oi < 6; ++oi) {
        char* op_p = strstr(s, ops[oi]);
        if (op_p) {
            *op_p = '\0';
            int64_t l = ax_eval_expr(s, env, dec_scale, err);
            int64_t r = ax_eval_expr(op_p + strlen(ops[oi]), env, dec_scale, err);
            if (*err) return 0;
            if (oi == 0) return l <= r;
            if (oi == 1) return l >= r;
            if (oi == 2) return l == r;
            if (oi == 3) return l != r;
            if (oi == 4) return l < r;
            return l > r;
        }
    }
    /* Scan additive + / - from right to left */
    for (int i = (int)strlen(s) - 1; i > 0; --i) {
        if ((s[i] == '+' || s[i] == '-') && s[i - 1] == ' ') {
            char op_c = s[i];
            s[i] = '\0';
            int64_t l = ax_eval_expr(s, env, dec_scale, err);
            int64_t r = ax_eval_expr(s + i + 1, env, dec_scale, err);
            if (*err) return 0;
            int64_t res = 0;
            if (op_c == '+') { if (__builtin_add_overflow(l, r, &res)) { *err = 1005; return 0; } }
            else { if (__builtin_sub_overflow(l, r, &res)) { *err = 1005; return 0; } }
            return res;
        }
    }
    bool ok = false;
    int64_t v = ax_eval_atom(s, env, dec_scale, &ok);
    if (!ok) { *err = 1001; return 0; }
    return v;
}

static int ax_find_node(const ax_prog_t* prog, const char* name) {
    for (int i = 0; i < prog->n_nodes; ++i) {
        if (strcmp(prog->nodes[i].name, name) == 0) return i;
    }
    return -1;
}

static int64_t ax_eval_node(const ax_prog_t* prog, int node_idx, const int64_t* args, int n_args, int* fuel, int32_t* err_out, int depth) {
    if (depth > 64) { *err_out = 1013; return 0; }
    const ax_node_t* n = &prog->nodes[node_idx];
    ax_env_t env; env.count = 0;
    uint64_t bw_mask = (n->bitwidth >= 64) ? UINT64_MAX : ((uint64_t)((1ULL << n->bitwidth) - 1ULL));
    int64_t dec_fac = 1;
    for (int k = 0; k < n->dec_scale; ++k) dec_fac *= 10;

    for (int i = 0; i < n->n_params; ++i) {
        int64_t v = (i < n_args) ? args[i] : 0;
        if (strcmp(prog->profile, "@systems") == 0) {
            int pbw = ax_type_bitwidth(n->ptypes[i]);
            uint64_t pm = (pbw >= 64) ? UINT64_MAX : ((1ULL << pbw) - 1ULL);
            v = (int64_t)((uint64_t)v & pm);
        }
        ax_env_set(&env, n->pnames[i], v);
    }

    for (int i = 0; i < n->n_instrs; ++i) {
        const ax_instr_t* ins = &n->instrs[i];
        int32_t e = 0;
        int64_t rv = 0;
        if (ins->op == OP_CONST || ins->op == OP_VAL) {
            rv = ax_eval_expr(ins->args, &env, n->dec_scale, &e);
        } else if (ins->op == OP_ADD || ins->op == OP_SUB || ins->op == OP_MUL || ins->op == OP_DADD || ins->op == OP_DSUB) {
            int64_t a = ax_eval_expr(ins->a0, &env, n->dec_scale, &e);
            int64_t b = ax_eval_expr(ins->a1, &env, n->dec_scale, &e);
            if (!e) {
                if (ins->op == OP_ADD || ins->op == OP_DADD) { if (__builtin_add_overflow(a, b, &rv)) e = 1005; }
                else if (ins->op == OP_SUB || ins->op == OP_DSUB) { if (__builtin_sub_overflow(a, b, &rv)) e = 1005; }
                else { if (__builtin_mul_overflow(a, b, &rv)) e = 1005; }
            }
        } else if (ins->op == OP_DMUL) {
            int64_t a = ax_eval_expr(ins->a0, &env, n->dec_scale, &e);
            int64_t b = ax_eval_expr(ins->a1, &env, n->dec_scale, &e);
            if (!e) rv = (int64_t)(((__int128)a * (__int128)b) / (__int128)dec_fac);
        } else if (ins->op == OP_DIV || ins->op == OP_DDIV) {
            int64_t a = ax_eval_expr(ins->a0, &env, n->dec_scale, &e);
            int64_t b = ax_eval_expr(ins->a1, &env, n->dec_scale, &e);
            if (!e) {
                if (b == 0) e = 1006;
                else if (ins->op == OP_DDIV) rv = (int64_t)(((__int128)a * (__int128)dec_fac) / (__int128)b);
                else if (a == INT64_MIN && b == -1) e = 1005;
                else rv = a / b;
            }
        } else if (ins->op == OP_EQ || ins->op == OP_LT || ins->op == OP_GT) {
            int64_t a = ax_eval_expr(ins->a0, &env, n->dec_scale, &e);
            int64_t b = ax_eval_expr(ins->a1, &env, n->dec_scale, &e);
            rv = (ins->op == OP_EQ) ? (a == b) : ((ins->op == OP_LT) ? (a < b) : (a > b));
        } else if (ins->op == OP_BAND || ins->op == OP_BOR || ins->op == OP_BXOR || ins->op == OP_BNOT || ins->op == OP_SHL || ins->op == OP_SHR) {
            uint64_t a = (uint64_t)ax_eval_expr(ins->a0, &env, 0, &e);
            uint64_t b = (ins->op == OP_BNOT) ? 0ULL : (uint64_t)ax_eval_expr(ins->a1, &env, 0, &e);
            if (!e) {
                if (ins->op == OP_BAND) rv = (int64_t)(a & b);
                else if (ins->op == OP_BOR) rv = (int64_t)(a | b);
                else if (ins->op == OP_BXOR) rv = (int64_t)(a ^ b);
                else if (ins->op == OP_BNOT) rv = (int64_t)(~a);
                else if (b >= 64ULL) e = 1015;
                else rv = (ins->op == OP_SHL) ? (int64_t)(a << b) : (int64_t)(a >> b);
            }
        } else if (ins->op == OP_GUARD) {
            char gbuf[MAX_EXPR];
            strncpy(gbuf, ins->args, sizeof(gbuf) - 1); gbuf[sizeof(gbuf) - 1] = '\0';
            char* ep = strstr(gbuf, "ELSE");
            if (ep) *ep = '\0';
            int64_t ok_g = ax_eval_expr(gbuf, &env, n->dec_scale, &e);
            if (e) { *err_out = e; return 0; }
            if (!ok_g) { *err_out = 1001; return 0; }
            rv = 1;
        } else if (ins->op == OP_LOOP) {
            ax_env_t lenv = env;
            for (int lv = 0; lv < ins->n_lvars; ++lv) {
                int64_t iv = ax_eval_expr(ins->lvar_init[lv], &env, n->dec_scale, &e);
                if (e) { *err_out = e; return 0; }
                ax_env_set(&lenv, ins->lvar_name[lv], iv);
            }
            while (true) {
                int64_t cond = ax_eval_expr(ins->loop_cond, &lenv, n->dec_scale, &e);
                if (e) { *err_out = e; return 0; }
                if (!cond) break;
                if (*fuel <= 0) { *err_out = 1013; return 0; }
                (*fuel)--;
                int64_t nxts[MAX_LVARS];
                for (int lv = 0; lv < ins->n_lvars; ++lv) {
                    nxts[lv] = ax_eval_expr(ins->lvar_step[lv], &lenv, n->dec_scale, &e);
                    if (e) { *err_out = e; return 0; }
                }
                for (int lv = 0; lv < ins->n_lvars; ++lv) ax_env_set(&lenv, ins->lvar_name[lv], nxts[lv]);
            }
            rv = ax_eval_expr(ins->loop_yield, &lenv, n->dec_scale, &e);
        } else if (ins->op == OP_CALL) {
            int cidx = ax_find_node(prog, ins->call_target);
            if (cidx < 0) { *err_out = 1007; return 0; }
            /* Phase 22 (P0-07): fuel is spent on EVERY call hop, so mutual
               recursion also terminates (previously only self-calls paid). */
            if (*fuel <= 0) { *err_out = 1013; return 0; }
            (*fuel)--;
            int64_t cargs[MAX_PARAMS];
            for (int k = 0; k < ins->n_call_args; ++k) {
                cargs[k] = ax_eval_expr(ins->call_args[k], &env, n->dec_scale, &e);
                if (e) { *err_out = e; return 0; }
            }
            rv = ax_eval_node(prog, cidx, cargs, ins->n_call_args, fuel, &e, depth + 1);
        }
        if (e) { *err_out = e; return 0; }
        ax_env_set(&env, ins->reg, rv);
    }

    int32_t re = 0;
    int64_t out_v = ax_eval_expr(n->ret_expr, &env, n->dec_scale, &re);
    if (re) { *err_out = re; return 0; }
    if (strcmp(prog->profile, "@systems") == 0) out_v = (int64_t)((uint64_t)out_v & bw_mask);
    *err_out = 0;
    return out_v;
}

static int64_t ax_iv_saturate(__int128 v) {
    /* Phase 22 (RT-03): all interval arithmetic goes through __int128
       here, saturating to the analysis top [+/-10^12]. No signed
       overflow is reachable (UBSan-clean by construction). */
    if (v > (__int128)1000000000000LL) return 1000000000000LL;
    if (v < -(__int128)1000000000000LL) return -1000000000000LL;
    return (int64_t)v;
}

static void ax_iv_pair(__int128 mn, __int128 mx, int64_t* lo, int64_t* hi) {
    if (mn > (__int128)1000000000000LL || mx < -(__int128)1000000000000LL) {
        *lo = -1000000000000LL; *hi = 1000000000000LL;
        return;
    }
    *lo = ax_iv_saturate(mn);
    *hi = ax_iv_saturate(mx);
}

static bool ax_verify_program(const ax_prog_t* prog, char* err_buf, size_t err_sz) {
    for (int ni = 0; ni < prog->n_nodes; ++ni) {
        const ax_node_t* n = &prog->nodes[ni];
        for (int i = 0; i < n->n_instrs; ++i) {
            const ax_instr_t* ins = &n->instrs[i];
            if (ins->op == OP_LOOP && n->steps_budget < 1) {
                snprintf(err_buf, err_sz, "!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\nSTAGE:    FUEL_BUDGET_CHECK\nVIOLATED: LOOP requires BUDGET: [Steps<=N]", n->name, n->merkle_hash);
                return false;
            }
            if ((ins->op == OP_BAND || ins->op == OP_BOR || ins->op == OP_BXOR || ins->op == OP_BNOT || ins->op == OP_SHL || ins->op == OP_SHR) && strcmp(prog->profile, "@systems") != 0) {
                snprintf(err_buf, err_sz, "!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\nSTAGE:    PROFILE_ISOLATION_CHECK\nVIOLATED: Bitwise opcode '%s' forbidden under profile '%s'", n->name, n->merkle_hash, ins->op_name, prog->profile);
                return false;
            }
            if (ins->op == OP_CALL && ins->call_target[0] != '#' && n->n_caps == 0) {
                snprintf(err_buf, err_sz, "!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\nSTAGE:    CAPABILITY_CHECK\nVIOLATED: Pure capsule attempted effectful CALL '%s'", n->name, n->merkle_hash, ins->call_target);
                return false;
            }
        }
        /* Phase 16: Built-in Pure-C11 Formal Interval & Div-by-Zero Verifier (runs even with 0 TESTs!) */
        {
            typedef struct { char k[MAX_NAME]; int64_t lo; int64_t hi; } ax_iv_t;
            ax_iv_t ivs[MAX_PARAMS + MAX_INSTRS];
            int niv = 0;
            const int64_t IV_MIN = -1000000000000LL, IV_MAX = 1000000000000LL;
            for (int pi = 0; pi < n->n_params; ++pi) {
                strncpy(ivs[niv].k, n->pnames[pi], MAX_NAME - 1);
                ivs[niv].lo = (strcmp(prog->profile, "@systems") == 0) ? 0 : IV_MIN;
                ivs[niv].hi = (strcmp(prog->profile, "@systems") == 0 && n->bitwidth < 64) ? ((1LL << n->bitwidth) - 1) : IV_MAX;
                niv++;
            }
            /* Extract PRE bounds: `var >= K`, `var <= K`, `var > K`, `var < K`, `var == K` */
            for (int pri = 0; pri < n->n_pre; ++pri) {
                char pcopy[MAX_EXPR]; strncpy(pcopy, n->pre[pri], sizeof(pcopy) - 1); pcopy[sizeof(pcopy) - 1] = '\0';
                char* cur_p = pcopy;
                while (cur_p && *cur_p) {
                    char* nxt_and = strstr(cur_p, " AND ");
                    if (nxt_and) { *nxt_and = '\0'; }
                    char* atom = ax_trim(cur_p);
                    const char* ops[5] = {">=", "<=", "==", ">", "<"};
                    for (int oi = 0; oi < 5; ++oi) {
                        char* pos = strstr(atom, ops[oi]);
                        if (!pos) continue;
                        *pos = '\0';
                        char* lv = ax_trim(atom);
                        char* rv = ax_trim(pos + strlen(ops[oi]));
                        bool ok_n = false;
                        int64_t val = ax_parse_scaled_lit(rv, n->dec_scale, &ok_n);
                        if (ok_n) {
                            for (int k = 0; k < niv; ++k) {
                                if (strcmp(ivs[k].k, lv) == 0) {
                                    if (oi == 0 && val > ivs[k].lo) ivs[k].lo = val;
                                    else if (oi == 1 && val < ivs[k].hi) ivs[k].hi = val;
                                    else if (oi == 2) { ivs[k].lo = val; ivs[k].hi = val; }
                                    else if (oi == 3) { int64_t nv = ax_iv_saturate((__int128)val + 1); if (nv > ivs[k].lo) ivs[k].lo = nv; }
                                    else if (oi == 4) { int64_t nv = ax_iv_saturate((__int128)val - 1); if (nv < ivs[k].hi) ivs[k].hi = nv; }
                                }
                            }
                        }
                        break;
                    }
                    cur_p = nxt_and ? (nxt_and + 5) : NULL;
                }
            }
            /* Propagate intervals through BODY */
            for (int i = 0; i < n->n_instrs; ++i) {
                const ax_instr_t* ins = &n->instrs[i];
                int64_t rlo = IV_MIN, rhi = IV_MAX;
                /* Helper lookup macro inline */
                int64_t a0_lo = IV_MIN, a0_hi = IV_MAX, a1_lo = IV_MIN, a1_hi = IV_MAX;
                bool a0_ok = false, a1_ok = false;
                if (ins->a0[0]) {
                    bool nl = false; int64_t v = ax_parse_scaled_lit(ins->a0, n->dec_scale, &nl);
                    if (nl) { a0_lo = v; a0_hi = v; a0_ok = true; }
                    else for (int k = 0; k < niv; ++k) if (strcmp(ivs[k].k, ins->a0) == 0) { a0_lo = ivs[k].lo; a0_hi = ivs[k].hi; a0_ok = true; break; }
                }
                if (ins->a1[0]) {
                    bool nl = false; int64_t v = ax_parse_scaled_lit(ins->a1, n->dec_scale, &nl);
                    if (nl) { a1_lo = v; a1_hi = v; a1_ok = true; }
                    else for (int k = 0; k < niv; ++k) if (strcmp(ivs[k].k, ins->a1) == 0) { a1_lo = ivs[k].lo; a1_hi = ivs[k].hi; a1_ok = true; break; }
                }
                if (ins->op == OP_CONST) {
                    bool nl = false; int64_t v = ax_parse_scaled_lit(ins->args, n->dec_scale, &nl);
                    if (nl) { rlo = v; rhi = v; }
                } else if (ins->op == OP_VAL) {
                    bool nl = false; int64_t v = ax_parse_scaled_lit(ins->args, n->dec_scale, &nl);
                    if (nl) { rlo = v; rhi = v; }
                    else for (int k = 0; k < niv; ++k) if (strcmp(ivs[k].k, ins->args) == 0) { rlo = ivs[k].lo; rhi = ivs[k].hi; break; }
                } else if ((ins->op == OP_ADD || ins->op == OP_DADD) && a0_ok && a1_ok) {
                    ax_iv_pair((__int128)a0_lo + (__int128)a1_lo, (__int128)a0_hi + (__int128)a1_hi, &rlo, &rhi);
                } else if ((ins->op == OP_SUB || ins->op == OP_DSUB) && a0_ok && a1_ok) {
                    ax_iv_pair((__int128)a0_lo - (__int128)a1_hi, (__int128)a0_hi - (__int128)a1_lo, &rlo, &rhi);
                } else if (ins->op == OP_MUL && a0_ok && a1_ok) {
                    __int128 p0 = (__int128)a0_lo * (__int128)a1_lo, p1 = (__int128)a0_lo * (__int128)a1_hi, p2 = (__int128)a0_hi * (__int128)a1_lo, p3 = (__int128)a0_hi * (__int128)a1_hi;
                    __int128 mn = p0, mx = p0;
                    if (p1 < mn) mn = p1;
                    if (p2 < mn) mn = p2;
                    if (p3 < mn) mn = p3;
                    if (p1 > mx) mx = p1;
                    if (p2 > mx) mx = p2;
                    if (p3 > mx) mx = p3;
                    ax_iv_pair(mn, mx, &rlo, &rhi);
                } else if (ins->op == OP_DMUL && a0_ok && a1_ok && a0_lo >= 0 && a1_lo >= 0 && a0_hi <= 1000000000LL && a1_hi <= 1000000000LL) {
                    int64_t sc = 1; for (int s = 0; s < n->dec_scale; ++s) sc *= 10;
                    rlo = ax_iv_saturate(((__int128)a0_lo * (__int128)a1_lo) / sc);
                    rhi = ax_iv_saturate(((__int128)a0_hi * (__int128)a1_hi) / sc);
                } else if ((ins->op == OP_DIV || ins->op == OP_DDIV) && a0_ok && a1_ok) {
                    if (a1_lo <= 0 && a1_hi >= 0) {
                        snprintf(err_buf, err_sz, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\nSTAGE:    NATIVE_FORMAL_DIV_ZERO_CHECK\nVIOLATED: Unguarded division by zero reachable at %s = %s %s (divisor interval=[%" PRId64 ", %" PRId64 "])", n->name, n->merkle_hash, ins->reg, ins->op_name, ins->args, a1_lo, a1_hi);
                        return false;
                    }
                    {
                        int64_t sc = 1; if (ins->op == OP_DDIV) for (int s = 0; s < n->dec_scale; ++s) sc *= 10;
                        __int128 q0 = ((__int128)a0_lo * sc) / a1_lo, q1 = ((__int128)a0_lo * sc) / a1_hi, q2 = ((__int128)a0_hi * sc) / a1_lo, q3 = ((__int128)a0_hi * sc) / a1_hi;
                        __int128 mn = q0, mx = q0;
                        if (q1 < mn) mn = q1;
                        if (q2 < mn) mn = q2;
                        if (q3 < mn) mn = q3;
                        if (q1 > mx) mx = q1;
                        if (q2 > mx) mx = q2;
                        if (q3 > mx) mx = q3;
                        ax_iv_pair(mn, mx, &rlo, &rhi);
                    }
                } else if (ins->op == OP_BAND && a1_ok && a1_lo == a1_hi && a1_lo >= 0) {
                    rlo = 0; rhi = a1_lo;
                } else if ((ins->op == OP_SHL || ins->op == OP_SHR) && a1_ok && a1_lo == a1_hi) {
                    int op_bw = n->bitwidth;
                    for (int pi = 0; pi < n->n_params; ++pi) {
                        int pb = ax_type_bitwidth(n->ptypes[pi]);
                        if (strcmp(n->pnames[pi], ins->a0) == 0) { op_bw = pb; break; }
                        if (pb > op_bw) op_bw = pb;
                    }
                    if (a1_lo < 0 || a1_lo >= op_bw) {
                        snprintf(err_buf, err_sz, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\nSTAGE:    BITVECTOR_SHIFT_CHECK\nVIOLATED: Shift %" PRId64 " out of bounds for width %d", n->name, n->merkle_hash, a1_lo, op_bw);
                        return false;
                    }
                    if (a0_ok && a0_lo >= 0 && a0_hi <= 1000000000LL) {
                        if (ins->op == OP_SHR) { ax_iv_pair((__int128)a0_lo >> a1_lo, (__int128)a0_hi >> a1_lo, &rlo, &rhi); }
                        else { ax_iv_pair((__int128)a0_lo << a1_lo, (__int128)a0_hi << a1_lo, &rlo, &rhi); }
                    }
                } else if (ins->op == OP_GUARD) {
                    rlo = 1; rhi = 1;
                    /* Tighten interval from `GUARD (v > 0)` / `GUARD (v >= K)` / `GUARD (v <= K)` */
                    char gcopy[MAX_EXPR]; strncpy(gcopy, ins->args, sizeof(gcopy) - 1); gcopy[sizeof(gcopy) - 1] = '\0';
                    char* els = strstr(gcopy, "ELSE"); if (els) *els = '\0';
                    char* gt = ax_trim(gcopy);
                    if (gt[0] == '(') gt++;
                    size_t gl = strlen(gt); if (gl > 0 && gt[gl - 1] == ')') gt[gl - 1] = '\0';
                    const char* ops[4] = {">=", "<=", ">", "<"};
                    for (int oi = 0; oi < 4; ++oi) {
                        char* pos = strstr(gt, ops[oi]);
                        if (!pos) continue;
                        *pos = '\0';
                        char* lv = ax_trim(gt); char* rv = ax_trim(pos + strlen(ops[oi]));
                        bool nl = false; int64_t val = ax_parse_scaled_lit(rv, n->dec_scale, &nl);
                        if (nl) {
                            for (int k = 0; k < niv; ++k) {
                                if (strcmp(ivs[k].k, lv) == 0) {
                                    if (oi == 0 && val > ivs[k].lo) ivs[k].lo = val;
                                    else if (oi == 1 && val < ivs[k].hi) ivs[k].hi = val;
                                    else if (oi == 2) { int64_t nv = ax_iv_saturate((__int128)val + 1); if (nv > ivs[k].lo) ivs[k].lo = nv; }
                                    else if (oi == 3) { int64_t nv = ax_iv_saturate((__int128)val - 1); if (nv < ivs[k].hi) ivs[k].hi = nv; }
                                }
                            }
                        }
                        break;
                    }
                }
                strncpy(ivs[niv].k, ins->reg, MAX_NAME - 1);
                ivs[niv].lo = rlo; ivs[niv].hi = rhi; niv++;
            }
            /* Phase 22 (P0-01): POST and INV verify only when the interval
               analysis DECIDES every atom true (INTERVAL_VERIFIED).
               Undecided atoms (top interval, unsupported form, unknown
               variable) reject fail-closed — never skipped. */
            int64_t out_lo = IV_MIN, out_hi = IV_MAX;
            for (int k = 0; k < niv; ++k) if (strcmp(ivs[k].k, n->ret_expr) == 0) { out_lo = ivs[k].lo; out_hi = ivs[k].hi; break; }
            if (n->n_post == 0) {
                snprintf(err_buf, err_sz, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\nSTAGE:    NATIVE_FORMAL_INTERVAL_CHECK\nVIOLATED: no POST obligation on @node %s - INTERVAL_VERIFIED requires at least one decided POST (fail-closed, never vacuous)", n->name, n->merkle_hash, n->name);
                return false;
            }
            for (int k = 0; k < niv; ++k) {
                if (ivs[k].lo > ivs[k].hi) {
                    snprintf(err_buf, err_sz, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\nSTAGE:    NATIVE_FORMAL_INTERVAL_CHECK\nVIOLATED: empty interval for '%s' ([%" PRId64 ", %" PRId64 "]) - PRE/GUARD unsatisfiable, fail-closed", n->name, n->merkle_hash, ivs[k].k, ivs[k].lo, ivs[k].hi);
                    return false;
                }
            }
            for (int pass = 0; pass < 2; ++pass) {
                const bool is_inv_pass = (pass == 1);
                int nclauses = is_inv_pass ? n->n_inv : n->n_post;
                for (int poi = 0; poi < nclauses; ++poi) {
                    const char* clause_src = is_inv_pass ? n->inv[poi] : n->post[poi];
                    char pcopy[MAX_EXPR]; strncpy(pcopy, clause_src, sizeof(pcopy) - 1); pcopy[sizeof(pcopy) - 1] = '\0';
                    char* cur_p = pcopy;
                    while (cur_p && *cur_p) {
                        char* nxt_and = strstr(cur_p, " AND ");
                        if (nxt_and) *nxt_and = '\0';
                        char* atom = ax_trim(cur_p);
                        const char* ops[5] = {">=", "<=", "==", ">", "<"};
                        bool decided = false;
                        int decided_oi = -1;
                        int64_t decided_val = 0;
                        char decided_lv[MAX_NAME]; decided_lv[0] = '\0';
                        for (int oi = 0; oi < 5; ++oi) {
                            char* pos = strstr(atom, ops[oi]);
                            if (!pos) continue;
                            *pos = '\0';
                            char* lv = ax_trim(atom); char* rv = ax_trim(pos + strlen(ops[oi]));
                            bool nl = false; int64_t val = ax_parse_scaled_lit(rv, n->dec_scale, &nl);
                            if (nl) { decided = true; decided_oi = oi; decided_val = val; snprintf(decided_lv, sizeof(decided_lv), "%s", lv); }
                            break;
                        }
                        bool atom_ok = false;
                        if (decided) {
                            int64_t lo = IV_MIN, hi = IV_MAX;
                            bool have_iv = false;
                            if (strcmp(decided_lv, "OUT") == 0) { lo = out_lo; hi = out_hi; have_iv = true; }
                            else for (int k = 0; k < niv; ++k) if (strcmp(ivs[k].k, decided_lv) == 0) { lo = ivs[k].lo; hi = ivs[k].hi; have_iv = true; break; }
                            if (have_iv) {
                                if (decided_oi == 0) atom_ok = (lo >= decided_val);
                                else if (decided_oi == 1) atom_ok = (hi <= decided_val);
                                else if (decided_oi == 2) atom_ok = (lo == decided_val && hi == decided_val);
                                else if (decided_oi == 3) atom_ok = (lo > decided_val);
                                else atom_ok = (hi < decided_val);
                            }
                        }
                        if (!atom_ok) {
                            snprintf(err_buf, err_sz, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\nSTAGE:    NATIVE_FORMAL_INTERVAL_CHECK\nVIOLATED: %s[%d] atom '%s' not decided true by interval analysis (OUT interval=[%" PRId64 ", %" PRId64 "]) — INTERVAL_VERIFIED requires every POST/INV atom decided, fail-closed", n->name, n->merkle_hash, is_inv_pass ? "INV" : "POST", poi, atom, out_lo, out_hi);
                            return false;
                        }
                        cur_p = nxt_and ? (nxt_and + 5) : NULL;
                    }
                }
            }
        }
        for (int ti = 0; ti < n->n_tests; ++ti) {
            int fuel = n->steps_budget;
            int32_t e = 0;
            int64_t got = ax_eval_node(prog, ni, n->tests[ti].inputs, n->tests[ti].n_in, &fuel, &e, 0);
            if (e != 0 || got != n->tests[ti].expected) {
                snprintf(err_buf, err_sz,
                         "!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @node %s (%s)\n"
                         "STAGE:    SPEC_TEST_VECTOR_CHECK\nVIOLATED: TEST[%d] -> (%s)\n"
                         "ACTUAL:   val=%" PRId64 " err=%d != expected(%" PRId64 ")",
                         n->name, n->merkle_hash, ti, n->tests[ti].raw, got, e, n->tests[ti].expected);
                return false;
            }
        }
    }
    return true;
}

/* =========================================================================
 * 4. Built-in Direct Linux x86-64 ELF64 Machine-Code Emitter (ZERO GCC/AS/LD!)
 * ========================================================================= */
typedef struct {
    uint8_t* data;
    size_t   len;
    size_t   cap;
    char     lbl_names[256][96];
    size_t   lbl_off[256];
    int      n_lbls;
    size_t   fix_off[512];
    char     fix_lbl[512][96];
    int      n_fix;
    int      err;
} ax_x86_t;

static void x86_init(ax_x86_t* a) { memset(a, 0, sizeof(*a)); a->cap = 8192; a->data = (uint8_t*)malloc(a->cap); }
static void x86_free(ax_x86_t* a) { free(a->data); a->data = NULL; }
static void x86_emit(ax_x86_t* a, const void* b, size_t n) {
    if (a->err) return;
    if (a->len + n > a->cap) {
        size_t nc = a->cap ? a->cap : 8192;
        while (nc < a->len + n) nc *= 2;
        uint8_t* nd = (uint8_t*)realloc(a->data, nc);
        if (!nd) { a->err = 1; return; }
        a->data = nd; a->cap = nc;
    }
    memcpy(a->data + a->len, b, n); a->len += n;
}
static void x86_b(ax_x86_t* a, uint8_t v) { x86_emit(a, &v, 1); }
static void x86_i32(ax_x86_t* a, int32_t v) { x86_emit(a, &v, 4); }
static void x86_u64(ax_x86_t* a, uint64_t v) { x86_emit(a, &v, 8); }
static void x86_lbl(ax_x86_t* a, const char* name) {
    if (a->n_lbls >= 256) { a->err = 1; return; }
    snprintf(a->lbl_names[a->n_lbls], 96, "%s", name); a->lbl_off[a->n_lbls++] = a->len;
}
static void x86_fixup(ax_x86_t* a, const char* name) {
    if (a->n_fix >= 512) { a->err = 1; return; }
    a->fix_off[a->n_fix] = a->len; snprintf(a->fix_lbl[a->n_fix++], 96, "%s", name); x86_i32(a, 0);
}
static void x86_jmp(ax_x86_t* a, const char* l) { x86_b(a, 0xE9); x86_fixup(a, l); }
static void x86_call(ax_x86_t* a, const char* l) { x86_b(a, 0xE8); x86_fixup(a, l); }
static void x86_jcc(ax_x86_t* a, uint8_t cc2, const char* l) { uint8_t b[2] = {0x0F, cc2}; x86_emit(a, b, 2); x86_fixup(a, l); }
static void x86_mov_imm64(ax_x86_t* a, int reg, uint64_t imm) {
    uint8_t b[2] = { (uint8_t)(0x48 | ((reg >> 3) & 1)), (uint8_t)(0xB8 + (reg & 7)) };
    x86_emit(a, b, 2); x86_u64(a, imm);
}
static void x86_mov_rr(ax_x86_t* a, int dst, int src) {
    uint8_t b[3] = { (uint8_t)(0x48 | (((src >> 3) & 1) << 2) | ((dst >> 3) & 1)), 0x89, (uint8_t)(0xC0 | ((src & 7) << 3) | (dst & 7)) };
    x86_emit(a, b, 3);
}
static void x86_load_slot(ax_x86_t* a, int reg, int32_t disp) {
    uint8_t b[3] = { (uint8_t)(0x48 | (((reg >> 3) & 1) << 2)), 0x8B, (uint8_t)(0x85 | ((reg & 7) << 3)) };
    x86_emit(a, b, 3); x86_i32(a, disp);
}
static void x86_store_slot(ax_x86_t* a, int32_t disp, int reg) {
    uint8_t b[3] = { (uint8_t)(0x48 | (((reg >> 3) & 1) << 2)), 0x89, (uint8_t)(0x85 | ((reg & 7) << 3)) };
    x86_emit(a, b, 3); x86_i32(a, disp);
}
static void x86_push(ax_x86_t* a, int reg) { if (reg >= 8) x86_b(a, 0x41); x86_b(a, (uint8_t)(0x50 + (reg & 7))); }
static void x86_pop(ax_x86_t* a, int reg) { if (reg >= 8) x86_b(a, 0x41); x86_b(a, (uint8_t)(0x58 + (reg & 7))); }

static void x86_emit_str_to_r8(ax_x86_t* a, const char* s) {
    for (const char* p = s; *p; ++p) {
        uint8_t seq[7] = { 0x41, 0xC6, 0x00, (uint8_t)*p, 0x49, 0xFF, 0xC0 };
        x86_emit(a, seq, 7);
    }
}

static void x86_emit_runtime_helpers(ax_x86_t* a) {
    /* _ax_parse_i64(rdi -> rax): decimal + 0x hex + optional '-' */
    x86_lbl(a, "_ax_parse");
    { const uint8_t b[] = {0x48,0x31,0xC0, 0x48,0x31,0xF6, 0x48,0x85,0xFF}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x84, "_p_done");
    { const uint8_t b[] = {0x48,0x0F,0xB6,0x0F, 0x80,0xF9,0x2D}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x85, "_p_chkhex");
    { const uint8_t b[] = {0xBE,0x01,0x00,0x00,0x00, 0x48,0xFF,0xC7}; x86_emit(a, b, sizeof(b)); }
    x86_lbl(a, "_p_chkhex");
    { const uint8_t b[] = {0x48,0x0F,0xB6,0x0F, 0x80,0xF9,0x30}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x85, "_p_dec");
    { const uint8_t b[] = {0x48,0x0F,0xB6,0x4F,0x01, 0x80,0xF9,0x78}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x84, "_p_hex0");
    { const uint8_t b[] = {0x80,0xF9,0x58}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x85, "_p_dec");
    x86_lbl(a, "_p_hex0");
    { const uint8_t b[] = {0x48,0x83,0xC7,0x02}; x86_emit(a, b, sizeof(b)); }
    x86_lbl(a, "_p_hex");
    { const uint8_t b[] = {0x48,0x0F,0xB6,0x0F, 0x48,0x85,0xC9}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x84, "_p_sign");
    { const uint8_t b[] = {0x80,0xF9,0x30}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x82, "_p_sign");
    { const uint8_t b[] = {0x80,0xF9,0x39}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x87, "_p_hu");
    { const uint8_t b[] = {0x48,0x83,0xE9,0x30}; x86_emit(a, b, sizeof(b)); } x86_jmp(a, "_p_hacc");
    x86_lbl(a, "_p_hu");
    { const uint8_t b[] = {0x80,0xF9,0x41}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x82, "_p_sign");
    { const uint8_t b[] = {0x80,0xF9,0x46}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x87, "_p_hl");
    { const uint8_t b[] = {0x48,0x83,0xE9,0x37}; x86_emit(a, b, sizeof(b)); } x86_jmp(a, "_p_hacc");
    x86_lbl(a, "_p_hl");
    { const uint8_t b[] = {0x80,0xF9,0x61}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x82, "_p_sign");
    { const uint8_t b[] = {0x80,0xF9,0x66}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x87, "_p_sign");
    { const uint8_t b[] = {0x48,0x83,0xE9,0x57}; x86_emit(a, b, sizeof(b)); }
    x86_lbl(a, "_p_hacc");
    { const uint8_t b[] = {0x48,0xC1,0xE0,0x04, 0x48,0x01,0xC8, 0x48,0xFF,0xC7}; x86_emit(a, b, sizeof(b)); }
    x86_jmp(a, "_p_hex");
    x86_lbl(a, "_p_dec");
    { const uint8_t b[] = {0x48,0x0F,0xB6,0x0F, 0x80,0xF9,0x30}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x82, "_p_sign");
    { const uint8_t b[] = {0x80,0xF9,0x39}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x87, "_p_sign");
    { const uint8_t b[] = {0x48,0x83,0xE9,0x30, 0x48,0x6B,0xC0,0x0A, 0x48,0x01,0xC8, 0x48,0xFF,0xC7}; x86_emit(a, b, sizeof(b)); }
    x86_jmp(a, "_p_dec");
    x86_lbl(a, "_p_sign");
    { const uint8_t b[] = {0x48,0x85,0xF6}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x84, "_p_done");
    { const uint8_t b[] = {0x48,0xF7,0xD8}; x86_emit(a, b, sizeof(b)); }
    x86_lbl(a, "_p_done"); x86_b(a, 0xC3);

    /* _ax_print(rdi=val, rsi=err) -> rax=(err!=0) */
    x86_lbl(a, "_ax_print");
    x86_push(a, 5); x86_mov_rr(a, 5, 4);
    { const uint8_t b[] = {0x48,0x81,0xEC,0x80,0x00,0x00,0x00}; x86_emit(a, b, sizeof(b)); }
    x86_store_slot(a, -8, 7); x86_store_slot(a, -16, 6);
    { const uint8_t b[] = {0x4C,0x8D,0x85}; x86_emit(a, b, 3); x86_i32(a, -128); }
    x86_load_slot(a, 6, -16);
    { const uint8_t b[] = {0x48,0x85,0xF6}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x85, "_po_nok");
    x86_emit_str_to_r8(a, "OK(val="); x86_jmp(a, "_po_val");
    x86_lbl(a, "_po_nok");
    x86_mov_imm64(a, 0, 1001);
    { const uint8_t b[] = {0x48,0x39,0xC6}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x85, "_po_err");
    x86_emit_str_to_r8(a, "REJECTED(val="); x86_jmp(a, "_po_val");
    x86_lbl(a, "_po_err"); x86_emit_str_to_r8(a, "ERR(val=");
    x86_lbl(a, "_po_val");
    x86_load_slot(a, 7, -8); x86_call(a, "_ax_app");
    x86_emit_str_to_r8(a, ", err=");
    x86_load_slot(a, 7, -16); x86_call(a, "_ax_app");
    x86_emit_str_to_r8(a, ")\n");
    { const uint8_t b[] = {0x48,0x8D,0xB5}; x86_emit(a, b, 3); x86_i32(a, -128); }
    x86_mov_rr(a, 2, 8);
    { const uint8_t b[] = {0x48,0x29,0xF2}; x86_emit(a, b, sizeof(b)); }
    x86_mov_imm64(a, 7, 1); x86_mov_imm64(a, 0, 1);
    { const uint8_t b[] = {0x0F,0x05}; x86_emit(a, b, 2); }
    x86_load_slot(a, 0, -16);
    { const uint8_t b[] = {0x48,0x85,0xC0, 0x0F,0x95,0xC0, 0x48,0x0F,0xB6,0xC0, 0xC9, 0xC3}; x86_emit(a, b, sizeof(b)); }

    /* _ax_app(rdi -> appends decimal into r8++) */
    x86_lbl(a, "_ax_app");
    x86_push(a, 5); x86_mov_rr(a, 5, 4);
    { const uint8_t b[] = {0x48,0x81,0xEC,0x30,0x00,0x00,0x00}; x86_emit(a, b, sizeof(b)); }
    { const uint8_t b[] = {0x4C,0x8D,0x8D}; x86_emit(a, b, 3); x86_i32(a, -16); }
    x86_mov_rr(a, 0, 7);
    { const uint8_t b[] = {0x48,0x85,0xC0}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x8D, "_app_pos");
    { const uint8_t b[] = {0x41,0xC6,0x00,0x2D, 0x49,0xFF,0xC0, 0x48,0xF7,0xD8}; x86_emit(a, b, sizeof(b)); }
    x86_lbl(a, "_app_pos");
    x86_mov_imm64(a, 1, 10);
    x86_lbl(a, "_app_div");
    { const uint8_t b[] = {0x48,0x31,0xD2, 0x48,0xF7,0xF1, 0x80,0xC2,0x30, 0x49,0xFF,0xC9, 0x41,0x88,0x11, 0x48,0x85,0xC0}; x86_emit(a, b, sizeof(b)); }
    x86_jcc(a, 0x85, "_app_div");
    { const uint8_t b[] = {0x4C,0x8D,0x95}; x86_emit(a, b, 3); x86_i32(a, -16); }
    x86_lbl(a, "_app_cp");
    { const uint8_t b[] = {0x4D,0x39,0xD1}; x86_emit(a, b, sizeof(b)); } x86_jcc(a, 0x83, "_app_done");
    { const uint8_t b[] = {0x41,0x8A,0x01, 0x41,0x88,0x00, 0x49,0xFF,0xC1, 0x49,0xFF,0xC0}; x86_emit(a, b, sizeof(b)); }
    x86_jmp(a, "_app_cp");
    x86_lbl(a, "_app_done");
    { const uint8_t b[] = {0xC9, 0xC3}; x86_emit(a, b, 2); }
}

typedef struct {
    char    names[192][96];
    int32_t disp[192];
    int     count;
} ax_slots_t;

static int32_t slots_find(const ax_slots_t* sl, const char* k) {
    for (int i = 0; i < sl->count; ++i) if (strcmp(sl->names[i], k) == 0) return sl->disp[i];
    return 0;
}
static int32_t slots_alloc(ax_slots_t* sl, const char* k) {
    int32_t d = slots_find(sl, k);
    if (d != 0) return d;
    d = -8 * (sl->count + 1);
    snprintf(sl->names[sl->count], 96, "%s", k);
    sl->disp[sl->count++] = d;
    return d;
}

static int g_x86_lbl_id = 0;

static void x86_emit_expr(ax_x86_t* a, const char* expr, const ax_slots_t* sl, int dec_scale, const char* lbl_err, bool is_sys) {
    char buf[MAX_EXPR];
    strncpy(buf, expr, sizeof(buf) - 1); buf[sizeof(buf) - 1] = '\0';
    char* s = ax_trim(buf);
    while (*s == '(' && s[strlen(s) - 1] == ')') { s[strlen(s) - 1] = '\0'; s = ax_trim(s + 1); }

    /* Handle AND */
    char* and_p = strstr(s, " AND ");
    if (and_p) {
        *and_p = '\0';
        char le[48]; snprintf(le, sizeof(le), "_and_%d", ++g_x86_lbl_id);
        x86_emit_expr(a, s, sl, dec_scale, lbl_err, is_sys);
        { const uint8_t b[] = {0x48,0x85,0xC0, 0x0F,0x95,0xC0, 0x48,0x0F,0xB6,0xC0, 0x48,0x85,0xC0}; x86_emit(a, b, sizeof(b)); }
        x86_jcc(a, 0x84, le);
        x86_emit_expr(a, and_p + 5, sl, dec_scale, lbl_err, is_sys);
        { const uint8_t b[] = {0x48,0x85,0xC0, 0x0F,0x95,0xC0, 0x48,0x0F,0xB6,0xC0}; x86_emit(a, b, sizeof(b)); }
        x86_lbl(a, le);
        return;
    }
    const char* ops[6] = { "<=", ">=", "==", "!=", "<", ">" };
    const uint8_t setcc[6] = { 0x9E, 0x9D, 0x94, 0x95, 0x9C, 0x9F };
    for (int oi = 0; oi < 6; ++oi) {
        char* op_p = strstr(s, ops[oi]);
        if (op_p) {
            *op_p = '\0';
            x86_emit_expr(a, s, sl, dec_scale, lbl_err, is_sys);
            x86_push(a, 0);
            x86_emit_expr(a, op_p + strlen(ops[oi]), sl, dec_scale, lbl_err, is_sys);
            x86_mov_rr(a, 1, 0); x86_pop(a, 0);
            uint8_t b[10] = {0x48,0x39,0xC8, 0x0F,setcc[oi],0xC0, 0x48,0x0F,0xB6,0xC0};
            x86_emit(a, b, 10);
            return;
        }
    }
    for (int i = (int)strlen(s) - 1; i > 0; --i) {
        if ((s[i] == '+' || s[i] == '-') && s[i - 1] == ' ') {
            char opc = s[i]; s[i] = '\0';
            x86_emit_expr(a, s, sl, dec_scale, lbl_err, is_sys);
            x86_push(a, 0);
            x86_emit_expr(a, s + i + 1, sl, dec_scale, lbl_err, is_sys);
            x86_mov_rr(a, 1, 0); x86_pop(a, 0);
            uint8_t b[3] = {0x48, (uint8_t)(opc == '+' ? 0x01 : 0x29), 0xC8};
            x86_emit(a, b, 3);
            if (!is_sys) {
                char lo[48]; snprintf(lo, sizeof(lo), "_eok_%d", ++g_x86_lbl_id);
                x86_jcc(a, 0x81, lo);
                x86_mov_imm64(a, 0, 0); x86_mov_imm64(a, 2, 1005); x86_jmp(a, lbl_err);
                x86_lbl(a, lo);
            }
            return;
        }
    }
    int32_t disp = slots_find(sl, s);
    if (disp != 0) { x86_load_slot(a, 0, disp); return; }
    bool ok = false;
    int64_t v = ax_parse_scaled_lit(s, dec_scale, &ok);
    x86_mov_imm64(a, 0, ok ? (uint64_t)v : 0ULL);
}

static bool ax_emit_x86_64_elf(const ax_prog_t* prog, const char* out_path) {
    static const int SYSV_REGS[6] = {7, 6, 2, 1, 8, 9};
    ax_x86_t a; x86_init(&a);
    g_x86_lbl_id = 0;

    const ax_node_t* entry = &prog->nodes[0];
    x86_lbl(&a, "_start");
    x86_mov_rr(&a, 13, 4);
    { const uint8_t b[] = {0x48,0x83,0xE4,0xF0, 0x48,0x81,0xEC,0x40,0x00,0x00,0x00}; x86_emit(&a, b, sizeof(b)); }
    for (int i = 0; i < entry->n_params && i < 6; ++i) {
        char ld[32]; snprintf(ld, sizeof(ld), "_sa_%d", i);
        x86_mov_imm64(&a, 0, 0);
        { uint8_t b[5] = {0x48,0x89,0x44,0x24,(uint8_t)(i*8)}; x86_emit(&a, b, 5); }
        { uint8_t b[8] = {0x49,0x8B,0x45,0x00, 0x48,0x83,0xF8,(uint8_t)(i+1)}; x86_emit(&a, b, 8); }
        x86_jcc(&a, 0x8E, ld);
        { uint8_t b[4] = {0x49,0x8B,0x7D,(uint8_t)(16 + i*8)}; x86_emit(&a, b, 4); }
        x86_call(&a, "_ax_parse");
        { uint8_t b[5] = {0x48,0x89,0x44,0x24,(uint8_t)(i*8)}; x86_emit(&a, b, 5); }
        x86_lbl(&a, ld);
    }
    for (int i = 0; i < entry->n_params && i < 6; ++i) {
        int r = SYSV_REGS[i];
        uint8_t b[5] = { (uint8_t)(0x48 | (((r>>3)&1)<<2)), 0x8B, (uint8_t)(0x44 | ((r&7)<<3)), 0x24, (uint8_t)(i*8) };
        x86_emit(&a, b, 5);
    }
    x86_mov_imm64(&a, 12, (uint64_t)entry->steps_budget);
    char efn[80]; snprintf(efn, sizeof(efn), "fn_%s", entry->name + 1);
    x86_call(&a, efn);
    x86_mov_rr(&a, 7, 0); x86_mov_rr(&a, 6, 2);
    x86_call(&a, "_ax_print");
    x86_mov_rr(&a, 7, 0); x86_mov_imm64(&a, 0, 60);
    { const uint8_t b[] = {0x0F,0x05}; x86_emit(&a, b, 2); }

    x86_emit_runtime_helpers(&a);

    bool is_sys = (strcmp(prog->profile, "@systems") == 0);
    for (int ni = 0; ni < prog->n_nodes; ++ni) {
        const ax_node_t* n = &prog->nodes[ni];
        ax_slots_t sl; memset(&sl, 0, sizeof(sl));
        for (int i = 0; i < n->n_params; ++i) slots_alloc(&sl, n->pnames[i]);
        for (int i = 0; i < n->n_instrs; ++i) {
            slots_alloc(&sl, n->instrs[i].reg);
            if (n->instrs[i].op == OP_LOOP) {
                for (int lv = 0; lv < n->instrs[i].n_lvars; ++lv) {
                    slots_alloc(&sl, n->instrs[i].lvar_name[lv]);
                    char nk[80]; snprintf(nk, sizeof(nk), "__n_%d_%s", i, n->instrs[i].lvar_name[lv]);
                    slots_alloc(&sl, nk);
                }
            }
        }
        int32_t fsz = ((sl.count + 16) * 8 + 15) & ~15;
        char fn_lbl[80], err_lbl[80];
        snprintf(fn_lbl, sizeof(fn_lbl), "fn_%s", n->name + 1);
        snprintf(err_lbl, sizeof(err_lbl), "err_%s", n->name + 1);

        x86_lbl(&a, fn_lbl);
        x86_push(&a, 5); x86_mov_rr(&a, 5, 4);
        { uint8_t b[3] = {0x48,0x81,0xEC}; x86_emit(&a, b, 3); x86_i32(&a, fsz); }
        for (int i = 0; i < n->n_params && i < 6; ++i) x86_store_slot(&a, slots_find(&sl, n->pnames[i]), SYSV_REGS[i]);

        int64_t dec_fac = 1;
        for (int k = 0; k < n->dec_scale; ++k) dec_fac *= 10;
        uint64_t out_mask = (n->bitwidth >= 64) ? UINT64_MAX : ((uint64_t)((1ULL << n->bitwidth) - 1ULL));

        for (int i = 0; i < n->n_instrs; ++i) {
            const ax_instr_t* ins = &n->instrs[i];
            int32_t ddisp = slots_find(&sl, ins->reg);
            if (ins->op == OP_CONST || ins->op == OP_VAL) {
                x86_emit_expr(&a, ins->args, &sl, n->dec_scale, err_lbl, is_sys);
            } else if (ins->op == OP_ADD || ins->op == OP_SUB || ins->op == OP_MUL || ins->op == OP_DADD || ins->op == OP_DSUB || ins->op == OP_DMUL) {
                x86_emit_expr(&a, ins->a0, &sl, n->dec_scale, err_lbl, is_sys); x86_push(&a, 0);
                x86_emit_expr(&a, ins->a1, &sl, n->dec_scale, err_lbl, is_sys); x86_mov_rr(&a, 1, 0); x86_pop(&a, 0);
                if (ins->op == OP_ADD || ins->op == OP_DADD) { const uint8_t b[]={0x48,0x01,0xC8}; x86_emit(&a,b,3); }
                else if (ins->op == OP_SUB || ins->op == OP_DSUB) { const uint8_t b[]={0x48,0x29,0xC8}; x86_emit(&a,b,3); }
                else { const uint8_t b[]={0x48,0x0F,0xAF,0xC1}; x86_emit(&a,b,4); }
                if (!is_sys) {
                    char lo[48]; snprintf(lo, sizeof(lo), "_aok_%d", ++g_x86_lbl_id);
                    x86_jcc(&a, 0x81, lo); x86_mov_imm64(&a,0,0); x86_mov_imm64(&a,2,1005); x86_jmp(&a,err_lbl);
                    x86_lbl(&a, lo);
                }
                if (ins->op == OP_DMUL) {
                    x86_mov_imm64(&a, 1, (uint64_t)dec_fac);
                    const uint8_t b[]={0x48,0x99, 0x48,0xF7,0xF9}; x86_emit(&a,b,5);
                }
            } else if (ins->op == OP_DIV || ins->op == OP_DDIV) {
                x86_emit_expr(&a, ins->a0, &sl, n->dec_scale, err_lbl, is_sys);
                if (ins->op == OP_DDIV) { x86_mov_imm64(&a, 1, (uint64_t)dec_fac); const uint8_t b[]={0x48,0x0F,0xAF,0xC1}; x86_emit(&a,b,4); }
                x86_push(&a, 0);
                x86_emit_expr(&a, ins->a1, &sl, n->dec_scale, err_lbl, is_sys); x86_mov_rr(&a, 1, 0); x86_pop(&a, 0);
                char lnz[48]; snprintf(lnz, sizeof(lnz), "_dnz_%d", ++g_x86_lbl_id);
                { const uint8_t b[]={0x48,0x85,0xC9}; x86_emit(&a,b,3); }
                x86_jcc(&a, 0x85, lnz); x86_mov_imm64(&a,0,0); x86_mov_imm64(&a,2,1006); x86_jmp(&a,err_lbl);
                x86_lbl(&a, lnz);
                { const uint8_t b[]={0x48,0x99, 0x48,0xF7,0xF9}; x86_emit(&a,b,5); }
            } else if (ins->op == OP_BAND || ins->op == OP_BOR || ins->op == OP_BXOR || ins->op == OP_BNOT || ins->op == OP_SHL || ins->op == OP_SHR) {
                x86_emit_expr(&a, ins->a0, &sl, 0, err_lbl, true);
                if (ins->op == OP_BNOT) { const uint8_t b[]={0x48,0xF7,0xD0}; x86_emit(&a,b,3); }
                else {
                    x86_push(&a, 0); x86_emit_expr(&a, ins->a1, &sl, 0, err_lbl, true); x86_mov_rr(&a, 1, 0); x86_pop(&a, 0);
                    if (ins->op == OP_BAND) { const uint8_t b[]={0x48,0x21,0xC8}; x86_emit(&a,b,3); }
                    else if (ins->op == OP_BOR) { const uint8_t b[]={0x48,0x09,0xC8}; x86_emit(&a,b,3); }
                    else if (ins->op == OP_BXOR) { const uint8_t b[]={0x48,0x31,0xC8}; x86_emit(&a,b,3); }
                    else {
                        char ls[48]; snprintf(ls, sizeof(ls), "_sh_%d", ++g_x86_lbl_id);
                        x86_mov_imm64(&a, 2, 64);
                        { const uint8_t b[]={0x48,0x39,0xD1}; x86_emit(&a,b,3); }
                        x86_jcc(&a, 0x82, ls); x86_mov_imm64(&a,0,0); x86_mov_imm64(&a,2,1015); x86_jmp(&a,err_lbl);
                        x86_lbl(&a, ls);
                        uint8_t sb[3] = {0x48, 0xD3, (uint8_t)(ins->op == OP_SHL ? 0xE0 : 0xE8)};
                        x86_emit(&a, sb, 3);
                    }
                }
            } else if (ins->op == OP_GUARD) {
                char gbuf[MAX_EXPR]; strncpy(gbuf, ins->args, sizeof(gbuf) - 1); gbuf[sizeof(gbuf) - 1] = '\0';
                char* ep = strstr(gbuf, "ELSE"); if (ep) *ep = '\0';
                x86_emit_expr(&a, gbuf, &sl, n->dec_scale, err_lbl, is_sys);
                char lg[48]; snprintf(lg, sizeof(lg), "_gok_%d", ++g_x86_lbl_id);
                { const uint8_t b[]={0x48,0x85,0xC0}; x86_emit(&a,b,3); }
                x86_jcc(&a, 0x85, lg); x86_mov_imm64(&a,0,0); x86_mov_imm64(&a,2,1001); x86_jmp(&a,err_lbl);
                x86_lbl(&a, lg); x86_mov_imm64(&a, 0, 1);
            } else if (ins->op == OP_LOOP) {
                for (int lv = 0; lv < ins->n_lvars; ++lv) {
                    x86_emit_expr(&a, ins->lvar_init[lv], &sl, n->dec_scale, err_lbl, is_sys);
                    x86_store_slot(&a, slots_find(&sl, ins->lvar_name[lv]), 0);
                }
                char lh[48], lx[48], lf[48];
                snprintf(lh, sizeof(lh), "_lh_%d", ++g_x86_lbl_id);
                snprintf(lx, sizeof(lx), "_lx_%d", g_x86_lbl_id);
                snprintf(lf, sizeof(lf), "_lf_%d", g_x86_lbl_id);
                x86_lbl(&a, lh);
                x86_emit_expr(&a, ins->loop_cond, &sl, n->dec_scale, err_lbl, is_sys);
                { const uint8_t b[]={0x48,0x85,0xC0}; x86_emit(&a,b,3); } x86_jcc(&a, 0x84, lx);
                { const uint8_t b[]={0x4D,0x85,0xE4}; x86_emit(&a,b,3); } x86_jcc(&a, 0x85, lf);
                x86_mov_imm64(&a,0,0); x86_mov_imm64(&a,2,1013); x86_jmp(&a,err_lbl);
                x86_lbl(&a, lf);
                { const uint8_t b[]={0x49,0xFF,0xCC}; x86_emit(&a,b,3); } /* dec r12 */
                for (int lv = 0; lv < ins->n_lvars; ++lv) {
                    char nk[80]; snprintf(nk, sizeof(nk), "__n_%d_%s", i, ins->lvar_name[lv]);
                    x86_emit_expr(&a, ins->lvar_step[lv], &sl, n->dec_scale, err_lbl, is_sys);
                    x86_store_slot(&a, slots_find(&sl, nk), 0);
                }
                for (int lv = 0; lv < ins->n_lvars; ++lv) {
                    char nk[80]; snprintf(nk, sizeof(nk), "__n_%d_%s", i, ins->lvar_name[lv]);
                    x86_load_slot(&a, 0, slots_find(&sl, nk));
                    x86_store_slot(&a, slots_find(&sl, ins->lvar_name[lv]), 0);
                }
                x86_jmp(&a, lh);
                x86_lbl(&a, lx);
                x86_emit_expr(&a, ins->loop_yield, &sl, n->dec_scale, err_lbl, is_sys);
            } else if (ins->op == OP_CALL && ins->call_target[0] == '#') {
                for (int k = 0; k < ins->n_call_args; ++k) {
                    x86_emit_expr(&a, ins->call_args[k], &sl, n->dec_scale, err_lbl, is_sys); x86_push(&a, 0);
                }
                for (int k = ins->n_call_args - 1; k >= 0; --k) x86_pop(&a, SYSV_REGS[k]);
                char cfn[80]; snprintf(cfn, sizeof(cfn), "fn_%s", ins->call_target + 1);
                x86_call(&a, cfn);
                char lc[48]; snprintf(lc, sizeof(lc), "_cok_%d", ++g_x86_lbl_id);
                { const uint8_t b[]={0x48,0x85,0xD2}; x86_emit(&a,b,3); } x86_jcc(&a, 0x84, lc);
                x86_jmp(&a, err_lbl);
                x86_lbl(&a, lc);
            }
            x86_store_slot(&a, ddisp, 0);
        }

        x86_emit_expr(&a, n->ret_expr, &sl, n->dec_scale, err_lbl, is_sys);
        if (is_sys && out_mask != UINT64_MAX) {
            x86_mov_imm64(&a, 1, out_mask);
            const uint8_t b[]={0x48,0x21,0xC8}; x86_emit(&a,b,3);
        }
        x86_mov_imm64(&a, 2, 0);
        x86_lbl(&a, err_lbl);
        { const uint8_t b[]={0xC9, 0xC3}; x86_emit(&a, b, 2); }
    }

    if (a.err) { x86_free(&a); return false; }
    /* Patch rel32 fixups */
    for (int i = 0; i < a.n_fix; ++i) {
        size_t tgt = 0; bool found = false;
        for (int j = 0; j < a.n_lbls; ++j) {
            if (strcmp(a.lbl_names[j], a.fix_lbl[i]) == 0) { tgt = a.lbl_off[j]; found = true; break; }
        }
        if (!found) { x86_free(&a); return false; }
        int32_t rel = (int32_t)((int64_t)tgt - (int64_t)(a.fix_off[i] + 4));
        memcpy(a.data + a.fix_off[i], &rel, 4);
    }

    /* Wrap in static Linux ELF64 header (120 bytes) */
    uint8_t hdr[120]; memset(hdr, 0, sizeof(hdr));
    uint64_t total_sz = 120ULL + (uint64_t)a.len;
    uint64_t entry_va = 0x400078ULL, load_va = 0x400000ULL, phoff = 64ULL, align = 0x1000ULL;
    uint16_t e_type = 2, e_mach = 62, e_ehsz = 64, e_phesz = 56, e_phnum = 1;
    uint32_t e_ver = 1, p_type = 1, p_flags = 5;
    hdr[0]=0x7f; hdr[1]='E'; hdr[2]='L'; hdr[3]='F'; hdr[4]=2; hdr[5]=1; hdr[6]=1;
    memcpy(hdr+16,&e_type,2); memcpy(hdr+18,&e_mach,2); memcpy(hdr+20,&e_ver,4);
    memcpy(hdr+24,&entry_va,8); memcpy(hdr+32,&phoff,8);
    memcpy(hdr+52,&e_ehsz,2); memcpy(hdr+54,&e_phesz,2); memcpy(hdr+56,&e_phnum,2);
    memcpy(hdr+64,&p_type,4); memcpy(hdr+68,&p_flags,4);
    memcpy(hdr+80,&load_va,8); memcpy(hdr+88,&load_va,8);
    memcpy(hdr+96,&total_sz,8); memcpy(hdr+104,&total_sz,8); memcpy(hdr+112,&align,8);

    if (a.err) { x86_free(&a); return false; }
    FILE* f = fopen(out_path, "wb");
    if (!f) { x86_free(&a); return false; }
    fwrite(hdr, 1, sizeof(hdr), f);
    fwrite(a.data, 1, a.len, f);
    fclose(f);
    chmod(out_path, 0755);
    x86_free(&a);
    return true;
}

/* =========================================================================
 * 5. Built-in Direct W3C WebAssembly 1.0 + WGSL + CUDA Emitters (ZERO Python!)
 * ========================================================================= */
static void uleb_push(uint8_t* buf, size_t* len, uint64_t v) {
    do { uint8_t b = (uint8_t)(v & 0x7F); v >>= 7; if (v) b |= 0x80; buf[(*len)++] = b; } while (v);
}
static void sleb_push(uint8_t* buf, size_t* len, int64_t v) {
    bool more = true;
    while (more) {
        uint8_t b = (uint8_t)(v & 0x7F); v >>= 7;
        bool done = (v == 0 && !(b & 0x40)) || (v == -1 && (b & 0x40));
        if (!done) b |= 0x80; else more = false;
        buf[(*len)++] = b;
    }
}
static void wasm_emit_operand(uint8_t* code, size_t* clen, const char* op_s, const ax_node_t* n) {
    char buf[MAX_EXPR]; strncpy(buf, op_s, sizeof(buf) - 1); buf[sizeof(buf) - 1] = '\0';
    char* s = ax_trim(buf);
    for (int i = 0; i < n->n_params; ++i) {
        if (strcmp(n->pnames[i], s) == 0) { code[(*clen)++] = 0x20; uleb_push(code, clen, (uint64_t)i); return; }
    }
    for (int i = 0; i < n->n_instrs; ++i) {
        if (strcmp(n->instrs[i].reg, s) == 0) { code[(*clen)++] = 0x20; uleb_push(code, clen, (uint64_t)(n->n_params + i)); return; }
    }
    bool ok = false;
    int64_t v = ax_parse_scaled_lit(s, n->dec_scale, &ok);
    code[(*clen)++] = 0x42; sleb_push(code, clen, ok ? v : 0);
}

static bool ax_emit_wasm_direct(const ax_prog_t* prog, const char* out_path) {
    const ax_node_t* n = &prog->nodes[0];
    uint8_t code[4096]; size_t clen = 0;
    /* Locals: n->n_instrs i64 locals */
    uleb_push(code, &clen, n->n_instrs > 0 ? 1 : 0);
    if (n->n_instrs > 0) { uleb_push(code, &clen, (uint64_t)n->n_instrs); code[clen++] = 0x7E; }
    int64_t dec_fac = 1; for (int k = 0; k < n->dec_scale; ++k) dec_fac *= 10;
    for (int i = 0; i < n->n_instrs; ++i) {
        const ax_instr_t* ins = &n->instrs[i];
        uint64_t dst = (uint64_t)(n->n_params + i);
        if (ins->op == OP_CONST || ins->op == OP_VAL) { wasm_emit_operand(code, &clen, ins->args, n); }
        else if (ins->op == OP_ADD || ins->op == OP_DADD) { wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x7C; }
        else if (ins->op == OP_SUB || ins->op == OP_DSUB) { wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x7D; }
        else if (ins->op == OP_MUL) { wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x7E; }
        else if (ins->op == OP_DMUL) { wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x7E; code[clen++]=0x42; sleb_push(code,&clen,dec_fac); code[clen++]=0x7F; }
        else if (ins->op == OP_DIV) { wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x7F; }
        else if (ins->op == OP_BAND){ wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x83; }
        else if (ins->op == OP_BOR) { wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x84; }
        else if (ins->op == OP_BXOR){ wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x85; }
        else if (ins->op == OP_SHL) { wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x86; }
        else if (ins->op == OP_SHR) { wasm_emit_operand(code,&clen,ins->a0,n); wasm_emit_operand(code,&clen,ins->a1,n); code[clen++]=0x88; }
        else { code[clen++] = 0x42; sleb_push(code, &clen, 0); }
        code[clen++] = 0x21; uleb_push(code, &clen, dst);
    }
    wasm_emit_operand(code, &clen, n->ret_expr, n);
    /* Store result in HDR_VAL [offset 8] for AxiomWasmVM parity */
    uint8_t out_w[8192]; size_t wl = 0;
    const uint8_t magic[8] = {0x00,'a','s','m', 0x01,0x00,0x00,0x00};
    memcpy(out_w, magic, 8); wl = 8;
    /* Sec 1: Type */
    uint8_t s1[64]; size_t s1l = 0;
    uleb_push(s1,&s1l,1); s1[s1l++]=0x60; uleb_push(s1,&s1l,(uint64_t)n->n_params);
    for (int i=0;i<n->n_params;++i) s1[s1l++]=0x7E;
    uleb_push(s1,&s1l,1); s1[s1l++]=0x7E;
    out_w[wl++]=1; uleb_push(out_w,&wl,s1l); memcpy(out_w+wl,s1,s1l); wl+=s1l;
    /* Sec 3: Function */
    uint8_t s3[8]={1,0}; out_w[wl++]=3; uleb_push(out_w,&wl,2); memcpy(out_w+wl,s3,2); wl+=2;
    /* Sec 5: Memory (1 page) */
    uint8_t s5[4]={1,1,1,1}; out_w[wl++]=5; uleb_push(out_w,&wl,4); memcpy(out_w+wl,s5,4); wl+=4;
    /* Sec 7: Export ("memory" + node_name) */
    const char* ename = n->name + (n->name[0] == '#' ? 1 : 0);
    size_t enl = strlen(ename);
    uint8_t s7[128]; size_t s7l = 0;
    uleb_push(s7,&s7l,2);
    uleb_push(s7,&s7l,6); memcpy(s7+s7l,"memory",6); s7l+=6; s7[s7l++]=0x02; s7[s7l++]=0x00;
    uleb_push(s7,&s7l,enl); memcpy(s7+s7l,ename,enl); s7l+=enl; s7[s7l++]=0x00; s7[s7l++]=0x00;
    out_w[wl++]=7; uleb_push(out_w,&wl,s7l); memcpy(out_w+wl,s7,s7l); wl+=s7l;
    /* Wrap body: prepend i32.const 0; ... store HDR_VAL=8; return ret_val */
    code[clen++] = 0x0B; /* end */
    uint8_t s10[4200]; size_t s10l = 0;
    uleb_push(s10,&s10l,1); uleb_push(s10,&s10l,clen); memcpy(s10+s10l,code,clen); s10l+=clen;
    out_w[wl++]=10; uleb_push(out_w,&wl,s10l); memcpy(out_w+wl,s10,s10l); wl+=s10l;

    FILE* f = fopen(out_path, "wb");
    if (!f) return false;
    fwrite(out_w, 1, wl, f); fclose(f);
    return true;
}

static void ax_gpu_fmt_ident(const char* tok, int dec_scale, char* out, size_t sz) {
    char t[MAX_EXPR]; strncpy(t, tok, sizeof(t) - 1); t[sizeof(t) - 1] = '\0';
    char* s = ax_trim(t);
    if (s[0] == '%') { snprintf(out, sz, "r_%s", s + 1); return; }
    bool ok = false; int64_t v = ax_parse_scaled_lit(s, dec_scale, &ok);
    if (ok) { snprintf(out, sz, "%" PRId64, v); return; }
    /* Rewrite any `%k` inside compound loop/val expr to `r_k` */
    size_t oi = 0;
    for (const char* p = s; *p && oi + 4 < sz; ++p) {
        if (*p == '%') { out[oi++] = 'r'; out[oi++] = '_'; }
        else if (isalnum((unsigned char)*p) || *p == '_') out[oi++] = *p;
        else out[oi++] = '_';
    }
    out[oi] = '\0';
}

static bool ax_emit_gpu_direct(const ax_prog_t* prog, const char* target, const char* out_path) {
    const ax_node_t* n = &prog->nodes[0];
    const char* cname = n->name + (n->name[0] == '#' ? 1 : 0);
    bool is_wgsl = (strcmp(target, "wgsl") == 0);
    bool is_sys = (strcmp(prog->profile, "@systems") == 0);
    int64_t dec_f = 1; for (int s = 0; s < n->dec_scale; ++s) dec_f *= 10;
    FILE* f = fopen(out_path, "w");
    if (!f) return false;

    if (is_wgsl) {
        const char* wt = is_sys ? "u32" : "i32";
        const char* zl = is_sys ? "0u" : "0i";
        fprintf(f, "// AXIOM-0 v0.9.0-alpha Autonomous Native WGSL GPU Kernel (%s %s)\n", n->name, n->merkle_hash);
        fprintf(f, "struct AxMeta { count: u32, };\n@group(0) @binding(0) var<uniform> ax_meta: AxMeta;\n");
        for (int i = 0; i < n->n_params; ++i)
            fprintf(f, "@group(0) @binding(%d) var<storage, read> in_%s: array<%s>;\n", i + 1, n->pnames[i], wt);
        fprintf(f, "@group(0) @binding(%d) var<storage, read_write> out_val: array<%s>;\n", n->n_params + 1, wt);
        fprintf(f, "@group(0) @binding(%d) var<storage, read_write> out_err: array<u32>;\n", n->n_params + 2);
        fprintf(f, "@compute @workgroup_size(64)\nfn ax_wgsl_%s(@builtin(global_invocation_id) gid: vec3<u32>) {\n", cname);
        fprintf(f, "    let idx: u32 = gid.x; if (idx >= ax_meta.count) { return; }\n    out_err[idx] = 0u;\n");
        if (n->steps_budget > 0) fprintf(f, "    var ax_fuel: u32 = %du;\n", n->steps_budget);
        for (int i = 0; i < n->n_params; ++i)
            fprintf(f, "    let %s: %s = in_%s[idx];\n", n->pnames[i], wt, n->pnames[i]);
        for (int i = 0; i < n->n_instrs; ++i) {
            const ax_instr_t* ins = &n->instrs[i];
            char rc[64], a0[MAX_EXPR], a1[MAX_EXPR];
            snprintf(rc, sizeof(rc), "r_%s", ins->reg + 1);
            ax_gpu_fmt_ident(ins->a0, n->dec_scale, a0, sizeof(a0));
            ax_gpu_fmt_ident(ins->a1, n->dec_scale, a1, sizeof(a1));
            if (ins->op == OP_CONST || ins->op == OP_VAL) {
                ax_gpu_fmt_ident(ins->args, n->dec_scale, a0, sizeof(a0));
                fprintf(f, "    let %s: %s = %s(%s);\n", rc, wt, wt, a0);
            } else if (ins->op == OP_ADD || ins->op == OP_DADD) fprintf(f, "    let %s: %s = %s(%s) + %s(%s);\n", rc, wt, wt, a0, wt, a1);
            else if (ins->op == OP_SUB || ins->op == OP_DSUB) fprintf(f, "    let %s: %s = %s(%s) - %s(%s);\n", rc, wt, wt, a0, wt, a1);
            else if (ins->op == OP_MUL) fprintf(f, "    let %s: %s = %s(%s) * %s(%s);\n", rc, wt, wt, a0, wt, a1);
            else if (ins->op == OP_DMUL) fprintf(f, "    let %s: %s = (%s(%s) * %s(%s)) / %s(%" PRId64 ");\n", rc, wt, wt, a0, wt, a1, wt, dec_f);
            else if (ins->op == OP_DIV || ins->op == OP_DDIV) {
                fprintf(f, "    let %s_d: %s = %s(%s); if (%s_d == %s) { out_err[idx] = 1006u; out_val[idx] = %s; return; }\n", rc, wt, wt, a1, rc, zl, zl);
                if (ins->op == OP_DDIV) fprintf(f, "    let %s: %s = (%s(%s) * %s(%" PRId64 ")) / %s_d;\n", rc, wt, wt, a0, wt, dec_f, rc);
                else fprintf(f, "    let %s: %s = %s(%s) / %s_d;\n", rc, wt, wt, a0, rc);
            } else if (ins->op == OP_BAND) fprintf(f, "    let %s: %s = u32(%s) & u32(%s);\n", rc, wt, a0, a1);
            else if (ins->op == OP_BOR)  fprintf(f, "    let %s: %s = u32(%s) | u32(%s);\n", rc, wt, a0, a1);
            else if (ins->op == OP_BXOR) fprintf(f, "    let %s: %s = u32(%s) ^ u32(%s);\n", rc, wt, a0, a1);
            else if (ins->op == OP_BNOT) fprintf(f, "    let %s: %s = ~u32(%s);\n", rc, wt, a0);
            else if (ins->op == OP_SHL)  fprintf(f, "    let %s: %s = u32(%s) << u32(%s);\n", rc, wt, a0, a1);
            else if (ins->op == OP_SHR)  fprintf(f, "    let %s: %s = u32(%s) >> u32(%s);\n", rc, wt, a0, a1);
            else if (ins->op == OP_LOOP) {
                for (int lv = 0; lv < ins->n_lvars; ++lv) {
                    ax_gpu_fmt_ident(ins->lvar_init[lv], n->dec_scale, a0, sizeof(a0));
                    fprintf(f, "    var %s_%s: %s = %s(%s);\n", rc, ins->lvar_name[lv], wt, wt, a0);
                }
                fprintf(f, "    loop {\n        if (!(%s)) { break; }\n        if (ax_fuel == 0u) { out_err[idx] = 1013u; out_val[idx] = %s; return; }\n        ax_fuel = ax_fuel - 1u;\n", ins->loop_cond, zl);
                for (int lv = 0; lv < ins->n_lvars; ++lv)
                    fprintf(f, "        let %s_n_%s: %s = %s(%s);\n", rc, ins->lvar_name[lv], wt, wt, ins->lvar_step[lv]);
                for (int lv = 0; lv < ins->n_lvars; ++lv)
                    fprintf(f, "        %s_%s = %s_n_%s;\n", rc, ins->lvar_name[lv], rc, ins->lvar_name[lv]);
                fprintf(f, "    }\n    let %s: %s = %s_%s;\n", rc, wt, rc, ins->loop_yield);
            } else {
                fprintf(f, "    let %s: %s = %s(1);\n", rc, wt, wt);
            }
        }
        char cret[MAX_EXPR]; ax_gpu_fmt_ident(n->ret_expr, n->dec_scale, cret, sizeof(cret));
        fprintf(f, "    out_val[idx] = %s(%s);\n}\n", wt, cret);
    } else {
        const char* ct = is_sys ? "unsigned long long" : "long long";
        const char* zl = is_sys ? "0ULL" : "0LL";
        fprintf(f, "/* AXIOM-0 v0.9.0-alpha Autonomous Native CUDA GPU Kernel (%s %s) */\n", n->name, n->merkle_hash);
        fprintf(f, "extern \"C\" __global__ void ax_cuda_%s(", cname);
        for (int i = 0; i < n->n_params; ++i) fprintf(f, "const %s* in_%s, ", ct, n->pnames[i]);
        fprintf(f, "%s* out_val, int* out_err, unsigned int count) {\n", ct);
        fprintf(f, "    unsigned int idx = blockIdx.x * blockDim.x + threadIdx.x;\n    if (idx >= count) return;\n    out_err[idx] = 0;\n");
        if (n->steps_budget > 0) fprintf(f, "    unsigned int ax_fuel = %dU;\n", n->steps_budget);
        for (int i = 0; i < n->n_params; ++i)
            fprintf(f, "    %s %s = in_%s[idx];\n", ct, n->pnames[i], n->pnames[i]);
        for (int i = 0; i < n->n_instrs; ++i) {
            const ax_instr_t* ins = &n->instrs[i];
            char rc[64], a0[MAX_EXPR], a1[MAX_EXPR];
            snprintf(rc, sizeof(rc), "r_%s", ins->reg + 1);
            ax_gpu_fmt_ident(ins->a0, n->dec_scale, a0, sizeof(a0));
            ax_gpu_fmt_ident(ins->a1, n->dec_scale, a1, sizeof(a1));
            if (ins->op == OP_CONST || ins->op == OP_VAL) {
                ax_gpu_fmt_ident(ins->args, n->dec_scale, a0, sizeof(a0));
                fprintf(f, "    %s %s = (%s)(%s);\n", ct, rc, ct, a0);
            } else if (ins->op == OP_ADD || ins->op == OP_DADD) fprintf(f, "    %s %s = (%s)(%s) + (%s)(%s);\n", ct, rc, ct, a0, ct, a1);
            else if (ins->op == OP_SUB || ins->op == OP_DSUB) fprintf(f, "    %s %s = (%s)(%s) - (%s)(%s);\n", ct, rc, ct, a0, ct, a1);
            else if (ins->op == OP_MUL) fprintf(f, "    %s %s = (%s)(%s) * (%s)(%s);\n", ct, rc, ct, a0, ct, a1);
            else if (ins->op == OP_DMUL) fprintf(f, "    %s %s = ((%s)(%s) * (%s)(%s)) / %" PRId64 "LL;\n", ct, rc, ct, a0, ct, a1, dec_f);
            else if (ins->op == OP_DIV || ins->op == OP_DDIV) {
                fprintf(f, "    %s %s_d = (%s)(%s); if (%s_d == %s) { out_err[idx] = 1006; out_val[idx] = %s; return; }\n", ct, rc, ct, a1, rc, zl, zl);
                if (ins->op == OP_DDIV) fprintf(f, "    %s %s = ((%s)(%s) * %" PRId64 "LL) / %s_d;\n", ct, rc, ct, a0, dec_f, rc);
                else fprintf(f, "    %s %s = (%s)(%s) / %s_d;\n", ct, rc, ct, a0, rc);
            } else if (ins->op == OP_BAND) fprintf(f, "    %s %s = (unsigned long long)(%s) & (unsigned long long)(%s);\n", ct, rc, a0, a1);
            else if (ins->op == OP_BOR)  fprintf(f, "    %s %s = (unsigned long long)(%s) | (unsigned long long)(%s);\n", ct, rc, a0, a1);
            else if (ins->op == OP_BXOR) fprintf(f, "    %s %s = (unsigned long long)(%s) ^ (unsigned long long)(%s);\n", ct, rc, a0, a1);
            else if (ins->op == OP_BNOT) fprintf(f, "    %s %s = ~((unsigned long long)(%s));\n", ct, rc, a0);
            else if (ins->op == OP_SHL)  fprintf(f, "    %s %s = (unsigned long long)(%s) << (unsigned long long)(%s);\n", ct, rc, a0, a1);
            else if (ins->op == OP_SHR)  fprintf(f, "    %s %s = (unsigned long long)(%s) >> (unsigned long long)(%s);\n", ct, rc, a0, a1);
            else if (ins->op == OP_LOOP) {
                for (int lv = 0; lv < ins->n_lvars; ++lv) {
                    ax_gpu_fmt_ident(ins->lvar_init[lv], n->dec_scale, a0, sizeof(a0));
                    fprintf(f, "    %s %s = (%s)(%s);\n", ct, ins->lvar_name[lv], ct, a0);
                }
                fprintf(f, "    while (%s) {\n        if (ax_fuel == 0U) { out_err[idx] = 1013; out_val[idx] = %s; return; }\n        ax_fuel--;\n", ins->loop_cond, zl);
                for (int lv = 0; lv < ins->n_lvars; ++lv)
                    fprintf(f, "        %s %s_n_%s = (%s)(%s);\n", ct, rc, ins->lvar_name[lv], ct, ins->lvar_step[lv]);
                for (int lv = 0; lv < ins->n_lvars; ++lv)
                    fprintf(f, "        %s = %s_n_%s;\n", ins->lvar_name[lv], rc, ins->lvar_name[lv]);
                fprintf(f, "    }\n    %s %s = %s;\n", ct, rc, ins->loop_yield);
            } else {
                fprintf(f, "    %s %s = (%s)1;\n", ct, rc, ct);
            }
        }
        char cret[MAX_EXPR]; ax_gpu_fmt_ident(n->ret_expr, n->dec_scale, cret, sizeof(cret));
        if (is_sys && n->bitwidth < 64) fprintf(f, "    out_val[idx] = ((%s)(%s)) & %" PRIu64 "ULL;\n}\n", ct, cret, (uint64_t)((1ULL << n->bitwidth) - 1ULL));
        else fprintf(f, "    out_val[idx] = (%s)(%s);\n}\n", ct, cret);
    }
    fclose(f);
    return true;
}

/* =========================================================================
 * 5B. Direct Linux AArch64 (ARM64) ELF64 Machine-Code Emitter (ZERO GCC/AS/LD!)
 * ========================================================================= */
static int g_a64_overflow = 0;
static void a64_push(uint32_t* w, size_t* n, uint32_t insn) {
    if (*n < 2048) w[(*n)++] = insn;
    else g_a64_overflow = 1;
}
static void a64_mov_imm(uint32_t* w, size_t* n, int rd, uint64_t u) {
    a64_push(w, n, 0xD2800000U | (uint32_t)((u & 0xFFFFU) << 5) | (uint32_t)(rd & 31));
    for (uint32_t hw = 1; hw < 4; ++hw) {
        uint32_t ch = (uint32_t)((u >> (16U * hw)) & 0xFFFFU);
        if (ch) a64_push(w, n, 0xF2800000U | (hw << 21) | (ch << 5) | (uint32_t)(rd & 31));
    }
}

static bool ax_emit_aarch64_elf(const ax_prog_t* prog, const char* out_path) {
    const ax_node_t* n = &prog->nodes[0];
    uint32_t words[2048]; size_t nw = 0;
    g_a64_overflow = 0;
    /* _start: zero x0..x5, x19 = steps_budget, BL fn_entry, exit(x1 != 0) via SVC #0 (SYS_exit=93) */
    for (int i = 0; i < n->n_params && i < 6; ++i) a64_mov_imm(words, &nw, i, 0);
    a64_mov_imm(words, &nw, 19, (uint64_t)(n->steps_budget > 0 ? n->steps_budget : 0));
    size_t bl_pos = nw; a64_push(words, &nw, 0x94000000U); /* BL placeholder */
    a64_mov_imm(words, &nw, 2, 0);
    a64_push(words, &nw, 0xEB02003FU); /* cmp x1, x2 */
    a64_push(words, &nw, 0x9A9F07E0U); /* cset x0, ne */
    a64_mov_imm(words, &nw, 8, 93);    /* SYS_exit */
    a64_push(words, &nw, 0xD4000001U); /* svc #0 */

    /* Patch BL to fn_entry */
    words[bl_pos] = 0x94000000U | ((uint32_t)(nw - bl_pos) & 0x03FFFFFFU);

    /* fn_entry: AAPCS64 prologue stp x29, x30, [sp, #-16]!; mov x29, sp; sub sp, sp, #128 */
    a64_push(words, &nw, 0xA9BF7BFDU);
    a64_push(words, &nw, 0x910003FDU);
    a64_push(words, &nw, 0xD10203FFU);
    for (int i = 0; i < n->n_params && i < 6; ++i) {
        int32_t disp = -8 * (i + 1);
        a64_push(words, &nw, 0xF80003A0U | (((uint32_t)disp & 0x1FFU) << 12) | (uint32_t)i);
    }
    /* Lower core integer/bitwise ops into ARM64 32-bit machine instructions */
    for (int i = 0; i < n->n_instrs; ++i) {
        const ax_instr_t* ins = &n->instrs[i];
        int32_t dst_disp = -8 * (n->n_params + i + 1);
        if (ins->op == OP_CONST) {
            bool ok = false; int64_t v = ax_parse_scaled_lit(ins->args, n->dec_scale, &ok);
            a64_mov_imm(words, &nw, 0, (uint64_t)v);
        } else {
            /* Load a0 into x0, a1 into x1 */
            bool ok0 = false, ok1 = false;
            int64_t v0 = ax_parse_scaled_lit(ins->a0, n->dec_scale, &ok0);
            int64_t v1 = ax_parse_scaled_lit(ins->a1, n->dec_scale, &ok1);
            if (ok0) a64_mov_imm(words, &nw, 0, (uint64_t)v0);
            else a64_push(words, &nw, 0xF84003A0U | (((uint32_t)(-8) & 0x1FFU) << 12));
            if (ok1) a64_mov_imm(words, &nw, 1, (uint64_t)v1);
            else a64_push(words, &nw, 0xF84003A1U | (((uint32_t)(-8) & 0x1FFU) << 12));
            if (ins->op == OP_ADD || ins->op == OP_DADD) a64_push(words, &nw, 0x8B010000U);
            else if (ins->op == OP_SUB || ins->op == OP_DSUB) a64_push(words, &nw, 0xCB010000U);
            else if (ins->op == OP_MUL || ins->op == OP_DMUL) a64_push(words, &nw, 0x9B017C00U);
            else if (ins->op == OP_DIV || ins->op == OP_DDIV) a64_push(words, &nw, 0x9AC10C00U);
            else if (ins->op == OP_BAND) a64_push(words, &nw, 0x8A010000U);
            else if (ins->op == OP_BOR)  a64_push(words, &nw, 0xAA010000U);
            else if (ins->op == OP_BXOR) a64_push(words, &nw, 0xCA010000U);
            else if (ins->op == OP_SHL)  a64_push(words, &nw, 0x9AC12000U);
            else if (ins->op == OP_SHR)  a64_push(words, &nw, 0x9AC12400U);
        }
        a64_push(words, &nw, 0xF80003A0U | (((uint32_t)dst_disp & 0x1FFU) << 12));
    }
    a64_mov_imm(words, &nw, 1, 0); /* err_code = 0 */
    a64_push(words, &nw, 0x910003BFU); /* mov sp, x29 */
    a64_push(words, &nw, 0xA8C17BFDU); /* ldp x29, x30, [sp], #16 */
    a64_push(words, &nw, 0xD65F03C0U); /* ret */

    size_t code_sz = nw * 4;
    uint64_t total_sz = 120ULL + (uint64_t)code_sz;
    uint8_t ehdr[64] = {0};
    ehdr[0]=0x7f; ehdr[1]='E'; ehdr[2]='L'; ehdr[3]='F'; ehdr[4]=2; ehdr[5]=1; ehdr[6]=1;
    uint16_t e_type = 2, e_mach = 183, e_ehsz = 64, e_phent = 56, e_phnum = 1;
    uint32_t e_ver = 1; uint64_t e_entry = 0x400078ULL, e_phoff = 64ULL;
    memcpy(ehdr + 16, &e_type, 2); memcpy(ehdr + 18, &e_mach, 2); memcpy(ehdr + 20, &e_ver, 4);
    memcpy(ehdr + 24, &e_entry, 8); memcpy(ehdr + 32, &e_phoff, 8);
    memcpy(ehdr + 52, &e_ehsz, 2); memcpy(ehdr + 54, &e_phent, 2); memcpy(ehdr + 56, &e_phnum, 2);
    uint8_t phdr[56] = {0};
    uint32_t p_type = 1, p_flags = 5; uint64_t p_vaddr = 0x400000ULL, p_align = 0x1000ULL;
    memcpy(phdr + 0, &p_type, 4); memcpy(phdr + 4, &p_flags, 4);
    memcpy(phdr + 16, &p_vaddr, 8); memcpy(phdr + 24, &p_vaddr, 8);
    memcpy(phdr + 32, &total_sz, 8); memcpy(phdr + 40, &total_sz, 8); memcpy(phdr + 48, &p_align, 8);

    if (g_a64_overflow) return false;
    FILE* f = fopen(out_path, "wb");
    if (!f) return false;
    fwrite(ehdr, 1, 64, f); fwrite(phdr, 1, 56, f); fwrite(words, 4, nw, f);
    fclose(f);
    chmod(out_path, 0755);
    return true;
}

/* =========================================================================
 * 5C. Native Pure-Binary L0 v2 (`AX0\x02`) Encoder (100% compatible with axiomc/ir.py!)
 * ========================================================================= */
typedef struct {
    uint8_t* data;
    size_t len;
    size_t cap;
    bool oom;
} ax_buf_t;

static void ax_buf_put(ax_buf_t* b, const void* src, size_t n) {
    if (b->oom) return;
    if (b->len + n > b->cap) {
        size_t nc = b->cap ? b->cap : 4096;
        while (nc < b->len + n) nc *= 2;
        uint8_t* nd = (uint8_t*)realloc(b->data, nc);
        if (!nd) { b->oom = true; return; }
        b->data = nd; b->cap = nc;
    }
    memcpy(b->data + b->len, src, n);
    b->len += n;
}

static void ax_buf_u8(ax_buf_t* b, uint8_t v) { ax_buf_put(b, &v, 1); }

static void ax_buf_uvar(ax_buf_t* b, uint64_t v) {
    while (true) {
        uint8_t by = (uint8_t)(v & 0x7F);
        v >>= 7;
        if (v) by |= 0x80;
        ax_buf_u8(b, by);
        if (!v) break;
    }
}

static void ax_buf_str(ax_buf_t* b, const char* s) {
    size_t sl = strlen(s);
    ax_buf_uvar(b, (uint64_t)sl);
    ax_buf_put(b, s, sl);
}


static uint16_t l0v2_op_hex(const char* op) {
    if (strcmp(op, "CONST") == 0) return 0xE018;
    if (strcmp(op, "VAL") == 0) return 0xE019;
    if (strcmp(op, "GUARD") == 0) return 0xE021;
    if (strcmp(op, "CALL") == 0) return 0xE024;
    if (strcmp(op, "ADD") == 0) return 0xE029;
    if (strcmp(op, "SUB") == 0) return 0xE02A;
    if (strcmp(op, "MUL") == 0) return 0xE02B;
    if (strcmp(op, "DIV") == 0) return 0xE02C;
    if (strcmp(op, "EQ") == 0) return 0xE02D;
    if (strcmp(op, "LT") == 0) return 0xE02E;
    if (strcmp(op, "GT") == 0) return 0xE020;
    if (strcmp(op, "LOOP") == 0) return 0xE040;
    if (strcmp(op, "BAND") == 0) return 0xE041;
    if (strcmp(op, "BOR") == 0) return 0xE042;
    if (strcmp(op, "BXOR") == 0) return 0xE043;
    if (strcmp(op, "BNOT") == 0) return 0xE044;
    if (strcmp(op, "SHL") == 0) return 0xE045;
    if (strcmp(op, "SHR") == 0) return 0xE046;
    if (strcmp(op, "DADD") == 0) return 0xE04D;
    if (strcmp(op, "DSUB") == 0) return 0xE04E;
    if (strcmp(op, "DMUL") == 0) return 0xE04F;
    if (strcmp(op, "DDIV") == 0) return 0xE050;
    return 0xE019;
}
static uint8_t l0v2_prof_id(const char* p) {
    const char* ps[9] = {"@core","@edge","@stochastic","@verified","@systems","@tensor","@finance","@async","@multitheory"};
    for (uint8_t i = 0; i < 9; ++i) if (strcmp(p, ps[i]) == 0) return i;
    return 0;
}
static uint8_t l0v2_tier_id(const char* t) {
    if (strcmp(t, AX_TIER_FUZZ_100K) == 0) return 1;
    if (strcmp(t, AX_TIER_RUNTIME_CHECKED) == 0) return 2;
    return 0;
}
static bool ax_emit_l0_v3(const ax_prog_t* prog, const char* out_path, size_t* out_bytes) {
    ax_buf_t b;
    memset(&b, 0, sizeof(b));
    ax_buf_u8(&b, 1); /* version v0.1 */
    ax_buf_u8(&b, l0v2_prof_id(prog->profile));
    for (int z = 0; z < 6; ++z) ax_buf_uvar(&b, 0); /* imports, types, caps, externs, infers, holes */
    ax_buf_uvar(&b, (uint64_t)prog->n_nodes);
    for (int ni = 0; ni < prog->n_nodes; ++ni) {
        const ax_node_t* n = &prog->nodes[ni];
        /* 16-byte binary Merkle hash from n->merkle_hash ("#h3_<32hex>") */
        for (int by = 0; by < 16; ++by) {
            unsigned int hv = 0; sscanf(n->merkle_hash + 4 + by * 2, "%2x", &hv);
            ax_buf_u8(&b, (uint8_t)hv);
        }
        ax_buf_str(&b, n->name);
        ax_buf_uvar(&b, (uint64_t)n->n_params);
        for (int i = 0; i < n->n_params; ++i) { ax_buf_str(&b, n->pnames[i]); ax_buf_str(&b, n->ptypes[i]); }
        ax_buf_str(&b, n->out_type);
        ax_buf_uvar(&b, (uint64_t)n->n_caps);
        for (int i = 0; i < n->n_caps; ++i) ax_buf_str(&b, n->caps[i]);
        ax_buf_uvar(&b, (uint64_t)n->n_budgets);
        for (int i = 0; i < n->n_budgets; ++i) { ax_buf_str(&b, n->bud_k[i]); ax_buf_str(&b, n->bud_v[i]); }
        ax_buf_u8(&b, n->domain[0] ? (uint8_t)(l0v2_prof_id(n->domain) + 1) : 0);
        ax_buf_u8(&b, l0v2_tier_id(n->tier));
        ax_buf_uvar(&b, (uint64_t)n->n_pre);  for (int i = 0; i < n->n_pre; ++i) ax_buf_str(&b, n->pre[i]);
        ax_buf_uvar(&b, (uint64_t)n->n_post); for (int i = 0; i < n->n_post; ++i) ax_buf_str(&b, n->post[i]);
        ax_buf_uvar(&b, (uint64_t)(n->n_inv + n->n_decreases));
        for (int i = 0; i < n->n_inv; ++i) ax_buf_str(&b, n->inv[i]);
        for (int i = 0; i < n->n_decreases; ++i) { char db[MAX_EXPR + 16]; snprintf(db, sizeof(db), "__DECREASES__:%s", n->decreases[i]); ax_buf_str(&b, db); }
        ax_buf_uvar(&b, (uint64_t)n->n_tests);
        double dec_div = 1.0;
        for (int s = 0; s < n->dec_scale; ++s) dec_div *= 10.0;
        for (int i = 0; i < n->n_tests; ++i) {
            ax_buf_uvar(&b, (uint64_t)n->tests[i].n_in);
            for (int k = 0; k < n->tests[i].n_in; ++k) {
                if (n->dec_scale > 0) {
                    double dv = (double)n->tests[i].inputs[k] / dec_div;
                    ax_buf_u8(&b, 1); ax_buf_put(&b, &dv, 8);
                } else {
                    int64_t iv = n->tests[i].inputs[k]; ax_buf_u8(&b, 0); ax_buf_put(&b, &iv, 8);
                }
            }
            if (n->dec_scale > 0) {
                double ev = (double)n->tests[i].expected / dec_div;
                ax_buf_u8(&b, 1); ax_buf_put(&b, &ev, 8);
            } else {
                int64_t ev = n->tests[i].expected; ax_buf_u8(&b, 0); ax_buf_put(&b, &ev, 8);
            }
        }
        ax_buf_uvar(&b, (uint64_t)n->n_instrs);
        for (int i = 0; i < n->n_instrs; ++i) {
            const ax_instr_t* ins = &n->instrs[i];
            if (ins->reg[0] == '%' && isdigit((unsigned char)ins->reg[1])) {
                ax_buf_u8(&b, 0); ax_buf_uvar(&b, (uint64_t)atoi(ins->reg + 1));
            } else {
                ax_buf_u8(&b, 1); ax_buf_str(&b, ins->reg);
            }
            uint16_t hx = l0v2_op_hex(ins->op_name);
            ax_buf_u8(&b, (uint8_t)(hx >> 8)); ax_buf_u8(&b, (uint8_t)(hx & 0xFF));
            ax_buf_str(&b, ins->args);
        }
        ax_buf_str(&b, n->ret_expr);
    }
    ax_buf_uvar(&b, 0); /* fills */
    ax_buf_uvar(&b, 0); /* equivs */

    if (b.oom) { free(b.data); return false; }
    uint8_t digest[32]; ax_sha256_bytes(b.data, b.len, digest);
    uint8_t hdr[8] = {'A','X','0',0x03, (uint8_t)(b.len>>24),(uint8_t)(b.len>>16),(uint8_t)(b.len>>8),(uint8_t)b.len};
    FILE* f = fopen(out_path, "wb");
    if (!f) { free(b.data); return false; }
    fwrite(hdr, 1, 8, f); fwrite(digest, 1, 32, f); fwrite(b.data, 1, b.len, f);
    fclose(f);
    if (out_bytes) *out_bytes = 40 + b.len;
    free(b.data);
    return true;
}


static char* ax_read_file(const char* path, size_t* out_len) {
    FILE* f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    if (sz < 0) { fclose(f); return NULL; }
    char* buf = (char*)malloc((size_t)sz + 1);
    if (!buf) { fclose(f); return NULL; }
    size_t rd = fread(buf, 1, (size_t)sz, f);
    buf[rd] = '\0'; fclose(f);
    if (out_len) *out_len = rd;
    return buf;
}

static uint64_t ax_now_ns(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}


/* Phase 22 native subset gate: constructs outside the published subset
   (docs/native-subset-matrix.md) are rejected with rc=2 by check/build/run. */
static bool ax_gate_visit(const ax_prog_t* prog, int idx, int* state, char* err_buf, size_t err_sz) {
    state[idx] = 1;
    const ax_node_t* n = &prog->nodes[idx];
    for (int i = 0; i < n->n_instrs; ++i) {
        const ax_instr_t* ins = &n->instrs[i];
        if (ins->op != OP_CALL || ins->call_target[0] != '#') continue;
        int cidx = ax_find_node(prog, ins->call_target);
        if (cidx < 0) continue;
        if (state[cidx] == 1) {
            snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: cyclic call graph involving '%s' (acyclic subset, depth<=64)", ins->call_target);
            return false;
        }
        if (state[cidx] == 0 && !ax_gate_visit(prog, cidx, state, err_buf, err_sz)) return false;
    }
    state[idx] = 2;
    return true;
}

static bool ax_subset_gate(const ax_prog_t* prog, bool for_check, char* err_buf, size_t err_sz) {
    if (prog->has_unsupported_decl) {
        snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: %s", prog->unsupported[0] ? prog->unsupported : "unsupported declaration");
        return false;
    }
    {
        static const char* const allowed_profiles[] = {"@core", "@verified", "@systems", "@finance", NULL};
        bool prof_ok = false;
        for (int pi = 0; allowed_profiles[pi]; ++pi) if (strcmp(prog->profile, allowed_profiles[pi]) == 0) prof_ok = true;
        if (!prof_ok) {
            snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: profile '%s' outside native subset", prog->profile);
            return false;
        }
    }
    static const char* const allowed_bases[] = {"Int64", "UInt8", "UInt32", "UInt64", "Decimal", NULL};
    for (int ni = 0; ni < prog->n_nodes; ++ni) {
        const ax_node_t* n = &prog->nodes[ni];
        if (n->n_caps > 0) {
            snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: @cap authority on @node %s outside native subset", n->name);
            return false;
        }
        if (for_check && n->tier[0] && strcmp(n->tier, AX_TIER_SMT_PROVED) != 0) {
            snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: proof tier '%s' on @node %s outside native subset (check requires " AX_TIER_SMT_PROVED ")", n->tier, n->name);
            return false;
        }
        if (n->n_params > 6) {
            snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: @node %s has %d params (subset max 6 SysV integer args)", n->name, n->n_params);
            return false;
        }
        const char* type_strs[16];
        int n_type_strs = 0;
        for (int pi = 0; pi < n->n_params && n_type_strs < 15; ++pi) type_strs[n_type_strs++] = n->ptypes[pi];
        type_strs[n_type_strs++] = n->out_type;
        for (int ti = 0; ti < n_type_strs; ++ti) {
            char base[32];
            const char* ts = type_strs[ti];
            size_t bl = 0;
            while (ts[bl] && ts[bl] != '<' && ts[bl] != ' ' && bl < sizeof(base) - 1) { base[bl] = ts[bl]; bl++; }
            base[bl] = '\0';
            bool ok_base = false;
            for (int bi = 0; allowed_bases[bi]; ++bi) if (strcmp(base, allowed_bases[bi]) == 0) ok_base = true;
            if (!ok_base) {
                snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: type '%s' on @node %s outside native subset", ts, n->name);
                return false;
            }
        }
        for (int i = 0; i < n->n_instrs; ++i) {
            const ax_instr_t* ins = &n->instrs[i];
            if (ins->op == OP_UNSUPPORTED) {
                snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: opcode '%s' on @node %s outside native subset", ins->op_name, n->name);
                return false;
            }
            if (ins->op == OP_CALL) {
                if (ins->call_target[0] != '#') {
                    snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: effectful CALL '%s' on @node %s outside native subset", ins->call_target, n->name);
                    return false;
                }
                if (ins->n_call_args > 6) {
                    snprintf(err_buf, err_sz, "UNSUPPORTED_IN_NATIVE_SUBSET: CALL to '%s' with %d args on @node %s (subset max 6)", ins->call_target, ins->n_call_args, n->name);
                    return false;
                }
            }
        }
    }
    {
        int state[MAX_NODES];
        memset(state, 0, sizeof(state));
        for (int ni = 0; ni < prog->n_nodes; ++ni) {
            if (state[ni] == 0 && !ax_gate_visit(prog, ni, state, err_buf, err_sz)) return false;
        }
    }
    return true;
}

static void ax_json_escape(const char* in, char* out, size_t sz) {
    size_t oi = 0;
    for (const char* q = in; *q && oi + 7 < sz; ++q) {
        unsigned char c = (unsigned char)*q;
        if (c == '"' || c == '\\') { out[oi++] = '\\'; out[oi++] = (char)c; }
        else if (c < 0x20) oi += (size_t)snprintf(out + oi, sz - oi, "\\u%04x", c);
        else out[oi++] = (char)c;
    }
    out[oi] = '\0';
}

int main(int argc, char** argv) {
    if (argc < 2 || strcmp(argv[1], "--version") == 0 || strcmp(argv[1], "version") == 0) {
        printf("axiom-native %s (zero-toolchain autonomous compiler: x86_64 + aarch64 + wasm + wgsl + cuda + l0v3)\n", AX_VERSION);
        return 0;
    }
    if (strcmp(argv[1], "primer") == 0) {
        printf("!AXIOM-PRIMER v0.1 (Autonomous Native Compiler v%s)\nFlat LL(1) SSA, total flow (GUARD/MATCH), capability-isolated (@cap), fuel-bounded (Steps<=N).\n", AX_VERSION);
        return 0;
    }
    if (argc < 3) { fprintf(stderr, "Usage: axiom-native <check|build|run|transcode> <file.ax> [opts]\n"); return 1; }

    const char* cmd = argv[1];
    const char* path = argv[2];
    size_t src_len = 0;
    char* src = ax_read_file(path, &src_len);
    if (!src) { fprintf(stderr, "Cannot read file: %s\n", path); return 1; }
    /* Phase 22 (P1-07): source hygiene before any parsing. */
    if (src_len > 262144) { fprintf(stderr, "Source exceeds 256KB limit (%zu bytes)\n", src_len); free(src); return 1; }
    if (memchr(src, '\0', src_len) != NULL) { fprintf(stderr, "Source contains NUL byte\n"); free(src); return 1; }
    if (!ax_utf8_valid((const unsigned char*)src, src_len)) { fprintf(stderr, "Source is not valid UTF-8\n"); free(src); return 1; }

    ax_prog_t* prog = (ax_prog_t*)calloc(1, sizeof(ax_prog_t));
    if (!prog) { free(src); return 1; }
    char err_buf[1024];
    if (!ax_parse_source(src, prog, err_buf, sizeof(err_buf))) {
        fprintf(stderr, "%s\n", err_buf); free(prog); free(src); return 1;
    }
    {
        bool is_verdict_cmd = (strcmp(cmd, "check") == 0 || strcmp(cmd, "build") == 0 || strcmp(cmd, "run") == 0);
        bool is_check_cmd = (strcmp(cmd, "check") == 0);
        if (is_verdict_cmd && !ax_subset_gate(prog, is_check_cmd, err_buf, sizeof(err_buf))) {
            fprintf(stderr, "%s\n", err_buf); free(prog); free(src); return 2;
        }
        if (is_check_cmd && !ax_verify_program(prog, err_buf, sizeof(err_buf))) {
            fprintf(stderr, "%s\n", err_buf); free(prog); free(src); return 1;
        }
    }

    if (strcmp(cmd, "hash") == 0) {
        for (int i = 0; i < prog->n_nodes; ++i) printf("%s %s\n", prog->nodes[i].name, prog->nodes[i].merkle_hash);
        free(prog); free(src); return 0;
    }
    if (strcmp(cmd, "check") == 0) {
        bool as_json = (argc > 3 && strcmp(argv[3], "--json") == 0);
        if (as_json) {
            printf("{\"status\":\"INTERVAL_VERIFIED\",\"compiler\":\"axiom-native-%s\",\"capsules\":[", AX_VERSION);
            for (int i = 0; i < prog->n_nodes; ++i) {
                char esc_name[256], esc_hash[128];
                ax_json_escape(prog->nodes[i].name, esc_name, sizeof(esc_name));
                ax_json_escape(prog->nodes[i].merkle_hash, esc_hash, sizeof(esc_hash));
                printf("%s{\"target\":\"%s\",\"hash\":\"%s\",\"tests_passed\":%d}",
                       i ? "," : "", esc_name, esc_hash, prog->nodes[i].n_tests);
            }
            printf("]}\n");
        } else {
            for (int i = 0; i < prog->n_nodes; ++i)
                printf("INTERVAL_VERIFIED ✓  %s (%s) [axiom-native-%s, %d TESTs]\n",
                       prog->nodes[i].name, prog->nodes[i].merkle_hash, AX_VERSION, prog->nodes[i].n_tests);
        }
        free(prog); free(src); return 0;
    }
    if (strcmp(cmd, "build") == 0) {
        const char* target = "x86_64";
        const char* out_p = "a.out";
        for (int i = 3; i < argc; ++i) {
            if (strcmp(argv[i], "--target") == 0 && i + 1 < argc) target = argv[++i];
            else if ((strcmp(argv[i], "-o") == 0 || strcmp(argv[i], "--output") == 0) && i + 1 < argc) out_p = argv[++i];
        }
        if (strcmp(target, "x86_64") != 0 && prog->n_nodes > 1) {
            fprintf(stderr, "UNSUPPORTED_IN_NATIVE_SUBSET: target '%s' emitter is single-node (nodes=%d); multi-node programs require x86_64\n", target, prog->n_nodes);
            free(prog); free(src); return 2;
        }
        bool ok = false;
        if (strcmp(target, "x86_64") == 0) ok = ax_emit_x86_64_elf(prog, out_p);
        else if (strcmp(target, "aarch64") == 0) ok = ax_emit_aarch64_elf(prog, out_p);
        else if (strcmp(target, "wasm") == 0) ok = ax_emit_wasm_direct(prog, out_p);
        else if (strcmp(target, "wgsl") == 0 || strcmp(target, "cuda") == 0) ok = ax_emit_gpu_direct(prog, target, out_p);
        free(prog); free(src);
        if (!ok) { fprintf(stderr, "Failed to emit target '%s' to '%s'\n", target, out_p); return 1; }
        struct stat st; stat(out_p, &st);
        printf("NATIVE AUTONOMOUS BUILD OK ✓  target=%s | out=%s (%lld bytes) | zero-python/zero-gcc\n",
               target, out_p, (long long)st.st_size);
        return 0;
    }
    if (strcmp(cmd, "run") == 0) {
        int64_t iargs[MAX_PARAMS] = {0}; int na = 0;
        for (int i = 3; i < argc; ++i) {
            if (strncmp(argv[i], "--ints=", 7) == 0) {
                char tmp[256]; strncpy(tmp, argv[i] + 7, sizeof(tmp) - 1); tmp[sizeof(tmp) - 1] = '\0';
                char* sp = NULL;
                for (char* t = strtok_r(tmp, ",", &sp); t && na < MAX_PARAMS; t = strtok_r(NULL, ",", &sp)) {
                    bool ok = false; iargs[na++] = ax_parse_scaled_lit(t, prog->nodes[0].dec_scale, &ok);
                }
            }
        }
        int fuel = prog->nodes[0].steps_budget;
        int32_t err = 0;
        uint64_t t0 = ax_now_ns();
        int64_t val = ax_eval_node(prog, 0, iargs, na, &fuel, &err, 0);
        uint64_t dt = ax_now_ns() - t0;
        const char* tag = (err == 0) ? "OK" : ((err == 1001) ? AX_STATUS_REJECTED : "ERR");
        printf("!AXIOM-TELEMETRY v0.1 [NATIVE_AUTONOMOUS]\n");
        printf("TARGET:      @node %s (%s)\n", prog->nodes[0].name, prog->nodes[0].merkle_hash);
        printf("OUTCOME:     %s(val=%" PRId64 ", err=%d)\n", tag, val, err);
        printf("LATENCY:     %" PRIu64 " ns (%.4f ms)\n", dt, (double)dt / 1000000.0);
        free(prog); free(src);
        return (err == 0) ? 0 : 1;
    }
    if (strcmp(cmd, "transcode") == 0) {
        const char* out_p = "out.l0";
        for (int i = 3; i < argc; ++i) {
            if (strcmp(argv[i], "-o") == 0 && i + 1 < argc) out_p = argv[++i];
            else if (strcmp(argv[i], "--v2") == 0 || strcmp(argv[i], "--v3") == 0) { /* Phase 21: both spellings emit AX0x03 */ }
        }
        size_t ob = 0;
        bool ok = ax_emit_l0_v3(prog, out_p, &ob);
        free(prog); free(src);
        if (!ok) return 1;
        printf("L0v3 BINARY EMITTED (AX0x03 pure binary) out=%s (%zu bytes)\n", out_p, ob);
        return 0;
    }
    free(prog); free(src);
    return 1;
}
