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
import os
import re
import socket
import ssl
import weakref


class MtlsChannelError(ValueError):
    pass


def _check_pem_paths(certfile, keyfile, cafile):
    for _nm, _p in (("certfile", certfile), ("keyfile", keyfile), ("cafile", cafile)):
        if isinstance(_p, bool) or not isinstance(_p, (str, os.PathLike)):
            raise MtlsChannelError(
                f"{_nm} must be a filesystem path (str/PathLike), got {type(_p).__name__}")


def make_server_context(certfile, keyfile, cafile) -> ssl.SSLContext:
    _check_pem_paths(certfile, keyfile, cafile)
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_cert_chain(certfile=certfile, keyfile=keyfile)
        ctx.load_verify_locations(cafile=cafile)
    except (OSError, ssl.SSLError) as exc:
        raise MtlsChannelError(
            f"cannot build server TLS context from supplied PEM files: {exc}") from exc
    return ctx


def make_client_context(certfile, keyfile, cafile) -> ssl.SSLContext:
    _check_pem_paths(certfile, keyfile, cafile)
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.load_cert_chain(certfile=certfile, keyfile=keyfile)
        ctx.load_verify_locations(cafile=cafile)
    except (OSError, ssl.SSLError) as exc:
        raise MtlsChannelError(
            f"cannot build client TLS context from supplied PEM files: {exc}") from exc
    return ctx


def peer_cert_sha256(sock) -> str:
    try:
        der = sock.getpeercert(binary_form=True)
    except Exception as exc:
        raise MtlsChannelError(f"peer certificate unavailable: {exc}") from exc
    if not der:
        raise MtlsChannelError("peer presented no certificate (mTLS requires CERT_REQUIRED)")
    return hashlib.sha256(der).hexdigest()


_MINT_TOKEN = object()
_MINTED = {}


def _register_minted(binding):
    # Identity registry: id -> (weakref, minted field snapshot).
    # Validation checks the referred object IS the candidate and its
    # current fields still equal the mint-time snapshot, so id reuse
    # after collection and object.__setattr__ repointing of a minted
    # binding both fail validation (R2 item 5 closure).
    _bid = id(binding)
    _MINTED[_bid] = (weakref.ref(
        binding, lambda _r, _i=_bid: _MINTED.pop(_i, None)),
        (binding.tls_version, binding.peer_cert_sha256, binding.cipher))


class MtlsBinding:
    """Opaque binding minted only over an established TLS socket.

    Instances are created exclusively by :func:`channel_binding` /
    :func:`verify_peer_binding` after a real handshake; a loose dict
    or a directly constructed object is refused everywhere a verified
    channel is required (fail-closed, BF33-PEER-03).
    """

    __slots__ = ("__weakref__", "cipher", "peer_cert_sha256", "tls_version")

    def __init_subclass__(cls, **kwargs):
        raise MtlsChannelError("MtlsBinding cannot be subclassed (socket-minted only)")

    def __init__(self, tls_version, peer_cert_sha256, cipher, _token=None):
        if _token is not _MINT_TOKEN:
            raise MtlsChannelError(
                "MtlsBinding is minted only by channel_binding()/"
                "verify_peer_binding() over an established TLS socket")
        object.__setattr__(self, "tls_version", tls_version)
        object.__setattr__(self, "peer_cert_sha256", peer_cert_sha256)
        object.__setattr__(self, "cipher", cipher)

    def __setattr__(self, name, value):
        raise MtlsChannelError("MtlsBinding is immutable after minting (fail-closed)")

    def __delattr__(self, name):
        raise MtlsChannelError("MtlsBinding is immutable after minting (fail-closed)")

    @property
    def kind(self) -> str:
        return "mtls"

    def to_dict(self) -> dict:
        return {"kind": "mtls", "tls_version": self.tls_version,
                "peer_cert_sha256": self.peer_cert_sha256, "cipher": self.cipher}

    def __eq__(self, other):
        return (isinstance(other, MtlsBinding)
                and (self.tls_version, self.peer_cert_sha256, self.cipher)
                == (other.tls_version, other.peer_cert_sha256, other.cipher))

    def __hash__(self):
        return hash((self.tls_version, self.peer_cert_sha256, self.cipher))

    def __repr__(self):
        return (f"MtlsBinding(tls_version={self.tls_version!r}, "
                f"peer_cert_sha256={self.peer_cert_sha256[:16]!r}…, cipher={self.cipher!r})")


def channel_binding(sock) -> MtlsBinding:
    """Verified binding of an established TLS socket (fail-closed)."""
    if not isinstance(sock, ssl.SSLSocket):
        raise MtlsChannelError("channel binding requires an established TLS socket")
    version = sock.version() or ""
    if not version.startswith("TLSv1.3"):
        raise MtlsChannelError(f"TLS < 1.3 refused for negotiation channel (got {version!r})")
    cipher = sock.cipher()
    binding = MtlsBinding(version, peer_cert_sha256(sock),
                          cipher[0] if cipher else "", _token=_MINT_TOKEN)
    _register_minted(binding)
    return binding


def verify_peer_binding(sock, expected_did, did_by_fingerprint) -> MtlsBinding:
    """Bind the TLS peer certificate fingerprint to the expected DID."""
    binding = channel_binding(sock)
    mapped = (did_by_fingerprint or {}).get(binding.peer_cert_sha256)
    if mapped != expected_did:
        raise MtlsChannelError(
            f"peer certificate fingerprint {binding.peer_cert_sha256[:16]}… "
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
    """True only for a socket-minted MtlsBinding with sane fields.

    Loose dicts (however well-formed) are refused: a verified channel
    claim must be born from channel_binding()/verify_peer_binding()
    over an established TLS socket.
    """
    _entry = _MINTED.get(id(binding)) if type(binding) is MtlsBinding else None
    return (type(binding) is MtlsBinding
            and _entry is not None and _entry[0]() is binding
            and _entry[1] == (binding.tls_version, binding.peer_cert_sha256, binding.cipher)
            and str(binding.tls_version).startswith("TLSv1.3")
            and bool(_BINDING_RE.fullmatch(str(binding.peer_cert_sha256)))
            and isinstance(binding.cipher, str) and bool(binding.cipher))
