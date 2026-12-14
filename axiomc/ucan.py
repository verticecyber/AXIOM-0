"""Delegable Cryptographic Capabilities — axucan2 Ed25519 UCAN tokens
(`axiomc/ucan.py` — Phase 11 macaroons, hardened in Phase 24
`AX-PROTO-ZERO-TRUST`: asymmetric Ed25519 delegation chain, per-token
`jti` anti-replay guard, strict payload schema, full budget
attenuation/enforcement. Legacy `axucan1.` HMAC tokens still decode
and verify when presented (compat), but minting always emits v2 and
verifiers holding only public keys can never mint (P0-22).
"""
import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import re
import time
import uuid
from typing import Dict, List, Optional, Set

from .ast_nodes import CapDecl, ExternDecl, FillDecl, HoleDecl
from .codegen_c import parse_mem_budget_bytes
from .ir import compute_fill_merkle_hash


class UCANSecurityError(PermissionError):
    pass



AXUCAN2_VERSION = "0.2"
AXUCAN2_ALG = "AX-ED25519"


def ed25519_priv_from_material(material: bytes):
    """Derive an Ed25519 private key from seed material (32-byte raw seed
    used as-is; anything else is SHA-256 hashed). This is the documented
    compatibility shim behind `mint_root_ucan(root_key)`; production
    axucan2 deployments pass real Ed25519 seeds / trusted pubkeys."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    seed = material if len(material) == 32 else hashlib.sha256(material).digest()
    return Ed25519PrivateKey.from_private_bytes(seed)


def ed25519_pub_raw(pub) -> bytes:
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    if isinstance(pub, (bytes, bytearray)):
        raw = bytes(pub)
        if len(raw) == 32:
            return raw
        return base64.b64decode(bytes(pub), validate=True)
    if isinstance(pub, str):
        return base64.b64decode(pub.encode("ascii"), validate=True)
    return pub.public_bytes(Encoding.Raw, PublicFormat.Raw)


class UCANReplayGuard:
    """Single-use `jti` registry: a token (by issuer, token_id and full
    signature chain) can be successfully verified only once per guard
    instance. Entries expire with the token; the map is size-capped."""

    def __init__(self, max_entries: int = 100000):
        self._seen: Dict[tuple, int] = {}
        self._max = int(max_entries)

    def check_and_record(self, token: "UCANToken", exp: int, now_ts: int) -> None:
        key = (token.iss, token.token_id, token.signature, tuple(token.step_signatures))
        if key in self._seen:
            raise UCANSecurityError(f"TOKEN_REPLAYED: jti {token.token_id} already consumed (single-use)")
        expired = [k for k, e in self._seen.items() if e < now_ts]
        for k in expired:
            del self._seen[k]
        if len(self._seen) >= self._max:
            raise UCANSecurityError("REPLAY_CACHE_FULL: refusing new token (fail-closed)")
        self._seen[key] = int(exp)


_DEFAULT_REPLAY_GUARD = UCANReplayGuard()


def _strict_str_list(v, field_name: str) -> List[str]:
    if type(v) is not list or any(type(x) is not str for x in v):
        raise UCANSecurityError(f"MALFORMED_UCAN: field '{field_name}' must be a list of strings")
    return list(v)


def _strict_int_value(v, field_name: str) -> int:
    if type(v) is not int:
        raise UCANSecurityError(f"MALFORMED_UCAN: field '{field_name}' must be an int (no bools/floats)")
    return int(v)


def normalize_budget_map(raw_budget: Dict[str, str]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for k, v in raw_budget.items():
        if k in ("Mem", "Persist"):
            out[k] = parse_mem_budget_bytes({k: v}, default_bytes=65536)
        else:
            m = re.search(r"([0-9]+)", str(v))
            if m:
                out[k] = int(m.group(1))
    return out


@dataclass
class Caveat:
    caps: List[str] = field(default_factory=list)
    allow: List[str] = field(default_factory=list)
    deny: List[str] = field(default_factory=list)
    budget: Dict[str, int] = field(default_factory=dict)
    target_holes: List[str] = field(default_factory=list)
    exp: int = 0

    @classmethod
    def from_dict(cls, d) -> "Caveat":
        if type(d) is not dict:
            raise UCANSecurityError("MALFORMED_UCAN: caveat must be an object")
        allowed = {"allow", "budget", "caps", "deny", "exp", "target_holes"}
        if set(d.keys()) != allowed:
            raise UCANSecurityError(f"MALFORMED_UCAN: caveat keys {sorted(d.keys())} != {sorted(allowed)}")
        budget = d["budget"]
        if type(budget) is not dict or any(type(k) is not str or type(v) is not int or v < 0 for k, v in budget.items()):
            raise UCANSecurityError("MALFORMED_UCAN: caveat budget must map strings to non-negative ints")
        return cls(
            caps=_strict_str_list(d["caps"], "caps"),
            allow=_strict_str_list(d["allow"], "allow"),
            deny=_strict_str_list(d["deny"], "deny"),
            budget={str(k): int(v) for k, v in budget.items()},
            target_holes=_strict_str_list(d["target_holes"], "target_holes"),
            exp=_strict_int_value(d["exp"], "exp"),
        )

    def canonical_dict(self) -> Dict:
        return {
            "allow": sorted(set(self.allow)),
            "budget": {k: int(self.budget[k]) for k in sorted(self.budget.keys())},
            "caps": sorted(set(self.caps)),
            "deny": sorted(set(self.deny)),
            "exp": int(self.exp),
            "target_holes": sorted(set(self.target_holes)),
        }


@dataclass
class AttenuationStep:
    aud: str
    caveat: Caveat

    def canonical_dict(self) -> Dict:
        return {"aud": self.aud, "caveat": self.caveat.canonical_dict()}


@dataclass
class UCANToken:
    version: str
    alg: str
    token_id: str
    iss: str
    root_aud: str
    aud: str
    iat: int
    root_caveat: Caveat
    attenuations: List[AttenuationStep] = field(default_factory=list)
    signature: str = ""
    step_signatures: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "version": self.version,
            "alg": self.alg,
            "token_id": self.token_id,
            "iss": self.iss,
            "root_aud": self.root_aud,
            "aud": self.aud,
            "iat": self.iat,
            "root_caveat": self.root_caveat.canonical_dict(),
            "attenuations": [a.canonical_dict() for a in self.attenuations],
            "signature": self.signature,
            "step_signatures": list(self.step_signatures),
        }

    @classmethod
    def from_dict(cls, d: Dict) -> "UCANToken":
        if type(d) is not dict:
            raise UCANSecurityError("MALFORMED_UCAN: token must be a JSON object")
        allowed = {"version", "alg", "token_id", "iss", "root_aud", "aud", "iat",
                   "root_caveat", "attenuations", "signature", "step_signatures"}
        required = {"version", "alg", "token_id", "iss", "aud", "iat", "root_caveat", "signature"}
        if not required.issubset(d.keys()) or not set(d.keys()).issubset(allowed):
            raise UCANSecurityError(f"MALFORMED_UCAN: token keys {sorted(d.keys())}")
        for _f in ("version", "alg", "token_id", "iss", "aud", "signature"):
            if type(d[_f]) is not str:
                raise UCANSecurityError(f"MALFORMED_UCAN: field '{_f}' must be a string")
        if "root_aud" in d and type(d["root_aud"]) is not str:
            raise UCANSecurityError("MALFORMED_UCAN: field 'root_aud' must be a string")
        atts_raw = d.get("attenuations", [])
        if type(atts_raw) is not list:
            raise UCANSecurityError("MALFORMED_UCAN: attenuations must be a list")
        atts = []
        for a in atts_raw:
            if type(a) is not dict or set(a.keys()) != {"aud", "caveat"} or type(a.get("aud")) is not str:
                raise UCANSecurityError("MALFORMED_UCAN: malformed attenuation step")
            atts.append(AttenuationStep(aud=a["aud"], caveat=Caveat.from_dict(a["caveat"])))
        steps_raw = d.get("step_signatures", [])
        if type(steps_raw) is not list or any(type(x) is not str for x in steps_raw):
            raise UCANSecurityError("MALFORMED_UCAN: step_signatures must be a list of strings")
        return cls(
            version=d["version"],
            alg=d["alg"],
            token_id=d["token_id"],
            iss=d["iss"],
            root_aud=d.get("root_aud", d["aud"]),
            aud=d["aud"],
            iat=_strict_int_value(d["iat"], "iat"),
            root_caveat=Caveat.from_dict(d["root_caveat"]),
            attenuations=atts,
            signature=d["signature"],
            step_signatures=list(steps_raw),
        )

    def encode_wire(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        prefix = "axucan2." if self.version == AXUCAN2_VERSION else "axucan1."
        return prefix + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @classmethod
    def decode_wire(cls, wire: str) -> "UCANToken":
        if not isinstance(wire, str) or len(wire) > 1048576:
            raise UCANSecurityError("INVALID_UCAN_WIRE: expected string token within 1MiB cap")
        if wire.startswith("axucan2."):
            b64 = wire[len("axucan2."):]
        elif wire.startswith("axucan1."):
            b64 = wire[len("axucan1."):]
        else:
            raise UCANSecurityError("INVALID_UCAN_PREFIX: expected 'axucan2.' or 'axucan1.'")
        pad = "=" * ((4 - (len(b64) % 4)) % 4)
        try:
            payload = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
            return cls.from_dict(payload)
        except Exception as exc:
            raise UCANSecurityError(f"MALFORMED_UCAN_WIRE: {exc}")


def _canonical_root_bytes(version: str, alg: str, token_id: str, iss: str, root_aud: str, iat: int, root_caveat: Caveat) -> bytes:
    obj = {
        "alg": alg,
        "iat": int(iat),
        "iss": iss,
        "root_aud": root_aud,
        "root_caveat": root_caveat.canonical_dict(),
        "token_id": token_id,
        "version": version,
    }
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _canonical_step_bytes(step: AttenuationStep) -> bytes:
    return json.dumps(step.canonical_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")


def mint_root_ucan(
    root_key: bytes,
    iss: str,
    aud: str,
    caveat: Caveat,
    iat: Optional[int] = None,
    token_id: Optional[str] = None,
) -> UCANToken:
    """Mint an axucan2 root token (Ed25519). `root_key` is seed material
    for the root signer (see `ed25519_priv_from_material`); production
    callers pass a real 32-byte Ed25519 seed."""
    now_i = int(time.time()) if iat is None else int(iat)
    tid = token_id or f"ucan_{uuid.uuid4().hex[:16]}"
    ver, alg = AXUCAN2_VERSION, AXUCAN2_ALG
    priv = ed25519_priv_from_material(root_key)
    sig0 = priv.sign(_canonical_root_bytes(ver, alg, tid, iss, aud, now_i, caveat))
    return UCANToken(
        version=ver, alg=alg, token_id=tid, iss=iss, root_aud=aud, aud=aud,
        iat=now_i, root_caveat=caveat, attenuations=[], signature=sig0.hex(),
    )



def build_hole_caveat(hole: HoleDecl, cap_map: Dict[str, CapDecl], ttl_sec: int = 300, now_ts: Optional[int] = None) -> Caveat:
    now_i = int(time.time()) if now_ts is None else int(now_ts)
    allow_ops: Set[str] = set()
    deny_ops: Set[str] = set()
    for cid in hole.caps:
        if cid in cap_map:
            allow_ops.update(cap_map[cid].allow)
            deny_ops.update(cap_map[cid].deny)
    allow_ops -= deny_ops
    return Caveat(
        caps=list(hole.caps),
        allow=sorted(allow_ops),
        deny=sorted(deny_ops),
        budget=normalize_budget_map(hole.budget),
        target_holes=[hole.name],
        exp=now_i + ttl_sec,
    )


def attenuate_ucan(token: UCANToken, delegated_aud: str, restriction: Caveat,
                     signer_key: Optional[bytes] = None) -> UCANToken:
    """Append one attenuation step. Legacy v1 tokens keep macaroon HMAC
    chaining (keyless by design). axucan2 tokens require the delegator's
    Ed25519 seed material (`signer_key`): each step is signed by the
    current audience's key over (previous signature || step bytes), so
    a verifier with only public keys can check the whole chain but
    cannot mint or extend it (P0-22)."""
    step = AttenuationStep(aud=delegated_aud, caveat=restriction)
    if token.version == AXUCAN2_VERSION:
        if signer_key is None:
            raise UCANSecurityError(
                "axucan2 attenuation requires signer_key (delegator Ed25519 seed material); "
                "keyless macaroon attenuation is legacy axucan1 only"
            )
        priv = signer_key if hasattr(signer_key, "sign") else ed25519_priv_from_material(signer_key)
        prev_raw = bytes.fromhex(token.step_signatures[-1]) if token.step_signatures else bytes.fromhex(token.signature)
        step_sig = priv.sign(prev_raw + b"." + _canonical_step_bytes(step))
        return UCANToken(
            version=token.version, alg=token.alg, token_id=token.token_id,
            iss=token.iss, root_aud=token.root_aud, aud=delegated_aud,
            iat=token.iat, root_caveat=token.root_caveat,
            attenuations=list(token.attenuations) + [step],
            signature=token.signature,
            step_signatures=list(token.step_signatures) + [step_sig.hex()],
        )
    try:
        prev_sig = bytes.fromhex(token.signature)
    except ValueError as exc:
        raise UCANSecurityError(f"INVALID_HEX_SIGNATURE: {exc}")
    next_sig = hmac.new(prev_sig, _canonical_step_bytes(step), hashlib.sha256).digest()
    return UCANToken(
        version=token.version,
        alg=token.alg,
        token_id=token.token_id,
        iss=token.iss,
        root_aud=token.root_aud,
        aud=delegated_aud,
        iat=token.iat,
        root_caveat=token.root_caveat,
        attenuations=list(token.attenuations) + [step],
        signature=next_sig.hex(),
        step_signatures=list(token.step_signatures),
    )



def verify_ucan_chain(
    token: UCANToken,
    root_key: Optional[bytes] = None,
    expected_aud: Optional[str] = None,
    now_ts: Optional[int] = None,
    *,
    trusted_pubkeys: Optional[Dict[str, object]] = None,
    replay_guard=None,
    allow_legacy: bool = True,
) -> Caveat:
    """Verify a UCAN chain cryptographically + attenuation narrowing +
    expiry + single-use replay (Phase 24, P0-22).

    Trust anchors: `trusted_pubkeys` (did -> raw32/b64 Ed25519 public
    key) for real axucan2 deployments — the verifier holds NO signing
    key and cannot mint. `root_key` is the legacy shim: seed material
    from which the expected Ed25519 keypair is derived (and, for legacy
    axucan1 HMAC tokens, the macaroon secret). Replay consumption
    happens once, at the end of a fully successful verification:
    pass `replay_guard=False` for crypto-only echo checks (e.g. the
    swarm client's return-path verification, where the resource
    server already consumed the jti at dispatch time).
    """
    expected_final_aud = token.root_aud
    for step in token.attenuations:
        expected_final_aud = step.aud

    if token.version == AXUCAN2_VERSION and token.alg == AXUCAN2_ALG:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        def _pub_for(did: str):
            if trusted_pubkeys is not None and did in trusted_pubkeys:
                try:
                    return Ed25519PublicKey.from_public_bytes(ed25519_pub_raw(trusted_pubkeys[did]))
                except Exception as exc:
                    raise UCANSecurityError(f"UNTRUSTED_SIGNER: malformed public key for '{did}': {exc}")
            if root_key is not None:
                return ed25519_priv_from_material(root_key).public_key()
            raise UCANSecurityError(f"UNTRUSTED_SIGNER: no public key for '{did}' and no root_key configured")

        try:
            sig_raw = bytes.fromhex(token.signature)
        except ValueError as exc:
            raise UCANSecurityError(f"INVALID_HEX_SIGNATURE: {exc}")
        try:
            _pub_for(token.iss).verify(
                sig_raw,
                _canonical_root_bytes(token.version, token.alg, token.token_id, token.iss, token.root_aud, token.iat, token.root_caveat),
            )
        except InvalidSignature:
            raise UCANSecurityError("SIGNATURE_INVALID: axucan2 root signature does not verify for issuer")
        if len(token.step_signatures) != len(token.attenuations):
            raise UCANSecurityError("MALFORMED_UCAN: step_signatures must align 1:1 with attenuations")
        prev_raw = sig_raw
        signer_aud = token.root_aud
        for step, step_hex in zip(token.attenuations, token.step_signatures):
            try:
                step_raw = bytes.fromhex(step_hex)
            except ValueError as exc:
                raise UCANSecurityError(f"INVALID_HEX_SIGNATURE: {exc}")
            try:
                _pub_for(signer_aud).verify(step_raw, prev_raw + b"." + _canonical_step_bytes(step))
            except InvalidSignature:
                raise UCANSecurityError("SIGNATURE_INVALID: axucan2 attenuation step does not verify for delegator")
            prev_raw = step_raw
            signer_aud = step.aud
    elif token.alg == "AX-MACAROON-HMAC-SHA256" and token.version == "0.1":
        if not allow_legacy:
            raise UCANSecurityError("LEGACY_UCAN_DISABLED: axucan1 tokens rejected by policy")
        if root_key is None:
            raise UCANSecurityError("legacy axucan1 verification requires root_key")
        sig = hmac.new(
            root_key,
            _canonical_root_bytes(token.version, token.alg, token.token_id, token.iss, token.root_aud, token.iat, token.root_caveat),
            hashlib.sha256,
        ).digest()
        for step in token.attenuations:
            sig = hmac.new(sig, _canonical_step_bytes(step), hashlib.sha256).digest()
        if not hmac.compare_digest(sig.hex(), token.signature):
            raise UCANSecurityError("MACAROON_SIGNATURE_INVALID: tampered caveats, stripped attenuation, or forged key")
    else:
        raise UCANSecurityError(f"UNSUPPORTED_UCAN_ALG: {token.alg}/{token.version}")

    if token.aud != expected_final_aud:
        raise UCANSecurityError(f"DELEGATION_CHAIN_MISMATCH: token.aud={token.aud} != tail_aud={expected_final_aud}")

    if expected_aud is not None and token.aud != expected_aud:
        raise UCANSecurityError(f"AUDIENCE_MISMATCH: token bound to '{token.aud}', presented by '{expected_aud}'")

    eff_caps = set(token.root_caveat.caps)
    eff_deny = set(token.root_caveat.deny)
    eff_allow = set(token.root_caveat.allow) - eff_deny
    eff_budget = dict(token.root_caveat.budget)
    eff_holes = set(token.root_caveat.target_holes)
    eff_exp = int(token.root_caveat.exp)

    for hop_idx, step in enumerate(token.attenuations):
        c = step.caveat
        c_caps = set(c.caps)
        if not c_caps.issubset(eff_caps):
            raise UCANSecurityError(f"CAPABILITY_ESCALATION at hop {hop_idx}: {sorted(c_caps - eff_caps)} not in {sorted(eff_caps)}")
        eff_caps = c_caps

        c_deny = set(c.deny)
        if not eff_deny.issubset(c_deny):
            raise UCANSecurityError(f"DENY_REMOVAL_FORBIDDEN at hop {hop_idx}: dropped {sorted(eff_deny - c_deny)}")
        eff_deny = c_deny

        c_allow = set(c.allow)
        if not c_allow.issubset(eff_allow):
            raise UCANSecurityError(f"ALLOW_ESCALATION at hop {hop_idx}: {sorted(c_allow - eff_allow)} not in {sorted(eff_allow)}")
        eff_allow = c_allow - eff_deny

        c_holes = set(c.target_holes)
        if not c_holes.issubset(eff_holes):
            raise UCANSecurityError(f"HOLE_SCOPE_ESCALATION at hop {hop_idx}: {sorted(c_holes - eff_holes)} not in {sorted(eff_holes)}")
        eff_holes = c_holes

        if int(c.exp) > eff_exp:
            raise UCANSecurityError(f"TTL_EXTENSION_FORBIDDEN at hop {hop_idx}: {c.exp} > {eff_exp}")
        eff_exp = int(c.exp)

        for bk, bv in c.budget.items():
            if bk not in eff_budget:
                raise UCANSecurityError(f"BUDGET_KEY_ESCALATION at hop {hop_idx}: '{bk}' not in parent budget")
            if int(bv) > eff_budget[bk]:
                raise UCANSecurityError(f"BUDGET_ESCALATION at hop {hop_idx}: {bk}={bv} > {eff_budget[bk]}")
            eff_budget[bk] = int(bv)

    now_i = int(time.time()) if now_ts is None else int(now_ts)
    if now_i > eff_exp:
        raise UCANSecurityError(f"TOKEN_EXPIRED: now={now_i} > exp={eff_exp}")

    if replay_guard is not False:
        guard = replay_guard if replay_guard is not None else _DEFAULT_REPLAY_GUARD
        guard.check_and_record(token, eff_exp, now_i)

    return Caveat(
        caps=sorted(eff_caps),
        allow=sorted(eff_allow),
        deny=sorted(eff_deny),
        budget=eff_budget,
        target_holes=sorted(eff_holes),
        exp=eff_exp,
    )



def enforce_ucan_on_fill(
    hole: HoleDecl,
    fill: FillDecl,
    eff_caveat: Caveat,
    extern_map: Optional[Dict[str, ExternDecl]] = None,
) -> Optional[str]:
    extern_map = extern_map or {}
    fill_hash = compute_fill_merkle_hash(hole, fill)

    if hole.name not in eff_caveat.target_holes:
        return (
            f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @fill({fill.agent_meta}) {hole.name} ({fill_hash})\n"
            f"STAGE:    UCAN_CAPABILITY_ATTENUATION_CHECK\n"
            f"VIOLATED: UCAN token scope {eff_caveat.target_holes} does not authorize filling '{hole.name}'"
        )

    call_cnt = 0
    mem_est = 0
    static_steps = 0
    persist_est = 0
    for ins in fill.body:
        # Static upper-bound estimates (documented in the Phase 24 report):
        # every instruction materializes one i64 slot plus its arg text;
        # LOOPs are charged their hole Steps budget when declared.
        mem_est += 8 + len(ins.args)
        if ins.op == "LOOP":
            _m = re.search(r"([0-9]+)", str(hole.budget.get("Steps", "")))
            static_steps += int(_m.group(1)) if _m else 1
        else:
            static_steps += 1
        if ins.op in ("PERSIST_STORE", "PERSIST_DELTA"):
            persist_est += 8
        if ins.op == "CALL":
            # Phase 24 (P1-17): local #node CALLs count against Calls too,
            # not only @extern / effectful calls.
            call_cnt += 1
            tgt = ins.args.split()[0] if ins.args.split() else ""
            if tgt.startswith("#") and tgt in extern_map:
                ext = extern_map[tgt]
                if ext.cap not in eff_caveat.caps or ext.op in eff_caveat.deny or ext.op not in eff_caveat.allow:
                    return (
                        f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @fill({fill.agent_meta}) {hole.name} ({fill_hash})\n"
                        f"STAGE:    UCAN_CAPABILITY_ATTENUATION_CHECK\n"
                        f"VIOLATED: Attenuated UCAN forbids @extern '{tgt}' (cap={ext.cap}, op={ext.op}); granted allow={eff_caveat.allow}"
                    )
            elif not tgt.startswith("#"):
                op_name = tgt.split(".", 1)[1] if "." in tgt else tgt
                if not eff_caveat.caps:
                    return (
                        f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @fill({fill.agent_meta}) {hole.name} ({fill_hash})\n"
                        f"STAGE:    UCAN_CAPABILITY_ATTENUATION_CHECK\n"
                        f"VIOLATED: Attenuated UCAN grants pure CAPS=[] (no effectful CALL '{tgt}' allowed)"
                    )
                if op_name in eff_caveat.deny or op_name not in eff_caveat.allow:
                    return (
                        f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @fill({fill.agent_meta}) {hole.name} ({fill_hash})\n"
                        f"STAGE:    UCAN_CAPABILITY_ATTENUATION_CHECK\n"
                        f"VIOLATED: Operation '{op_name}' denied by attenuated UCAN token (allow={eff_caveat.allow}, deny={eff_caveat.deny})"
                    )

    def _violated(msg: str) -> str:
        return (
            f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @fill({fill.agent_meta}) {hole.name} ({fill_hash})\n"
            f"STAGE:    UCAN_CAPABILITY_ATTENUATION_CHECK\n"
            f"VIOLATED: {msg}"
        )

    if "Calls" in eff_caveat.budget and call_cnt > eff_caveat.budget["Calls"]:
        return _violated(f"CALL count ({call_cnt}) exceeds attenuated UCAN Calls<={eff_caveat.budget['Calls']}")
    _steps_limit = eff_caveat.budget.get("Steps", eff_caveat.budget.get("Fuel"))
    if _steps_limit is not None and static_steps > int(_steps_limit):
        return _violated(f"static step estimate ({static_steps}) exceeds attenuated UCAN Steps<={int(_steps_limit)}")
    if "Mem" in eff_caveat.budget and mem_est > eff_caveat.budget["Mem"]:
        return _violated(f"static Mem estimate ({mem_est} B) exceeds attenuated UCAN Mem<={eff_caveat.budget['Mem']}")
    if "Persist" in eff_caveat.budget and persist_est > eff_caveat.budget["Persist"]:
        return _violated(f"static Persist estimate ({persist_est} B) exceeds attenuated UCAN Persist<={eff_caveat.budget['Persist']}")
    return None
