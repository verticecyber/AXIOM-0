"""AXIOM-0 Phase 9 Showcase: Multi-Theory Numeric Domains & Fuel-Bounded Loops (C11 === Wasm)."""
import os, sys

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
from axiomc.telemetry import unpack_f64_bits
from axiomc.wasm_vm import AxiomWasmVM


def run_showcase() -> dict:
    here = os.path.dirname(__file__)
    cache = AxiomMerkleCache(**operator_cache_kwargs())
    results = {}

    print("=== AXIOM-0 PHASE 9 SHOWCASE: Multi-Theory Numeric Domains & Fuel-Bounded Loops ===\n")

    with open(os.path.join(here, "packet_header.ax"), encoding="utf-8") as _f:
        src_sys = _f.read()
    prog_sys = parse_l1(src_sys)
    assert analyze_program_static(prog_sys, policy=operator_policy()) == []
    smt_sys = verify_program_smt(prog_sys)[0]
    assert smt_sys.status == "PROVED"
    rc_sys, _, _, _ = cache.invoke_node(prog_sys, int_args=[0x4500])
    rw_sys = AxiomWasmVM(generate_wasm_module(prog_sys).wasm_bytes).invoke("#parse_ipv4_ihl_bytes", [0x4500])
    assert rc_sys.val == rw_sys.val == 20
    results["systems"] = {"c11": rc_sys.val, "wasm": rw_sys.val, "engine": smt_sys.engine}
    print(f"1. @systems #parse_ipv4_ihl_bytes(0x4500) -> C11={rc_sys.val} B | Wasm={rw_sys.val} B | Engine={smt_sys.engine}")

    with open(os.path.join(here, "tensor_norm.ax"), encoding="utf-8") as _f:
        src_ten = _f.read()
    prog_ten = parse_l1(src_ten)
    assert analyze_program_static(prog_ten, policy=operator_policy()) == []
    smt_ten = verify_program_smt(prog_ten)[0]
    assert smt_ten.status == "PROVED"
    rc_ten, _, _, _ = cache.invoke_node(prog_ten, int_args=[-2.5, 5.0])
    rw_ten = AxiomWasmVM(generate_wasm_module(prog_ten).wasm_bytes).invoke("#safe_l1_norm", [-2.5, 5.0])
    assert rc_ten.val == rw_ten.val and unpack_f64_bits(rc_ten.val) == 0.5
    results["tensor"] = {"c11": unpack_f64_bits(rc_ten.val), "wasm": unpack_f64_bits(rw_ten.val), "bits": rc_ten.val, "engine": smt_ten.engine}
    print(f"2. @tensor #safe_l1_norm(-2.5, 5.0) -> C11={unpack_f64_bits(rc_ten.val)} | Wasm={unpack_f64_bits(rw_ten.val)} (bits={rc_ten.val}) | Engine={smt_ten.engine}")

    with open(os.path.join(here, "finance_settlement.ax"), encoding="utf-8") as _f:
        src_fin = _f.read()
    prog_fin = parse_l1(src_fin)
    assert analyze_program_static(prog_fin, policy=operator_policy()) == []
    smt_fin = verify_program_smt(prog_fin)[0]
    assert smt_fin.status == "PROVED"
    rc_fin, _, _, _ = cache.invoke_node(prog_fin, int_args=[100.00])
    rw_fin = AxiomWasmVM(generate_wasm_module(prog_fin).wasm_bytes).invoke("#settle_vat_invoice", [10000])
    assert rc_fin.val == rw_fin.val == 11500
    results["finance"] = {"c11": rc_fin.val, "wasm": rw_fin.val, "engine": smt_fin.engine}
    print(f"3. @finance #settle_vat_invoice(100.00) -> C11={rc_fin.val / 100:.2f} | Wasm={rw_fin.val / 100:.2f} (0 penny drift) | Engine={smt_fin.engine}")

    with open(os.path.join(here, "fuel_accumulator.ax"), encoding="utf-8") as _f:
        src_lp = _f.read()
    prog_lp = parse_l1(src_lp)
    assert analyze_program_static(prog_lp, policy=operator_policy()) == []
    smt_lp = verify_program_smt(prog_lp)[0]
    assert smt_lp.status == "PROVED"
    rc_lp, tc_lp, _, rec_c = cache.invoke_node(prog_lp, int_args=[10])
    w_lp = generate_wasm_module(prog_lp)
    rw_lp = AxiomWasmVM(w_lp.wasm_bytes).invoke("#sum_to_n", [10])
    assert rc_lp.val == rw_lp.val == 55 and tc_lp.steps_executed == rw_lp.steps_executed == 10
    rc_trap, tc_trap, _, _ = cache.invoke_node(prog_lp, int_args=[60])
    rw_trap = AxiomWasmVM(w_lp.wasm_bytes).invoke("#sum_to_n", [60])
    assert rc_trap.err_code == rw_trap.err_code == 1013
    results["fuel_loop"] = {
        "c11": rc_lp.val, "wasm": rw_lp.val, "steps": tc_lp.steps_executed,
        "trap_c11": rc_trap.err_code, "trap_wasm": rw_trap.err_code,
    }
    print(f"4. Fuel LOOP #sum_to_n(10) -> C11={rc_lp.val} | Wasm={rw_lp.val} (steps={tc_lp.steps_executed}/50)")
    print(f"   Fuel Trap #sum_to_n(60) -> C11=ERR({rc_trap.err_code}) | Wasm=ERR({rw_trap.err_code})\n")
    print(rec_c)
    print("\n" + rw_lp.telemetry_text)
    return results


if __name__ == "__main__":
    run_showcase()
