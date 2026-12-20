"""Phase 33 (AX-TRANSPORT-REAL): real mTLS channel (TLS >= 1.3,
CERT_REQUIRED, certificate-fingerprint -> DID binding) carrying the
Phase 32 negotiation protocol bilaterally, and a real MCP client
speaking JSON-RPC to the `axiom mcp` server subprocess over stdio.
"""
import base64
import hashlib
import ipaddress
import os
import socket
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from axiomc.journal import verify_journal
from axiomc.lexer_parser import parse_l1
from axiomc.mcp_client import AxiomMCPClient
from axiomc.mtls_channel import (
    MtlsChannelError, accept_tls, channel_binding, connect_tls,
    make_client_context, make_server_context, recv_frame, send_frame,
    verify_peer_binding,
)
from axiomc.negotiation import (
    InvalidChallengeProof, NegotiationError, NegotiationSession, _sign,
)
from axiomc.trust_store import TrustRoot, TrustStore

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

SIMPLE_SRC = (
    "!AXIOM v0.1 @core\n@node #f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
    "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 1\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
)


def _close(sock):
    try:
        if sock is not None:
            sock.close()
    except Exception:
        pass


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


class TestPhase33Transport(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.pki = _make_pki(self._tmpdir.name, "good")
        self.arch_key = Ed25519PrivateKey.generate()
        self.worker_key = Ed25519PrivateKey.generate()
        self.store = TrustStore(roots={
            ARCH: TrustRoot(ARCH, base64.b64encode(
                self.arch_key.public_key().public_bytes_raw()).decode(), roles=["architect"]),
            WORKER: TrustRoot(WORKER, base64.b64encode(
                self.worker_key.public_key().public_bytes_raw()).decode(), roles=["worker"]),
        })
        self._socks = []
        self.addCleanup(self._close_all)

    def _close_all(self):
        for s in self._socks:
            _close(s)
        self._socks.clear()

    def _open_pair(self, cli_cert=None, cli_key=None, cli_ca=None):
        pki = self.pki
        srv_ctx = make_server_context(pki["srv_cert"], pki["srv_key"], pki["ca"])
        cli_ctx = make_client_context(cli_cert or pki["cli_cert"],
                                      cli_key or pki["cli_key"],
                                      cli_ca or pki["ca"])
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self._socks.append(listener)
        port = listener.getsockname()[1]
        result = {}

        def serve():
            try:
                result["sock"] = accept_tls(listener, srv_ctx, timeout=10)
            except Exception as exc:  # noqa: BLE001 - asserted by caller
                result["err"] = exc

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        client = connect_tls("127.0.0.1", port, cli_ctx,
                             server_hostname="localhost", timeout=10)
        self._socks.append(client)
        t.join(10)
        self.assertFalse(t.is_alive(), "TLS accept thread hung")
        self.assertNotIn("err", result, f"server handshake failed: {result.get('err')}")
        server = result["sock"]
        self._socks.append(server)
        return client, server

    def _session(self, src, binding):
        return NegotiationSession(parse_l1(src), "#target", ARCH, WORKER,
                                  trust_store=self.store,
                                  authenticated_channel=False,
                                  tls_binding=binding)

    def test_real_mtls_handshake_and_fingerprint_binding(self):
        client, server = self._open_pair()
        srv_binding = verify_peer_binding(
            server, WORKER, {self.pki["cli_fp"]: WORKER, self.pki["srv_fp"]: ARCH})
        cli_binding = verify_peer_binding(
            client, ARCH, {self.pki["srv_fp"]: ARCH, self.pki["cli_fp"]: WORKER})
        self.assertEqual(srv_binding["peer_cert_sha256"], self.pki["cli_fp"])
        self.assertEqual(cli_binding["peer_cert_sha256"], self.pki["srv_fp"])
        self.assertTrue(srv_binding["tls_version"].startswith("TLSv1.3"))
        self.assertTrue(cli_binding["tls_version"].startswith("TLSv1.3"))
        self.assertEqual(channel_binding(server)["kind"], "mtls")

    def test_fingerprint_mismatch_fails_closed(self):
        _client, server = self._open_pair()
        with self.assertRaises(MtlsChannelError):
            verify_peer_binding(server, ARCH, {self.pki["cli_fp"]: WORKER})

    def test_plain_socket_handshake_fails_closed(self):
        pki = self.pki
        srv_ctx = make_server_context(pki["srv_cert"], pki["srv_key"], pki["ca"])
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self._socks.append(listener)
        port = listener.getsockname()[1]
        result = {}

        def serve():
            try:
                result["sock"] = accept_tls(listener, srv_ctx, timeout=10)
            except Exception as exc:  # noqa: BLE001
                result["err"] = exc

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        raw = socket.create_connection(("127.0.0.1", port), timeout=10)
        self._socks.append(raw)
        raw.sendall(b"GET / HTTP/1.0\r\n\r\n")
        raw.close()
        t.join(10)
        self.assertFalse(t.is_alive())
        self.assertIsInstance(result.get("err"), MtlsChannelError)

    def test_wrong_ca_certificate_fails_closed(self):
        wrong = _make_pki(self._tmpdir.name, "wrong")
        srv_ctx = make_server_context(self.pki["srv_cert"], self.pki["srv_key"], self.pki["ca"])
        cli_ctx = make_client_context(wrong["cli_cert"], wrong["cli_key"], self.pki["ca"])
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self._socks.append(listener)
        port = listener.getsockname()[1]
        result = {}

        def serve():
            try:
                result["sock"] = accept_tls(listener, srv_ctx, timeout=10)
            except Exception as exc:  # noqa: BLE001
                result["err"] = exc

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        client_err = None
        client = None
        try:
            client = connect_tls("127.0.0.1", port, cli_ctx,
                                 server_hostname="localhost", timeout=10)
            self._socks.append(client)
            client.settimeout(5)
            # A client-handshake that appeared to succeed must still
            # fail at first I/O once the server rejects its certificate.
            client.sendall(b"\x16\x03\x01")
            client.recv(1)
        except Exception as exc:  # noqa: BLE001
            client_err = exc
        t.join(10)
        self.assertFalse(t.is_alive())
        self.assertIsInstance(result.get("err"), MtlsChannelError)
        self.assertTrue(client_err is not None or "err" in result)

    def test_session_requires_channel_and_valid_binding_shape(self):
        with self.assertRaises(NegotiationError):
            NegotiationSession(parse_l1(CONTRA), "#target", ARCH, WORKER,
                               trust_store=self.store, authenticated_channel=False)
        with self.assertRaises(NegotiationError):
            NegotiationSession(parse_l1(CONTRA), "#target", ARCH, WORKER,
                               trust_store=self.store, authenticated_channel=False,
                               tls_binding={"kind": "mtls"})

    def test_negotiation_bilateral_over_real_tls(self):
        client, server = self._open_pair()
        srv_binding = verify_peer_binding(
            server, WORKER, {self.pki["cli_fp"]: WORKER})
        cli_binding = verify_peer_binding(
            client, ARCH, {self.pki["srv_fp"]: ARCH})
        arch = self._session(CONTRA, srv_binding)
        worker = self._session(CONTRA, cli_binding)

        send_frame(server, arch.propose_spec(self.arch_key))
        worker.receive_frame(recv_frame(client), ARCH)
        self.assertEqual(worker.state, "PROPOSED")
        self.assertEqual(worker.context_sha256, arch.context_sha256)

        send_frame(client, worker.challenge_spec(
            self.worker_key, "PRE_POST_CONTRADICTION", witness={"x": 1}))
        arch.receive_frame(recv_frame(server), WORKER)
        self.assertEqual(arch.state, "CHALLENGED")

        send_frame(server, arch.accept_policy(
            self.arch_key, "accept", revised_post=["OUT >= 0"]))
        worker.receive_frame(recv_frame(client), ARCH)
        self.assertEqual(worker.state, "PROPOSED")
        self.assertEqual(worker._hole().spec.post, ["OUT >= 0"])

        journal = arch.export_journal(signing_key=self.arch_key)
        self.assertTrue(verify_journal(journal, trusted={
            ARCH: base64.b64encode(
                self.arch_key.public_key().public_bytes_raw()).decode()}))
        chan = journal["generator"]["channel"]
        self.assertEqual(chan["kind"], "mtls")
        self.assertEqual(chan["peer_cert_sha256"], self.pki["cli_fp"])
        self.assertTrue(chan["tls_version"].startswith("TLSv1.3"))

    def test_receive_rejects_wrong_sender_forgery_and_bluff(self):
        arch = NegotiationSession(parse_l1(CONTRA), "#target", ARCH, WORKER,
                                  trust_store=self.store, authenticated_channel=True)
        arch.propose_spec(self.arch_key)
        # Wrong expected sender.
        good_frame = _sign(self.worker_key, WORKER, "MSG_CHALLENGE_SPEC", {
            "target": "#target", "challenge_kind": "PRE_POST_CONTRADICTION",
            "witness": {"x": 1}, "smt2": None, "required_steps": None})
        with self.assertRaises(NegotiationError):
            arch.receive_frame(good_frame, ARCH)
        # Forged: signed by the worker key but claiming the architect DID.
        forged = _sign(self.worker_key, ARCH, "MSG_CHALLENGE_SPEC", {
            "target": "#target", "challenge_kind": "PRE_POST_CONTRADICTION",
            "witness": {"x": 1}, "smt2": None, "required_steps": None})
        with self.assertRaises(NegotiationError):
            arch.receive_frame(forged, WORKER)
        self.assertEqual(arch.strikes, 0)
        # Bluff challenge received over the wire costs quota identically.
        bluff = _sign(self.worker_key, WORKER, "MSG_CHALLENGE_SPEC", {
            "target": "#target", "challenge_kind": "BUDGET_LOWER_BOUND_UNSAT",
            "witness": {"x": 1}, "smt2": None, "required_steps": 999})
        with self.assertRaises(InvalidChallengeProof):
            arch.receive_frame(bluff, WORKER)
        self.assertEqual(arch.strikes, 1)

    def test_real_mcp_client_subprocess(self):
        with AxiomMCPClient() as client:
            init = client.initialize()
            self.assertEqual(init["serverInfo"]["name"], "axiom-mcp")
            self.assertEqual(init["protocolVersion"], "2024-11-05")
            names = {t["name"] for t in client.list_tools()}
            self.assertTrue({"axiom_check", "axiom_context_pack",
                             "axiom_edit_weaken_pre", "axiom_simulate"} <= names)
            checked = client.call_tool("axiom_check", {"source": SIMPLE_SRC})
            self.assertEqual(str(checked["status"]), "PROVED")
            packed = client.call_tool("axiom_context_pack", {
                "source": CONTRA, "target": "#target"})
            self.assertEqual(packed["status"], "OK")
            self.assertIn("!AXIOM-CONTEXT", packed["context"])
            self.assertFalse(packed["truncated"])


    def test_phase33_status_claims_describe_delivered_state(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_f33", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as fh:
                return fh.read()

        _readme_rows = [ln for ln in read("README.md").splitlines()
                        if "| 33 · AX-TRANSPORT-REAL |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_bullet = [ln for ln in _rem.splitlines()
                       if ln.startswith("- [ ] **Phase 33 ")]
        self.assertEqual(len(_rem_bullet), 1)
        _rem_section = _rem.split("### Phase 33 delivery (AX-TRANSPORT-REAL)", 1)[1]
        _plan = read("docs/project/01_Planejamento_e_Roadmap/"
                     "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md")
        _plan_section = _plan.split("## Fase 33:", 1)[1]
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Entrega da Fase 33", 1)[1]
        _report = read("docs/project/auditoria-fase33/AX-PHASE33-001_RELATORIO.md")
        _surfaces = {"README": _readme_rows[0], "REMEDIATION bullet": _rem_bullet[0],
                     "REMEDIATION section": _rem_section, "PLAN": _plan_section,
                     "GOV": _gov_current, "STATUS_LINE": _bmod.STATUS_LINE,
                     "REPORT": _report}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "aguardando aprovação", "awaiting owner approval",
                   "Phase 33 remains PLANNED", "Fase 33 PLANNED")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("READY_FOR_REAUDIT", _text, _name)
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("verify_peer_binding", _text, _name)
            self.assertIn("mTLS", _text, _name)
            self.assertIn("MCP", _text, _name)
        self.assertIn("Fase 34 PLANNED", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 34 PLANNED", _surfaces["GOV"])
        self.assertIn("receive_frame", _surfaces["REPORT"])


if __name__ == "__main__":
    unittest.main()
