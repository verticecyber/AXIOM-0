"""
Distributed Multi-Node Swarm Protocol (`!AXIOM-MSG v0.1` — `axiomc/net_swarm.py` — Phase 11 v0.11.0).

Implements real TCP/stream-framed network transport (`AXM1` magic + msg_type + flags +
stream_id + uint32 payload_len + 32-byte SHA-256 checksum) connecting:
  - `AxiomWorkerNodeServer`: Concurrent remote Worker daemon & P2P L0 registry peer.
  - `AxiomDistributedSwarmClient`: Zero-Trust Architect node proving its own `@node`
    modularly via Assume-Guarantee SMT, minting & attenuating UCAN/Macaroon capability
    tokens per remote Worker, verifying UCAN chains + Static Boundaries + Formal SMT
    over the network, and fusing verified `@fills` into a native Zero-GC C11 binary.
"""
import base64
import copy
from dataclasses import dataclass
import hashlib
import json
import socket
import socketserver
import ssl
import struct
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

from .tiers import AssuranceKind, VerdictStatus
from .ast_nodes import FillDecl, ProgramAST
from .gbnf_gen import generate_scoped_gbnf
from .ir import compute_fill_merkle_hash, compute_node_merkle_hash
from .lexer_parser import parse_l1
from .merkle_cache import AxiomMerkleCache, BuildArtifact
from .registry import AxiomMerkleRegistry, RegistryError
from .smt_verifier import is_accepted_verdict, verify_node_smt
from .static_analyzer import analyze_node_static, analyze_program_static, compute_taint_summaries, synthesize_filled_hole_node
from .swarm import (
    HoleAttemptRecord, HoleResolutionResult, SwarmExecutionReport, SwarmWorker,
    _parse_single_fill, extract_minimal_hole_slice_l1, format_swarm_receipt,
)
from .ucan import (
    Caveat, UCANReplayGuard, UCANSecurityError, UCANToken, attenuate_ucan,
    build_hole_caveat, enforce_ucan_on_fill, mint_root_ucan, verify_ucan_chain,
)

AXM_MAGIC = b"AXM1"
AXM_HDR_STRUCT = struct.Struct(">4sBBHI32s")  # 44-byte deterministic wire header
AXM_MAX_PAYLOAD = 16 * 1024 * 1024

MSG_HELLO = 0x01
MSG_HELLO_ACK = 0x02
MSG_DISPATCH_HOLE = 0x10
MSG_SUBMIT_FILL = 0x11
MSG_DELTA_REJECT = 0x12
MSG_FILL_ACCEPTED = 0x13
MSG_REGISTRY_PUSH = 0x20
MSG_REGISTRY_PULL = 0x21
MSG_REGISTRY_DATA = 0x22
# Phase 32 (AX-NEGOTIATE): typed negotiation frames over the same channel.
MSG_PROPOSE_SPEC = 0x30
MSG_CHALLENGE_SPEC = 0x31
MSG_COUNTER_BUDGET = 0x32
MSG_ESCALATE_UNCERTAIN = 0x33
MSG_ACCEPT_POLICY = 0x34
MSG_ERROR = 0x7F


class AxiomMsgProtocolError(ValueError):
    pass


def encode_axiom_msg(msg_type: int, payload: Dict, stream_id: int = 1, flags: int = 0) -> bytes:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(body) > AXM_MAX_PAYLOAD:
        raise AxiomMsgProtocolError(f"!AXIOM-MSG payload exceeds 16MB cap ({len(body)} B)")
    digest = hashlib.sha256(body).digest()
    hdr = AXM_HDR_STRUCT.pack(AXM_MAGIC, msg_type & 0xFF, flags & 0xFF, stream_id & 0xFFFF, len(body), digest)
    return hdr + body


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            if len(buf) == 0:
                return b""
            raise AxiomMsgProtocolError(f"Truncated !AXIOM-MSG frame (expected {n} B, got {len(buf)} B)")
        buf.extend(chunk)
    return bytes(buf)


def recv_axiom_msg(sock: socket.socket) -> Optional[Tuple[int, int, Dict]]:
    hdr_bytes = _recv_exact(sock, AXM_HDR_STRUCT.size)
    if not hdr_bytes:
        return None
    magic, msg_type, _flags, stream_id, length, expected_sha = AXM_HDR_STRUCT.unpack(hdr_bytes)
    if magic != AXM_MAGIC:
        raise AxiomMsgProtocolError(f"Invalid !AXIOM-MSG magic header: {magic!r}")
    if length > AXM_MAX_PAYLOAD:
        raise AxiomMsgProtocolError(f"!AXIOM-MSG length {length} exceeds maximum")
    body = _recv_exact(sock, length) if length > 0 else b"{}"
    actual_sha = hashlib.sha256(body).digest()
    if actual_sha != expected_sha:
        raise AxiomMsgProtocolError("!AXIOM-MSG SHA-256 payload integrity mismatch (corrupted network frame)")
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception as exc:
        raise AxiomMsgProtocolError(f"Malformed !AXIOM-MSG JSON payload: {exc}")
    return msg_type, stream_id, payload


class _ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    _conn_sem = None

    def process_request(self, request, client_address):
        # Phase 24 (P1-18): bounded connection pool — excess connections
        # are refused immediately instead of spawning unbounded threads.
        if self._conn_sem is not None and not self._conn_sem.acquire(blocking=False):
            try:
                request.close()
            except OSError:
                pass
            return
        super().process_request(request, client_address)

    def finish_request(self, request, client_address):
        try:
            super().finish_request(request, client_address)
        finally:
            if self._conn_sem is not None:
                self._conn_sem.release()


class AxiomWorkerNodeServer:
    """Networked AXIOM-0 Swarm Worker & P2P Registry Peer speaking `!AXIOM-MSG v0.1`."""

    def __init__(
        self,
        node_did: str,
        workers: Dict[str, SwarmWorker],
        default_worker: Optional[SwarmWorker] = None,
        registry: Optional[AxiomMerkleRegistry] = None,
        token_tamper_hook: Optional[Callable[[str, int, str], str]] = None,
        host: str = "127.0.0.1",
        port: int = 0,
        root_key: Optional[bytes] = None,
        trusted_pubkeys: Optional[Dict[str, object]] = None,
        tls_context=None,
        conn_timeout: float = 10.0,
        max_connections: int = 32,
        rate_limit_per_min: Optional[int] = 120,
    ):
        self.node_did = node_did
        self.workers = workers
        self.default_worker = default_worker
        self.registry = registry
        self.token_tamper_hook = token_tamper_hook
        self.root_key = root_key
        self.trusted_pubkeys = trusted_pubkeys
        self.tls_context = tls_context
        self.conn_timeout = float(conn_timeout)
        self.rate_limit_per_min = rate_limit_per_min
        self._replay_guard = UCANReplayGuard()
        self.messages_handled = 0
        self._lock = threading.Lock()
        outer = self

        class _ConnHandler(socketserver.BaseRequestHandler):
            def handle(self):
                # Phase 26 TLS hygiene: socketserver shutdown closes the
                # ORIGINAL raw request, not the SSLSocket we wrapped into
                # self.request — close it explicitly here so no socket is
                # left for GC finalization (ResourceWarning).
                try:
                    self._handle_inner()
                finally:
                    if outer.tls_context is not None:
                        try:
                            self.request.close()
                        except Exception:
                            pass

            def _handle_inner(self):
                if outer.tls_context is not None:
                    _raw_req = self.request
                    _ssock = None
                    try:
                        _ssock = outer.tls_context.wrap_socket(_raw_req, server_side=True, do_handshake_on_connect=False)
                        _ssock.do_handshake()
                        self.request = _ssock
                    except (ssl.SSLError, OSError):
                        # Phase 26 TLS hygiene: close whichever socket object
                        # exists so no SSLSocket is left to GC-finalization.
                        for _s in (_ssock, _raw_req):
                            if _s is not None:
                                try:
                                    _s.close()
                                except Exception:
                                    pass
                        return
                try:
                    self.request.settimeout(outer.conn_timeout)
                except OSError:
                    return
                dispatch_times: List[float] = []
                while True:
                    try:
                        msg = recv_axiom_msg(self.request)
                    except (AxiomMsgProtocolError, OSError, ssl.SSLError):
                        break
                    if msg is None:
                        break
                    mtype, sid, payload = msg
                    with outer._lock:
                        outer.messages_handled += 1
                    try:
                        if mtype == MSG_HELLO:
                            self.request.sendall(encode_axiom_msg(MSG_HELLO_ACK, {
                                "node_did": outer.node_did,
                                "protocol": "!AXIOM-MSG/0.1",
                                "holes_supported": sorted(outer.workers.keys()),
                            }, stream_id=sid))
                        elif mtype == MSG_DISPATCH_HOLE:
                            # Phase 24 (P0-21/P2-10): rate-limit, then UCAN
                            # verification BEFORE any worker execution.
                            if outer.rate_limit_per_min:
                                _now = time.monotonic()
                                dispatch_times[:] = [t for t in dispatch_times if _now - t < 60.0]
                                if len(dispatch_times) >= int(outer.rate_limit_per_min):
                                    self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": "RATE_LIMITED: dispatch rate exceeded"}, stream_id=sid))
                                    continue
                                dispatch_times.append(_now)
                            _auth_err = outer._verify_dispatch_token(payload)
                            if _auth_err is not None:
                                self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": _auth_err}, stream_id=sid))
                                continue
                            h_name = payload["hole_name"]
                            h_slice = payload["hole_slice_l1"]
                            attempt = int(payload["attempt"])
                            delta_fb = payload.get("delta_feedback")
                            ucan_wire = payload["ucan_token"]

                            tmp_prog = parse_l1(f"!AXIOM v0.1 @verified\n{h_slice}\n")
                            hole_decl = tmp_prog.holes[0]
                            w = outer.workers.get(h_name) or outer.default_worker
                            if w is None:
                                self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": f"No worker for {h_name}"}, stream_id=sid))
                                continue

                            fill_l1 = w.synthesize_fill(hole_decl, h_slice, delta_fb, attempt)
                            out_ucan = outer.token_tamper_hook(h_name, attempt, ucan_wire) if outer.token_tamper_hook else ucan_wire
                            self.request.sendall(encode_axiom_msg(MSG_SUBMIT_FILL, {
                                "hole_name": h_name,
                                "worker_did": outer.node_did,
                                "agent_id": w.agent_id,
                                "attempt": attempt,
                                "fill_l1": fill_l1,
                                "ucan_token": out_ucan,
                            }, stream_id=sid))
                        elif mtype in (MSG_DELTA_REJECT, MSG_FILL_ACCEPTED):
                            if mtype == MSG_FILL_ACCEPTED:
                                break
                        elif mtype == MSG_REGISTRY_PUSH and outer.registry is not None:
                            _auth_err = outer._verify_registry_token(payload)
                            if _auth_err is not None:
                                self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": _auth_err}, stream_id=sid))
                                continue
                            try:
                                blob = base64.b64decode(payload["l0_b64"])
                                pmeta, cmetas = outer.registry.ingest_verified_l0_bytes(blob)
                                self.request.sendall(encode_axiom_msg(MSG_REGISTRY_DATA, {
                                    "status": "STORED",
                                    "package_id": pmeta.package_id,
                                    "capsules": [c.merkle_hash for c in cmetas],
                                }, stream_id=sid))
                            except RegistryError as exc:
                                self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": str(exc)}, stream_id=sid))
                        elif mtype == MSG_REGISTRY_PULL and outer.registry is not None:
                            _auth_err = outer._verify_registry_token(payload)
                            if _auth_err is not None:
                                self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": _auth_err}, stream_id=sid))
                                continue
                            ref = payload["merkle_ref"]
                            try:
                                blob = (
                                    outer.registry.fetch_capsule_l0_bytes(ref)
                                    if ref.startswith("#h3_")
                                    else outer.registry.fetch_package_l0_bytes(ref)
                                )
                                self.request.sendall(encode_axiom_msg(MSG_REGISTRY_DATA, {
                                    "status": "OK",
                                    "merkle_ref": ref,
                                    "l0_b64": base64.b64encode(blob).decode("ascii"),
                                }, stream_id=sid))
                            except RegistryError as exc:
                                self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": str(exc)}, stream_id=sid))
                        elif mtype in (MSG_REGISTRY_PUSH, MSG_REGISTRY_PULL):
                            self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": "Registry not configured on this worker"}, stream_id=sid))
                        else:
                            self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": f"Unhandled msg_type 0x{mtype:02x}"}, stream_id=sid))
                    except (KeyError, TypeError, ValueError, UCANSecurityError) as exc:
                        try:
                            self.request.sendall(encode_axiom_msg(MSG_ERROR, {"error": f"MALFORMED_MESSAGE: {exc}"}, stream_id=sid))
                        except OSError:
                            break


        self._server = _ReusableThreadingTCPServer((host, port), _ConnHandler)
        self._server._conn_sem = threading.BoundedSemaphore(max(1, int(max_connections)))
        self._thread: Optional[threading.Thread] = None

    @property
    def endpoint(self) -> Tuple[str, int]:
        h, p = self._server.server_address[:2]
        return str(h), int(p)

    def _verify_dispatch_token(self, payload) -> Optional[str]:
        """Phase 24 (P0-21): authenticate a DISPATCH before any execution.

        Fail-closed: without a configured verifier (root_key shim or
        trusted pubkeys) every dispatch is refused. With one, the chain
        must verify for this node's audience, unexpired, unconsumed,
        and scoped to the requested hole.
        """
        tok_wire = payload.get("ucan_token") if isinstance(payload, dict) else None
        if not tok_wire:
            return "DISPATCH_REFUSED: missing ucan_token (fail-closed)"
        if self.root_key is None and not self.trusted_pubkeys:
            return "DISPATCH_REFUSED: no UCAN verifier configured on worker (fail-closed)"
        try:
            tok = UCANToken.decode_wire(tok_wire)
            eff = verify_ucan_chain(
                tok, self.root_key, expected_aud=self.node_did,
                trusted_pubkeys=self.trusted_pubkeys, replay_guard=self._replay_guard,
            )
        except UCANSecurityError as exc:
            return f"DISPATCH_REFUSED: UCAN verification failed: {exc}"
        hole_name = payload.get("hole_name", "")
        if hole_name not in eff.target_holes:
            return f"DISPATCH_REFUSED: token scope {eff.target_holes} does not authorize hole '{hole_name}'"
        return None

    def _verify_registry_token(self, payload) -> Optional[str]:
        """Registry peer ops: when a verifier is configured, a valid UCAN
        for this node is required; without one this is the documented
        loopback dev mode (no auth) — dispatch above stays fail-closed
        regardless."""
        if self.root_key is None and not self.trusted_pubkeys:
            return None
        tok_wire = payload.get("ucan_token") if isinstance(payload, dict) else None
        if not tok_wire:
            return "REGISTRY_REFUSED: missing ucan_token"
        try:
            tok = UCANToken.decode_wire(tok_wire)
            verify_ucan_chain(
                tok, self.root_key, expected_aud=self.node_did,
                trusted_pubkeys=self.trusted_pubkeys, replay_guard=self._replay_guard,
            )
        except UCANSecurityError as exc:
            return f"REGISTRY_REFUSED: UCAN verification failed: {exc}"
        return None

    def start(self) -> Tuple[str, int]:
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.endpoint

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        if self._thread:
            self._thread.join(timeout=2.0)


@dataclass
class RemoteWorkerRoute:
    host: str
    port: int
    worker_did: str
    attenuated_caveat: Optional[Caveat] = None


def _wrap_tls_client(tls_context, raw_sock, hostname: str):
    """Wrap a client socket with explicit handshake + cleanup on failure
    (Phase 26 TLS hygiene: no SSLSocket left for GC finalization)."""
    if tls_context is None:
        return raw_sock
    ssock = None
    try:
        ssock = tls_context.wrap_socket(raw_sock, server_hostname=hostname, do_handshake_on_connect=False)
        ssock.do_handshake()
        return ssock
    except Exception:
        for _s in (ssock, raw_sock):
            if _s is not None:
                try:
                    _s.close()
                except Exception:
                    pass
        raise


def p2p_push_l0(host: str, port: int, l0_blob: bytes, ucan_token: Optional[str] = None, tls_context=None) -> Dict:
    _raw = socket.create_connection((host, port), timeout=5.0)
    sock = _wrap_tls_client(tls_context, _raw, host)
    with sock:
        _push_payload: Dict = {"l0_b64": base64.b64encode(l0_blob).decode("ascii")}
        if ucan_token:
            _push_payload["ucan_token"] = ucan_token
        sock.sendall(encode_axiom_msg(MSG_REGISTRY_PUSH, _push_payload))
        resp = recv_axiom_msg(sock)
        if resp is None or resp[0] == MSG_ERROR:
            raise RegistryError(f"P2P push failed: {resp}")
        return resp[2]


def p2p_pull_l0(host: str, port: int, merkle_ref: str, ucan_token: Optional[str] = None, tls_context=None) -> bytes:
    _raw = socket.create_connection((host, port), timeout=5.0)
    sock = _wrap_tls_client(tls_context, _raw, host)
    with sock:
        _pull_payload: Dict = {"merkle_ref": merkle_ref}
        if ucan_token:
            _pull_payload["ucan_token"] = ucan_token
        sock.sendall(encode_axiom_msg(MSG_REGISTRY_PULL, _pull_payload))
        resp = recv_axiom_msg(sock)
        if resp is None or resp[0] != MSG_REGISTRY_DATA:
            raise RegistryError(f"P2P pull failed for {merkle_ref}: {resp}")
        return base64.b64decode(resp[2]["l0_b64"])


class AxiomDistributedSwarmClient:
    """Distributed Zero-Trust Architect Node orchestrating remote Workers over `!AXIOM-MSG v0.1`."""

    def __init__(
        self,
        architect_did: str,
        root_key: bytes,
        routes: Dict[str, RemoteWorkerRoute],
        max_attempts: int = 3,
        cache: Optional[AxiomMerkleCache] = None,
        policy=None,
        tls_context=None,
    ):
        self.policy = policy
        self.architect_did = architect_did
        self.root_key = root_key
        self.routes = routes
        self.max_attempts = max_attempts
        self.cache = cache or AxiomMerkleCache()
        self.tls_context = tls_context
        self.wire_frames_sent = 0
        self.wire_frames_received = 0
        self.ucan_attacks_blocked = 0

    def execute_distributed(self, src_or_ast, compile_native: bool = True) -> SwarmExecutionReport:
        t_start = time.perf_counter()
        base_prog = parse_l1(src_or_ast) if isinstance(src_or_ast, str) else copy.deepcopy(src_or_ast)

        st_errs = analyze_program_static(base_prog, policy=self.policy)
        if st_errs:
            raise ValueError("Architect Blueprint Static Failure:\n" + "\n".join(st_errs))

        hole_map = {h.name: h for h in base_prog.holes}
        cap_map = {c.name: c for c in base_prog.caps}
        infer_map = {inf.name: inf for inf in base_prog.infers}
        type_map = {t.name: t for t in base_prog.types}
        node_map = {n.name: n for n in base_prog.nodes}
        extern_map = {e.name: e for e in base_prog.externs}
        already_filled = {fl.hole_name: fl for fl in base_prog.fills}

        _arch_results = []
        for n in base_prog.nodes:
            res = verify_node_smt(
                n, holes_by_name=hole_map, types_by_name=type_map,
                nodes_by_name=node_map, target_kind="@node", profile=base_prog.profile,
            )
            _arch_results.append(res)
            if not is_accepted_verdict(res.status):
                raise ValueError(f"Architect Blueprint SMT Failure:\n{res.delta_report}")
        from .smt_verifier import aggregate_verdict as _agg_arch_net
        _arch_status, _arch_kind = _agg_arch_net(_arch_results) if _arch_results else (VerdictStatus.PARTIAL_REJECTED, AssuranceKind.FORMAL)

        open_holes = [h for h in base_prog.holes if h.name not in already_filled]
        resolutions: Dict[str, HoleResolutionResult] = {}

        for h in open_holes:
            route = self.routes.get(h.name)
            if route is None:
                raise ValueError(f"No distributed `!AXIOM-MSG` route configured for ?hole '{h.name}'")

            slice_l1 = extract_minimal_hole_slice_l1(base_prog, h)
            scoped_gbnf = generate_scoped_gbnf(base_prog, target_name=h.name, policy=self.policy)

            base_caveat = build_hole_caveat(h, cap_map, ttl_sec=300)
            res_rec = HoleResolutionResult(hole_name=h.name, resolved=False)

            _raw_sock = socket.create_connection((route.host, route.port), timeout=5.0)
            sock = _wrap_tls_client(self.tls_context, _raw_sock, route.host)
            with sock:
                sock.sendall(encode_axiom_msg(MSG_HELLO, {"architect_did": self.architect_did, "protocol": "!AXIOM-MSG/0.1"}))
                self.wire_frames_sent += 1
                ack = recv_axiom_msg(sock)
                self.wire_frames_received += 1
                if ack is None or ack[0] != MSG_HELLO_ACK:
                    raise AxiomMsgProtocolError(f"Expected HELLO_ACK from {route.host}:{route.port}, got {ack}")

                delta_fb: Optional[str] = None
                for attempt in range(1, self.max_attempts + 1):
                    t_att = time.perf_counter()
                    # Phase 24: fresh single-use token per attempt (the
                    # worker consumes the jti at dispatch; replays die).
                    if route.attenuated_caveat is not None:
                        relay_tok = mint_root_ucan(self.root_key, iss=self.architect_did, aud=f"{self.architect_did}:delegator", caveat=base_caveat)
                        worker_tok = attenuate_ucan(relay_tok, delegated_aud=route.worker_did, restriction=route.attenuated_caveat, signer_key=self.root_key)
                    else:
                        worker_tok = mint_root_ucan(self.root_key, iss=self.architect_did, aud=route.worker_did, caveat=base_caveat)
                    ucan_wire = worker_tok.encode_wire()
                    sock.sendall(encode_axiom_msg(MSG_DISPATCH_HOLE, {
                        "hole_name": h.name,
                        "hole_slice_l1": slice_l1,
                        "scoped_gbnf": scoped_gbnf,
                        "ucan_token": ucan_wire,
                        "attempt": attempt,
                        "delta_feedback": delta_fb,
                    }, stream_id=attempt))
                    self.wire_frames_sent += 1

                    reply = recv_axiom_msg(sock)
                    self.wire_frames_received += 1
                    if reply is None or reply[0] != MSG_SUBMIT_FILL:
                        raise AxiomMsgProtocolError(f"Expected SUBMIT_FILL for {h.name}, got {reply}")

                    sub = reply[2]
                    if reply[1] != attempt or sub.get("hole_name") != h.name or sub.get("attempt") != attempt:
                        raise AxiomMsgProtocolError(f"Response echo mismatch for {h.name}: stream={reply[1]} attempt={sub.get('attempt')} hole={sub.get('hole_name')}")
                    agent_id = sub.get("agent_id", route.worker_did)

                    # Gate 0: Cryptographic UCAN / Macaroon Chain Verification
                    try:
                        presented_tok = UCANToken.decode_wire(sub["ucan_token"])
                        # Crypto-only echo check: the worker already consumed
                        # the jti at dispatch (replay guard lives there).
                        eff_caveat = verify_ucan_chain(presented_tok, self.root_key, expected_aud=route.worker_did, replay_guard=False)
                    except UCANSecurityError as uexc:
                        dt = (time.perf_counter() - t_att) * 1000.0
                        self.ucan_attacks_blocked += 1
                        delta_fb = (
                            f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   ?hole {h.name}\n"
                            f"STAGE:    UCAN_MACAROON_CRYPTO_CHECK\nVIOLATED: {uexc}"
                        )
                        res_rec.attempts.append(HoleAttemptRecord(attempt, agent_id, VerdictStatus.REJECTED, "UCAN_MACAROON_CRYPTO_CHECK", dt, delta_fb))
                        sock.sendall(encode_axiom_msg(MSG_DELTA_REJECT, {"hole_name": h.name, "delta": delta_fb}, stream_id=attempt))
                        self.wire_frames_sent += 1
                        continue

                    # Gate 1: LL(1) Syntax Check
                    cand_fill, syn_delta = _parse_single_fill(sub["fill_l1"], h.name)
                    if syn_delta is not None or cand_fill is None:
                        dt = (time.perf_counter() - t_att) * 1000.0
                        delta_fb = syn_delta
                        res_rec.attempts.append(HoleAttemptRecord(attempt, agent_id, VerdictStatus.REJECTED, "LL1_SYNTAX_CHECK", dt, syn_delta))
                        sock.sendall(encode_axiom_msg(MSG_DELTA_REJECT, {"hole_name": h.name, "delta": delta_fb}, stream_id=attempt))
                        self.wire_frames_sent += 1
                        continue

                    # Gate 2: Attenuated UCAN Capability Enforcement on `@fill` body
                    ucan_delta = enforce_ucan_on_fill(h, cand_fill, eff_caveat, extern_map=extern_map)
                    if ucan_delta is not None:
                        dt = (time.perf_counter() - t_att) * 1000.0
                        self.ucan_attacks_blocked += 1
                        delta_fb = ucan_delta
                        res_rec.attempts.append(HoleAttemptRecord(attempt, cand_fill.agent_meta, VerdictStatus.REJECTED, "UCAN_CAPABILITY_ATTENUATION_CHECK", dt, ucan_delta))
                        sock.sendall(encode_axiom_msg(MSG_DELTA_REJECT, {"hole_name": h.name, "delta": delta_fb}, stream_id=attempt))
                        self.wire_frames_sent += 1
                        continue

                    # Gate 3: Zero-Trust Static Boundary Check
                    synth_node = synthesize_filled_hole_node(h, cand_fill)
                    st_fill_errs = analyze_node_static(
                        synth_node, cap_map, infer_map, hole_map, already_filled,
                        type_map=type_map, node_map=node_map, extern_map=extern_map,
                        target_kind=f"@fill({cand_fill.agent_meta})", profile=base_prog.profile,
                        policy=self.policy,
                        return_taint=compute_taint_summaries(base_prog, policy=self.policy)[0],
                        hole_taint=compute_taint_summaries(base_prog, policy=self.policy)[1],
                        return_meta=compute_taint_summaries(base_prog, policy=self.policy)[2],
                        hole_meta=compute_taint_summaries(base_prog, policy=self.policy)[3],
                    )
                    if st_fill_errs:
                        dt = (time.perf_counter() - t_att) * 1000.0
                        joined = "\n".join(st_fill_errs)
                        stg = "CAPABILITY_OR_TAINT_CHECK"
                        for ln in joined.splitlines():
                            if ln.startswith("STAGE:"):
                                stg = ln.split(":", 1)[1].strip(); break
                        delta_fb = joined
                        res_rec.attempts.append(HoleAttemptRecord(attempt, cand_fill.agent_meta, VerdictStatus.REJECTED, stg, dt, joined))
                        sock.sendall(encode_axiom_msg(MSG_DELTA_REJECT, {"hole_name": h.name, "delta": delta_fb}, stream_id=attempt))
                        self.wire_frames_sent += 1
                        continue

                    # Gate 4: Formal SMT Mathematical Proof
                    smt_fill = verify_node_smt(
                        synth_node, holes_by_name=hole_map, types_by_name=type_map,
                        nodes_by_name=node_map, fills_by_name=already_filled,
                        target_kind=f"@fill({cand_fill.agent_meta})", profile=base_prog.profile,
                    )
                    dt = (time.perf_counter() - t_att) * 1000.0
                    if not is_accepted_verdict(smt_fill.status):
                        delta_fb = smt_fill.delta_report or "SMT Proof Failed"
                        res_rec.attempts.append(HoleAttemptRecord(attempt, cand_fill.agent_meta, VerdictStatus.REJECTED, "SMT_SPEC_CHECK", dt, delta_fb))
                        sock.sendall(encode_axiom_msg(MSG_DELTA_REJECT, {"hole_name": h.name, "delta": delta_fb}, stream_id=attempt))
                        self.wire_frames_sent += 1
                        continue

                    m_hash = compute_node_merkle_hash(synth_node)
                    res_rec.attempts.append(HoleAttemptRecord(attempt, cand_fill.agent_meta, smt_fill.status, "ALL_GATES_PASSED", dt, None, m_hash))
                    res_rec.resolved = True
                    res_rec.accepted_fill = cand_fill
                    res_rec.merkle_hash = m_hash
                    try:
                        from .smt_verifier import export_smtlib2 as _exp_smt2
                        _proof_digest = hashlib.sha256(_exp_smt2(synth_node, type_map).encode("utf-8")).hexdigest()
                    except Exception:
                        _proof_digest = ""
                    sock.sendall(encode_axiom_msg(MSG_FILL_ACCEPTED, {
                        "hole_name": h.name,
                        "fill_merkle_hash": compute_fill_merkle_hash(h, cand_fill),
                        "proved_node_hash": m_hash,
                        "proof_digest": _proof_digest,
                    }, stream_id=attempt))
                    self.wire_frames_sent += 1
                    break

            resolutions[h.name] = res_rec

        merged = copy.deepcopy(base_prog)
        initial_rejections, auto_repairs, all_ok = 0, 0, True
        for h in open_holes:
            r = resolutions[h.name]
            rej_cnt = sum(1 for a in r.attempts if a.status == VerdictStatus.REJECTED)
            initial_rejections += rej_cnt
            if r.resolved and r.accepted_fill is not None:
                merged.fills.append(r.accepted_fill)
                if rej_cnt > 0:
                    auto_repairs += 1
            else:
                all_ok = False

        native_art: Optional[BuildArtifact] = None
        if all_ok and compile_native:
            native_art = self.cache.build_verified(merged, policy=self.policy)

        total_ms = (time.perf_counter() - t_start) * 1000.0
        resolved_cnt = len(already_filled) + sum(1 for r in resolutions.values() if r.resolved)
        report = SwarmExecutionReport(
            architect_proved=(_arch_status == VerdictStatus.PROVED),
            all_holes_resolved=all_ok,
            total_ms=total_ms,
            holes_total=len(base_prog.holes),
            holes_resolved=resolved_cnt,
            initial_rejections_caught=initial_rejections,
            auto_repairs_succeeded=auto_repairs,
            resolutions=resolutions,
            merged_program=merged if all_ok else None,
            native_artifact=native_art,
            architect_status=_arch_status,
            architect_assurance=_arch_kind,
        )
        report.receipt_text = format_swarm_receipt(report)
        return report
