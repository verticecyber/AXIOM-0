"""Phase 22 (AX-NATIVE-SAFE): native-subset matrix for axiom-native.

Normative table: docs/native-subset-matrix.md. Gate discipline:
check/build/run reject constructs outside the subset with rc=2
(UNSUPPORTED_IN_NATIVE_SUBSET); hash/transcode are not verdicts and
stay ungated. Syntax/hostile-input hardening is rc=1 fail-closed.
"""
import concurrent.futures
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import parse_l1
from axiomc.resources import get_native_compiler_source_path


def _prog(body, *, profile="@core", params="x: Int64", out="Int64", caps="[]",
          budget="[]", pre=None, post="OUT >= 0", extra_decls="", tier_line="",
          node_name="#n", extra_nodes=""):
    spec = ""
    if pre is not None or post is not None:
        spec = "  SPEC:\n"
        if pre is not None:
            spec += f"    PRE: {pre}\n"
        if post is not None:
            spec += f"    POST: {post}\n"
    return (
        f"!AXIOM v0.1 {profile}\n{extra_decls}"
        f"@node {node_name}\n  IN: [{params}]\n  OUT: {out}\n  CAPS: {caps}\n  BUDGET: {budget}\n"
        f"{tier_line}{spec}  BODY:\n{body}{extra_nodes}"
    )


SIMPLE = _prog(
    "    %0 = ADD [x, 1]\n    RET %0\n",
    pre="x >= 0 AND x <= 10",
)
LOOP_PROG = _prog(
    "    %i = VAL 0\n"
    "    %r = LOOP [i: 0] WHILE (i < n) STEP [i: i + 1] YIELD %i\n"
    "    RET %r\n",
    params="n: Int64",
    pre="n >= 0 AND n <= 50",
    budget="[Steps<=50]",
)


class TestNativeSubsetMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bin_dir = tempfile.mkdtemp(prefix="ax_p22_bin_")
        cls.nat_bin = os.path.join(cls.bin_dir, "axiom-native-asan")
        subprocess.run(
            ["gcc", "-std=c11", "-O1", "-g", "-fno-omit-frame-pointer",
             "-fsanitize=address,undefined", "-Wall", "-Wextra", "-Werror",
             get_native_compiler_source_path(), "-o", cls.nat_bin],
            check=True, capture_output=True, text=True,
        )

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.bin_dir, ignore_errors=True)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p22_case_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_native(self, src, cmd="check", extra=None, timeout=10):
        p = os.path.join(self.tmp, "probe.ax")
        mode = "wb" if isinstance(src, bytes) else "w"
        with open(p, mode) as fh:
            fh.write(src)
        env = {
            **os.environ,
            "ASAN_OPTIONS": "detect_leaks=1:halt_on_error=1:abort_on_error=1",
            "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=1:abort_on_error=1",
        }
        return subprocess.run(
            [self.nat_bin, cmd, p] + (extra or []),
            env=env, capture_output=True, text=True, timeout=timeout,
        )

    def assertClean(self, r, allowed=(0, 1, 2)):
        self.assertIn(r.returncode, allowed, f"rc={r.returncode} stderr={r.stderr[:300]}")
        self.assertNotIn("AddressSanitizer", r.stderr)
        self.assertNotIn("runtime error:", r.stderr)

    # ---- gate: unsupported constructs -> rc=2 on check -------------------
    def test_gate_rejects_declarations_outside_subset(self):
        decls = {
            "@type ": "@type #T\n  BASE: Int64\n",
            "@cap ": "@cap #V\n  ALLOW: [Safe]\n  DENY: []\n",
            "@extern ": "@extern #ext\n  CAP: #V\n  OP: Read\n  ABI: C\n  SYMBOL: \"ax_read\"\n  IN: [x: Int64]\n  OUT: Int64<Origin:External>\n  BUDGET: []\n",
            "@infer ": "@infer #risk\n  IN: [x: Int64]\n  OUT: Int64<Origin:Model, Conf>=0.50>\n  MODEL: Capability[Score]\n  BUDGET: []\n  PROMPT: \"score\"\n  VERIFY: OUT >= 0\n  FALLBACK: Return(0)\n",
        }
        for prefix, decl in decls.items():
            with self.subTest(decl=prefix):
                r = self.run_native(_prog("    %0 = ADD [x, 1]\n    RET %0\n", pre="x >= 0 AND x <= 10", extra_decls=decl))
                self.assertClean(r)
                self.assertEqual(r.returncode, 2, r.stderr[:200])
                self.assertIn("UNSUPPORTED_IN_NATIVE_SUBSET", r.stderr)

    def test_gate_rejects_effectful_call_caps_and_unsupported_opcodes(self):
        cases = {
            "cap node": _prog(
                "    %0 = CALL v.Safe [x]\n    RET %0\n",
                params="x: Int64, v: @cap#V", caps="[#V]", pre="x >= 0 AND x <= 10"),
            "effectful call": _prog(
                "    %0 = CALL v.Pay [x]\n    RET %0\n", pre="x >= 0 AND x <= 10"),
            "infer opcode": _prog(
                "    %0 = INFER #risk [x]\n    RET %0\n", pre="x >= 0 AND x <= 10"),
            "map opcode": _prog(
                "    %0 = MAP [#f, x]\n    RET %0\n", pre="x >= 0 AND x <= 10"),
            "hole opcode": _prog(
                "    %0 = HOLE #h [x]\n    RET %0\n", pre="x >= 0 AND x <= 10"),
        }
        for name, src in cases.items():
            with self.subTest(case=name):
                r = self.run_native(src)
                self.assertClean(r)
                self.assertEqual(r.returncode, 2, r.stderr[:200])
                self.assertIn("UNSUPPORTED_IN_NATIVE_SUBSET", r.stderr)

    def test_gate_rejects_types_params_args_tier_and_cycles(self):
        cases = {
            "float param": _prog("    %0 = VAL x\n    RET %0\n", params="x: Float32", out="Float32", pre="x >= 0 AND x <= 10"),
            "str param": _prog("    %0 = VAL x\n    RET %0\n", params="x: Str", out="Str", pre=None, post=None),
            "seven params": _prog(
                "    %0 = ADD [a, b]\n    RET %0\n",
                params="a: Int64, b: Int64, c: Int64, d: Int64, e: Int64, f: Int64, g: Int64",
                pre="a >= 0 AND a <= 10"),
            "runtime tier": _prog(
                "    %0 = ADD [x, 1]\n    RET %0\n", pre="x >= 0 AND x <= 10",
                tier_line="  TIER: RUNTIME_CHECKED\n"),
        }
        for name, src in cases.items():
            with self.subTest(case=name):
                r = self.run_native(src)
                self.assertClean(r)
                self.assertEqual(r.returncode, 2, r.stderr[:200])
        # Mutual cycle and self-cycle are both outside the subset.
        mutual = _prog(
            "    %0 = CALL #b [x]\n    RET %0\n",
            extra_nodes="@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL #n [x]\n    RET %0\n",
            pre="x >= 0 AND x <= 10",
        )
        r = self.run_native(mutual)
        self.assertClean(r)
        self.assertEqual(r.returncode, 2, r.stderr[:200])

    def test_hash_and_transcode_stay_ungated(self):
        src = _prog(
            "    %0 = INFER #risk [x]\n    RET %0\n", pre="x >= 0 AND x <= 10")
        r = self.run_native(src, cmd="hash")
        self.assertClean(r, allowed=(0,))
        self.assertTrue(r.stdout.strip().startswith("#n #h3_"), r.stdout)
        out_l0 = os.path.join(self.tmp, "o.l0")
        r2 = self.run_native(src, cmd="transcode", extra=["--v3", "-o", out_l0])
        self.assertClean(r2, allowed=(0,))
        with open(out_l0, "rb") as fh:
            self.assertEqual(fh.read(4), b"AX0\x03")

    # ---- check verdict semantics ------------------------------------------
    def test_check_interval_verified_and_json_status(self):
        r = self.run_native(SIMPLE)
        self.assertClean(r, allowed=(0,))
        self.assertIn("INTERVAL_VERIFIED", r.stdout)
        rj = self.run_native(SIMPLE, extra=["--json"])
        self.assertClean(rj, allowed=(0,))
        self.assertEqual(json.loads(rj.stdout)["status"], "INTERVAL_VERIFIED")

    def test_check_rejects_undecided_post_inv_and_runtime_tier_build_ok(self):
        undecided_inv = _prog(
            "    %0 = ADD [x, 1]\n    RET %0\n", pre="x >= 0 AND x <= 10")
        undecided_inv = undecided_inv.replace(
            "    POST: OUT >= 0\n", "    POST: OUT >= 0\n    INV: y >= 0\n")
        r = self.run_native(undecided_inv)
        self.assertClean(r)
        self.assertEqual(r.returncode, 1, r.stderr[:200])
        self.assertIn("not decided", r.stderr)
        # LOOP program: check cannot decide loop-var INV/POST (fail-closed),
        # but build+run execute it correctly through the interpreter emitter.
        r_check = self.run_native(LOOP_PROG)
        self.assertClean(r_check)
        self.assertEqual(r_check.returncode, 1, r_check.stderr[:200])
        out_bin = os.path.join(self.tmp, "loop_nat")
        r_build = self.run_native(LOOP_PROG, cmd="build", extra=["--target", "x86_64", "-o", out_bin])
        self.assertClean(r_build, allowed=(0,))
        r_run = subprocess.run([out_bin, "10"], capture_output=True, text=True)
        self.assertEqual(r_run.returncode, 0, r_run.stderr[:200])

    def test_check_rejects_unsatisfiable_pre_empty_interval(self):
        src = _prog(
            "    %0 = VAL x\n    RET %0\n",
            pre="x > 5 AND x < 3")
        r = self.run_native(src)
        self.assertClean(r)
        self.assertEqual(r.returncode, 1, r.stderr[:200])
        self.assertIn("empty interval", r.stderr)

    def test_check_rejects_vacuous_no_post_obligation(self):
        # Peer re-audit blocker 1 (Round 2): a verdict with zero POST/INV
        # obligations is vacuous and must never be INTERVAL_VERIFIED.
        variants = {
            "no SPEC": (
                "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n"
                "  CAPS: []\n  BUDGET: []\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
            ),
            "empty SPEC": _prog("    %0 = ADD [x, 1]\n    RET %0\n", pre=None, post=None),
            "PRE only": _prog(
                "    %0 = ADD [x, 1]\n    RET %0\n", pre="x >= 0 AND x <= 10", post=None),
            "TEST only": _prog(
                "    %0 = ADD [x, 1]\n    RET %0\n  SPEC:\n    TEST: [1] => 2\n",
                pre=None, post=None),
        }
        for name, src in variants.items():
            with self.subTest(case=name):
                r = self.run_native(src)
                self.assertClean(r)
                self.assertEqual(r.returncode, 1, r.stderr[:200])
                self.assertIn("no POST obligation", r.stderr)
        # INV-only is likewise vacuous for the native verdict.
        inv_only = _prog(
            "    %0 = ADD [x, 1]\n    RET %0\n", pre="x >= 0 AND x <= 10", post=None)
        inv_only = inv_only.replace(
            "    PRE: x >= 0 AND x <= 10\n", "    PRE: x >= 0 AND x <= 10\n    INV: OUT >= 0\n")
        r = self.run_native(inv_only)
        self.assertClean(r)
        self.assertEqual(r.returncode, 1, r.stderr[:200])
        # Identity stays ungated: hash of a no-SPEC program still works.
        r_hash = self.run_native(variants["no SPEC"], cmd="hash")
        self.assertClean(r_hash, allowed=(0,))

    def test_gate_rejects_prohibited_profiles_on_verdict_commands(self):
        # Peer re-audit blocker 2 (Round 2): profiles outside the subset
        # must be rc=2 on check/build/run and ungated on hash.
        for prof in ("@edge", "@stochastic", "@tensor", "@async", "@multitheory"):
            src = SIMPLE.replace("@core", prof)
            with self.subTest(profile=prof):
                for cmd, extra in (("check", []), ("build", ["--target", "x86_64", "-o", os.path.join(self.tmp, "pbin")]), ("run", [])):
                    r = self.run_native(src, cmd=cmd, extra=extra)
                    self.assertClean(r)
                    self.assertEqual(r.returncode, 2, f"{prof}/{cmd}: {r.stderr[:200]}")
                    self.assertIn("UNSUPPORTED_IN_NATIVE_SUBSET", r.stderr)
                r_hash = self.run_native(src, cmd="hash")
                self.assertClean(r_hash, allowed=(0,))

    # ---- parser hardening (P0-02/P1-07/P1-08) -------------------------------
    def test_parser_rejects_nul_invalid_utf8_and_oversize(self):
        good = SIMPLE.encode("utf-8")
        nul = good[:60] + b"\x00" + good[61:]
        r = self.run_native(nul)
        self.assertClean(r)
        self.assertEqual(r.returncode, 1)
        bad_utf8 = good.replace(b"#n", b"#\xff", 1)
        r = self.run_native(bad_utf8)
        self.assertClean(r)
        self.assertEqual(r.returncode, 1)
        long_line = _prog("    %0 = ADD [x, " + "1" * 5000 + "]\n    RET %0\n", pre="x >= 0")
        r = self.run_native(long_line)
        self.assertClean(r)
        self.assertEqual(r.returncode, 1)
        self.assertIn("4096", r.stderr)

    def test_parser_rejects_injection_idents_and_bad_headers(self):
        cases = {
            "node name injection": _prog("    %0 = VAL x\n    RET %0\n", node_name='#x";evil'),
            "param injection": _prog("    %0 = VAL x\n    RET %0\n", params="x}evil: Int64"),
            "bad version": SIMPLE.replace("v0.1", "v9.9"),
            "bad profile": SIMPLE.replace("@core", "@bogus"),
            "trailing header": SIMPLE.replace("!AXIOM v0.1 @core", "!AXIOM v0.1 @core garbage"),
            "unknown opcode": _prog("    %0 = FROBNICATE [x]\n    RET %0\n", pre="x >= 0"),
            "semicolon outside string": _prog("    %0 = ADD [x, 1];\n    RET %0\n", pre="x >= 0"),
        }
        for name, src in cases.items():
            with self.subTest(case=name):
                r = self.run_native(src)
                self.assertClean(r)
                self.assertEqual(r.returncode, 1, f"{name}: {r.stderr[:200]}")
        # Semicolon INSIDE a string literal is data, not injection (P2-07):
        str_src = _prog(
            '    %0 = CONST "a;b"\n    RET %0\n',
            out="Str", pre=None, post=None)
        r = self.run_native(str_src, cmd="hash")
        self.assertClean(r, allowed=(0,))

    def test_parser_never_silently_truncates_clauses_or_params(self):
        nine_pre = "\n".join(["    PRE: x >= 0"] * 9)
        src = (
            "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            f"  SPEC:\n{ nine_pre }\n  BODY:\n    %0 = VAL x\n    RET %0\n"
        )
        r = self.run_native(src)
        self.assertClean(r)
        self.assertEqual(r.returncode, 1)
        self.assertIn("PRE clause overflow", r.stderr)
        many_params = ", ".join(f"p{i}: Int64" for i in range(9))
        src2 = _prog("    %0 = VAL p0\n    RET %0\n", params=many_params, pre="p0 >= 0")
        r2 = self.run_native(src2)
        self.assertClean(r2)
        self.assertEqual(r2.returncode, 1)

    # ---- literal strictness (P1-03 C11) --------------------------------------
    def test_literals_out_of_int64_range_rejected_never_clamped(self):
        big = _prog(
            "    %0 = CONST 99999999999999999999999\n    RET %0\n",
            pre="x >= 0 AND x <= 10")
        r = self.run_native(big)
        self.assertClean(r)
        self.assertNotEqual(r.returncode, 0)
        hex_big = _prog(
            "    %0 = CONST 0xFFFFFFFFFFFFFFFF\n    RET %0\n",
            pre="x >= 0 AND x <= 10")
        r2 = self.run_native(hex_big)
        self.assertClean(r2)
        self.assertNotEqual(r2.returncode, 0)
        # INT64_MIN itself is representable and must survive intact.
        min_src = (
            "!AXIOM v0.1 @core\n@node #n\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT <= 0\n    TEST: [0] => -9223372036854775808\n"
            "  BODY:\n    %0 = CONST -9223372036854775808\n    RET %0\n"
        )
        r3 = self.run_native(min_src)
        self.assertClean(r3, allowed=(0,))

    # ---- emitter bounds -------------------------------------------------------
    def test_transcode_large_program_uses_dynamic_buffer(self):
        from axiomc.ir import decode_l0_binary, emit_l1, encode_l0_v3_binary
        nodes = []
        # Long-but-valid clauses (each < 256 chars, the native field limit):
        # 16 nodes x (8 PRE + 8 POST + 8 INV) x ~240 chars of spec text puts
        # the binary payload well past the old fixed 64KB encoder buffer.
        long_pre = " AND ".join(["x >= 0 AND x <= 1000000"] * 8)
        long_post = " AND ".join(["OUT >= 0"] * 19)
        long_inv = " AND ".join(["x >= 0"] * 22)
        for ni in range(16):
            instrs = "".join(f"    %r{i} = ADD [x, 1]\n" for i in range(128))
            spec = "".join(f"    PRE: {long_pre}\n" for _ in range(8))
            spec += "".join(f"    POST: {long_post}\n" for _ in range(8))
            spec += "".join(f"    INV: {long_inv}\n" for _ in range(8))
            nodes.append(
                f"@node #n{ni}\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
                f"  SPEC:\n{spec}"
                f"  BODY:\n{instrs}    RET %r127\n"
            )
        src = "!AXIOM v0.1 @core\n" + "".join(nodes)
        out_l0 = os.path.join(self.tmp, "big.l0")
        r = self.run_native(src, cmd="transcode", extra=["--v3", "-o", out_l0])
        self.assertClean(r, allowed=(0,))
        with open(out_l0, "rb") as fh:
            blob = fh.read()
        self.assertGreater(len(blob), 65536)
        self.assertEqual(blob, encode_l0_v3_binary(parse_l1(src)))
        self.assertEqual(len(decode_l0_binary(blob).nodes), 16)

    def test_build_multinode_aarch64_rejected_single_node_emitters(self):
        two = _prog(
            "    %0 = ADD [x, 1]\n    RET %0\n", pre="x >= 0 AND x <= 10",
            extra_nodes="@node #m\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 2]\n    RET %0\n")
        out_a64 = os.path.join(self.tmp, "two.a64")
        r = self.run_native(two, cmd="build", extra=["--target", "aarch64", "-o", out_a64])
        self.assertClean(r)
        self.assertEqual(r.returncode, 2, r.stderr[:200])
        self.assertIn("UNSUPPORTED_IN_NATIVE_SUBSET", r.stderr)

    def test_many_guards_build_never_crashes(self):
        body = "".join(
            f"    %g{i} = GUARD (x >= 0) ELSE RET Rejected(0)\n" for i in range(128)
        ) + "    %0 = ADD [x, 1]\n    RET %0\n"
        src = _prog(body, pre="x >= 0 AND x <= 10")
        out_bin = os.path.join(self.tmp, "guards_nat")
        r = self.run_native(src, cmd="build", extra=["--target", "x86_64", "-o", out_bin])
        self.assertClean(r, allowed=(0, 1))
        if r.returncode == 0:
            r_run = subprocess.run([out_bin, "10"], capture_output=True, text=True)
            self.assertEqual(r_run.returncode, 0)

    # ---- fuzz: 5000 mutated vectors, ASan/UBSan clean -------------------------
    def test_fuzz_5000_mutated_vectors_no_sanitizer_crash(self):
        corpus = [
            SIMPLE,
            LOOP_PROG,
            _prog("    %0 = DIV [x, y]\n    RET %0\n", params="x: Int64, y: Int64",
                  pre="x >= 0 AND x <= 100 AND y >= 1 AND y <= 10"),
            _prog("    %0 = SHL [x, 3]\n    RET %0\n", pre="x >= 0 AND x <= 100"),
            _prog("    %0 = CONST -9223372036854775808\n    RET %0\n", pre="x >= 0 AND x <= 10"),
        ]
        rng = random.Random(0xA22)
        vectors = []
        for i in range(5000):
            data = bytearray(rng.choice(corpus).encode("utf-8"))
            mode = rng.randrange(5)
            if not data:
                continue
            if mode == 0:  # byte flips
                for _ in range(rng.randrange(1, 6)):
                    data[rng.randrange(len(data))] ^= 1 << rng.randrange(8)
            elif mode == 1:  # truncate
                data = data[: rng.randrange(len(data))]
            elif mode == 2:  # insert hostile bytes
                pos = rng.randrange(len(data) + 1)
                data[pos:pos] = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 20)))
            elif mode == 3:  # duplicate a line
                lines = bytes(data).split(b"\n")
                if lines:
                    lines.insert(rng.randrange(len(lines)), rng.choice(lines))
                    data = bytearray(b"\n".join(lines))
            else:  # token soup splice
                other = bytearray(rng.choice(corpus).encode("utf-8"))
                cut = rng.randrange(len(data))
                data = data[:cut] + other[: rng.randrange(len(other) + 1)]
            vectors.append((i, bytes(data)))

        work = tempfile.mkdtemp(prefix="ax_p22_fuzz_")
        try:
            def _run_one(item):
                idx, data = item
                pth = os.path.join(work, f"v{idx}.ax")
                with open(pth, "wb") as fh:
                    fh.write(data)
                env = {
                    **os.environ,
                    "ASAN_OPTIONS": "detect_leaks=1:halt_on_error=1:abort_on_error=1",
                    "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=1:abort_on_error=1",
                }
                try:
                    r = subprocess.run([self.nat_bin, "check", pth], env=env,
                                       capture_output=True, timeout=10)
                except subprocess.TimeoutExpired:
                    return (idx, "timeout", b"")
                if r.returncode not in (0, 1, 2) or b"AddressSanitizer" in r.stderr or b"runtime error:" in r.stderr:
                    return (idx, r.returncode, r.stderr[:400])
                return None

            failures = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                for res in ex.map(_run_one, vectors):
                    if res is not None:
                        failures.append(res)
            self.assertEqual(failures, [], f"fuzz failures: {failures[:5]}")
        finally:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
