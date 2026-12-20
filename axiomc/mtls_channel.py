"""Phase 33 (AX-TRANSPORT-REAL): real mTLS channel for the swarm and
negotiation transports.

Builds TLS >= 1.3 contexts with mandatory peer certificates from
operator-supplied PEM files, completes the handshake over TCP before
any `!AXIOM-MSG` frame flows, and derives a channel binding from the
peer's DER certificate fingerprint. The binding is tied to an
expected DID through an explicit fingerprint->DID map: a missing
certificate, a foreign CA, or a mismatched fingerprint fails closed
before authentication or frame acceptance.

This module issues no certificates and holds no trust roots: PKI
material is operator configuration, exactly like the trust store.
"""
import hashlib
import re
import socket
import ssl


class MtlsChannelError(ValueError):
    pass


def make_server_context(certfile, keyfile, cafile) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_cert_chain(certfile=certfile, keyfile=keyfile)
    ctx.load_verify_locations(cafile=cafile)
    return ctx


def make_client_context(certfile, keyfile, cafile) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(certfile=certfile, keyfile=keyfile)
    ctx.load_verify_locations(cafile=cafile)
    return ctx


def peer_cert_sha256(sock) -> str:
    try:
        der = sock.getpeercert(binary_form=True)
    except Exception as exc:
        raise MtlsChannelError(f"peer certificate unavailable: {exc}") from exc
    if not der:
        raise MtlsChannelError("peer presented no certificate (mTLS requires CERT_REQUIRED)")
    return hashlib.sha256(der).hexdigest()


def channel_binding(sock) -> dict:
    """Verified binding of an established TLS socket (fail-closed)."""
    if not isinstance(sock, ssl.SSLSocket):
        raise MtlsChannelError("channel binding requires an established TLS socket")
    version = sock.version() or ""
    if not version.startswith("TLSv1.3"):
        raise MtlsChannelError(f"TLS < 1.3 refused for negotiation channel (got {version!r})")
    cipher = sock.cipher()
    return {"kind": "mtls", "tls_version": version,
            "peer_cert_sha256": peer_cert_sha256(sock),
            "cipher": cipher[0] if cipher else ""}


def verify_peer_binding(sock, expected_did, did_by_fingerprint) -> dict:
    """Bind the TLS peer certificate fingerprint to the expected DID."""
    binding = channel_binding(sock)
    mapped = (did_by_fingerprint or {}).get(binding["peer_cert_sha256"])
    if mapped != expected_did:
        raise MtlsChannelError(
            f"peer certificate fingerprint {binding['peer_cert_sha256'][:16]}… "
            f"is not the registered certificate for {expected_did} (fail-closed)")
    return binding


def accept_tls(listen_sock, ctx, timeout: float = 10.0):
    listen_sock.settimeout(timeout)
    try:
        raw, _addr = listen_sock.accept()
    except OSError as exc:
        raise MtlsChannelError(f"TLS accept failed: {exc}") from exc
    try:
        raw.settimeout(timeout)
        return ctx.wrap_socket(raw, server_side=True)
    except (ssl.SSLError, OSError) as exc:
        try:
            raw.close()
        except OSError:
            pass
        raise MtlsChannelError(f"mTLS handshake failed (fail-closed): {exc}") from exc


def connect_tls(host, port, ctx, server_hostname=None, timeout: float = 10.0):
    raw = socket.create_connection((host, port), timeout=timeout)
    try:
        return ctx.wrap_socket(raw, server_hostname=server_hostname)
    except (ssl.SSLError, OSError) as exc:
        try:
            raw.close()
        except OSError:
            pass
        raise MtlsChannelError(f"mTLS handshake failed (fail-closed): {exc}") from exc


def send_frame(sock, frame) -> None:
    from .negotiation import encode_negotiation_frame
    sock.sendall(encode_negotiation_frame(frame))


def recv_frame(sock) -> dict:
    from .net_swarm import recv_axiom_msg
    msg = recv_axiom_msg(sock)
    if msg is None:
        raise MtlsChannelError("TLS channel closed before a negotiation frame arrived")
    _mtype, _sid, payload = msg
    if not isinstance(payload, dict):
        raise MtlsChannelError("negotiation frame payload must be a JSON object")
    return payload


_BINDING_RE = re.compile(r"[0-9a-f]{64}")


def validate_binding(binding) -> bool:
    return (isinstance(binding, dict)
            and set(binding.keys()) == {"kind", "tls_version", "peer_cert_sha256", "cipher"}
            and binding.get("kind") == "mtls"
            and str(binding.get("tls_version", "")).startswith("TLSv1.3")
            and bool(_BINDING_RE.fullmatch(str(binding.get("peer_cert_sha256", ""))))
            and isinstance(binding.get("cipher"), str))
