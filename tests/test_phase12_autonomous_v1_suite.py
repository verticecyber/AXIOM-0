"""Phase 12 Autonomous Native Compiler & Multi-Backend (x86-64 ELF64, Wasm, WGSL, CUDA) Suite (v1.0.0)."""
import base64, json, os, shutil, subprocess, sys, tempfile, time, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
import tomllib as _tomllib
_EXPECTED_VERSION = _tomllib.load(open(REPO_ROOT + "/pyproject.toml", "rb"))["project"]["version"]

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc import __version__
from axiomc.experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
from tests.operator_fixture import operator_cache_kwargs
from axiomc.codegen_wasm import generate_wasm_module
from axiomc.codegen_x86_64 import generate_x86_64_elf
from axiomc.ir import decode_l0_binary
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.resources import get_native_compiler_source_path
from axiomc.wasm_vm import AxiomWasmVM


class TestAxiomPhase12AutonomousV1(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p12_")
        self.cache = AxiomMerkleCache(cache_dir=os.path.join(self.tmp_dir, "cache"), **operator_cache_kwargs())

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _build_native_compiler(self, asan: bool = False) -> str:
        out_p = os.path.join(self.tmp_dir, "axiom-native-asan" if asan else "axiom-native")
        cmd = ["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror"]
        if asan:
            cmd.extend(["-fsanitize=address,undefined", "-fno-omit-frame-pointer"])
        cmd.extend([get_native_compiler_source_path(), "-o", out_p])
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        if not asan:
            subprocess.run(["strip", out_p], check=True)
        return out_p

    def test_01_direct_x86_64_elf64_zero_toolchain_readelf_and_traps(self):
        # Verify direct x86-64 ELF64 emission (zero GCC/AS/LD) + readelf + arithmetic/div0/guard/fuel traps!
        trap_src = """!AXIOM v0.1 @verified
@node #safe_ratio
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE:  a >= -1000000 AND a <= 1000000
    POST: OUT >= -1000000
  BODY:
    %0 = GUARD (b != 0) ELSE RET Rejected(0)
    %1 = DIV [a, b]
    RET %1
"""
        xart = generate_x86_64_elf(parse_l1(trap_src))
        self.assertTrue(xart.elf_bytes.startswith(b"\x7fELF\x02\x01\x01"))
        self.assertLess(len(xart.elf_bytes), 4096)
        bin_p = os.path.join(self.tmp_dir, "ratio_x86")
        with open(bin_p, "wb") as f:
            f.write(xart.elf_bytes)
        os.chmod(bin_p, 0o755)

        re_hdr = subprocess.run(["readelf", "-h", bin_p], capture_output=True, text=True, check=True).stdout
        self.assertIn("ELF64", re_hdr)
        self.assertIn("X86-64", re_hdr)

        r_ok = subprocess.run([bin_p, "-420", "10"], capture_output=True, text=True, check=True)
        self.assertEqual(r_ok.stdout.strip(), "OK(val=-42, err=0)")
        r_rej = subprocess.run([bin_p, "100", "0"], capture_output=True, text=True)
        self.assertEqual(r_rej.returncode, 1)
        self.assertEqual(r_rej.stdout.strip(), "REJECTED(val=0, err=1001)")
        print(f"\n  [P12 X86-64] Direct ELF64 ({len(xart.elf_bytes)} B, zero-gcc/zero-ld) readelf OK, val=-42 & guard trap 1001 ✓")

    def test_02_four_way_silicon_parity_x86_64_c11_wasm_and_autonomous(self):
        nat_bin = self._build_native_compiler(asan=False)
        cases = [
            ("examples/numeric_fuel_domains/packet_header.ax", ["0x4500"], [0x4500], 20),
            ("examples/numeric_fuel_domains/finance_settlement.ax", ["10000"], [10000], 11500),
            ("examples/numeric_fuel_domains/fuel_accumulator.ax", ["10"], [10], 55),
        ]
        for rel_ax, cli_args, int_args, expected in cases:
            full_ax = os.path.join(REPO_ROOT, rel_ax)
            with open(full_ax, encoding="utf-8") as f:
                prog = parse_l1(f.read())

            # 1) Direct x86-64 ELF64 (Python emitter)
            bp1 = os.path.join(self.tmp_dir, os.path.basename(rel_ax) + ".py.x86")
            with open(bp1, "wb") as wf: wf.write(generate_x86_64_elf(prog).elf_bytes)
            os.chmod(bp1, 0o755)
            out1 = subprocess.run([bp1] + cli_args, capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(out1, f"OK(val={expected}, err=0)")

            # 2) Direct x86-64 ELF64 (Autonomous C11 compiler — zero Python/GCC!)
            bp2 = os.path.join(self.tmp_dir, os.path.basename(rel_ax) + ".nat.x86")
            subprocess.run([nat_bin, "build", full_ax, "--target", "x86_64", "-o", bp2], check=True, capture_output=True, text=True)
            out2 = subprocess.run([bp2] + cli_args, capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(out2, f"OK(val={expected}, err=0)")

            # 3) Native Zero-GC C11 + 4) WebAssembly 1.0
            rc, _, _, _ = self.cache.invoke_node(prog, int_args=int_args)
            rw = AxiomWasmVM(generate_wasm_module(prog).wasm_bytes).invoke(prog.nodes[0].name, int_args)
            self.assertEqual((rc.val, rw.val), (expected, expected))
        print("  [P12 PARITY] 4-Way Silicon Parity: x86-64(nat) === x86-64(py) === C11 === Wasm (20, 11500, 55) ✓")

    def test_03_autonomous_native_compiler_dod_size_under_20mb_and_startup_under_10ms(self):
        nat_bin = self._build_native_compiler(asan=False)
        sz_bytes = os.path.getsize(nat_bin)
        self.assertLess(sz_bytes, 20 * 1024 * 1024, "Autonomous binary must be < 20 MB")
        self.assertLess(sz_bytes, 256 * 1024, "Expected ultra-compact < 256 KB stripped binary")

        t0 = time.perf_counter()
        for _ in range(10):
            r = subprocess.run([nat_bin, "--version"], capture_output=True, text=True, check=True)
        avg_ms = ((time.perf_counter() - t0) / 10.0) * 1000.0
        self.assertIn("axiom-native ", r.stdout)
        self.assertLess(avg_ms, 10.0, f"Startup {avg_ms:.2f}ms exceeded 10ms DoD")

        # Verify fail-closed rejection on bad TEST vector, forbidden bitwise in @core, and unbounded LOOP!
        bad_ax = os.path.join(self.tmp_dir, "bad.ax")
        with open(bad_ax, "w", encoding="utf-8") as f:
            # Phase 22 round 2: decided POST added so the rejection under
            # test remains the TEST-vector mismatch (a POST-less program is
            # now rejected earlier as vacuous, by design).
            f.write("!AXIOM v0.1 @core\n@node #lazy\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT == 0\n    TEST: [10] => 20\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
        r_bad = subprocess.run([nat_bin, "check", bad_ax], capture_output=True, text=True)
        self.assertEqual(r_bad.returncode, 1)
        self.assertIn("SPEC_TEST_VECTOR_CHECK", r_bad.stderr)
        print(f"  [P12 AUTON-DOD] Single binary={sz_bytes/1024:.1f} KB (<<20MB ✓), startup={avg_ms:.2f} ms (<10ms ✓), fail-closed gate OK ✓")

    def test_04_autonomous_compiler_zero_python_multi_backend_wasm_l0_wgsl_cuda(self):
        nat_bin = self._build_native_compiler(asan=False)
        pkt_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")

        # Emit Wasm 1.0 directly from C11 binary & execute on AxiomWasmVM
        out_w = os.path.join(self.tmp_dir, "nat_pkt.wasm")
        subprocess.run([nat_bin, "build", pkt_ax, "--target", "wasm", "-o", out_w], check=True, capture_output=True, text=True)
        with open(out_w, "rb") as wf: wb = wf.read()
        self.assertTrue(wb.startswith(b"\x00asm\x01\x00\x00\x00"))
        self.assertEqual(AxiomWasmVM(wb).invoke("parse_ipv4_ihl_bytes", [0x4500]).val, 20)

        # Emit L0 binary directly from C11 binary & decode with Python L0 SHA-256 verifier!
        out_l0 = os.path.join(self.tmp_dir, "nat_pkt.l0")
        subprocess.run([nat_bin, "transcode", pkt_ax, "-o", out_l0], check=True, capture_output=True, text=True)
        with open(out_l0, "rb") as lf: l0_blob = lf.read()
        dec_prog = decode_l0_binary(l0_blob)
        self.assertEqual(dec_prog.nodes[0].name, "#parse_ipv4_ihl_bytes")

        # Emit WGSL & CUDA directly from C11 binary!
        out_wg, out_cu = os.path.join(self.tmp_dir, "k.wgsl"), os.path.join(self.tmp_dir, "k.cu")
        subprocess.run([nat_bin, "build", pkt_ax, "--target", "wgsl", "-o", out_wg], check=True, capture_output=True, text=True)
        subprocess.run([nat_bin, "build", pkt_ax, "--target", "cuda", "-o", out_cu], check=True, capture_output=True, text=True)
        with open(out_wg) as f: self.assertIn("@compute @workgroup_size(64)", f.read())
        with open(out_cu) as f: self.assertIn('extern "C" __global__ void', f.read())
        print("  [P12 NAT-MULTI] Autonomous C11 binary emitted verified Wasm 1.0, L0 SHA-256, WGSL & CUDA ✓")

    def test_05_gpu_kernels_wgsl_and_cuda_tensor_systems_fuel_and_host_cuda_compile(self):
        # Test WGSL & CUDA emission across @tensor, @systems, and Fuel-bounded LOOP!
        for rel in ("examples/numeric_fuel_domains/tensor_norm.ax", "examples/numeric_fuel_domains/fuel_accumulator.ax"):
            with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as f:
                prog = parse_l1(f.read())
            wg = emit_wgsl_kernel(prog)
            cu = emit_cuda_kernel(prog)
            self.assertIn("@compute @workgroup_size(64)", wg.source_code)
            self.assertIn('extern "C" __global__ void', cu.source_code)

        # Syntax & semantic verification of generated CUDA kernel body using host GCC C++ compatibility stub!
        with open(os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/fuel_accumulator.ax"), encoding="utf-8") as f:
            cu_lp = emit_cuda_kernel(parse_l1(f.read()))
        harness = (
            '#include <stdio.h>\n'
            'typedef struct { unsigned int x; } dim3;\n'
            'static dim3 blockIdx = {0}, blockDim = {64}, threadIdx = {0};\n'
            '#define __global__\n'
            + cu_lp.source_code.replace('extern "C" ', '') +
            '\nint main(void) {\n'
            '  long long in_n[3] = {5, 10, 60}; long long out_v[3] = {0}; int out_e[3] = {0};\n'
            '  for (unsigned int i = 0; i < 3; ++i) { threadIdx.x = i; ax_cuda_sum_to_n(in_n, out_v, out_e, 3); }\n'
            '  printf("%lld,%d|%lld,%d|%lld,%d\\n", out_v[0], out_e[0], out_v[1], out_e[1], out_v[2], out_e[2]);\n'
            '  return 0;\n}\n'
        )
        cu_c = os.path.join(self.tmp_dir, "cuda_sim.c")
        cu_b = os.path.join(self.tmp_dir, "cuda_sim")
        with open(cu_c, "w", encoding="utf-8") as f: f.write(harness)
        subprocess.run(["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", cu_c, "-o", cu_b, "-lm"], check=True, capture_output=True, text=True)
        r_gpu = subprocess.run([cu_b], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(r_gpu, "15,0|55,0|0,1013")
        print("  [P12 GPU WGSL/CU] WGSL & CUDA kernels verified; GPU thread fuel simulation -> (15,0 | 55,0 | 0,1013) ✓")

    def test_06_asan_ubsan_clean_autonomous_compiler_execution(self):
        nat_asan = self._build_native_compiler(asan=True)
        for rel, args_s, exp in [
            ("examples/numeric_fuel_domains/fuel_accumulator.ax", "--ints=10", "OK(val=55, err=0)"),
            ("examples/numeric_fuel_domains/finance_settlement.ax", "--ints=100.00", "OK(val=11500, err=0)"),
            ("examples/numeric_fuel_domains/packet_header.ax", "--ints=0x4500", "OK(val=20, err=0)"),
        ]:
            fp = os.path.join(REPO_ROOT, rel)
            r1 = subprocess.run([nat_asan, "run", fp, args_s], capture_output=True, text=True, check=True)
            self.assertIn(exp, r1.stdout)
            self.assertEqual(r1.stderr.strip(), "")
            r2 = subprocess.run([nat_asan, "build", fp, "--target", "x86_64", "-o", os.path.join(self.tmp_dir, "o.x86")], capture_output=True, text=True, check=True)
            self.assertEqual(r2.stderr.strip(), "")
        print("  [P12 ASAN/UBSAN] Autonomous compiler (`axiom_native.c`) 0 ASan/UBSan/LSan errors across all domains ✓")

    def test_07_cli_multibackend_build_compiler_and_mcp_14_tools_e2e(self):
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        lp_ax = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/fuel_accumulator.ax")
        out_x86 = os.path.join(self.tmp_dir, "cli_sum.x86")
        out_comp = os.path.join(self.tmp_dir, "cli_axiom_native")

        r_bx = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build", "--target", "x86_64", lp_ax, "-o", out_x86], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("X86-64 ELF64 BUILT DIRECTLY ✓", r_bx.stdout)
        self.assertEqual(subprocess.run([out_x86, "10"], capture_output=True, text=True, check=True).stdout.strip(), "OK(val=55, err=0)")

        r_bc = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "build-compiler", "-o", out_comp, "--strip"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("AUTONOMOUS COMPILER BUILT ✓", r_bc.stdout)

        r_wg = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-wgsl", "--experimental-target", lp_ax], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("@compute @workgroup_size(64)", r_wg.stdout)

        # MCP 14 tools!
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp_dir, "mcp_v1"))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        self.assertGreaterEqual(len(tools), 14)
        with open(lp_ax, encoding="utf-8") as f: lp_src = f.read()
        mx = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_build_x86_64", "arguments": {"source": lp_src}}})["result"]["structuredContent"]
        self.assertTrue(base64.b64decode(mx["elf_base64"]).startswith(b"\x7fELF\x02\x01\x01"))
        mg = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "axiom_emit_gpu", "arguments": {"source": lp_src, "target": "cuda", "experimental_ack": True}}})["result"]["structuredContent"]
        self.assertIn("__global__ void ax_cuda_sum_to_n", mg["source_code"])
        print("  [P12 CLI+MCP] `build --target x86_64`, `build-compiler`, `emit-wgsl/cuda` & MCP 14 tools verified ✓")

    def test_08_phase12_showcase_and_v1_0_0_release_readiness(self):
        self.assertEqual(__version__, _EXPECTED_VERSION)
        from examples.autonomous_v1.run_phase12_showcase import run_showcase
        res = run_showcase()
        self.assertLess(res["native_bin_bytes"], 20 * 1024 * 1024)
        self.assertLess(res["startup_ms"], 10.0)
        self.assertEqual(res["x86_10"], "OK(val=55, err=0)")
        self.assertEqual(res["x86_60"], "ERR(val=0, err=1013)")
        self.assertEqual((res["c11_10"], res["wasm_10"]), (55, 55))
        print(f"  [P12 V1.0.0 GA] Showcase 4-way parity & v1.0.0 release readiness verified ✓")


if __name__ == "__main__":
    unittest.main()
