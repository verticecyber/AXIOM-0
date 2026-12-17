"""Phase 10 Structured @async Concurrency, Streams with Backpressure & Hierarchical Transactional Persistence Suite (v0.10.0)."""
import os, shutil, subprocess, sys, tempfile, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.cli import build_standalone_elf
from tests.operator_fixture import operator_cache_kwargs, operator_policy
from axiomc.codegen_wasm import generate_wasm_module
from axiomc.gbnf_gen import generate_scoped_gbnf
from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_v3_binary, encode_l0_v3_binary
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.wasm_vm import AxiomWasmVM


class TestAxiomPhase10AsyncStreamsPersist(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p10_")
        self.cache = AxiomMerkleCache(cache_dir=self.tmp_dir, **operator_cache_kwargs())
        with open(os.path.join(REPO_ROOT, "examples/async_streams_persist/stream_pipeline.ax"), encoding="utf-8") as _f:
            self.pipe_src = _f.read()

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_profile_isolation_scoped_gbnf_and_l0_l2_roundtrip(self):
        bad_core = self.pipe_src.replace("!AXIOM v0.1 @async", "!AXIOM v0.1 @core")
        errs = analyze_program_static(parse_l1(bad_core))
        self.assertTrue(any("PROFILE_ISOLATION_CHECK" in e and "SPAWN" in e for e in errs))

        prog = parse_l1(self.pipe_src)
        g_parent = generate_scoped_gbnf(prog, target_name="#ingest_batch", policy=operator_policy())
        for kw in ('"SPAWN"', '"AWAIT"', '"CHAN_NEW"', '"SEND"', '"RECV"', '"PERSIST_DELTA"'):
            self.assertIn(kw, g_parent)
        g_worker = generate_scoped_gbnf(prog, target_name="#worker_score", policy=operator_policy())
        self.assertNotIn('"SPAWN"', g_worker)
        self.assertNotIn('"CHAN_NEW"', g_worker)
        self.assertNotIn('"PERSIST_DELTA"', g_worker)

        h_orig = compute_node_merkle_hash(prog.nodes[1])
        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v3_binary(prog)).nodes[1]), h_orig)
        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v3_binary(prog)).nodes[1]), h_orig)

    def test_02_structured_concurrency_blocks_orphans_double_await_task_budget_and_cap_escalation(self):
        orphan = self.pipe_src.replace("    %score_b = AWAIT [%task_b]\n", "").replace("    %sent_b = SEND [%batch_chan, %score_b]", "    %sent_b = SEND [%batch_chan, %score_a]")
        e_orph = analyze_program_static(parse_l1(orphan))
        self.assertTrue(any("STRUCTURED_CONCURRENCY_CHECK" in e and "Orphan task" in e for e in e_orph))

        dbl = self.pipe_src.replace("%score_b = AWAIT [%task_b]", "%score_b = AWAIT [%task_a]\n    %second_await = AWAIT [%task_b]")
        e_dbl = analyze_program_static(parse_l1(dbl))
        self.assertTrue(any("STRUCTURED_CONCURRENCY_CHECK" in e and "double-await" in e for e in e_dbl))

        over_t = self.pipe_src.replace("Tasks<=2", "Tasks<=1")
        e_ot = analyze_program_static(parse_l1(over_t))
        self.assertTrue(any("STRUCTURED_CONCURRENCY_CHECK" in e and "exceeds BUDGET" in e for e in e_ot))

        cap_esc = """!AXIOM v0.1 @async
@cap #Net
  ALLOW: [Send]
  DENY: [Delete]
@node #child_net
  IN: [x: Int64]
  OUT: Int64
  CAPS: [#Net]
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0
    POST: OUT >= 0
  BODY:
    %0 = CALL net.Send [x]
    RET %0
@node #pure_parent
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Tasks<=1]
  SPEC:
    PRE: x >= 0
    POST: OUT >= 0
  BODY:
    %0 = SPAWN #child_net [x]
    %1 = AWAIT [%0]
    RET %1
"""
        e_cap = analyze_program_static(parse_l1(cap_esc))
        self.assertTrue(any("CAPABILITY_CHECK" in e and "#Net" in e for e in e_cap))

    def test_03_stream_backpressure_static_smt_and_runtime_trap_c11_wasm(self):
        bad_q = self.pipe_src.replace("CHAN_NEW [2]", "CHAN_NEW [8]")
        e_q = analyze_program_static(parse_l1(bad_q))
        self.assertTrue(any("STREAM_BACKPRESSURE_CHECK" in e for e in e_q))

        overflow_smt = self.pipe_src.replace("    %first_score = RECV [%batch_chan]", "    %extra_send = SEND [%batch_chan, 7]\n    %first_score = RECV [%batch_chan]")
        smt_r = verify_program_smt(parse_l1(overflow_smt))
        self.assertTrue(any(r.status == "REJECTED" and "SMT_STREAM_BACKPRESSURE_CHECK" in (r.delta_report or "") for r in smt_r))

        rt_bp_src = """!AXIOM v0.1 @async
@node #bp_trap_test
  IN: [mode: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=4KB, Queue<=1]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: mode >= 0
    POST: OUT >= 0
  BODY:
    %0 = CHAN_NEW [1]
    %1 = SEND [%0, 42]
    %2 = SEND [%0, 99]
    %3 = RECV [%0]
    RET %3
"""
        rc_bp, tc_bp, _, _ = self.cache.invoke_node(rt_bp_src, int_args=[0])
        rw_bp = AxiomWasmVM(generate_wasm_module(parse_l1(rt_bp_src)).wasm_bytes).invoke("#bp_trap_test", [0])
        self.assertEqual((rc_bp.tag, rc_bp.err_code), (1, 1016))
        self.assertEqual((rw_bp.tag, rw_bp.err_code), (1, 1016))
        self.assertGreaterEqual(tc_bp.budget_traps, 1)

        rt_emp_src = rt_bp_src.replace("    %1 = SEND [%0, 42]\n    %2 = SEND [%0, 99]\n", "").replace("#bp_trap_test", "#empty_trap_test")
        rc_em, _, _, _ = self.cache.invoke_node(rt_emp_src, int_args=[0])
        rw_em = AxiomWasmVM(generate_wasm_module(parse_l1(rt_emp_src)).wasm_bytes).invoke("#empty_trap_test", [0])
        self.assertEqual((rc_em.tag, rc_em.err_code), (1, 1017))
        self.assertEqual((rw_em.tag, rw_em.err_code), (1, 1017))

    def test_04_smt_assume_guarantee_spawn_await_and_fifo_stream_proof(self):
        res_ok = verify_program_smt(parse_l1(self.pipe_src))
        self.assertEqual(len(res_ok), 2)
        self.assertTrue(all(r.status == "PROVED" for r in res_ok), [r.delta_report for r in res_ok])

        bad_pre = self.pipe_src.replace("ev_a <= 1000", "ev_a <= 2000")
        res_bad = verify_program_smt(parse_l1(bad_pre))
        self.assertTrue(any(r.status == "REJECTED" and "SMT_SPAWN_PRE_CHECK" in (r.delta_report or "") and "WITNESS:" in (r.delta_report or "") for r in res_bad))

    def test_05_transactional_persist_commit_and_atomic_rollback_parity_c11_wasm(self):
        prog = parse_l1(self.pipe_src)
        vm = AxiomWasmVM(generate_wasm_module(prog).wasm_bytes)

        c1, t1, _, _ = self.cache.invoke_node(prog, node_name="#ingest_batch", int_args=[10, 25, 1])
        w1 = vm.invoke("#ingest_batch", [10, 25, 1])
        self.assertEqual((c1.tag, c1.val, t1.tx_commits, t1.tx_rollbacks), (0, 105, 1, 0))
        self.assertEqual((w1.tag, w1.val, w1.tx_commits, w1.tx_rollbacks), (0, 105, 1, 0))

        c2, t2, _, _ = self.cache.invoke_node(prog, node_name="#ingest_batch", int_args=[500, 500, 0])
        w2 = vm.invoke("#ingest_batch", [500, 500, 0])
        self.assertEqual((c2.tag, t2.tx_commits, t2.tx_rollbacks), (2, 0, 1))
        self.assertEqual((w2.tag, w2.tx_commits, w2.tx_rollbacks), (2, 0, 1))

        c3, t3, _, _ = self.cache.invoke_node(prog, node_name="#ingest_batch", int_args=[5, 10, 1])
        w3 = vm.invoke("#ingest_batch", [5, 10, 1])
        self.assertEqual((c3.tag, c3.val, t3.tx_commits), (0, 150, 1))
        self.assertEqual((w3.tag, w3.val, w3.tx_commits), (0, 150, 1))

    def test_06_early_return_structured_task_join_cleanup_under_asan_ubsan(self):
        out_bin = os.path.join(self.tmp_dir, "early_asan_bin")
        p_first = """!AXIOM v0.1 @async
@node #early_exit_parent
  IN: [x: Int64, allow: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=10ms, Mem<=8KB, Tasks<=2]
  SPEC:
    PRE: x >= 0 AND x <= 100
    POST: OUT >= 0
  BODY:
    %0 = SPAWN #work_fn [x]
    %1 = SPAWN #work_fn [x]
    %2 = GUARD (allow == 1) ELSE RET Rejected(0)
    %3 = AWAIT [%0]
    %4 = AWAIT [%1]
    %5 = ADD [%3, %4]
    RET %5

@node #work_fn
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 100
    POST: OUT >= 0 AND OUT <= 1000
  BODY:
    %0 = ADD [x, 1]
    RET %0
"""
        build_standalone_elf(p_first, out_bin, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"], policy=operator_policy())
        r_abort = subprocess.run([out_bin, "10", "0"], capture_output=True, text=True)
        self.assertEqual(r_abort.returncode, 1)
        self.assertIn("REJECTED(val=2, err=1001)", r_abort.stdout)
        self.assertNotIn("AddressSanitizer", r_abort.stderr)
        self.assertNotIn("LeakSanitizer", r_abort.stderr)
        self.assertNotIn("runtime error:", r_abort.stderr)

        r_ok = subprocess.run([out_bin, "10", "1"], capture_output=True, text=True, check=True)
        self.assertIn("OK(val=22, err=0)", r_ok.stdout)
        self.assertEqual(r_ok.stderr.strip(), "")

    def test_07_long_running_1000_iterations_continuous_load_asan_zero_leaks(self):
        with open(os.path.join(REPO_ROOT, "examples/async_streams_persist/lru_counter_service.ax"), encoding="utf-8") as _f:
            lru_src = _f.read()
        out_bin = os.path.join(self.tmp_dir, "lru_1000_asan")
        build_standalone_elf(lru_src, out_bin, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"], policy=operator_policy())
        r_load = subprocess.run([out_bin, "0", "7", "--repeat=1000"], capture_output=True, text=True, check=True)
        self.assertIn("OK(val=7000, err=0)", r_load.stdout)
        self.assertIn("iters=1000", r_load.stdout)
        self.assertEqual(r_load.stderr.strip(), "")

    def test_08_phase10_showcase_bit_for_bit_parity_and_cli_e2e(self):
        from examples.async_streams_persist.run_phase10_showcase import run_showcase
        res = run_showcase()
        self.assertEqual(res["tx1"], (90, 90))
        self.assertEqual(res["tx2_rollbacks"], (1, 1))
        self.assertEqual(res["tx3"], (120, 120))
        self.assertEqual(res["lru_200"], (250, 250))

        lru_path = os.path.join(REPO_ROOT, "examples/async_streams_persist/lru_counter_service.ax")
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        chk = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "check", lru_path, "--json", "--policy", "examples/policy.axpolicy.json", "--allow-unsigned-policy"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn('"status": "PROVED"', chk.stdout)
        rw = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "run", lru_path, "--target", "wasm", "--ints=2,15", "--policy", "examples/policy.axpolicy.json", "--allow-unsigned-policy"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("OK(value=15, raw=15, err=NONE)", rw.stdout)
        self.assertIn("tx=1c/0r", rw.stdout)


if __name__ == "__main__":
    unittest.main()
