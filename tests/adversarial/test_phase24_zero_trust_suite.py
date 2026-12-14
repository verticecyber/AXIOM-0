"""Phase 24 (AX-PROTO-ZERO-TRUST): mTLS transport, axucan2 Ed25519
capabilities with anti-replay, signed tapes with SMT pre-replay, MCP
sandbox/roles/proof artifacts, and !AXIOM-MSG framing robustness."""
import base64
import hashlib
import io
import ipaddress
import json
import os
import shutil
import socket
import ssl
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.net_swarm import (
    AxiomDistributedSwarmClient,
    AxiomMsgProtocolError,
    AxiomWorkerNodeServer,
    RemoteWorkerRoute,
    encode_axiom_msg,
    p2p_pull_l0,
    p2p_push_l0,
    recv_axiom_msg,
    MSG_DISPATCH_HOLE,
    MSG_ERROR,
    MSG_HELLO,
    MSG_HELLO_ACK,
)
from axiomc.replay import (
    ExecutionTape,
    ReplayError,
    ReplayIntegrityError,
    _compute_tape_merkle_root,
    record_execution,
    replay_execution,
)
from axiomc.registry import AxiomMerkleRegistry, RegistryError
from axiomc.swarm import CallableSwarmWorker
from axiomc.ucan import (
    Caveat,
    UCANReplayGuard,
    UCANSecurityError,
    UCANToken,
    attenuate_ucan,
    enforce_ucan_on_fill,
    mint_root_ucan,
    verify_ucan_chain,
)

ROOT_KEY = b"f24-root-secret"
SIMPLE_SRC = (
    "!AXIOM v0.1 @core\n@node #f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
    "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 1\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
)
MINI_ARCH = """!AXIOM v0.1 @core
?hole #h
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0
@node #app
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0
  BODY:
    %0 = HOLE #h [x]
    RET %0
"""


def _fill_worker(called):
    def _w(hole, sl, delta, attempt):
        called.append(attempt)
        return "@fill #h BY W\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
    return CallableSwarmWorker("W", _w)


def _caveat(**kw):
    base = dict(caps=[], allow=[], deny=[], budget={}, target_holes=["#h"], exp=int(time.time()) + 300)
    base.update(kw)
    return Caveat(**base)


class TestPhase24ZeroTrust(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p24_")
        self.cache = AxiomMerkleCache(cache_dir=os.path.join(self.tmp, "cache"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _client(self, host, port, worker_did="did:worker-1", tls_context=None):
        return AxiomDistributedSwarmClient(
            architect_did="did:arch", root_key=ROOT_KEY,
            routes={"#h": RemoteWorkerRoute(host, port, worker_did)},
            cache=self.cache, tls_context=tls_context,
        )

    # ---- P0-21: authenticated dispatch + mTLS ----------------------------
    def test_dispatch_requires_valid_ucan_before_execution(self):
        called = []
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": _fill_worker(called)}, root_key=ROOT_KEY)
        host, port = srv.start()
        try:
            rep = self._client(host, port).execute_distributed(MINI_ARCH, compile_native=False)
            self.assertTrue(rep.all_holes_resolved)
            self.assertEqual(called, [1])
        finally:
            srv.stop()

        # Garbage token over a raw socket: worker must never run.
        called2 = []
        srv2 = AxiomWorkerNodeServer("did:worker-1", {"#h": _fill_worker(called2)}, root_key=ROOT_KEY)
        host2, port2 = srv2.start()
        try:
            with socket.create_connection((host2, port2), timeout=3.0) as s:
                s.sendall(encode_axiom_msg(MSG_DISPATCH_HOLE, {
                    "hole_name": "#h", "hole_slice_l1": "?hole #h\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n",
                    "attempt": 1, "ucan_token": "axucan2.FORGED",
                }))
                resp = recv_axiom_msg(s)
            self.assertEqual(called2, [])
            self.assertEqual(resp[0], MSG_ERROR)
        finally:
            srv2.stop()

    def test_mtls_required_when_configured(self):
        ca_cert, ca_key, srv_cert, srv_key, cli_cert, cli_key = self._make_pki()
        srv_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        srv_ctx.load_cert_chain(srv_cert, srv_key)
        srv_ctx.verify_mode = ssl.CERT_REQUIRED
        srv_ctx.load_verify_locations(cafile=ca_cert)
        srv_ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        cli_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        cli_ctx.load_verify_locations(cafile=ca_cert)
        cli_ctx.load_cert_chain(cli_cert, cli_key)
        cli_ctx.minimum_version = ssl.TLSVersion.TLSv1_3

        called = []
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": _fill_worker(called)}, root_key=ROOT_KEY, tls_context=srv_ctx)
        host, port = srv.start()
        try:
            # Plaintext client cannot even handshake.
            with self.assertRaises(Exception):
                self._client(host, port).execute_distributed(MINI_ARCH, compile_native=False)
            self.assertEqual(called, [])
            # Mutual TLS + valid UCAN succeeds.
            rep = self._client(host, port, tls_context=cli_ctx).execute_distributed(MINI_ARCH, compile_native=False)
            self.assertTrue(rep.all_holes_resolved)
            self.assertEqual(called, [1])
        finally:
            srv.stop()

    def _make_pki(self):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
        from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

        def _key():
            return rsa.generate_private_key(public_exponent=65537, key_size=2048)

        def _write(name, data):
            path = os.path.join(self.tmp, name)
            with open(path, "wb") as fh:
                fh.write(data)
            return path

        def _name(cn):
            return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])

        now = datetime.now(timezone.utc)
        ca_key = _key()
        ca_cert = (
            x509.CertificateBuilder()
            .subject_name(_name("AXIOM Test CA")).issuer_name(_name("AXIOM Test CA"))
            .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(ca_key, hashes.SHA256())
        )
        ca_path = _write("ca.pem", ca_cert.public_bytes(Encoding.PEM))

        def _leaf(cn, is_server):
            key = _key()
            builder = (
                x509.CertificateBuilder()
                .subject_name(_name(cn)).issuer_name(_name("AXIOM Test CA"))
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=7))
                .add_extension(x509.SubjectAlternativeName([
                    x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                ]), critical=False)
                .add_extension(x509.ExtendedKeyUsage([
                    ExtendedKeyUsageOID.SERVER_AUTH if is_server else ExtendedKeyUsageOID.CLIENT_AUTH,
                ]), critical=False)
            )
            cert = builder.sign(ca_key, hashes.SHA256())
            cpath = _write(f"{cn}.pem", cert.public_bytes(Encoding.PEM))
            kpath = _write(f"{cn}.key.pem", key.private_bytes(Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption()))
            return cpath, kpath

        srv_cert, srv_key = _leaf("localhost", True)
        cli_cert, cli_key = _leaf("axiom-client", False)
        return ca_path, None, srv_cert, srv_key, cli_cert, cli_key

    def test_registry_ops_require_token_when_verifier_configured(self):
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        _, cmetas = reg.publish(SIMPLE_SRC)
        h = cmetas[0].merkle_hash
        srv = AxiomWorkerNodeServer("did:reg-1", {}, registry=reg, root_key=ROOT_KEY)
        host, port = srv.start()
        try:
            with self.assertRaises(RegistryError):
                p2p_pull_l0(host, port, h)
            tok = mint_root_ucan(ROOT_KEY, iss="did:arch", aud="did:reg-1", caveat=_caveat(target_holes=[])).encode_wire()
            blob = p2p_pull_l0(host, port, h, ucan_token=tok)
            self.assertTrue(blob.startswith(b"AX0\x03"))
        finally:
            srv.stop()

    # ---- P0-22/P1-17/P2-09: axucan2 ---------------------------------------
    def test_axucan2_asymmetric_chain_and_replay(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

        def _kp():
            priv = Ed25519PrivateKey.generate()
            seed = priv.private_bytes(Encoding.Raw, __import__("cryptography.hazmat.primitives.serialization", fromlist=["PrivateFormat"]).PrivateFormat.Raw, __import__("cryptography.hazmat.primitives.serialization", fromlist=["NoEncryption"]).NoEncryption())
            pub = base64.b64encode(priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
            return seed, pub

        arch_seed, arch_pub = _kp()
        relay_seed, relay_pub = _kp()
        cav = _caveat(caps=["#C"], allow=["Op"], budget={"Calls": 2}, target_holes=["#h"])
        root_tok = mint_root_ucan(arch_seed, iss="did:arch", aud="did:relay", caveat=cav)
        att_cav = Caveat(caps=["#C"], allow=["Op"], deny=[], budget={"Calls": 1}, target_holes=["#h"], exp=cav.exp)
        child = attenuate_ucan(root_tok, "did:worker", att_cav, signer_key=relay_seed)
        pubs = {"did:arch": arch_pub, "did:relay": relay_pub}
        eff = verify_ucan_chain(UCANToken.decode_wire(child.encode_wire()), None,
                                expected_aud="did:worker", trusted_pubkeys=pubs,
                                replay_guard=UCANReplayGuard())
        self.assertEqual(eff.budget["Calls"], 1)
        # Wrong signer for the step (arch key instead of relay) must fail.
        bad_child = attenuate_ucan(root_tok, "did:worker", att_cav, signer_key=arch_seed)
        with self.assertRaises(UCANSecurityError):
            verify_ucan_chain(UCANToken.decode_wire(bad_child.encode_wire()), None,
                              expected_aud="did:worker", trusted_pubkeys=pubs,
                              replay_guard=UCANReplayGuard())
        # Budget-key escalation: adding a new key the parent lacks fails.
        esc = attenuate_ucan(root_tok, "did:worker",
                             Caveat(caps=["#C"], allow=["Op"], deny=[], budget={"Mem": 999}, target_holes=["#h"], exp=cav.exp),
                             signer_key=relay_seed)
        with self.assertRaises(UCANSecurityError):
            verify_ucan_chain(UCANToken.decode_wire(esc.encode_wire()), None,
                              expected_aud="did:worker", trusted_pubkeys=pubs,
                              replay_guard=UCANReplayGuard())

    def test_ucan_strict_schema_and_enforcement_budgets(self):
        rok = mint_root_ucan(ROOT_KEY, iss="did:a", aud="did:w", caveat=_caveat())
        d = rok.to_dict()
        d_bad = dict(d)
        d_bad["root_caveat"] = dict(d["root_caveat"], exp=True)  # bool-as-int malleability
        with self.assertRaises(UCANSecurityError):
            UCANToken.from_dict(d_bad)
        d_bad2 = dict(d)
        d_bad2["unexpected"] = 1
        with self.assertRaises(UCANSecurityError):
            UCANToken.from_dict(d_bad2)

        prog = parse_l1(
            "!AXIOM v0.1 @core\n@node #h\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=3]\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 100\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        )
        # (hole decl built directly for enforcement checks)
        from axiomc.ast_nodes import FillDecl, HoleDecl, Instruction, SpecBlock
        hole = HoleDecl(name="#h", inputs=[("x", "Int64")], out_type="Int64", budget={"Steps": "<=3"})
        many_calls = FillDecl(hole_name="#h", agent_meta="W", body=[
            Instruction(reg=f"%{i}", op="CALL", args="#local [x]") for i in range(3)
        ] + [Instruction(reg="%z", op="CONST", args="0")], ret_expr="%z")
        cav_calls = Caveat(caps=[], allow=[], deny=[], budget={"Calls": 1}, target_holes=["#h"], exp=int(time.time()) + 60)
        delta = enforce_ucan_on_fill(hole, many_calls, cav_calls)
        self.assertIsNotNone(delta)
        self.assertIn("CALL count (3)", delta)
        cav_steps = Caveat(caps=[], allow=[], deny=[], budget={"Steps": 2}, target_holes=["#h"], exp=int(time.time()) + 60)
        small_fill = FillDecl(hole_name="#h", agent_meta="W", body=[
            Instruction(reg="%0", op="ADD", args="[x, 1]"),
            Instruction(reg="%1", op="ADD [%0, 1]".split()[0], args="[%0, 1]"),
            Instruction(reg="%2", op="ADD", args="[%1, 1]"),
        ], ret_expr="%2")
        delta2 = enforce_ucan_on_fill(hole, small_fill, cav_steps)
        self.assertIsNotNone(delta2)
        self.assertIn("Steps", delta2)

    # ---- P0-23: signed tapes + SMT pre-replay -------------------------------
    def test_replay_signed_tape_and_forgery_rejected(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

        priv = Ed25519PrivateKey.generate()
        seed = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
        pub_b64 = base64.b64encode(priv.public_key().public_bytes(Encoding.Raw, __import__("cryptography.hazmat.primitives.serialization", fromlist=["PublicFormat"]).PublicFormat.Raw)).decode()
        tape = record_execution(SIMPLE_SRC, int_args=[5], cache=self.cache,
                                signing_key=seed, signer_did="did:arch")
        self.assertTrue(tape.signature)
        rep = replay_execution(tape, trusted_pubkeys={"did:arch": pub_b64}, require_signature=True)
        self.assertEqual(rep.status, "VERIFIED_DETERMINISTIC")

        forged = ExecutionTape.from_dict(tape.to_dict())
        forged.expected_outcome = dict(forged.expected_outcome, val=999)
        forged.tape_merkle_root = _compute_tape_merkle_root(
            forged.tape_version, forged.program_l0_hex, forged.node_name, forged.node_merkle_hash,
            forged.int_args, forged.str_arg_b64,
            forged.events[-1].event_hash if forged.events else "0" * 64,
            forged.expected_outcome, forged.expected_boundaries)
        with self.assertRaises(ReplayIntegrityError):
            replay_execution(forged, trusted_pubkeys={"did:arch": pub_b64}, require_signature=True)

        unsigned = record_execution(SIMPLE_SRC, int_args=[5], cache=self.cache)
        with self.assertRaises(ReplayIntegrityError):
            replay_execution(unsigned, require_signature=True)
        with self.assertRaises(ReplayError):
            replay_execution(unsigned, targets=())

    def test_replay_smt_gate_rejects_false_post_program(self):
        # Forge a self-consistent tape around a program SMT would reject:
        # pre-replay SMT must fire even for wasm-only replay.
        from axiomc.ir import encode_l0_v3_binary, compute_node_merkle_hash
        bad_src = (
            "!AXIOM v0.1 @core\n@node #f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 999999\n  BODY:\n    %0 = VAL x\n    RET %0\n"
        )
        prog = parse_l1(bad_src)
        l0_hex = encode_l0_v3_binary(prog).hex()
        nh = compute_node_merkle_hash(prog.nodes[0])
        exp_out = {"tag": 0, "err_code": 0, "val": 5}
        root_h = _compute_tape_merkle_root("0.1", l0_hex, "#f", nh, [5], base64.b64encode(b"").decode(), "0" * 64, exp_out, {})
        forged = ExecutionTape(
            tape_version="0.1", program_l0_hex=l0_hex, node_name="#f", node_merkle_hash=nh,
            int_args=[5], str_arg_b64=base64.b64encode(b"").decode(), events=[],
            expected_outcome=exp_out, expected_boundaries={}, tape_merkle_root=root_h)
        with self.assertRaises(ReplayIntegrityError) as cm:
            replay_execution(forged, targets=("wasm",))
        self.assertIn("SMT", str(cm.exception))

    # ---- P0-24/P0-25: MCP sandbox, roles, proof artifact ---------------------
    def test_mcp_sandbox_roles_and_proof_artifact(self):
        root = os.path.join(self.tmp, "wsroot")
        os.makedirs(os.path.join(root, "sub"))
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp"), workspace_root=root, policy=None)

        def call(name, arguments, **extra_params):
            req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": name, "arguments": arguments, **extra_params}}
            return srv.handle_request(req)["result"]["structuredContent"]

        opened = call("axiom_graph_open", {"source": SIMPLE_SRC})
        self.assertEqual(opened["status"], "OPEN_PROVED")
        wid = opened["workspace_id"]
        # Escape attempt rejected; inside path commits.
        esc = call("axiom_graph_commit", {"workspace_id": wid, "out_ax_path": "../escape.ax"})
        self.assertNotEqual(esc["status"], "COMMITTED")
        ok = call("axiom_graph_commit", {"workspace_id": wid, "out_ax_path": "sub/out.ax"})
        self.assertEqual(ok["status"], "COMMITTED")
        self.assertTrue(os.path.exists(os.path.join(root, "sub", "out.ax")))
        # Re-opening the same workspace id must not clobber.
        dup = call("axiom_graph_open", {"workspace_id": wid, "source": SIMPLE_SRC})
        self.assertEqual(dup["status"], "REJECTED")
        # Proof artifact on axiom_check.
        chk = call("axiom_check", {"source": SIMPLE_SRC})
        self.assertEqual(chk["status"], "PROVED")
        self.assertTrue(chk["proofs"])
        self.assertEqual(chk["proofs"][0]["smt2_sha256"],
                         hashlib.sha256(chk["proofs"][0]["smt2"].encode()).hexdigest())

        # Worker role (pubkeys configured): CONTRACT_CHANGE upsert + pkg_publish denied.
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

        def _kp():
            priv = Ed25519PrivateKey.generate()
            seed = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
            pub = base64.b64encode(priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
            return seed, pub

        arch_seed, arch_pub = _kp()
        work_seed, work_pub = _kp()
        srv2 = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp2"), workspace_root=root,
                              role_pubkeys={"did:arch": arch_pub, "did:work": work_pub},
                              architect_dids={"did:arch"}, policy=None)

        def call2(name, arguments, token=None):
            params = {"name": name, "arguments": arguments}
            if token:
                params["role_token"] = token
            req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
            return srv2.handle_request(req)["result"]["structuredContent"]

        def _role_token(seed, iss, caps):
            cav = Caveat(caps=caps, allow=[], deny=[], budget={}, target_holes=[], exp=int(time.time()) + 300)
            return mint_root_ucan(seed, iss=iss, aud="axiom-mcp-server", caveat=cav).encode_wire()

        opened2 = call2("axiom_graph_open", {"source": SIMPLE_SRC})
        wid2 = opened2["workspace_id"]
        weaken = ("@node #f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
                  "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n")
        # SIMPLE_SRC node is #f with POST absent; weakening to tautology POST is a contract change.
        r_worker = call2("axiom_graph_upsert", {"workspace_id": wid2, "declaration_l1": weaken},
                         token=_role_token(work_seed, "did:work", []))
        self.assertEqual(r_worker["status"], "REJECTED")
        r_arch = call2("axiom_graph_upsert", {"workspace_id": wid2, "declaration_l1": weaken},
                       token=_role_token(arch_seed, "did:arch", ["architect"]))
        self.assertNotEqual(r_arch["status"], "REJECTED")
        r_pub = call2("axiom_pkg_publish", {"source": SIMPLE_SRC, "registry_dir": os.path.join(self.tmp, "regx")},
                      token=_role_token(work_seed, "did:work", []))
        self.assertNotEqual(r_pub["status"], "PUBLISHED")

    # ---- P0-25 round 2: self-promotion must not grant architect ------------
    @staticmethod
    def _ed25519_kp():
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

        priv = Ed25519PrivateKey.generate()
        seed = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
        pub = base64.b64encode(priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
        return seed, pub

    def _role_server(self, architect_dids):
        arch_seed, arch_pub = self._ed25519_kp()
        work_seed, work_pub = self._ed25519_kp()
        srv = AxiomMCPServer(
            cache_dir=os.path.join(self.tmp, f"mcp_role_{len(architect_dids or ())}_{id(self) % 99999}"),
            workspace_root=self.tmp,
            role_pubkeys={"did:arch": arch_pub, "did:work": work_pub},
            architect_dids=architect_dids, policy=None)
        return srv, arch_seed, work_seed

    @staticmethod
    def _mcp_call(srv, name, arguments, token=None):
        params = {"name": name, "arguments": arguments}
        if token:
            params["role_token"] = token
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
        return srv.handle_request(req)["result"]["structuredContent"]

    @staticmethod
    def _role_token(seed, iss, caps):
        cav = Caveat(caps=caps, allow=[], deny=[], budget={}, target_holes=[], exp=int(time.time()) + 300)
        return mint_root_ucan(seed, iss=iss, aud="axiom-mcp-server", caveat=cav).encode_wire()

    _WEAKEN_DECL = (
        "@node #f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
        "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
    )

    def test_mcp_worker_self_promotion_rejected_both_paths(self):
        srv, arch_seed, work_seed = self._role_server({"did:arch"})
        opened = self._mcp_call(srv, "axiom_graph_open", {"source": SIMPLE_SRC},
                                token=self._role_token(arch_seed, "did:arch", ["architect"]))
        wid = opened["workspace_id"]
        forged = self._role_token(work_seed, "did:work", ["architect"])
        r_up = self._mcp_call(srv, "axiom_graph_upsert",
                              {"workspace_id": wid, "declaration_l1": self._WEAKEN_DECL}, token=forged)
        self.assertEqual(r_up["status"], "REJECTED")
        r_pub = self._mcp_call(srv, "axiom_pkg_publish",
                               {"source": SIMPLE_SRC, "registry_dir": os.path.join(self.tmp, "regx")}, token=forged)
        self.assertNotEqual(r_pub["status"], "PUBLISHED")
        # Legit architect (configured DID) still applies the same upsert.
        r_ok = self._mcp_call(srv, "axiom_graph_upsert",
                              {"workspace_id": wid, "declaration_l1": self._WEAKEN_DECL},
                              token=self._role_token(arch_seed, "did:arch", ["architect"]))
        self.assertNotEqual(r_ok["status"], "REJECTED")

    def test_mcp_architect_role_fail_closed_without_configured_dids(self):
        srv, arch_seed, _work_seed = self._role_server(None)
        opened = self._mcp_call(srv, "axiom_graph_open", {"source": SIMPLE_SRC})
        wid = opened["workspace_id"]
        arch_tok = self._role_token(arch_seed, "did:arch", ["architect"])
        r_up = self._mcp_call(srv, "axiom_graph_upsert",
                              {"workspace_id": wid, "declaration_l1": self._WEAKEN_DECL}, token=arch_tok)
        self.assertEqual(r_up["status"], "REJECTED")
        r_pub = self._mcp_call(srv, "axiom_pkg_publish",
                               {"source": SIMPLE_SRC, "registry_dir": os.path.join(self.tmp, "regy")}, token=arch_tok)
        self.assertNotEqual(r_pub["status"], "PUBLISHED")

    def test_mcp_unconfigured_issuer_token_rejected(self):
        srv, _arch_seed, _work_seed = self._role_server({"did:arch"})
        opened = self._mcp_call(srv, "axiom_graph_open", {"source": SIMPLE_SRC})
        wid = opened["workspace_id"]
        mallory_seed, _mallory_pub = self._ed25519_kp()
        forged = self._role_token(mallory_seed, "did:mallory", ["architect"])
        r_up = self._mcp_call(srv, "axiom_graph_upsert",
                              {"workspace_id": wid, "declaration_l1": self._WEAKEN_DECL}, token=forged)
        self.assertEqual(r_up["status"], "REJECTED")
        r_pub = self._mcp_call(srv, "axiom_pkg_publish",
                               {"source": SIMPLE_SRC, "registry_dir": os.path.join(self.tmp, "regz")}, token=forged)
        self.assertNotEqual(r_pub["status"], "PUBLISHED")

    # ---- P1-18/P2-10: framing robustness + rate limit + echo validation ------
    def test_framing_malformed_payload_gets_error_response(self):
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": _fill_worker([])}, root_key=ROOT_KEY)
        host, port = srv.start()
        try:
            with socket.create_connection((host, port), timeout=3.0) as s:
                s.sendall(encode_axiom_msg(MSG_DISPATCH_HOLE, {"bogus": 1}))
                resp = recv_axiom_msg(s)
                self.assertIsNotNone(resp)
                self.assertEqual(resp[0], MSG_ERROR)
        finally:
            srv.stop()

    def test_rate_limit_and_slowloris_timeout(self):
        called = []
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": _fill_worker(called)},
                                    root_key=ROOT_KEY, rate_limit_per_min=3, conn_timeout=0.5)
        host, port = srv.start()
        try:
            # Slowloris: partial header held open must be timed out.
            slow = socket.create_connection((host, port), timeout=3.0)
            slow.sendall(b"AXM1\x10\x00")
            time.sleep(1.2)
            slow.settimeout(2.0)
            try:
                data = slow.recv(64)
                self.assertEqual(data, b"")
            except (ConnectionResetError, BrokenPipeError):
                pass
            slow.close()
            # Rate limit: 5 rapid dispatches, at most 3 executions.
            with socket.create_connection((host, port), timeout=5.0) as s:
                for i in range(5):
                    tok = mint_root_ucan(ROOT_KEY, iss="did:arch", aud="did:worker-1",
                                         caveat=_caveat()).encode_wire()
                    s.sendall(encode_axiom_msg(MSG_DISPATCH_HOLE, {
                        "hole_name": "#h",
                        "hole_slice_l1": "?hole #h\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n",
                        "attempt": i + 1, "ucan_token": tok,
                    }, stream_id=i + 1))
                    resp = recv_axiom_msg(s)
                    self.assertIsNotNone(resp)
            self.assertLessEqual(len(called), 3)
        finally:
            srv.stop()

    def test_client_validates_response_echo(self):
        # Fake server that echoes the wrong attempt/hole: client must refuse.
        bind_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        bind_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        bind_sock.bind(("127.0.0.1", 0))
        bind_sock.listen(1)
        port = bind_sock.getsockname()[1]

        def fake_server():
            conn, _ = bind_sock.accept()
            with conn:
                msg = recv_axiom_msg(conn)
                conn.sendall(encode_axiom_msg(MSG_HELLO_ACK, {"node_did": "did:worker-1"}, stream_id=msg[1]))
                msg = recv_axiom_msg(conn)
                conn.sendall(encode_axiom_msg(0x11, {
                    "hole_name": "#wrong", "worker_did": "did:worker-1", "agent_id": "W",
                    "attempt": 999, "fill_l1": "@fill #h BY W\n  BODY:\n    %0 = CONST 1\n    RET %0\n",
                    "ucan_token": "garbage",
                }, stream_id=msg[1]))
                time.sleep(0.2)
            bind_sock.close()

        th = threading.Thread(target=fake_server, daemon=True)
        th.start()
        with self.assertRaises(AxiomMsgProtocolError):
            self._client("127.0.0.1", port).execute_distributed(MINI_ARCH, compile_native=False)
        th.join(timeout=3.0)


if __name__ == "__main__":
    unittest.main()
