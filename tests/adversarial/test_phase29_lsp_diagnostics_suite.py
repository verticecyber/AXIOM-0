"""Phase 29 (AX-LSP-DIAGNOSTICS): localized LSP diagnostics (F-06).

Locks PLAN item 13: real source spans (syntax token, Record field
token, whole POST:/PRE: clause), stable closed codes
(AX-LSP-SYN-001 / AX-LSP-STATIC-001 / AX-LSP-SMT-001 / AX-LSP-SMT-002),
structured witness data on SMT diagnostics, and the closed named
code-action set applied by effect (B-06): each WorkspaceEdit is applied
to the fixture text, the result compared to the expected text, and
diagnostics re-executed on the result asserting disappearance/change
of the original diagnostic.
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import parse_l1
from axiomc.lsp_server import AxiomLSPServer

FIXTURE_A = """!AXIOM v0.1 @core
@node #n
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 10
    POST: OUT >= 0
  BODY:
    %result = ADDX [x, 1]
    RET %result
"""

FIXTURE_B = """!AXIOM v0.1 @core
@type #Decoy
  BASE: Record[taxes: Int64, taxe: Int64]
@type #Inv
  BASE: Record[net: Int64, tax: Int64]
@node #tot
  IN: [n: Int64, t: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: n >= 0 AND n <= 1000000 AND t >= 0 AND t <= 1000000
  BODY:
    %invoice = CONSTRUCT #Inv [net: n, tax: t]
    %net_part = PROJECT [%invoice, net]
    %tax_part = PROJECT [%invoice, taxes]
    %total = ADD [%net_part, %tax_part]
    RET %total
"""

FIXTURE_C = """!AXIOM v0.1 @core
@node #false_post
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0 AND x <= 10
    POST: OUT > 999999
  BODY:
    %result = VAL x
    RET %result
"""

FIXTURE_D = """!AXIOM v0.1 @core
@node #vacuous
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 5 AND x <= 3
    POST: OUT >= 0
  BODY:
    %result = VAL x
    RET %result
"""


def _lsp_offset(text, position):
    lines = text.splitlines(keepends=True)
    line_no = position["line"]
    if line_no == len(lines):
        assert position["character"] == 0
        return len(text)
    assert 0 <= line_no < len(lines)
    prefix = sum(len(line) for line in lines[:line_no])
    line = lines[line_no].rstrip("\r\n")
    units = 0
    for index, char in enumerate(line):
        if units == position["character"]:
            return prefix + index
        units += 2 if ord(char) > 0xFFFF else 1
        assert units <= position["character"], "LSP position splits a UTF-16 surrogate pair"
    assert units == position["character"], "LSP character is outside the line"
    return prefix + len(line)


def _apply_edit(text, change):
    rng = change["range"]
    start = _lsp_offset(text, rng["start"])
    end = _lsp_offset(text, rng["end"])
    return text[:start] + change["newText"] + text[end:]


class TestPhase29LspDiagnostics(unittest.TestCase):
    def _open(self, srv, text, uri="file:///tmp/fixture.ax"):
        out = srv.handle_message({"id": 1, "method": "textDocument/didOpen",
                                  "params": {"textDocument": {"uri": uri, "text": text}}})
        return out[0]["params"]["diagnostics"]

    def _actions(self, srv, uri="file:///tmp/fixture.ax"):
        return srv.handle_message({"id": 2, "method": "textDocument/codeAction",
                                   "params": {"textDocument": {"uri": uri}}})[0]["result"]

    def _rediagnose(self, text):
        srv = AxiomLSPServer()
        return self._open(srv, text), srv

    # ---- Fixture A: unknown opcode ---------------------------------------
    def test_fixture_a_unknown_opcode_range_code_and_replace_action(self):
        srv = AxiomLSPServer()
        diags = self._open(srv, FIXTURE_A)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-SYN-001")
        line_no = 10
        line = FIXTURE_A.split("\n")[line_no]
        col = line.index("ADDX")
        self.assertEqual(d["range"], {"start": {"line": line_no, "character": col},
                                      "end": {"line": line_no, "character": col + len("ADDX")}})
        actions = self._actions(srv)
        matches = [a for a in actions if a["title"] == "Replace unknown opcode with 'ADD'"]
        self.assertEqual(len(matches), 1)
        change = matches[0]["edit"]["changes"]["file:///tmp/fixture.ax"][0]
        new_text = _apply_edit(FIXTURE_A, change)
        self.assertEqual(new_text, FIXTURE_A.replace("ADDX", "ADD"))
        diags2, _ = self._rediagnose(new_text)
        self.assertEqual(diags2, [])

    # ---- Fixture B: unknown Record field ---------------------------------
    def test_fixture_b_unknown_record_field_range_code_and_rename_action(self):
        srv = AxiomLSPServer()
        diags = self._open(srv, FIXTURE_B)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-STATIC-001")
        line_no = 15
        line = FIXTURE_B.split("\n")[line_no]
        col = line.index("taxes")
        self.assertEqual(d["range"], {"start": {"line": line_no, "character": col},
                                      "end": {"line": line_no, "character": col + 5}})
        actions = self._actions(srv)
        matches = [a for a in actions
                   if a["title"] == "Rename unknown Record field 'taxes' to 'tax'"]
        self.assertEqual(len(matches), 1)
        change = matches[0]["edit"]["changes"]["file:///tmp/fixture.ax"][0]
        new_text = _apply_edit(FIXTURE_B, change)
        self.assertEqual(new_text, FIXTURE_B.replace(
            "    %tax_part = PROJECT [%invoice, taxes]",
            "    %tax_part = PROJECT [%invoice, tax]",
        ))
        diags2, _ = self._rediagnose(new_text)
        self.assertNotIn("AX-LSP-STATIC-001", [x.get("code") for x in diags2])

    # ---- Fixture C: false POST + pinned test ------------------------------
    def test_fixture_c_false_post_range_witness_and_pinned_action(self):
        srv = AxiomLSPServer()
        diags = self._open(srv, FIXTURE_C)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-SMT-001")
        line_no = 8
        line = FIXTURE_C.split("\n")[line_no]
        self.assertEqual(d["range"], {"start": {"line": line_no, "character": line.index("POST:")},
                                      "end": {"line": line_no, "character": len(line)}})
        self.assertEqual(d["data"]["witness"], {"x": 0})
        self.assertEqual(d["data"]["actual_out"], "0")
        actions = self._actions(srv)
        titles = [a["title"] for a in actions]
        repair_actions = [a for a in actions if a["title"] == "Insert AXIOM-0 REPAIR_HOLE scaffold"]
        self.assertEqual(len(repair_actions), 1)
        repair_edit = repair_actions[0]["edit"]["changes"]["file:///tmp/fixture.ax"][0]
        scaffold_text = _apply_edit(FIXTURE_C, repair_edit)
        self.assertEqual(scaffold_text, FIXTURE_C.replace(
            "!AXIOM v0.1 @core\n",
            "!AXIOM v0.1 @core\n\n"
            "?hole #patch_false_post_0\n"
            "  IN: [x: Int64]\n"
            "  OUT: Int64\n"
            "  CAPS: []\n"
            "  BUDGET: [Latency<=2ms]\n"
            "  SPEC:\n"
            "    PRE: x >= 0 AND x <= 10\n"
            "    POST: OUT > 999999\n",
        ))
        parsed_scaffold = parse_l1(scaffold_text)
        self.assertEqual([h.name for h in parsed_scaffold.holes], ["#patch_false_post_0"])
        scaffold_diags, scaffold_srv = self._rediagnose(scaffold_text)
        self.assertEqual(scaffold_diags[0]["code"], "AX-LSP-SMT-001")
        self.assertNotIn("Insert AXIOM-0 REPAIR_HOLE scaffold",
                         [a["title"] for a in self._actions(scaffold_srv)])
        matches = [a for a in actions if a["title"] == "Insert PINNED_TEST from witness"]
        self.assertEqual(len(matches), 1)
        change = matches[0]["edit"]["changes"]["file:///tmp/fixture.ax"][0]
        new_text = _apply_edit(FIXTURE_C, change)
        expected = FIXTURE_C.replace("    POST: OUT > 999999\n",
                                     "    POST: OUT > 999999\n    TEST: [0] => 0\n")
        self.assertEqual(new_text, expected)
        diags2, srv2 = self._rediagnose(new_text)
        self.assertEqual(len(diags2), 1)
        self.assertEqual(diags2[0]["code"], "AX-LSP-SMT-001")
        self.assertEqual(diags2[0]["range"], d["range"])
        self.assertEqual(diags2[0]["data"], d["data"])
        parsed = parse_l1(new_text)
        self.assertEqual(parsed.nodes[0].spec.tests[0].inputs, [0])
        self.assertEqual(parsed.nodes[0].spec.tests[0].expected, 0)
        titles2 = [a["title"] for a in self._actions(srv2)]
        self.assertNotIn("Insert PINNED_TEST from witness", titles2)

    # ---- Fixture D: vacuous PRE code --------------------------------------
    def test_fixture_d_vacuous_pre_smt002_range(self):
        srv = AxiomLSPServer()
        diags = self._open(srv, FIXTURE_D)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-SMT-002")
        line_no = 7
        line = FIXTURE_D.split("\n")[line_no]
        self.assertEqual(d["range"], {"start": {"line": line_no, "character": line.index("PRE:")},
                                      "end": {"line": line_no, "character": len(line)}})

    def test_lsp_columns_use_utf16_code_units(self):
        rng = AxiomLSPServer._range_for_line_columns(["a😀bad"], 0, 2, 5)
        self.assertEqual(rng, {"start": {"line": 0, "character": 3},
                               "end": {"line": 0, "character": 6}})

    # ---- Syntax regression (existing correct line/col preserved) ----------
    def test_syntax_error_range_within_line(self):
        bad = FIXTURE_A.replace("ADDX [x, 1]", "ADD [x, 1")
        srv = AxiomLSPServer()
        diags = self._open(srv, bad)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-SYN-001")
        line = bad.split("\n")[d["range"]["start"]["line"]]
        self.assertGreaterEqual(d["range"]["start"]["character"], 0)
        self.assertLessEqual(d["range"]["end"]["character"], len(line))
        self.assertGreater(d["range"]["end"]["character"], d["range"]["start"]["character"])


    # ---- Fixture E/F/G: CONSTRUCT field mismatch (peer BF29-PEER-01) -------
    def _construct_src(self, fields):
        return ("!AXIOM v0.1 @core\n"
                "@type #Inv\n"
                "  BASE: Record[net: Int64, tax: Int64]\n"
                "@node #tot\n"
                "  IN: [n: Int64, t: Int64]\n"
                "  OUT: Int64\n"
                "  CAPS: []\n"
                "  BUDGET: [Latency<=2ms]\n"
                "  SPEC:\n"
                "    PRE: n >= 0 AND n <= 1000000 AND t >= 0 AND t <= 1000000\n"
                "  BODY:\n"
                f"    %i = CONSTRUCT #Inv [{fields}]\n"
                "    %a = PROJECT [%i, net]\n"
                "    RET %a\n")

    def test_fixture_e_construct_unknown_field_token_and_rename(self):
        src = self._construct_src("net: n, taxes: n")
        srv = AxiomLSPServer()
        diags = self._open(srv, src)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-STATIC-001")
        line_no = 11
        line = src.split("\n")[line_no]
        col = line.index("taxes")
        self.assertEqual(d["range"], {"start": {"line": line_no, "character": col},
                                      "end": {"line": line_no, "character": col + 5}})
        self.assertEqual(d["data"]["field"], "taxes")
        self.assertEqual(d["data"]["record_type"], "Inv")
        self.assertEqual(d["data"]["missing_fields"], ["tax"])
        actions = self._actions(srv)
        matches = [a for a in actions
                   if a["title"] == "Rename unknown Record field 'taxes' to 'tax'"]
        self.assertEqual(len(matches), 1)
        change = matches[0]["edit"]["changes"]["file:///tmp/fixture.ax"][0]
        new_text = _apply_edit(src, change)
        self.assertEqual(new_text, src.replace("taxes: n", "tax: n"))
        diags2, _ = self._rediagnose(new_text)
        self.assertNotIn("AX-LSP-STATIC-001", [x.get("code") for x in diags2])

    def test_fixture_f_construct_missing_only_instruction_range_no_rename(self):
        src = self._construct_src("net: n")
        srv = AxiomLSPServer()
        diags = self._open(srv, src)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-STATIC-001")
        line_no = 11
        line = src.split("\n")[line_no]
        self.assertEqual(d["range"], {"start": {"line": line_no, "character": line.index("%i")},
                                      "end": {"line": line_no, "character": line.index("]") + 1}})
        self.assertNotIn("Rename unknown Record field", str(self._actions(srv)))

    def test_fixture_g_construct_extra_only_token_range_no_rename(self):
        src = self._construct_src("net: n, tax: n, taxes: n")
        srv = AxiomLSPServer()
        diags = self._open(srv, src)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-STATIC-001")
        line_no = 11
        line = src.split("\n")[line_no]
        col = line.index("taxes")
        self.assertEqual(d["range"], {"start": {"line": line_no, "character": col},
                                      "end": {"line": line_no, "character": col + 5}})
        self.assertNotIn("Rename unknown Record field", str(self._actions(srv)))

    def test_pinned_test_crlf_newline_matches_document(self):
        crlf = FIXTURE_C.replace("\n", "\r\n")
        srv = AxiomLSPServer()
        self._open(srv, crlf)
        matches = [a for a in self._actions(srv)
                   if a["title"] == "Insert PINNED_TEST from witness"]
        self.assertEqual(len(matches), 1)
        change = matches[0]["edit"]["changes"]["file:///tmp/fixture.ax"][0]
        self.assertTrue(change["newText"].startswith("\r\n"))
        new_text = _apply_edit(crlf, change)
        self.assertIn("\r\n    TEST: [0] => 0\r\n", new_text)
        self.assertEqual(new_text.count("\n"), new_text.count("\r\n"))

    def test_syntax_unclosed_delimiter_range_is_instruction_not_whitespace(self):
        bad = ("!AXIOM v0.1 @core\n"
               "@node #n\n"
               "  IN: [x: Int64, y: Int64]\n"
               "  OUT: Int64\n"
               "  CAPS: []\n"
               "  BUDGET: [Latency<=2ms]\n"
               "  SPEC:\n"
               "    PRE: x >= 0 AND y >= 0\n"
               "    POST: OUT >= 0\n"
               "  BODY:\n"
               "    %r = ADD [x, y)\n"
               "    RET %r\n")
        srv = AxiomLSPServer()
        diags = self._open(srv, bad)
        self.assertEqual(len(diags), 1)
        d = diags[0]
        self.assertEqual(d["code"], "AX-LSP-SYN-001")
        line_no = 10
        line = bad.split("\n")[line_no]
        self.assertEqual(d["range"]["start"], {"line": line_no, "character": line.index("%r")})
        self.assertEqual(d["range"]["end"], {"line": line_no, "character": len(line)})
        self.assertFalse(line[d["range"]["start"]["character"]].isspace())

    def test_phase29_status_claims_describe_delivered_state(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f29", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 29 · AX-DIAGNOSTICS |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [x] **Phase 29 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 29 closure (independent peer re-audit)", 1)[1]
        _plan_rows = [ln for ln in read(
            "docs/project/01_Planejamento_e_Roadmap/"
            "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md"
        ).splitlines() if ln.startswith("- 13. Fase 29 ")]
        self.assertEqual(len(_plan_rows), 1)
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Encerramento da Fase 29", 1)[1]
        _report = read("docs/project/auditoria-fase29/AX-PHASE29-001_RELATORIO.md")
        _verdict = read("docs/project/auditoria-fase29/AX-PHASE29-002_VEREDITO_PEER_R1.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_rows[0],
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 29 remains PLANNED", "Fase 29 PLANNED", "fixtures a/b/c/d")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("AX-LSP-SMT-001", _text, _name)
            self.assertIn("c9be9b4", _text, _name)
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["GOV"])
        self.assertIn("PINNED_TEST", _report)
        self.assertIn("A–G", _report)
        self.assertNotIn("A/B/C/D", _report)
        # The archived verdict quotes the stale A/B/C/D citation it
        # imposed as mandatory correction; it is evidence, not a claim.
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("c9be9b4fdf2b80882329795c46de15c5adcaf06f", _verdict)
        self.assertIn("AX-LSP-STATIC-001", _verdict)


if __name__ == "__main__":
    unittest.main()
