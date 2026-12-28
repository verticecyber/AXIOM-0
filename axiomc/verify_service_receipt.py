"""Phase 43: closed Ed25519 receipts for the private verify service.

A receipt binds one admission (or terminal outcome) to the request
identity, the canonical config digest and the F39 result/obligations
without carrying source, proof text or credentials. Signatures use
Ed25519 from the locked ``cryptography`` dependency over canonical
JSON (sorted keys, compact separators, ``ensure_ascii=False``,
NaN/Infinity refused) prefixed by the literal domain
``axiom.verify-service.receipt.v1`` followed by one NUL byte.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

RECEIPT_SCHEMA = "axiom.verify-service.receipt.v1"
_DOMAIN = b"axiom.verify-service.receipt.v1\x00"

RECEIPT_FIELDS = {
    "schema", "key_id", "task_id", "request_id", "principal_id",
    "project_id", "source_sha256", "config_sha256", "kind", "state",
    "reason", "admitted_utc", "finished_utc", "elapsed_ms",
    "quota_charge", "worker_cpu_ms", "result_sha256",
    "obligation_digests", "signature",
}
_TASK_STATES = {"QUEUED", "RUNNING", "FINISHED", "FAILED", "CANCELED", "TIMEOUT"}
_TERMINAL_STATES = {"FINISHED", "FAILED", "CANCELED", "TIMEOUT"}
_TERMINAL_REASONS = {
    "COMPLETED", "CANCELED", "TIMEOUT", "INTERRUPTED", "WORKER_ERROR",
    "SHUTDOWN", "DEADLINE_EXCEEDED",
}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX32 = re.compile(r"^[0-9a-f]{32}$")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$")


class ReceiptError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def canonical_bytes(payload: Any) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def now_utc() -> str:
    return format_utc(datetime.now(timezone.utc))


def _signing_bytes(payload_without_signature: Dict[str, Any]) -> bytes:
    return _DOMAIN + canonical_bytes(payload_without_signature)


def build_receipt(payload_without_signature: Dict[str, Any], private_key) -> Dict[str, Any]:
    """Sign a receipt payload (all fields except ``signature``)."""
    payload = dict(payload_without_signature)
    payload.pop("signature", None)
    validate_payload(payload)
    signature = private_key.sign(_signing_bytes(payload))
    receipt = dict(payload)
    receipt["signature"] = base64.b64encode(signature).decode("ascii")
    validate_receipt(receipt, private_key.public_key())
    return receipt


def _is_int(v: Any) -> bool:
    return type(v) is int


def _check_ts(v: Any) -> None:
    if not isinstance(v, str) or not _TS.match(v):
        raise ReceiptError("RECEIPT_BAD_TIMESTAMP")


def validate_payload(p: Dict[str, Any]) -> None:
    if not isinstance(p, dict):
        raise ReceiptError("RECEIPT_NOT_OBJECT")
    if set(p) != RECEIPT_FIELDS - {"signature"}:
        raise ReceiptError("RECEIPT_CLOSED_SCHEMA")
    if p["schema"] != RECEIPT_SCHEMA:
        raise ReceiptError("RECEIPT_SCHEMA")
    if not isinstance(p["key_id"], str) or not p["key_id"] or len(p["key_id"]) > 128:
        raise ReceiptError("RECEIPT_KEY_ID")
    if not isinstance(p["task_id"], str) or not _HEX32.match(p["task_id"]):
        raise ReceiptError("RECEIPT_TASK_ID")
    if not isinstance(p["request_id"], str) or not _REQUEST_ID.match(p["request_id"]):
        raise ReceiptError("RECEIPT_REQUEST_ID")
    for field in ("principal_id", "project_id"):
        if not isinstance(p[field], str) or not p[field] or len(p[field]) > 128:
            raise ReceiptError(f"RECEIPT_{field.upper()}")
    for field in ("source_sha256", "config_sha256"):
        if not isinstance(p[field], str) or not _HEX64.match(p[field]):
            raise ReceiptError(f"RECEIPT_{field.upper()}")
    if p["kind"] not in ("admission", "terminal"):
        raise ReceiptError("RECEIPT_KIND")
    if p["state"] not in _TASK_STATES:
        raise ReceiptError("RECEIPT_STATE")
    _check_ts(p["admitted_utc"])
    if not _is_int(p["elapsed_ms"]) or p["elapsed_ms"] < 0:
        raise ReceiptError("RECEIPT_ELAPSED_MS")
    if p["worker_cpu_ms"] is not None and (not _is_int(p["worker_cpu_ms"]) or p["worker_cpu_ms"] < 0):
        raise ReceiptError("RECEIPT_WORKER_CPU_MS")
    if p["result_sha256"] is not None and (
            not isinstance(p["result_sha256"], str) or not _HEX64.match(p["result_sha256"])):
        raise ReceiptError("RECEIPT_RESULT_SHA256")
    digests = p["obligation_digests"]
    if not isinstance(digests, list) or len(digests) > 512 or any(
            not isinstance(d, str) or not _HEX64.match(d) for d in digests):
        raise ReceiptError("RECEIPT_OBLIGATION_DIGESTS")
    if len(canonical_bytes(p)) > 65_536:
        raise ReceiptError("RECEIPT_TOO_LARGE")
    if p["kind"] == "admission":
        if p["state"] != "QUEUED" or p["reason"] is not None or p["finished_utc"] is not None:
            raise ReceiptError("RECEIPT_ADMISSION_SHAPE")
        if p["elapsed_ms"] != 0 or p["quota_charge"] != 1 or p["worker_cpu_ms"] is not None:
            raise ReceiptError("RECEIPT_ADMISSION_CHARGE")
        if p["result_sha256"] is not None or digests:
            raise ReceiptError("RECEIPT_ADMISSION_RESULT")
    else:
        if p["state"] not in _TERMINAL_STATES:
            raise ReceiptError("RECEIPT_TERMINAL_STATE")
        _check_ts(p["finished_utc"])
        if p["finished_utc"] < p["admitted_utc"]:
            raise ReceiptError("RECEIPT_TIME_ORDER")
        if p["reason"] not in _TERMINAL_REASONS:
            raise ReceiptError("RECEIPT_TERMINAL_REASON")
        if p["quota_charge"] != 0:
            raise ReceiptError("RECEIPT_TERMINAL_CHARGE")
        if p["result_sha256"] is None and digests:
            raise ReceiptError("RECEIPT_RESULT_BINDING")
        if p["state"] == "FINISHED":
            if p["result_sha256"] is None or p["reason"] != "COMPLETED":
                raise ReceiptError("RECEIPT_FINISHED_BINDING")
        elif p["state"] == "CANCELED":
            if p["result_sha256"] is not None or digests \
                    or p["reason"] not in ("CANCELED", "SHUTDOWN"):
                raise ReceiptError("RECEIPT_CANCELED_BINDING")
        elif p["state"] == "TIMEOUT":
            if p["result_sha256"] is not None or digests \
                    or p["reason"] not in ("TIMEOUT", "DEADLINE_EXCEEDED"):
                raise ReceiptError("RECEIPT_TIMEOUT_BINDING")
        elif p["state"] == "FAILED":
            if p["result_sha256"] is not None or digests \
                    or p["reason"] not in ("INTERRUPTED", "WORKER_ERROR"):
                raise ReceiptError("RECEIPT_FAILED_BINDING")
    if p["quota_charge"] not in (0, 1) or not _is_int(p["quota_charge"]):
        raise ReceiptError("RECEIPT_QUOTA_CHARGE")


def strict_b64_decode(text: Any) -> bytes:
    if not isinstance(text, str):
        raise ReceiptError("SIGNATURE_NOT_TEXT")
    try:
        raw = base64.b64decode(text.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError):
        raise ReceiptError("SIGNATURE_BAD_BASE64") from None
    if base64.b64encode(raw).decode("ascii") != text:
        raise ReceiptError("SIGNATURE_BAD_BASE64")
    return raw


def validate_receipt(receipt: Any, public_key) -> Dict[str, Any]:
    """Validate closed schema/types and the Ed25519 signature.

    Returns the payload without ``signature``. The trusted public key
    always comes from the caller (operator), never from the document.
    """
    if not isinstance(receipt, dict):
        raise ReceiptError("RECEIPT_NOT_OBJECT")
    if set(receipt) != RECEIPT_FIELDS:
        raise ReceiptError("RECEIPT_CLOSED_SCHEMA")
    raw_sig = strict_b64_decode(receipt["signature"])
    if len(raw_sig) != 64:
        raise ReceiptError("SIGNATURE_LENGTH")
    validate_payload({k: v for k, v in receipt.items() if k != "signature"})
    payload = {k: v for k, v in receipt.items() if k != "signature"}
    try:
        public_key.verify(raw_sig, _signing_bytes(payload))
    except Exception:
        raise ReceiptError("SIGNATURE_INVALID") from None
    return payload


def load_public_key_bytes(data: bytes):
    """Accept raw-base64 text or PEM SubjectPublicKeyInfo."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    text = data.strip()
    if text.startswith(b"-----BEGIN"):
        key = load_pem_public_key(text)
        if not isinstance(key, Ed25519PublicKey):
            raise ReceiptError("PUBLIC_KEY_TYPE")
        return key
    try:
        raw = base64.b64decode(text.decode("ascii"), validate=True)
    except Exception:
        raise ReceiptError("PUBLIC_KEY_BAD_BASE64") from None
    if len(raw) != 32:
        raise ReceiptError("PUBLIC_KEY_LENGTH")
    return Ed25519PublicKey.from_public_bytes(raw)


def load_private_key_bytes(data: bytes):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    key = load_pem_private_key(data, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ReceiptError("PRIVATE_KEY_TYPE")
    return key


def public_key_b64(public_key) -> str:
    return base64.b64encode(public_key.public_bytes_raw()).decode("ascii")
