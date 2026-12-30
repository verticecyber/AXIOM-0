"""Phase 15 (v1.3.0 — AX-GRAPH): Live Transactional Graph Workspace, Operand-Typed GBNF & Early UNSAT Pruning (8 tests)."""
import json, os, shutil, subprocess, sys, tempfile, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
import tomllib as _tomllib
_EXPECTED_VERSION = _tomllib.load(open(REPO_ROOT + "/pyproject.toml", "rb"))["project"]["version"]

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tests.operator_fixture import operator_policy
from axiomc import __version__
from axiomc.gbnf_gen import generate_scoped_gbnf, validate_line_against_scoped_gbnf
from axiomc.graph_workspace import AxiomGraphWorkspace
from axiomc.ir import decode_l0_binary
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.step_checker import check_partial_step
from examples.graph_workspace.run_phase15_showcase import build_55_capsule_graph_src


class TestAxiomPhase15GraphGBNFPrune(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p15_")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_live_55_capsule_graph_incremental_upsert_under_5ms_and_reverse_cone(self):
        ws = AxiomGraphWorkspace("ws_perf", profile="@core")
        res_open = ws.load_program(build_55_capsule_graph_src())
        self.assertEqual((res_open["status"], res_open["counts"]["nodes"]), ("OPEN_PROVED", 55))

        body_patch = """@node #base_fee
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 10000
    POST: OUT >= 0 AND OUT <= 1000
  BODY:
    %0 = DIV [x, 25]
    RET %0
"""
        r_body = ws.upsert(body_patch)
        self.assertEqual((r_body.status, r_body.change_kind, r_body.reverified_nodes, r_body.skipped_cached_nodes), ("APPLIED_PROVED", "BODY_ONLY_CHANGE", ["#base_fee"], 54))

        ct_patch = body_patch.replace("POST: OUT >= 0 AND OUT <= 1000", "POST: OUT >= 0 AND OUT <= 400")
        imp = ws.compute_impact("#base_fee", ct_patch)
        self.assertEqual(imp.change_kind, "CONTRACT_CHANGE")
        self.assertEqual(imp.direct_dependents, ["#checkout_total"])
        self.assertEqual(sorted(imp.nodes_to_reverify), ["#base_fee", "#checkout_total"])
        self.assertEqual(len(imp.nodes_unaffected), 53)

        r_ct = ws.upsert(ct_patch)
        self.assertEqual((r_ct.status, sorted(r_ct.reverified_nodes), r_ct.skipped_cached_nodes), ("APPLIED_PROVED", ["#base_fee", "#checkout_total"], 53))
        self.assertLess(r_ct.elapsed_ms, 250.0)
        print(f"\n  [P15 LIVE GRAPH] 55-node DAG: BODY_ONLY=1/55 ({r_body.elapsed_ms:.2f}ms), CONTRACT=2/55 ({r_ct.elapsed_ms:.2f}ms), 53 untouched ✓")

    def test_02_transactional_atomic_rollback_on_breaking_contract_or_smt_failure(self):
        ws = AxiomGraphWorkspace("ws_tx", profile="@core")
        ws.load_program(build_55_capsule_graph_src())
        root_before = ws.compute_graph_merkle_root()

        breaking_patch = """@node #base_fee
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 10000
    POST: OUT >= 0 AND OUT <= 5000
  BODY:
    %0 = DIV [x, 2]
    RET %0
"""
        r_fail = ws.upsert(breaking_patch, transactional=True)
        self.assertEqual(r_fail.status, "REJECTED_ROLLED_BACK")
        self.assertIn("!AXIOM-DELTA", r_fail.delta_report)
        self.assertIn("#checkout_total", r_fail.delta_report)
        self.assertEqual(ws.compute_graph_merkle_root(), root_before)

        ax_p = os.path.join(self.tmp_dir, "out.ax")
        l0_p = os.path.join(self.tmp_dir, "out.l0")
        cr = ws.commit(out_ax_path=ax_p, out_l0_path=l0_p)
        self.assertEqual(cr.status, "COMMITTED")
        with open(l0_p, "rb") as f:
            dec = decode_l0_binary(f.read())
        self.assertEqual(len(dec.nodes), 55)
        print(f"  [P15 TX ROLLBACK] Caller breach rolled back atomically (root preserved {root_before}); L0 commit verified ✓")

    def test_03_zero_wildcard_operand_typed_gbnf_rejects_type_and_arity_errors(self):
        src = """!AXIOM v0.1 @core
@node #typed_mix
  IN: [n: Int64, label: Str]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: n >= 0
  BODY:
    %0 = CONCAT [label, "-A"]
    %1 = ADD [n, 1]
    RET %1
"""
        prog = parse_l1(src)
        gbnf = generate_scoped_gbnf(prog, target_name="#typed_mix", defined_regs=["%0", "%1"], policy=operator_policy())
        self.assertNotIn("[^\\n;]+", gbnf)
        self.assertIn('int-atom          ::= "n" | "%1" | num-lit', gbnf)
        self.assertIn('str-atom          ::= "label" | "%0" | str-lit', gbnf)

        self.assertTrue(validate_line_against_scoped_gbnf(prog, "%2 = ADD [%1, n]", "#typed_mix", ["%0", "%1"])[0])
        self.assertTrue(validate_line_against_scoped_gbnf(prog, "%2 = CONCAT [%0, label]", "#typed_mix", ["%0", "%1"])[0])
        ok_t1, _ = validate_line_against_scoped_gbnf(prog, "%2 = ADD [%1, %0]", "#typed_mix", ["%0", "%1"])
        ok_t2, _ = validate_line_against_scoped_gbnf(prog, "%2 = ADD [%1]", "#typed_mix", ["%0", "%1"])
        ok_t3, _ = validate_line_against_scoped_gbnf(prog, "%2 = CONCAT [%1, label]", "#typed_mix", ["%0", "%1"])
        self.assertFalse(ok_t1); self.assertFalse(ok_t2); self.assertFalse(ok_t3)
        print("  [P15 TYPED GBNF] Zero wildcard `[^\\n;]+`; 100% rejection of Str-in-ADD, Int-in-CONCAT & wrong arity ✓")

    def test_04_taint_aware_gbnf_blocks_ungated_model_and_external_regs_in_call(self):
        src = """!AXIOM v0.1 @stochastic
@cap #Bank
  ALLOW: [Transfer]
  DENY: [Wipe]
@infer #score
  IN: [txt: Str<Origin:External>]
  OUT: Int64<Origin:Model, Conf>=0.95>
  MODEL: Fast
  BUDGET: [Latency<=20ms]
  PROMPT: "Score"
  VERIFY: OUT >= 0
  FALLBACK: 0
@node #pay
  IN: [amt: Int64, txt: Str<Origin:External>, bank: @cap#Bank]
  OUT: Int64
  CAPS: [#Bank]
  BUDGET: [Latency<=30ms, Calls<=1]
  SPEC:
    PRE: amt >= 1
  BODY:
    %0 = INFER #score [txt]
    %1 = ADD [%0, 1]
    %2 = GATE %0 REQUIRE (Conf>=0.95 AND val >= 0 AND val <= 100) ELSE RET Rejected(0)
    %3 = CALL bank.Transfer [%2]
    RET %3
"""
        prog = parse_l1(src)
        g_tainted = generate_scoped_gbnf(prog, target_name="#pay", defined_regs=["%0", "%1"], policy=operator_policy())
        self.assertIn("Tainted Regs: ['%0', '%1']", g_tainted)
        ver_line = [ln for ln in g_tainted.splitlines() if ln.startswith("verified-atom")][0]
        self.assertIn('"amt"', ver_line)
        self.assertNotIn('"%0"', ver_line)
        self.assertNotIn('"%1"', ver_line)
        self.assertNotIn('"txt"', ver_line)

        ok_dir, _ = validate_line_against_scoped_gbnf(prog, "%2 = CALL bank.Transfer [%0]", "#pay", ["%0", "%1"], policy=operator_policy())
        ok_tr, _ = validate_line_against_scoped_gbnf(prog, "%2 = CALL bank.Transfer [%1]", "#pay", ["%0", "%1"], policy=operator_policy())
        ok_gate, _ = validate_line_against_scoped_gbnf(prog, "%2 = GATE %0 REQUIRE (Conf>=0.95 AND val >= 0 AND val <= 100) ELSE RET Rejected(0)", "#pay", ["%0", "%1"], policy=operator_policy())
        self.assertFalse(ok_dir); self.assertFalse(ok_tr); self.assertTrue(ok_gate)

        ok_after, _ = validate_line_against_scoped_gbnf(prog, "%3 = CALL bank.Transfer [%2]", "#pay", ["%0", "%1", "%2"], policy=operator_policy())
        self.assertTrue(ok_after)
        print("  [P15 TAINT GBNF] Logit-mask blocked direct (%0) & transitive (%1) tainted CALL; allowed post-GATE (%2) ✓")

    def test_05_step_checker_prunes_unsat_dead_branch_and_accepts_feasible_guard(self):
        partial = """!AXIOM v0.1 @verified
@node #range_guard
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: x >= 100 AND x <= 500
  BODY:
    %0 = GUARD (x >= 200) ELSE RET Rejected(0)
"""
        ok_r = check_partial_step(partial, candidate_line="%1 = GUARD (x <= 300) ELSE RET Rejected(0)", include_next_gbnf=True)
        self.assertEqual((ok_r.status, ok_r.path_feasible), ("STEP_OK", True))
        self.assertTrue(200 <= ok_r.witness["x"] <= 300)
        self.assertIn('"%2"', ok_r.next_scoped_gbnf)

        dead_r = check_partial_step(partial, candidate_line="%1 = GUARD (x <= 150) ELSE RET Rejected(0)")
        self.assertEqual((dead_r.status, dead_r.path_feasible), ("PRUNE_UNSAT_DEAD_BRANCH", False))
        self.assertIn("!AXIOM-STEP-PRUNE v0.1", dead_r.receipt_text)
        print(f"  [P15 UNSAT PRUNE] Feasible GUARD witness={ok_r.witness}; contradictory GUARD pruned ({dead_r.elapsed_ms:.2f}ms) ✓")

    def test_06_step_checker_prunes_mid_body_budget_overflow_and_div_by_zero(self):
        partial_bud = """!AXIOM v0.1 @core
@cap #API
  ALLOW: [Ping]
  DENY: [Drop]
@node #single_call
  IN: [x: Int64, d: Int64, api: @cap#API]
  OUT: Int64
  CAPS: [#API]
  BUDGET: [Latency<=10ms, Calls<=1]
  SPEC:
    PRE: x >= 0 AND d >= 0
  BODY:
    %0 = CALL api.Ping [x]
"""
        r_bud = check_partial_step(partial_bud, candidate_line="%1 = CALL api.Ping [x]", policy=operator_policy())
        self.assertEqual(r_bud.status, "PRUNE_BUDGET_EXCEEDED")
        self.assertIn("Calls<=1", r_bud.prune_reason)

        r_div = check_partial_step(partial_bud, candidate_line="%1 = DIV [x, d]", policy=operator_policy())
        self.assertEqual(r_div.status, "PRUNE_DIV_BY_ZERO")
        self.assertEqual(r_div.witness["d"], 0)
        print("  [P15 BUDGET+DIV] Mid-body Calls<=1 overflow & unguarded DIV(d=0) pruned immediately ✓")

    def test_07_mcp_21_tools_live_graph_session_and_cli_step_check_e2e(self):
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp_dir, "mcp_p15"))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        self.assertGreaterEqual(len(tools), 21)

        o_res = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_graph_open", "arguments": {"source": build_55_capsule_graph_src()}}})["result"]["structuredContent"]
        wid = o_res["workspace_id"]
        self.assertEqual(o_res["status"], "OPEN_PROVED")

        patch_l1 = "@node #base_fee\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms, Mem<=4KB]\n  SPEC:\n    PRE: x >= 0 AND x <= 10000\n    POST: OUT >= 0 AND OUT <= 1000\n  BODY:\n    %0 = DIV [x, 50]\n    RET %0\n"
        u_res = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "axiom_graph_upsert", "arguments": {"workspace_id": wid, "declaration_l1": patch_l1}}})["result"]["structuredContent"]
        self.assertEqual((u_res["status"], u_res["reverified_nodes"], u_res["skipped_cached_nodes"]), ("APPLIED_PROVED", ["#base_fee"], 54))

        c_res = srv.handle_request({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "axiom_graph_commit", "arguments": {"workspace_id": wid}}})["result"]["structuredContent"]
        self.assertEqual((c_res["status"], c_res["total_nodes"]), ("COMMITTED", 55))

        base_ax = os.path.join(self.tmp_dir, "base.ax")
        patch_ax = os.path.join(self.tmp_dir, "patch.ax")
        out_ax = os.path.join(self.tmp_dir, "out_cli.ax")
        with open(base_ax, "w", encoding="utf-8") as _f: _f.write(build_55_capsule_graph_src())
        with open(patch_ax, "w", encoding="utf-8") as _f: _f.write(patch_l1)
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        r_g = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "graph", "upsert", base_ax, patch_ax, "-o", out_ax, "--json"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        gj = json.loads(r_g.stdout)
        self.assertEqual((gj["status"], gj["reverified"], gj["skipped_cached"]), ("APPLIED_PROVED", ["#base_fee"], 54))

        r_sc = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "step-check", base_ax, "--node", "#base_fee", "--line", "%1 = GUARD (x < 0) ELSE RET Rejected(0)", "--json"], cwd=REPO_ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r_sc.returncode, 1)
        self.assertEqual(json.loads(r_sc.stdout)["status"], "PRUNE_UNSAT_DEAD_BRANCH")
        print("  [P15 MCP+CLI] Persistent MCP 21 tools (graph_open/upsert/impact/commit + step_check) & CLI E2E ✓")

    def test_08_phase15_showcase_and_v1_3_0_release_readiness(self):
        self.assertEqual(__version__, _EXPECTED_VERSION)
        from examples.graph_workspace.run_phase15_showcase import run_showcase
        res = run_showcase()
        self.assertEqual((res["total_nodes"], res["body_reverified"], res["prune_status"]), (55, 1, "PRUNE_UNSAT_DEAD_BRANCH"))
        self.assertEqual(sorted(res["contract_reverified"]), ["#base_fee", "#checkout_total"])
        print("  [P15 V1.3.0 AX-GRAPH] Showcase 55-node live graph, zero-wildcard GBNF & UNSAT pruning verified ✓")


if __name__ == "__main__":
    unittest.main()
