"""Phase 30 (AX-CONTEXT-JOURNAL): signed provenance journal (.axjournal.json).

The journal is stored out-of-band (sidecar file next to the AX0\\x03
package in the Registry, or attached in a graph Workspace) and NEVER
feeds the Merkle payload: #h3 identities and package ids are invariant
to journal entries by construction. Envelopes are canonical JSON
signed with Ed25519 and verified against a TrustStore (roots +
revocations) or an explicit did -> public-key map.
"""
import base64
import json


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _payload(journal: dict) -> dict:
    return {k: v for k, v in journal.items() if k != "signature"}


def build_journal(capsule_merkle_id: str, generator: dict, context_sha256: str,
                  rejected_attempts=None, pinned_tests_lineage=None,
                  private_key=None, signer_did: str = "") -> dict:
    """Build a journal envelope; sign Ed25519 when a private key is given."""
    journal = {
        "format": "axjournal-v1",
        "capsule_merkle_id": capsule_merkle_id,
        "generator": dict(generator or {}),
        "context_sha256": context_sha256,
        "rejected_attempts": list(rejected_attempts or []),
        "pinned_tests_lineage": list(pinned_tests_lineage or []),
        "signer_did": signer_did,
        "signature": "",
    }
    if private_key is not None:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        if not isinstance(private_key, Ed25519PrivateKey):
            raise TypeError("journal signing key must be an Ed25519PrivateKey")
        sig = private_key.sign(canonical_json(_payload(journal)).encode("utf-8"))
        journal["signature"] = base64.b64encode(sig).decode("ascii")
    return journal


def verify_journal(journal: dict, trusted=None, trust_store=None) -> bool:
    """Verify the Ed25519 signature; False on any mismatch/revocation/missing key.

    `trusted` maps did -> base64 raw public key (32 bytes). When a
    TrustStore is supplied it takes precedence (roots + revocations).
    Unsigned journals never verify.
    """
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        did = str(journal.get("signer_did", ""))
        sig_b64 = str(journal.get("signature", ""))
        if not did or not sig_b64:
            return False
        if trust_store is not None:
            if trust_store.is_revoked(did):
                return False
            root = trust_store.roots.get(did)
            if root is None:
                return False
            pub_b64 = root.public_key_b64
        elif trusted:
            pub_b64 = trusted.get(did)
            if not pub_b64:
                return False
        else:
            return False
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64, validate=True))
        pub.verify(base64.b64decode(sig_b64, validate=True),
                   canonical_json(_payload(journal)).encode("utf-8"))
        return True
    except Exception:
        return False


def write_journal_file(path: str, journal: dict) -> str:
    """Write the canonical journal sidecar (sorted keys, stable layout)."""
    text = json.dumps(journal, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def load_journal_file(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
