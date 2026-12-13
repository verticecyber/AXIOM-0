#!/usr/bin/env python3
"""AXIOM-0 v1.2.0 Phase 14 Showcase: Multi-Theory DAG, CEGIS ?const Synthesis & Zero-Overhead Trap-Trace."""
import os, shutil, sys, tempfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from examples.operator_policy import operator_policy
from axiomc.codegen_wasm import generate_wasm_module
from examples.operator_policy import operator_cache_kwargs
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.synth import synthesize_program_cegis
from axiomc.wasm_vm import AxiomWasmVM


def run_showcase() -> dict:
    here = os.path.dirname(__file__)
    tmp = tempfile.mkdtemp(prefix="axiom_p14_show_")
    try:
        cache = AxiomMerkleCache(cache_dir=tmp, **operator_cache_kwargs())
        with open(os.path.join(here, "hybrid_pipeline.ax"), encoding="utf-8") as f:
            hyb_src = f.read()
        prog = parse_l1(hyb_src)
        assert analyze_program_static(prog, policy=operator_policy()) == []
        proofs = verify_program_smt(prog)
        assert all(p.status == "PROVED" for p in proofs), [p.delta_report for p in proofs]

        # 0x5100 & 0x0FFF = 256 -> 256.00 (25600) -> +10% VAT = 281.60 (28160) -> persisted slot[0]
        rc, _, _, tel_ok = cache.invoke_node(prog, node_name="#commit_hybrid_packet", int_args=[0x5100])
        rw = AxiomWasmVM(generate_wasm_module(prog).wasm_bytes).invoke("#commit_hybrid_packet", [0x5100])
        assert rc.val == rw.val == 28160

        # 2. CEGIS Symbolic Constant Synthesis (?c_scale, ?c_bias)
        sketch = """!AXIOM v0.1 @verified
@node #linear_tariff
  IN: [units: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: units >= 0 AND units <= 100
    POST: OUT >= 15 AND OUT <= 315
    TEST: [0] => 15
    TEST: [10] => 45
  BODY:
    %0 = MUL [units, ?c_scale]
    %1 = ADD [%0, ?c_bias]
    RET %1
"""
        sr = synthesize_program_cegis(sketch, policy=operator_policy())
        assert sr.status == "SYNTHESIZED_PROVED"
        assert sr.bindings == {"?c_scale": 3, "?c_bias": 15}

        # 3. Zero-Overhead Runtime !AXIOM-TRAP-TRACE v0.1 parity (C11 === Wasm)
        trap_src = """!AXIOM v0.1 @core
@node #guarded_ratio
  IN: [num: Int64, den: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: num >= 0
    POST: OUT >= 0
  BODY:
    %0 = DIV [num, den]
    RET %0
"""
        rt_c, _, _, tel_c = cache.invoke_node(trap_src, int_args=[500, 0])
        rt_w = AxiomWasmVM(generate_wasm_module(parse_l1(trap_src)).wasm_bytes).invoke("#guarded_ratio", [500, 0])
        assert rt_c.err_code == rt_w.err_code == 1006
        assert "!AXIOM-TRAP-TRACE v0.1 [C11]" in tel_c and "op0=500, op1=0" in tel_c
        assert "!AXIOM-TRAP-TRACE v0.1 [WASM_VM]" in rt_w.telemetry_text and "op0=500, op1=0" in rt_w.telemetry_text

        print("=== AXIOM-0 v1.2.0 PHASE 14 SHOWCASE: Multi-Theory DAG, CEGIS Synthesis & Trap-Trace ===\n")
        print(f"1. Hybrid @systems+@finance+@async   : C11={rc.val} === Wasm={rw.val} (0x5100 -> 256 -> 281.60)")
        print(f"2. CEGIS Constant Synthesis          : {sr.bindings} in {sr.cegis_rounds} round(s), {sr.elapsed_ms:.2f} ms")
        print(f"3. Zero-Overhead Trap-Trace Parity   : DIV(500, 0) -> err=1006 in C11 & Wasm\n")
        print(sr.receipt_text)
        print("\n" + tel_c)
        return {"hybrid_c11": rc.val, "hybrid_wasm": rw.val, "cegis_bindings": sr.bindings, "trap_err": rt_c.err_code}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run_showcase()
