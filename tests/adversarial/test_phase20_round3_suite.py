"""Phase 20 round 3: one regression test per Carbon r2 re-audit bypass.

Structural fixes under test: static_analyzer is the single source of
truth (GBNF delegates, default reject), MCP authority only from operator
server config, every entrypoint requires operator policy for @cap/GATE,
uniform register metadata (origin join, conf_floor MAX, Union type),
PC-taint at standalone RET and effectful HOLE, Escalated anywhere in
scalar OUT, bounded GATE declassification intervals, cache-hit latency.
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

from axiomc.gbnf_gen import validate_line_against_scoped_gbnf
from axiomc.graph_workspace import AxiomGraphWorkspace
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.policy import policy_from_dict
from axiomc.registry import AxiomMerkleRegistry, RegistryVerificationError
from axiomc.static_analyzer import analyze_program_static
from tests.operator_fixture import operator_policy

CAP = "@cap #V\n  ALLOW: [Pay]\n  DENY: []\n"


def errs(src, policy=None):
    return analyze_program_static(parse_l1(src), policy=policy or operator_policy())


def gate_src(pred, pre="1 == 1"):
    return ("!AXIOM v0.1 @core\n" + CAP +
            "@node #g\n  IN: [u: Int64<Origin:External>, a: Int64, b: Int64, x: Int64, v: @cap#V]\n"
            "  OUT: Int64\n  CAPS: [#V]\n  BUDGET: [Latency<=2ms, Calls<=1]\n"
            f"  SPEC:\n    PRE: {pre}\n    POST: OUT == OUT\n  BODY:\n"
            f"    %0 = GATE u REQUIRE ({pred}) ELSE RET Rejected(0)\n"
            "    %1 = CALL v.Pay [%0]\n    RET %1\n")


INFER = """@infer #{name}
  IN: [note: Str<Origin:External>]
  OUT: Int64<Origin:Model, Conf>={conf}>
  MODEL: Fast
  BUDGET: [Latency<=25ms, Tokens<=128]
  PROMPT: "score"
  VERIFY: OUT >= 0 AND OUT <= 100
  FALLBACK: Return(Err.HighRisk)
"""


class TestPhase20Round3(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p20r3_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # P0-08 GATE interval soundness -------------------------------------
    def test_p0_08_pre_masking_fail_closed(self):
        src = gate_src("val >= a AND val <= b",
                       pre="a == -9223372036854775808 AND b == 9223372036854775807 AND x + 0 >= 0")
        self.assertTrue(errs(src))

    def test_p0_08_degenerate_and_symbolic_intervals_rejected(self):
        self.assertTrue(errs(gate_src("val >= -9223372036854775807 AND val <= 9223372036854775806")))
        self.assertTrue(errs(gate_src("val >= a AND val <= b")))
        # Bounded symbolic interval proved under PRE is accepted.
        self.assertEqual(errs(gate_src("val >= a AND val <= b",
                                       pre="a >= 0 AND b <= 100 AND a <= b")), [])

    def test_p0_08_one_sided_required_bounds_insufficient(self):
        pol = policy_from_dict(
            {"version": 1, "caps": {"#V": {"allow": ["Pay"]}},
             "gate": {"min_confidence_bps": 9500, "required_bounds": ["val >= 0"]}},
            allow_unsigned_policy=True)
        self.assertTrue(any("required_bounds" in e
                            for e in errs(gate_src("val >= 0 AND val <= 100"), policy=pol)))

    def test_p0_08_model_conf_plus_neq_not_enough(self):
        src = ("!AXIOM v0.1 @stochastic\n" + CAP + INFER.format(name="risk", conf="0.95") +
               "@node #g\n  IN: [note: Str<Origin:External>, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=40ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
               "    %0 = INFER #risk [note]\n"
               "    %1 = GATE %0 REQUIRE (Conf>=0.95 AND val != 123456789) ELSE RET Rejected(0)\n"
               "    %2 = CALL v.Pay [%1]\n    RET %2\n")
        self.assertTrue(errs(src))
        good = src.replace("val != 123456789", "val >= 0 AND val <= 100")
        self.assertEqual(errs(good), [])

    def test_p0_08_max_declassify_width_policy(self):
        pol = policy_from_dict(
            {"version": 1, "caps": {"#V": {"allow": ["Pay"]}},
             "gate": {"min_confidence_bps": 9500, "max_declassify_width": 50}},
            allow_unsigned_policy=True)
        self.assertTrue(errs(gate_src("val >= 0 AND val <= 100"), policy=pol))
        self.assertEqual(errs(gate_src("val >= 0 AND val <= 50"), policy=pol), [])

    # P0-08b conf_floor / origin join -----------------------------------
    def test_p0_08b_conf_floor_combines_by_max(self):
        src = ("!AXIOM v0.1 @stochastic\n" + CAP +
               INFER.format(name="strong", conf="0.99") + INFER.format(name="weak", conf="0.10") +
               "@node #g\n  IN: [note: Str<Origin:External>, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=60ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
               "    %0 = INFER #strong [note]\n    %1 = INFER #weak [note]\n"
               "    %2 = EQ [%0, %1]\n    %3 = ADD [%0, %1]\n    %4 = DIV [%3, 2]\n"
               "    %5 = GATE %4 REQUIRE (Conf>=0.50 AND val >= 0 AND val <= 100) ELSE RET Rejected(0)\n"
               "    %6 = CALL v.Pay [%5]\n    RET %6\n")
        self.assertTrue(any("EPISTEMIC_GATE_CHECK" in e for e in errs(src)))

    def test_p0_08b_send_recv_preserves_conf_floor(self):
        src = ("!AXIOM v0.1 @async\n" + CAP + INFER.format(name="risk", conf="0.99") +
               "@node #g\n  IN: [note: Str<Origin:External>, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=60ms, Calls<=1, Queue<=4]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
               "    %0 = INFER #risk [note]\n    %1 = CHAN_NEW [4]\n"
               "    %2 = SEND [%1, %0]\n    %3 = RECV [%1]\n"
               "    %4 = GATE %3 REQUIRE (Conf>=0.50 AND val >= 0 AND val <= 100) ELSE RET Rejected(0)\n"
               "    %5 = CALL v.Pay [%4]\n    RET %5\n")
        self.assertTrue(errs(src))

    def test_p0_08b_call_and_hole_join_model_origin(self):
        helper = ("@node #helper\n  IN: [note: Str<Origin:External>]\n"
                  "  OUT: Int64<Origin:Model, Conf>=0.99>\n  CAPS: []\n"
                  "  BUDGET: [Latency<=40ms]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
                  "    %0 = INFER #risk [note]\n    RET %0\n")
        for call_line in ("%0 = CALL #helper [note]", "%0 = HOLE #helper [note]"):
            src = ("!AXIOM v0.1 @stochastic\n" + CAP + INFER.format(name="risk", conf="0.99") +
                   (helper if "CALL" in call_line else
                    "?hole #helper\n  IN: [note: Str<Origin:External>]\n"
                    "  OUT: Int64<Origin:Model, Conf>=0.99>\n  CAPS: []\n"
                    "  BUDGET: [Latency<=40ms]\n  SPEC:\n    PRE: 1 == 1\n"
                    "@fill #helper BY Agent[Test]\n  BODY:\n"
                    "    %0 = INFER #risk [note]\n    RET %0\n") +
                   "@node #g\n  IN: [u: Int64<Origin:External>, note: Str<Origin:External>, v: @cap#V]\n"
                   "  OUT: Int64\n  CAPS: [#V]\n  BUDGET: [Latency<=60ms, Calls<=1]\n"
                   "  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
                   f"    {call_line}\n"
                   "    %1 = GATE %0 REQUIRE (val >= 0 AND val <= 100) ELSE RET Rejected(0)\n"
                   "    %2 = CALL v.Pay [%1]\n    RET %2\n")
            self.assertTrue(errs(src), call_line)

    # P0-09 / P1-15 PC taint --------------------------------------------
    def test_p0_09_standalone_pc_taint_ret_rejected(self):
        src = ("!AXIOM v0.1 @async\n@node #leak\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
               "  BUDGET: [Latency<=2ms, Persist<=64B]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n"
               "    %0 = PERSIST_LOAD [0]\n    %1 = GUARD (%0 > 0) ELSE RET 0\n"
               "    %2 = CONST 1\n    RET %2\n")
        self.assertTrue(any("EPISTEMIC_TAINT_CHECK" in e for e in errs(src)))

    def test_p1_15_hole_under_pc_taint_rejected(self):
        src = ("!AXIOM v0.1 @core\n" + CAP +
               "?hole #do_pay\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: [#V]\n"
               "  BUDGET: [Latency<=5ms, Calls<=1]\n  SPEC:\n    PRE: x >= 0\n"
               "@fill #do_pay BY Agent[Test]\n  BODY:\n"
               "    %0 = CALL v.Pay [x]\n    RET %0\n"
               "@node #m\n  IN: [u: Int64<Origin:External>, x: Int64, v: @cap#V]\n  OUT: Int64\n"
               "  CAPS: [#V]\n  BUDGET: [Latency<=10ms, Calls<=1]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n"
               "    %0 = GUARD (u > 0) ELSE RET Rejected(0)\n"
               "    %1 = HOLE #do_pay [x]\n    RET %1\n")
        self.assertTrue(any("PC_TAINT_CHECK" in e for e in errs(src)))

    # P0-10 GBNF delegation ---------------------------------------------
    def _gbnf_prog(self, body, extra=""):
        return parse_l1(
            "!AXIOM v0.1 @async\n" + CAP + extra +
            "@node #m\n  IN: [u: Int64<Origin:External>, x: Int64, v: @cap#V]\n  OUT: Int64\n"
            "  CAPS: [#V]\n  BUDGET: [Latency<=10ms, Calls<=2, Persist<=64B, Queue<=4, Tasks<=2]\n"
            "  SPEC:\n    PRE: x >= 0\n  BODY:\n" + body + "    RET %0\n")

    def test_p0_10_gbnf_spawn_await_call_rejected(self):
        helper = ("@node #fetch\n  IN: [id: Int64]\n  OUT: Int64<Origin:External>\n  CAPS: []\n"
                  "  BUDGET: [Latency<=2ms, Persist<=64B]\n  SPEC:\n    PRE: id >= 0\n  BODY:\n"
                  "    %0 = PERSIST_LOAD [0]\n    RET %0\n")
        prog = self._gbnf_prog("    %0 = SPAWN #fetch [x]\n    %1 = AWAIT [%0]\n", extra=helper)
        ok, _ = validate_line_against_scoped_gbnf(
            prog, "%2 = CALL v.Pay [%1]", "#m", ["%0", "%1"], policy=operator_policy())
        self.assertFalse(ok)

    def test_p0_10_gbnf_two_hop_and_map_fold_closure_rejected(self):
        helpers = ("@node #load2\n  IN: [id: Int64]\n  OUT: Int64<Origin:External>\n  CAPS: []\n"
                   "  BUDGET: [Latency<=2ms, Persist<=64B]\n  SPEC:\n    PRE: id >= 0\n  BODY:\n"
                   "    %0 = PERSIST_LOAD [0]\n    RET %0\n"
                   "@node #load1\n  IN: [id: Int64]\n  OUT: Int64\n  CAPS: []\n"
                   "  BUDGET: [Latency<=5ms, Persist<=64B]\n  SPEC:\n    PRE: id >= 0\n  BODY:\n"
                   "    %0 = CALL #load2 [id]\n    RET %0\n")
        prog = self._gbnf_prog("    %0 = CALL #load1 [x]\n", extra=helpers)
        ok, _ = validate_line_against_scoped_gbnf(
            prog, "%1 = CALL v.Pay [%0]", "#m", ["%0"], policy=operator_policy())
        self.assertFalse(ok)
        prog2 = self._gbnf_prog("    %0 = FOLD [x, #load1, 0]\n", extra=helpers)
        ok2, _ = validate_line_against_scoped_gbnf(
            prog2, "%1 = CALL v.Pay [%0]", "#m", ["%0"], policy=operator_policy())
        self.assertFalse(ok2)

    def test_p0_10_gbnf_default_reject_and_persist_store(self):
        prog = self._gbnf_prog("    %0 = CONST 1\n")
        ok, _ = validate_line_against_scoped_gbnf(
            prog, "%1 = PERSIST_STORE [0, u]", "#m", ["%0"], policy=operator_policy())
        self.assertFalse(ok)
        ok2, _ = validate_line_against_scoped_gbnf(
            prog, "%1 = FROBNICATE [0]", "#m", ["%0"], policy=operator_policy())
        self.assertFalse(ok2)
        # No operator policy for a @cap program: fail-closed.
        ok3, _ = validate_line_against_scoped_gbnf(prog, "%1 = CONST 2", "#m", ["%0"])
        self.assertFalse(ok3)

    # P0-12 authority / entrypoints --------------------------------------
    def _self_grant_src(self):
        return ("!AXIOM v0.1 @core\n@cap #Root\n  ALLOW: [DeleteEverything]\n  DENY: []\n"
                "@node #m\n  IN: [x: Int64, r: @cap#Root]\n  OUT: Int64\n  CAPS: [#Root]\n"
                "  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT == OUT\n"
                "  BODY:\n    %0 = CALL r.DeleteEverything [x]\n    RET %0\n")

    def test_p0_12_analyze_without_policy_rejected(self):
        self.assertTrue(any("POLICY_REQUIRED" in e for e in
                            analyze_program_static(parse_l1(self._self_grant_src()))))

    def test_p0_12_mcp_authority_args_rejected_and_no_cache_poison(self):
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp"))
        forged = {"version": 1, "caps": {"#Root": {"allow": ["DeleteEverything"]}}}
        for args in ({"source": self._self_grant_src(), "policy": forged,
                      "allow_unsigned_policy": True},
                     {"source": self._self_grant_src(), "policy": forged,
                      "trusted_pubkeys": ["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="]}):
            res = srv._tool_check(args)
            self.assertEqual(res["status"], "REJECTED")
            self.assertEqual(res["stage"], "AUTHORITY_FROM_CALLER")
        # Strict call after forge attempts: no poisoned memo PROVED.
        res = srv._tool_check({"source": self._self_grant_src()})
        self.assertEqual(res["status"], "REJECTED")
        self.assertFalse(res.get("cache_hit"))

    def test_p0_12_mcp_operator_policy_from_server_config(self):
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp2"),
                             policy=operator_policy())
        src = gate_src("val >= 0 AND val <= 100")
        res = srv._tool_check({"source": src})
        self.assertEqual(res["status"], "PROVED", res)
        res2 = srv._tool_check({"source": src})
        self.assertTrue(res2.get("cache_hit"))

    def test_p0_12_graph_and_registry_without_policy_rejected(self):
        ws = AxiomGraphWorkspace("t")
        loaded = ws.load_program(self._self_grant_src())
        self.assertNotEqual(loaded["status"], "OPEN_PROVED")
        up = ws.upsert("@node #n\n  IN: [x: Int64, r: @cap#Root]\n  OUT: Int64\n  CAPS: [#Root]\n"
                       "  BUDGET: [Latency<=2ms, Calls<=1]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n"
                       "    %0 = CALL r.DeleteEverything [x]\n    RET %0\n")
        self.assertNotEqual(up.status, "APPLIED_PROVED")
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"))
        with self.assertRaises(RegistryVerificationError):
            reg.publish(self._self_grant_src())

    def test_p0_12_cli_emit_c_policy_flags(self):
        ax = os.path.join(self.tmp, "g.ax")
        pol = os.path.join(self.tmp, "policy.json")
        with open(ax, "w", encoding="utf-8") as fh:
            fh.write(gate_src("val >= 0 AND val <= 100"))
        with open(pol, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "caps": {"#V": {"allow": ["Pay"]}},
                       "gate": {"min_confidence_bps": 9500}}, fh)
        ok = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-c", ax,
                             "--policy", pol, "--allow-unsigned-policy"],
                            capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("ax_invoke", ok.stdout)
        no_pol = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "emit-c", ax],
                                capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(no_pol.returncode, 1)

    # ADR-002.2 abstention ------------------------------------------------
    def test_adr002_guard_escalated_scalar_out_rejected(self):
        src = ("!AXIOM v0.1 @core\n@node #m\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
               "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n"
               "    %0 = GUARD (0 == 1) ELSE RET Escalated(0)\n    %1 = CONST 1\n    RET %1\n")
        self.assertTrue(any("ABSTENTION_CHECK" in e for e in errs(src)))

    def test_adr002_union_propagates_val_add_send_recv_extern(self):
        head = ("!AXIOM v0.1 @async\n@type #Outcome\n  BASE: Union[Ok: Int64, Uncertain: Int64]\n"
                + CAP +
                "@extern #ext_pay\n  CAP: #V\n  OP: Pay\n  ABI: C\n"
                "  SYMBOL: \"ext_pay\"\n  IN: [x: Int64]\n"
                "  OUT: Int64<Origin:External>\n  BUDGET: [Latency<=1ms]\n")
        variants = [
            "    %0 = VAL o\n    %1 = CALL v.Pay [%0]\n    RET %1\n",
            "    %0 = ADD [o, 0]\n    RET %0\n",
            "    %0 = CHAN_NEW [4]\n    %1 = SEND [%0, o]\n    %2 = RECV [%0]\n"
            "    %3 = CALL v.Pay [%2]\n    RET %3\n",
            "    %0 = CALL #ext_pay [o]\n    RET %0\n",
        ]
        for body in variants:
            src = (head + "@node #m\n  IN: [o: #Outcome, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n"
                   "  BUDGET: [Latency<=10ms, Calls<=2, Queue<=4]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n"
                   + body)
            self.assertTrue(any("ABSTENTION_CHECK" in e for e in errs(src)), body)

    # Cache latency --------------------------------------------------------
    def test_cache_hit_skips_reanalysis_and_binds_policy(self):
        src = gate_src("val >= 0 AND val <= 100")
        cache = AxiomMerkleCache(cache_dir=self.tmp, policy=operator_policy())
        art1 = cache.build_verified(src)
        self.assertFalse(art1.cache_hit)
        t0 = time.perf_counter()
        art2 = cache.build_verified(src)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        self.assertTrue(art2.cache_hit)
        self.assertLess(dt_ms, 5.0)
        # A different (denying) operator policy must not reuse the verdict.
        deny = policy_from_dict({"version": 1, "caps": {}}, allow_unsigned_policy=True)
        cache2 = AxiomMerkleCache(cache_dir=self.tmp, policy=deny)
        with self.assertRaises(ValueError):
            cache2.build_verified(src)


if __name__ == "__main__":
    unittest.main()
