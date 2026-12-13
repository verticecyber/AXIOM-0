#!/usr/bin/env python3
"""AXIOM-0 v1.0.0 Phase 12 Showcase: Autonomous Zero-Toolchain Compiler & 4-Way Multi-Backend Parity (x86-64, C11, Wasm, WGSL/CUDA)."""
import os, shutil, subprocess, sys, tempfile, time

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
from examples.operator_policy import operator_cache_kwargs
from axiomc.codegen_wasm import generate_wasm_module
from axiomc.codegen_x86_64 import generate_x86_64_elf
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.resources import get_native_compiler_source_path
from axiomc.wasm_vm import AxiomWasmVM


def run_showcase() -> dict:
    tmp = tempfile.mkdtemp(prefix="axiom_v1_show_")
    try:
        # 1) Build the standalone ~50KB autonomous C11 compiler (`axiom-native`)
        nat_bin = os.path.join(tmp, "axiom-native")
        subprocess.run(
            ["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", get_native_compiler_source_path(), "-o", nat_bin],
            check=True, capture_output=True, text=True,
        )
        subprocess.run(["strip", nat_bin], check=True)
        nat_size = os.path.getsize(nat_bin)

        t0 = time.perf_counter()
        for _ in range(10):
            subprocess.run([nat_bin, "--version"], capture_output=True, text=True, check=True)
        startup_ms = ((time.perf_counter() - t0) / 10.0) * 1000.0

        # 2) Compile `fuel_accumulator.ax` across 4 independent silicon/VM backends!
        lp_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/fuel_accumulator.ax")
        with open(lp_ax, encoding="utf-8") as f:
            lp_src = f.read()
        prog_lp = parse_l1(lp_src)

        # (a) Direct x86-64 ELF64 emitted by autonomous C11 binary (ZERO Python, ZERO GCC!)
        elf_from_nat = os.path.join(tmp, "sum_nat_x86")
        subprocess.run([nat_bin, "build", lp_ax, "--target", "x86_64", "-o", elf_from_nat], check=True, capture_output=True, text=True)
        r_nat_10 = subprocess.run([elf_from_nat, "10"], capture_output=True, text=True, check=True).stdout.strip()
        r_nat_60 = subprocess.run([elf_from_nat, "60"], capture_output=True, text=True).stdout.strip()

        # (b) Direct x86-64 ELF64 emitted by Python codegen_x86_64
        xart = generate_x86_64_elf(prog_lp)
        elf_from_py = os.path.join(tmp, "sum_py_x86")
        with open(elf_from_py, "wb") as wf:
            wf.write(xart.elf_bytes)
        os.chmod(elf_from_py, 0o755)
        r_py_10 = subprocess.run([elf_from_py, "10"], capture_output=True, text=True, check=True).stdout.strip()

        # (c) Native Zero-GC C11 + (d) W3C WebAssembly 1.0
        cache = AxiomMerkleCache(cache_dir=os.path.join(tmp, "cache"), **operator_cache_kwargs())
        rc, _, _, _ = cache.invoke_node(prog_lp, int_args=[10])
        rw = AxiomWasmVM(generate_wasm_module(prog_lp).wasm_bytes).invoke("#sum_to_n", [10])

        # 3) Multi-Backend GPU Compute Kernels (WebGPU WGSL + NVIDIA CUDA)
        with open(os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/tensor_norm.ax"), encoding="utf-8") as f:
            ten_prog = parse_l1(f.read())
        wg = emit_wgsl_kernel(ten_prog)
        cu = emit_cuda_kernel(ten_prog)

        print("=== AXIOM-0 v1.0.0 PHASE 12 SHOWCASE: Autonomous Compiler & Multi-Backend Silicon ===\n")
        print(f"1. Autonomous Binary (`axiom-native`) : {nat_size} bytes ({nat_size/1024:.1f} KB << 20 MB) | startup={startup_ms:.2f} ms (<< 10 ms)")
        print(f"2. Zero-Toolchain x86-64 ELF64 Size   : {os.path.getsize(elf_from_nat)} bytes (autonomous) | {len(xart.elf_bytes)} bytes (codegen_x86_64)")
        print(f"3. 4-Way Silicon Parity (`#sum_to_n`) : x86_64_nat='{r_nat_10}' | x86_64_py='{r_py_10}' | C11={rc.val} | Wasm={rw.val}")
        print(f"4. Hardware Fuel Trap (`n=60 > 50`)   : x86_64_nat='{r_nat_60}'")
        print(f"5. GPU Compute Kernels (`@tensor`)    : WGSL `{wg.kernel_name}` ({len(wg.source_code)} B) | CUDA `{cu.kernel_name}` ({len(cu.source_code)} B)")

        return {
            "native_bin_bytes": nat_size,
            "startup_ms": round(startup_ms, 3),
            "elf_bytes": os.path.getsize(elf_from_nat),
            "x86_10": r_nat_10,
            "x86_60": r_nat_60,
            "c11_10": rc.val,
            "wasm_10": rw.val,
            "wgsl_kernel": wg.kernel_name,
            "cuda_kernel": cu.kernel_name,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run_showcase()
