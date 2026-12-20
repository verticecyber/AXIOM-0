"""Phase 34 (AX-NEGOTIATE-MP): real multi-process negotiation driver.

`axiom negotiate --role server|client` runs the Phase 32 typed
negotiation between two separate OS processes over a real mTLS TCP
channel (Phase 33): the architect process serves one connection,
the worker process connects, both pin the peer certificate and bind
its fingerprint to the expected DID before any frame flows.

Fail-closed CLI contract: a JSON summary on stdout and exit 0 on a
completed protocol exchange; any typed failure prints
{"status": "ERROR", "error_type": ..., "error": ...} to stderr,
exits 2, and writes no journal.
"""
import hashlib
import json
import math
import os
import socket
import sys

from .journal import write_journal_file
from .lexer_parser import parse_l1
from .mtls_channel import (
    MtlsChannelError, accept_tls, connect_tls, make_client_context,
    make_server_context, recv_frame, send_frame, verify_peer_binding,
)
from .negotiation import NegotiationError, NegotiationSession
from .trust_store import TrustStoreError, load_trust_store


def _load_signing_key(path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    try:
        with open(path, "rb") as fh:
            key = load_pem_private_key(fh.read(), password=None)
    except OSError as exc:
        raise NegotiationError(f"signing key file unreadable: {exc}") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise NegotiationError("signing key must be an Ed25519 private key (PEM)")
    return key


def _peer_fingerprint(cert_path) -> str:
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    try:
        with open(cert_path, "rb") as fh:
            cert = x509.load_pem_x509_certificate(fh.read())
    except OSError as exc:
        raise MtlsChannelError(f"peer certificate file unreadable: {exc}") from exc
    except ValueError as exc:
        raise MtlsChannelError(f"peer certificate is not valid PEM: {exc}") from exc
    return hashlib.sha256(cert.public_bytes(Encoding.DER)).hexdigest()


def _read_lines(path):
    if not path:
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return [ln.strip() for ln in fh.read().splitlines() if ln.strip()]


def _preflight_journal_out(path):
    """Refuse unwritable journal destinations before any handshake.

    The parent directory must exist and be writable and the target
    must not be a directory; nothing is created here, so a failure
    leaves no partial journal behind (BF34-PEER-02).
    """
    if not isinstance(path, str) or not path:
        raise NegotiationError(f"journal-out must be a non-empty path, got {path!r}")
    parent = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(parent):
        raise NegotiationError(f"journal-out directory does not exist: {parent}")
    if os.path.isdir(path):
        raise NegotiationError(f"journal-out path is a directory: {path}")
    if not os.access(parent, os.W_OK):
        raise NegotiationError(f"journal-out directory is not writable: {parent}")


def _check_timeout(value):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value <= 0):
        raise NegotiationError(f"timeout must be a positive finite number, got {value!r}")
    return float(value)


def _session(args, binding):
    store = load_trust_store(args.trust, args.revocations)
    with open(args.source, "r", encoding="utf-8") as fh:
        prog = parse_l1(fh.read())
    return NegotiationSession(prog, args.hole, args.architect_did, args.worker_did,
                              trust_store=store, authenticated_channel=False,
                              tls_binding=binding)


def _summary(role, session, binding, journal_out):
    return {"status": "OK", "role": role, "state": session.state,
            "hole": session.hole_name, "channel": binding.to_dict(),
            "journal": journal_out}


def _fail(exc) -> int:
    print(json.dumps({"status": "ERROR", "error_type": type(exc).__name__,
                      "error": str(exc)}), file=sys.stderr)
    return 2


def _export(session, signing_key, journal_out):
    write_journal_file(journal_out, session.export_journal(signing_key=signing_key))


def run_server(args) -> int:
    _preflight_journal_out(args.journal_out)
    timeout = _check_timeout(args.timeout)
    key = _load_signing_key(args.signing_key)
    ctx = make_server_context(args.cert, args.key, args.ca)
    peer_fp = _peer_fingerprint(args.peer_cert)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind((args.bind_host, args.port))
    listener.listen(1)
    print(json.dumps({"status": "LISTENING", "port": listener.getsockname()[1]}),
          flush=True)
    sock = None
    try:
        sock = accept_tls(listener, ctx, timeout=timeout)
        binding = verify_peer_binding(sock, args.worker_did, {peer_fp: args.worker_did})
        session = _session(args, binding)
        send_frame(sock, session.propose_spec(key))
        session.receive_frame(recv_frame(sock), args.worker_did)
        budget_override = {"Steps": args.budget_steps} if args.budget_steps else None
        frame = session.accept_policy(
            key, args.decision,
            revised_pre=_read_lines(args.revised_pre_file),
            revised_post=_read_lines(args.revised_post_file),
            budget_override=budget_override,
            clarification=args.clarification)
        send_frame(sock, frame)
        _export(session, key, args.journal_out)
        print(json.dumps(_summary("server", session, binding, args.journal_out)))
        return 0
    finally:
        if sock is not None:
            sock.close()
        listener.close()


def run_client(args) -> int:
    _preflight_journal_out(args.journal_out)
    timeout = _check_timeout(args.timeout)
    key = _load_signing_key(args.signing_key)
    ctx = make_client_context(args.cert, args.key, args.ca)
    peer_fp = _peer_fingerprint(args.peer_cert)
    sock = connect_tls(args.host, args.port, ctx,
                       server_hostname=args.server_name, timeout=timeout)
    try:
        binding = verify_peer_binding(sock, args.architect_did, {peer_fp: args.architect_did})
        session = _session(args, binding)
        session.receive_frame(recv_frame(sock), args.architect_did)
        if args.action == "challenge":
            witness = json.loads(args.witness_json or "{}")
            frame = session.challenge_spec(
                key, args.challenge_kind, witness=witness,
                required_steps=args.required_steps)
        elif args.action == "counter":
            with open(args.fill_file, "r", encoding="utf-8") as fh:
                fill_source = fh.read()
            required = ({"Steps": args.required_budget_steps}
                        if args.required_budget_steps else {})
            frame = session.counter_budget(key, fill_source, required)
        else:  # escalate
            options = [o.strip() for o in (args.options or "").split(",") if o.strip()]
            frame = session.escalate_uncertain(
                key, json.loads(args.question_json or "{}"), options, args.ambiguity)
        send_frame(sock, frame)
        session.receive_frame(recv_frame(sock), args.architect_did)
        _export(session, None, args.journal_out)
        print(json.dumps(_summary("client", session, binding, args.journal_out)))
        return 0
    finally:
        sock.close()


def main(args) -> int:
    try:
        if args.role == "server":
            return run_server(args)
        return run_client(args)
    except (NegotiationError, MtlsChannelError, TrustStoreError,
            OSError, ValueError) as exc:
        return _fail(exc)


def build_parser(parser):
    p = parser
    p.add_argument("--role", choices=["server", "client"], required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--hole", default="#target")
    p.add_argument("--architect-did", required=True)
    p.add_argument("--worker-did", required=True)
    p.add_argument("--trust", required=True)
    p.add_argument("--revocations", default=None)
    p.add_argument("--signing-key", required=True)
    p.add_argument("--cert", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--ca", required=True)
    p.add_argument("--peer-cert", required=True)
    p.add_argument("--journal-out", required=True)
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--bind-host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--decision", choices=["accept", "reject"], default="accept")
    p.add_argument("--revised-pre-file", default=None)
    p.add_argument("--revised-post-file", default=None)
    p.add_argument("--budget-steps", default=None)
    p.add_argument("--clarification", default=None)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--server-name", default="localhost")
    p.add_argument("--action", choices=["challenge", "counter", "escalate"],
                   default="challenge")
    p.add_argument("--challenge-kind", default="PRE_POST_CONTRADICTION")
    p.add_argument("--witness-json", default="{}")
    p.add_argument("--required-steps", type=int, default=None)
    p.add_argument("--fill-file", default=None)
    p.add_argument("--required-budget-steps", default=None)
    p.add_argument("--options", default=None)
    p.add_argument("--ambiguity", default=None)
    p.add_argument("--question-json", default="{}")
    return p


if __name__ == "__main__":
    import argparse
    _ap = argparse.ArgumentParser(prog="axiom-negotiate")
    raise SystemExit(main(build_parser(_ap).parse_args()))
