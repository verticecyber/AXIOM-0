"""AXIOM-0 Red-Team Regression Suite (C11 Injection, ASan/UBSan, SMT Fail-Closed, L0 Bitflip)."""
import os, shutil, subprocess, tempfile, unittest
from axiomc.ast_nodes import Instruction, NodeDecl, ProgramAST, SpecBlock
from tests.operator_fixture import operator_policy
from axiomc.cli import build_standalone_elf
from axiomc.codegen_c import CodegenSecurityError, generate_c11_module
from axiomc.ir import decode_l0_binary, encode_l0_v3_binary
from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
from axiomc.smt_verifier import verify_node_smt

class TestAxiomAdversarialRedTeam(unittest.TestCase):
    def setUp(self): self.tmp_dir = tempfile.mkdtemp(prefix="axiom_rt_")
    def tearDown(self): shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_c11_injection_blocked(self):
        for payload in [
            '!AXIOM v0.1 @core\n@node #pwn\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = VAL x); system("id"); int64_t y = (0\n    RET %0\n',
            '!AXIOM v0.1 @core\n@node #pwn */ #include <stdlib.h> /*\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = VAL x\n    RET %0\n',
            '!AXIOM v0.1 @core\n@node #kw\n  IN: [return: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = CONST 1\n    RET %0\n',
        ]:
            with self.assertRaises((SyntaxErrorAxiom, CodegenSecurityError, ValueError)):
                generate_c11_module(parse_l1(payload))
        with self.assertRaises(CodegenSecurityError):
            generate_c11_module(ProgramAST("v0.1", "@core", nodes=[NodeDecl("#b", [("x", "Int64")], "Int64", spec=SpecBlock(), body=[Instruction("%0", "VAL", 'system("id")')], ret_expr="%0")]))

    def test_02_asan_ubsan_memory_and_arith_traps(self):
        src = "!AXIOM v0.1 @core\n@node #st\n  IN: [n: Int64, a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Mem<=256B]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = CONSTRUCT Fill[n, 3]\n    %1 = MAP [%0, 2, 1]\n    %2 = PROJECT [%0, 0]\n    %3 = GUARD (%2 == 3 OR n == 0) ELSE RET 0\n    %4 = UPDATE_LINEAR [%1, 0, 10]\n    %5 = FOLD [%4, 0]\n    %6 = ADD [%5, a]\n    %7 = GUARD (b != 0) ELSE RET 0\n    %8 = DIV [%6, b]\n    RET %8\n"
        elf = os.path.join(self.tmp_dir, "st_asan")
        build_standalone_elf(src, elf, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"], policy=operator_policy())
        r1 = subprocess.run([elf, "8", "41", "2"], capture_output=True, text=True, check=True)
        self.assertIn("OK(val=50, err=0)", r1.stdout)
        self.assertNotIn("AddressSanitizer", r1.stderr); self.assertNotIn("runtime error:", r1.stderr)
        self.assertIn("err=1004", subprocess.run([elf, "17", "0", "1"], capture_output=True, text=True).stdout)
        self.assertIn("err=1004", subprocess.run([elf, "-5", "0", "1"], capture_output=True, text=True).stdout)
        r_min = subprocess.run([elf, "0", "-9223372036854775808", "-1"], capture_output=True, text=True)
        self.assertIn("err=1005", r_min.stdout); self.assertNotIn("runtime error:", r_min.stderr)

    def test_03_taint_launder_smt_fail_closed_and_l0_bitflip(self):
        nonlin = "!AXIOM v0.1 @verified\n@node #nl\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: a >= -10 AND b >= -10\n    POST: OUT >= 0\n  BODY:\n    %0 = MUL [a, b]\n    RET %0\n"
        self.assertEqual(verify_node_smt(parse_l1(nonlin).nodes[0]).status, "REJECTED")
        huge = "!AXIOM v0.1 @verified\n@node #h\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT <= 2000000000\n  BODY:\n    %0 = VAL x\n    RET %0\n"
        self.assertEqual(verify_node_smt(parse_l1(huge).nodes[0]).status, "REJECTED")
        blob = encode_l0_v3_binary(parse_l1(huge))
        tampered = bytearray(blob); tampered[-1] ^= 1
        with self.assertRaises(ValueError): decode_l0_binary(bytes(tampered))
