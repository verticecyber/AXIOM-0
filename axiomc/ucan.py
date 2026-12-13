"""
Delegable Cryptographic Capabilities — UCAN / Chained HMAC-SHA256 Macaroons (`axiomc/ucan.py` — Phase 11 v0.11.0).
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
        }

    @classmethod
    def from_dict(cls, d: Dict) -> "UCANToken":
        rc = Caveat(**d["root_caveat"])
        atts = [AttenuationStep(aud=a["aud"], caveat=Caveat(**a["caveat"])) for a in d.get("attenuations", [])]
        return cls(
            version=d["version"],
            alg=d["alg"],
            token_id=d["token_id"],
            iss=d["iss"],
            root_aud=d.get("root_aud", d["aud"]),
            aud=d["aud"],
            iat=int(d["iat"]),
            root_caveat=rc,
            attenuations=atts,
            signature=d["signature"],
        )

    def encode_wire(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return "axucan1." + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @classmethod
    def decode_wire(cls, wire: str) -> "UCANToken":
        if not isinstance(wire, str) or not wire.startswith("axucan1."):
            raise UCANSecurityError("INVALID_UCAN_PREFIX: expected 'axucan1.'")
        b64 = wire[len("axucan1."):]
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
    now_i = int(time.time()) if iat is None else int(iat)
    tid = token_id or f"ucan_{uuid.uuid4().hex[:16]}"
    ver, alg = "0.1", "AX-MACAROON-HMAC-SHA256"
    sig0 = hmac.new(root_key, _canonical_root_bytes(ver, alg, tid, iss, aud, now_i, caveat), hashlib.sha256).digest()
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


def attenuate_ucan(token: UCANToken, delegated_aud: str, restriction: Caveat) -> UCANToken:
    try:
        prev_sig = bytes.fromhex(token.signature)
    except ValueError as exc:
        raise UCANSecurityError(f"INVALID_HEX_SIGNATURE: {exc}")
    step = AttenuationStep(aud=delegated_aud, caveat=restriction)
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
    )


def verify_ucan_chain(
    token: UCANToken,
    root_key: bytes,
    expected_aud: Optional[str] = None,
    now_ts: Optional[int] = None,
) -> Caveat:
    if token.alg != "AX-MACAROON-HMAC-SHA256" or token.version != "0.1":
        raise UCANSecurityError(f"UNSUPPORTED_UCAN_ALG: {token.alg}/{token.version}")

    sig = hmac.new(
        root_key,
        _canonical_root_bytes(token.version, token.alg, token.token_id, token.iss, token.root_aud, token.iat, token.root_caveat),
        hashlib.sha256,
    ).digest()
    expected_final_aud = token.root_aud
    for step in token.attenuations:
        sig = hmac.new(sig, _canonical_step_bytes(step), hashlib.sha256).digest()
        expected_final_aud = step.aud

    if not hmac.compare_digest(sig.hex(), token.signature):
        raise UCANSecurityError("MACAROON_SIGNATURE_INVALID: tampered caveats, stripped attenuation, or forged key")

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
            if bk in eff_budget and int(bv) > eff_budget[bk]:
                raise UCANSecurityError(f"BUDGET_ESCALATION at hop {hop_idx}: {bk}={bv} > {eff_budget[bk]}")
            eff_budget[bk] = int(bv)

    now_i = int(time.time()) if now_ts is None else int(now_ts)
    if now_i > eff_exp:
        raise UCANSecurityError(f"TOKEN_EXPIRED: now={now_i} > exp={eff_exp}")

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
    for ins in fill.body:
        if ins.op == "CALL":
            tgt = ins.args.split()[0] if ins.args.split() else ""
            if tgt.startswith("#") and tgt in extern_map:
                ext = extern_map[tgt]
                call_cnt += 1
                if ext.cap not in eff_caveat.caps or ext.op in eff_caveat.deny or ext.op not in eff_caveat.allow:
                    return (
                        f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @fill({fill.agent_meta}) {hole.name} ({fill_hash})\n"
                        f"STAGE:    UCAN_CAPABILITY_ATTENUATION_CHECK\n"
                        f"VIOLATED: Attenuated UCAN forbids @extern '{tgt}' (cap={ext.cap}, op={ext.op}); granted allow={eff_caveat.allow}"
                    )
            elif not tgt.startswith("#"):
                call_cnt += 1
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

    if "Calls" in eff_caveat.budget and call_cnt > eff_caveat.budget["Calls"]:
        return (
            f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @fill({fill.agent_meta}) {hole.name} ({fill_hash})\n"
            f"STAGE:    UCAN_CAPABILITY_ATTENUATION_CHECK\n"
            f"VIOLATED: CALL count ({call_cnt}) exceeds attenuated UCAN Calls<={eff_caveat.budget['Calls']}"
        )
    return None
