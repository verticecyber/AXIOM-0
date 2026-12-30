"""Phase 16 (v2.0.0 GA — AX-V2): Pure Binary L0 v2, Full Native Parity (Merkle/Formal/ARM64/GPU) & 25-Task Multi-Domain Evals (8 tests)."""
import json, os, shutil, struct, subprocess, sys, tempfile, unittest


def _rt(p: str) -> str:
    with open(p, "r", encoding="utf-8") as _f:
        return _f.read()


def _rb(p: str) -> bytes:
    with open(p, "rb") as _f:
        return _f.read()


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
import tomllib as _tomllib
_EXPECTED_VERSION = _tomllib.load(open(REPO_ROOT + "/pyproject.toml", "rb"))["project"]["version"]

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc import __version__
from axiomc.experimental.codegen_aarch64 import EM_AARCH64, generate_aarch64_elf
from axiomc.ir import L0_V3_MAGIC, compute_node_merkle_hash, decode_l0_binary, emit_l1, encode_l0_v3_binary
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.resources import get_native_compiler_source_path
from evals.run_live_llm_evals import run_v2_eval_suite
from examples.graph_workspace.run_phase15_showcase import build_55_capsule_graph_src


class TestAxiomPhase16V2GA(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p16_")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _build_native(self, asan: bool = False) -> str:
        out = os.path.join(self.tmp_dir, "axiom-native-asan" if asan else "axiom-native")
        cmd = ["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror"]
        if asan:
            cmd.extend(["-fsanitize=address,undefined", "-fno-omit-frame-pointer"])
        cmd.extend([get_native_compiler_source_path(), "-o", out])
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        if not asan:
            subprocess.run(["strip", out], check=True, capture_output=True, text=True)
        return out

    def test_01_pure_binary_l0_v2_zero_l1_text_compression_and_tamper_detection(self):
        prog55 = parse_l1(build_55_capsule_graph_src())
        # Phase 21 migration: AX0x01 baseline retired; compactness is
        # measured against the canonical L1 text of the same program.
        b_v1 = emit_l1(prog55).encode("utf-8")
        b_v2 = encode_l0_v3_binary(prog55)
        self.assertTrue(b_v2.startswith(L0_V3_MAGIC))
        self.assertNotIn(b"!AXIOM v0.1", b_v2)
        self.assertNotIn(b"BUDGET:", b_v2)
        self.assertLess(len(b_v2), len(b_v1) * 0.65)

        dec = decode_l0_binary(b_v2)
        self.assertEqual(len(dec.nodes), 55)
        for o, d in zip(prog55.nodes, dec.nodes):
            self.assertEqual(compute_node_merkle_hash(o), compute_node_merkle_hash(d))

        tampered = bytearray(b_v2)
        tampered[-1] ^= 0x01
        with self.assertRaises(ValueError):
            decode_l0_binary(bytes(tampered))
        pct = 100.0 * (1.0 - len(b_v2) / len(b_v1))
        print(f"\n  [P16 L0 v2] Pure binary AX0\\x02: 55 nodes {len(b_v1)}B -> {len(b_v2)}B (-{pct:.1f}%), 0 L1 text, tamper rejected ✓")

    def test_02_autonomous_native_v2_bit_for_bit_merkle_hash_and_l0v2_cross_interop(self):
        nat = self._build_native(asan=False)
        self.assertLess(os.path.getsize(nat), 150 * 1024)
        ver = subprocess.run([nat, "--version"], capture_output=True, text=True, check=True)
        self.assertIn("axiom-native 0.9.0-alpha", ver.stdout)

        for rel in [
            "examples/numeric_fuel_domains/packet_header.ax",
            "examples/numeric_fuel_domains/finance_settlement.ax",
            "examples/numeric_fuel_domains/fuel_accumulator.ax",
            "examples/distributed_swarm_replay/shared_fee_lib.ax",
        ]:
            fp = os.path.join(REPO_ROOT, rel)
            prog = parse_l1(_rt(fp))
            py_h = compute_node_merkle_hash(prog.nodes[0])
            c_h = subprocess.run([nat, "hash", fp], capture_output=True, text=True, check=True).stdout.strip().split()[1]
            self.assertEqual(py_h, c_h, f"Merkle mismatch on {rel}")

            out_v2 = os.path.join(self.tmp_dir, os.path.basename(rel) + ".l0")
            subprocess.run([nat, "transcode", fp, "--v3", "-o", out_v2], check=True, capture_output=True)
            dec = decode_l0_binary(_rb(out_v2))
            self.assertEqual(compute_node_merkle_hash(dec.nodes[0]), py_h)

        a_ax = os.path.join(self.tmp_dir, "eq_a.ax")
        b_ax = os.path.join(self.tmp_dir, "eq_b.ax")
        with open(a_ax, "w", encoding="utf-8") as _fa:
            _fa.write("!AXIOM v0.1 @core\n@node #a\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND y >= 0\n  BODY:\n    %0 = ADD [x, y]\n    RET %0\n")
        with open(b_ax, "w", encoding="utf-8") as _fb:
            _fb.write("!AXIOM v0.1 @core\n@node #b\n  IN: [p: Int64, q: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: p >= 0 AND q >= 0\n  BODY:\n    %0 = VAL q + p\n    RET %0\n")
        ha = subprocess.run([nat, "hash", a_ax], capture_output=True, text=True, check=True).stdout.strip().split()[1]
        hb = subprocess.run([nat, "hash", b_ax], capture_output=True, text=True, check=True).stdout.strip().split()[1]
        self.assertEqual(ha, hb)
        self.assertEqual(ha, compute_node_merkle_hash(parse_l1(_rt(a_ax)).nodes[0]))
        print(f"  [P16 NATIVE MERKLE+L0v2] Stripped {os.path.getsize(nat)//1024}KB; C11===Python Merkle & AX0\\x02 interop ({ha}) ✓")

    def test_03_autonomous_native_c11_formal_interval_and_div0_verifier_zero_tests(self):
        nat_asan = self._build_native(asan=True)
        bad_post = os.path.join(self.tmp_dir, "bad_post.ax")
        with open(bad_post, "w", encoding="utf-8") as f:
            f.write("!AXIOM v0.1 @verified\n@node #neg\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 100\n    POST: OUT >= 0\n  BODY:\n    %0 = SUB [x, 40]\n    RET %0\n")
        r1 = subprocess.run([nat_asan, "check", bad_post], capture_output=True, text=True)
        self.assertEqual(r1.returncode, 1)
        self.assertIn("NATIVE_FORMAL_INTERVAL_CHECK", r1.stderr)

        bad_div = os.path.join(self.tmp_dir, "bad_div.ax")
        with open(bad_div, "w", encoding="utf-8") as f:
            f.write("!AXIOM v0.1 @verified\n@node #d0\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND b >= 0 AND b <= 10\n    POST: OUT >= 0\n  BODY:\n    %0 = DIV [a, b]\n    RET %0\n")
        r2 = subprocess.run([nat_asan, "check", bad_div], capture_output=True, text=True)
        self.assertEqual(r2.returncode, 1)
        self.assertIn("NATIVE_FORMAL_DIV_ZERO_CHECK", r2.stderr)

        ok_div = os.path.join(self.tmp_dir, "ok_div.ax")
        with open(ok_div, "w", encoding="utf-8") as f:
            f.write("!AXIOM v0.1 @verified\n@node #d_ok\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND a <= 100 AND b >= 0 AND b <= 10\n    POST: OUT >= 0 AND OUT <= 100\n  BODY:\n    %0 = GUARD (b > 0) ELSE RET Rejected(0)\n    %1 = DIV [a, b]\n    RET %1\n")
        r3 = subprocess.run([nat_asan, "check", ok_div], capture_output=True, text=True, check=True)
        # Phase 22: the native interval verdict is INTERVAL_VERIFIED, never
        # the unqualified PROVED reserved for bit-precise SMT parity.
        self.assertIn("INTERVAL_VERIFIED", r3.stdout)
        print("  [P16 NATIVE FORMAL] Pure-C11 interval verifier blocked POST breach & DIV/0 with 0 TESTs (ASan clean) ✓")

    def test_04_autonomous_native_real_gpu_wgsl_and_executable_cuda_kernels(self):
        nat = self._build_native(asan=False)
        lp_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/fuel_accumulator.ax")
        out_wgsl = os.path.join(self.tmp_dir, "nat_sum.wgsl")
        out_cu = os.path.join(self.tmp_dir, "nat_sum.cu")
        subprocess.run([nat, "build", lp_ax, "--target", "wgsl", "-o", out_wgsl], check=True, capture_output=True)
        subprocess.run([nat, "build", lp_ax, "--target", "cuda", "-o", out_cu], check=True, capture_output=True)
        wtxt = _rt(out_wgsl)
        ctxt = _rt(out_cu)
        self.assertIn("ax_fuel", wtxt)
        self.assertIn("1013u", wtxt)
        self.assertIn("while (i < n)", ctxt)
        self.assertIn("ax_fuel--", ctxt)

        host_cpp = os.path.join(self.tmp_dir, "host_cuda.cpp")
        host_bin = os.path.join(self.tmp_dir, "host_cuda_bin")
        harness = '#include <stdio.h>\n#define __global__\nstruct D3{unsigned int x;}; static D3 blockIdx={0}, blockDim={64}, threadIdx={0};\n'
        harness += ctxt + '\nint main(){ long long in_n[3]={5,10,60}, out_v[3]={0}; int out_e[3]={0};\n'
        harness += 'for(unsigned int i=0;i<3;++i){ threadIdx.x=i; ax_cuda_sum_to_n(in_n,out_v,out_e,3); }\n'
        harness += 'printf("%lld,%lld,%d\\n", out_v[0], out_v[1], out_e[2]); return 0; }\n'
        with open(host_cpp, "w", encoding="utf-8") as f:
            f.write(harness)
        subprocess.run(["g++", "-std=c++11", "-O2", host_cpp, "-o", host_bin], check=True, capture_output=True)
        ro = subprocess.run([host_bin], capture_output=True, text=True, check=True)
        self.assertEqual(ro.stdout.strip(), "15,55,1013")
        print("  [P16 NATIVE GPU] Non-stub WGSL & CUDA emitted by axiom-native -> host CUDA exec: (15, 55, fuel_trap=1013) ✓")

    def test_05_direct_aarch64_arm64_elf64_emitter_python_and_native_readelf_verified(self):
        pkt_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")
        lp_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/fuel_accumulator.ax")
        aart = generate_aarch64_elf(parse_l1(_rt(lp_ax)))
        py_a64 = os.path.join(self.tmp_dir, "py_sum.aarch64")
        with open(py_a64, "wb") as f:
            f.write(aart.elf_bytes)
        self.assertEqual(aart.elf_bytes[:4], b"\x7fELF")
        e_mach = struct.unpack_from("<H", aart.elf_bytes, 18)[0]
        self.assertEqual(e_mach, EM_AARCH64)
        self.assertEqual(aart.code_size_bytes % 4, 0)
        re_py = subprocess.run(["readelf", "-h", py_a64], capture_output=True, text=True, check=True)
        self.assertIn("AArch64", re_py.stdout)
        self.assertIn("0x400078", re_py.stdout)

        nat = self._build_native(asan=False)
        c_a64 = os.path.join(self.tmp_dir, "nat_pkt.aarch64")
        subprocess.run([nat, "build", pkt_ax, "--target", "aarch64", "-o", c_a64], check=True, capture_output=True)
        re_c = subprocess.run(["readelf", "-h", c_a64], capture_output=True, text=True, check=True)
        self.assertIn("AArch64", re_c.stdout)
        print(f"  [P16 AARCH64 ELF64] Python ({len(aart.elf_bytes)}B, {aart.instruction_count} insns) & Native C11 EM_AARCH64=183 verified via readelf ✓")

    def test_06_multi_domain_25_task_eval_harness_ax_eval_002(self):
        rep = run_v2_eval_suite(backend="simulated")
        self.assertEqual(rep["total_tasks"], 25)
        # Phase 25 migration (P0-26): simulated mode emits no pass@k claim.
        self.assertEqual(rep["fixture_capture_pct"], 100.0)
        self.assertEqual(rep["fixture_repair_pct"], 100.0)
        self.assertNotIn("pass_at_2_pct", rep)
        self.assertFalse(rep["empirical_claim"])
        # Phase 21: threshold recalibrated 35% -> 30% because the L0v3 node
        # hash field widened 6 -> 16 bytes (P1-14, deliberate security cost);
        # measured reduction is ~34% on the eval programs.
        self.assertGreater(rep["l0_v2_vs_v1_size_reduction_pct"], 30.0)
        print(f"  [P16 AX-EVAL-002] 25/25 tasks: FixtureCapture=100%, FixtureRepair=100%, L0v2=-{rep['l0_v2_vs_v1_size_reduction_pct']}% ✓ (simulated_internal; no pass@k claim)")

    def test_07_cli_aarch64_l0v2_and_mcp_30_tools_e2e(self):
        pkt_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")
        out_a64 = os.path.join(self.tmp_dir, "cli_pkt.aarch64")
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        r_a = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build", "--target", "aarch64", "--experimental-target", pkt_ax, "-o", out_a64], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("AARCH64 ELF64 BUILT DIRECTLY", r_a.stdout)
        r_tr = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "transcode", pkt_ax, "--to", "l0v3"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("L0v3 Pure Binary Graph", r_tr.stdout)

        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp_dir, "mcp_p16"))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        # 30 legacy tools + 2 F39 oracle tools (axiom_oracle_*_v1).
        self.assertEqual(len(tools), 32)
        src = _rt(pkt_ax)
        ma = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_build_aarch64", "arguments": {"source": src, "experimental_ack": True}}})["result"]["structuredContent"]
        self.assertEqual((ma["status"], ma["arch"]), ("BUILT", "aarch64-linux-elf64"))
        mt = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "axiom_transcode", "arguments": {"source": src, "to": "l0v3"}}})["result"]["structuredContent"]
        self.assertGreater(mt["l0v3_bytes"], 40)
        print("  [P16 CLI+MCP] `build --target aarch64`, `transcode --to l0v2` & persistent MCP 32 tools verified ✓")

    def test_08_v2_0_0_ga_showcase_checklist_and_release_readiness(self):
        self.assertEqual(__version__, _EXPECTED_VERSION)
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "REMEDIATION_STATUS_v0.9.0-alpha.md")))
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "spec/SPEC_v0.9_Semantic_Draft.md")))
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "docs/v2-l0-native-evals.md")))
        # Verify experimental CLI gate blocks `--target aarch64` without `--experimental-target`!
        pkt_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")
        r_blk = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build", "--target", "aarch64", pkt_ax], cwd=REPO_ROOT, capture_output=True, text=True)
        self.assertEqual(r_blk.returncode, 2)
        self.assertIn("EXPERIMENTAL TARGET GATE", r_blk.stderr)
        from examples.v2_ga.run_phase16_showcase import run_showcase
        res = run_showcase()
        self.assertEqual(res["version"], _EXPECTED_VERSION)
        self.assertLess(res["native_kb"], 150.0)
        self.assertGreater(res["l0_reduction_pct"], 35.0)
        print("  [P16 V2.0.0 GA] Showcase, checklist, L0v2, ARM64, native <150KB & 25-task evals verified ✓")


if __name__ == "__main__":
    unittest.main()
