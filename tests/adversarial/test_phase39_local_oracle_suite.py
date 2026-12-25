"""Phase 39 (AX-LOCAL-ORACLE): versioned local oracle interface,
disposable worker containment, obligation receipts with corpus
replay, and the F39-REPARO scope/revision gate."""
import hashlib
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIX = ROOT / "tests" / "fixtures" / "f38_f39" / "f39"
REPARO = FIX / "reparo"
SCHEMA = "axiom.local-oracle.v1"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestPhase39LocalOracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from axiomc.local_oracle import run_check
        cls.run_check = staticmethod(run_check)
        cls.reserve_src = (ROOT / "examples/fubu_phase38/reserve_budget.ax").read_text(encoding="utf-8")

    def _check(self, source, **kw):
        return self.run_check({"schema": SCHEMA, "operation": "check", "source": source}, **kw)

    # ---- G39-INTERFACE -------------------------------------------------
    def test_descriptor_cli_and_mcp_agree(self):
        from axiomc.local_oracle import describe
        desc_local = describe()
        cli = subprocess.run([sys.executable, "-m", "axiomc.cli", "oracle", "describe", "--json"],
                             cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertEqual(json.loads(cli.stdout), desc_local)
        from axiomc.mcp_server import AxiomMCPServer
        server = AxiomMCPServer()
        resp = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "resources/read",
                                       "params": {"uri": "axiom://oracle/v1/descriptor"}})
        via_mcp = json.loads(resp["result"]["contents"][0]["text"])
        self.assertEqual(via_mcp, desc_local)
        from axiomc.resources import get_gbnf_grammar_text
        digest = hashlib.sha256(get_gbnf_grammar_text().encode("utf-8")).hexdigest()
        self.assertEqual(desc_local["grammar"]["sha256"], digest)
        self.assertEqual(desc_local["solver"]["rlimit"], 1000000)
        self.assertEqual(desc_local["limits"]["source_bytes"], 64 * 1024)

    def test_check_cli_mcp_parity_same_subject(self):
        from axiomc.mcp_server import AxiomMCPServer
        via_parent = self._check(self.reserve_src)
        self.assertEqual(via_parent["status"], "VERIFIED")
        server = AxiomMCPServer()
        resp = server.handle_request({
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "axiom_oracle_check_v1",
                       "arguments": {"schema": SCHEMA, "operation": "check",
                                     "source": self.reserve_src}}})
        via_mcp = resp["result"]["structuredContent"]
        self.assertEqual(via_mcp["status"], via_parent["status"])
        self.assertEqual(via_mcp["subject_sha256"], via_parent["subject_sha256"])
        self.assertEqual(via_mcp["receipt"]["obligations"], via_parent["receipt"]["obligations"])
        self.assertTrue(via_parent["receipt"]["pre_satisfiable"])
        self.assertEqual(via_parent["receipt"]["obligations"][0]["kind"], "pre_sat")

    def test_closed_schema_rejects_extras_and_wrong_version(self):
        bad_extra = self._check(self.reserve_src)  # baseline ok
        self.assertEqual(bad_extra["status"], "VERIFIED")
        extra = self.run_check({"schema": SCHEMA, "operation": "check",
                                "source": self.reserve_src, "surprise": 1})
        self.assertEqual(extra["status"], "INVALID_REQUEST")
        wrong = self.run_check({"schema": "axiom.local-oracle.v99", "operation": "check",
                                "source": self.reserve_src})
        self.assertEqual(wrong["status"], "INVALID_REQUEST")
        # CLI rc mapping: invalid format -> 2
        from axiomc.local_oracle import cli_rc
        self.assertEqual(cli_rc(extra), 2)
        proc = subprocess.run(
            [sys.executable, "-m", "axiomc.cli", "oracle", "check",
             str(ROOT / "examples/fubu_phase38/reserve_budget.ax"), "--json"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "VERIFIED")

    def test_scoped_grammar_for_corpus_target(self):
        from axiomc.gbnf_gen import generate_scoped_gbnf
        from axiomc.lexer_parser import parse_l1
        prog = parse_l1(self.reserve_src)
        gbnf = generate_scoped_gbnf(prog, target_name="#reserve_budget")
        self.assertIn("reserve_budget", gbnf)

    # ---- G39-CONTAINMENT ----------------------------------------------
    def test_oversized_source_rejected_before_spawn(self):
        big = self.reserve_src + "\n" + ("// padded\n" * 9000)
        self.assertGreater(len(big.encode("utf-8")), 64 * 1024)
        t0 = time.perf_counter()
        res = self._check(big, _worker_module="nonexistent_worker_module_xyz")
        self.assertLess(time.perf_counter() - t0, 5)
        self.assertEqual(res["status"], "LIMIT_EXCEEDED")

    def test_worker_timeout_talkative_crash_truncated_are_contained(self):
        fix_dir = str(FIX)
        t0 = time.perf_counter()
        slow = self._check(self.reserve_src, _worker_module="fake_slow_worker",
                           _extra_pythonpath=fix_dir, _wall_timeout_s=1)
        self.assertLess(time.perf_counter() - t0, 8)
        self.assertEqual(slow["status"], "LIMIT_EXCEEDED")
        self.assertEqual(slow["diagnostic"]["code"], "WORKER_TIMEOUT")

        talk = self._check(self.reserve_src, _worker_module="fake_talkative_worker",
                           _extra_pythonpath=fix_dir)
        self.assertEqual(talk["status"], "LIMIT_EXCEEDED")

        crash = self._check(self.reserve_src, _worker_module="fake_crash_worker",
                            _extra_pythonpath=fix_dir)
        self.assertEqual(crash["status"], "INFRA_ERROR")

        trunc = self._check(self.reserve_src, _worker_module="fake_truncated_worker",
                            _extra_pythonpath=fix_dir)
        self.assertEqual(trunc["status"], "INFRA_ERROR")

    def test_forged_worker_results_rejected_by_parent(self):
        # Peer R2 mandatory correction counterproof: a forged worker
        # returning VERIFIED/PROVED must never be accepted.
        false_src = (ROOT / "examples/casos_de_uso/08_soma_transbordante_rejeitada.ax").read_text(encoding="utf-8")
        for module in ("fake_forged_worker", "fake_forged_worker_linked"):
            res = self._check(false_src, _worker_module=module,
                              _extra_pythonpath=str(FIX))
            self.assertEqual(res["status"], "INFRA_ERROR", module)
            self.assertIsNone(res["verification_status"], module)
            self.assertEqual(res["diagnostic"]["code"], "WORKER_BAD_RESULT", module)
        # The genuine worker still verifies the same source family.
        ok = self._check(self.reserve_src)
        self.assertEqual(ok["status"], "VERIFIED")

    def test_profile_gate_unsupported_but_legacy_verifies(self):
        decimal_src = (ROOT / "examples/casos_de_uso/19_decimal_fatura.ax").read_text(encoding="utf-8")
        res = self._check(decimal_src)
        self.assertEqual(res["status"], "UNSUPPORTED")
        self.assertIsNone(res["verification_status"])
        legacy = subprocess.run(
            [sys.executable, "-m", "axiomc.cli", "check",
             str(ROOT / "examples/casos_de_uso/19_decimal_fatura.ax"), "--json"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=300)
        self.assertEqual(legacy.returncode, 0, legacy.stderr[:400])
        self.assertEqual(json.loads(legacy.stdout)["status"], "PROVED")

    # ---- G39-RECEIPT ----------------------------------------------------
    def test_corpus_replay_positive_and_tamper_controls(self):
        replay_mod = _load("f39_replay", ROOT / "scripts/f39_replay.py")
        good = replay_mod.replay(FIX)
        self.assertTrue(good["ok"], [c for c in good["cases"] if not c["ok"]])
        self.assertEqual(len(good["cases"]), 6)

        def tampered(mutate):
            with tempfile.TemporaryDirectory() as td:
                dest = pathlib.Path(td) / "corpus"
                shutil.copytree(FIX, dest)
                mutate(dest)
                return replay_mod.replay(dest)

        def break_smt2(dest):
            m = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
            m["cases"][0]["expected"]["obligations"][0]["smt2_sha256"] = "0" * 64
            (dest / "manifest.json").write_text(json.dumps(m), encoding="utf-8")

        def truncate_obligation(dest):
            m = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
            m["cases"][0]["expected"]["obligations"] = \
                m["cases"][0]["expected"]["obligations"][:-1]
            (dest / "manifest.json").write_text(json.dumps(m), encoding="utf-8")

        def swap_subject(dest):
            m = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
            m["cases"][0]["expected"]["subject_sha256"] = \
                m["cases"][1]["expected"]["subject_sha256"]
            (dest / "manifest.json").write_text(json.dumps(m), encoding="utf-8")

        for mutate in (break_smt2, truncate_obligation, swap_subject):
            bad = tampered(mutate)
            self.assertFalse(bad["ok"], mutate.__name__)

    def test_replay_requires_all_canonical_case_ids_once(self):
        manifest = json.loads((FIX / "manifest.json").read_text(encoding="utf-8"))
        cases = manifest["cases"]
        with tempfile.TemporaryDirectory() as td:
            path = pathlib.Path(td) / "manifest.json"
            for subset in ([], cases[:-1], cases[:-1] + [cases[0]]):
                with self.subTest(count=len(subset)):
                    path.write_text(json.dumps({**manifest, "cases": subset}), encoding="utf-8")
                    cli = subprocess.run(
                        [sys.executable, "-B", str(ROOT / "scripts/f39_replay.py"),
                         "--corpus", td, "--json"], capture_output=True, text=True,
                        check=False, timeout=30)
                    self.assertEqual(cli.returncode, 1, cli.stderr)
                    report = json.loads(cli.stdout)
                    self.assertFalse(report["ok"])
                    self.assertEqual(report["cases"], [])
                    self.assertIn("six required F39 cases", report["error"])

    def test_unknown_never_becomes_proved(self):
        res = self._check(self.reserve_src,
                          config={"rlimit": 200000, "timeout_ms": 3000, "random_seed": 0})
        self.assertEqual(res["status"], "INCONCLUSIVE")
        self.assertNotEqual(res["verification_status"], "PROVED")

    def test_receipt_binds_subject_and_no_timestamps_in_obligations(self):
        res = self._check(self.reserve_src)
        receipt = res["receipt"]
        self.assertEqual(receipt["source_sha256"],
                         hashlib.sha256(self.reserve_src.encode("utf-8")).hexdigest())
        self.assertEqual(res["subject_sha256"], receipt["source_sha256"])
        self.assertEqual(receipt["config"]["rlimit"], 1000000)
        self.assertEqual(receipt["z3"]["lock_package"], "z3-solver==4.13.4.0")
        self.assertTrue(receipt["z3"]["artifact_sha256"])
        blob = json.dumps(receipt["obligations"])
        self.assertNotIn("timestamp", blob)
        self.assertNotIn("/tmp/", blob)

    # ---- G39-REPARO -----------------------------------------------------
    def _preview(self, proposal_name, task_name="task.json", proposal_obj=None, task_obj=None):
        from axiomc.local_oracle import run_preview
        source = (REPARO / "original.ax").read_text(encoding="utf-8")
        proposal = proposal_obj or json.loads((REPARO / proposal_name).read_text(encoding="utf-8"))
        task = task_obj or json.loads((REPARO / task_name).read_text(encoding="utf-8"))
        return run_preview({"schema": SCHEMA, "operation": "preview", "source": source,
                            "task": task, "proposal": proposal})

    def test_reparo_patch_b_is_proved_in_isolation(self):
        b_src = json.loads((REPARO / "patch_b.json").read_text(encoding="utf-8"))["source"]
        target = pathlib.Path(tempfile.mkdtemp()) / "patch_b.ax"
        target.write_text(b_src, encoding="utf-8")
        proc = subprocess.run([sys.executable, "-m", "axiomc.cli", "check", str(target), "--json"],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_reparo_scenarios_abcd_and_originals_intact(self):
        before = hashlib.sha256((REPARO / "original.ax").read_bytes()).hexdigest()

        a = self._preview("patch_a.json")
        self.assertEqual(a["status"], "PREVIEW_ACCEPTED")
        self.assertEqual(a["preview"]["changed_fields"], ["target.BODY"])
        cases = a["preview"]["case_results"]
        self.assertEqual(len(cases), 5)
        self.assertTrue(all(c["ok"] for c in cases))
        self.assertEqual([(c["input"], c["value"]) for c in cases
                          if c["origin"] == "regression_cases"], [([7], 12)])
        self.assertEqual(a["verification_status"], "PROVED")

        b = self._preview("patch_b.json")
        self.assertEqual(b["status"], "SCOPE_VIOLATION")
        self.assertIn("target.PRE", b["preview"]["changed_fields"])
        self.assertEqual(b["preview"]["excluded_inputs"][0]["input"], [7])
        self.assertEqual(b["preview"]["excluded_inputs"][0]["source"], "task.regression_cases")

        task_c = json.loads((REPARO / "task.json").read_text(encoding="utf-8"))
        task_c["base_sha256"] = "0" * 64
        c_res = self._preview("patch_a.json", task_obj=task_c)
        self.assertEqual(c_res["status"], "REVISION_MISMATCH")

        d = self._preview("patch_d.json", task_name="task_contract_change.json")
        self.assertEqual(d["status"], "UPGRADE_REQUIRED")
        self.assertIn("target.POST", d["preview"]["changed_fields"])

        after = hashlib.sha256((REPARO / "original.ax").read_bytes()).hexdigest()
        self.assertEqual(before, after)

    def test_reparo_test_and_caps_controls_refused(self):
        pa = json.loads((REPARO / "patch_a.json").read_text(encoding="utf-8"))
        test_touched = {"target": "#add5",
                        "source": pa["source"].replace("TEST: [0] => 5", "TEST: [0] => 6")}
        res = self._preview(None, proposal_obj=test_touched)
        self.assertEqual(res["status"], "SCOPE_VIOLATION")
        self.assertIn("target.TEST", res["preview"]["changed_fields"])

        caps_touched = {"target": "#add5",
                        "source": pa["source"].replace("CAPS: []", "CAPS: [#audit]")}
        res2 = self._preview(None, proposal_obj=caps_touched)
        self.assertIn(res2["status"], ("SCOPE_VIOLATION", "UNSUPPORTED"))

    def test_repair_acceptance_needs_matching_target_and_both_case_sets(self):
        from axiomc.mcp_server import AxiomMCPServer
        source_path = REPARO / "original.ax"
        source = source_path.read_text(encoding="utf-8")
        task = json.loads((REPARO / "task.json").read_text(encoding="utf-8"))
        proposal = json.loads((REPARO / "patch_a.json").read_text(encoding="utf-8"))
        server = AxiomMCPServer()

        def preview(task_obj, proposal_obj, tmp):
            task_path = tmp / "task.json"
            proposal_path = tmp / "proposal.json"
            task_path.write_text(json.dumps(task_obj), encoding="utf-8")
            proposal_path.write_text(json.dumps(proposal_obj), encoding="utf-8")
            cli = subprocess.run(
                [sys.executable, "-m", "axiomc.cli", "oracle", "preview", str(source_path),
                 "--task", str(task_path), "--proposal", str(proposal_path), "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False, timeout=120)
            mcp = server.handle_request({
                "jsonrpc": "2.0", "id": 39, "method": "tools/call",
                "params": {"name": "axiom_oracle_preview_v1",
                           "arguments": {"schema": SCHEMA, "operation": "preview", "source": source,
                                         "task": task_obj, "proposal": proposal_obj}}})
            return cli.returncode, json.loads(cli.stdout), mcp["result"]["structuredContent"]

        missing = {k: v for k, v in task.items() if k not in ("valid_cases", "regression_cases")}
        cases = [
            ("target", task, {**proposal, "target": "#wrong_target"}, "proposal_target_mismatch"),
            ("missing", missing, proposal, "repair_cases_required"),
            ("reference", {**task, "valid_cases": []}, proposal, "repair_cases_required"),
            ("regression", {**task, "regression_cases": []}, proposal, "repair_cases_required"),
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            for name, task_obj, proposal_obj, diagnostic in cases:
                with self.subTest(name=name):
                    rc, cli, mcp = preview(task_obj, proposal_obj, tmp)
                    self.assertEqual(rc, 2)
                    self.assertEqual(cli, mcp)
                    self.assertEqual(cli["status"], "INVALID_REQUEST")
                    self.assertEqual(cli["diagnostic"]["code"], "INVALID_REQUEST:" + diagnostic)
                    self.assertIsNone(cli["receipt"])
            for note in ("reference provenance", 39):
                with self.subTest(note=note):
                    annotated = {**task, "valid_cases": [
                        {**task["valid_cases"][0], "note": note}, *task["valid_cases"][1:]]}
                    rc, cli, mcp = preview(annotated, proposal, tmp)
                    self.assertEqual(cli, mcp)
                    if isinstance(note, str):
                        self.assertEqual(rc, 0)
                        self.assertEqual(cli["status"], "PREVIEW_ACCEPTED")
                        self.assertEqual(len(cli["preview"]["case_results"]), 5)
                    else:
                        self.assertEqual(rc, 2)
                        self.assertEqual(cli["diagnostic"]["code"], "INVALID_REQUEST:case_note_not_text")

    def test_reparo_via_mcp_preview_tool(self):
        from axiomc.mcp_server import AxiomMCPServer
        source = (REPARO / "original.ax").read_text(encoding="utf-8")
        proposal = json.loads((REPARO / "patch_b.json").read_text(encoding="utf-8"))
        task = json.loads((REPARO / "task.json").read_text(encoding="utf-8"))
        server = AxiomMCPServer()
        resp = server.handle_request({
            "jsonrpc": "2.0", "id": 9, "method": "tools/call",
            "params": {"name": "axiom_oracle_preview_v1",
                       "arguments": {"schema": SCHEMA, "operation": "preview",
                                     "source": source, "task": task, "proposal": proposal}}})
        payload = resp["result"]["structuredContent"]
        self.assertEqual(payload["status"], "SCOPE_VIOLATION")

    # ---- G39-FUBU (fixture-labelled local exercise) ---------------------
    def test_fixture_exercise_is_labelled_not_cold(self):
        # The local fixture exercise reuses the F38 cold-probe validator
        # shape but must never be presented as a real cold session.
        receipt = {
            "kind": "fixture",
            "head": "f" * 40,
            "published_head_or_preview": "fixture exercise (not a cold session)",
            "timestamp": "2026-12-23T00:00:00Z",
            "environment": "unittest fixture",
            "model": "fixture", "model_version": "fixture",
            "adapter": "unittest-local",
            "token_source": "unavailable: fixture has no model call",
            "ttfp_tokens": {"input": "unavailable", "output": "unavailable"},
            "ttfp_s": 0,
            "urls": [{"url": "http://127.0.0.1:8765/llms.txt", "status": 200, "lang": "pt"}],
            "http_404_count": 0,
            "discovery_failures": [], "limits": [],
            "target": "#add5", "proof_tier": "SMT_PROVED",
            "check_rc": 0, "check_status": "PROVED", "run_rc": 0,
            "input": 7, "output": 30, "false_post_rc": 1,
            "delta": "POST violated", "witness": "{'x': 7}",
            "capsule_sha256": "a" * 64, "repaired_sha256": "b" * 64,
            "pre_sha256": "c" * 64, "repaired_pre_sha256": "c" * 64,
            "repair_check_rc": 0, "repair_check_status": "PROVED",
            "repair_turns": 1, "tool_calls": 0,
            "final_reason": "fixture only",
        }
        probe = _load("f38_probe", ROOT / "scripts/f38_cold_probe.py")
        probe.validate(receipt)  # schema-valid fixture, explicitly not cold evidence
        self.assertEqual(receipt["kind"], "fixture")


if __name__ == "__main__":
    unittest.main()
