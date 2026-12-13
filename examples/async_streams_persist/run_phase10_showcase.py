"""AXIOM-0 Phase 10 Showcase: Structured @async Concurrency, Streams & Transactional Persistence."""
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
from axiomc.wasm_vm import AxiomWasmVM


def run_showcase() -> dict:
    here = os.path.dirname(__file__)
    print("=== AXIOM-0 PHASE 10 SHOWCASE: Structured @async, Streams & Transactional Persistence ===\n")

    with open(os.path.join(here, "stream_pipeline.ax"), encoding="utf-8") as _f:
        src_pipe = _f.read()
    prog_pipe = parse_l1(src_pipe)
    assert analyze_program_static(prog_pipe, policy=operator_policy()) == []
    assert all(r.status == "PROVED" for r in verify_program_smt(prog_pipe))

    tmp_c = tempfile.mkdtemp(prefix="ax_p10_show_")
    try:
        iso_cache = AxiomMerkleCache(cache_dir=tmp_c, **operator_cache_kwargs())
        vm_pipe = AxiomWasmVM(generate_wasm_module(prog_pipe).wasm_bytes)

        c1, t1, _, rec1 = iso_cache.invoke_node(prog_pipe, node_name="#ingest_batch", int_args=[10, 20, 1])
        w1 = vm_pipe.invoke("#ingest_batch", [10, 20, 1])
        assert c1.val == w1.val == 90 and t1.tx_commits == w1.tx_commits == 1

        c2, t2, _, _ = iso_cache.invoke_node(prog_pipe, node_name="#ingest_batch", int_args=[500, 500, 0])
        w2 = vm_pipe.invoke("#ingest_batch", [500, 500, 0])
        assert c2.tag == w2.tag == 2 and t2.tx_rollbacks == w2.tx_rollbacks == 1

        c3, t3, _, rec3 = iso_cache.invoke_node(prog_pipe, node_name="#ingest_batch", int_args=[5, 5, 1])
        w3 = vm_pipe.invoke("#ingest_batch", [5, 5, 1])
        assert c3.val == w3.val == 120 and t3.tasks_spawned == w3.tasks_spawned == 2

        print(f"1. Stream Pipeline Tx1 (commit) -> C11={c1.val} | Wasm={w1.val} (tasks={t1.tasks_spawned}/{t1.tasks_awaited}, stream={t1.stream_sends}/{t1.stream_recvs})")
        print(f"2. Stream Pipeline Tx2 (rollback) -> C11=REJECTED(rollbacks={t2.tx_rollbacks}) | Wasm=REJECTED(rollbacks={w2.tx_rollbacks})")
        print(f"3. Stream Pipeline Tx3 (commit) -> C11={c3.val} | Wasm={w3.val} (exact post-rollback persistence)\n")

        with open(os.path.join(here, "lru_counter_service.ax"), encoding="utf-8") as _f:
            src_lru = _f.read()
        prog_lru = parse_l1(src_lru)
        assert analyze_program_static(prog_lru, policy=operator_policy()) == []
        assert all(r.status == "PROVED" for r in verify_program_smt(prog_lru))
        vm_lru = AxiomWasmVM(generate_wasm_module(prog_lru).wasm_bytes)

        c_last, w_last = 0, 0
        for i in range(200):
            slot = i % 4
            rc, _, _, _ = iso_cache.invoke_node(prog_lru, int_args=[slot, 5])
            rw = vm_lru.invoke("#lru_record_hit", [slot, 5])
            assert rc.tag == 0 and rw.tag == 0 and rc.val == rw.val
            c_last, w_last = rc.val, rw.val

        print(f"4. Long-Running LRU Service (200 calls across 4 slots) -> final slot value C11={c_last} | Wasm={w_last} (50 hits * 5 = 250)\n")
        print(rec3)
        print("\n" + w3.telemetry_text)
        return {
            "tx1": (c1.val, w1.val),
            "tx2_rollbacks": (t2.tx_rollbacks, w2.tx_rollbacks),
            "tx3": (c3.val, w3.val),
            "lru_200": (c_last, w_last),
        }
    finally:
        shutil.rmtree(tmp_c, ignore_errors=True)


if __name__ == "__main__":
    run_showcase()
