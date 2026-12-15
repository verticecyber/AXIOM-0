"""Phase 4 Zero-Trust Swarm, AXIOM Lens & Standalone ELF Suite (5 tests)."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from tests.operator_fixture import operator_policy
from axiomc.ir import emit_l1
from tests.operator_fixture import operator_cache_kwargs
from axiomc.lens import reanchor_lens_edits, render_lens
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.swarm import SwarmOrchestrator, extract_minimal_hole_slice_l1
from examples.zero_trust_swarm.run_showcase import build_showcase_workers
from tests.test_phase3_suite import FBIP_SIMD_PROGRAM

class TestAxiomPhase4(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p4_")
        self.cache = AxiomMerkleCache(cache_dir=self.tmp_dir, **operator_cache_kwargs())
        with open("examples/zero_trust_swarm/escrow_architect.ax", encoding="utf-8") as _fh:
            self.escrow_src = _fh.read()
    def tearDown(self): shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_compositional_architect_proof_before_any_worker_fills(self):
        prog = parse_l1(self.escrow_src)
        proofs = verify_program_smt(prog)
        self.assertEqual((len(proofs), proofs[0].status), (1, "PROVED"))
        sl = extract_minimal_hole_slice_l1(prog, prog.holes[0])
        self.assertNotIn("#EscrowVault", sl); self.assertLess(len(sl), 320)

    def test_02_zero_trust_swarm_blocks_attack_and_math_bug_then_converges(self):
        rep = SwarmOrchestrator(workers=build_showcase_workers(), max_attempts=3, cache=self.cache, policy=operator_policy()).execute_swarm(self.escrow_src, compile_native=True)
        self.assertTrue(rep.all_holes_resolved)
        self.assertEqual((rep.holes_resolved, rep.initial_rejections_caught, rep.auto_repairs_succeeded), (3, 2, 2))
        res, _, _, _ = self.cache.invoke_node(rep.merged_program, node_name="#release_escrow", int_args=[50000, 200], str_arg="Verified")
        self.assertEqual(res.val, 49950)

    def test_03_axiom_lens_contract_only_and_dessa_fbip_heatmap(self):
        p = parse_l1(FBIP_SIMD_PROGRAM)
        fv, cv = render_lens(p, False), render_lens(p, True)
        self.assertIn("[FORMALLY PROVED ✓]", fv); self.assertIn("[FBIP 0-Copy In-Place ✓]", fv); self.assertNotIn("update_linear", cv)

    def test_04_bidirectional_lens_human_spec_edit_invalidates_stale_body(self):
        rep = SwarmOrchestrator(workers=build_showcase_workers(), max_attempts=3, cache=self.cache, policy=operator_policy()).execute_swarm(self.escrow_src, compile_native=False)
        edited = render_lens(rep.merged_program, True, policy=operator_policy()).replace("v <= 50000", "v <= 25000")
        cs = reanchor_lens_edits(rep.merged_program, edited, policy=operator_policy()).capsules[0]
        self.assertEqual(cs.status, "BODY_INVALIDATED_NEEDS_RESYNTHESIS")
        self.assertIn("?hole #release_escrow_resynth", cs.resynthesis_hole_l1)

    def test_05_unified_cli_standalone_native_elf_binary_and_lens(self):
        rep = SwarmOrchestrator(workers=build_showcase_workers(), max_attempts=3, cache=self.cache, policy=operator_policy()).execute_swarm(self.escrow_src, compile_native=False)
        ax = os.path.join(self.tmp_dir, "escrow_merged.ax"); elf = os.path.join(self.tmp_dir, "escrow_elf")
        with open(ax, "w", encoding="utf-8") as _fh:
            _fh.write(emit_l1(rep.merged_program))
        # r2 migration: explicit operator policy + standalone bridges, venv python
        pol = os.path.join(self.tmp_dir, "policy.json")
        with open(pol, "w", encoding="utf-8") as _fh:
            _fh.write(json.dumps({"version": 1, "caps": {"#EscrowVault": {"allow": ["ReleaseEscrow", "LogAudit"]}}, "gate": {"min_confidence_bps": 9500}}))
        self.assertEqual(subprocess.run([sys.executable, "./axiom", "check", ax, "--policy", pol, "--allow-unsigned-policy"], capture_output=True, text=True, check=True).stdout.count("PROVED ✓"), 4)
        self.assertIn("STANDALONE ELF BUILT ✓", subprocess.run([sys.executable, "./axiom", "build", ax, "-o", elf, "--policy", pol, "--allow-unsigned-policy", "--standalone-cap-bridge", "identity", "--standalone-infer-mock"], capture_output=True, text=True, check=True).stdout)
        self.assertIn("OK(val=11850, err=0)", subprocess.run([elf, "12000", "100", "Confirmed"], capture_output=True, text=True, check=True).stdout)
