"""Ed25519 trust roots and revocations for signed artifacts (Phase 21).

`trust_roots.json` (operator/Architect-controlled, never inside the
capsule or MCP caller arguments)::

    {
      "roots": [
        {
          "did": "did:key:z6Mk...",
          "public_key": "<base64 raw 32-byte Ed25519 public key>",
          "roles": ["publisher", "architect"],
          "not_before": "2026-01-01T00:00:00Z",
          "not_after": null
        }
      ]
    }

`revocations.json` (monotonic operator list)::

    {"revoked_dids": ["did:key:..."], "revoked_package_ids": ["#pkg3_..."]}

Signed package messages are the SHA-256 digest bytes of the L0v3 blob;
verification is fail-closed via `cryptography` (Ed25519, pinned since
the Phase 20 governance fix in `pyproject.toml`/`requirements.lock`).
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set


class TrustStoreError(ValueError):
    """Raised when a trust root/revocation file is malformed or a
    signature fails verification against the trust store."""


def _parse_ts(value) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise TrustStoreError(f"invalid trust-root timestamp {value!r}: {exc}") from exc
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


@dataclass
class TrustRoot:
    did: str
    public_key_b64: str
    roles: List[str] = field(default_factory=list)
    not_before: Optional[datetime] = None
    not_after: Optional[datetime] = None

    def valid_at(self, now: datetime) -> bool:
        if self.not_before is not None and now < self.not_before:
            return False
        if self.not_after is not None and now > self.not_after:
            return False
        return True


@dataclass
class TrustStore:
    roots: Dict[str, TrustRoot] = field(default_factory=dict)
    revoked_dids: Set[str] = field(default_factory=set)
    revoked_package_ids: Set[str] = field(default_factory=set)

    def is_revoked(self, did: str, package_id: Optional[str] = None) -> bool:
        if did in self.revoked_dids:
            return True
        return package_id is not None and package_id in self.revoked_package_ids


def _load_json(path: str, what: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise TrustStoreError(f"{what} file not found: {path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise TrustStoreError(f"cannot read {what} file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise TrustStoreError(f"{what} file {path} must contain a JSON object")
    return data


def load_trust_store(trust_roots_path: Optional[str] = None,
                     revocations_path: Optional[str] = None) -> TrustStore:
    store = TrustStore()
    if trust_roots_path:
        data = _load_json(trust_roots_path, "trust roots")
        entries = data.get("roots")
        if not isinstance(entries, list):
            raise TrustStoreError("trust roots file must contain a 'roots' list")
        for entry in entries:
            if not isinstance(entry, dict):
                raise TrustStoreError("trust root entry must be an object")
            did = entry.get("did")
            pub = entry.get("public_key") or entry.get("public_key_b64") or entry.get("pubkey")
            if not isinstance(did, str) or not did:
                raise TrustStoreError("trust root entry missing 'did'")
            if not isinstance(pub, str) or not pub:
                raise TrustStoreError(f"trust root {did!r} missing 'public_key'")
            try:
                raw = base64.b64decode(pub, validate=True)
            except Exception as exc:
                raise TrustStoreError(f"trust root {did!r} public_key is not valid base64: {exc}") from exc
            if len(raw) != 32:
                raise TrustStoreError(f"trust root {did!r} public_key must decode to 32 raw Ed25519 bytes")
            roles = entry.get("roles") or []
            if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
                raise TrustStoreError(f"trust root {did!r} 'roles' must be a list of strings")
            store.roots[did] = TrustRoot(
                did=did,
                public_key_b64=pub,
                roles=list(roles),
                not_before=_parse_ts(entry.get("not_before")),
                not_after=_parse_ts(entry.get("not_after")),
            )
    if revocations_path:
        data = _load_json(revocations_path, "revocations")
        for key, target in (("revoked_dids", store.revoked_dids),
                            ("revoked_package_ids", store.revoked_package_ids)):
            values = data.get(key) or []
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                raise TrustStoreError(f"revocations '{key}' must be a list of strings")
            target.update(values)
    return store


def verify_package_signature(store: TrustStore, *, signer_did: str, package_id: str,
                               message: bytes, signature_b64: str,
                               required_role: str = "publisher",
                               now: Optional[datetime] = None) -> None:
    """Fail-closed Ed25519 verification of a signed package digest.

    Raises `TrustStoreError` on revocation, unknown/expired signer,
    missing required role, malformed signature material, or mismatch.

    """
    if store.is_revoked(signer_did, package_id):
        raise TrustStoreError(f"signer/package revoked: did={signer_did!r} package={package_id!r}")
    root = store.roots.get(signer_did)
    if root is None:
        raise TrustStoreError(f"unknown signer did (not in trust roots): {signer_did!r}")
    if required_role and required_role not in root.roles:
        # Role hierarchy (AX-PLAN-001 §8.4): architect is a superset of publisher.
        if not (required_role == "publisher" and "architect" in root.roles):
            raise TrustStoreError(f"signer {signer_did!r} lacks required role {required_role!r}")
    moment = now or datetime.now(timezone.utc)
    if not root.valid_at(moment):
        raise TrustStoreError(f"signer {signer_did!r} trust root is expired or not yet valid")
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except Exception as exc:
        raise TrustStoreError(
            "signed package cannot be verified: 'cryptography' is unavailable (fail-closed)"
        ) from exc
    try:
        signature = base64.b64decode(signature_b64, validate=True)
        public = Ed25519PublicKey.from_public_bytes(base64.b64decode(root.public_key_b64, validate=True))
    except Exception as exc:
        raise TrustStoreError(f"malformed signature/public-key material: {exc}") from exc
    try:
        public.verify(signature, message)
    except InvalidSignature as exc:
        raise TrustStoreError(f"Ed25519 signature verification failed for signer {signer_did!r}") from exc
