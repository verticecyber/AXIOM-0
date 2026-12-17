"""
Real W3C WebAssembly 1.0 Binary Parser, Structural Validator & Sandboxed Stack-Machine VM
for AXIOM-0 v0.8.0 (Phase 8).

Features:
  - Parses raw `.wasm` binary bytes (magic `\x00asm\x01\x00\x00\x00`, LEB128, sections 1..10).
  - Enforces **Fail-Closed Capability Import Isolation**: refuses to instantiate if ANY
    imported `(module, name)` function is missing from the host's granted capability table!
  - Executes real Wasm 1.0 bytecode on a strict 64-bit / 32-bit two's-complement stack
    machine with bounded Linear Memory (Zero-GC Arena) and emits `!AXIOM-TELEMETRY v0.1 [WASM_VM]`.
"""
from dataclasses import dataclass
import math
import struct
import time
from typing import Callable, Dict, List, Optional, Tuple

from .codegen_wasm import (
    ARENA_BASE, AX_ERR_EXTERN_FAILED, AX_TAG_ERR,
    HDR_ARENA_PEAK, HDR_ERR, HDR_EXTERN_CALLS, HDR_TRAP_HAS, HDR_TRAP_OP0, HDR_TRAP_OP1, HDR_TRAP_OPC, HDR_TRAP_REG, HDR_GATE_CHECKS, HDR_GATE_TRIPS,
    HDR_FUEL_BUDGET, HDR_FUEL_REM, HDR_GUARD_CHECKS, HDR_GUARD_TRIPS, HDR_STEPS_EXECUTED, HDR_STREAM_RECVS, HDR_STREAM_SENDS, HDR_TAG, HDR_TASKS_AWAITED, HDR_TASKS_SPAWNED, HDR_TX_COMMITS, HDR_TX_ROLLBACKS, HDR_VAL,
    OP_BLOCK, OP_BR, OP_BR_IF, OP_CALL, OP_DROP, OP_ELSE, OP_END,
    OP_GLOBAL_GET, OP_GLOBAL_SET,
    OP_I32_ADD, OP_I32_AND, OP_I32_CONST, OP_I32_EQ, OP_I32_EQZ,
    OP_I32_GE_S, OP_I32_GT_S, OP_I32_GT_U, OP_I32_LE_S, OP_I32_LOAD,
    OP_I32_LT_S, OP_I32_LT_U, OP_I32_MUL, OP_I32_NE, OP_I32_OR,
    OP_I32_STORE, OP_I32_SUB, OP_I32_WRAP_I64,
    OP_I64_ADD, OP_I64_AND, OP_I64_CONST, OP_I64_DIV_S, OP_I64_EQ,
    OP_I64_EQZ, OP_I64_EXTEND_I32_S, OP_I64_EXTEND_I32_U, OP_I64_GE_S,
    OP_I64_GT_S, OP_I64_LE_S, OP_I64_LOAD, OP_I64_LT_S, OP_I64_MUL,
    OP_I64_NE, OP_I64_OR, OP_I64_SHL, OP_I64_SHR_U, OP_I64_STORE,
    OP_I64_SUB, OP_I64_XOR, OP_I64_GE_U, OP_I64_DIV_U, OP_I64_REM_S, OP_I64_REM_U, OP_I64_SHR_S,
    OP_I64_LT_U, OP_I64_GT_U, OP_I64_LE_U,
    OP_F64_ABS, OP_F64_ADD, OP_F64_CONST, OP_F64_DIV, OP_F64_EQ, OP_F64_GE, OP_F64_GT,
    OP_F64_LE, OP_F64_LT, OP_F64_MAX, OP_F64_MIN, OP_F64_MUL, OP_F64_NE, OP_F64_NEG,
    OP_F64_REINTERPRET_I64, OP_F64_SUB, OP_I64_REINTERPRET_F64,
    OP_IF, OP_LOCAL_GET, OP_LOCAL_SET, OP_LOCAL_TEE,
    OP_LOOP, OP_NOP, OP_RETURN, OP_SELECT, OP_UNREACHABLE,
    VAL_F64, VAL_I32, VAL_I64,
)
from .telemetry import ERR_NAMES, TAG_NAMES, format_axiom_trap_trace, format_typed_value


class WasmValidationError(ValueError):
    pass


class WasmCapabilityDeniedError(PermissionError):
    pass


class WasmTrapError(RuntimeError):
    """Host trap with an optional AXIOM err_code for typed conversion in invoke()."""
    def __init__(self, message, err_code=None):
        super().__init__(message)
        self.err_code = err_code


def _u32(x: int) -> int:
    return x & 0xFFFFFFFF


def _s32(x: int) -> int:
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x >= 0x80000000 else x


def _u64(x: int) -> int:
    return x & 0xFFFFFFFFFFFFFFFF


def _s64(x: int) -> int:
    x &= 0xFFFFFFFFFFFFFFFF
    return x - 0x10000000000000000 if x >= 0x8000000000000000 else x


def _c_div_s64(a: int, b: int) -> int:
    a, b = _s64(a), _s64(b)
    if b == 0:
        raise WasmTrapError("integer divide by zero", 1006)
    if a == -(1 << 63) and b == -1:
        raise WasmTrapError("integer overflow", 1005)
    q = abs(a) // abs(b)
    return _s64(-q if (a < 0) ^ (b < 0) else q)


class _BinReader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.n = len(data)

    def read_byte(self) -> int:
        if self.pos >= self.n:
            raise WasmValidationError("Unexpected EOF in Wasm binary")
        b = self.data[self.pos]; self.pos += 1
        return b

    def read_bytes(self, k: int) -> bytes:
        if self.pos + k > self.n:
            raise WasmValidationError("Truncated Wasm binary payload")
        out = self.data[self.pos : self.pos + k]
        self.pos += k
        return out

    def read_uleb128(self) -> int:
        res, shift = 0, 0
        while True:
            b = self.read_byte()
            res |= (b & 0x7F) << shift
            if (b & 0x80) == 0:
                return res
            shift += 7
            if shift > 70:
                raise WasmValidationError("ULEB128 overflow")

    def read_sleb128(self) -> int:
        res, shift = 0, 0
        while True:
            b = self.read_byte()
            res |= (b & 0x7F) << shift
            shift += 7
            if (b & 0x80) == 0:
                if b & 0x40:
                    res |= -(1 << shift)
                return res
            if shift > 70:
                raise WasmValidationError("SLEB128 overflow")

    def read_str(self) -> str:
        ln = self.read_uleb128()
        return self.read_bytes(ln).decode("utf-8")


@dataclass
class ParsedWasmModule:
    types: List[Tuple[List[int], List[int]]]
    imports: List[Tuple[str, str, int]]  # (mod, name, type_idx)
    func_types: List[int]
    mem_min_pages: int
    mem_max_pages: int
    globals_init: List[Tuple[int, bool, int]]  # (val_type, mutable, init_val)
    exports: Dict[str, Tuple[int, int]]  # name -> (kind, idx)
    codes: List[Tuple[List[int], bytes]]  # (local_types, raw_instr_bytes)


def parse_and_validate_wasm(wasm_bytes: bytes) -> ParsedWasmModule:
    """Parses and structurally validates a W3C WebAssembly 1.0 binary module."""
    if len(wasm_bytes) < 8 or wasm_bytes[:4] != b"\x00asm":
        raise WasmValidationError("Invalid Wasm magic header (expected \\x00asm)")
    if wasm_bytes[4:8] != b"\x01\x00\x00\x00":
        raise WasmValidationError("Unsupported Wasm binary version (expected 1)")

    r = _BinReader(wasm_bytes[8:])
    types: List[Tuple[List[int], List[int]]] = []
    imports: List[Tuple[str, str, int]] = []
    func_types: List[int] = []
    mem_min, mem_max = 1, 1
    globals_init: List[Tuple[int, bool, int]] = []
    exports: Dict[str, Tuple[int, int]] = {}
    codes: List[Tuple[List[int], bytes]] = []
    last_sec = 0

    while r.pos < r.n:
        sec_id = r.read_byte()
        sec_len = r.read_uleb128()
        sec_data = r.read_bytes(sec_len)
        if sec_id != 0 and sec_id <= last_sec:
            raise WasmValidationError(f"Out-of-order Wasm section {sec_id} after {last_sec}")
        if sec_id != 0:
            last_sec = sec_id
        sr = _BinReader(sec_data)

        if sec_id == 1:  # Type
            for _ in range(sr.read_uleb128()):
                if sr.read_byte() != 0x60:
                    raise WasmValidationError("Expected func type tag 0x60")
                ps = [sr.read_byte() for _ in range(sr.read_uleb128())]
                rs = [sr.read_byte() for _ in range(sr.read_uleb128())]
                types.append((ps, rs))
        elif sec_id == 2:  # Import
            for _ in range(sr.read_uleb128()):
                m, nm = sr.read_str(), sr.read_str()
                kind = sr.read_byte()
                if kind != 0x00:
                    raise WasmValidationError(f"Unsupported import kind {kind}")
                tidx = sr.read_uleb128()
                imports.append((m, nm, tidx))
        elif sec_id == 3:  # Function
            for _ in range(sr.read_uleb128()):
                func_types.append(sr.read_uleb128())
        elif sec_id == 5:  # Memory
            if sr.read_uleb128() >= 1:
                flags = sr.read_byte()
                mem_min = sr.read_uleb128()
                mem_max = sr.read_uleb128() if (flags & 1) else mem_min
        elif sec_id == 6:  # Global
            for _ in range(sr.read_uleb128()):
                vt = sr.read_byte()
                mut = bool(sr.read_byte())
                init_op = sr.read_byte()
                init_v = sr.read_sleb128() if init_op in (OP_I32_CONST, OP_I64_CONST) else 0
                if sr.read_byte() != OP_END:
                    raise WasmValidationError("Expected 0x0B end after global init expr")
                globals_init.append((vt, mut, init_v))
        elif sec_id == 7:  # Export
            for _ in range(sr.read_uleb128()):
                en = sr.read_str()
                kind = sr.read_byte()
                idx = sr.read_uleb128()
                exports[en] = (kind, idx)
        elif sec_id == 10:  # Code
            for _ in range(sr.read_uleb128()):
                blen = sr.read_uleb128()
                br = _BinReader(sr.read_bytes(blen))
                local_types: List[int] = []
                for _ in range(br.read_uleb128()):
                    cnt = br.read_uleb128()
                    vt = br.read_byte()
                    local_types.extend([vt] * cnt)
                instr_bytes = br.read_bytes(br.n - br.pos)
                codes.append((local_types, instr_bytes))

    if len(func_types) != len(codes):
        raise WasmValidationError(f"Function section count ({len(func_types)}) != Code section count ({len(codes)})")
    return ParsedWasmModule(types, imports, func_types, mem_min, mem_max, globals_init, exports, codes)


@dataclass
class WasmExecResult:
    tag: int
    err_code: int
    val: int
    elapsed_ns: int
    instructions_executed: int
    arena_peak_bytes: int
    arena_budget_bytes: int
    guard_checks: int
    guard_trips: int
    gate_checks: int
    gate_trips: int
    extern_calls: int
    telemetry_text: str
    steps_executed: int = 0
    fuel_budget: int = 0
    tasks_spawned: int = 0
    tasks_awaited: int = 0
    stream_sends: int = 0
    stream_recvs: int = 0
    tx_commits: int = 0
    tx_rollbacks: int = 0


class AxiomWasmVM:
    """
    Sandboxed WebAssembly 1.0 Stack-Machine Virtual Machine with Capability-Isolated Imports.
    """

    def __init__(
        self,
        wasm_bytes: bytes,
        host_imports: Optional[Dict[Tuple[str, str], Callable]] = None,
        max_steps: int = 500_000,
    ):
        self.mod = parse_and_validate_wasm(wasm_bytes)
        self.host_imports = host_imports or {}
        self.max_steps = max_steps

        # Fail-Closed Capability Import Check at instantiation time!
        self.resolved_imports: List[Callable] = []
        for mod_n, fld_n, _ in self.mod.imports:
            fn = self.host_imports.get((mod_n, fld_n))
            if fn is None:
                raise WasmCapabilityDeniedError(
                    f"Wasm instantiation denied: missing capability import ({mod_n}.{fld_n})"
                )
            self.resolved_imports.append(fn)

        self.memory = bytearray(self.mod.mem_min_pages * 65536)
        self.globals = [v for _, _, v in self.mod.globals_init]
        self._decoded_funcs: Dict[int, List[Tuple]] = {}
        self.steps = 0

    def _decode_func(self, local_idx: int) -> List[Tuple]:
        if local_idx in self._decoded_funcs:
            return self._decoded_funcs[local_idx]
        _, raw = self.mod.codes[local_idx]
        r = _BinReader(raw)
        ops: List[Tuple] = []
        while r.pos < r.n:
            op = r.read_byte()
            if op in (OP_BLOCK, OP_LOOP, OP_IF):
                ops.append((op, r.read_byte()))
            elif op in (OP_BR, OP_BR_IF, OP_CALL, OP_LOCAL_GET, OP_LOCAL_SET, OP_LOCAL_TEE, OP_GLOBAL_GET, OP_GLOBAL_SET):
                ops.append((op, r.read_uleb128()))
            elif op in (OP_I32_LOAD, OP_I64_LOAD, OP_I32_STORE, OP_I64_STORE):
                align = r.read_uleb128(); off = r.read_uleb128()
                ops.append((op, align, off))
            elif op in (OP_I32_CONST, OP_I64_CONST):
                ops.append((op, r.read_sleb128()))
            elif op == OP_F64_CONST:
                ops.append((op, struct.unpack('<d', r.read_bytes(8))[0]))
            else:
                ops.append((op,))

        # Precompute matching jump targets for block/loop/if/else/end
        stack: List[Tuple[int, int]] = []  # (op, start_pc)
        targets: Dict[int, Dict[str, int]] = {}
        for pc, ins in enumerate(ops):
            op = ins[0]
            if op in (OP_BLOCK, OP_LOOP, OP_IF):
                stack.append((op, pc))
                targets[pc] = {"op": op, "start": pc, "else": -1, "end": -1}
            elif op == OP_ELSE:
                _, spc = stack[-1]
                targets[spc]["else"] = pc
                targets[pc] = {"start": spc, "end": -1}
            elif op == OP_END:
                if stack:
                    _, spc = stack.pop()
                    targets[spc]["end"] = pc
                    if targets[spc]["else"] != -1:
                        targets[targets[spc]["else"]]["end"] = pc
        decoded = (ops, targets)
        self._decoded_funcs[local_idx] = decoded
        return decoded

    def _mem_read_i32(self, addr: int) -> int:
        if addr < 0 or addr + 4 > len(self.memory):
            raise WasmTrapError(f"OOB i32.load at {addr}")
        return struct.unpack_from("<i", self.memory, addr)[0]

    def _mem_write_i32(self, addr: int, val: int) -> None:
        if addr < 0 or addr + 4 > len(self.memory):
            raise WasmTrapError(f"OOB i32.store at {addr}")
        struct.pack_into("<i", self.memory, addr, _s32(val))

    def _mem_read_i64(self, addr: int) -> int:
        if addr < 0 or addr + 8 > len(self.memory):
            raise WasmTrapError(f"OOB i64.load at {addr}")
        return struct.unpack_from("<q", self.memory, addr)[0]

    def _mem_write_i64(self, addr: int, val: int) -> None:
        if addr < 0 or addr + 8 > len(self.memory):
            raise WasmTrapError(f"OOB i64.store at {addr}")
        struct.pack_into("<q", self.memory, addr, _s64(val))

    def _exec_func(self, func_idx: int, args: List[int]) -> int:
        n_imp = len(self.mod.imports)
        if func_idx < n_imp:
            fn = self.resolved_imports[func_idx]
            try:
                return _s64(int(fn(*[_s64(a) for a in args])))
            except Exception:
                self._mem_write_i32(HDR_TAG, AX_TAG_ERR)
                self._mem_write_i32(HDR_ERR, AX_ERR_EXTERN_FAILED)
                return 0

        local_idx = func_idx - n_imp
        local_types, _ = self.mod.codes[local_idx]
        ops, targets = self._decode_func(local_idx)
        locals_arr = [_s64(a) for a in args] + [0] * len(local_types)
        val_stack: List[int] = []
        # Control stack entries: (kind_op, start_pc, end_pc)
        ctrl_stack: List[Tuple[int, int, int]] = []

        pc = 0
        n_ops = len(ops)
        while pc < n_ops:
            self.steps += 1
            if self.steps > self.max_steps:
                raise WasmTrapError("Wasm execution step budget exceeded", 1013)
            ins = ops[pc]
            op = ins[0]

            if op == OP_NOP:
                pc += 1
            elif op == OP_UNREACHABLE:
                raise WasmTrapError("unreachable executed")
            elif op == OP_BLOCK:
                info = targets[pc]
                ctrl_stack.append((OP_BLOCK, pc, info["end"]))
                pc += 1
            elif op == OP_LOOP:
                info = targets[pc]
                ctrl_stack.append((OP_LOOP, pc, info["end"]))
                pc += 1
            elif op == OP_IF:
                cond = _s32(val_stack.pop())
                info = targets[pc]
                if cond != 0:
                    ctrl_stack.append((OP_IF, pc, info["end"]))
                    pc += 1
                else:
                    if info["else"] != -1:
                        ctrl_stack.append((OP_IF, pc, info["end"]))
                        pc = info["else"] + 1
                    else:
                        pc = info["end"] + 1
            elif op == OP_ELSE:
                _, _, end_pc = ctrl_stack.pop()
                pc = end_pc + 1
            elif op == OP_END:
                if ctrl_stack:
                    ctrl_stack.pop()
                    pc += 1
                else:
                    break
            elif op == OP_BR or op == OP_BR_IF:
                depth = ins[1]
                take = True if op == OP_BR else (_s32(val_stack.pop()) != 0)
                if take:
                    for _ in range(depth):
                        ctrl_stack.pop()
                    kind, spc, epc = ctrl_stack[-1]
                    if kind == OP_LOOP:
                        pc = spc + 1
                    else:
                        ctrl_stack.pop()
                        pc = epc + 1
                else:
                    pc += 1
            elif op == OP_RETURN:
                return _s64(val_stack.pop()) if val_stack else 0
            elif op == OP_CALL:
                callee = ins[1]
                tidx = self.mod.imports[callee][2] if callee < n_imp else self.mod.func_types[callee - n_imp]
                argc = len(self.mod.types[tidx][0])
                cargs = [val_stack.pop() for _ in range(argc)][::-1]
                res_v = self._exec_func(callee, cargs)
                val_stack.append(res_v)
                pc += 1
            elif op == OP_DROP:
                val_stack.pop(); pc += 1
            elif op == OP_SELECT:
                c = _s32(val_stack.pop()); v2 = val_stack.pop(); v1 = val_stack.pop()
                val_stack.append(v1 if c != 0 else v2); pc += 1
            elif op == OP_LOCAL_GET:
                val_stack.append(locals_arr[ins[1]]); pc += 1
            elif op == OP_LOCAL_SET:
                locals_arr[ins[1]] = val_stack.pop(); pc += 1
            elif op == OP_LOCAL_TEE:
                locals_arr[ins[1]] = val_stack[-1]; pc += 1
            elif op == OP_GLOBAL_GET:
                val_stack.append(self.globals[ins[1]]); pc += 1
            elif op == OP_GLOBAL_SET:
                self.globals[ins[1]] = val_stack.pop(); pc += 1
            elif op == OP_I32_LOAD:
                base = _u32(val_stack.pop()); val_stack.append(self._mem_read_i32(base + ins[2])); pc += 1
            elif op == OP_I64_LOAD:
                base = _u32(val_stack.pop()); val_stack.append(self._mem_read_i64(base + ins[2])); pc += 1
            elif op == OP_I32_STORE:
                v = val_stack.pop(); base = _u32(val_stack.pop()); self._mem_write_i32(base + ins[2], v); pc += 1
            elif op == OP_I64_STORE:
                v = val_stack.pop(); base = _u32(val_stack.pop()); self._mem_write_i64(base + ins[2], v); pc += 1
            elif op == OP_I32_CONST:
                val_stack.append(_s32(ins[1])); pc += 1
            elif op == OP_I64_CONST:
                val_stack.append(_s64(ins[1])); pc += 1
            elif op == OP_I32_EQZ:
                val_stack.append(1 if _s32(val_stack.pop()) == 0 else 0); pc += 1
            elif op == OP_I32_EQ:
                b, a = _s32(val_stack.pop()), _s32(val_stack.pop()); val_stack.append(1 if a == b else 0); pc += 1
            elif op == OP_I32_NE:
                b, a = _s32(val_stack.pop()), _s32(val_stack.pop()); val_stack.append(1 if a != b else 0); pc += 1
            elif op == OP_I32_LT_S:
                b, a = _s32(val_stack.pop()), _s32(val_stack.pop()); val_stack.append(1 if a < b else 0); pc += 1
            elif op == OP_I32_LT_U:
                b, a = _u32(val_stack.pop()), _u32(val_stack.pop()); val_stack.append(1 if a < b else 0); pc += 1
            elif op == OP_I32_GT_S:
                b, a = _s32(val_stack.pop()), _s32(val_stack.pop()); val_stack.append(1 if a > b else 0); pc += 1
            elif op == OP_I32_GT_U:
                b, a = _u32(val_stack.pop()), _u32(val_stack.pop()); val_stack.append(1 if a > b else 0); pc += 1
            elif op == OP_I32_LE_S:
                b, a = _s32(val_stack.pop()), _s32(val_stack.pop()); val_stack.append(1 if a <= b else 0); pc += 1
            elif op == OP_I32_GE_S:
                b, a = _s32(val_stack.pop()), _s32(val_stack.pop()); val_stack.append(1 if a >= b else 0); pc += 1
            elif op == OP_I64_EQZ:
                val_stack.append(1 if _s64(val_stack.pop()) == 0 else 0); pc += 1
            elif op == OP_I64_EQ:
                b, a = _s64(val_stack.pop()), _s64(val_stack.pop()); val_stack.append(1 if a == b else 0); pc += 1
            elif op == OP_I64_NE:
                b, a = _s64(val_stack.pop()), _s64(val_stack.pop()); val_stack.append(1 if a != b else 0); pc += 1
            elif op == OP_I64_LT_S:
                b, a = _s64(val_stack.pop()), _s64(val_stack.pop()); val_stack.append(1 if a < b else 0); pc += 1
            elif op == OP_I64_GT_S:
                b, a = _s64(val_stack.pop()), _s64(val_stack.pop()); val_stack.append(1 if a > b else 0); pc += 1
            elif op == OP_I64_LE_S:
                b, a = _s64(val_stack.pop()), _s64(val_stack.pop()); val_stack.append(1 if a <= b else 0); pc += 1
            elif op == OP_I64_GE_S:
                b, a = _s64(val_stack.pop()), _s64(val_stack.pop()); val_stack.append(1 if a >= b else 0); pc += 1
            elif op == OP_I32_ADD:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s32(a + b)); pc += 1
            elif op == OP_I32_SUB:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s32(a - b)); pc += 1
            elif op == OP_I32_MUL:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s32(a * b)); pc += 1
            elif op == OP_I32_AND:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s32(a & b)); pc += 1
            elif op == OP_I32_OR:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s32(a | b)); pc += 1
            elif op == OP_I64_ADD:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s64(a + b)); pc += 1
            elif op == OP_I64_SUB:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s64(a - b)); pc += 1
            elif op == OP_I64_MUL:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s64(a * b)); pc += 1
            elif op == OP_I64_DIV_S:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_c_div_s64(a, b)); pc += 1
            elif op == OP_I64_DIV_U:
                b, a = _u64(val_stack.pop()), _u64(val_stack.pop())
                if b == 0: raise WasmTrapError("integer divide by zero", 1006)
                val_stack.append(_s64(a // b)); pc += 1
            elif op == OP_I64_REM_S:
                b, a = val_stack.pop(), val_stack.pop()
                if b == 0: raise WasmTrapError("integer divide by zero", 1006)
                val_stack.append(_s64(0 if (a == -(1 << 63) and b == -1) else a - _c_div_s64(a, b) * b)); pc += 1
            elif op == OP_I64_REM_U:
                b, a = _u64(val_stack.pop()), _u64(val_stack.pop())
                if b == 0: raise WasmTrapError("integer divide by zero", 1006)
                val_stack.append(_s64(a % b)); pc += 1
            elif op == OP_I64_SHR_S:
                b, a = val_stack.pop() & 63, _s64(val_stack.pop()); val_stack.append(_s64(a >> b)); pc += 1
            elif op == OP_I64_LT_U:
                b, a = _u64(val_stack.pop()), _u64(val_stack.pop()); val_stack.append(1 if a < b else 0); pc += 1
            elif op == OP_I64_GT_U:
                b, a = _u64(val_stack.pop()), _u64(val_stack.pop()); val_stack.append(1 if a > b else 0); pc += 1
            elif op == OP_I64_LE_U:
                b, a = _u64(val_stack.pop()), _u64(val_stack.pop()); val_stack.append(1 if a <= b else 0); pc += 1
            elif op == OP_I64_AND:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s64(a & b)); pc += 1
            elif op == OP_I64_OR:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s64(a | b)); pc += 1
            elif op == OP_I64_XOR:
                b, a = val_stack.pop(), val_stack.pop(); val_stack.append(_s64(a ^ b)); pc += 1
            elif op == OP_I64_GE_U:
                b, a = _u64(val_stack.pop()), _u64(val_stack.pop()); val_stack.append(1 if a >= b else 0); pc += 1
            elif op == OP_F64_CONST:
                val_stack.append(float(ins[1])); pc += 1
            elif op == OP_F64_REINTERPRET_I64:
                val_stack.append(struct.unpack("<d", struct.pack("<q", _s64(val_stack.pop())))[0]); pc += 1
            elif op == OP_I64_REINTERPRET_F64:
                val_stack.append(struct.unpack("<q", struct.pack("<d", float(val_stack.pop())))[0]); pc += 1
            elif op == OP_F64_ABS:
                val_stack.append(abs(float(val_stack.pop()))); pc += 1
            elif op == OP_F64_NEG:
                val_stack.append(-float(val_stack.pop())); pc += 1
            elif op == OP_F64_ADD:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(a + b); pc += 1
            elif op == OP_F64_SUB:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(a - b); pc += 1
            elif op == OP_F64_MUL:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(a * b); pc += 1
            elif op == OP_F64_DIV:
                b, a = float(val_stack.pop()), float(val_stack.pop())
                val_stack.append((a / b) if b != 0.0 else (math.nan if a == 0.0 else math.copysign(math.inf, a * b))); pc += 1
            elif op == OP_F64_MIN:
                b, a = float(val_stack.pop()), float(val_stack.pop())
                val_stack.append(math.nan if (math.isnan(a) or math.isnan(b)) else min(a, b)); pc += 1
            elif op == OP_F64_MAX:
                b, a = float(val_stack.pop()), float(val_stack.pop())
                val_stack.append(math.nan if (math.isnan(a) or math.isnan(b)) else max(a, b)); pc += 1
            elif op == OP_F64_EQ:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(1 if a == b else 0); pc += 1
            elif op == OP_F64_NE:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(1 if a != b else 0); pc += 1
            elif op == OP_F64_LT:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(1 if a < b else 0); pc += 1
            elif op == OP_F64_GT:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(1 if a > b else 0); pc += 1
            elif op == OP_F64_LE:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(1 if a <= b else 0); pc += 1
            elif op == OP_F64_GE:
                b, a = float(val_stack.pop()), float(val_stack.pop()); val_stack.append(1 if a >= b else 0); pc += 1
            elif op == OP_I64_SHL:
                b, a = val_stack.pop() & 63, _u64(val_stack.pop()); val_stack.append(_s64(a << b)); pc += 1
            elif op == OP_I64_SHR_U:
                b, a = val_stack.pop() & 63, _u64(val_stack.pop()); val_stack.append(_s64(a >> b)); pc += 1
            elif op == OP_I32_WRAP_I64:
                val_stack.append(_s32(val_stack.pop())); pc += 1
            elif op == OP_I64_EXTEND_I32_S:
                val_stack.append(_s64(_s32(val_stack.pop()))); pc += 1
            elif op == OP_I64_EXTEND_I32_U:
                val_stack.append(_s64(_u32(val_stack.pop()))); pc += 1
            else:
                raise WasmTrapError(f"Unsupported Wasm opcode 0x{op:02x}")

        return _s64(val_stack.pop()) if val_stack else 0

    def invoke(self, export_name: str, args: Optional[List[int]] = None, out_type: str = "") -> WasmExecResult:
        clean = export_name.lstrip("#")
        if clean not in self.mod.exports:
            raise KeyError(f"Wasm export '{clean}' not found (available: {list(self.mod.exports.keys())})")
        kind, fidx = self.mod.exports[clean]
        if kind != 0x00:
            raise ValueError(f"Export '{clean}' is not a function")
        _n_imp = len(self.mod.imports)
        _tidx = self.mod.imports[fidx][2] if fidx < _n_imp else self.mod.func_types[fidx - _n_imp]
        _expected = len(self.mod.types[_tidx][0])
        if len(args or []) != _expected:
            raise ValueError(f"Wasm arity mismatch for '{clean}': expected {_expected} args, got {len(args or [])}")

        # Reset header counters & step count before invocation
        self.memory[0:ARENA_BASE] = b"\x00" * ARENA_BASE
        self.steps = 0
        t0 = time.perf_counter_ns()
        packed_args = [struct.unpack('<q', struct.pack('<d', a))[0] if isinstance(a, float) else int(a) for a in (args or [])]
        try:
            ret_v = self._exec_func(fidx, packed_args)
        except WasmTrapError as _trap:
            if _trap.err_code is None:
                raise
            self._mem_write_i32(HDR_TAG, 1)
            self._mem_write_i32(HDR_ERR, _trap.err_code)
            self._mem_write_i64(HDR_VAL, 0)
            ret_v = 0
        elapsed_ns = time.perf_counter_ns() - t0

        tag = self._mem_read_i32(HDR_TAG)
        err = self._mem_read_i32(HDR_ERR)
        val = self._mem_read_i64(HDR_VAL) if tag != 0 else ret_v
        g_chk = self._mem_read_i32(HDR_GUARD_CHECKS)
        g_trp = self._mem_read_i32(HDR_GUARD_TRIPS)
        gt_chk = self._mem_read_i32(HDR_GATE_CHECKS)
        gt_trp = self._mem_read_i32(HDR_GATE_TRIPS)
        ext_c = self._mem_read_i32(HDR_EXTERN_CALLS)
        peak = self._mem_read_i32(HDR_ARENA_PEAK)
        steps_ex = self._mem_read_i32(HDR_STEPS_EXECUTED)
        fuel_b = self._mem_read_i32(HDR_FUEL_BUDGET)
        t_sp = self._mem_read_i32(HDR_TASKS_SPAWNED)
        t_aw = self._mem_read_i32(HDR_TASKS_AWAITED)
        s_tx = self._mem_read_i32(HDR_STREAM_SENDS)
        s_rx = self._mem_read_i32(HDR_STREAM_RECVS)
        tx_c = self._mem_read_i32(HDR_TX_COMMITS)
        tx_r = self._mem_read_i32(HDR_TX_ROLLBACKS)
        budget = max(0, (self.globals[1] - ARENA_BASE) if len(self.globals) > 1 else 0)
        ex_bits = []
        if fuel_b > 0 or steps_ex > 0: ex_bits.append(f"fuel={steps_ex}/{fuel_b}")
        if t_sp > 0 or t_aw > 0: ex_bits.append(f"tasks={t_sp}/{t_aw}")
        if s_tx > 0 or s_rx > 0: ex_bits.append(f"stream={s_tx}/{s_rx}")
        if tx_c > 0 or tx_r > 0: ex_bits.append(f"tx={tx_c}c/{tx_r}r")
        ex_s = (", " + ", ".join(ex_bits)) if ex_bits else ""

        tel_text = (
            f"!AXIOM-TELEMETRY v0.1 [WASM_VM]\n"
            f"TARGET:      @node #{clean} (WebAssembly 1.0)\n"
            f"OUTCOME:     {TAG_NAMES.get(tag, f'TAG_{tag}')}({format_typed_value(val, out_type)}, err={ERR_NAMES.get(err, f'ERR_{err}')})\n"
            f"LATENCY:     {elapsed_ns} ns ({elapsed_ns / 1_000_000.0:.4f} ms, wasm_ops={self.steps}, wall-clock invoke)\n"
            f"ARENA_MEM:   {peak} / {budget} B (linear_pages={self.mod.mem_min_pages})\n"
            f"BOUNDARIES:  guards={g_trp}/{g_chk}, gates={gt_trp}/{gt_chk}, extern={ext_c}{ex_s}"
        )
        if tag != 0 and self._mem_read_i32(HDR_TRAP_HAS) == 1:
            t_reg = self._mem_read_i32(HDR_TRAP_REG)
            t_op0 = self._mem_read_i64(HDR_TRAP_OP0)
            t_op1 = self._mem_read_i64(HDR_TRAP_OP1)
            t_opc = {1: "DIV", 2: "GUARD", 3: "LOOP"}.get(self._mem_read_i32(HDR_TRAP_OPC), "OP")
            tel_text += "\n" + format_axiom_trap_trace(f"#{clean}", "wasm", err, f"%{t_reg}", t_opc, t_op0, t_op1, val, "WASM_VM")
        return WasmExecResult(
            tag=tag, err_code=err, val=val, elapsed_ns=elapsed_ns,
            instructions_executed=self.steps, arena_peak_bytes=peak, arena_budget_bytes=budget,
            guard_checks=g_chk, guard_trips=g_trp, gate_checks=gt_chk, gate_trips=gt_trp,
            extern_calls=ext_c, telemetry_text=tel_text, steps_executed=steps_ex, fuel_budget=fuel_b,
            tasks_spawned=t_sp, tasks_awaited=t_aw, stream_sends=s_tx, stream_recvs=s_rx,
            tx_commits=tx_c, tx_rollbacks=tx_r,
        )

    def read_slice_i64(self, handle: int) -> List[int]:
        """Reads a Zero-GC Arena slice handle `(len << 32) | ptr` from Wasm Linear Memory."""
        ptr = handle & 0xFFFFFFFF
        ln = (handle >> 32) & 0xFFFFFFFF
        return [self._mem_read_i64(ptr + i * 8) for i in range(ln)]

    def read_record_i64(self, ptr: int, num_fields: int) -> List[int]:
        """Reads `num_fields` int64 slots of an Arena-allocated Record at `ptr` in Wasm Linear Memory."""
        p = ptr & 0xFFFFFFFF
        return [self._mem_read_i64(p + i * 8) for i in range(num_fields)]
