"""Post-cycle adversarial audit regressions (2026-12-14, HEAD 81b0af4).

AX-A-001: PROVED without a POST obligation (@core and every theory).
AX-A-002: PROVED with zero feasible normal exits (contradictory GUARDs).
AX-D-001: C11 parser accepts source truncated at POST: (constant binary).
AX-C-001: Merkle cache manifest/.c writes follow planted symlinks.
AX-H-001: public site status lagging the repository (21–25 closed).
AX-H-002: UNKNOWN_TIMEOUT flake on the nonlinear-MUL red-team case.
AX-H-003: playground PRE-contradiction detector too narrow.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.registry import AxiomMerkleRegistry, RegistryVerificationError
from axiomc.smt_verifier import verify_node_smt, verify_program_smt

CORE_SRC = (
    "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
    "  BUDGET: []\n  SPEC:\n{spec}  BODY:\n    %0 = VAL x\n    RET %0\n"
)


def _core(spec_lines):
    spec = "".join(f"    {line}\n" for line in spec_lines)
    return CORE_SRC.format(spec=spec)


def _status(src):
    return verify_program_smt(parse_l1(src))[0].status


class TestPostCycleAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_postcycle_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- AX-A-001: no PROVED without POST -------------------------------
    def test_proved_requires_real_post(self):
        self.assertEqual(_status(_core([])), "REJECTED")
        self.assertEqual(_status(_core(["PRE: x >= 0 AND x <= 10"])), "REJECTED")
        self.assertEqual(_status(_core(["INV: x == x"])), "REJECTED")
        self.assertEqual(_status(_core(["TEST: [0] => 0"])), "REJECTED")
        self.assertEqual(
            _status(_core(["PRE: x >= 0 AND x <= 10", "POST: OUT >= 999"])), "REJECTED")
        self.assertEqual(
            _status(_core(["PRE: x >= 0 AND x <= 10", "POST: OUT >= 0"])), "PROVED")

    def test_malformed_post_never_proved(self):
        src = _core(["PRE: x >= 0 AND x <= 10", "POST: OUT ~~~ 0"])
        try:
            status = _status(src)
        except Exception:
            return  # parser rejection is also fail-closed
        self.assertNotEqual(status, "PROVED")

    def test_registry_publish_rejects_missing_post(self):
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(_core(["PRE: x >= 0 AND x <= 10"]))

    def test_missing_post_rejected_in_systems_tensor_finance(self):
        systems_no_post = (
            "!AXIOM v0.1 @systems\n@node #n\n  IN: [h: UInt8]\n  OUT: UInt8\n  CAPS: []\n"
            "  BUDGET: []\n  SPEC:\n    PRE: h >= 0 AND h <= 255\n  BODY:\n    %0 = BAND [h, 15]\n    RET %0\n")
        self.assertEqual(_status(systems_no_post), "REJECTED")
        tensor_no_post = (
            "!AXIOM v0.1 @tensor\n@node #n\n  IN: [x: Float64]\n  OUT: Float64\n  CAPS: []\n"
            "  BUDGET: []\n  SPEC:\n    PRE: x >= -10.0 AND x <= 10.0\n  BODY:\n    %0 = FABS [x]\n    RET %0\n")
        self.assertEqual(_status(tensor_no_post), "REJECTED")
        finance_no_post = (
            "!AXIOM v0.1 @finance\n@node #n\n  IN: [s: Decimal<2>]\n  OUT: Decimal<2>\n  CAPS: []\n"
            "  BUDGET: []\n  SPEC:\n    PRE: s >= 0.00 AND s <= 1000.00\n  BODY:\n    %0 = DADD [s, 1.00]\n    RET %0\n")
        self.assertEqual(_status(finance_no_post), "REJECTED")

    # ---- AX-A-002: PROVED requires a feasible normal exit ----------------
    def test_contradictory_guards_never_proved(self):
        contra = (
            "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
            "  BUDGET: []\n  SPEC:\n    POST: OUT >= 0\n  BODY:\n"
            "    %g1 = GUARD (x >= 0) ELSE RET Rejected(0)\n"
            "    %g2 = GUARD (x < 0) ELSE RET Rejected(0)\n"
            "    %0 = VAL x\n    RET %0\n")
        self.assertEqual(_status(contra), "REJECTED")

    def test_feasible_guard_reaches_proved(self):
        feasible = (
            "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
            "  BUDGET: []\n  SPEC:\n    PRE: x >= -10 AND x <= 10\n    POST: OUT >= 0\n  BODY:\n"
            "    %g1 = GUARD (x >= 0) ELSE RET Rejected(0)\n"
            "    %0 = VAL x\n    RET %0\n")
        self.assertEqual(_status(feasible), "PROVED")

    def test_unsatisfiable_pre_rejected(self):
        self.assertEqual(
            _status(_core(["PRE: x >= 5 AND x <= 3", "POST: OUT >= 0"])), "REJECTED")

    def test_systems_contradictory_guards_rejected(self):
        src = (
            "!AXIOM v0.1 @systems\n@node #n\n  IN: [h: UInt8]\n  OUT: UInt8\n  CAPS: []\n"
            "  BUDGET: []\n  SPEC:\n    POST: OUT >= 0 AND OUT <= 15\n  BODY:\n"
            "    %g1 = GUARD (h >= 10) ELSE RET Rejected(0)\n"
            "    %g2 = GUARD (h < 10) ELSE RET Rejected(0)\n"
            "    %0 = BAND [h, 15]\n    RET %0\n")
        self.assertEqual(_status(src), "REJECTED")

    def test_tensor_contradictory_guards_rejected(self):
        src = (
            "!AXIOM v0.1 @tensor\n@node #n\n  IN: [x: Float64]\n  OUT: Float64\n  CAPS: []\n"
            "  BUDGET: []\n  SPEC:\n    PRE: x >= -10.0 AND x <= 10.0\n    POST: OUT >= 0.0\n  BODY:\n"
            "    %g1 = GUARD (x >= 1.0) ELSE RET Rejected(0)\n"
            "    %g2 = GUARD (x < 1.0) ELSE RET Rejected(0)\n"
            "    %0 = FABS [x]\n    RET %0\n")
        self.assertEqual(_status(src), "REJECTED")

    # ---- AX-H-002: nonlinear case rejects fast and deterministically -----
    def test_nonlinear_mul_rejected_fast(self):
        nonlin = (
            "!AXIOM v0.1 @verified\n@node #nl\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n"
            "  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n"
            "    PRE: a >= -10 AND b >= -10\n    POST: OUT >= 0\n  BODY:\n"
            "    %0 = MUL [a, b]\n    RET %0\n")
        t0 = time.perf_counter()
        status = verify_node_smt(parse_l1(nonlin).nodes[0]).status
        elapsed = time.perf_counter() - t0
        self.assertEqual(status, "REJECTED")
        self.assertLess(elapsed, 2.0)

    # ---- AX-D-001: C11 truncation ----------------------------------------
    @classmethod
    def setUpClass(cls):
        cls._class_tmp = tempfile.mkdtemp(prefix="ax_native_rt_")
        cls.native = os.path.join(cls._class_tmp, "axiom-native")
        src_c = os.path.join(REPO_ROOT, "native", "axiom_native.c")
        subprocess.run(
            ["gcc", "-std=c11", "-O2", "-g", "-fsanitize=address,undefined",
             "-fno-omit-frame-pointer", "-Wall", "-Wextra", "-Werror",
             src_c, "-o", cls.native, "-lm"],
            check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._class_tmp, ignore_errors=True)

    _FULL_SRC = (
        "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
        "  BUDGET: []\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 0\n"
        "  BODY:\n    %0 = VAL x\n    RET %0\n")

    def _run_native(self, *args):
        return subprocess.run([self.native, *args], capture_output=True, text=True)

    def test_c11_truncated_post_prefixes_rejected(self):
        data = self._FULL_SRC.encode("utf-8")
        self.assertEqual(len(data), 170)
        for n in (126, 127):
            path = os.path.join(self.tmp, f"prefix{n}.ax")
            with open(path, "wb") as fh:
                fh.write(data[:n])
            self.assertNotEqual(self._run_native("check", path).returncode, 0, f"prefix {n}")
            out = os.path.join(self.tmp, f"prefix{n}.bin")
            self.assertNotEqual(
                self._run_native("build", path, "--target", "x86_64", "-o", out).returncode, 0,
                f"prefix {n} build")

    def test_c11_all_prefixes_only_complete_accepted(self):
        data = self._FULL_SRC.encode("utf-8")
        accepted = []
        path = os.path.join(self.tmp, "prefix.ax")
        for n in range(len(data) + 1):
            with open(path, "wb") as fh:
                fh.write(data[:n])
            if self._run_native("check", path).returncode == 0:
                accepted.append(n)
        # 169 = complete source without the trailing newline; 170 = full.
        self.assertEqual(accepted, [169, 170])

    def test_c11_full_source_builds_and_runs(self):
        path = os.path.join(self.tmp, "full.ax")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self._FULL_SRC)
        exe = os.path.join(self.tmp, "full.bin")
        r = self._run_native("build", path, "--target", "x86_64", "-o", exe)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r5 = subprocess.run([exe, "5"], capture_output=True, text=True)
        self.assertIn("OK(val=5, err=0)", r5.stdout)

    # ---- AX-C-001: cache writes never follow planted symlinks ------------
    def test_cache_manifest_and_c_symlinks_not_followed(self):
        cache_dir = os.path.join(self.tmp, "cache")
        src_ok = _core(["PRE: x >= 0 AND x <= 10", "POST: OUT >= 0"])
        cache = AxiomMerkleCache(cache_dir=cache_dir)
        art = cache.build_verified(src_ok)
        man_p = os.path.join(cache_dir, f"{art.cache_key}.json")
        canary_m = os.path.join(self.tmp, "canary_manifest.txt")
        canary_c = os.path.join(self.tmp, "canary_c.txt")
        for canary, target in ((canary_m, man_p), (canary_c, art.c_path)):
            with open(canary, "w", encoding="utf-8") as fh:
                fh.write("KEEP-ME")
            os.remove(target)
            os.symlink(canary, target)
        cache2 = AxiomMerkleCache(cache_dir=cache_dir)
        art2 = cache2.build_verified(src_ok)
        self.assertFalse(art2.cache_hit)
        for canary in (canary_m, canary_c):
            with open(canary, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "KEEP-ME")
        self.assertFalse(os.path.islink(man_p))
        self.assertFalse(os.path.islink(art.c_path))

    # ---- AX-H-001 / AX-H-003: site sources --------------------------------
    def test_site_status_matches_repository(self):
        def read(rel):
            with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fh:
                return fh.read()

        status = read("docs/study/status.html")
        self.assertNotIn("Released, not started", status)
        # F36 truth sync: 17-35 Closed (Verified), F36 READY_FOR_REAUDIT,
        # F37 Planned; no stale corrective-round or Planned leftovers.
        self.assertNotIn("21 · AX-MERKLE-SEC</td><td>Content-addressed identity</td><td><code>65d479f</code></td><td>2026-12-14</td><td>Planned</td>", status)
        self.assertNotIn("22 · AX-NATIVE-SAFE</td><td>Native compiler memory safety</td><td><code>71eab72</code></td><td>2026-12-14</td><td>Planned</td>", status)
        self.assertNotIn("corrective round 8 in progress", status)
        self.assertNotIn("27 · AX-FUZZ-PROPERTY</td><td>Fuzz requires an output property</td><td><code>24abd7e9</code></td><td>2026-12-17</td><td>Planned</td>", status)
        self.assertNotIn("28 · AX-FIRST-CONTACT</td><td>Executable quickstart, typed receipts</td><td><code>7338103d</code></td><td>2026-12-17</td><td>Planned</td>", status)
        self.assertNotIn("29 · AX-DIAGNOSTICS</td><td>Localized LSP diagnostics</td><td><code>c9be9b4f</code></td><td>2026-12-19</td><td>Planned</td>", status)
        # Canonical rows now carry audited commit + closing date
        # between scope and state (adoption-friction round).
        for row in (
            "<td>21 · AX-MERKLE-SEC</td><td>Content-addressed identity</td><td><code>65d479f</code></td><td>2026-12-14</td><td>Closed (Verified)</td>",
            "<td>25 · AX-EVAL-REAL</td><td>Live models, real token accounting</td><td><code>8103b9c</code></td><td>2026-12-14</td><td>Closed (Verified), Round 2 — live runs still pending external execution (fail-closed unavailable; does not reopen the phase)</td>",
            "<td>26 · AX-TIER-FIDELITY</td>",
            "<td>35 · AX-DOC-EXAMPLES</td><td>Complete documentation and thirty real use cases</td><td><code>348685d2</code></td><td>2026-12-21</td><td>Closed (Verified)</td>",
            "<td>36 · AX-SITE-TRUTH-AND-AI-FIRST</td><td>Single truth on the live site, AI-only surface, post-F35 hardening</td><td><code>87422bc9</code></td><td>2026-12-21</td><td>Closed (Verified)</td>",
            "<td>37 · AX-AGENT-MODE</td><td>Agent-first documentation surfaces and clean Markdown mirrors</td><td><code>59123bd4</code></td><td>2026-12-22</td><td>Closed (Verified)</td>",
        ):
            self.assertIn(row, status)
        live_llms = read("docs/llms.txt")
        self.assertNotIn("may lag", live_llms)
        self.assertNotIn("generated 2026-12-13", live_llms)
        agent_index = json.loads(read("docs/agent-index.json"))
        self.assertIn(f"Status: {agent_index['status']}\n", live_llms)
        for phase in range(17, 45):
            self.assertEqual(agent_index["metadata"]["phase_status"][str(phase)],
                             "CLOSED_VERIFIED", phase)
        self.assertEqual(live_llms, read("llms.txt"))
        self.assertEqual(live_llms, read("docs/documentacao/llms.txt"))
        self.assertIn("documentacao/llms.txt", live_llms)
        self.assertIn("documentacao/exemplos/00-indice/", live_llms)
        for surface in ("docs/llms.txt", "llms.txt", "AGENTS.md"):
            self.assertNotIn("Phase 36 READY_FOR_REAUDIT", read(surface), surface)
        # No F36-as-READY leak (the generic protocol term in prose is
        # legitimate documentation of the lifecycle, not a status).
        self.assertNotIn("36 · AX-SITE-TRUTH-AND-AI-FIRST</td><td>Single truth on the live site, AI-only surface, post-F35 hardening</td><td>READY_FOR_REAUDIT</td>", status)
        self.assertNotIn("Phase 36 (AX-SITE-TRUTH-AND-AI-FIRST) is delivered READY_FOR_REAUDIT", status)
        agents = read("docs/study/agents.html")
        self.assertNotIn("and it is not closed", agents)
        self.assertNotIn("has not started", agents)
        self.assertIn("axucan2", agents)
        import importlib.util as _ilu
        builder_path = os.path.join(REPO_ROOT, "scripts", "build_documentacao.py")
        spec = _ilu.spec_from_file_location("_ax_status_builder", builder_path)
        status_builder = _ilu.module_from_spec(spec)
        spec.loader.exec_module(status_builder)
        status_line = status_builder.STATUS_LINE
        closed = chr(96) + "CLOSED_VERIFIED" + chr(96)
        self.assertIn("Fases 17–25 " + closed, status_line)
        self.assertIn("Fase 26 " + closed, status_line)
        self.assertIn("AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md", status_line)

    def test_playground_detector_generic_and_executable(self):
        with open(os.path.join(REPO_ROOT, "docs", "study", "site.js"),
                  encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("matchAll", js)
        self.assertNotIn(r"(\w+)\s*>\s*0\s+AND\s+\1\s*<\s*0", js)
        node = shutil.which("node")
        if not node:
            self.skipTest("node unavailable: detector validated statically")
        harness = r"""
global.document = { querySelector: () => null, querySelectorAll: () => [], addEventListener: () => {}, removeEventListener: () => {}, activeElement: null };
global.location = { pathname: "/study/index.html" };
const fs = require("fs");
eval(fs.readFileSync(process.argv[2], "utf8"));
function prog(pre) {
  return "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: " + pre + "\n    POST: OUT >= 0\n  BODY:\n    %0 = VAL x\n    RET %0\n";
}
const cases = [
  ["x > 0 AND x < 0", false], ["x > 5 AND x < 3", false],
  ["x >= 0 AND x <= 10", true], ["x >= 5 AND x < 5", false],
  ["x > 5 AND x <= 5", false], ["x == 5 AND x >= 0", true],
  ["x > 5 AND x == 5", false], ["0 >= x AND x > 2", false],
  ["x >= -10 AND x <= -20", false], ["x >= -10 AND x <= 10", true],
];
let fail = 0;
for (const [pre, want] of cases) {
  const r = check(prog(pre));
  if (r.ok !== want) { fail++; console.log("FAIL", pre, r); }
}
process.exit(fail ? 1 : 0);
"""
        harness_path = os.path.join(self.tmp, "sitejs_harness.js")
        with open(harness_path, "w", encoding="utf-8") as fh:
            fh.write(harness)
        r = subprocess.run(
            [node, harness_path, os.path.join(REPO_ROOT, "docs", "study", "site.js")],
            capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
