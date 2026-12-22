"""Phase 34 (AX-NEGOTIATE-MP): the Phase 32 negotiation runs between
separate OS processes over real mTLS TCP (operator PKI files), via
`axiom negotiate --role server|client`. Journals carry the minted
TLS binding of each peer; pin mismatches fail typed with no journal.
"""
import base64
import hashlib
import ipaddress
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
AXIOM = os.path.join(REPO_ROOT, "axiom")

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding, NoEncryption, PrivateFormat, PublicFormat,
)
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from axiomc.journal import load_journal_file, verify_journal

ARCH = "did:ax:architect"
WORKER = "did:ax:worker"

CONTRA = """!AXIOM v0.1 @core
?hole #target
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: x >= 0
    POST: OUT >= 10
    POST: OUT <= 5
"""

GOOD = """!AXIOM v0.1 @core
?hole #target
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Steps<=4]
  SPEC:
    PRE: x >= 0 AND x <= 1000
    POST: OUT >= 0
"""

FILL_GOOD = """!AXIOM v0.1 @core
@fill #target BY Worker[test]
  BODY:
    %result = ADD [x, 1]
    RET %result
"""


def _make_pki(dirpath, tag):
    def _key():
        return rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def _write(name, data):
        path = os.path.join(dirpath, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def _name(cn):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])

    now = datetime.now(timezone.utc)
    ca_key = _key()
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(_name(f"AXIOM {tag} CA")).issuer_name(_name(f"AXIOM {tag} CA"))
        .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    ca_path = _write(f"{tag}_ca.pem", ca_cert.public_bytes(Encoding.PEM))

    def _leaf(cn, is_server):
        key = _key()
        builder = (
            x509.CertificateBuilder()
            .subject_name(_name(cn)).issuer_name(_name(f"AXIOM {tag} CA"))
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=7))
            .add_extension(x509.ExtendedKeyUsage([
                ExtendedKeyUsageOID.SERVER_AUTH if is_server else ExtendedKeyUsageOID.CLIENT_AUTH,
            ]), critical=False)
        )
        if is_server:
            builder = builder.add_extension(x509.SubjectAlternativeName([
                x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
            ]), critical=False)
        cert = builder.sign(ca_key, hashes.SHA256())
        cpath = _write(f"{tag}_{cn}.pem", cert.public_bytes(Encoding.PEM))
        kpath = _write(f"{tag}_{cn}.key.pem", key.private_bytes(
            Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption()))
        fp = hashlib.sha256(cert.public_bytes(Encoding.DER)).hexdigest()
        return cpath, kpath, fp

    srv_cert, srv_key, srv_fp = _leaf("localhost", True)
    cli_cert, cli_key, cli_fp = _leaf("axiom-client", False)
    return {"ca": ca_path, "srv_cert": srv_cert, "srv_key": srv_key, "srv_fp": srv_fp,
            "cli_cert": cli_cert, "cli_key": cli_key, "cli_fp": cli_fp}


class TestPhase34Multiproc(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        d = self._tmpdir.name
        self.pki = _make_pki(d, "good")
        self.wrong = _make_pki(d, "wrong")
        self.arch_key = Ed25519PrivateKey.generate()
        self.worker_key = Ed25519PrivateKey.generate()

        def _write_key(name, key):
            path = os.path.join(d, name)
            with open(path, "wb") as fh:
                fh.write(key.private_bytes(
                    Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
            return path

        self.arch_key_path = _write_key("arch_key.pem", self.arch_key)
        self.worker_key_path = _write_key("worker_key.pem", self.worker_key)
        self.trust = os.path.join(d, "trust_roots.json")
        with open(self.trust, "w", encoding="utf-8") as fh:
            json.dump({"roots": [
                {"did": ARCH, "public_key": base64.b64encode(
                    self.arch_key.public_key().public_bytes(
                        Encoding.Raw, PublicFormat.Raw)).decode(),
                 "roles": ["architect"]},
                {"did": WORKER, "public_key": base64.b64encode(
                    self.worker_key.public_key().public_bytes(
                        Encoding.Raw, PublicFormat.Raw)).decode(),
                 "roles": ["worker"]},
            ]}, fh)
        self.contra_src = self._w("contra.ax", CONTRA)
        self.good_src = self._w("good.ax", GOOD)
        self.fill_src = self._w("fill.ax", FILL_GOOD)
        self.revised_src = self._w("revised.txt", "OUT >= 0\n")
        self._procs = []
        self.addCleanup(self._kill_all)

    def _w(self, name, text):
        path = os.path.join(self._tmpdir.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def _kill_all(self):
        for p in self._procs:
            if p.poll() is None:
                p.terminate()

    def _base(self, role, source, signing_key, cert, tls_key, peer_cert, journal):
        return [sys.executable, AXIOM, "negotiate", "--role", role,
                "--source", source, "--hole", "#target",
                "--architect-did", ARCH, "--worker-did", WORKER,
                "--trust", self.trust, "--signing-key", signing_key,
                "--cert", cert, "--key", tls_key, "--ca", self.pki["ca"],
                "--peer-cert", peer_cert, "--journal-out", journal,
                "--timeout", "15"]

    def _run_pair(self, tag, source, server_extra, client_extra, client_peer_cert=None,
                  client_source=None, cli_journal_path=None):
        srv_journal = os.path.join(self._tmpdir.name, f"{tag}_server_journal.json")
        cli_journal = cli_journal_path or os.path.join(
            self._tmpdir.name, f"{tag}_client_journal.json")
        srv_log = os.path.join(self._tmpdir.name, f"{tag}_server.log")
        srv_argv = self._base(
            "server", source, self.arch_key_path,
            self.pki["srv_cert"], self.pki["srv_key"], self.pki["cli_cert"],
            srv_journal) + ["--port", "0"] + server_extra
        log_fh = open(srv_log, "w", encoding="utf-8")
        self.addCleanup(log_fh.close)
        srv = subprocess.Popen(srv_argv, stdout=log_fh, stderr=subprocess.PIPE,
                               text=True)
        self._procs.append(srv)
        port = None
        deadline = time.time() + 15
        while time.time() < deadline:
            with open(srv_log, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line.startswith("{"):
                        try:
                            obj = json.loads(line)
                        except ValueError:
                            continue
                        if obj.get("status") == "LISTENING":
                            port = obj["port"]
                            break
            if port:
                break
            if srv.poll() is not None:
                break
            time.sleep(0.05)
        self.assertIsNotNone(port, f"server never listened; rc={srv.poll()}")
        cli_argv = self._base(
            "client", client_source or source, self.worker_key_path,
            self.pki["cli_cert"], self.pki["cli_key"],
            client_peer_cert or self.pki["srv_cert"], cli_journal) + [
            "--host", "127.0.0.1", "--port", str(port),
            "--server-name", "localhost"] + client_extra
        cli = subprocess.run(cli_argv, capture_output=True, text=True, timeout=60)
        srv_rc = srv.wait(timeout=30)
        srv_err = srv.stderr.read() if srv.stderr else ""
        if srv.stderr:
            srv.stderr.close()
        with open(srv_log, encoding="utf-8") as fh:
            srv_lines = [ln.strip() for ln in fh if ln.strip()]
        return {
            "cli": cli, "srv_rc": srv_rc, "srv_err": srv_err,
            "srv_summary": json.loads(srv_lines[-1]) if srv_lines else {},
            "srv_journal": srv_journal, "cli_journal": cli_journal,
        }

    @staticmethod
    def _summary_of(proc_result):
        lines = [ln.strip() for ln in proc_result.stdout.splitlines() if ln.strip()]
        return json.loads(lines[-1]) if lines else {}

    def test_challenge_between_separate_processes(self):
        r = self._run_pair(
            "chal", self.contra_src,
            ["--revised-post-file", self.revised_src],
            ["--action", "challenge", "--challenge-kind", "PRE_POST_CONTRADICTION",
             "--witness-json", '{"x": 1}'])
        self.assertEqual(r["cli"].returncode, 0, r["cli"].stderr)
        self.assertEqual(r["srv_rc"], 0, r["srv_err"])
        self.assertEqual(self._summary_of(r["cli"])["state"], "PROPOSED")
        self.assertEqual(r["srv_summary"]["state"], "PROPOSED")
        srv_j = load_journal_file(r["srv_journal"])
        self.assertTrue(verify_journal(srv_j, trusted={
            ARCH: base64.b64encode(self.arch_key.public_key().public_bytes(
                Encoding.Raw, PublicFormat.Raw)).decode()}))
        self.assertEqual(srv_j["generator"]["channel"]["kind"], "mtls")
        self.assertEqual(srv_j["generator"]["channel"]["peer_cert_sha256"],
                         self.pki["cli_fp"])
        cli_j = load_journal_file(r["cli_journal"])
        self.assertEqual(cli_j["generator"]["channel"]["peer_cert_sha256"],
                         self.pki["srv_fp"])
        self.assertEqual(cli_j["signature"], "")

    def test_counter_between_separate_processes(self):
        r = self._run_pair(
            "ctr", self.good_src,
            ["--budget-steps", "64"],
            ["--action", "counter", "--fill-file", self.fill_src,
             "--required-budget-steps", "64"])
        self.assertEqual(r["cli"].returncode, 0, r["cli"].stderr)
        self.assertEqual(r["srv_rc"], 0, r["srv_err"])
        self.assertEqual(self._summary_of(r["cli"])["state"], "ACCEPTED_COUNTER")
        self.assertEqual(r["srv_summary"]["state"], "ACCEPTED_COUNTER")

    def test_escalate_between_separate_processes(self):
        r = self._run_pair(
            "esc", self.good_src,
            ["--clarification", "OUT must be even"],
            ["--action", "escalate", "--options", "even,odd",
             "--ambiguity", "parity unspecified",
             "--question-json", '{"question": "parity?"}'])
        self.assertEqual(r["cli"].returncode, 0, r["cli"].stderr)
        self.assertEqual(r["srv_rc"], 0, r["srv_err"])
        self.assertEqual(self._summary_of(r["cli"])["state"], "PROPOSED")
        self.assertEqual(r["srv_summary"]["state"], "PROPOSED")

    def test_wrong_peer_pin_fails_typed_both_sides_no_journal(self):
        r = self._run_pair(
            "pin", self.contra_src, [],
            ["--action", "challenge", "--challenge-kind", "PRE_POST_CONTRADICTION",
             "--witness-json", '{"x": 1}'],
            client_peer_cert=self.wrong["srv_cert"])
        self.assertEqual(r["cli"].returncode, 2)
        self.assertIn("MtlsChannelError", r["cli"].stderr)
        self.assertNotEqual(r["srv_rc"], 0)
        self.assertFalse(os.path.exists(r["cli_journal"]))
        self.assertFalse(os.path.exists(r["srv_journal"]))


    def test_divergent_sources_fail_at_propose_all_actions(self):
        # BF34-PEER-01: the propose context must bind to the LOCAL
        # session pack; divergent --source files fail at propose for
        # every action, rc=2 both ends, no journals.
        from axiomc.lexer_parser import parse_l1
        from axiomc.negotiation import NegotiationError, NegotiationSession
        from axiomc.trust_store import TrustRoot, TrustStore
        store = TrustStore(roots={
            ARCH: TrustRoot(ARCH, base64.b64encode(self.arch_key.public_key().public_bytes(
                Encoding.Raw, PublicFormat.Raw)).decode(), roles=["architect"]),
            WORKER: TrustRoot(WORKER, base64.b64encode(self.worker_key.public_key().public_bytes(
                Encoding.Raw, PublicFormat.Raw)).decode(), roles=["worker"]),
        })
        arch = NegotiationSession(parse_l1(CONTRA), "#target", ARCH, WORKER,
                                  trust_store=store, authenticated_channel=True)
        frame = arch.propose_spec(self.arch_key)
        worker = NegotiationSession(parse_l1(GOOD), "#target", ARCH, WORKER,
                                    trust_store=store, authenticated_channel=True)
        with self.assertRaises(NegotiationError):
            worker.receive_frame(frame, ARCH)
        self.assertEqual(worker.state, "OPEN")
        actions = [
            ("divchal", ["--action", "challenge",
                         "--challenge-kind", "PRE_POST_CONTRADICTION",
                         "--witness-json", '{"x": 1}']),
            ("divctr", ["--action", "counter", "--fill-file", self.fill_src,
                        "--required-budget-steps", "64"]),
            ("divesc", ["--action", "escalate", "--options", "even,odd",
                        "--ambiguity", "parity unspecified",
                        "--question-json", '{"question": "parity?"}']),
        ]
        for tag, action_args in actions:
            r = self._run_pair(tag, self.contra_src, [], action_args,
                               client_source=self.good_src)
            self.assertEqual(r["cli"].returncode, 2, (tag, r["cli"].stderr))
            self.assertIn("NegotiationError", r["cli"].stderr)
            self.assertNotEqual(r["srv_rc"], 0, tag)
            self.assertFalse(os.path.exists(r["cli_journal"]), tag)
            self.assertFalse(os.path.exists(r["srv_journal"]), tag)

    def test_journal_out_preflight_both_roles(self):
        # BF34-PEER-02: unwritable journal destination fails typed
        # BEFORE the handshake; no journal anywhere, no rc=0.
        missing = os.path.join(self._tmpdir.name, "no_such_dir")
        srv_journal = os.path.join(missing, "srv.json")
        srv_argv = self._base(
            "server", self.contra_src, self.arch_key_path,
            self.pki["srv_cert"], self.pki["srv_key"], self.pki["cli_cert"],
            srv_journal) + ["--port", "0"]
        srv = subprocess.run(srv_argv, capture_output=True, text=True, timeout=30)
        self.assertEqual(srv.returncode, 2)
        self.assertIn("NegotiationError", srv.stderr)
        self.assertNotIn("LISTENING", srv.stdout)
        self.assertFalse(os.path.exists(missing))
        cli_journal = os.path.join(missing, "cli.json")
        r = self._run_pair(
            "precli", self.contra_src, ["--timeout", "3"],
            ["--action", "challenge", "--challenge-kind", "PRE_POST_CONTRADICTION",
             "--witness-json", '{"x": 1}'],
            cli_journal_path=cli_journal)
        self.assertEqual(r["cli"].returncode, 2)
        self.assertIn("NegotiationError", r["cli"].stderr)
        self.assertNotEqual(r["srv_rc"], 0)
        self.assertFalse(os.path.exists(cli_journal))
        self.assertFalse(os.path.exists(r["srv_journal"]))

    def test_phase34_status_claims_describe_delivered_state(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f34", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 34 · AX-NEGOTIATE-MP |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [x] **Phase 34 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 34 delivery (AX-NEGOTIATE-MP)", 1)[1]
        _plan = read("docs/project/01_Planejamento_e_Roadmap/"
                     "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md")
        _plan_section = _plan.split("## Fase 34:", 1)[1]
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Entrega da Fase 34", 1)[1]
        _report = read("docs/project/auditoria-fase34/AX-PHASE34-001_RELATORIO.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_section,
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE,
                     "REPORT": _report}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 34 remains PLANNED", "Fase 34 PLANNED",
                   "Fase 34 permanece READY_FOR_REAUDIT",
                   "Phase 34 remains READY_FOR_REAUDIT",
                   "CLOSED_VERIFIED` barred", "CLOSED_VERIFIED` vedado")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("5c2fda961913719a1f7f291a340bd925374d3794", _text, _name)
            self.assertIn("verify_peer_binding", _text, _name)
            self.assertIn("negotiate", _text, _name)
            self.assertIn("freshness", _text, _name)
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["GOV"])
        self.assertIn("axiom negotiate", _surfaces["REPORT"])
        _verdict = read("docs/project/auditoria-fase34/AX-PHASE34-002_VEREDITO_PEER_R1.md")
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("5c2fda961913719a1f7f291a340bd925374d3794", _verdict)


if __name__ == "__main__":
    unittest.main()
