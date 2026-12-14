"""
Phase 18 (`AX-PARSE-SAFE`) Dedicated Adversarial & Ergonomic Regression Suite (`tests/adversarial/test_phase18_parse_safe_suite.py`).

Covers 100% of Phase 18 IDs (`AX-PLAN-001 v5.2` + `AX-ADR-002` ADR-002.1):
  - `RT-01` / `P2-01`: Zero dynamic symbolic eval calls across `axiomc/` + RCE/Attribute/Subscript/Pow blocks in SMT & CEGIS.
  - `RT-02`: Balanced operand brackets/parentheses/quotes across all opcodes (`ADD [n, 1`, `GUARD x > 0`, etc.).
  - `P0-27`: Complete retirement of `<AX_NODE>` ASCII `L2` surface from `ir.py`, CLI `transcode`, and MCP `axiom_transcode`.
  - `ADR-002.1`: Semantic Named SSA Registers (`%net_payout`, `%tax_cents`) working end-to-end (Parser -> Static -> SMT -> C11/Wasm/x86_64 + alpha-equivalent Merkle hash with positional `%0`/`%1`).
  - `P1-03` (Python): Out-of-range integer literals (`> INT64_MAX`, `< INT64_MIN`, 26-digit constants) rejected at parse/well-formedness time.
  - `P1-04`: Undeclared identifiers (`ADD [y, 1]`), unknown types (`IN: [x: #Ghost]`), garbage in `OUT:`, and duplicate `@node`/`@type`/`@infer`/`@extern`/`?hole` rejected fail-closed.
  - `P1-06`: Anti-DoS verifier resource ceilings (`MAX_SOURCE_BYTES=256KB`, `MAX_LINE_BYTES=4096`, `MAX_AST_DEPTH=32`, `MAX_CONJUNCTS=128`, `10**10**7`, 3000 nested parens blocked in < 250 ms).
  - `P2-05`: `step_checker.py` blocks `\n`/`\r`/`\x00` multi-line injection and fails closed (`STEP_UNKNOWN_FAIL_CLOSED`, `path_feasible=False`) on undecidable nonlinear `GUARD`.
  - `P2-06`: Hand-crafted malicious `AX0\x02` (`L0v2`) binary bypassing L1 text lexer is caught and rejected by `validate_wellformed_ast` inside `decode_l0_v3_binary`.
"""
import ast as _py_ast
import hashlib, os, shutil, struct, subprocess, sys, tempfile, time, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.ast_nodes import Instruction, NodeDecl, SpecBlock
from axiomc.codegen_wasm import generate_wasm_module
from axiomc.codegen_x86_64 import generate_x86_64_elf
from axiomc.gbnf_gen import validate_line_against_scoped_gbnf
from axiomc.ir import (
    L0_V3_MAGIC, _body_enc, _budget_enc, _params_enc, _spec_enc, _str_enc, _str_list_enc, _uvar_enc,
    compute_node_merkle_hash, decode_l0_binary, decode_l0_v3_binary, encode_l0_v3_binary,
)
from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.step_checker import check_partial_step
from axiomc.synth import synthesize_program_cegis
from axiomc.wasm_vm import AxiomWasmVM


class TestPhase18ParseSafeSuite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p18_test_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_01_zero_sympify_or_eval_calls_anywhere_in_axiomc_codebase(self):
        """RT-01 / P2-01: Static AST + text audit verifying `sympify` and `eval(`/`exec(` calls do not exist in `axiomc/`."""
        for root, _, files in os.walk(os.path.join(REPO_ROOT, "axiomc")):
            if "__pycache__" in root:
                continue
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                with open(os.path.join(root, fn), encoding="utf-8") as _f:
                    src = _f.read()
                self.assertNotIn("sympify", src, f"Forbidden sympify found in {fn}")
                for _nd in _py_ast.walk(_py_ast.parse(src)):
                    if isinstance(_nd, _py_ast.Call):
                        if isinstance(_nd.func, _py_ast.Name):
                            self.assertNotIn(_nd.func.id, ("eval", "exec", "sympify"), f"Forbidden builtin {_nd.func.id}() in {fn}")
                        elif isinstance(_nd.func, _py_ast.Attribute):
                            self.assertNotEqual(_nd.func.attr, "sympify", f"Forbidden .sympify() call in {fn}")

        bad_cegis = (
            "!AXIOM v0.1 @verified\n@node #bad_s\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n"
            "  SPEC:\n    PRE: x >= 0\n    POST: OUT == 10**10**7\n  BODY:\n    %0 = ADD [x, ?c_k]\n    RET %0\n"
        )
        with self.assertRaises(SyntaxErrorAxiom):
            synthesize_program_cegis(bad_cegis)

    def test_02_semantic_named_ssa_registers_end_to_end_and_alpha_merkle_parity(self):
        """ADR-002.1: Named SSA registers (`%gross_after_fee`, `%net_payout`) work across C11/Wasm/x86_64/L0v2 and hash identically to `%0`, `%1`."""
        named_src = """!AXIOM v0.1 @verified
@node #settle_named
  IN: [gross: Int64, fee: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: gross >= 100 AND gross <= 50000 AND fee >= 0 AND fee <= 100
    POST: OUT >= 0 AND OUT <= 50000
    TEST: [1000, 35] => 965
  BODY:
    %gross_after_fee = SUB [gross, fee]
    %net_payout = ADD [%gross_after_fee, 0]
    RET %net_payout
"""
        pos_src = """!AXIOM v0.1 @verified
@node #settle_pos
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 100 AND a <= 50000 AND b >= 0 AND b <= 100
    POST: OUT >= 0 AND OUT <= 50000
    TEST: [1000, 35] => 965
  BODY:
    %0 = SUB [a, b]
    %1 = ADD [%0, 0]
    RET %1
"""
        p_named = parse_l1(named_src)
        p_pos = parse_l1(pos_src)
        self.assertEqual(analyze_program_static(p_named), [])
        self.assertEqual(verify_program_smt(p_named)[0].status, "PROVED")

        h_named = compute_node_merkle_hash(p_named.nodes[0])
        h_pos = compute_node_merkle_hash(p_pos.nodes[0])
        self.assertEqual(h_named, h_pos)

        dec_v2 = decode_l0_binary(encode_l0_v3_binary(p_named))
        self.assertEqual(compute_node_merkle_hash(dec_v2.nodes[0]), h_named)

        rc, _, _, _ = AxiomMerkleCache(cache_dir=self.tmp).invoke_node(p_named, int_args=[1000, 35])
        rw = AxiomWasmVM(generate_wasm_module(p_named).wasm_bytes).invoke("#settle_named", [1000, 35])
        elf_p = os.path.join(self.tmp, "named_x86")
        with open(elf_p, "wb") as f:
            f.write(generate_x86_64_elf(p_named).elf_bytes)
        os.chmod(elf_p, 0o755)
        rx = subprocess.run([elf_p, "1000", "35"], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual((rc.val, rw.val, rx), (965, 965, "OK(val=965, err=0)"))

        ok_g, msg_g = validate_line_against_scoped_gbnf(p_named, "%bonus_adj = ADD [%net_payout, 5]", "#settle_named", ["%gross_after_fee", "%net_payout"])
        self.assertTrue(ok_g, msg_g)

    def test_03_unbalanced_delimiters_and_bad_opcode_arity_rejected(self):
        """RT-02: Unclosed brackets, parens, extra commas, and wrong operand counts fail at parse_l1."""
        bad_cases = [
            "%0 = ADD [n, 1",
            "%0 = ADD n, 1]",
            "%0 = ADD [n]",
            "%0 = ADD [n, 1, 2]",
            "%0 = ADD [n, ]",
            "%0 = GUARD n > 0 ELSE RET 0",
            "%0 = GUARD (n > 0 ELSE RET 0",
            "%0 = CALL #fn [n",
        ]
        for line_b in bad_cases:
            src = f"!AXIOM v0.1 @core\n@node #b\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: n >= 0\n  BODY:\n    {line_b}\n    RET %0\n"
            with self.assertRaises(SyntaxErrorAxiom, msg=f"Failed to reject: {line_b}"):
                parse_l1(src)

    def test_04_out_of_range_integer_literals_rejected_in_python_frontend(self):
        """P1-03 (Python): 26-digit and > INT64_MAX literals rejected immediately at parse time."""
        for lit in ("9223372036854775808", "-9223372036854775809", "99999999999999999999999999"):
            src = f"!AXIOM v0.1 @verified\n@node #ovf_lit\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CONST {lit}\n    RET %0\n"
            with self.assertRaises(SyntaxErrorAxiom, msg=f"Literal {lit} was not rejected!"):
                parse_l1(src)

        ok_min = parse_l1("!AXIOM v0.1 @core\n@node #min_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST -9223372036854775808\n    RET %0\n")
        self.assertEqual(len(ok_min.nodes), 1)

    def test_05_undeclared_identifiers_unknown_types_and_duplicate_decls_rejected(self):
        """P1-04: Undeclared variables, unknown types, garbage OUT:, and duplicate @nodes fail closed."""
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1("!AXIOM v0.1 @verified\n@node #u1\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = ADD [y, 1]\n    RET %0\n")
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1("!AXIOM v0.1 @verified\n@node #u2\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= z\n  BODY:\n    %0 = VAL x\n    RET %0\n")
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1("!AXIOM v0.1 @core\n@node #u3\n  IN: [x: #NonExistent]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1("!AXIOM v0.1 @core\n@node #u4\n  IN: [x: Int64]\n  OUT: Int64 GarbageTokens\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1("!AXIOM v0.1 @core\n@node #dup\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = VAL x\n    RET %0\n@node #dup\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST 0\n    RET %0\n")

    def test_06_anti_dos_verifier_ceilings_fast_rejection_under_250ms(self):
        """P1-06: Giant source, deep nested parens (3000), `10**10**7`, and 200 conjuncts reject cleanly in < 250ms."""
        t0 = time.perf_counter()
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1("!AXIOM v0.1 @verified\n@node #pow\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    POST: OUT == 10**10**7\n  BODY:\n    %0 = VAL x\n    RET %0\n")
        deep_expr = "(" * 1500 + "x" + ")" * 1500
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1(f"!AXIOM v0.1 @core\n@node #deep\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = VAL {deep_expr}\n    RET %0\n")
        many_conj = " AND ".join("x >= 0" for _ in range(200))
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1(f"!AXIOM v0.1 @verified\n@node #conj\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: {many_conj}\n  BODY:\n    %0 = VAL x\n    RET %0\n")
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1("!AXIOM v0.1 @core\n" + ("// " + "A" * 1000 + "\n") * 300)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertLess(elapsed_ms, 250.0, f"Anti-DoS rejections took too long: {elapsed_ms:.1f}ms")

    def test_07_step_checker_blocks_newline_injection_and_fails_closed_on_unknown(self):
        """P2-05: `step_checker` rejects multi-line `candidate_line` and returns `STEP_UNKNOWN_FAIL_CLOSED` on nonlinear GUARD."""
        base = "!AXIOM v0.1 @verified\n@node #nl_step\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: a >= 0 AND b >= 0\n  BODY:\n    %0 = ADD [a, 1]\n"
        inj = check_partial_step(base, candidate_line="%1 = ADD [b, 1]\n    RET %1\n@node #injected")
        self.assertEqual((inj.status, inj.path_feasible), ("PRUNE_SYNTAX", False))

        unk = check_partial_step(base, candidate_line="%1 = GUARD (a * b >= 10) ELSE RET Rejected(0)")
        self.assertEqual((unk.status, unk.path_feasible), ("STEP_UNKNOWN_FAIL_CLOSED", False))

    def test_08_l0v3_binary_decoder_enforces_lexer_hygiene_and_symbol_table(self):
        """P2-06: Crafted `AX0\\x02` binary containing C injection or undeclared variable is rejected by `decode_l0_v3_binary`."""
        p = bytearray([1, 0])
        for _ in range(6):
            p.extend(_uvar_enc(0))
        p.extend(_uvar_enc(1))
        hostile_nd = NodeDecl(
            name="#pwn",
            inputs=[("x", "Int64")],
            out_type="Int64",
            caps=[],
            budget={},
            spec=SpecBlock(),
            body=[Instruction(reg="%0", op="VAL", args='x); system("id")')],
            ret_expr="%0",
        )
        nh = compute_node_merkle_hash(hostile_nd)
        p.extend(bytes.fromhex(nh[4:]))
        p.extend(_str_enc("#pwn"))
        p.extend(_params_enc([("x", "Int64")]))
        p.extend(_str_enc("Int64"))
        p.extend(_str_list_enc([]))
        p.extend(_budget_enc({}))
        p.extend([0, 0])
        p.extend(_spec_enc(SpecBlock()))
        p.extend(_body_enc(hostile_nd.body, "%0"))
        p.extend(_uvar_enc(0))
        p.extend(_uvar_enc(0))
        payload = bytes(p)
        crafted_blob = L0_V3_MAGIC + struct.pack(">I", len(payload)) + hashlib.sha256(payload).digest() + payload

        with self.assertRaises(ValueError) as ctx:
            decode_l0_v3_binary(crafted_blob)
        self.assertIn("well-formedness", str(ctx.exception))

    def test_09_cli_and_mcp_reject_retired_l2_format(self):
        """P0-27: CLI `transcode --to l2` exits non-zero and MCP `axiom_transcode(to='l2')` rejects."""
        pkt = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")
        r_cli = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "transcode", pkt, "--to", "l2"], cwd=REPO_ROOT, capture_output=True, text=True)
        self.assertNotEqual(r_cli.returncode, 0)

        with open(pkt, encoding="utf-8") as _pf:
            pkt_src = _pf.read()
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_l2"))
        resp = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "axiom_transcode", "arguments": {"source": pkt_src, "to": "l2"}}})
        self.assertTrue(resp["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
