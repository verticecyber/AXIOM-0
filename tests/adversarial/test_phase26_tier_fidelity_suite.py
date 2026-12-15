"""Phase 26 (AX-TIER-FIDELITY): tier fidelity across every adapter.

Covers PLAN item 10 as amended (A-G + B-01..B-06 + V2-01..V2-03):
recursive PROVED sweep, NO_OUTPUT_PROPERTY guard on five surfaces,
batch precedence, homogeneous/mixed aggregates, instrumented vs
evaluated properties, RUNTIME_GUARDED naming, valid proofs[]
artifacts, graph_commit/build separation, equiv rename, registry
publish_status compatibility, synth/swarm honest labels, LSP tier
diagnostic. Environment: Z3 + gcc required (SMT/native cases);
Node only for the pre-existing playground JS test (skip counted).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.registry import AxiomMerkleRegistry, RegistryVerificationError
from axiomc.smt_verifier import verify_equivalence, verify_program_smt, verify_node_smt
from axiomc.synth import synthesize_program_cegis
from axiomc.lsp_server import AxiomLSPServer
from examples.operator_policy import operator_policy


def _node(name="#n", tier=None, post=None, pre="x >= -10 AND x <= 10",
          body="%0 = VAL x", ret="%0", profile="@core", extra_spec=""):
    tier_line = f"  TIER: {tier}\n" if tier else ""
    post_line = f"    POST: {post}\n" if post else ""
    return (f"!AXIOM v0.1 {profile}\n@node {name}\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
            f"  BUDGET: [Latency<=2ms]\n{tier_line}  SPEC:\n    PRE: {pre}\n{post_line}{extra_spec}"
            f"  BODY:\n    {body}\n    RET {ret}\n")


SMT_OK = _node(name="#s", post="OUT >= 1", pre="x >= 0 AND x <= 1000000",
               body="%0 = ADD [x, 1]")
RUNTIME_OK = _node(tier="RUNTIME_CHECKED", post="OUT >= 0")
RUNTIME_FALSE = _node(tier="RUNTIME_CHECKED", post="OUT >= 100")
FUZZ_NOPROP = _node(tier="FUZZ_BOUNDED", pre="x >= -100000 AND x <= 100000")
FUZZ_PROP = _node(tier="FUZZ_BOUNDED", pre="x >= -100000 AND x <= 100000",
                  post="OUT >= -100000 AND OUT <= 100000", extra_spec="    TEST: [1] => 1\n")


class TestPhase26TierFidelity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p26_")
        self.cache = AxiomMerkleCache(cache_dir=os.path.join(self.tmp, "cache"))
        self.srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp"), policy=None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _call(self, name, arguments, srv=None):
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": name, "arguments": arguments}}
        return (srv or self.srv).handle_request(req)["result"]["structuredContent"]

    def _check(self, source, srv=None):
        return self._call("axiom_check", {"source": source}, srv=srv)

    # ---- Recursive PROVED sweep -----------------------------------------
    def test_proved_sweep_allowlist(self):
        pat = re.compile(r'"[^"\n]*PROVED[^"\n]*"|\'[^\'\n]*PROVED[^\'\n]*\'')
        # (file, literal) -> category justification. Tier-name tokens
        # "SMT_PROVED" (requested tier) are exempt by design and skipped.
        expected = {
            ("axiomc/cli.py", '"EQUIV_PROVED"'): "consumer gate: rc0 only for SMT equiv",
            ("axiomc/cli.py", '"SYNTHESIZED_PROVED"'): "consumer gate: rc0 only for SMT-proved synthesis",
            ("axiomc/graph_workspace.py", '"APPLIED_PROVED"'): "emitted only when node SMT-PROVED (_applied_status)",
            ("axiomc/graph_workspace.py", '"PROVED"'): "comparison vs SMT verdict (status checks)",
            ("axiomc/graph_workspace.py", '"OPEN_PROVED"'): "emitted only when aggregate is PROVED (all formal)",
            ("axiomc/graph_workspace.py", '"EQUIV_PROVED"'): "consumer gate for equiv upsert (SMT branch)",
            ("axiomc/graph_workspace.py", '"REJECTED_UNPROVED"'): "error stage name (iii)",
            ("axiomc/lens.py", '"PROVED"'): "comparison vs SMT verdict for badges",
            ("axiomc/lens.py", '"[FORMALLY PROVED ✓]"'): "badge gated on status == PROVED",
            ("axiomc/lens.py", '"[REQUIRES RESYNTHESIS / UNPROVED ⚠]"'): "unproved badge text",
            ("axiomc/lens.py", "'PROVED'"): "comparison vs SMT verdict (verify_badge)",
            ("axiomc/lens.py", '"REANCHORED_PROVED"'): "emitted only when smt_res.status == PROVED",
            ("axiomc/lsp_server.py", '"PROVED"'): "comparison: weak-tier info branch",
            ("axiomc/mcp_server.py", '"PROVED"'): "proofs gate + build gates (accepted aggregates incl. PROVED)",
            ("axiomc/multi_theory.py", '"PROVED"'): "engine returns after SMT/interval checks (SMT-gated)",
            ("axiomc/registry.py", '"PUBLISHED_SMT_PROVED"'): "publish_status emitted only for all-formal packages",
            ("axiomc/smt_verifier.py", '"PROVED"'): "SMT verdict emission + accepted set + aggregate helper (all-formal branch)",
            ("axiomc/smt_verifier.py", '"EQUIV_PROVED"'): "emitted only on SMT equivalence branch",
            ("axiomc/swarm.py", '"ARCHITECT_SPEC: PROVED_MODULAR_ASSUME_GUARANTEE ✓"'): "receipt text gated on architect spec verify (verify at site)",
            ("axiomc/synth.py", '"SYNTHESIZED_PROVED"'): "emitted only after SMT PROVED of synthesized/no-hole program",
            ("axiomc/synth.py", '"PROVED"'): "gates vs verify_node_smt status",
            ("axiomc/synth.py", '"!AXIOM-SYNTH-RECEIPT v0.1\\nSTATUS:     SYNTHESIZED_PROVED ✓\\n"'): "receipt for SMT-gated synthesis path",
            ("axiomc/lens.py", "\"[FILLED BY {fl.agent_meta} | {compute_node_merkle_hash(synth)} | {'PROVED ✓' if h_res.status == 'PROVED' and _static_ok else 'REJECTED ⚠'}]\""): "filled badge gated on status == PROVED and static ok",
            ("axiomc/smt_verifier.py", '"FOLD reducer {fn_nd.name} is not PROVED"'): "error stage text requiring callee PROVED (iii)",
            ("axiomc/smt_verifier.py", '"Unsupported opcode \'{op}\' under TIER: SMT_PROVED"'): "error text naming the tier (ii/iii)",
            ("axiomc/smt_verifier.py", '"{op} higher-order callee {fn_nd.name} is not PROVED"'): "error stage text requiring callee PROVED (iii)",
            ("axiomc/smt_verifier.py", '"!AXIOM-DELTA v0.2\\nSTATUS:   REJECTED\\nSTAGE:    MISSING_POST_SMT_PROVED ({engine_name})\\nVIOLATED: capsule has no POST obligation (and no OUT type rules) - PROVED requires a real postcondition"'): "error stage name MISSING_POST_SMT_PROVED (iii)",
            ("axiomc/data/axiom_native.c", '"UNSUPPORTED_IN_NATIVE_SUBSET: proof tier \'%s\' on @node %s outside native subset (check requires SMT_PROVED)"'): "tier-token error text (ii)",
            ("native/axiom_native.c", '"UNSUPPORTED_IN_NATIVE_SUBSET: proof tier \'%s\' on @node %s outside native subset (check requires SMT_PROVED)"'): "tier-token error text (ii)",
        }
        found = set()
        targets = []
        for dirpath, dirs, files in os.walk(os.path.join(REPO_ROOT, "axiomc")):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for fn in files:
                if fn.endswith((".py", ".c", ".gbnf")):
                    targets.append(os.path.join(dirpath, fn))
        targets.append(os.path.join(REPO_ROOT, "native", "axiom_native.c"))
        for path in targets:
            rel = os.path.relpath(path, REPO_ROOT)
            with open(path, encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    for m in pat.finditer(line):
                        lit = m.group(0)
                        if lit in ('"SMT_PROVED"', "'SMT_PROVED'"):
                            continue
                        found.add((rel, lit))
        unexpected = found - set(expected)
        stale = set(expected) - found
        self.assertEqual(unexpected, set(), f"new PROVED literals outside allowlist: {sorted(unexpected)}")
        self.assertEqual(stale, set(), f"allowlist entries no longer present: {sorted(stale)}")

    # ---- Guard F-02 on five surfaces -------------------------------------
    def test_guard_no_property_api_and_cli(self):
        res = verify_program_smt(parse_l1(FUZZ_NOPROP))
        self.assertEqual(res[0].status, "NO_OUTPUT_PROPERTY")
        self.assertEqual(res[0].properties_checked, 0)
        self.assertFalse(res[0].status in ("FUZZ_BOUNDED_5K_OK", "PROVED"))
        pos = verify_program_smt(parse_l1(FUZZ_PROP))[0]
        self.assertEqual(pos.status, "FUZZ_BOUNDED_5K_OK")
        self.assertGreater(pos.properties_checked, 0)
        self.assertGreaterEqual(pos.samples_checked, 1000)

        src_path = os.path.join(self.tmp, "fuzz.ax")
        with open(src_path, "w", encoding="utf-8") as fh:
            fh.write(FUZZ_NOPROP)
        r = subprocess.run([sys.executable, "-m", "axiomc.cli", "check", src_path, "--json"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertNotEqual(r.returncode, 0)
        cj = json.loads(r.stdout)
        self.assertEqual(cj["status"], "PARTIAL_REJECTED")
        self.assertIn("NO_OUTPUT_PROPERTY", cj["delta"] or "")

    def test_guard_no_property_mcp_graph_registry(self):
        out = self._check(FUZZ_NOPROP)
        self.assertEqual(out["status"], "PARTIAL_REJECTED")
        self.assertEqual(out["capsules"][0]["status"], "NO_OUTPUT_PROPERTY")

        opened = self._call("axiom_graph_open", {"source": FUZZ_NOPROP})
        self.assertEqual(opened["status"], "OPEN_WITH_ERRORS")

        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(FUZZ_NOPROP)
        # positive control publishes
        meta, _ = reg.publish(FUZZ_PROP)
        self.assertEqual(meta.publish_status, "PUBLISHED_FUZZ_BOUNDED")

    # ---- Batch precedence (V2-01) -----------------------------------------
    def test_batch_smt_plus_fuzz_noprop_is_partial_rejected(self):
        mixed = SMT_OK + FUZZ_NOPROP.split("\n", 1)[1]
        out = self._check(mixed)
        self.assertEqual(out["status"], "PARTIAL_REJECTED")
        by_target = {c["target"]: c["status"] for c in out["capsules"]}
        self.assertEqual(by_target["#s"], "PROVED")
        self.assertEqual(by_target["#n"], "NO_OUTPUT_PROPERTY")
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "regmix"), policy=None)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(mixed)

    def test_batch_smt_plus_unknown_timeout_is_inconclusive(self):
        import axiomc.mcp_server as mcp_mod
        from types import SimpleNamespace

        def fake_verify(prog):
            res = []
            for n in prog.nodes:
                base = dict(node_name=n.name, node_hash="#h3_x", engine="Z3-QF_BV",
                            proof_tier="SMT_PROVED", obligations_checked=1, tests_passed=0,
                            properties_checked=1, properties_instrumented=1, samples_checked=0,
                            smtlib2_script="(assert true)")
                if n.name == "#n":
                    res.append(SimpleNamespace(status="UNKNOWN_TIMEOUT", delta_report="!AXIOM-DELTA timeout", **base))
                else:
                    res.append(SimpleNamespace(status="PROVED", delta_report=None, **base))
            return res
        orig = mcp_mod.verify_program_smt
        mcp_mod.verify_program_smt = fake_verify
        try:
            srv2 = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_to"), policy=None)
            mixed = SMT_OK + FUZZ_NOPROP.split("\n", 1)[1]
            out = self._check(mixed, srv=srv2)
        finally:
            mcp_mod.verify_program_smt = orig
        self.assertEqual(out["status"], "INCONCLUSIVE_PARTIAL")
        self.assertEqual({c["target"]: c["status"] for c in out["capsules"]}["#n"], "UNKNOWN_TIMEOUT")

    # ---- Aggregates (V2-01/V2-03) -----------------------------------------
    def test_homogeneous_and_mixed_aggregates(self):
        rt = self._check(RUNTIME_OK)
        self.assertEqual(rt["status"], "RUNTIME_GUARDED")
        self.assertEqual(rt["assurance_kind"], "runtime_check")
        self.assertEqual(rt["capsules"][0]["properties_checked"], 0)
        self.assertEqual(rt["capsules"][0]["properties_instrumented"], 1)

        fz = self._check(FUZZ_PROP)
        self.assertEqual(fz["status"], "VERIFIED_FUZZ_BOUNDED")
        self.assertEqual(fz["assurance_kind"], "bounded_sampling")
        self.assertGreater(fz["capsules"][0]["properties_checked"], 0)
        self.assertGreaterEqual(fz["capsules"][0]["samples_checked"], 1000)

        smt = self._check(SMT_OK)
        self.assertEqual(smt["status"], "PROVED")
        self.assertEqual(smt["assurance_kind"], "formal")

        mixed = SMT_OK + RUNTIME_OK.split("\n", 1)[1]
        mx = self._check(mixed)
        self.assertEqual(mx["status"], "VERIFIED_MIXED_TIERS")
        self.assertEqual(mx["assurance_kind"], "mixed")

    def test_runtime_run_observed_upgrades_to_verified(self):
        chk = self._check(RUNTIME_OK)
        self.assertEqual(chk["status"], "RUNTIME_GUARDED")
        run = self._call("axiom_run", {"source": RUNTIME_OK, "int_args": [5]})
        self.assertEqual(run["verification_status"], "VERIFIED_RUNTIME_CHECKED")
        self.assertGreater(run["properties_checked"], 0)
        self.assertEqual(run["assurance_kind"], "runtime_check")

    # ---- proofs[] validity (V2-02) ----------------------------------------
    def test_proofs_encode_obligation_and_reexecute(self):
        out = self._check(SMT_OK)
        self.assertEqual(out["status"], "PROVED")
        self.assertEqual(len(out["proofs"]), 1)
        entry = out["proofs"][0]
        smt2 = entry["smt2"]
        self.assertIn("(assert", smt2)
        self.assertEqual(entry["smt2_sha256"], hashlib.sha256(smt2.encode()).hexdigest())
        import z3
        parsed = z3.parse_smt2_string(smt2)
        solver = z3.Solver()
        solver.add(parsed)
        # Script = PRE + negated POST from the proof: must be UNSAT
        # (i.e. no counterexample), which is what an auditor re-executes.
        self.assertEqual(solver.check(), z3.unsat)

    def test_proofs_exclude_non_smt_tiers(self):
        out = self._check(RUNTIME_OK)
        self.assertEqual(out["proofs"], [])
        arts = out.get("verification_artifacts") or []
        for a in arts:
            self.assertFalse(a["proved"])
            self.assertEqual(a["kind"], "obligation_script_unproved")

    # ---- Build tools separation -------------------------------------------
    def test_build_wasm_declares_verification_separately(self):
        out = self._call("axiom_build_wasm", {"source": RUNTIME_FALSE})
        self.assertEqual(out["status"], "BUILT")
        self.assertEqual(out["verification_status"], "RUNTIME_GUARDED")
        self.assertEqual(out["assurance_kind"], "runtime_check")
        bad = self._call("axiom_build_wasm", {"source": _node(post="OUT >= 100", pre="x >= 0 AND x <= 10")})
        self.assertNotEqual(bad.get("status"), "BUILT")

    # ---- Graph commit explicit assurance -----------------------------------
    def test_graph_commit_runtime_false_explicit_assurance(self):
        root = os.path.join(self.tmp, "wsroot")
        os.makedirs(os.path.join(root, "sub"))
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_g"), workspace_root=root, policy=None)
        opened = self._call("axiom_graph_open", {"source": RUNTIME_FALSE}, srv=srv)
        self.assertEqual(opened["status"], "OPEN_RUNTIME_GUARDED")
        committed = self._call("axiom_graph_commit",
                               {"workspace_id": opened["workspace_id"], "out_ax_path": "sub/out.ax"}, srv=srv)
        self.assertEqual(committed["status"], "COMMITTED")
        self.assertIn("runtime_check", committed["assurances_present"])
        self.assertEqual(committed["aggregate_status"], "RUNTIME_GUARDED")
        self.assertTrue(os.path.exists(os.path.join(root, "sub", "out.ax")))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        desc = next(t["description"] for t in tools if t["name"] == "axiom_graph_commit")
        self.assertNotIn("100% proved", desc)

    # ---- Synth honest label -------------------------------------------------
    def test_synth_static_only_without_smt_proof(self):
        false_post = _node(post="OUT >= 100", pre="x >= 0 AND x <= 10")
        sr = synthesize_program_cegis(false_post, policy=operator_policy())
        self.assertEqual(sr.status, "SYNTHESIZED_STATIC_ONLY")
        self.assertNotIn("PROVED", sr.status.replace("STATIC_ONLY", ""))

    def test_synth_cegis_with_holes_still_proved(self):
        cegis_src = (
            "!AXIOM v0.1 @verified\n@node #cegis_t\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
            "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 100\n"
            "    POST: OUT >= 10 AND OUT <= 510\n    TEST: [0] => 10\n    TEST: [4] => 30\n  BODY:\n"
            "    %0 = MUL [x, ?c_scale]\n    %1 = ADD [%0, ?c_bias]\n    RET %1\n")
        sr = synthesize_program_cegis(cegis_src, policy=operator_policy())
        self.assertEqual(sr.status, "SYNTHESIZED_PROVED")
        self.assertEqual(sr.bindings, {"?c_scale": 5, "?c_bias": 10})

    # ---- Equivalence rename --------------------------------------------------
    def test_equiv_fuzz_renamed_and_smt_kept(self):
        def pair(tier):
            tier_line = f"  TIER: {tier}\n" if tier else ""
            return ("!AXIOM v0.1 @core\n"
                    "@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n    POST: OUT >= -1000 AND OUT <= 1000\n    TEST: [1] => 1\n  BODY:\n    %0 = VAL x\n    RET %0\n"
                    "@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n    POST: OUT >= -1000 AND OUT <= 1000\n  BODY:\n    %0 = VAL x\n    RET %0\n")
        er_f = verify_equivalence(parse_l1(pair("FUZZ_BOUNDED")), "#a", "#b")
        self.assertEqual(er_f.status, "EQUIV_FUZZ_BOUNDED")
        self.assertGreater(er_f.samples_checked, 0)
        er_s = verify_equivalence(parse_l1(pair(None)), "#a", "#b")
        self.assertEqual(er_s.status, "EQUIV_PROVED")
        out = self._call("axiom_equiv", {"source": pair("FUZZ_BOUNDED"), "node_a": "#a", "node_b": "#b"})
        self.assertEqual(out["status"], "EQUIV_FUZZ_BOUNDED")

    # ---- Registry publish_status + legacy compatibility ----------------------
    def test_registry_publish_status_and_legacy_field(self):
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        cases = [
            (SMT_OK, "PUBLISHED_SMT_PROVED", "formal"),
            (FUZZ_PROP, "PUBLISHED_FUZZ_BOUNDED", "bounded_sampling"),
            (RUNTIME_OK, "PUBLISHED_RUNTIME_GUARDED", "runtime_check"),
            (RUNTIME_FALSE, "PUBLISHED_RUNTIME_GUARDED", "runtime_check"),
        ]
        for src, want_status, want_kind in cases:
            meta, cmetas = reg.publish(src)
            self.assertEqual(meta.publish_status, want_status)
            self.assertEqual(meta.assurance_kind, want_kind)
            self.assertTrue(cmetas[0].assurance_kind)
        # MCP surface: legacy status + qualified publish_status together;
        # legacy PUBLISHED means only "published", never "verified".
        out = self._call("axiom_pkg_publish", {"source": RUNTIME_OK, "registry_dir": os.path.join(self.tmp, "regmcp")})
        self.assertEqual(out["status"], "PUBLISHED")
        self.assertEqual(out["publish_status"], "PUBLISHED_RUNTIME_GUARDED")

    # ---- LSP tier diagnostic ---------------------------------------------------
    def test_lsp_informs_weak_tier(self):
        lsp = AxiomLSPServer(policy=None)
        diags = lsp._compute_diagnostics(RUNTIME_OK)
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0]["severity"], 3)
        self.assertEqual(diags[0]["source"], "axiom-tier")
        self.assertIn("RUNTIME_CHECKED_ONLY", diags[0]["message"])
        self.assertIn("not an SMT proof", diags[0]["message"])
        fz = lsp._compute_diagnostics(FUZZ_NOPROP)
        self.assertTrue(any("FUZZ_NO_OUTPUT_PROPERTY" in (d["message"] or "") for d in fz))
        smt_diags = lsp._compute_diagnostics(SMT_OK)
        self.assertEqual(smt_diags, [])

    # ---- Swarm attempt records preserve real tier ------------------------------
    def test_swarm_attempt_record_preserves_weak_tier(self):
        from axiomc.net_swarm import AxiomDistributedSwarmClient, AxiomWorkerNodeServer, RemoteWorkerRoute
        from axiomc.swarm import CallableSwarmWorker

        def worker(hole, sl, delta, attempt):
            return "@fill #h BY W\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        arch = """!AXIOM v0.1 @core
?hole #h
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0
@node #app
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0
  BODY:
    %0 = HOLE #h [x]
    RET %0
"""
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": CallableSwarmWorker("W", worker)},
                                    root_key=b"f26-swarm-key")
        host, port = srv.start()
        try:
            client = AxiomDistributedSwarmClient(
                architect_did="did:arch", root_key=b"f26-swarm-key",
                routes={"#h": RemoteWorkerRoute(host, port, "did:worker-1")},
                cache=self.cache)
            rep = client.execute_distributed(arch, compile_native=False)
            self.assertTrue(rep.all_holes_resolved)
            rec = rep.resolutions["#h"].attempts[0]
            self.assertEqual(rec.status, "RUNTIME_CHECKED_ONLY")
            self.assertEqual(rec.stage, "ALL_GATES_PASSED")
        finally:
            srv.stop()

    # ---- CLI aggregate ----------------------------------------------------------
    def test_cli_check_aggregate_runtime_guarded(self):
        src_path = os.path.join(self.tmp, "rt.ax")
        with open(src_path, "w", encoding="utf-8") as fh:
            fh.write(RUNTIME_OK)
        r = subprocess.run([sys.executable, "-m", "axiomc.cli", "check", src_path, "--json"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cj = json.loads(r.stdout)
        self.assertEqual(cj["status"], "RUNTIME_GUARDED")
        self.assertEqual(cj["assurance_kind"], "runtime_check")


if __name__ == "__main__":
    unittest.main()
