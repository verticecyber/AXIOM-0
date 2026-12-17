"""AI-Native Hardware Telemetry Receipt & Zero-Overhead !AXIOM-TRAP-TRACE v0.1 (v1.2.0)."""
import ctypes, struct
from .tiers import VerdictStatus
from .ast_nodes import is_decimal_type, parse_decimal_scale

def pack_f64_bits(val: float) -> int:
    return struct.unpack("<q", struct.pack("<d", float(val)))[0]

def unpack_f64_bits(bits: int) -> float:
    return struct.unpack("<d", struct.pack("<q", int(bits)))[0]

class CAxRes(ctypes.Structure):
    _fields_ = [("tag", ctypes.c_int32), ("err_code", ctypes.c_int32), ("val", ctypes.c_int64)]

class CAxStructOut(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_int32), ("count", ctypes.c_int32),
        ("fields", ctypes.c_int64 * 16), ("str_len", ctypes.c_size_t), ("str_buf", ctypes.c_char * 512),
    ]

class CAxInferRes(ctypes.Structure):
    _fields_ = [
        ("value", ctypes.c_int64), ("conf_bps", ctypes.c_int32), ("status", ctypes.c_int32),
        ("field_count", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("fields", ctypes.c_int64 * 8), ("str_buf", ctypes.c_char * 256),
    ]

class CAxTrapTrace(ctypes.Structure):
    _fields_ = [
        ("has_trace", ctypes.c_uint32), ("err_code", ctypes.c_uint32),
        ("reg_idx", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("reg_name", ctypes.c_char * 16), ("op_name", ctypes.c_char * 24),
        ("op0", ctypes.c_int64), ("op1", ctypes.c_int64), ("detail", ctypes.c_int64),
    ]

class CAxTelemetry(ctypes.Structure):
    _fields_ = [
        ("elapsed_ns", ctypes.c_uint64), ("arena_budget_bytes", ctypes.c_uint64),
        ("arena_peak_bytes", ctypes.c_uint64), ("arena_alloc_calls", ctypes.c_uint64),
        ("fbip_inplace_hits", ctypes.c_uint64), ("fbip_copy_fallbacks", ctypes.c_uint64),
        ("guard_checks", ctypes.c_uint64), ("guard_trips", ctypes.c_uint64),
        ("gate_checks", ctypes.c_uint64), ("gate_trips", ctypes.c_uint64),
        ("infer_calls", ctypes.c_uint64), ("cap_calls", ctypes.c_uint64),
        ("extern_calls", ctypes.c_uint64), ("budget_traps", ctypes.c_uint64),
        ("steps_executed", ctypes.c_uint64), ("fuel_budget", ctypes.c_uint64),
        ("tasks_spawned", ctypes.c_uint64), ("tasks_awaited", ctypes.c_uint64),
        ("stream_sends", ctypes.c_uint64), ("stream_recvs", ctypes.c_uint64),
        ("tx_commits", ctypes.c_uint64), ("tx_rollbacks", ctypes.c_uint64),
        ("trap", CAxTrapTrace),
    ]

C_INFER_FN = ctypes.CFUNCTYPE(None, ctypes.c_int32, ctypes.c_char_p, ctypes.c_int64, ctypes.POINTER(CAxInferRes))
C_CAP_FN = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int32, ctypes.c_int32, ctypes.c_int64, ctypes.c_int64)
C_EXTERN_FN = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int32, ctypes.c_int64, ctypes.c_int64, ctypes.c_int64, ctypes.POINTER(ctypes.c_int32))
C_EXTERN_STRUCT_FN = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int32, ctypes.c_char_p, ctypes.c_int64, ctypes.c_int64, ctypes.POINTER(CAxStructOut), ctypes.POINTER(ctypes.c_int32))

TAG_NAMES = {0: "OK", 1: "ERR", 2: VerdictStatus.REJECTED, 3: "ESCALATED"}
ERR_NAMES = {
    0: "NONE", 1001: "GUARD_FAILED", 1002: "GATE_LOW_CONFIDENCE", 1003: "GATE_VERIFY_FAILED",
    1004: "MEM_BUDGET_EXCEEDED", 1005: "ARITH_OVERFLOW", 1006: "DIV_BY_ZERO",
    1007: "CAP_DENIED", 1008: "INFER_FALLBACK", 1009: "INVALID_SIZE",
    1010: "POST_VIOLATED", 1011: "INVALID_UTF8", 1012: "EXTERN_FAILED",
    1013: "FUEL_EXHAUSTED", 1014: "FLOAT_NONFINITE", 1015: "SHIFT_OOB",
    1016: "BACKPRESSURE", 1017: "STREAM_EMPTY", 1018: "TASK_BUDGET",
    1019: "PERSIST_OOB", 1020: "PARSE_SYNTAX", 1021: "KEY_NOT_FOUND",
}

def format_axiom_trap_trace(node_name: str, node_hash: str, err_code: int, reg_name: str, op_name: str, op0: int, op1: int, detail: int, backend: str = "C11") -> str:
    return (
        f"!AXIOM-TRAP-TRACE v0.1 [{backend}]\n"
        f"TARGET:     @node {node_name} ({node_hash})\n"
        f"TRAP_STAGE: {ERR_NAMES.get(err_code, f'ERR_{err_code}')} ({err_code})\n"
        f"AT_REG:     {reg_name} = {op_name}\n"
        f"OPERANDS:   op0={op0}, op1={op1}\n"
        f"DETAIL:     {detail}"
    )

def format_typed_value(raw: int, out_type: str = "") -> str:
    """Phase 28 (F-05): receipt value formatted by the declared out type.

    Decimal<S> decodes the scaled integer at the declared scale
    (`value=12.35, raw=1235`); Float32/Float64 decode the IEEE-754 bits
    carried in `raw` (`value=4.5, raw=<bits>`); every other type keeps
    `value == raw` (still shown as separate fields).
    """
    t = (out_type or "").split("<Origin:", 1)[0].strip()
    if is_decimal_type(t):
        scale = parse_decimal_scale(t) or 0
        sign = "-" if raw < 0 else ""
        ip, fp = divmod(abs(int(raw)), 10 ** scale)
        dec = f"{sign}{ip}.{fp:0{scale}d}" if scale > 0 else f"{sign}{ip}"
        return f"value={dec}, raw={raw}"
    if t in ("Float32", "Float64"):
        return f"value={unpack_f64_bits(raw)!r}, raw={raw}"
    return f"value={raw}, raw={raw}"


def format_axiom_telemetry(node_name: str, node_hash: str, res: CAxRes, tel: CAxTelemetry, cache_hit: bool, out_type: str = "") -> str:
    mem_pct = (tel.arena_peak_bytes / tel.arena_budget_bytes * 100.0) if tel.arena_budget_bytes else 0.0
    total_fbip = tel.fbip_inplace_hits + tel.fbip_copy_fallbacks
    fbip_pct = (tel.fbip_inplace_hits / total_fbip * 100.0) if total_fbip else 100.0
    extras = []
    if tel.fuel_budget > 0 or tel.steps_executed > 0: extras.append(f"fuel={tel.steps_executed}/{tel.fuel_budget}")
    if tel.tasks_spawned > 0 or tel.tasks_awaited > 0: extras.append(f"tasks={tel.tasks_spawned}/{tel.tasks_awaited}")
    if tel.stream_sends > 0 or tel.stream_recvs > 0: extras.append(f"stream={tel.stream_sends}/{tel.stream_recvs}")
    if tel.tx_commits > 0 or tel.tx_rollbacks > 0: extras.append(f"tx={tel.tx_commits}c/{tel.tx_rollbacks}r")
    extra_s = (", " + ", ".join(extras)) if extras else ""
    base = (
        f"!AXIOM-TELEMETRY v0.1\nTARGET:     @node {node_name} ({node_hash})\n"
        f"CACHE:      {'HIT_O1' if cache_hit else 'COLD_BUILD'}\n"
        f"OUTCOME:    {TAG_NAMES.get(res.tag, f'TAG_{res.tag}')}({format_typed_value(res.val, out_type)}, err={ERR_NAMES.get(res.err_code, f'ERR_{res.err_code}')})\n"
        f"LATENCY:    {tel.elapsed_ns} ns ({tel.elapsed_ns / 1_000_000.0:.4f} ms, wall-clock invoke)\n"
        f"ARENA_MEM:  {tel.arena_peak_bytes} / {tel.arena_budget_bytes} B ({mem_pct:.2f}% used, allocs={tel.arena_alloc_calls}, traps={tel.budget_traps})\n"
        f"FBIP_REUSE: inplace={tel.fbip_inplace_hits}, cow={tel.fbip_copy_fallbacks} ({fbip_pct:.1f}% zero-copy)\n"
        f"BOUNDARIES: guards={tel.guard_trips}/{tel.guard_checks}, gates={tel.gate_trips}/{tel.gate_checks}, infer={tel.infer_calls}, caps={tel.cap_calls}, extern={tel.extern_calls}{extra_s}"
    )
    if res.tag != 0 and tel.trap.has_trace:
        rn = tel.trap.reg_name.decode("utf-8", errors="replace")
        on = tel.trap.op_name.decode("utf-8", errors="replace")
        base += "\n" + format_axiom_trap_trace(node_name, node_hash, int(tel.trap.err_code), rn, on, int(tel.trap.op0), int(tel.trap.op1), int(tel.trap.detail), "C11")
    return base
