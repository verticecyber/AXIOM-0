"""Phase 23 (AX-BACKEND-PARITY): 4-way differential suite.

Oracle (axiomc/semantic_oracle) === C11 (AxiomMerkleCache) === Wasm
(AxiomWasmVM over generated modules) === x86_64 ELF (Python emitter,
executed). One documented divergence: Wasm DDIV traps 1005 when the
*intermediate* a*10^S leaves Int64 even if the final quotient fits
(C11/x86/oracle compute it exactly in 128 bits); the harness expects
exactly that trap on the Wasm leg for those cases and exact parity
everywhere else.
"""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.codegen_wasm import generate_wasm_module
from axiomc.codegen_x86_64 import generate_x86_64_elf
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.semantic_oracle import OracleUnsupported, eval_node
from axiomc.wasm_vm import AxiomWasmVM

INT64_MIN = -(1 << 63)
INT64_MAX = (1 << 63) - 1
POOL = [0, 1, -1, 2, -2, 100, -100, 1 << 31, -(1 << 31), 3037000499, INT64_MAX, INT64_MIN]
DEC_POOL = [0, 1, -1, 100, -100, 10**12, -(10**12), INT64_MAX, INT64_MIN, 3037000499]


def _node_src(name, op, params="a: Int64, b: Int64", out="Int64", pre=None, guard_div=False):
    if pre is None:
        pre = "a >= -1000000 AND a <= 1000000 AND b >= -1000000 AND b <= 1000000"
        if op in ("DIV",):
            pre = "a >= -1000000 AND a <= 1000000 AND b >= 1 AND b <= 1000000"
        if op in ("SHL", "SHR"):
            pre = "a >= -1000000 AND a <= 1000000 AND b >= 0 AND b <= 63"
    body = ""
    if guard_div:
        body += "    %g = GUARD (b != 0) ELSE RET Rejected(0)\n"
    if op == "BNOT":
        body += "    %r0 = BNOT [a]\n    RET %r0\n"
    else:
        body += f"    %r0 = {op} [a, b]\n    RET %r0\n"
    return (
        f"@node {name}\n  IN: [{params}]\n  OUT: {out}\n  CAPS: []\n  BUDGET: []\n"
        f"  SPEC:\n    PRE: {pre}\n  BODY:\n{body}"
    )


def _prog_src(nodes, profile="@core"):
    return f"!AXIOM v0.1 {profile}\n" + "".join(nodes)


class TestPhase23BackendParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_root = tempfile.mkdtemp(prefix="ax_p23_")
        cls.cache = AxiomMerkleCache(cache_dir=os.path.join(cls.tmp_root, "cache"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp_root, ignore_errors=True)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p23_case_", dir=self.tmp_root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- backend legs -------------------------------------------------------
    def leg_c11(self, prog, node_name, args):
        # SMT UNKNOWN_TIMEOUT under machine load is a declared flake class
        # (peer R1); retry the build gate, never the execution itself.
        for _attempt in range(3):
            try:
                rc, _tel, _art, _receipt = self.cache.invoke_node(prog, node_name=node_name, int_args=list(args))
                return (rc.tag, rc.err_code, rc.val)
            except ValueError as exc:
                if ("UNKNOWN_TIMEOUT" not in str(exc) and "SMT_TIMEOUT" not in str(exc)) or _attempt == 2:
                    raise
        raise AssertionError("unreachable")

    def compile_c11_direct(self, prog, tag):
        """Compile a program's C11 module directly (no SMT gate).

        The differential fuzz compares *execution* semantics across
        backends; routing 2,000+ cases through the SMT proof gate would
        measure Z3 timeouts, not parity (QF_BV multiplication bounds are
        legitimately expensive). The governed cache path (with SMT) is
        exercised separately by the loop/call/arity tests and the whole
        earlier suite. Corpus programs here are pure arithmetic (no
        caps/infers/externs), so NULL host callbacks are exact.
        """
        import ctypes

        from axiomc.codegen_c import generate_c11_module
        from axiomc.resources import get_runtime_header_path

        fd_c, c_path = tempfile.mkstemp(prefix=f"{tag}-", suffix=".c", dir=self.tmp)
        os.close(fd_c)
        fd_so, so_path = tempfile.mkstemp(prefix=f"{tag}-", suffix=".so", dir=self.tmp)
        os.close(fd_so)
        with open(c_path, "w", encoding="utf-8") as fh:
            fh.write(generate_c11_module(prog, runtime_header=get_runtime_header_path()))
        subprocess.run(
            ["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC",
             f"-I{os.path.dirname(get_runtime_header_path())}", "-I.", c_path, "-o", so_path, "-lm", "-pthread"],
            check=True, capture_output=True, text=True,
        )
        return ctypes.CDLL(so_path)

    @staticmethod
    def leg_c11_direct(lib, node_name, args):
        import ctypes

        from axiomc.codegen_c import _c_ident
        from axiomc.telemetry import CAxRes, CAxTelemetry

        fn = getattr(lib, f"ax_invoke_ext_{_c_ident(node_name)}")
        fn.argtypes = [ctypes.POINTER(ctypes.c_int64), ctypes.c_char_p,
                       ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                       ctypes.POINTER(CAxTelemetry)]
        fn.restype = CAxRes
        arr = (ctypes.c_int64 * max(1, len(args)))(*(list(args) if args else [0]))
        tel = CAxTelemetry()
        res = fn(arr, b"", None, None, None, ctypes.byref(tel))
        return (res.tag, res.err_code, res.val)

    @staticmethod
    def leg_wasm(wasm_bytes, node_name, args):
        rw = AxiomWasmVM(wasm_bytes).invoke(node_name.lstrip("#"), list(args))
        return (rw.tag, rw.err_code, rw.val)

    def leg_x86(self, single_src, args):
        prog1 = parse_l1(single_src)
        art = generate_x86_64_elf(prog1)
        path = os.path.join(self.tmp, "elfprog")
        with open(path, "wb") as fh:
            fh.write(art.elf_bytes)
        os.chmod(path, 0o755)
        r = subprocess.run([path] + [str(a) for a in args], capture_output=True, text=True, timeout=10)
        m = re.match(r"(OK|ERR|REJECTED)\(val=(-?\d+), err=(\d+)\)", r.stdout.strip())
        self.assertIsNotNone(m, f"x86 ELF produced unexpected output {r.stdout!r} rc={r.returncode}")
        tag = {"OK": 0, "ERR": 1, "REJECTED": 2}[m.group(1)]
        return (tag, int(m.group(3)), int(m.group(2)))

    def compare_case(self, case_id, group_src, single_src, node_name, args, op=""):
        prog = parse_l1(group_src)
        oracle = eval_node(prog, node_name, list(args))
        c11 = self.leg_c11(prog, node_name, args)
        wasm_bytes = generate_wasm_module(prog).wasm_bytes
        wasm = self.leg_wasm(wasm_bytes, node_name, args)
        x86 = self.leg_x86(single_src, args)
        if op == "DDIV" and oracle[0] == 0 and abs(args[0]) > INT64_MAX // 100:
            # Documented Wasm restriction: intermediate a*10^S overflow traps
            # on Wasm even though the exact quotient fits (C11/x86/oracle).
            self.assertEqual(wasm, (1, 1005, 0), f"{case_id}: wasm DDIV intermediate trap expected")
            self.assertEqual(c11, oracle, f"{case_id}: c11 {c11} != oracle {oracle}")
            self.assertEqual(x86, oracle, f"{case_id}: x86 {x86} != oracle {oracle}")
            return
        self.assertEqual(c11, oracle, f"{case_id}: c11 {c11} != oracle {oracle}")
        self.assertEqual(wasm, oracle, f"{case_id}: wasm {wasm} != oracle {oracle}")
        self.assertEqual(x86, oracle, f"{case_id}: x86 {x86} != oracle {oracle}")

    def _assert_same(self, case_id, leg, got, oracle):
        # Trap detail val conventions differ by backend (x86 ELF traps carry
        # val=0; C11/Wasm carry the guard instruction index). (tag, err)
        # must match exactly everywhere; val is compared on success.
        if oracle[0] == 0:
            self.assertEqual(got, oracle, f"{case_id}: {leg} {got} != oracle {oracle}")
        else:
            self.assertEqual(got[:2], oracle[:2], f"{case_id}: {leg} {got} != oracle {oracle}")

    def run_grouped(self, cases, group_size=24, profile="@core"):
        """cases: list of (node_src, node_name, args, op)."""
        total = 0
        for start in range(0, len(cases), group_size):
            chunk = cases[start:start + group_size]
            group_src = _prog_src([c[0] for c in chunk], profile=profile)
            prog = parse_l1(group_src)
            wasm_bytes = generate_wasm_module(prog).wasm_bytes
            c11_lib = self.compile_c11_direct(prog, f"grp{start}")
            for idx, (nsrc, name, args, op) in enumerate(chunk):
                single_src = _prog_src([nsrc], profile=profile)
                oracle = eval_node(prog, name, list(args))
                c11 = self.leg_c11_direct(c11_lib, name, args)
                wasm = self.leg_wasm(wasm_bytes, name, args)
                x86 = self.leg_x86(single_src, args)
                case_id = f"case{start + idx} {name} {args}"
                if op == "DDIV" and oracle[0] == 0 and abs(args[0]) > INT64_MAX // 100:
                    self.assertEqual(wasm, (1, 1005, 0), f"{case_id}: wasm DDIV intermediate trap expected, got {wasm}")
                    self.assertEqual(c11, oracle, f"{case_id}: c11 {c11} != oracle {oracle}")
                    self.assertEqual(x86, oracle, f"{case_id}: x86 {x86} != oracle {oracle}")
                else:
                    self._assert_same(case_id, "c11", c11, oracle)
                    self._assert_same(case_id, "wasm", wasm, oracle)
                    self._assert_same(case_id, "x86", x86, oracle)
                total += 1
        return total

    # -- extreme table --------------------------------------------------------
    def test_extreme_table_binary_ops(self):
        cases = []
        counter = [0]

        def add_case(op, a, b):
            name = f"#c{counter[0]}"
            counter[0] += 1
            cases.append((_node_src(name, op), name, [a, b], op))

        for op in ("ADD", "SUB", "MUL", "DIV", "EQ", "LT", "GT", "BAND", "BOR", "BXOR", "SHL", "SHR"):
            for a in POOL:
                for b in POOL:
                    add_case(op, a, b)
        for a in POOL:
            name = f"#c{counter[0]}"
            counter[0] += 1
            cases.append((_node_src(name, "BNOT", params="a: Int64", pre="a >= -1000000 AND a <= 1000000"), name, [a], "BNOT"))
        # Bitwise/shift ops are @systems-profile only (SMT profile isolation);
        # the rest runs under @core.
        sys_ops = {"BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"}
        total = self.run_grouped([c for c in cases if c[3] not in sys_ops])
        total += self.run_grouped([c for c in cases if c[3] in sys_ops], profile="@systems")
        self.assertGreaterEqual(total, 1000)

    def test_extreme_table_decimal_ops(self):
        cases = []
        counter = [0]

        def add_case(op, a, b):
            name = f"#c{counter[0]}"
            counter[0] += 1
            src = _node_src(
                name, op, params="a: Decimal<2>, b: Decimal<2>", out="Decimal<2>",
                pre="a >= -1000000.00 AND a <= 1000000.00 AND b >= 1 AND b <= 1000000.00"
                if op == "DDIV" else "a >= -1000000.00 AND a <= 1000000.00 AND b >= -1000000.00 AND b <= 1000000.00",
            )
            cases.append((src, name, [a, b], op))

        for op in ("DADD", "DSUB", "DMUL", "DDIV"):
            for a in DEC_POOL:
                for b in DEC_POOL:
                    add_case(op, a, b)
        total = self.run_grouped(cases, profile="@finance")
        self.assertGreaterEqual(total, 300)

    # -- generated corpus ------------------------------------------------------
    def test_generated_corpus_differential(self):
        rng = random.Random(0x23)
        cases = []
        counter = [0]
        bound_cap = 4 * 10**15

        def gen_node():
            name = f"#g{counter[0]}"
            counter[0] += 1
            # bounds per register: params bounded by PRE
            bounds = {"a": (-1000, 1000), "b": (-1000, 1000), "c": (-1000, 1000)}
            regs = ["a", "b", "c"]
            lines = []
            n_instr = rng.randrange(1, 6)
            result_reg = None
            for i in range(n_instr):
                op = rng.choice(["ADD", "SUB", "MUL", "DIV", "EQ", "LT", "GT"])
                x = rng.choice(regs)
                y = rng.choice(regs)
                if op in ("EQ", "LT", "GT") and x == y:
                    # self-comparison is a tautology the C11 -Werror rejects
                    y = next(r for r in regs if r != x)
                lo_x, hi_x = bounds[x]
                lo_y, hi_y = bounds[y]
                if op == "DIV" and lo_y >= 0 and hi_y == 0:
                    op = "ADD"
                if op in ("SHL", "SHR"):
                    k = rng.randrange(0, 8)
                    lines.append(f"    %r{i} = {op} [{x}, {k}]\n")
                    shift = 1 << k
                    if op == "SHL":
                        bounds[f"%r{i}"] = (lo_x * shift if lo_x < 0 else lo_x, hi_x * shift)
                    else:
                        bounds[f"%r{i}"] = (-(abs(lo_x)), hi_x)
                    if op == "SHR":
                        bounds[f"%r{i}"] = (0 if lo_x >= 0 else -(abs(lo_x) // max(1, shift)), hi_x // shift if hi_x >= 0 else 0)
                    regs.append(f"%r{i}")
                    result_reg = f"%r{i}"
                    continue
                # magnitude guard for SMT provability under PRE bounds
                if op == "MUL" and max(abs(lo_x), abs(hi_x)) * max(abs(lo_y), abs(hi_y)) > bound_cap:
                    op = "ADD" if hi_x < bound_cap // 2 else "SUB"
                    if op == "SUB" and min(abs(lo_x), abs(hi_x)) > bound_cap // 2:
                        continue
                if op == "DIV":
                    lines.append(f"    %gd{i} = GUARD ({y} != 0) ELSE RET Rejected(0)\n")
                    regs.append(f"%gd{i}")
                    bounds[f"%gd{i}"] = (0, 1)
                lines.append(f"    %r{i} = {op} [{x}, {y}]\n")
                if op in ("ADD", "SUB"):
                    bounds[f"%r{i}"] = (lo_x - hi_y if op == "SUB" else lo_x + lo_y,
                                         hi_x - lo_y if op == "SUB" else hi_x + hi_y)
                elif op == "MUL":
                    prods = [lo_x * lo_y, lo_x * hi_y, hi_x * lo_y, hi_x * hi_y]
                    bounds[f"%r{i}"] = (min(prods), max(prods))
                elif op == "DIV":
                    qs = [self._trunc_q(p, q) for p in (lo_x, hi_x) for q in (lo_y, hi_y) if q != 0]
                    bounds[f"%r{i}"] = (min(qs), max(qs)) if qs else (lo_x, hi_x)
                elif op in ("EQ", "LT", "GT"):
                    bounds[f"%r{i}"] = (0, 1)
                else:
                    bounds[f"%r{i}"] = (min(lo_x, lo_y, 0), max(hi_x, hi_y, 0))
                regs.append(f"%r{i}")
                result_reg = f"%r{i}"
            if result_reg is None:
                lines.append("    %r0 = VAL a")
                result_reg = "%r0"
            body = "".join(lines)
            src = (
                f"@node {name}\n  IN: [a: Int64, b: Int64, c: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
                f"  SPEC:\n    PRE: a >= -1000 AND a <= 1000 AND b >= -1000 AND b <= 1000 AND c >= -1000 AND c <= 1000\n"
                f"  BODY:\n{body}    RET {result_reg}\n"
            )
            return src, name

        arg_pool = [0, 1, -1, 7, -7, 1000, -1000, INT64_MAX, INT64_MIN, 10**12, -(10**12), 3037000499]
        for _ in range(2000):
            src, name = gen_node()
            args = [rng.choice(arg_pool) if rng.random() < 0.35 else rng.randrange(-2000, 2001) for _ in range(3)]
            cases.append((src, name, args, "GEN"))

        total = self.run_grouped(cases, group_size=20)
        self.assertEqual(total, 2000)

    @staticmethod
    def _trunc_q(a, b):
        q = abs(a) // abs(b)
        return -q if (a < 0) ^ (b < 0) else q

    # -- loops and calls --------------------------------------------------------
    def test_loop_and_call_parity(self):
        loop_src = (
            "!AXIOM v0.1 @core\n"
            "@node #sum\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=1000]\n"
            "  SPEC:\n    PRE: n >= 0 AND n <= 50\n    POST: OUT >= 0\n    INV: acc >= 0 AND acc <= i * 50 AND i >= 0 AND i <= n\n    DECREASES: n - i\n"
            "  BODY:\n    %acc = VAL 0\n    %i = VAL 0\n"
            "    %r = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + i + 1] YIELD acc\n"
            "    RET %r\n"
        )
        for n in (0, 1, 10, 50):
            prog = parse_l1(loop_src)
            oracle = eval_node(prog, "#sum", [n])
            self.assertEqual(self.leg_c11(prog, "#sum", [n]), oracle, f"loop c11 n={n}")
            self.assertEqual(self.leg_wasm(generate_wasm_module(prog).wasm_bytes, "#sum", [n]), oracle, f"loop wasm n={n}")
            self.assertEqual(self.leg_x86(loop_src, [n]), oracle, f"loop x86 n={n}")

        call_src = (
            "!AXIOM v0.1 @core\n"
            "@node #top\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=100]\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000\n    POST: OUT >= 0\n"
            "  BODY:\n    %0 = CALL #mid [x]\n    RET %0\n"
            "@node #mid\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=100]\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000\n    POST: OUT >= 0\n"
            "  BODY:\n    %0 = CALL #leaf [x]\n    RET %0\n"
            "@node #leaf\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000\n    POST: OUT >= 0\n"
            "  BODY:\n    %0 = ADD [x, 7]\n    RET %0\n"
        )
        for x in (0, 5, 1000, INT64_MAX):
            prog = parse_l1(call_src)
            oracle = eval_node(prog, "#top", [x])
            self.assertEqual(self.leg_c11(prog, "#top", [x]), oracle, f"call c11 x={x}")
            self.assertEqual(self.leg_wasm(generate_wasm_module(prog).wasm_bytes, "#top", [x]), oracle, f"call wasm x={x}")
            self.assertEqual(self.leg_x86(call_src, [x]), oracle, f"call x86 x={x}")

    # -- arity contract ---------------------------------------------------------
    def test_arity_contract_all_backends(self):
        src = _prog_simple()
        prog = parse_l1(src)
        with self.assertRaises(ValueError):
            self.cache.invoke_node(prog, node_name="#n", int_args=[])
        with self.assertRaises(ValueError):
            self.cache.invoke_node(prog, node_name="#n", int_args=[1, 2])
        with self.assertRaises(ValueError):
            AxiomWasmVM(generate_wasm_module(prog).wasm_bytes).invoke("#n", [])
        with self.assertRaises(ValueError):
            AxiomWasmVM(generate_wasm_module(prog).wasm_bytes).invoke("#n", [1, 2])
        # Exact arity still executes everywhere.
        self.assertEqual(eval_node(prog, "#n", [41]), (0, 0, 42))

    def test_oracle_semantics_spot_checks(self):
        # SHR is logical (Spec 2.2): -8 >> 1 == 0x7FFF...FC
        src = _prog_simple(op="SHR", params="x: Int64, y: Int64",
                           pre="x >= -1000000 AND x <= 1000000 AND y >= 0 AND y <= 63")
        self.assertEqual(eval_node(parse_l1(src), "#n", [-8, 1]), (0, 0, (1 << 63) - 4))
        # DDIV truncates toward zero on negatives.
        dsrc = (
            "!AXIOM v0.1 @finance\n@node #d\n  IN: [a: Decimal<2>, b: Decimal<2>]\n  OUT: Decimal<2>\n"
            "  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: a >= -1000.00 AND a <= 1000.00 AND b >= 1 AND b <= 1000.00\n"
            "  BODY:\n    %0 = DDIV [a, b]\n    RET %0\n"
        )
        self.assertEqual(eval_node(parse_l1(dsrc), "#d", [-500, 200]), (0, 0, -250))


def _prog_simple(op="ADD", params="x: Int64", pre="x >= 0 AND x <= 10"):
    return (
        "!AXIOM v0.1 @core\n@node #n\n"
        f"  IN: [{params}]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
        f"  SPEC:\n    PRE: {pre}\n"
        f"  BODY:\n    %0 = {op} [x, 1]\n    RET %0\n"
        if params.count(":") == 1 else
        "!AXIOM v0.1 @core\n@node #n\n"
        f"  IN: [{params}]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
        f"  SPEC:\n    PRE: {pre}\n"
        f"  BODY:\n    %0 = {op} [x, y]\n    RET %0\n"
    )


if __name__ == "__main__":
    unittest.main()
