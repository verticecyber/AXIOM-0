"""Phase 25 (AX-EVAL-REAL): honest eval harness.

P0-26 simulated mode emitted no empirical claim; live mode fail-closed
without endpoint and never falls back to hand-written repairs; P1-27 every
adapter receives primer+GBNF+seed. P0-29 primer auto-generated from compiler
tables (drift raises), SPEC frozen. Held-out protocol (AX-EVAL-PROTO-001):
executed baselines, total-loop BPE accounting, raw JSONL, claim gates.
P0-30 paper: no TBD / no GA claims, NOT EXECUTED table, formal references.

Injected transports/counters are labeled as such — they prove mechanics,
never evidence.
"""
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import (
    ASYNC_OPCODES, CORE_OPCODES, FINANCE_OPCODES, SYSTEMS_OPCODES,
    TENSOR_OPCODES, VALID_OPCODES, VALID_PROFILES,
)
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.resources import generate_primer_text, get_primer_text
from evals.baselines import run_python_source
from evals.bpe_counter import resolve_counter, total_loop_cost_bpe, try_resolve_counter
from evals.heldout_eval import (
    heldout_tasks,
    run_heldout_eval,
    validate_reference_baselines,
)
from evals.run_live_llm_evals import (
    EvalUnavailableError,
    _call_live_llm,
    _run_standard_task_live,
    build_25_v2_tasks,
    build_live_prompt,
    run_v2_eval_suite,
)


class TestPhase25EvalReal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p25_")
        self.cache = AxiomMerkleCache(cache_dir=os.path.join(self.tmp, "cache"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- P0-26: simulated honesty --------------------------------------
    def test_simulated_mode_emits_no_pass_at_claim(self):
        rep = run_v2_eval_suite(backend="simulated")
        self.assertNotIn("pass_at_1_pct", rep)
        self.assertNotIn("pass_at_2_pct", rep)
        self.assertNotIn("l2_vs_python_token_reduction_pct", rep)
        self.assertNotIn("l2_vs_rust_token_reduction_pct", rep)
        self.assertEqual(rep["mode"], "simulated_internal")
        self.assertFalse(rep["empirical_claim"])
        self.assertEqual(rep["fixture_capture_pct"], 100.0)
        self.assertEqual(rep["fixture_repair_pct"], 100.0)
        for row in rep["rows"]:
            self.assertNotIn("pass_at_1", row)
            self.assertNotIn("pass_at_2", row)
            self.assertIn("python_tokens_annotation", row)

    def test_live_without_endpoint_fail_closed_all_backends(self):
        for backend in ("llamacpp", "ollama", "openai"):
            with self.assertRaises(EvalUnavailableError):
                run_v2_eval_suite(backend=backend)
            with self.assertRaises(EvalUnavailableError):
                _call_live_llm(backend, "", "model", "prompt")

    def test_live_transport_error_never_falls_back_to_repair(self):
        task = build_25_v2_tasks()[0]

        def boom(prompt, seed):
            raise RuntimeError("connection refused")

        caught, solved_at, why = _run_standard_task_live(task, boom, 0, 2)
        self.assertTrue(caught)
        self.assertIsNone(solved_at)
        self.assertIn("transport_error", why)

    def test_live_injected_transport_mechanics_and_prompt_contents(self):
        # P1-27: every live prompt carries primer + scoped GBNF.
        task = build_25_v2_tasks()[0]
        prompt = build_live_prompt(task, "delta")
        self.assertIn("@multitheory", prompt)
        self.assertIn("SCOPED GBNF", prompt)
        self.assertIn("!AXIOM-PRIMER", prompt)

        repairs = {t.sloppy_ax: t.repaired_ax for t in build_25_v2_tasks()
                   if t.special_mode == "standard"}
        seen = []

        def fake_transport(p, seed):
            seen.append(p)
            for sloppy, repaired in repairs.items():
                if sloppy in p:
                    return repaired
            return ""

        rep = run_v2_eval_suite(backend="openai", transport=fake_transport,
                                counter=lambda s: len(s.split()))
        self.assertEqual(rep["mode"], "live_injected_transport")
        self.assertFalse(rep["empirical_claim"])
        self.assertNotIn("pass_at_1_pct", rep)
        self.assertNotIn("pass_at_2_pct", rep)
        self.assertGreater(rep["solved_within_k_runs"], 0)
        self.assertEqual(rep["counter_mode"], "injected")
        self.assertTrue(seen)
        self.assertTrue(all("!AXIOM-PRIMER" in p for p in seen))

    # ---- P0-26 R2: dead/garbage endpoints emit NO empirical claim -------
    def _fake_ollama_server(self, responder):
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                text = responder(body.get("prompt", ""))
                payload = json.dumps({"response": text}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return f"http://127.0.0.1:{server.server_address[1]}"

    def test_unreachable_endpoint_emits_no_empirical_claim(self):
        rep = run_v2_eval_suite(backend="ollama", endpoint="http://127.0.0.1:9", model="x")
        self.assertEqual(rep["mode"], "live_http")
        self.assertFalse(rep["empirical_claim"])
        self.assertNotIn("pass_at_1_pct", rep)
        self.assertNotIn("pass_at_2_pct", rep)
        self.assertEqual(rep["live_runs"], 0)
        self.assertEqual(rep["solved_within_k_runs"], 0)
        self.assertGreater(rep["transport_error_runs"], 0)
        self.assertIn("no_standard_live_transport_success", rep["blocked_reasons"])
        # Deterministic special mechanisms still run, reported separately.
        self.assertEqual(rep["internal_special_tasks"], 4)
        self.assertEqual(rep["internal_special_solved"], 4)
        for row in rep["rows"]:
            if row["special_internal"]:
                self.assertFalse(row["counts_toward_live_pass_at"])
            else:
                self.assertTrue(row["transport_error"])
                self.assertFalse(row["counts_toward_live_pass_at"])

    def test_garbage_only_endpoint_emits_no_pass_at(self):
        endpoint = self._fake_ollama_server(lambda prompt: "garbage not axiom")
        rep = run_v2_eval_suite(backend="ollama", endpoint=endpoint, model="fake")
        self.assertFalse(rep["empirical_claim"])
        self.assertNotIn("pass_at_1_pct", rep)
        self.assertNotIn("pass_at_2_pct", rep)
        self.assertEqual(rep["solved_within_k_runs"], 0)
        self.assertGreater(rep["live_runs"], 0)  # transport responded...
        self.assertIn("no_standard_task_solved_via_live_transport", rep["blocked_reasons"])
        self.assertEqual(rep["internal_special_tasks"], 4)

    def test_live_http_fake_server_claim_denominator_excludes_specials(self):
        repairs = {t.sloppy_ax: t.repaired_ax for t in build_25_v2_tasks()
                   if t.special_mode == "standard"}

        def responder(prompt):
            for sloppy, repaired in repairs.items():
                if sloppy in prompt:
                    return repaired
            return ""

        endpoint = self._fake_ollama_server(responder)
        rep = run_v2_eval_suite(backend="ollama", endpoint=endpoint, model="fake")
        self.assertTrue(rep["empirical_claim"])
        self.assertEqual(rep["pass_at_1_pct"], 100.0)
        self.assertEqual(rep["pass_at_2_pct"], 100.0)
        # Denominator = 21 standard tasks only; the 4 deterministic
        # specials are solved separately and never counted as LLM runs.
        self.assertEqual(rep["live_runs"], 21)
        self.assertEqual(rep["solved_within_k_runs"], 21)
        self.assertEqual(rep["internal_special_tasks"], 4)
        self.assertEqual(rep["internal_special_solved"], 4)

    # ---- P0-29: generated primer + frozen spec --------------------------
    def test_primer_generated_from_compiler_tables(self):
        primer = get_primer_text()
        self.assertEqual(primer, generate_primer_text())
        self.assertNotIn("No imports", primer)
        for prof in VALID_PROFILES:
            self.assertIn(prof, primer)
        self.assertIn(f"({len(VALID_PROFILES)} profiles)", primer)
        self.assertIn(f"OPCODES ({len(VALID_OPCODES)} total)", primer)
        for group in (CORE_OPCODES, SYSTEMS_OPCODES, TENSOR_OPCODES,
                      FINANCE_OPCODES, ASYNC_OPCODES):
            for op in group:
                self.assertIn(op, primer)
        self.assertIn("@import", primer)
        for rel in ("spec/AXIOM_PRIMER.txt", "axiomc/data/AXIOM_PRIMER.txt"):
            with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), primer, rel)

    def test_primer_drift_guard_raises(self):
        with mock.patch.object(__import__("axiomc.lexer_parser", fromlist=["x"]),
                               "VALID_OPCODES", set(VALID_OPCODES) | {"BOGUS_OP"}):
            with self.assertRaises(RuntimeError):
                generate_primer_text()

    def test_spec_v09_frozen_matches_draft(self):
        frozen_path = os.path.join(REPO_ROOT, "spec", "SPEC_v0.9.md")
        draft_path = os.path.join(REPO_ROOT, "spec", "SPEC_v0.9_Semantic_Draft.md")
        with open(frozen_path, encoding="utf-8") as fh:
            frozen = fh.read()
        with open(draft_path, encoding="utf-8") as fh:
            draft = fh.read()
        self.assertTrue(frozen.startswith("# AXIOM-0 v0.9 — FROZEN"))
        self.assertTrue(frozen.endswith(draft))

    # ---- Held-out protocol: executed baselines + honest accounting -----
    def test_reference_baselines_actually_executed(self):
        refs = validate_reference_baselines(cache=self.cache)
        self.assertEqual(len(refs), 4)
        for task_id, entry in refs.items():
            self.assertTrue(entry["axiom_reference"]["ok"], task_id)
            self.assertTrue(entry["python_reference_executed"]["ok"], task_id)
            # rust: True when rustc exists; None (unavailable) otherwise —
            # never a fabricated pass/fail.
            self.assertIn(entry["rust_reference_executed"]["ok"], (True, None), task_id)

    def test_python_baseline_executes_for_real(self):
        r = run_python_source("import sys\nvals=[int(x) for x in sys.stdin.read().split()]\nprint(vals[0]*2)\n", [21])
        self.assertEqual(r["status"], "ran")
        self.assertEqual(r["rc"], 0)
        self.assertEqual(r["stdout"].strip(), "42")

    def _heldout_fake_transport(self, captured):
        tasks = heldout_tasks()
        markers = {
            "3*x + 7": tasks[0], "a - b": tasks[1],
            "floor(x / 10)": tasks[2], "2*n": tasks[3],
        }

        def transport(prompt, seed, arm):
            captured.append((arm, prompt))
            if arm == "axiom":
                for t in tasks:
                    if t.sloppy_axiom in prompt:
                        return t.reference_axiom
                return ""
            for marker, t in markers.items():
                if marker in prompt:
                    return t.python_ref if arm == "python" else t.rust_ref
            return ""

        return transport

    def test_heldout_runner_injected_mechanics_jsonl_and_gates(self):
        captured = []
        log_path = os.path.join(self.tmp, "attempts.jsonl")
        rep = run_heldout_eval(
            self._heldout_fake_transport(captured),
            counter=lambda s: len(s.split()),
            seeds=(0, 1), allow_small_seeds=True,
            log_path=log_path, cache=self.cache,
        )
        self.assertFalse(rep["claim_eligible"])
        self.assertFalse(rep["empirical_claim"])
        self.assertIn("transport_injected_not_live", rep["blocked_reasons"])
        self.assertIn("bpe_counter_injected_not_real", rep["blocked_reasons"])
        for arm, entry in rep["arms"].items():
            self.assertNotIn("pass_at_1_pct", entry)
            self.assertNotIn("pass_at_k_pct", entry)
        self.assertEqual(rep["arms"]["python"]["solved_at_1"], 8)
        self.assertEqual(rep["arms"]["axiom"]["solved_at_1"], 8)
        # rust arm: unavailable without rustc counts as such, never solved.
        if rep["arms"]["rust"]["unavailable_runs"]:
            self.assertEqual(rep["arms"]["rust"]["solved_at_1"], 0)

        with open(log_path, encoding="utf-8") as fh:
            lines = [json.loads(x) for x in fh if x.strip()]
        self.assertTrue(lines)
        for line in lines:
            self.assertEqual(line["protocol"], "AX-EVAL-PROTO-001")
            self.assertIn("prompt_sha256", line)
            self.assertEqual(line["counter_mode"], "injected")
            if line["arm"] == "axiom":
                self.assertGreater(line["primer_bpe"], 0)
                self.assertGreater(line["gbnf_bpe"], 0)
            self.assertIsNotNone(line["prompt_bpe"])
        axiom_prompts = [p for a, p in captured if a == "axiom"]
        python_prompts = [p for a, p in captured if a == "python"]
        self.assertTrue(all("!AXIOM-PRIMER" in p for p in axiom_prompts))
        self.assertTrue(all("!AXIOM-PRIMER" not in p for p in python_prompts))

    def test_heldout_requires_five_seeds_for_any_run(self):
        with self.assertRaises(ValueError):
            run_heldout_eval(lambda p, s, a: "", seeds=(0, 1, 2),
                             allow_small_seeds=False, cache=self.cache)

    def test_heldout_axiom_retry_uses_second_attempt(self):
        task = heldout_tasks()[0]
        calls = {"n": 0}

        def transport(prompt, seed, arm):
            calls["n"] += 1
            return task.sloppy_axiom if calls["n"] == 1 else task.reference_axiom

        rep = run_heldout_eval(
            transport, counter=lambda s: len(s.split()), seeds=(0,),
            arms=("axiom",), tasks=[task], allow_small_seeds=True,
            cache=self.cache,
        )
        run = rep["runs"][0]
        self.assertEqual(run["solved_at_attempt"], 2)
        self.assertEqual(rep["arms"]["axiom"]["solved_at_1"], 0)
        self.assertEqual(rep["arms"]["axiom"]["solved_within_k"], 1)

    def test_bpe_counter_modes_are_explicit(self):
        fn, mode = try_resolve_counter(lambda s: len(s.split()))
        self.assertEqual(mode, "injected")
        self.assertEqual(total_loop_cost_bpe(fn, ["a b", "c"]), 3)
        fn2, mode2 = try_resolve_counter(None)
        self.assertIn(mode2, ("unavailable", "tiktoken:cl100k_base"))
        if mode2 == "unavailable":
            self.assertIsNone(fn2)
            with self.assertRaises(Exception):
                resolve_counter(None)

    # ---- P0-30: paper honesty + protocol doc ----------------------------
    def test_paper_has_no_tbd_or_ga_claims(self):
        path = os.path.join(
            REPO_ROOT, "docs", "project", "00_Governanca_e_Auditoria",
            "AX-PAPER-001_AXIOM-0__An_AI-Native_Programming_Language_and_Verifiable_Inter-Agent_Protocol_(arXiv_Draft).md")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertNotIn("TBD", text)
        self.assertNotIn("v2.0.0 GA", text)
        self.assertNotIn("116/116", text)
        self.assertIn("NOT EXECUTED", text)
        self.assertIn("AX-EVAL-PROTO-001", text)
        self.assertIn("@inproceedings{leino2010dafny", text)
        self.assertIn("birgisson2014macaroons", text)
        self.assertIn("Real Ergonomics Cost (P1-23)", text)

    def test_protocol_doc_pre_registered(self):
        path = os.path.join(
            REPO_ROOT, "docs", "project", "03_Prototipos_e_Benchmarks",
            "AX-EVAL-PROTO-001_Protocolo_PreRegistrado_de_Avaliacao_Real_(AX-EVAL-REAL).md")
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for needle in ("AX-EVAL-PROTO-001", "N ≥ 5 seeds", "JSONL", "H01",
                       "claim_eligible", "tiktoken"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
