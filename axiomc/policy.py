"""Architect policy for Phase 20 (AX-TAINT-CAP).

The worker capsule may *declare* ``@cap`` / ``GATE`` shapes, but it may not
grant itself authority.  Authority comes from an external
``policy.axpolicy.json`` supplied by the Architect/operator through a channel
the worker does not control (CLI ``--policy``, MCP *server* operator
configuration, or the library API ``analyze_program_static(prog, policy=...)``).
Authority never arrives in MCP tool arguments (Phase 20 r3 / P0-12).

Schema (strict; unknown keys are rejected)::

    {
      "version": 1,
      "architect_did": "did:key:z6Mk...",
      "caps": {"#Vault": {"allow": ["Pay"], "deny": ["Transfer"]}},
      "gate": {
        "min_confidence_bps": 9500,
        "required_bounds": ["val >= 0", "val <= 10000"]
      },
      "signature": "<base64 Ed25519 signature over canonical JSON>",
      "architect_public_key": "<base64 raw 32-byte Ed25519 public key>"
    }

Signature handling is fail-closed and deliberately conservative for 0.9.x:
``cryptography`` is not a pinned dependency until Phase 21, so this module
never invents home-grown cryptography.  If a policy carries a signature, it
is verified with Ed25519 via ``cryptography`` when that package is available
and *refused* when it cannot be verified.  An unsigned policy is accepted
only as an operator-supplied file (the operator channel is the trust root
for this phase); its SHA-256 is recorded in every declassification audit
record so a later phase can bind it to a trust store.  Full trust-store /
revocation integration is an explicit Phase 21 deliverable.
"""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class PolicyError(ValueError):
    """Raised when an Architect policy is malformed or unverifiable."""


@dataclass
class ArchitectPolicy:
    caps: Dict[str, Dict[str, List[str]]] = field(default_factory=dict)
    min_confidence_bps: int = 9500
    required_bounds: List[str] = field(default_factory=list)
    # Phase 20 r3 / P0-08, tightened r4 after external re-audit: maximum
    # width (hi-lo) of the value interval a single GATE may declassify.
    # Default 1_000_000 (the r3 default of 1e9 was judged too permissive
    # for an unconfigured policy, e.g. financial cents); the operator may
    # widen it explicitly in the signed policy, never the capsule.
    max_declassify_width: int = 1_000_000
    architect_did: str = ""
    signed: bool = False
    unsigned_allowed: bool = False
    policy_sha256: str = ""

    def cap_allows(self, cap_name: str, op: str) -> bool:
        entry = self.caps.get(cap_name)
        if entry is None:
            return False
        if op in entry.get("deny", []):
            return False
        return op in entry.get("allow", [])


def _canonical_bytes(obj: dict) -> bytes:
    body = {k: v for k, v in obj.items() if k not in ("signature", "architect_public_key")}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _verify_signature(obj: dict, trusted_pubkeys=None, allow_unsigned_policy: bool = False) -> None:
    """Phase 20 r2 / P0-12: never trust a key embedded in the policy JSON.

    A signed policy verifies only against operator-supplied trusted keys;
    an embedded key that is not trusted is rejected, and a signed policy
    with no trusted keys is unverifiable. An unsigned policy (including a
    signature-stripped one) is rejected unless the operator explicitly
    passes allow_unsigned_policy, which is recorded in the audit log.
    """
    sig_b64 = obj.get("signature")
    if sig_b64 is None:
        if not allow_unsigned_policy:
            raise PolicyError("unsigned policy rejected (fail-closed); operator must pass allow_unsigned_policy explicitly")
        return
    trusted = list(trusted_pubkeys or [])
    if not trusted:
        raise PolicyError("signed policy without operator trusted_pubkeys is unverifiable; refusing to trust the embedded key (fail-closed)")
    embedded = obj.get("architect_public_key")
    if embedded and embedded not in trusted:
        raise PolicyError("embedded architect_public_key is not in operator trusted_pubkeys (self-signed policy rejected)")
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except Exception as exc:
        raise PolicyError(
            "signed policy cannot be verified: 'cryptography' is unavailable; "
            "refusing rather than trusting an unverifiable signature (fail-closed)"
        ) from exc
    try:
        sig = base64.b64decode(sig_b64, validate=True)
    except Exception as exc:
        raise PolicyError(f"malformed policy signature material: {exc}") from exc
    for pub_b64 in trusted:
        try:
            pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64, validate=True))
            pub.verify(sig, _canonical_bytes(obj))
            return
        except InvalidSignature:
            continue
        except Exception as exc:
            raise PolicyError(f"malformed trusted public key: {exc}") from exc
    raise PolicyError("policy Ed25519 signature verification failed against trusted keys")


def policy_from_dict(obj, trusted_pubkeys=None, allow_unsigned_policy: bool = False) -> ArchitectPolicy:
    if not isinstance(obj, dict):
        raise PolicyError("policy must be a JSON object")
    allowed = {"version", "architect_did", "caps", "gate", "signature", "architect_public_key"}
    unknown = set(obj) - allowed
    if unknown:
        raise PolicyError(f"unknown policy keys: {sorted(unknown)}")
    if obj.get("version") != 1:
        raise PolicyError("policy version must be 1")
    _verify_signature(obj, trusted_pubkeys=trusted_pubkeys, allow_unsigned_policy=allow_unsigned_policy)
    caps_raw = obj.get("caps", {})
    if not isinstance(caps_raw, dict):
        raise PolicyError("policy caps must be an object")
    caps: Dict[str, Dict[str, List[str]]] = {}
    for name, entry in caps_raw.items():
        if not isinstance(name, str) or not name.startswith("#"):
            raise PolicyError(f"policy cap name must start with '#': {name!r}")
        if not isinstance(entry, dict) or set(entry) - {"allow", "deny"}:
            raise PolicyError(f"policy cap {name} must have only allow/deny lists")
        allow, deny = entry.get("allow", []), entry.get("deny", [])
        if not all(isinstance(x, list) and all(isinstance(i, str) for i in x) for x in (allow, deny)):
            raise PolicyError(f"policy cap {name} allow/deny must be lists of strings")
        if set(allow) & set(deny):
            raise PolicyError(f"policy cap {name} lists an operation in both allow and deny")
        caps[name] = {"allow": list(allow), "deny": list(deny)}
    gate = obj.get("gate", {})
    if not isinstance(gate, dict) or set(gate) - {"min_confidence_bps", "required_bounds", "max_declassify_width"}:
        raise PolicyError("policy gate must have only min_confidence_bps/required_bounds")
    min_bps = gate.get("min_confidence_bps", 9500)
    if not isinstance(min_bps, int) or isinstance(min_bps, bool) or not (0 < min_bps <= 10000):
        raise PolicyError("gate.min_confidence_bps must be an integer in (0, 10000]")
    bounds = gate.get("required_bounds", [])
    if not isinstance(bounds, list) or not all(isinstance(b, str) and b.strip() for b in bounds):
        raise PolicyError("gate.required_bounds must be a list of non-empty predicate strings")
    max_width = gate.get("max_declassify_width", 1_000_000)
    if not isinstance(max_width, int) or isinstance(max_width, bool) or not (0 <= max_width <= 2**64 - 1):
        raise PolicyError("gate.max_declassify_width must be an integer in [0, 2^64-1]")
    did = obj.get("architect_did", "")
    if not isinstance(did, str):
        raise PolicyError("architect_did must be a string")
    return ArchitectPolicy(
        caps=caps,
        min_confidence_bps=min_bps,
        required_bounds=list(bounds),
        max_declassify_width=max_width,
        architect_did=did,
        signed=obj.get("signature") is not None,
        unsigned_allowed=bool(allow_unsigned_policy and obj.get("signature") is None),
        policy_sha256=hashlib.sha256(_canonical_bytes(obj)).hexdigest(),
    )


def load_trusted_pubkeys(path: str) -> List[str]:
    """Operator trust file: JSON list of base64 keys, or one key per line."""
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read().strip()
    if text.startswith("["):
        keys = json.loads(text)
        if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
            raise PolicyError("trusted keys file must be a JSON list of base64 public keys")
        return keys
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]


def load_policy_file(path: str, trusted_pubkeys=None, allow_unsigned_policy: bool = False,
                     trusted_keys_path: Optional[str] = None) -> ArchitectPolicy:
    if trusted_keys_path:
        trusted_pubkeys = load_trusted_pubkeys(trusted_keys_path)
    with open(path, "r", encoding="utf-8") as fh:
        try:
            obj = json.load(fh)
        except json.JSONDecodeError as exc:
            raise PolicyError(f"policy file is not valid JSON: {exc}") from exc
    return policy_from_dict(obj, trusted_pubkeys=trusted_pubkeys, allow_unsigned_policy=allow_unsigned_policy)


def declassify_audit_record(*, capsule_hash: str, node: str, reg: str, taint_source: str,
                            gate_predicate: str, policy: Optional[ArchitectPolicy]) -> dict:
    """One ``!AXIOM-DECLASSIFY-AUDIT`` record for an approved GATE promotion."""
    return {
        "record": "!AXIOM-DECLASSIFY-AUDIT",
        "capsule_hash": capsule_hash,
        "node": node,
        "reg": reg,
        "taint_source": taint_source,
        "gate_predicate": gate_predicate,
        "authorizing_policy_sha256": policy.policy_sha256 if policy else None,
        "architect_did": policy.architect_did if policy else None,
        "policy_signed": bool(policy and policy.signed),
        "policy_unsigned_allowed": bool(policy and policy.unsigned_allowed),
    }


def program_requires_policy(prog) -> bool:
    """True when a program declares @cap authority or GATE declassification."""
    if getattr(prog, "caps", None) or getattr(prog, "externs", None):
        return True
    if any(getattr(h, "caps", None) for h in getattr(prog, "holes", []) or []):
        return True
    for node in getattr(prog, "nodes", []) or []:
        if getattr(node, "caps", None) or any(ins.op == "GATE" for ins in node.body):
            return True
    for fl in getattr(prog, "fills", []) or []:
        if any(ins.op == "GATE" for ins in fl.body):
            return True
    return False


def policy_hash(policy) -> str:
    """Stable hash of the authority-relevant policy content, for cache keys.
    A different operator policy must never reuse a verdict/artifact."""
    if policy is None:
        return "nopolicy"
    payload = {
        "caps": {k: {"allow": sorted(v.get("allow", [])), "deny": sorted(v.get("deny", []))}
                 for k, v in sorted(policy.caps.items())},
        "min_confidence_bps": policy.min_confidence_bps,
        "required_bounds": list(policy.required_bounds),
        "max_declassify_width": policy.max_declassify_width,
        "architect_did": policy.architect_did,
        "signed": policy.signed,
        "unsigned_allowed": policy.unsigned_allowed,
        "policy_sha256": policy.policy_sha256,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
