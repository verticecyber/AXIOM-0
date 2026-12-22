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
    MtlsBinding, MtlsChannelError, accept_tls, channel_binding, connect_tls,
    make_client_context, make_server_context, recv_frame, send_frame,
    validate_binding, verify_peer_binding,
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

FILL_BAD = """!AXIOM v0.1 @core
@fill #target BY Worker[test]
  BODY:
    %result = SUB [x, 5000]
    RET %result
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
        self.assertEqual(srv_binding.peer_cert_sha256, self.pki["cli_fp"])
        self.assertEqual(cli_binding.peer_cert_sha256, self.pki["srv_fp"])
        self.assertTrue(srv_binding.tls_version.startswith("TLSv1.3"))
        self.assertTrue(cli_binding.tls_version.startswith("TLSv1.3"))
        self.assertEqual(channel_binding(server).kind, "mtls")
        self.assertEqual(channel_binding(server).to_dict()["peer_cert_sha256"],
                         self.pki["cli_fp"])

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

    def _flag_session(self, src):
        return NegotiationSession(parse_l1(src), "#target", ARCH, WORKER,
                                  trust_store=self.store, authenticated_channel=True)

    def _proposed_arch(self):
        arch = self._flag_session(GOOD)
        arch.propose_spec(self.arch_key)
        return arch

    def test_counter_received_over_wire_requires_proved_fill(self):
        # BF33-PEER-01: the wire counter carries the fill and the
        # receiver re-proves 100% PRE=>POST before any transition.
        # Proof failures also consume quota (pre-R2 item 1).
        fake = _sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
            "target": "#target", "fill_sha256": "00" * 32,
            "required_budget": {"Steps": "Steps<=999999999"}, "telemetry": {}})
        arch = self._proposed_arch()
        with self.assertRaises(InvalidChallengeProof):
            arch.receive_frame(fake, WORKER)
        self.assertEqual(arch.state, "PROPOSED")
        self.assertEqual(arch.strikes, 1)
        self.assertIsNone(arch.pending_counter)
        arch = self._proposed_arch()
        empty = _sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {})
        with self.assertRaises(NegotiationError):
            arch.receive_frame(empty, WORKER)
        self.assertIsNone(arch.pending_counter)
        self.assertEqual(arch.strikes, 0)
        arch = self._proposed_arch()
        bad_hash = _sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
            "target": "#target", "fill_sha256": "00" * 32,
            "fill_source": FILL_GOOD, "required_budget": {"Steps": "64"},
            "telemetry": {}})
        with self.assertRaises(InvalidChallengeProof):
            arch.receive_frame(bad_hash, WORKER)
        self.assertEqual(arch.strikes, 1)
        arch = self._proposed_arch()
        bad_fill = _sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
            "target": "#target",
            "fill_sha256": hashlib.sha256(FILL_BAD.encode("utf-8")).hexdigest(),
            "fill_source": FILL_BAD, "required_budget": {"Steps": "64"},
            "telemetry": {}})
        with self.assertRaises(InvalidChallengeProof):
            arch.receive_frame(bad_fill, WORKER)
        self.assertEqual(arch.state, "PROPOSED")
        self.assertEqual(arch.strikes, 1)
        self.assertIsNone(arch.pending_counter)
        worker = self._flag_session(GOOD)
        worker.propose_spec(self.arch_key)
        frame = worker.counter_budget(self.worker_key, FILL_GOOD, {"Steps": "64"},
                                      telemetry={"min_steps": 1})
        arch2 = self._proposed_arch()
        arch2.receive_frame(frame, WORKER)
        self.assertEqual(arch2.state, "COUNTERED")
        self.assertEqual(arch2.pending_counter["verified_status"], "PROVED")
        arch2.accept_policy(self.arch_key, "accept", budget_override={"Steps": "64"})
        self.assertEqual(arch2.state, "ACCEPTED_COUNTER")

    def test_wire_counter_failures_consume_quota_until_blocked(self):
        # Pre-R2 item 1 (anti-DoS): missing, oversized and unproved
        # wire counters each cost a strike; quota exhaustion blocks.
        arch = self._proposed_arch()
        missing = _sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
            "target": "#target", "fill_sha256": "00" * 32,
            "required_budget": {"Steps": "64"}, "telemetry": {}})
        big = "A" * 1048577
        oversized = _sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
            "target": "#target",
            "fill_sha256": hashlib.sha256(big.encode("utf-8")).hexdigest(),
            "fill_source": big, "required_budget": {"Steps": "64"},
            "telemetry": {}})
        unproved = _sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
            "target": "#target",
            "fill_sha256": hashlib.sha256(FILL_BAD.encode("utf-8")).hexdigest(),
            "fill_source": FILL_BAD, "required_budget": {"Steps": "64"},
            "telemetry": {}})
        for i, frame in enumerate((missing, oversized, unproved), start=1):
            with self.assertRaises(InvalidChallengeProof) as cm:
                arch.receive_frame(frame, WORKER)
            self.assertEqual(cm.exception.code, "ERR_INVALID_CHALLENGE_PROOF")
            self.assertEqual(arch.strikes, i)
            self.assertIsNone(arch.pending_counter)
        self.assertEqual(arch.state, "BLOCKED")

    def test_propose_context_type_guards_before_hash(self):
        # Pre-R2 item 2: non-str context/context_sha256 fail typed,
        # before any SHA-256 or state mutation.
        worker = self._flag_session(CONTRA)
        ctx_before = worker.context_sha256
        for bad_ctx, bad_sha in ((123, "ff" * 32), (None, "ff" * 32),
                                 ([], "ff" * 32), ({}, "ff" * 32),
                                 ("hello", 123), ("hello", None)):
            frame = _sign(self.arch_key, ARCH, "MSG_PROPOSE_SPEC", {
                "target": "#target", "context": bad_ctx, "context_sha256": bad_sha})
            with self.assertRaises(NegotiationError):
                worker.receive_frame(frame, ARCH)
            self.assertEqual(worker.state, "OPEN")
            self.assertEqual(worker.context_sha256, ctx_before)

    def test_mtls_binding_immutable_after_minting(self):
        # Pre-R2 item 3a: a minted binding cannot be repointed.
        client, server = self._open_pair()
        binding = verify_peer_binding(server, WORKER, {self.pki["cli_fp"]: WORKER})
        fp0 = binding.peer_cert_sha256
        for mutate in (lambda: setattr(binding, "peer_cert_sha256", "00" * 32),
                       lambda: setattr(binding, "tls_version", "TLSv1.2"),
                       lambda: setattr(binding, "cipher", "X"),
                       lambda: setattr(binding, "evil", 1),
                       lambda: delattr(binding, "cipher")):
            with self.assertRaises(MtlsChannelError):
                mutate()
        self.assertEqual(binding.peer_cert_sha256, fp0)
        self.assertTrue(binding.tls_version.startswith("TLSv1.3"))
        # R2 snapshot: object.__setattr__ repointing is detected at
        # validation time against the mint-time field snapshot.
        self.assertTrue(validate_binding(binding))
        object.__setattr__(binding, "peer_cert_sha256", "00" * 32)
        self.assertFalse(validate_binding(binding))

    def test_receive_rejects_unknown_payload_keys_all_kinds(self):
        # Pre-R2 item 3b: closed envelope on the wire for all kinds.
        cases = []
        w = self._flag_session(CONTRA)
        cases.append((w, _sign(self.arch_key, ARCH, "MSG_PROPOSE_SPEC", {
            "target": "#target", "context": "x",
            "context_sha256": hashlib.sha256(b"x").hexdigest(),
            "evil_extra": 1}), ARCH))
        a = self._proposed_arch()
        cases.append((a, _sign(self.worker_key, WORKER, "MSG_CHALLENGE_SPEC", {
            "target": "#target", "challenge_kind": "PRE_POST_CONTRADICTION",
            "witness": {"x": 1}, "smt2": None, "required_steps": None,
            "evil_extra": 1}), WORKER))
        cases.append((a, _sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
            "target": "#target",
            "fill_sha256": hashlib.sha256(FILL_GOOD.encode("utf-8")).hexdigest(),
            "fill_source": FILL_GOOD, "required_budget": {"Steps": "64"},
            "telemetry": {}, "evil_extra": 1}), WORKER))
        cases.append((a, _sign(self.worker_key, WORKER, "MSG_ESCALATE_UNCERTAIN", {
            "target": "#target", "question_schema": {},
            "finite_options": ["a"], "blocking_ambiguity": "amb",
            "evil_extra": 1}), WORKER))
        acc = self._flag_session(CONTRA)
        acc.propose_spec(self.arch_key)
        cases.append((acc, _sign(self.arch_key, ARCH, "MSG_ACCEPT_POLICY", {
            "target": "#target", "decision": "accept", "revised_pre": None,
            "revised_post": ["OUT >= 0"], "budget_override": None,
            "clarification": None, "evil_extra": 1}), ARCH))
        for sess, frame, sender in cases:
            state0 = sess.state
            with self.assertRaises(NegotiationError):
                sess.receive_frame(frame, sender)
            self.assertEqual(sess.state, state0)
            self.assertIsNone(sess.pending_counter)
            self.assertEqual(sess.strikes, 0)

    def test_receive_target_binding_and_context_hash(self):
        # BF33-PEER-02: every kind requires target == this hole, and
        # the proposed context hash must match the context carried.
        arch = self._flag_session(CONTRA)
        arch.propose_spec(self.arch_key)
        ctx_before = arch.context_sha256
        post_before = list(arch._hole().spec.post)
        wrong_target = [
            (_sign(self.arch_key, ARCH, "MSG_PROPOSE_SPEC", {
                "target": "#other", "context_sha256": arch.context_sha256,
                "context": arch.context_text}), ARCH),
            (_sign(self.worker_key, WORKER, "MSG_CHALLENGE_SPEC", {
                "target": "#other", "challenge_kind": "PRE_POST_CONTRADICTION",
                "witness": {"x": 1}, "smt2": None, "required_steps": None}), WORKER),
            (_sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
                "target": "#other",
                "fill_sha256": hashlib.sha256(FILL_GOOD.encode("utf-8")).hexdigest(),
                "fill_source": FILL_GOOD, "required_budget": {"Steps": "64"},
                "telemetry": {}}), WORKER),
            (_sign(self.worker_key, WORKER, "MSG_ESCALATE_UNCERTAIN", {
                "target": "#other", "question_schema": {"q": 1},
                "finite_options": ["a"], "blocking_ambiguity": "amb"}), WORKER),
            (_sign(self.arch_key, ARCH, "MSG_ACCEPT_POLICY", {
                "target": "#other", "decision": "accept", "revised_pre": None,
                "revised_post": ["OUT >= -999999"], "budget_override": None,
                "clarification": None}), ARCH),
        ]
        for frame, sender in wrong_target:
            with self.assertRaises(NegotiationError):
                arch.receive_frame(frame, sender)
            self.assertEqual(arch.state, "PROPOSED")
            self.assertIsNone(arch.pending_counter)
            self.assertEqual(arch.strikes, 0)
        self.assertEqual(arch._hole().spec.post, post_before)
        bad_ctx = _sign(self.arch_key, ARCH, "MSG_PROPOSE_SPEC", {
            "target": "#target", "context_sha256": "ff" * 32, "context": "hello"})
        with self.assertRaises(NegotiationError):
            arch.receive_frame(bad_ctx, ARCH)
        self.assertEqual(arch.context_sha256, ctx_before)

    def test_tls_binding_must_be_socket_minted(self):
        # BF33-PEER-03: a well-formed loose dict is not a verified channel.
        with self.assertRaises(MtlsChannelError):
            MtlsBinding("TLSv1.3", "ab" * 32, "TLS_AES_256_GCM_SHA384")
        with self.assertRaises(NegotiationError):
            NegotiationSession(parse_l1(CONTRA), "#target", ARCH, WORKER,
                               trust_store=self.store, authenticated_channel=False,
                               tls_binding={"kind": "mtls", "tls_version": "TLSv1.3",
                                            "peer_cert_sha256": "ab" * 32,
                                            "cipher": "TLS_AES_256_GCM_SHA384"})

    def test_accept_policy_wire_types_strict_no_partial_mutation(self):
        arch = self._flag_session(CONTRA)
        arch.propose_spec(self.arch_key)
        pre0 = list(arch._hole().spec.pre)
        post0 = list(arch._hole().spec.post)
        budget0 = dict(arch._hole().budget)
        base = {"target": "#target", "decision": "accept", "revised_pre": None,
                "revised_post": None, "budget_override": None, "clarification": None}
        for mut in ({"revised_pre": "x>=0"},
                    {"budget_override": "Steps<=9"},
                    {"budget_override": [["Steps", "9"]]},
                    {"revised_post": ["OUT >= 0", 123]},
                    {"clarification": 123}):
            frame = _sign(self.arch_key, ARCH, "MSG_ACCEPT_POLICY", {**base, **mut})
            with self.assertRaises(NegotiationError):
                arch.receive_frame(frame, ARCH)
            self.assertEqual(arch._hole().spec.pre, pre0)
            self.assertEqual(arch._hole().spec.post, post0)
            self.assertEqual(arch._hole().budget, budget0)
            self.assertEqual(arch.state, "PROPOSED")
        with self.assertRaises(NegotiationError):
            arch.accept_policy(self.arch_key, "accept", revised_pre="x>=0")
        self.assertEqual(arch._hole().spec.pre, pre0)

    def test_local_type_guards_and_empty_clauses_typed(self):
        s = self._flag_session(GOOD)
        s.propose_spec(self.arch_key)
        post0 = list(s._hole().spec.post)
        budget0 = dict(s._hole().budget)
        with self.assertRaises(NegotiationError):
            s.counter_budget(self.worker_key, 123, {"Steps": "64"})
        with self.assertRaises(NegotiationError):
            s.escalate_uncertain(self.worker_key, "junk", ["a"], "amb")
        self.assertEqual(s.state, "PROPOSED")
        for kwargs in ({"revised_post": [""]}, {"revised_post": ["   "]},
                       {"budget_override": {"Steps": ""}}):
            with self.assertRaises(NegotiationError):
                s.accept_policy(self.arch_key, "accept", **kwargs)
        self.assertEqual(s._hole().spec.post, post0)
        self.assertEqual(s._hole().budget, budget0)

    def test_wire_surrogates_fail_typed(self):
        from axiomc.journal import canonical_json

        def _raw_sign(key, did, kind, payload):
            body = {"kind": kind, "from": did, "payload": payload}
            sig = key.sign(canonical_json(body).encode("utf-8", "surrogatepass"))
            return {**body, "signature": base64.b64encode(sig).decode("ascii")}

        worker = self._flag_session(CONTRA)
        frame = _raw_sign(self.arch_key, ARCH, "MSG_PROPOSE_SPEC", {
            "target": "#target", "context": "\ud800x",
            "context_sha256": "ff" * 32})
        with self.assertRaises(NegotiationError):
            worker.receive_frame(frame, ARCH)
        self.assertEqual(worker.state, "OPEN")
        arch = self._proposed_arch()
        src = "\ud800x"
        frame = _raw_sign(self.worker_key, WORKER, "MSG_COUNTER_BUDGET", {
            "target": "#target",
            "fill_sha256": hashlib.sha256(
                src.encode("utf-8", "surrogatepass")).hexdigest(),
            "fill_source": src, "required_budget": {"Steps": "64"},
            "telemetry": {}})
        with self.assertRaises(NegotiationError):
            arch.receive_frame(frame, WORKER)
        self.assertIsNone(arch.pending_counter)
        self.assertEqual(arch.state, "PROPOSED")
        s = self._flag_session(CONTRA)
        s.propose_spec(self.arch_key)
        with self.assertRaises(NegotiationError):
            s.challenge_spec(self.worker_key, "PRE_POST_CONTRADICTION",
                             witness={"\ud800": 1})

    def test_tls_context_creation_typed_errors(self):
        with self.assertRaises(MtlsChannelError):
            make_server_context("/nonexistent/c.pem", "/nonexistent/k.pem",
                                "/nonexistent/ca.pem")
        with self.assertRaises(MtlsChannelError):
            make_client_context("/nonexistent/c.pem", "/nonexistent/k.pem",
                                "/nonexistent/ca.pem")

    def test_mcp_client_request_timeout_typed(self):
        from axiomc.mcp_client import AxiomMCPClientError
        client = AxiomMCPClient(command=[sys.executable, "-c",
                                         "import time; time.sleep(30)"])
        client.start()
        try:
            with self.assertRaises(AxiomMCPClientError):
                client.request("initialize", {}, timeout=1.0)
        finally:
            client.close()

    def test_escalation_types_shared_local_and_wire(self):
        # R2 items 1-2: one shared helper; blocking_ambiguity must be
        # a non-empty str and finite_options a real list, both paths.
        s = self._flag_session(GOOD)
        s.propose_spec(self.arch_key)
        for bad_amb in (123, ["x"], "", "   ", "\ud800x"):
            with self.assertRaises(NegotiationError):
                s.escalate_uncertain(self.worker_key, {}, ["a"], bad_amb)
            self.assertEqual(s.state, "PROPOSED")
        for bad_opts in ("ab", ("a", "b"), [], [""]):
            with self.assertRaises(NegotiationError):
                s.escalate_uncertain(self.worker_key, {}, bad_opts, "amb")
            self.assertEqual(s.state, "PROPOSED")
        arch = self._proposed_arch()
        for mut in ({"blocking_ambiguity": 123}, {"blocking_ambiguity": ["x"]},
                    {"finite_options": "ab"}):
            payload = {"target": "#target", "question_schema": {},
                       "finite_options": ["a"], "blocking_ambiguity": "amb", **mut}
            frame = _sign(self.worker_key, WORKER, "MSG_ESCALATE_UNCERTAIN", payload)
            with self.assertRaises(NegotiationError):
                arch.receive_frame(frame, WORKER)
            self.assertEqual(arch.state, "PROPOSED")
            self.assertIsNone(arch.escalation)

    def test_tls_context_path_types_typed(self):
        # R2 item 3: None/int/bool PEM paths are MtlsChannelError.
        for args in ((None, None, None), (123, "k", "ca"), (True, "k", "ca")):
            with self.assertRaises(MtlsChannelError):
                make_server_context(*args)
            with self.assertRaises(MtlsChannelError):
                make_client_context(*args)

    def test_mcp_client_timeout_validation_typed(self):
        # R2 item 4: bad timeouts (incl. bool/NaN/inf) typed, no send.
        from axiomc.mcp_client import AxiomMCPClientError
        with AxiomMCPClient() as client:
            client.initialize()
            for bad in ("x", None, True, False, float("nan"), float("inf"), 0, -1):
                with self.assertRaises(AxiomMCPClientError):
                    client.request("tools/list", {}, timeout=bad)
            self.assertTrue(client.list_tools())

    def test_mtls_binding_no_subclass_or_new_forgery(self):
        # R2 item 5: no subclass, no object.__new__ forgery accepted.
        with self.assertRaises(MtlsChannelError):
            type("EvilBinding", (MtlsBinding,), {})
        forged = object.__new__(MtlsBinding)
        object.__setattr__(forged, "tls_version", "TLSv1.3")
        object.__setattr__(forged, "peer_cert_sha256", "ab" * 32)
        object.__setattr__(forged, "cipher", "TLS_AES_256_GCM_SHA384")
        self.assertFalse(validate_binding(forged))
        with self.assertRaises(NegotiationError):
            NegotiationSession(parse_l1(CONTRA), "#target", ARCH, WORKER,
                               trust_store=self.store, authenticated_channel=False,
                               tls_binding=forged)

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
                       if ln.startswith("- [x] **Phase 33 ")]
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
                   "Phase 33 remains PLANNED", "Fase 33 PLANNED",
                   "Fase 33 permanece READY_FOR_REAUDIT",
                   "Phase 33 remains READY_FOR_REAUDIT",
                   "CLOSED_VERIFIED` barred", "CLOSED_VERIFIED` vedado")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} stale/pending claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("4c30ed3b29c379fe2e4a260eaf70d7a9e136939d", _text, _name)
            self.assertIn("verify_peer_binding", _text, _name)
            self.assertIn("mTLS", _text, _name)
            self.assertIn("MCP", _text, _name)
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["STATUS_LINE"])
        self.assertIn("Fase 37 READY_FOR_REAUDIT", _surfaces["GOV"])
        self.assertIn("receive_frame", _surfaces["REPORT"])
        _verdict = read("docs/project/auditoria-fase33/AX-PHASE33-002_VEREDITO_PEER_R2.md")
        self.assertIn("CLOSED_VERIFIED", _verdict)
        self.assertIn("4c30ed3b29c379fe2e4a260eaf70d7a9e136939d", _verdict)


if __name__ == "__main__":
    unittest.main()
