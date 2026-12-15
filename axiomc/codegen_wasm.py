"""
Real W3C WebAssembly 1.0 Binary Encoder, WAT Disassembler & WASI Component Model (.wit)
Generator for AXIOM-0 v0.8.0 (Phase 8).

Zero external dependencies! Compiles verified AXIOM-0 AST directly to:
  1. Spec-compliant WebAssembly 1.0 binary (`.wasm`, magic `\x00asm\x01\x00\x00\x00`)
     with Type, Import (capability-scoped `@extern` / `@cap` / `@infer`), Function,
     Memory (Zero-GC bounded Linear Arena), Global, Export, and Code sections.
  2. Human-auditable WebAssembly Text Format (`.wat`).
  3. WASI Component Model Interface Types (`.wit`, `package axiom:capsule@1.0.0;`).
"""
import ast
from dataclasses import dataclass
import hashlib
import re
import struct
from typing import Dict, List, Optional, Tuple

from .tiers import DeclaredTier
from .ast_nodes import (
    ExternDecl, HoleDecl, Instruction, NodeDecl, ProgramAST, TypeDecl,
    effective_domain, is_decimal_type, is_systems_type, is_tensor_type,
    parse_loop_args, parse_persist_budget_bytes, parse_steps_budget, systems_bitwidth,
)
from .multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints
from .codegen_c import CodegenSecurityError, _c_ident, parse_mem_budget_bytes
from .ir import compute_node_merkle_hash
from .static_analyzer import parse_match_arms

# WebAssembly 1.0 Value Types
VAL_I32 = 0x7F
VAL_I64 = 0x7E
VAL_F64 = 0x7C
BLOCK_VOID = 0x40

# WebAssembly 1.0 Opcodes
OP_UNREACHABLE = 0x00
OP_NOP = 0x01
OP_BLOCK = 0x02
OP_LOOP = 0x03
OP_IF = 0x04
OP_ELSE = 0x05
OP_END = 0x0B
OP_BR = 0x0C
OP_BR_IF = 0x0D
OP_RETURN = 0x0F
OP_CALL = 0x10
OP_DROP = 0x1A
OP_SELECT = 0x1B

OP_LOCAL_GET = 0x20
OP_LOCAL_SET = 0x21
OP_LOCAL_TEE = 0x22
OP_GLOBAL_GET = 0x23
OP_GLOBAL_SET = 0x24

OP_I32_LOAD = 0x28
OP_I64_LOAD = 0x29
OP_I32_STORE = 0x36
OP_I64_STORE = 0x37

OP_I32_CONST = 0x41
OP_I64_CONST = 0x42
OP_F64_CONST = 0x44

OP_I32_EQZ = 0x45
OP_I32_EQ = 0x46
OP_I32_NE = 0x47
OP_I32_LT_S = 0x48
OP_I32_LT_U = 0x49
OP_I32_GT_S = 0x4A
OP_I32_GT_U = 0x4B
OP_I32_LE_S = 0x4C
OP_I32_GE_S = 0x4E

OP_I64_EQZ = 0x50
OP_I64_EQ = 0x51
OP_I64_NE = 0x52
OP_I64_LT_S = 0x53
OP_I64_GT_S = 0x55
OP_I64_LE_S = 0x57
OP_I64_GE_S = 0x59
OP_I64_GE_U = 0x5A
OP_I64_LT_U = 0x54
OP_I64_GT_U = 0x56
OP_I64_LE_U = 0x58
OP_F64_EQ = 0x61
OP_F64_NE = 0x62
OP_F64_LT = 0x63
OP_F64_GT = 0x64
OP_F64_LE = 0x65
OP_F64_GE = 0x66

OP_I32_ADD = 0x6A
OP_I32_SUB = 0x6B
OP_I32_MUL = 0x6C
OP_I32_AND = 0x71
OP_I32_OR = 0x72

OP_I64_ADD = 0x7C
OP_I64_SUB = 0x7D
OP_I64_MUL = 0x7E
OP_I64_DIV_S = 0x7F
OP_I64_DIV_U = 0x80
OP_I64_REM_S = 0x81
OP_I64_REM_U = 0x82
OP_I64_AND = 0x83
OP_I64_OR = 0x84
OP_I64_XOR = 0x85
OP_I64_SHL = 0x86
OP_I64_SHR_S = 0x87
OP_I64_SHR_U = 0x88

OP_I32_WRAP_I64 = 0xA7
OP_I64_EXTEND_I32_S = 0xAC
OP_I64_EXTEND_I32_U = 0xAD
OP_F64_ABS = 0x99
OP_F64_NEG = 0x9A
OP_F64_ADD = 0xA0
OP_F64_SUB = 0xA1
OP_F64_MUL = 0xA2
OP_F64_DIV = 0xA3
OP_F64_MIN = 0xA4
OP_F64_MAX = 0xA5
OP_I64_REINTERPRET_F64 = 0xBD
OP_F64_REINTERPRET_I64 = 0xBF

# Reserved Linear Memory Header Offsets [0..63]
HDR_TAG = 0
HDR_ERR = 4
HDR_VAL = 8
HDR_GUARD_CHECKS = 16
HDR_GUARD_TRIPS = 20
HDR_GATE_CHECKS = 24
HDR_GATE_TRIPS = 28
HDR_EXTERN_CALLS = 32
HDR_ARENA_PEAK = 36
HDR_STEPS_EXECUTED = 40
HDR_FUEL_BUDGET = 44
HDR_FUEL_REM = 48
HDR_TASKS_SPAWNED = 52
HDR_TASKS_AWAITED = 56
HDR_STREAM_SENDS = 60
HDR_STREAM_RECVS = 64
HDR_TX_COMMITS = 68
HDR_TX_ROLLBACKS = 72
HDR_TX_COUNT = 76
HDR_TRAP_HAS = 80
HDR_TRAP_REG = 84
HDR_TRAP_OP0 = 88
HDR_TRAP_OP1 = 96
HDR_TRAP_OPC = 104
ARENA_BASE = 128

# Status & Error codes matching runtime/axiom_rt.h identically
AX_TAG_OK = 0
AX_TAG_ERR = 1
AX_TAG_REJECTED = 2
AX_TAG_ESCALATED = 3

AX_ERR_NONE = 0
AX_ERR_GUARD_FAILED = 1001
AX_ERR_GATE_VERIFY_FAILED = 1003
AX_ERR_MEM_BUDGET_EXCEEDED = 1004
AX_ERR_ARITH_OVERFLOW = 1005
AX_ERR_DIV_BY_ZERO = 1006
AX_ERR_POST_VIOLATED = 1010
AX_ERR_EXTERN_FAILED = 1012
AX_ERR_FUEL_EXHAUSTED = 1013
AX_ERR_FLOAT_NONFINITE = 1014
AX_ERR_SHIFT_OOB = 1015
AX_ERR_BACKPRESSURE = 1016
AX_ERR_STREAM_EMPTY = 1017
AX_ERR_TASK_BUDGET = 1018
AX_ERR_PERSIST_OOB = 1019
WASM_TX_MAX_WRITES = 128


def encode_uleb128(val: int) -> bytes:
    if val < 0:
        raise ValueError(f"ULEB128 requires non-negative int, got {val}")
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val != 0:
            b |= 0x80
        out.append(b)
        if val == 0:
            break
    return bytes(out)


def encode_sleb128(val: int) -> bytes:
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        done = (val == 0 and (b & 0x40) == 0) or (val == -1 and (b & 0x40) != 0)
        if not done:
            b |= 0x80
        out.append(b)
        if done:
            break
    return bytes(out)


def encode_str(s: str) -> bytes:
    raw = s.encode("utf-8")
    return encode_uleb128(len(raw)) + raw


def encode_section(sec_id: int, payload: bytes) -> bytes:
    return bytes([sec_id]) + encode_uleb128(len(payload)) + payload


@dataclass
class WasmBuildArtifact:
    wasm_bytes: bytes
    wat_text: str
    wit_text: str
    sha256: str
    exports: List[str]
    imports: List[Tuple[str, str, int]]  # (module, name, arity)
    arena_budget_bytes: int


def _wasm_cmp_const(b, local, cmp_op, const, wat):
    b.local_get(local)
    b.i64_const(const)
    b.op(cmp_op, wat)


def _wasm_trap_if(b):
    b.if_void()
    b.emit_return_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW)
    b.end()


def _wasm_guard_add(b, ta, tb, tr):
    """Phase 23 (P0-18): signed ADD overflow traps (1, 1005), C11 parity."""
    _wasm_cmp_const(b, ta, OP_I64_GE_S, 0, "i64.ge_s")
    _wasm_cmp_const(b, tb, OP_I64_GE_S, 0, "i64.ge_s")
    b.op(OP_I32_AND, "i32.and")
    _wasm_cmp_const(b, tr, OP_I64_LT_S, 0, "i64.lt_s")
    b.op(OP_I32_AND, "i32.and")
    _wasm_trap_if(b)
    _wasm_cmp_const(b, ta, OP_I64_LT_S, 0, "i64.lt_s")
    _wasm_cmp_const(b, tb, OP_I64_LT_S, 0, "i64.lt_s")
    b.op(OP_I32_AND, "i32.and")
    _wasm_cmp_const(b, tr, OP_I64_GE_S, 0, "i64.ge_s")
    b.op(OP_I32_AND, "i32.and")
    _wasm_trap_if(b)


def _wasm_guard_sub(b, ta, tb, tr):
    """Phase 23 (P0-18): signed SUB overflow traps (1, 1005), C11 parity."""
    _wasm_cmp_const(b, ta, OP_I64_GE_S, 0, "i64.ge_s")
    _wasm_cmp_const(b, tb, OP_I64_LT_S, 0, "i64.lt_s")
    b.op(OP_I32_AND, "i32.and")
    _wasm_cmp_const(b, tr, OP_I64_LT_S, 0, "i64.lt_s")
    b.op(OP_I32_AND, "i32.and")
    _wasm_trap_if(b)
    _wasm_cmp_const(b, ta, OP_I64_LT_S, 0, "i64.lt_s")
    _wasm_cmp_const(b, tb, OP_I64_GE_S, 0, "i64.ge_s")
    b.op(OP_I32_AND, "i32.and")
    _wasm_cmp_const(b, tr, OP_I64_GE_S, 0, "i64.ge_s")
    b.op(OP_I32_AND, "i32.and")
    _wasm_trap_if(b)


def _wasm_guard_mul(b, ta, tb, tr):
    """Phase 23 (P0-18): signed MUL overflow traps (1, 1005), C11 parity."""
    int64_min = -(1 << 63)
    _wasm_cmp_const(b, ta, OP_I64_EQ, -1, "i64.eq")
    _wasm_cmp_const(b, tb, OP_I64_EQ, int64_min, "i64.eq")
    b.op(OP_I32_AND, "i32.and")
    _wasm_trap_if(b)
    _wasm_cmp_const(b, tb, OP_I64_EQ, -1, "i64.eq")
    _wasm_cmp_const(b, ta, OP_I64_EQ, int64_min, "i64.eq")
    b.op(OP_I32_AND, "i32.and")
    _wasm_trap_if(b)
    # div check only when a != 0 (a == 0 can never overflow); the div_s
    # must be skipped or it host-traps on the zero divisor itself.
    b.block()
    b.local_get(ta)
    b.i64_const(0)
    b.op(OP_I64_EQ, "i64.eq")
    b.br_if(0)
    b.local_get(tr)
    b.local_get(ta)
    b.op(OP_I64_DIV_S, "i64.div_s")
    b.local_get(tb)
    b.op(OP_I64_NE, "i64.ne")
    _wasm_trap_if(b)
    b.end()



def _wasm_abs_bits(b, src_local, dst_local):
    """dst = unsigned magnitude bit pattern of src (INT64_MIN -> 2^63)."""
    m = b.new_i64()
    b.local_get(src_local)
    b.i64_const(63)
    b.op(OP_I64_SHR_S, "i64.shr_s")
    b.local_set(m)
    b.local_get(src_local)
    b.local_get(m)
    b.op(OP_I64_XOR, "i64.xor")
    b.local_get(m)
    b.op(OP_I64_SUB, "i64.sub")
    b.local_set(dst_local)


def _wasm_mul128_u(b, ta, tb, hi_out, lo_out):
    """Unsigned 128-bit product of two u64 locals into (hi, lo) locals.

    Phase 23: exact DMUL needs the full 128-bit product (Spec 2.3);
    Wasm MVP has no i128, so this is a 32-bit limb schoolbook product.
    All intermediate values fit u64 exactly; carries are detected with
    unsigned compares.
    """
    a0, a1, b0, b1 = b.new_i64(), b.new_i64(), b.new_i64(), b.new_i64()
    p00, p01, p10, p11 = b.new_i64(), b.new_i64(), b.new_i64(), b.new_i64()
    mid, mid2, c1, c2, p00hi = b.new_i64(), b.new_i64(), b.new_i64(), b.new_i64(), b.new_i64()

    def _lo(src, dst):
        b.local_get(src); b.i64_const(4294967295); b.op(OP_I64_AND, "i64.and"); b.local_set(dst)

    def _hi(src, dst):
        b.local_get(src); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.local_set(dst)

    _lo(ta, a0); _hi(ta, a1); _lo(tb, b0); _hi(tb, b1)
    for dst, x, y in ((p00, a0, b0), (p01, a0, b1), (p10, a1, b0), (p11, a1, b1)):
        b.local_get(x); b.local_get(y); b.op(OP_I64_MUL, "i64.mul"); b.local_set(dst)
    b.local_get(p01); b.local_get(p10); b.op(OP_I64_ADD, "i64.add"); b.local_set(mid)
    b.local_get(mid); b.local_get(p01); b.op(OP_I64_LT_U, "i64.lt_u")
    b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.local_set(c1)
    _hi(p00, p00hi)
    b.local_get(mid); b.local_get(p00hi); b.op(OP_I64_ADD, "i64.add"); b.local_set(mid2)
    b.local_get(mid2); b.local_get(mid); b.op(OP_I64_LT_U, "i64.lt_u")
    b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.local_set(c2)
    _hi(mid2, hi_out)
    b.local_get(hi_out); b.local_get(p11); b.op(OP_I64_ADD, "i64.add"); b.local_set(hi_out)
    b.local_get(c1); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
    b.local_get(hi_out); b.op(OP_I64_ADD, "i64.add"); b.local_set(hi_out)
    b.local_get(c2); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
    b.local_get(hi_out); b.op(OP_I64_ADD, "i64.add"); b.local_set(hi_out)
    b.local_get(mid2); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl"); b.local_set(lo_out)
    _lo(p00, mid)
    b.local_get(lo_out); b.local_get(mid); b.op(OP_I64_OR, "i64.or"); b.local_set(lo_out)


def _wasm_emit_dmul(b, ta, tb, dec_factor):
    """Exact scaled multiply (Spec 2.3): Q = trunc(a*b / 10^S) in 128-bit,
    trap (1, 1005) iff Q is outside Int64. Leaves the result on the stack."""
    tua, tub, tsign = b.new_i64(), b.new_i64(), b.new_i64()
    hi, lo = b.new_i64(), b.new_i64()
    q0, q1, q2, q3 = b.new_i64(), b.new_i64(), b.new_i64(), b.new_i64()
    rem, cur, limb, tq = b.new_i64(), b.new_i64(), b.new_i64(), b.new_i64()
    _wasm_abs_bits(b, ta, tua)
    _wasm_abs_bits(b, tb, tub)
    b.local_get(ta); b.i64_const(63); b.op(OP_I64_SHR_S, "i64.shr_s"); b.local_set(tsign)
    b.local_get(tb); b.i64_const(63); b.op(OP_I64_SHR_S, "i64.shr_s")
    b.local_get(tsign); b.op(OP_I64_XOR, "i64.xor"); b.local_set(tsign)
    _wasm_mul128_u(b, tua, tub, hi, lo)
    b.i64_const(0); b.local_set(rem)
    for qi, (src, shift) in zip((q0, q1, q2, q3), ((hi, 32), (hi, 0), (lo, 32), (lo, 0))):
        if shift:
            b.local_get(src); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u")
        else:
            b.local_get(src); b.i64_const(4294967295); b.op(OP_I64_AND, "i64.and")
        b.local_set(limb)
        b.local_get(rem); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
        b.local_get(limb); b.op(OP_I64_OR, "i64.or"); b.local_set(cur)
        b.local_get(cur); b.i64_const(dec_factor); b.op(OP_I64_DIV_U, "i64.div_u"); b.local_set(qi)
        b.local_get(cur); b.i64_const(dec_factor); b.op(OP_I64_REM_U, "i64.rem_u"); b.local_set(rem)
    for qq in (q0, q1):
        b.local_get(qq); b.i64_const(0); b.op(OP_I64_NE, "i64.ne"); _wasm_trap_if(b)
    b.local_get(q2); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
    b.local_get(q3); b.op(OP_I64_OR, "i64.or"); b.local_set(tq)
    b.local_get(tsign); b.i64_const(0); b.op(OP_I64_EQ, "i64.eq")
    b.local_get(tq); b.i64_const((1 << 63) - 1); b.op(OP_I64_GT_U, "i64.gt_u")
    b.op(OP_I32_AND, "i32.and"); _wasm_trap_if(b)
    b.local_get(tsign); b.i64_const(0); b.op(OP_I64_NE, "i64.ne")
    b.local_get(tq); b.i64_const(-(1 << 63)); b.op(OP_I64_GT_U, "i64.gt_u")
    b.op(OP_I32_AND, "i32.and"); _wasm_trap_if(b)
    b.local_get(tq); b.local_get(tsign); b.op(OP_I64_XOR, "i64.xor")
    b.local_get(tsign); b.op(OP_I64_SUB, "i64.sub")


class _FuncEmitter:
    """Emits Wasm 1.0 instructions for one function body using i64 values + i32 scratch locals."""

    def __init__(self, param_count: int):
        self.param_count = param_count
        self.i64_locals: int = 0
        self.i32_locals: int = 0
        self.code = bytearray()
        self.wat_lines: List[str] = []
        # Reserve fixed scratch slots lazily via local allocator
        self._i64_idx_map: Dict[str, int] = {}
        self._i32_idx_map: Dict[str, int] = {}

    def alloc_i64(self, name: str) -> int:
        if name not in self._i64_idx_map:
            idx = self.param_count + self.i64_locals
            self.i64_locals += 1
            self._i64_idx_map[name] = idx
        return self._i64_idx_map[name]

    def alloc_i32(self, name: str) -> int:
        # i32 locals are placed AFTER all i64 locals when finalizing; use symbolic placeholder patching?
        # Even simpler: keep all locals as i64 in Wasm and convert with wrap/extend ONLY on memory ops,
        # OR pre-reserve a fixed pool of 8 i32 scratch locals right after params!
        # Pre-reserving 8 i32 scratch locals at indices [param_count .. param_count+7] makes indexing O(1)!
        raise NotImplementedError


class _WasmBodyBuilder:
    """
    Clean Wasm 1.0 function body builder.
    Local layout:
      [0 .. param_count-1]                  : i64 parameters
      [param_count .. param_count+7]        : 8 scratch i32 locals (s0..s7) for memory addressing & loops
      [param_count+8 .. param_count+8+k-1]  : k i64 locals (SSA registers + temps)
    """

    def __init__(self, param_count: int):
        self.param_count = param_count
        self.i32_base = param_count
        self.i64_base = param_count + 8
        self.num_i64_locals = 0
        self.code = bytearray()
        self.wat: List[str] = []

    def s32(self, slot: int) -> int:
        assert 0 <= slot < 8
        return self.i32_base + slot

    def new_i64(self) -> int:
        idx = self.i64_base + self.num_i64_locals
        self.num_i64_locals += 1
        return idx

    def op(self, opcode: int, wat_s: str = "") -> None:
        self.code.append(opcode)
        if wat_s:
            self.wat.append(f"    {wat_s}")

    def i32_const(self, v: int) -> None:
        self.code.append(OP_I32_CONST)
        self.code.extend(encode_sleb128(v))
        self.wat.append(f"    i32.const {v}")

    def i64_const(self, v: int) -> None:
        self.code.append(OP_I64_CONST)
        self.code.extend(encode_sleb128(v))
        self.wat.append(f"    i64.const {v}")

    def local_get(self, idx: int) -> None:
        self.code.append(OP_LOCAL_GET)
        self.code.extend(encode_uleb128(idx))
        self.wat.append(f"    local.get {idx}")

    def local_set(self, idx: int) -> None:
        self.code.append(OP_LOCAL_SET)
        self.code.extend(encode_uleb128(idx))
        self.wat.append(f"    local.set {idx}")

    def local_tee(self, idx: int) -> None:
        self.code.append(OP_LOCAL_TEE)
        self.code.extend(encode_uleb128(idx))
        self.wat.append(f"    local.tee {idx}")

    def global_get(self, idx: int) -> None:
        self.code.append(OP_GLOBAL_GET)
        self.code.extend(encode_uleb128(idx))
        self.wat.append(f"    global.get {idx}")

    def global_set(self, idx: int) -> None:
        self.code.append(OP_GLOBAL_SET)
        self.code.extend(encode_uleb128(idx))
        self.wat.append(f"    global.set {idx}")

    def call(self, func_idx: int, label: str = "") -> None:
        self.code.append(OP_CALL)
        self.code.extend(encode_uleb128(func_idx))
        self.wat.append(f"    call {func_idx} ;; {label}")

    def i32_load(self, offset: int = 0) -> None:
        self.code.append(OP_I32_LOAD)
        self.code.extend(encode_uleb128(2))  # align=4
        self.code.extend(encode_uleb128(offset))
        self.wat.append(f"    i32.load offset={offset}")

    def i32_store(self, offset: int = 0) -> None:
        self.code.append(OP_I32_STORE)
        self.code.extend(encode_uleb128(2))
        self.code.extend(encode_uleb128(offset))
        self.wat.append(f"    i32.store offset={offset}")

    def i64_load(self, offset: int = 0) -> None:
        self.code.append(OP_I64_LOAD)
        self.code.extend(encode_uleb128(3))  # align=8
        self.code.extend(encode_uleb128(offset))
        self.wat.append(f"    i64.load offset={offset}")

    def i64_store(self, offset: int = 0) -> None:
        self.code.append(OP_I64_STORE)
        self.code.extend(encode_uleb128(3))
        self.code.extend(encode_uleb128(offset))
        self.wat.append(f"    i64.store offset={offset}")

    def block(self) -> None:
        self.code.extend([OP_BLOCK, BLOCK_VOID])
        self.wat.append("    block")

    def loop(self) -> None:
        self.code.extend([OP_LOOP, BLOCK_VOID])
        self.wat.append("    loop")

    def if_void(self) -> None:
        self.code.extend([OP_IF, BLOCK_VOID])
        self.wat.append("    if")

    def else_op(self) -> None:
        self.code.append(OP_ELSE)
        self.wat.append("    else")

    def end(self) -> None:
        self.code.append(OP_END)
        self.wat.append("    end")

    def br(self, depth: int) -> None:
        self.code.append(OP_BR)
        self.code.extend(encode_uleb128(depth))
        self.wat.append(f"    br {depth}")

    def br_if(self, depth: int) -> None:
        self.code.append(OP_BR_IF)
        self.code.extend(encode_uleb128(depth))
        self.wat.append(f"    br_if {depth}")

    def inc_hdr_counter(self, offset: int) -> None:
        self.i32_const(0)
        self.i32_const(0)
        self.i32_load(offset)
        self.i32_const(1)
        self.op(OP_I32_ADD, "i32.add")
        self.i32_store(offset)

    def emit_return_err(self, tag: int, err_code: int, detail_emit=None) -> None:
        """Stores structured (tag, err_code, detail) in Linear Memory Header [0..15], rolls back any staged persist TX, and returns 0."""
        self.i32_const(0); self.i32_load(HDR_TX_COUNT)
        self.if_void()
        self.i32_const(0); self.i32_const(0); self.i32_store(HDR_TX_COUNT)
        self.inc_hdr_counter(HDR_TX_ROLLBACKS)
        self.end()
        self.i32_const(0)
        self.i32_const(tag)
        self.i32_store(HDR_TAG)
        self.i32_const(0)
        self.i32_const(err_code)
        self.i32_store(HDR_ERR)
        self.i32_const(0)
        if detail_emit is not None:
            detail_emit()
        else:
            self.i64_const(0)
        self.i64_store(HDR_VAL)
        self.i64_const(0)
        self.op(OP_RETURN, "return")

    def emit_arena_alloc_bytes_in_s0(self) -> None:
        """
        Allocates `s32(0)` bytes (64-byte aligned) from bounded Zero-GC Arena (`global 0` = ptr, `global 1` = cap).
        Result pointer is stored in `s32(1)`. If out-of-budget, returns `AX_ERR_MEM_BUDGET_EXCEEDED` cleanly!
        """
        # s0 = (s0 + 63) & ~63
        self.local_get(self.s32(0))
        self.i32_const(63)
        self.op(OP_I32_ADD, "i32.add")
        self.i32_const(-64)
        self.op(OP_I32_AND, "i32.and")
        self.local_set(self.s32(0))

        # s1 = global.get 0 (current offset)
        self.global_get(0)
        self.local_set(self.s32(1))

        # s2 = s1 + s0 (new offset)
        self.local_get(self.s32(1))
        self.local_get(self.s32(0))
        self.op(OP_I32_ADD, "i32.add")
        self.local_tee(self.s32(2))

        # if s2 > global.get 1 (arena_cap) or s2 < s1 -> MEM_BUDGET_EXCEEDED
        self.global_get(1)
        self.op(OP_I32_GT_U, "i32.gt_u")
        self.local_get(self.s32(2))
        self.local_get(self.s32(1))
        self.op(OP_I32_LT_U, "i32.lt_u")
        self.op(OP_I32_OR, "i32.or")
        self.if_void()
        self.emit_return_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED)
        self.end()

        # global.set 0 = s2; update peak = max(peak, s2 - ARENA_BASE)
        self.local_get(self.s32(2))
        self.global_set(0)
        self.i32_const(0)
        self.local_get(self.s32(2))
        self.i32_const(ARENA_BASE)
        self.op(OP_I32_SUB, "i32.sub")
        self.i32_store(HDR_ARENA_PEAK)

    def f64_const(self, v: float) -> None:
        self.code.append(OP_F64_CONST)
        self.code.extend(struct.pack("<d", float(v)))
        self.wat.append(f"    f64.const {repr(float(v))}")

    def consume_fuel_or_trap(self) -> None:
        """Checks HDR_FUEL_REM > 0; if 0 traps AX_ERR_FUEL_EXHAUSTED, else decrements fuel & increments steps."""
        self.i32_const(0); self.i32_load(HDR_FUEL_REM)
        self.op(OP_I32_EQZ, "i32.eqz")
        self.if_void()
        self.i32_const(0); self.i32_const(1); self.i32_store(HDR_TRAP_HAS)
        self.i32_const(0); self.i32_const(3); self.i32_store(HDR_TRAP_OPC)
        self.emit_return_err(AX_TAG_ERR, AX_ERR_FUEL_EXHAUSTED)
        self.end()
        self.i32_const(0)
        self.i32_const(0); self.i32_load(HDR_FUEL_REM)
        self.i32_const(1); self.op(OP_I32_SUB, "i32.sub")
        self.i32_store(HDR_FUEL_REM)
        self.inc_hdr_counter(HDR_STEPS_EXECUTED)

    def emit_check_f64_finite_in_local(self, f_bits_local: int) -> None:
        """In IEEE-754, (x - x == 0.0) is true iff x is finite (neither NaN nor +/-Inf)."""
        self.local_get(f_bits_local); self.op(OP_F64_REINTERPRET_I64, "f64.reinterpret_i64")
        self.local_get(f_bits_local); self.op(OP_F64_REINTERPRET_I64, "f64.reinterpret_i64")
        self.op(OP_F64_SUB, "f64.sub")
        self.f64_const(0.0)
        self.op(OP_F64_EQ, "f64.eq")
        self.op(OP_I32_EQZ, "i32.eqz")
        self.if_void()
        self.emit_return_err(AX_TAG_ERR, AX_ERR_FLOAT_NONFINITE)
        self.end()

    def emit_expr_f64(self, expr: str, reg_locals: Dict[str, int]) -> None:
        """Compiles an AXIOM-0 floating-point expression onto the Wasm stack as IEEE-754 `f64`."""
        s = expr.strip()
        py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", s)
        py_s = re.sub(r"\bAND\b", " and ", re.sub(r"\bOR\b", " or ", re.sub(r"\bNOT\b", " not ", py_s)))
        lmap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in reg_locals.items()}
        tree = ast.parse(py_s, mode="eval").body

        def emit_f(nd: ast.AST) -> None:
            if isinstance(nd, ast.Constant) and isinstance(nd.value, (int, float)):
                self.f64_const(float(nd.value)); return
            if isinstance(nd, ast.Name):
                if nd.id not in lmap:
                    raise CodegenSecurityError(f"Unauthorized Wasm float symbol '{nd.id}'")
                self.local_get(lmap[nd.id]); self.op(OP_F64_REINTERPRET_I64, "f64.reinterpret_i64"); return
            if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.USub):
                emit_f(nd.operand); self.op(OP_F64_NEG, "f64.neg"); return
            if isinstance(nd, ast.BinOp):
                emit_f(nd.left); emit_f(nd.right)
                if isinstance(nd.op, ast.Add): self.op(OP_F64_ADD, "f64.add"); return
                if isinstance(nd.op, ast.Sub): self.op(OP_F64_SUB, "f64.sub"); return
                if isinstance(nd.op, ast.Mult): self.op(OP_F64_MUL, "f64.mul"); return
            raise CodegenSecurityError(f"Unsupported Wasm f64 AST node: {type(nd).__name__}")

        emit_f(tree)

    def emit_cond_f64_i32(self, expr: str, reg_locals: Dict[str, int]) -> None:
        """Evaluates a boolean float condition onto the Wasm stack as i32 (0/1)."""
        s = expr.strip()
        py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", s)
        py_s = re.sub(r"\bAND\b", " and ", re.sub(r"\bOR\b", " or ", re.sub(r"\bNOT\b", " not ", py_s)))
        tree = ast.parse(py_s, mode="eval").body

        def emit_c(nd: ast.AST) -> None:
            if isinstance(nd, ast.BoolOp):
                emit_c(nd.values[0])
                for v in nd.values[1:]:
                    emit_c(v)
                    self.op(OP_I32_AND if isinstance(nd.op, ast.And) else OP_I32_OR, "i32.and" if isinstance(nd.op, ast.And) else "i32.or")
                return
            if isinstance(nd, ast.Compare):
                op_map = {ast.Eq: (OP_F64_EQ, "f64.eq"), ast.NotEq: (OP_F64_NE, "f64.ne"), ast.Lt: (OP_F64_LT, "f64.lt"), ast.LtE: (OP_F64_LE, "f64.le"), ast.Gt: (OP_F64_GT, "f64.gt"), ast.GtE: (OP_F64_GE, "f64.ge")}
                prev = nd.left
                for idx_c, (co, comp) in enumerate(zip(nd.ops, nd.comparators)):
                    self.emit_expr_f64(ast.unparse(prev).replace("__AXR_", "%"), reg_locals)
                    self.emit_expr_f64(ast.unparse(comp).replace("__AXR_", "%"), reg_locals)
                    oc, wn = op_map[type(co)]
                    self.op(oc, wn)
                    if idx_c > 0: self.op(OP_I32_AND, "i32.and")
                    prev = comp
                return
            raise CodegenSecurityError(f"Unsupported Wasm float condition AST: {type(nd).__name__}")

        emit_c(tree)

    def emit_expr_i64(self, expr: str, reg_locals: Dict[str, int], dec_scale: int = 0, overflow_guard: bool = True) -> None:
        """AST-whitelisted expression compiler emitting Wasm i64 value on stack."""
        s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if dec_scale > 0 else expr.strip()
        if not s or any(ch in s for ch in (";", "/*", "*/", "#", "\\", '"', "'")):
            raise CodegenSecurityError(f"Forbidden token in Wasm expression: '{s}'")
        py_s = re.sub(
            r"%([A-Za-z0-9_]+)", r"__AXREG_\1",
            re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))),
        )
        safe_map = {("__AXREG_" + k[1:] if k.startswith("%") else k): v for k, v in reg_locals.items()}
        try:
            tree = ast.parse(py_s, mode="eval").body
        except SyntaxError as exc:
            raise CodegenSecurityError(f"Invalid Wasm expression '{s}': {exc}")

        def emit_ast(nd: ast.AST) -> None:
            if isinstance(nd, ast.Constant):
                if isinstance(nd.value, bool):
                    self.i64_const(1 if nd.value else 0)
                    return
                if isinstance(nd.value, int):
                    self.i64_const(nd.value)
                    return
                raise CodegenSecurityError(f"Disallowed literal in Wasm: {type(nd.value)}")
            if isinstance(nd, ast.Name):
                if nd.id == "True": self.i64_const(1); return
                if nd.id == "False": self.i64_const(0); return
                if nd.id not in safe_map:
                    raise CodegenSecurityError(f"Unknown symbol '{nd.id}' in Wasm expr '{s}'")
                self.local_get(safe_map[nd.id])
                return
            if isinstance(nd, ast.UnaryOp):
                if isinstance(nd.op, ast.Invert):
                    emit_ast(nd.operand); self.i64_const(-1); self.op(OP_I64_XOR, "i64.xor"); return
                if isinstance(nd.op, ast.USub):
                    if overflow_guard:
                        _t = self.new_i64()
                        emit_ast(nd.operand); self.local_set(_t)
                        _wasm_cmp_const(self, _t, OP_I64_EQ, -(1 << 63), "i64.eq")
                        _wasm_trap_if(self)
                        self.i64_const(0); self.local_get(_t); self.op(OP_I64_SUB, "i64.sub")
                    else:
                        self.i64_const(0)
                        emit_ast(nd.operand)
                        self.op(OP_I64_SUB, "i64.sub")
                    return
                if isinstance(nd.op, ast.UAdd):
                    emit_ast(nd.operand)
                    return
                if isinstance(nd.op, ast.Not):
                    emit_ast(nd.operand)
                    self.op(OP_I64_EQZ, "i64.eqz")
                    self.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                    return
                raise CodegenSecurityError(f"Unsupported unary op: {type(nd.op)}")
            if isinstance(nd, ast.BinOp) and isinstance(nd.op, (ast.Add, ast.Sub, ast.Mult)):
                _binop_map = {ast.Add: (OP_I64_ADD, _wasm_guard_add), ast.Sub: (OP_I64_SUB, _wasm_guard_sub), ast.Mult: (OP_I64_MUL, _wasm_guard_mul)}
                _opc, _guard = _binop_map[type(nd.op)]
                if not overflow_guard:
                    emit_ast(nd.left); emit_ast(nd.right); self.op(_opc, "i64.binop"); return
                _ta, _tb, _tr = self.new_i64(), self.new_i64(), self.new_i64()
                emit_ast(nd.left); self.local_set(_ta)
                emit_ast(nd.right); self.local_set(_tb)
                self.local_get(_ta); self.local_get(_tb); self.op(_opc, "i64.binop"); self.local_set(_tr)
                _guard(self, _ta, _tb, _tr)
                self.local_get(_tr)
                return
            if isinstance(nd, ast.BinOp):
                raise CodegenSecurityError(f"Unsupported binop in Wasm: {type(nd.op)}")
            if isinstance(nd, ast.BoolOp):
                emit_ast(nd.values[0])
                self.i64_const(0); self.op(OP_I64_NE, "i64.ne")
                for v in nd.values[1:]:
                    emit_ast(v)
                    self.i64_const(0); self.op(OP_I64_NE, "i64.ne")
                    self.op(OP_I32_AND if isinstance(nd.op, ast.And) else OP_I32_OR, "i32.and" if isinstance(nd.op, ast.And) else "i32.or")
                self.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                return
            if isinstance(nd, ast.Compare):
                cmap = {ast.Eq: OP_I64_EQ, ast.NotEq: OP_I64_NE, ast.Lt: OP_I64_LT_S, ast.LtE: OP_I64_LE_S, ast.Gt: OP_I64_GT_S, ast.GtE: OP_I64_GE_S}
                # Support chained comparisons cleanly using temporary i64 locals
                t_left = self.new_i64()
                emit_ast(nd.left)
                self.local_set(t_left)
                first = True
                for co, comp in zip(nd.ops, nd.comparators):
                    op_b = cmap.get(type(co))
                    if op_b is None: raise CodegenSecurityError(f"Disallowed comparator: {type(co)}")
                    t_right = self.new_i64()
                    emit_ast(comp)
                    self.local_set(t_right)
                    self.local_get(t_left)
                    self.local_get(t_right)
                    self.op(op_b, f"cmp_{type(co).__name__}")
                    if not first:
                        self.op(OP_I32_AND, "i32.and")
                    first = False
                    t_left = t_right
                self.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                return
            if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("max", "min") and len(nd.args) == 2:
                ta, tb = self.new_i64(), self.new_i64()
                emit_ast(nd.args[0]); self.local_set(ta)
                emit_ast(nd.args[1]); self.local_set(tb)
                self.local_get(ta)
                self.local_get(tb)
                self.local_get(ta)
                self.local_get(tb)
                self.op(OP_I64_GT_S if nd.func.id == "max" else OP_I64_LT_S, "i64.gt_s" if nd.func.id == "max" else "i64.lt_s")
                self.op(OP_SELECT, "select")
                return
            raise CodegenSecurityError(f"Unsupported Wasm AST node: {type(nd).__name__}")

        emit_ast(tree)

    def finalize_body(self) -> bytes:
        """Encodes Wasm function body: local decl groups + bytecode + 0x0B end."""
        groups: List[Tuple[int, int]] = [(8, VAL_I32)]
        if self.num_i64_locals > 0:
            groups.append((self.num_i64_locals, VAL_I64))
        body = bytearray()
        body.extend(encode_uleb128(len(groups)))
        for cnt, vtype in groups:
            body.extend(encode_uleb128(cnt))
            body.append(vtype)
        body.extend(self.code)
        body.append(OP_END)
        return encode_uleb128(len(body)) + bytes(body)


def emit_wit(prog: ProgramAST) -> str:
    """Generates a WASI Component Model 0.2 `.wit` interface matching the AXIOM-0 program."""
    lines = ["package axiom:capsule@1.0.0;", ""]
    # Emit capability interfaces with their granted @extern / ALLOW operations
    ext_by_cap: Dict[str, List[ExternDecl]] = {}
    for e in prog.externs:
        ext_by_cap.setdefault(e.cap, []).append(e)

    cap_ifaces = []
    for c in prog.caps:
        iname = _c_ident(c.name).lower().replace("_", "-")
        cap_ifaces.append(iname)
        lines.append(f"interface cap-{iname} {{")
        emitted_syms = set()
        for e in ext_by_cap.get(c.name, []):
            params = ", ".join(f"{_c_ident(p).replace('_', '-')}: s64" for p, _ in e.inputs)
            sym_wit = e.symbol.replace("_", "-")
            lines.append(f"  // @extern {e.name} (OP: {e.op}, ABI: {e.abi}, OUT: {e.out_type})")
            lines.append(f"  {sym_wit}: func({params}) -> result<s64, s32>;")
            emitted_syms.add(e.op)
        for op_n in c.allow:
            if op_n not in emitted_syms:
                lines.append(f"  {op_n.lower().replace('_', '-')}: func(a0: s64, a1: s64) -> s64;")
        lines.append("}")
        lines.append("")

    lines.append("world axiom-capsule {")
    for t in prog.types:
        tn = _c_ident(t.name).lower().replace("_", "-")
        if t.kind == "RECORD":
            lines.append(f"  record {tn} {{")
            for fn, _ in t.fields:
                lines.append(f"    {fn.replace('_', '-')}: s64,")
            lines.append("  }")
        elif t.kind == "UNION":
            lines.append(f"  variant {tn} {{")
            for vn, vt in t.variants:
                lines.append(f"    {vn.lower().replace('_', '-')}(s64)," if vt else f"    {vn.lower().replace('_', '-')},")
            lines.append("  }")
        elif t.kind == "ENUM":
            lines.append(f"  enum {tn} {{")
            for vn, _ in t.variants:
                lines.append(f"    {vn.lower().replace('_', '-')},")
            lines.append("  }")
    for iname in cap_ifaces:
        lines.append(f"  import cap-{iname};")
    for n in prog.nodes:
        fn_wit = _c_ident(n.name).replace("_", "-")
        ps = []
        for pn, pt in n.inputs:
            if "@cap" in pt or "Str" in pt: continue
            bt = pt.split("<", 1)[0].strip()
            t_map = {td.name: td for td in prog.types}
            if bt in t_map and t_map[bt].kind in ("UNION", "ENUM"):
                ps.append(f"{pn.replace('_', '-')}-tag: s64")
                ps.append(f"{pn.replace('_', '-')}-payload: s64")
            else:
                ps.append(f"{pn.replace('_', '-')}: s64")
        lines.append(f"  export {fn_wit}: func({', '.join(ps)}) -> s64;")
    lines.append("}")
    return "\n".join(lines) + "\n"


def generate_wasm_module(prog: ProgramAST) -> WasmBuildArtifact:
    """Compiles an AXIOM-0 ProgramAST into a real W3C WebAssembly 1.0 `.wasm` binary + WAT + WIT."""
    type_map: Dict[str, TypeDecl] = {t.name: t for t in prog.types}
    hole_map: Dict[str, HoleDecl] = {h.name: h for h in prog.holes}
    fill_map = {fl.hole_name: fl for fl in prog.fills}
    node_map: Dict[str, NodeDecl] = {n.name: n for n in prog.nodes}
    extern_map: Dict[str, ExternDecl] = {e.name: e for e in prog.externs}
    cap_map = {c.name: c for c in prog.caps}

    # Determine bounded Linear Arena size from max node BUDGET (at least 4KB)
    max_budget = max([parse_mem_budget_bytes(n.budget, default_bytes=65536) for n in prog.nodes] or [65536])
    max_persist_bytes = max([(parse_persist_budget_bytes(n.budget) or 0) for n in prog.nodes] or [0])
    persist_slots = max_persist_bytes // 8
    arena_cap = ARENA_BASE + max_budget
    tx_log_base = ((arena_cap + 63) & ~63)
    persist_base = tx_log_base + (WASM_TX_MAX_WRITES * 16 if persist_slots > 0 else 0)
    total_mem_bytes = persist_base + (persist_slots * 8)
    mem_pages = max(1, (total_mem_bytes + 65535) // 65536)

    # Deduplicated Type Table: signature = (num_i64_params, num_i64_results)
    type_sigs: List[Tuple[int, int]] = []
    def intern_type(n_params: int, n_results: int = 1) -> int:
        sig = (n_params, n_results)
        if sig not in type_sigs:
            type_sigs.append(sig)
        return type_sigs.index(sig)

    # 1. Collect capability-scoped Imports (func indices 0 .. num_imports-1)
    # Imports: (module_name, field_name, type_idx, arity, lookup_key)
    imports: List[Tuple[str, str, int, int, str]] = []
    import_func_idx: Dict[str, int] = {}

    for ext in prog.externs:
        mod_name = f"axiom:{_c_ident(ext.cap)}"
        argc = len([1 for _, pt in ext.inputs if "@cap" not in pt])
        tidx = intern_type(argc, 1)
        fidx = len(imports)
        imports.append((mod_name, ext.symbol, tidx, argc, ext.name))
        import_func_idx[ext.name] = fidx

    # Any @infer declarations become imports under `axiom:infer`
    for inf in prog.infers:
        tidx = intern_type(1, 1)
        fidx = len(imports)
        imports.append(("axiom:infer", _c_ident(inf.name), tidx, 1, inf.name))
        import_func_idx[inf.name] = fidx

    # Any direct `CALL cap.Op` inside nodes/fills becomes import under `axiom:<cap>`
    cap_call_keys: List[Tuple[str, str, str]] = []
    def _scan_cap_calls(body: List[Instruction], node_caps: List[str]):
        for ins in body:
            if ins.op == "CALL":
                tgt = ins.args.split()[0]
                if not tgt.startswith("#"):
                    op_n = tgt.split(".", 1)[1] if "." in tgt else tgt
                    cap_owner = node_caps[0] if node_caps else "#Cap"
                    for cid in node_caps:
                        if cid in cap_map and op_n in cap_map[cid].allow:
                            cap_owner = cid; break
                    key = f"cap::{cap_owner}::{op_n}"
                    if key not in import_func_idx:
                        tidx = intern_type(2, 1)
                        fidx = len(imports)
                        imports.append((f"axiom:{_c_ident(cap_owner)}", op_n, tidx, 2, key))
                        import_func_idx[key] = fidx
                        cap_call_keys.append((key, cap_owner, op_n))

    for n in prog.nodes: _scan_cap_calls(n.body, n.caps)
    for h in prog.holes:
        if h.name in fill_map: _scan_cap_calls(fill_map[h.name].body, h.caps)

    # 2. Assign internal function indices: filled ?holes first, then @nodes
    func_type_indices: List[int] = []
    hole_func_idx: Dict[str, int] = {}
    node_func_idx: Dict[str, int] = {}
    node_param_count: Dict[str, int] = {}
    hole_param_count: Dict[str, int] = {}

    def _count_wasm_params(inputs: List[Tuple[str, str]]) -> int:
        cnt = 0
        for _, pt in inputs:
            if "@cap" in pt or "Str" in pt: continue
            bt = pt.split("<", 1)[0].strip()
            if bt in type_map and type_map[bt].kind in ("UNION", "ENUM"):
                cnt += 2
            else:
                cnt += 1
        return cnt

    ordered_holes = [h for h in prog.holes if h.name in fill_map]
    for h in ordered_holes:
        pc = _count_wasm_params(h.inputs)
        hole_param_count[h.name] = pc
        hole_func_idx[h.name] = len(imports) + len(func_type_indices)
        func_type_indices.append(intern_type(pc, 1))

    for n in prog.nodes:
        pc = _count_wasm_params(n.inputs)
        node_param_count[n.name] = pc
        node_func_idx[n.name] = len(imports) + len(func_type_indices)
        func_type_indices.append(intern_type(pc, 1))

    # 3. Compile a single body into Wasm bytecode
    def _compile_body(
        inputs: List[Tuple[str, str]],
        body: List[Instruction],
        ret_expr: str,
        node_caps: List[str],
        runtime_post_checks: List[str],
        is_entry: bool,
        self_name: str = "",
        out_type: str = "Int64",
        budget: Optional[Dict[str, str]] = None,
        capsule_domain: Optional[str] = None,
    ) -> Tuple[bytes, List[str]]:
        budget = budget or {}
        eff_prof = capsule_domain or prog.profile
        fuel_budget = parse_steps_budget(budget) or 0
        is_fp_node = (eff_prof == "@tensor") or is_tensor_type(out_type)
        dec_scale = 0
        if eff_prof == "@finance":
            for _, _pt in inputs:
                _sc = get_node_decimal_scale(NodeDecl(name=self_name, inputs=[("_", _pt)], out_type=out_type))
                dec_scale = _sc; break
            if dec_scale == 0:
                dec_scale = get_node_decimal_scale(NodeDecl(name=self_name, inputs=[], out_type=out_type))
        dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
        out_bw = systems_bitwidth(out_type) if is_systems_type(out_type) else 64
        out_mask = ((1 << out_bw) - 1) if out_bw < 64 else -1
        pc = _count_wasm_params(inputs)
        b = _WasmBodyBuilder(pc)

        reg_locals: Dict[str, int] = {}
        reg_types: Dict[str, str] = {}
        union_payload_local: Dict[str, int] = {}
        p_idx = 0
        for pn, pt in inputs:
            if "@cap" in pt or "Str" in pt: continue
            bt = pt.split("<", 1)[0].strip()
            if bt in type_map and type_map[bt].kind in ("UNION", "ENUM"):
                reg_locals[pn] = p_idx
                union_payload_local[pn] = p_idx + 1
                reg_types[pn] = bt
                p_idx += 2
            else:
                reg_locals[pn] = p_idx
                reg_types[pn] = bt
                p_idx += 1

        if is_entry:
            # Initialize header & fuel ONLY on top-level entry (HDR_FUEL_BUDGET == 0), never clobbering recursive frames!
            has_self_rec = bool(self_name) and any(i2.op == "CALL" and i2.args.split()[0] == self_name for i2 in body)
            if has_self_rec:
                b.i32_const(0); b.i32_load(HDR_FUEL_BUDGET); b.op(OP_I32_EQZ, "i32.eqz")
                b.if_void()
                b.i32_const(ARENA_BASE); b.global_set(0)
                b.i32_const(0); b.i32_const(AX_TAG_OK); b.i32_store(HDR_TAG)
                b.i32_const(0); b.i32_const(AX_ERR_NONE); b.i32_store(HDR_ERR)
                b.i32_const(0); b.i32_const(0); b.i32_store(HDR_STEPS_EXECUTED)
                b.i32_const(0); b.i32_const(fuel_budget); b.i32_store(HDR_FUEL_BUDGET)
                b.i32_const(0); b.i32_const(fuel_budget); b.i32_store(HDR_FUEL_REM)
                b.i32_const(0); b.i32_const(0); b.i32_store(HDR_TX_COUNT)
                b.end()
            else:
                b.i32_const(ARENA_BASE); b.global_set(0)
                b.i32_const(0); b.i32_const(AX_TAG_OK); b.i32_store(HDR_TAG)
                b.i32_const(0); b.i32_const(AX_ERR_NONE); b.i32_store(HDR_ERR)
                b.i32_const(0); b.i32_const(0); b.i32_store(HDR_STEPS_EXECUTED)
                b.i32_const(0); b.i32_const(fuel_budget); b.i32_store(HDR_FUEL_BUDGET)
                b.i32_const(0); b.i32_const(fuel_budget); b.i32_store(HDR_FUEL_REM)
                b.i32_const(0); b.i32_const(0); b.i32_store(HDR_TX_COUNT)
        for pn, pt in inputs:
            if is_systems_type(pt) and pt.split("<", 1)[0].strip() != "Bytes" and pn in reg_locals:
                pw = systems_bitwidth(pt)
                if pw < 64:
                    b.local_get(reg_locals[pn]); b.i64_const((1 << pw) - 1); b.op(OP_I64_AND, "i64.and"); b.local_set(reg_locals[pn])

        for idx, ins in enumerate(body):
            op, args = ins.op, ins.args.strip()
            dst = b.new_i64()

            if op in ("CONST", "VAL"):
                if is_fp_node:
                    b.emit_expr_f64(args, reg_locals)
                    b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64")
                    b.local_set(dst)
                    b.emit_check_f64_finite_in_local(dst)
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Float64"
                else:
                    b.emit_expr_i64(args, reg_locals, dec_scale=dec_scale, overflow_guard=(eff_prof != "@systems"))
                    if eff_prof == "@systems" and out_bw < 64:
                        b.i64_const(out_mask); b.op(OP_I64_AND, "i64.and")
                    b.local_set(dst)
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = out_type if eff_prof in ("@systems", "@finance") else "Int64"
            elif op in ("BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"):
                parts = [p.strip() for p in args.strip("[]").split(",") if p.strip()]
                lhs_t = reg_types.get(parts[0], out_type)
                bw = systems_bitwidth(lhs_t) if is_systems_type(lhs_t) else out_bw
                mask = (1 << bw) - 1 if bw < 64 else -1
                if op == "BNOT":
                    b.emit_expr_i64(parts[0], reg_locals)
                    b.i64_const(-1); b.op(OP_I64_XOR, "i64.xor")
                elif op in ("BAND", "BOR", "BXOR"):
                    b.emit_expr_i64(parts[0], reg_locals)
                    b.emit_expr_i64(parts[1], reg_locals)
                    b.op({"BAND": OP_I64_AND, "BOR": OP_I64_OR, "BXOR": OP_I64_XOR}[op], f"i64.{op[1:].lower()}")
                else:
                    ta, tb = b.new_i64(), b.new_i64()
                    b.emit_expr_i64(parts[0], reg_locals); b.local_set(ta)
                    b.emit_expr_i64(parts[1], reg_locals); b.local_set(tb)
                    b.local_get(tb); b.i64_const(bw); b.op(OP_I64_GE_U, "i64.ge_u")
                    b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_SHIFT_OOB); b.end()
                    b.local_get(ta)
                    if bw < 64:
                        b.i64_const(mask); b.op(OP_I64_AND, "i64.and")
                    b.local_get(tb)
                    b.op(OP_I64_SHL if op == "SHL" else OP_I64_SHR_U, "i64.shl" if op == "SHL" else "i64.shr_u")
                if bw < 64:
                    b.i64_const(mask); b.op(OP_I64_AND, "i64.and")
                b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = lhs_t if is_systems_type(lhs_t) else out_type
            elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
                parts = [p.strip() for p in args.strip("[]").split(",")]
                ta, tb = b.new_i64(), b.new_i64()
                b.emit_expr_f64(parts[0], reg_locals); b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64"); b.local_set(ta)
                b.emit_expr_f64(parts[1], reg_locals); b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64"); b.local_set(tb)
                if op == "FDIV":
                    b.local_get(tb); b.op(OP_F64_REINTERPRET_I64, "f64.reinterpret_i64"); b.f64_const(0.0); b.op(OP_F64_EQ, "f64.eq")
                    b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_DIV_BY_ZERO); b.end()
                b.local_get(ta); b.op(OP_F64_REINTERPRET_I64, "f64.reinterpret_i64")
                b.local_get(tb); b.op(OP_F64_REINTERPRET_I64, "f64.reinterpret_i64")
                b.op({"FADD": OP_F64_ADD, "FSUB": OP_F64_SUB, "FMUL": OP_F64_MUL, "FDIV": OP_F64_DIV}[op], f"f64.{op[1:].lower()}")
                b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64"); b.local_set(dst)
                b.emit_check_f64_finite_in_local(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Float64"
            elif op == "FCLAMP":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                b.emit_expr_f64(parts[0], reg_locals)
                b.emit_expr_f64(parts[1], reg_locals)
                b.op(OP_F64_MAX, "f64.max")
                b.emit_expr_f64(parts[2], reg_locals)
                b.op(OP_F64_MIN, "f64.min")
                b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64"); b.local_set(dst)
                b.emit_check_f64_finite_in_local(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Float64"
            elif op == "FABS":
                b.emit_expr_f64(args.strip("[]").strip(), reg_locals)
                b.op(OP_F64_ABS, "f64.abs")
                b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64"); b.local_set(dst)
                b.emit_check_f64_finite_in_local(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Float64"
            elif op in ("DADD", "DSUB", "DMUL", "DDIV"):
                parts = [p.strip() for p in args.strip("[]").split(",")]
                ta, tb = b.new_i64(), b.new_i64()
                b.emit_expr_i64(parts[0], reg_locals, dec_scale=dec_scale); b.local_set(ta)
                b.emit_expr_i64(parts[1], reg_locals, dec_scale=dec_scale); b.local_set(tb)
                if op == "DADD":
                    tr = b.new_i64()
                    b.local_get(ta); b.local_get(tb); b.op(OP_I64_ADD, "i64.add"); b.local_set(tr)
                    _wasm_guard_add(b, ta, tb, tr)
                    b.local_get(tr)
                elif op == "DSUB":
                    tr = b.new_i64()
                    b.local_get(ta); b.local_get(tb); b.op(OP_I64_SUB, "i64.sub"); b.local_set(tr)
                    _wasm_guard_sub(b, ta, tb, tr)
                    b.local_get(tr)
                elif op == "DMUL":
                    _wasm_emit_dmul(b, ta, tb, dec_factor)
                else:
                    b.local_get(tb); b.op(OP_I64_EQZ, "i64.eqz")
                    b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_DIV_BY_ZERO); b.end()
                    # Phase 23 (P1-19/P2-08): scaling-overflow guard. The
                    # intermediate a*10^S must fit Int64 (Wasm MVP has no
                    # i128 div); conservatively traps (1, 1005) when it
                    # would overflow even if the final quotient fits.
                    tua = b.new_i64()
                    _wasm_abs_bits(b, ta, tua)
                    b.local_get(ta); b.i64_const(0); b.op(OP_I64_GE_S, "i64.ge_s")
                    b.local_get(tua); b.i64_const(((1 << 63) - 1) // dec_factor); b.op(OP_I64_GT_U, "i64.gt_u")
                    b.op(OP_I32_AND, "i32.and"); _wasm_trap_if(b)
                    b.local_get(ta); b.i64_const(0); b.op(OP_I64_LT_S, "i64.lt_s")
                    b.local_get(tua); b.i64_const((1 << 63) // dec_factor); b.op(OP_I64_GT_U, "i64.gt_u")
                    b.op(OP_I32_AND, "i32.and"); _wasm_trap_if(b)
                    tnum = b.new_i64()
                    b.local_get(ta); b.i64_const(dec_factor); b.op(OP_I64_MUL, "i64.mul"); b.local_set(tnum)
                    b.local_get(tnum); b.i64_const(-(1 << 63)); b.op(OP_I64_EQ, "i64.eq")
                    b.local_get(tb); b.i64_const(-1); b.op(OP_I64_EQ, "i64.eq")
                    b.op(OP_I32_AND, "i32.and"); _wasm_trap_if(b)
                    b.local_get(tnum); b.local_get(tb); b.op(OP_I64_DIV_S, "i64.div_s")
                b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = out_type
            elif op == "LOOP":
                lp = parse_loop_args(args)
                loop_locs = dict(reg_locals)
                state_slots: List[Tuple[str, int]] = []
                for vn, vinit in lp.inits:
                    sl = b.new_i64()
                    if is_fp_node:
                        b.emit_expr_f64(vinit, reg_locals); b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64")
                    else:
                        b.emit_expr_i64(vinit, reg_locals, dec_scale=dec_scale)
                    b.local_set(sl)
                    loop_locs[vn] = sl
                    state_slots.append((vn, sl))
                b.block(); b.loop()
                if is_fp_node:
                    b.emit_cond_f64_i32(lp.cond, loop_locs); b.op(OP_I32_EQZ, "i32.eqz"); b.br_if(1)
                else:
                    b.emit_expr_i64(lp.cond, loop_locs, dec_scale=dec_scale); b.op(OP_I64_EQZ, "i64.eqz"); b.br_if(1)
                b.consume_fuel_or_trap()
                nxt_slots: List[Tuple[int, int]] = []
                for vn, vnext in lp.steps:
                    nl = b.new_i64()
                    if is_fp_node:
                        b.emit_expr_f64(vnext, loop_locs); b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64"); b.local_set(nl)
                        b.emit_check_f64_finite_in_local(nl)
                    else:
                        b.emit_expr_i64(vnext, loop_locs, dec_scale=dec_scale); b.local_set(nl)
                    nxt_slots.append((loop_locs[vn], nl))
                for sl, nl in nxt_slots:
                    b.local_get(nl); b.local_set(sl)
                b.br(0)
                b.end(); b.end()
                if is_fp_node:
                    b.emit_expr_f64(lp.yield_expr, loop_locs); b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64")
                else:
                    b.emit_expr_i64(lp.yield_expr, loop_locs, dec_scale=dec_scale)
                    if eff_prof == "@systems" and out_bw < 64:
                        b.i64_const(out_mask); b.op(OP_I64_AND, "i64.and")
                b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = out_type if eff_prof in ("@systems", "@tensor", "@finance") else "Int64"
            elif op in ("ADD", "SUB", "MUL"):
                parts = [p.strip() for p in args.strip("[]").split(",")]
                _sgn_guard = eff_prof != "@systems"
                ta, tb, tr = b.new_i64(), b.new_i64(), b.new_i64()
                b.emit_expr_i64(parts[0], reg_locals, dec_scale=dec_scale, overflow_guard=_sgn_guard); b.local_set(ta)
                b.emit_expr_i64(parts[1], reg_locals, dec_scale=dec_scale, overflow_guard=_sgn_guard); b.local_set(tb)
                b.local_get(ta); b.local_get(tb)
                b.op({"ADD": OP_I64_ADD, "SUB": OP_I64_SUB, "MUL": OP_I64_MUL}[op], f"i64.{op.lower()}")
                b.local_set(tr)
                if _sgn_guard:
                    if op == "ADD": _wasm_guard_add(b, ta, tb, tr)
                    elif op == "SUB": _wasm_guard_sub(b, ta, tb, tr)
                    else: _wasm_guard_mul(b, ta, tb, tr)
                if eff_prof == "@systems" and out_bw < 64:
                    b.local_get(tr); b.i64_const(out_mask); b.op(OP_I64_AND, "i64.and"); b.local_set(tr)
                b.local_get(tr)
                b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = out_type if eff_prof == "@systems" else "Int64"
            elif op == "DIV":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                ta, tb = b.new_i64(), b.new_i64()
                b.emit_expr_i64(parts[0], reg_locals); b.local_set(ta)
                b.emit_expr_i64(parts[1], reg_locals); b.local_set(tb)
                # Guard tb == 0 -> AX_ERR_DIV_BY_ZERO
                b.local_get(tb); b.op(OP_I64_EQZ, "i64.eqz")
                b.if_void()
                b.i32_const(0); b.i32_const(1); b.i32_store(HDR_TRAP_HAS)
                b.i32_const(0); b.i32_const(idx); b.i32_store(HDR_TRAP_REG)
                b.i32_const(0); b.local_get(ta); b.i64_store(HDR_TRAP_OP0)
                b.i32_const(0); b.local_get(tb); b.i64_store(HDR_TRAP_OP1)
                b.i32_const(0); b.i32_const(1); b.i32_store(HDR_TRAP_OPC)
                b.emit_return_err(AX_TAG_ERR, AX_ERR_DIV_BY_ZERO)
                b.end()
                # Guard INT64_MIN / -1 -> AX_ERR_ARITH_OVERFLOW
                b.local_get(ta); b.i64_const(-(1 << 63)); b.op(OP_I64_EQ, "i64.eq")
                b.local_get(tb); b.i64_const(-1); b.op(OP_I64_EQ, "i64.eq")
                b.op(OP_I32_AND, "i32.and")
                b.if_void()
                b.emit_return_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW)
                b.end()
                b.local_get(ta); b.local_get(tb); b.op(OP_I64_DIV_S, "i64.div_s")
                b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op in ("EQ", "LT", "GT"):
                parts = [p.strip() for p in args.strip("[]").split(",")]
                b.emit_expr_i64(parts[0], reg_locals); b.emit_expr_i64(parts[1], reg_locals)
                b.op({"EQ": OP_I64_EQ, "LT": OP_I64_LT_S, "GT": OP_I64_GT_S}[op], f"i64.{op.lower()}")
                b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "BV_TO_INT":
                b.emit_expr_i64(args.strip("[]").strip(), reg_locals); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "INT_TO_DEC":
                parts_d = [p.strip() for p in args.strip("[]").split(",") if p.strip()]
                sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
                b.emit_expr_i64(parts_d[0], reg_locals); b.i64_const(10 ** sc_d); b.op(OP_I64_MUL, "i64.mul"); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = f"Decimal<{sc_d}>"
            elif op == "STATE_DELTA":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                b.emit_expr_i64(parts[0], reg_locals); b.emit_expr_i64(parts[1], reg_locals)
                b.op(OP_I64_ADD, "i64.add"); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "GUARD":
                cond_s, else_raw = args.split("ELSE", 1)
                cond_s, et = cond_s.strip(), else_raw.strip()
                b.inc_hdr_counter(HDR_GUARD_CHECKS)
                if is_fp_node:
                    b.emit_cond_f64_i32(cond_s, reg_locals); b.op(OP_I32_EQZ, "i32.eqz")
                else:
                    b.emit_expr_i64(cond_s, reg_locals, dec_scale=dec_scale); b.op(OP_I64_EQZ, "i64.eqz")
                b.if_void()
                b.inc_hdr_counter(HDR_GUARD_TRIPS)
                m_ok_ret = re.match(r"^RET\s+(.+)$", et)
                has_self_rec = bool(self_name) and any(i2.op == "CALL" and i2.args.split()[0] == self_name for i2 in body)
                if m_ok_ret and not any(et.startswith(f"RET {kw}") for kw in ("Err", "Rejected", "Escalated")) and (is_fp_node or has_self_rec):
                    rv_raw = m_ok_ret.group(1).strip()
                    if is_fp_node:
                        b.emit_expr_f64(rv_raw, reg_locals); b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64")
                    else:
                        b.emit_expr_i64(rv_raw, reg_locals, dec_scale=dec_scale)
                    b.op(OP_RETURN, "return")
                else:
                    b.i32_const(0); b.i32_const(1); b.i32_store(HDR_TRAP_HAS)
                    b.i32_const(0); b.i32_const(idx); b.i32_store(HDR_TRAP_REG)
                    b.i32_const(0); b.i32_const(2); b.i32_store(HDR_TRAP_OPC)
                    b.emit_return_err(AX_TAG_REJECTED, AX_ERR_GUARD_FAILED, lambda _idx=idx: b.i64_const(_idx))
                b.end()
                b.i64_const(1); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "GATE":
                src_r = args.split()[0]
                src_loc = reg_locals[src_r]
                ri = args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip().strip("()") if ("REQUIRE" in args and "ELSE" in args) else ""
                b.inc_hdr_counter(HDR_GATE_CHECKS)
                ge = {**reg_locals, "OUT": src_loc, "val": src_loc, "risk": src_loc}
                for atom in re.split(r"\bAND\b", ri):
                    a = atom.strip()
                    if not a or "Conf" in a: continue
                    b.emit_expr_i64(a, ge)
                    b.op(OP_I64_EQZ, "i64.eqz")
                    b.if_void()
                    b.inc_hdr_counter(HDR_GATE_TRIPS)
                    b.emit_return_err(AX_TAG_REJECTED, AX_ERR_GATE_VERIFY_FAILED, lambda _sl=src_loc: b.local_get(_sl))
                    b.end()
                b.local_get(src_loc); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "CONSTRUCT":
                m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$", args)
                m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", args)
                m_fill = re.match(r"Fill\s*\[\s*([^,]+)\s*,\s*([^\]]+)\s*\]", args)
                if m_u:
                    tname, vname = m_u.group(1), m_u.group(2)
                    td = type_map[tname]
                    v_idx = next(i for i, (vn, _) in enumerate(td.variants) if vn == vname)
                    b.i64_const(v_idx); b.local_set(dst)
                    pay_loc = b.new_i64()
                    if m_u.group(3) and m_u.group(3).strip():
                        b.emit_expr_i64(m_u.group(3), reg_locals)
                    else:
                        b.i64_const(0)
                    b.local_set(pay_loc)
                    reg_locals[ins.reg] = dst; union_payload_local[ins.reg] = pay_loc; reg_types[ins.reg] = tname
                elif m_rec:
                    tname, inner_f = m_rec.group(1), m_rec.group(2).strip()
                    td = type_map[tname]
                    fvals = {kv.split(":", 1)[0].strip(): kv.split(":", 1)[1].strip() for kv in inner_f.split(",") if ":" in kv}
                    n_fields = len(td.fields)
                    b.i32_const(n_fields * 8); b.local_set(b.s32(0))
                    b.emit_arena_alloc_bytes_in_s0()  # ptr in s32(1)
                    for fi, (fn, _) in enumerate(td.fields):
                        b.local_get(b.s32(1))
                        b.emit_expr_i64(fvals[fn], reg_locals)
                        b.i64_store(fi * 8)
                    b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.local_set(dst)
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = tname
                elif args.startswith("Map["):
                    inner = args[args.find("[") + 1 : args.rfind("]")]
                    pairs = [kv.strip() for kv in inner.split(",") if ":" in kv]
                    cap_m = max(8, len(pairs) * 2)
                    b.i32_const(16 + cap_m * 16); b.local_set(b.s32(0)); b.emit_arena_alloc_bytes_in_s0()
                    b.local_get(b.s32(1)); b.i64_const(len(pairs)); b.i64_store(0)
                    b.local_get(b.s32(1)); b.i64_const(cap_m); b.i64_store(8)
                    for pi, kv in enumerate(pairs):
                        mk, mv = kv.split(":", 1)
                        b.local_get(b.s32(1)); b.emit_expr_i64(mk.strip(), reg_locals); b.i64_store(16 + pi * 16)
                        b.local_get(b.s32(1)); b.emit_expr_i64(mv.strip(), reg_locals); b.i64_store(16 + pi * 16 + 8)
                    b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.local_set(dst)
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Map"
                elif m_fill:
                    # Slice handle = (len << 32) | ptr
                    t_len, t_fv = b.new_i64(), b.new_i64()
                    b.emit_expr_i64(m_fill.group(1), reg_locals); b.local_set(t_len)
                    b.emit_expr_i64(m_fill.group(2), reg_locals); b.local_set(t_fv)
                    # Reject negative length cleanly
                    b.local_get(t_len); b.i64_const(0); b.op(OP_I64_LT_S, "i64.lt_s")
                    b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED); b.end()
                    b.local_get(t_len); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_tee(b.s32(3))
                    b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.local_set(b.s32(0))
                    b.emit_arena_alloc_bytes_in_s0()  # ptr in s32(1)
                    # Loop s4 = 0 .. s3-1 storing t_fv at s1 + s4*8
                    b.i32_const(0); b.local_set(b.s32(4))
                    b.block(); b.loop()
                    b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                    b.local_get(b.s32(1)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.local_get(t_fv); b.i64_store(0)
                    b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                    b.br(0); b.end(); b.end()
                    # Pack handle: (len << 32) | ptr
                    b.local_get(t_len); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
                    b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                    b.op(OP_I64_OR, "i64.or"); b.local_set(dst)
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Slice"
                else:
                    is_bytes_c = args.startswith("Bytes[")
                    inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else args
                    elems = [e.strip() for e in inner.split(",") if e.strip()]
                    b.i32_const(len(elems) * 8); b.local_set(b.s32(0))
                    b.emit_arena_alloc_bytes_in_s0()
                    for ei, el in enumerate(elems):
                        b.local_get(b.s32(1))
                        b.emit_expr_i64(el, reg_locals)
                        if is_bytes_c:
                            b.i64_const(0xFF); b.op(OP_I64_AND, "i64.and")
                        b.i64_store(ei * 8)
                    b.i64_const(len(elems) << 32)
                    b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                    b.op(OP_I64_OR, "i64.or"); b.local_set(dst)
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Slice"
            elif op == "PROJECT":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                src_r = parts[0]; src_t = reg_types.get(src_r, "")
                proj_out_t = "Int64"
                if src_t in type_map and type_map[src_t].kind == "RECORD":
                    fi = next(i for i, (fn, _) in enumerate(type_map[src_t].fields) if fn == parts[1])
                    proj_out_t = type_map[src_t].fields[fi][1].split("<", 1)[0].strip()
                    b.local_get(reg_locals[src_r]); b.op(OP_I32_WRAP_I64, "i32.wrap_i64")
                    b.i64_load(fi * 8); b.local_set(dst)
                else:
                    # Slice element projection: unpack ptr = handle & 0xffffffff, len = handle >> 32
                    b.local_get(reg_locals[src_r]); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(1))
                    b.emit_expr_i64(parts[1], reg_locals); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(2))
                    b.local_get(b.s32(1)); b.local_get(b.s32(2)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.i64_load(0); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = proj_out_t
            elif op == "UPDATE_LINEAR":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                src_loc = reg_locals[parts[0]]
                t_idx, t_val = b.new_i64(), b.new_i64()
                b.emit_expr_i64(parts[1], reg_locals); b.local_set(t_idx)
                b.emit_expr_i64(parts[2], reg_locals); b.local_set(t_val)
                # Always CoW-safe copy in Wasm linear Arena so earlier live slices remain immutable
                b.local_get(src_loc); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(5))  # src_ptr
                b.local_get(src_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(3))  # len
                b.local_get(b.s32(3)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.local_set(b.s32(0))
                b.emit_arena_alloc_bytes_in_s0()  # dst_ptr in s32(1)
                b.i32_const(0); b.local_set(b.s32(4))
                b.block(); b.loop()
                b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                b.local_get(b.s32(1)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.local_get(b.s32(5)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.i64_load(0); b.i64_store(0)
                b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                b.br(0); b.end(); b.end()
                # Write updated index if in bounds
                b.local_get(t_idx); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_tee(b.s32(4))
                b.i32_const(0); b.op(OP_I32_GE_S, "i32.ge_s")
                b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_LT_S, "i32.lt_s")
                b.op(OP_I32_AND, "i32.and")
                b.if_void()
                b.local_get(b.s32(1)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.local_get(t_val); b.i64_store(0)
                b.end()
                b.local_get(b.s32(3)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
                b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                b.op(OP_I64_OR, "i64.or"); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Slice"
            elif op in ("MAP", "PAR_MAP"):
                # PHASE13_WASM_HIGHER_ORDER
                parts = [p.strip() for p in args.strip("[]").split(",")]
                src_loc = reg_locals[parts[0]]
                if len(parts) >= 2 and parts[1].startswith("#") and parts[1] in node_func_idx:
                    b.local_get(src_loc); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(5))
                    b.local_get(src_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(3))
                    b.local_get(b.s32(3)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.local_set(b.s32(0))
                    b.emit_arena_alloc_bytes_in_s0()
                    b.i32_const(0); b.local_set(b.s32(4))
                    b.block(); b.loop()
                    b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                    b.local_get(b.s32(1)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.local_get(b.s32(5)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.i64_load(0); b.call(node_func_idx[parts[1]], f"ho:{parts[1]}")
                    b.i64_store(0)
                    b.i32_const(0); b.i32_load(HDR_TAG); b.if_void(); b.i64_const(0); b.op(OP_RETURN, "return"); b.end()
                    b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                    b.br(0); b.end(); b.end()
                    b.local_get(b.s32(3)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
                    b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.op(OP_I64_OR, "i64.or"); b.local_set(dst)
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Slice"
                    continue
                t_sc, t_bi = b.new_i64(), b.new_i64()
                if len(parts) > 1: b.emit_expr_i64(parts[1], reg_locals)
                else: b.i64_const(1)
                b.local_set(t_sc)
                if len(parts) > 2: b.emit_expr_i64(parts[2], reg_locals)
                else: b.i64_const(0)
                b.local_set(t_bi)
                b.local_get(src_loc); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(5))
                b.local_get(src_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(3))
                b.local_get(b.s32(3)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.local_set(b.s32(0))
                b.emit_arena_alloc_bytes_in_s0()
                b.i32_const(0); b.local_set(b.s32(4))
                b.block(); b.loop()
                b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                b.local_get(b.s32(1)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.local_get(b.s32(5)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.i64_load(0); b.local_get(t_sc); b.op(OP_I64_MUL, "i64.mul"); b.local_get(t_bi); b.op(OP_I64_ADD, "i64.add")
                b.i64_store(0)
                b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                b.br(0); b.end(); b.end()
                b.local_get(b.s32(3)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
                b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                b.op(OP_I64_OR, "i64.or"); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Slice"
            elif op == "FILTER":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                src_loc = reg_locals[parts[0]]
                if len(parts) >= 2 and parts[1].startswith("#") and parts[1] in node_func_idx:
                    t_el = b.new_i64()
                    b.local_get(src_loc); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(5))
                    b.local_get(src_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(3))
                    b.local_get(b.s32(3)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.local_set(b.s32(0))
                    b.emit_arena_alloc_bytes_in_s0()
                    b.i32_const(0); b.local_set(b.s32(4)); b.i32_const(0); b.local_set(b.s32(6))
                    b.block(); b.loop()
                    b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                    b.local_get(b.s32(5)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.i64_load(0); b.local_tee(t_el); b.call(node_func_idx[parts[1]], f"ho:{parts[1]}")
                    b.i64_const(0); b.op(OP_I64_NE, "i64.ne")
                    b.if_void()
                    b.local_get(b.s32(1)); b.local_get(b.s32(6)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.local_get(t_el); b.i64_store(0)
                    b.local_get(b.s32(6)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(6))
                    b.end()
                    b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                    b.br(0); b.end(); b.end()
                    b.local_get(b.s32(6)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
                    b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.op(OP_I64_OR, "i64.or"); b.local_set(dst)
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Slice"
                    continue
                t_th, t_el = b.new_i64(), b.new_i64()
                b.emit_expr_i64(parts[1], reg_locals); b.local_set(t_th)
                b.local_get(src_loc); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(5))
                b.local_get(src_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(3))
                b.local_get(b.s32(3)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.local_set(b.s32(0))
                b.emit_arena_alloc_bytes_in_s0()
                b.i32_const(0); b.local_set(b.s32(4))  # read idx
                b.i32_const(0); b.local_set(b.s32(6))  # write count
                b.block(); b.loop()
                b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                b.local_get(b.s32(5)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.i64_load(0); b.local_tee(t_el)
                b.local_get(t_th); b.op(OP_I64_GT_S, "i64.gt_s")
                b.if_void()
                b.local_get(b.s32(1)); b.local_get(b.s32(6)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.local_get(t_el); b.i64_store(0)
                b.local_get(b.s32(6)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(6))
                b.end()
                b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                b.br(0); b.end(); b.end()
                b.local_get(b.s32(6)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
                b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                b.op(OP_I64_OR, "i64.or"); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Slice"
            elif op == "FOLD":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                src_loc = reg_locals[parts[0]]
                if len(parts) >= 3 and parts[2].startswith("#") and parts[2] in node_func_idx:
                    b.emit_expr_i64(parts[1], reg_locals); b.local_set(dst)
                    b.local_get(src_loc); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(5))
                    b.local_get(src_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(3))
                    b.i32_const(0); b.local_set(b.s32(4))
                    b.block(); b.loop()
                    b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                    b.local_get(dst)
                    b.local_get(b.s32(5)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.i64_load(0); b.call(node_func_idx[parts[2]], f"ho:{parts[2]}"); b.local_set(dst)
                    b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                    b.br(0); b.end(); b.end()
                    reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
                    continue
                if len(parts) > 1: b.emit_expr_i64(parts[1], reg_locals)
                else: b.i64_const(0)
                b.local_set(dst)
                b.local_get(src_loc); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(5))
                b.local_get(src_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(3))
                b.i32_const(0); b.local_set(b.s32(4))
                b.block(); b.loop()
                b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                b.local_get(dst)
                b.local_get(b.s32(5)); b.local_get(b.s32(4)); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.i64_load(0); b.op(OP_I64_ADD, "i64.add"); b.local_set(dst)
                b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                b.br(0); b.end(); b.end()
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "LEN":
                tgt_l = args.strip("[]").strip()
                if tgt_l.startswith('"') and tgt_l.endswith('"'):
                    b.i64_const(len(tgt_l[1:-1].encode("utf-8"))); b.local_set(dst)
                elif reg_types.get(tgt_l) == "Map":
                    b.local_get(reg_locals[tgt_l]); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.i64_load(0); b.local_set(dst)
                else:
                    b.local_get(reg_locals[tgt_l]); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "FIND":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                if reg_types.get(parts[0]) == "Map":
                    t_k = b.new_i64(); b.emit_expr_i64(parts[1], reg_locals); b.local_set(t_k)
                    b.i64_const(-1); b.local_set(dst)
                    b.local_get(reg_locals[parts[0]]); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_tee(b.s32(5))
                    b.i64_load(0); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(3))
                    b.i32_const(0); b.local_set(b.s32(4))
                    b.block(); b.loop()
                    b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                    b.local_get(b.s32(5)); b.i32_const(16); b.op(OP_I32_ADD, "i32.add")
                    b.local_get(b.s32(4)); b.i32_const(16); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.local_tee(b.s32(6)); b.i64_load(0); b.local_get(t_k); b.op(OP_I64_EQ, "i64.eq")
                    b.if_void(); b.local_get(b.s32(6)); b.i64_load(8); b.local_set(dst); b.br(2); b.end()
                    b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                    b.br(0); b.end(); b.end()
                else:
                    b.i64_const(-1); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "MATCH":
                tgt_r, arms = parse_match_arms(args)
                tgt_t = reg_types.get(tgt_r, "")
                tag_loc = reg_locals[tgt_r]
                pay_loc = union_payload_local.get(tgt_r, tag_loc)
                if arms and tgt_t in type_map and type_map[tgt_t].kind in ("UNION", "ENUM"):
                    td = type_map[tgt_t]
                    v_idx_map = {vn: i for i, (vn, _) in enumerate(td.variants)}
                    b.i64_const(0); b.local_set(dst)
                    for pat, bv, aexpr in arms:
                        ae = dict(reg_locals)
                        if bv: ae[bv] = pay_loc
                        if pat == "_":
                            b.emit_expr_i64(aexpr, ae); b.local_set(dst)
                        else:
                            b.local_get(tag_loc); b.i64_const(v_idx_map[pat]); b.op(OP_I64_EQ, "i64.eq")
                            b.if_void()
                            b.emit_expr_i64(aexpr, ae); b.local_set(dst)
                            b.end()
                else:
                    b.emit_expr_i64(tgt_r, reg_locals); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "SPAWN":
                tgt = args.split()[0]
                inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
                al = [x.strip() for x in inner.split(",") if x.strip()]
                b.inc_hdr_counter(HDR_TASKS_SPAWNED)
                for a in al:
                    b.emit_expr_i64(a, reg_locals, dec_scale=dec_scale)
                b.call(node_func_idx[tgt], f"spawn:{tgt}")
                b.local_set(dst)
                # Save child's error tag/code in a dedicated local pair so parent sees it at AWAIT!
                t_err_loc = b.new_i64()
                b.i32_const(0); b.i32_load(HDR_TAG); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                b.i64_const(32); b.op(OP_I64_SHL, "i64.shl")
                b.i32_const(0); b.i32_load(HDR_ERR); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u")
                b.op(OP_I64_OR, "i64.or"); b.local_set(t_err_loc)
                # Restore parent header tag to OK until AWAIT inspects child status
                b.i32_const(0); b.i32_const(AX_TAG_OK); b.i32_store(HDR_TAG)
                b.i32_const(0); b.i32_const(AX_ERR_NONE); b.i32_store(HDR_ERR)
                reg_locals[ins.reg] = dst; union_payload_local[ins.reg] = t_err_loc; reg_types[ins.reg] = "Task"
            elif op == "AWAIT":
                t_ref = args.strip("[]").strip()
                b.inc_hdr_counter(HDR_TASKS_AWAITED)
                t_err_loc = union_payload_local[t_ref]
                b.local_get(t_err_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64")
                b.if_void()
                b.i32_const(0); b.local_get(t_err_loc); b.i64_const(32); b.op(OP_I64_SHR_U, "i64.shr_u"); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.i32_store(HDR_TAG)
                b.i32_const(0); b.local_get(t_err_loc); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.i32_store(HDR_ERR)
                b.i64_const(0); b.op(OP_RETURN, "return")
                b.end()
                b.local_get(reg_locals[t_ref]); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "CHAN_NEW":
                t_cap = b.new_i64()
                b.emit_expr_i64(args.strip("[]").strip(), reg_locals); b.local_set(t_cap)
                b.local_get(t_cap); b.i64_const(1); b.op(OP_I64_LT_S, "i64.lt_s")
                b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED); b.end()
                # Allocate 32-byte header [cap, head, tail, count] + cap*8 bytes data
                b.local_get(t_cap); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul")
                b.i32_const(32); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(0))
                b.emit_arena_alloc_bytes_in_s0()  # ptr in s32(1)
                b.local_get(b.s32(1)); b.local_get(t_cap); b.i64_store(0)   # cap
                b.local_get(b.s32(1)); b.i64_const(0); b.i64_store(8)       # head
                b.local_get(b.s32(1)); b.i64_const(0); b.i64_store(16)      # tail
                b.local_get(b.s32(1)); b.i64_const(0); b.i64_store(24)      # count
                b.local_get(b.s32(1)); b.op(OP_I64_EXTEND_I32_U, "i64.extend_i32_u"); b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Stream"
            elif op == "SEND":
                parts = [p.strip() for p in args.strip("[]").split(",")]
                t_val = b.new_i64()
                b.emit_expr_i64(parts[1], reg_locals, dec_scale=dec_scale); b.local_set(t_val)
                b.local_get(reg_locals[parts[0]]); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(1))  # st_ptr
                # Check count >= cap -> AX_ERR_BACKPRESSURE
                b.local_get(b.s32(1)); b.i64_load(24)  # count
                b.local_get(b.s32(1)); b.i64_load(0)   # cap
                b.op(OP_I64_GE_S, "i64.ge_s")
                b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_BACKPRESSURE); b.end()
                # Write data[tail] = t_val
                b.local_get(b.s32(1)); b.i32_const(32); b.op(OP_I32_ADD, "i32.add")
                b.local_get(b.s32(1)); b.i64_load(16); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul")
                b.op(OP_I32_ADD, "i32.add")
                b.local_get(t_val); b.i64_store(0)
                # tail = (tail + 1 == cap) ? 0 : tail + 1
                t_nt = b.new_i64()
                b.local_get(b.s32(1)); b.i64_load(16); b.i64_const(1); b.op(OP_I64_ADD, "i64.add"); b.local_tee(t_nt)
                b.local_get(b.s32(1)); b.i64_load(0); b.op(OP_I64_EQ, "i64.eq")
                b.if_void(); b.i64_const(0); b.local_set(t_nt); b.end()
                b.local_get(b.s32(1)); b.local_get(t_nt); b.i64_store(16)
                # count = count + 1 -> dst
                b.local_get(b.s32(1)); b.i64_load(24); b.i64_const(1); b.op(OP_I64_ADD, "i64.add"); b.local_tee(dst)
                b.local_set(t_val)
                b.local_get(b.s32(1)); b.local_get(t_val); b.i64_store(24)
                b.inc_hdr_counter(HDR_STREAM_SENDS)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "RECV":
                b.local_get(reg_locals[args.strip("[]").strip()]); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.local_set(b.s32(1))
                # Check count == 0 -> AX_ERR_STREAM_EMPTY
                b.local_get(b.s32(1)); b.i64_load(24); b.op(OP_I64_EQZ, "i64.eqz")
                b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_STREAM_EMPTY); b.end()
                # Read data[head] -> dst
                b.local_get(b.s32(1)); b.i32_const(32); b.op(OP_I32_ADD, "i32.add")
                b.local_get(b.s32(1)); b.i64_load(8); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul")
                b.op(OP_I32_ADD, "i32.add")
                b.i64_load(0); b.local_set(dst)
                # head = (head + 1 == cap) ? 0 : head + 1
                t_nh = b.new_i64()
                b.local_get(b.s32(1)); b.i64_load(8); b.i64_const(1); b.op(OP_I64_ADD, "i64.add"); b.local_tee(t_nh)
                b.local_get(b.s32(1)); b.i64_load(0); b.op(OP_I64_EQ, "i64.eq")
                b.if_void(); b.i64_const(0); b.local_set(t_nh); b.end()
                b.local_get(b.s32(1)); b.local_get(t_nh); b.i64_store(8)
                # count = count - 1
                b.local_get(b.s32(1))
                b.local_get(b.s32(1)); b.i64_load(24); b.i64_const(1); b.op(OP_I64_SUB, "i64.sub")
                b.i64_store(24)
                b.inc_hdr_counter(HDR_STREAM_RECVS)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op in ("PERSIST_LOAD", "PERSIST_STORE", "PERSIST_DELTA"):
                parts = [p.strip() for p in args.strip("[]").split(",")]
                t_sl = b.new_i64()
                b.emit_expr_i64(parts[0], reg_locals); b.local_set(t_sl)
                # Bounds check: slot < 0 || slot >= persist_slots -> AX_ERR_PERSIST_OOB
                b.local_get(t_sl); b.i64_const(0); b.op(OP_I64_LT_S, "i64.lt_s")
                b.local_get(t_sl); b.i64_const(persist_slots); b.op(OP_I64_GE_S, "i64.ge_s")
                b.op(OP_I32_OR, "i32.or")
                b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_PERSIST_OOB); b.end()

                def _emit_wasm_persist_read_into(target_loc: int) -> None:
                    # Default: read from persist_base + slot*8
                    b.i32_const(persist_base)
                    b.local_get(t_sl); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul")
                    b.op(OP_I32_ADD, "i32.add"); b.i64_load(0); b.local_set(target_loc)
                    # Scan tx_log [0 .. HDR_TX_COUNT-1] forward so latest write wins (read-your-own-writes)!
                    b.i32_const(0); b.local_set(b.s32(4))
                    b.i32_const(0); b.i32_load(HDR_TX_COUNT); b.local_set(b.s32(3))
                    b.block(); b.loop()
                    b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                    b.i32_const(tx_log_base); b.local_get(b.s32(4)); b.i32_const(16); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.local_tee(b.s32(5)); b.i64_load(0); b.local_get(t_sl); b.op(OP_I64_EQ, "i64.eq")
                    b.if_void()
                    b.local_get(b.s32(5)); b.i64_load(8); b.local_set(target_loc)
                    b.end()
                    b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                    b.br(0); b.end(); b.end()

                def _emit_wasm_persist_stage(val_loc: int) -> None:
                    b.i32_const(0); b.i32_load(HDR_TX_COUNT); b.local_tee(b.s32(3))
                    b.i32_const(WASM_TX_MAX_WRITES); b.op(OP_I32_GE_S, "i32.ge_s")
                    b.if_void(); b.emit_return_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED); b.end()
                    b.i32_const(tx_log_base); b.local_get(b.s32(3)); b.i32_const(16); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                    b.local_tee(b.s32(5)); b.local_get(t_sl); b.i64_store(0)
                    b.local_get(b.s32(5)); b.local_get(val_loc); b.i64_store(8)
                    b.inc_hdr_counter(HDR_TX_COUNT)

                if op == "PERSIST_LOAD":
                    _emit_wasm_persist_read_into(dst)
                elif op == "PERSIST_STORE":
                    b.emit_expr_i64(parts[1], reg_locals, dec_scale=dec_scale); b.local_set(dst)
                    _emit_wasm_persist_stage(dst)
                else:
                    t_cur = b.new_i64()
                    _emit_wasm_persist_read_into(t_cur)
                    b.local_get(t_cur)
                    b.emit_expr_i64(parts[1], reg_locals, dec_scale=dec_scale)
                    b.op(OP_I64_ADD, "i64.add"); b.local_set(dst)
                    _emit_wasm_persist_stage(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "HOLE":
                h_name = args.split()[0]
                inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
                for a in [x.strip() for x in inner.split(",") if x.strip()]:
                    b.emit_expr_i64(a, reg_locals)
                b.call(hole_func_idx[h_name], h_name)
                b.local_set(dst)
                # Propagate error if callee set HDR_TAG != 0
                b.i32_const(0); b.i32_load(HDR_TAG)
                b.if_void(); b.i64_const(0); b.op(OP_RETURN, "return"); b.end()
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "INFER":
                inf_n = args.split()[0]
                b.i64_const(0)
                b.call(import_func_idx[inf_n], inf_n)
                b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"
            elif op == "CALL":
                tgt = args.split()[0]
                inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
                al = [x.strip() for x in inner.split(",") if x.strip()]
                if tgt in extern_map:
                    b.inc_hdr_counter(HDR_EXTERN_CALLS)
                    for a in al:
                        b.emit_expr_i64(a, reg_locals)
                    b.call(import_func_idx[tgt], f"extern:{extern_map[tgt].symbol}")
                    b.local_set(dst)
                    # Check if host extern flagged error in HDR_TAG
                    b.i32_const(0); b.i32_load(HDR_TAG)
                    b.if_void(); b.i64_const(0); b.op(OP_RETURN, "return"); b.end()
                elif tgt in node_map:
                    if tgt == self_name:
                        b.consume_fuel_or_trap()
                    for a in al:
                        if a in union_payload_local:
                            b.local_get(reg_locals[a]); b.local_get(union_payload_local[a])
                        else:
                            b.emit_expr_i64(a, reg_locals, dec_scale=dec_scale)
                    b.call(node_func_idx[tgt], tgt)
                    b.local_set(dst)
                    b.i32_const(0); b.i32_load(HDR_TAG)
                    b.if_void(); b.i64_const(0); b.op(OP_RETURN, "return"); b.end()
                else:
                    op_n = tgt.split(".", 1)[1] if "." in tgt else tgt
                    cap_owner = node_caps[0] if node_caps else "#Cap"
                    for cid in node_caps:
                        if cid in cap_map and op_n in cap_map[cid].allow:
                            cap_owner = cid; break
                    key = f"cap::{cap_owner}::{op_n}"
                    if len(al) >= 1: b.emit_expr_i64(al[0], reg_locals)
                    else: b.i64_const(0)
                    if len(al) >= 2: b.emit_expr_i64(al[1], reg_locals)
                    else: b.i64_const(0)
                    b.call(import_func_idx[key], key)
                    b.local_set(dst)
                reg_locals[ins.reg] = dst; reg_types[ins.reg] = "Int64"

        # RET handling
        m_wrap = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", ret_expr.strip())
        ret_loc = b.new_i64()
        if m_wrap:
            tl = m_wrap.group(1)
            b.emit_expr_i64(m_wrap.group(2), reg_locals)
            b.local_set(ret_loc)
            if tl in ("Err", "Rejected", "Escalated"):
                tc = AX_TAG_REJECTED if tl == "Rejected" else (AX_TAG_ESCALATED if tl == "Escalated" else AX_TAG_ERR)
                b.emit_return_err(tc, AX_ERR_GUARD_FAILED, lambda: b.local_get(ret_loc))
        else:
            if is_fp_node:
                b.emit_expr_f64(ret_expr, reg_locals)
                b.op(OP_I64_REINTERPRET_F64, "i64.reinterpret_f64")
                b.local_set(ret_loc)
                b.emit_check_f64_finite_in_local(ret_loc)
            else:
                b.emit_expr_i64(ret_expr, reg_locals, dec_scale=dec_scale)
                if eff_prof == "@systems" and out_bw < 64:
                    b.i64_const(out_mask); b.op(OP_I64_AND, "i64.and")
                b.local_set(ret_loc)

        # Runtime POST checks for TIER: RUNTIME_CHECKED
        for p_raw in runtime_post_checks:
            ov, prop = "OUT", p_raw.strip()
            if "=>" in prop:
                lh, rh = prop.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
                if mb: ov = mb.group(1)
                prop = rh.strip()
            b.emit_expr_i64(prop, {**reg_locals, "OUT": ret_loc, ov: ret_loc})
            b.op(OP_I64_EQZ, "i64.eqz")
            b.if_void()
            b.emit_return_err(AX_TAG_ERR, AX_ERR_POST_VIOLATED, lambda: b.local_get(ret_loc))
            b.end()

        if is_entry:
            if persist_slots > 0:
                b.i32_const(0); b.i32_load(HDR_TX_COUNT); b.local_tee(b.s32(3))
                b.if_void()
                b.i32_const(0); b.local_set(b.s32(4))
                b.block(); b.loop()
                b.local_get(b.s32(4)); b.local_get(b.s32(3)); b.op(OP_I32_GE_S, "i32.ge_s"); b.br_if(1)
                b.i32_const(tx_log_base); b.local_get(b.s32(4)); b.i32_const(16); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.local_set(b.s32(5))
                b.i32_const(persist_base); b.local_get(b.s32(5)); b.i64_load(0); b.op(OP_I32_WRAP_I64, "i32.wrap_i64"); b.i32_const(8); b.op(OP_I32_MUL, "i32.mul"); b.op(OP_I32_ADD, "i32.add")
                b.local_get(b.s32(5)); b.i64_load(8); b.i64_store(0)
                b.local_get(b.s32(4)); b.i32_const(1); b.op(OP_I32_ADD, "i32.add"); b.local_set(b.s32(4))
                b.br(0); b.end(); b.end()
                b.i32_const(0); b.i32_const(0); b.i32_store(HDR_TX_COUNT)
                b.inc_hdr_counter(HDR_TX_COMMITS)
                b.end()
            b.i32_const(0); b.local_get(ret_loc); b.i64_store(HDR_VAL)
        b.local_get(ret_loc)
        return b.finalize_body(), b.wat

    code_bodies: List[bytes] = []
    wat_funcs: List[str] = []
    for h in ordered_holes:
        fl = fill_map[h.name]
        cb, wl = _compile_body(
            h.inputs, fl.body, fl.ret_expr, h.caps,
            list(h.spec.post) if h.proof_tier == DeclaredTier.RUNTIME_CHECKED else [],
            is_entry=False,
            self_name=h.name,
            out_type=h.out_type,
            budget=h.budget,
        )
        code_bodies.append(cb)
        ps = " ".join("(param i64)" for _ in range(hole_param_count[h.name]))
        wat_funcs.append(f"  (func ${ _c_ident(h.name) } {ps} (result i64)\n" + "\n".join(wl) + "\n  )")

    for n in prog.nodes:
        cb, wl = _compile_body(
            n.inputs, n.body, n.ret_expr, n.caps,
            list(n.spec.post) if n.proof_tier == DeclaredTier.RUNTIME_CHECKED else [],
            is_entry=True,
            self_name=n.name,
            out_type=n.out_type,
            budget=n.budget,
            capsule_domain=effective_domain(n, prog.profile),
        )
        code_bodies.append(cb)
        ps = " ".join("(param i64)" for _ in range(node_param_count[n.name]))
        wat_funcs.append(f'  (func (export "{_c_ident(n.name)}") {ps} (result i64)\n' + "\n".join(wl) + "\n  )")

    # 4. Assemble standard W3C WebAssembly 1.0 Binary
    wasm = bytearray(b"\x00asm\x01\x00\x00\x00")

    # Section 1: Type
    sec1 = bytearray(encode_uleb128(len(type_sigs)))
    for n_p, n_r in type_sigs:
        sec1.append(0x60)
        sec1.extend(encode_uleb128(n_p))
        sec1.extend(bytes([VAL_I64] * n_p))
        sec1.extend(encode_uleb128(n_r))
        sec1.extend(bytes([VAL_I64] * n_r))
    wasm.extend(encode_section(1, bytes(sec1)))

    # Section 2: Import (only if non-empty)
    if imports:
        sec2 = bytearray(encode_uleb128(len(imports)))
        for mod_n, fld_n, tidx, _, _ in imports:
            sec2.extend(encode_str(mod_n))
            sec2.extend(encode_str(fld_n))
            sec2.append(0x00)  # import kind: func
            sec2.extend(encode_uleb128(tidx))
        wasm.extend(encode_section(2, bytes(sec2)))

    # Section 3: Function
    sec3 = bytearray(encode_uleb128(len(func_type_indices)))
    for tidx in func_type_indices:
        sec3.extend(encode_uleb128(tidx))
    wasm.extend(encode_section(3, bytes(sec3)))

    # Section 5: Memory (1..mem_pages, bounded!)
    sec5 = bytearray(encode_uleb128(1))
    sec5.append(0x01)  # limits with min and max
    sec5.extend(encode_uleb128(mem_pages))
    sec5.extend(encode_uleb128(mem_pages))
    wasm.extend(encode_section(5, bytes(sec5)))

    # Section 6: Global (global 0 = mut i32 arena_ptr = 64, global 1 = const i32 arena_cap)
    sec6 = bytearray(encode_uleb128(2))
    sec6.extend([VAL_I32, 0x01, OP_I32_CONST]); sec6.extend(encode_sleb128(ARENA_BASE)); sec6.append(OP_END)
    sec6.extend([VAL_I32, 0x00, OP_I32_CONST]); sec6.extend(encode_sleb128(arena_cap)); sec6.append(OP_END)
    wasm.extend(encode_section(6, bytes(sec6)))

    # Section 7: Export (`memory` + every `@node`)
    exports_list: List[str] = ["memory"] + [_c_ident(n.name) for n in prog.nodes]
    sec7 = bytearray(encode_uleb128(len(exports_list)))
    sec7.extend(encode_str("memory")); sec7.append(0x02); sec7.extend(encode_uleb128(0))
    for n in prog.nodes:
        sec7.extend(encode_str(_c_ident(n.name)))
        sec7.append(0x00)  # func export
        sec7.extend(encode_uleb128(node_func_idx[n.name]))
    wasm.extend(encode_section(7, bytes(sec7)))

    # Section 10: Code
    sec10 = bytearray(encode_uleb128(len(code_bodies)))
    for cb in code_bodies:
        sec10.extend(cb)
    wasm.extend(encode_section(10, bytes(sec10)))

    wasm_bytes = bytes(wasm)

    # Assemble WAT
    wat_hdr = ["(module ;; AXIOM-0 W3C WebAssembly 1.0 Module (v1.0.0)"]
    for mod_n, fld_n, _, argc, _ in imports:
        ps = " ".join("(param i64)" for _ in range(argc))
        wat_hdr.append(f'  (import "{mod_n}" "{fld_n}" (func {ps} (result i64)))')
    wat_hdr.append(f'  (memory (export "memory") {mem_pages} {mem_pages})')
    wat_hdr.append(f"  (global $arena_ptr (mut i32) (i32.const {ARENA_BASE}))")
    wat_hdr.append(f"  (global $arena_cap i32 (i32.const {arena_cap}))")
    wat_text = "\n".join(wat_hdr + wat_funcs + [")"]) + "\n"

    return WasmBuildArtifact(
        wasm_bytes=wasm_bytes,
        wat_text=wat_text,
        wit_text=emit_wit(prog),
        sha256=hashlib.sha256(wasm_bytes).hexdigest(),
        exports=[_c_ident(n.name) for n in prog.nodes],
        imports=[(m, f, a) for m, f, _, a, _ in imports],
        arena_budget_bytes=max_budget,
    )
