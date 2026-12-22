"""Phase 30 (AX-CONTEXT-JOURNAL): deterministic context briefing, signed
provenance journal, and the unified !AXIOM v1.0 header with lossless
v0.1 -> v1.0 migration.

Locks PLAN §12 Fase 30 acceptance: zero silent truncation under any
--budget-tokens (P0 alone over budget fails closed with
ERR_CONTEXT_BUDGET_TOO_SMALL; every pruned P1-P3 item is listed in
TRUNCATED:), #h3_ invariance to .axjournal.json entries (journal is an
out-of-band signed sidecar, never in the Merkle payload), and lossless
automatic migration over the whole examples corpus (program hashes,
AX0x03 bytes and verifier statuses identical before/after).
"""
import base64
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.context_pack import ContextBudgetTooSmallError, build_context_pack, count_tokens
from axiomc.lexer_parser import parse_l1
from axiomc.migrate import migrate_source
from axiomc.ir import compute_program_hashes_v3, encode_l0_v3_binary
from axiomc.smt_verifier import verify_program_smt

HYBRID = "examples/multitheory_synth/hybrid_pipeline.ax"
JOURNAL_ENTRIES = [
    {"rejected_attempt_sha256": "abc123", "delta_stage": "SMT_SPEC_CHECK",
     "z3_witness": {"raw_hdr": 1}, "fault_slice": ["%decoded_amount"]},
    {"rejected_attempt_sha256": "def456", "delta_stage": "TYPE_CHECK",
     "z3_witness": {}, "fault_slice": []},
]


class TestPhase30ContextPack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p30_")
        with open(os.path.join(REPO_ROOT, HYBRID), encoding="utf-8") as fh:
            self.prog = parse_l1(fh.read())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_pack_header_and_layers(self):
        pack = build_context_pack(self.prog, "#commit_hybrid_packet", 4000,
                                  journal_entries=JOURNAL_ENTRIES)
        self.assertTrue(pack.startswith("!AXIOM-CONTEXT v0.1\n"))
        self.assertIn("BUDGET_TOKENS: ", pack)
        self.assertIn("TARGET_HASH: #h3_", pack)
        self.assertIn("POLICY_DIGEST: ", pack)
        self.assertIn("DECLARATION_CHECKSUMS: [", pack)
        self.assertIn("P0:", pack)
        self.assertIn("@node #commit_hybrid_packet", pack)
        # P1 callees by signature only: no BODY instructions leak.
        self.assertIn("#decode_packet_amount", pack)
        self.assertNotIn("BAND", pack)
        self.assertNotIn("PERSIST_DELTA [0,", pack)
        # P3 journal entries present at generous budget.
        self.assertIn("journal_entry_1", pack)
        self.assertIn("abc123", pack)
        used = count_tokens(pack)
        self.assertLessEqual(used, 4000)

    def test_pack_deterministic(self):
        a = build_context_pack(self.prog, "#commit_hybrid_packet", 4000,
                               journal_entries=JOURNAL_ENTRIES)
        b = build_context_pack(self.prog, "#commit_hybrid_packet", 4000,
                               journal_entries=JOURNAL_ENTRIES)
        self.assertEqual(a, b)

    def test_pack_truncation_is_explicit_never_silent(self):
        full = build_context_pack(self.prog, "#commit_hybrid_packet", 100000,
                                  journal_entries=JOURNAL_ENTRIES)
        budget = count_tokens(full) - 40
        pack = build_context_pack(self.prog, "#commit_hybrid_packet", budget,
                                  journal_entries=JOURNAL_ENTRIES)
        self.assertLessEqual(count_tokens(pack), budget)
        self.assertIn("TRUNCATED:", pack)
        # Everything dropped is named in the ledger.
        truncated = pack.split("TRUNCATED:", 1)[1]
        self.assertIn("P3:journal_entry_", truncated)

    def test_pack_p0_over_budget_fails_closed(self):
        with self.assertRaises(ContextBudgetTooSmallError) as cm:
            build_context_pack(self.prog, "#commit_hybrid_packet", 10,
                               journal_entries=JOURNAL_ENTRIES)
        self.assertEqual(cm.exception.code, "ERR_CONTEXT_BUDGET_TOO_SMALL")

    def test_cli_context_and_migrate(self):
        path = os.path.join(REPO_ROOT, HYBRID)
        r = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "context", path,
                            "--target", "#commit_hybrid_packet", "--budget-tokens", "4000"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("!AXIOM-CONTEXT v0.1", r.stdout)
        m = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "migrate", path,
                            "--to", "v1.0"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(m.returncode, 0, m.stdout + m.stderr)
        self.assertTrue(m.stdout.startswith("!AXIOM v1.0"), m.stdout[:200])

    def test_mcp_context_pack_tool(self):
        from axiomc.mcp_server import AxiomMCPServer
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp"), policy=None)
        with open(os.path.join(REPO_ROOT, HYBRID), encoding="utf-8") as fh:
            src = fh.read()
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "axiom_context_pack",
                          "arguments": {"source": src, "target": "#commit_hybrid_packet",
                                        "budget_tokens": 4000, "journal": JOURNAL_ENTRIES}}}
        out = srv.handle_request(req)["result"]["structuredContent"]
        self.assertEqual(out["status"], "OK")
        self.assertIn("!AXIOM-CONTEXT v0.1", out["context"])
        self.assertLessEqual(out["tokens_used"], 4000)


class TestPhase30Journal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p30j_")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        self.key = Ed25519PrivateKey.generate()
        self.pub_b64 = base64.b64encode(self.key.public_key().public_bytes_raw()).decode()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _journal(self, **kw):
        from axiomc.journal import build_journal
        return build_journal("#h3_" + "0" * 32,
                             {"agent_did": "did:ax:alice", "model_id": "m1",
                              "temperature": 0.2, "seed": 7},
                             "ctxsha", [{"rejected_attempt_sha256": "abc"}],
                             [{"pinned": "t1"}], **kw)

    def test_sign_verify_and_tamper(self):
        from axiomc.journal import verify_journal
        j = self._journal(private_key=self.key, signer_did="did:ax:alice")
        self.assertTrue(verify_journal(j, trusted={"did:ax:alice": self.pub_b64}))
        tampered = dict(j)
        tampered["rejected_attempts"] = []
        self.assertFalse(verify_journal(tampered, trusted={"did:ax:alice": self.pub_b64}))
        self.assertFalse(verify_journal(j, trusted={"did:ax:bob": self.pub_b64}))
        unsigned = self._journal(signer_did="did:ax:alice")
        self.assertFalse(verify_journal(unsigned, trusted={"did:ax:alice": self.pub_b64}))

    def test_revoked_signer_rejected_by_trust_store(self):
        from axiomc.journal import verify_journal
        from axiomc.trust_store import TrustRoot, TrustStore
        j = self._journal(private_key=self.key, signer_did="did:ax:alice")
        store = TrustStore(roots={"did:ax:alice": TrustRoot("did:ax:alice", self.pub_b64)},
                           revoked_dids={"did:ax:alice"})
        self.assertFalse(verify_journal(j, trust_store=store))
        store2 = TrustStore(roots={"did:ax:alice": TrustRoot("did:ax:alice", self.pub_b64)})
        self.assertTrue(verify_journal(j, trust_store=store2))

    def test_registry_journal_sidecar_and_merkle_orthogonality(self):
        from axiomc.registry import AxiomMerkleRegistry
        from axiomc.journal import load_journal_file
        src = ("!AXIOM v0.1 @core\n@node #s\n  IN: [x: Int64]\n  OUT: Int64\n"
               "  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n"
               "    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 1\n"
               "  BODY:\n    %result = ADD [x, 1]\n    RET %result\n")
        j = self._journal(private_key=self.key, signer_did="did:ax:alice")
        reg_a = AxiomMerkleRegistry(os.path.join(self.tmp, "a"), policy=None)
        meta_a, caps_a = reg_a.publish(src)
        reg_b = AxiomMerkleRegistry(os.path.join(self.tmp, "b"), policy=None)
        meta_b, caps_b = reg_b.publish(src, journal=j)
        # Orthogonality: identical package identity with/without journal.
        self.assertEqual(meta_a.package_id, meta_b.package_id)
        self.assertEqual([c.merkle_hash for c in caps_a], [c.merkle_hash for c in caps_b])
        sidecar = os.path.join(reg_b.pkg_dir, f"{meta_b.package_id[1:]}.axjournal.json")
        self.assertTrue(os.path.isfile(sidecar))
        self.assertEqual(load_journal_file(sidecar)["capsule_merkle_id"], j["capsule_merkle_id"])


class TestPhase30UnifyHeader(unittest.TestCase):
    def test_v1_header_parse_and_theory_roundtrip(self):
        src = ("!AXIOM v1.0\n@node #scaled\n  IN: [x: Int64]\n  OUT: Int64\n"
               "  CAPS: []\n  BUDGET: [Latency<=2ms]\n  THEORY: [Int64]\n  SPEC:\n"
               "    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 1\n  BODY:\n"
               "    %result = ADD [x, 1]\n    RET %result\n")
        prog = parse_l1(src)
        self.assertEqual(prog.version, "v1.0")
        self.assertEqual(prog.nodes[0].theory, ["Int64"])
        from axiomc.ir import emit_l1
        out = emit_l1(prog)
        self.assertTrue(out.startswith("!AXIOM v1.0\n"))
        self.assertEqual(compute_program_hashes_v3(parse_l1(out)),
                         compute_program_hashes_v3(prog))

    def test_corpus_migration_lossless(self):
        files = sorted(glob.glob(os.path.join(REPO_ROOT, "examples", "**", "*.ax"),
                                 recursive=True))
        self.assertGreaterEqual(len(files), 11)
        for path in files:
            with self.subTest(corpus=os.path.relpath(path, REPO_ROOT)):
                with open(path, encoding="utf-8") as fh:
                    src = fh.read()
                p0 = parse_l1(src)
                mig = migrate_source(src)
                self.assertTrue(mig.startswith("!AXIOM v1.0"), mig[:80])
                p1 = parse_l1(mig)
                self.assertEqual(p1.version, "v1.0")
                self.assertEqual(compute_program_hashes_v3(p1),
                                 compute_program_hashes_v3(p0))
                self.assertEqual(encode_l0_v3_binary(p1), encode_l0_v3_binary(p0))
                self.assertEqual([r.status for r in verify_program_smt(p1)],
                                 [r.status for r in verify_program_smt(p0)])


    def test_phase30_status_claims_describe_delivered_state(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f30", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 30 · AX-CONTEXT-JOURNAL |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [x] **Phase 30 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 30 closure (independent peer re-audit)", 1)[1]
        _plan = read("docs/project/01_Planejamento_e_Roadmap/"
                     "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md")
        _plan_section = _plan.split("## Fase 30:", 1)[1].split("## Fase 31:", 1)[0]
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Encerramento da Fase 30", 1)[1]
        _report = read("docs/project/auditoria-fase30/AX-PHASE30-001_RELATORIO.md")
        _verdict = read("docs/project/auditoria-fase30/AX-PHASE30-002_VEREDITO_PEER_R1.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_section,
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 30 remains PLANNED", "Fase 30 PLANNED")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("ERR_CONTEXT_BUDGET_TOO_SMALL", _text, _name)
            self.assertIn("1ed7f85", _text, _name)
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["GOV"])
        self.assertIn("TRUNCATED", _report)
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("1ed7f85ea11072268841b601761b01b628e9ef79", _verdict)


if __name__ == "__main__":
    unittest.main()
