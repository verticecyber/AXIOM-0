#!/usr/bin/env python3
"""AXIOM-0 v1.1.0 Phase 13 Showcase: Algebraic Arena ABI, Higher-Order #node Collections & Structured @infer."""
import os, shutil, sys, tempfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from examples.operator_policy import operator_policy
from axiomc.codegen_wasm import generate_wasm_module
from examples.operator_policy import operator_cache_kwargs
from axiomc.infer_bridge import DeterministicMockBackend, generate_return_gbnf
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.wasm_vm import AxiomWasmVM


def run_showcase() -> dict:
    here = os.path.dirname(__file__)
    tmp = tempfile.mkdtemp(prefix="axiom_p13_show_")
    try:
        cache = AxiomMerkleCache(cache_dir=tmp, **operator_cache_kwargs())
        with open(os.path.join(here, "invoice_pipeline.ax"), encoding="utf-8") as f:
            src = f.read()
        prog = parse_l1(src)
        assert analyze_program_static(prog, policy=operator_policy()) == []
        tmap = {t.name: t for t in prog.types}
        gbnf = generate_return_gbnf(prog.infers[0], tmap)
        assert '"amount":' in gbnf and '"vendor":' in gbnf

        mock = DeterministicMockBackend(rules={
            "#extract_invoice": lambda txt, aux: ({"amount": 500, "risk": 12, "vendor": "ACME-BR"}, [-0.01, -0.008, -0.012])
        })
        # Inputs: a=50 (55 <= 100 filtered out!), b=200 (220), extracted amount=500 (550) -> total = 770, tax = 77, net = 693
        res, decoded, tel, _, receipt = cache.invoke_node_structured(
            prog, node_name="#process_invoice_batch",
            int_args=[50, 200], str_arg="Invoice ACME-BR $500 verified",
            infer_backend=mock,
        )
        assert res.tag == 0
        assert decoded["fields"] == [693, 77, 770]
        assert decoded["str"] == "INV:ACME-BR"

        # Higher-order C11 === WebAssembly 1.0 parity
        ho_src = """!AXIOM v0.1 @core
@node #double_plus_1
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 1 AND OUT <= 2001
  BODY:
    %0 = MUL [x, 2]
    %1 = ADD [%0, 1]
    RET %1
@node #gt_10
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0
    POST: OUT >= 0 AND OUT <= 1
  BODY:
    %0 = GT [x, 10]
    RET %0
@node #add_acc
  IN: [acc: Int64, x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: acc >= 0 AND acc <= 100000000 AND x >= 0 AND x <= 100000000
    POST: OUT >= acc AND OUT <= acc + x
  BODY:
    %0 = ADD [acc, x]
    RET %0
@node #ho_pipeline
  IN: [seed: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=10ms, Mem<=8KB]
  SPEC:
    PRE: seed >= 0 AND seed <= 100
    POST: OUT >= 0
  BODY:
    %0 = CONSTRUCT Slice [seed, 3, 10, 20]
    %1 = PAR_MAP [%0, #double_plus_1]
    %2 = FILTER [%1, #gt_10]
    %3 = FOLD [%2, 0, #add_acc]
    RET %3
"""
        ho_prog = parse_l1(ho_src)
        assert analyze_program_static(ho_prog, policy=operator_policy()) == []
        assert all(r.status == "PROVED" for r in verify_program_smt(ho_prog))
        rc, _, _, _ = cache.invoke_node(ho_prog, node_name="#ho_pipeline", int_args=[6])
        rw = AxiomWasmVM(generate_wasm_module(ho_prog).wasm_bytes).invoke("#ho_pipeline", [6])
        # [6,3,10,20] -> [13,7,21,41] -> filter >10 -> [13,21,41] -> sum = 75
        assert rc.val == rw.val == 75

        print("=== AXIOM-0 v1.1.0 PHASE 13 SHOWCASE: Algebraic ABI, Higher-Order #node & Structured @infer ===\n")
        print(f"1. Auto-Derived @infer Record GBNF   : {gbnf.splitlines()[0]}")
        print(f"2. Nested Record Return (Zero-GC)    : fields={decoded['fields']} (net=693, tax=77, total=770) | tag='{decoded['str']}'")
        print(f"3. Higher-Order #node Parity         : C11={rc.val} === Wasm={rw.val} (PAR_MAP->FILTER->FOLD)\n")
        print(receipt)
        return {"nested_fields": decoded["fields"], "nested_str": decoded["str"], "ho_c11": rc.val, "ho_wasm": rw.val}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run_showcase()
