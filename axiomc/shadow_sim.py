"""Phase 31 (AX-EDIT-ALGEBRA): verifiable shadow execution.

Runs a verified capsule against a deterministic simulated host
synthesized from the program's own declarations: @cap/@extern calls go
to recording simulator handlers that return canned deterministic
values, so real host handlers are 100% disconnected. The ordered trail
of effect intents is captured in a `!AXIOM-SHADOW-EFFECTS v0.1`
receipt, session invariants are validated (per-operation accumulated
ceilings from BUDGET, required call order from the scenario, no
effects on Rejected/Escalated paths, policy allowlists), and when
every invariant passes a signed `shadow_clearance` (bound to the
#h3_ target hash + policy digest + scenario inputs) is issued for the
real C11/Wasm host to require before enabling real @cap handlers.
"""
import base64
import hashlib
from dataclasses import dataclass, field

from .ir import compute_node_merkle_hash
from .journal import canonical_json
from .lexer_parser import parse_l1
from .merkle_cache import AxiomMerkleCache
from .policy import policy_hash
from .smt_verifier import is_accepted_verdict, verify_program_smt
from .tiers import VerdictStatus


@dataclass
class ShadowResult:
    node_name: str
    target_hash: str
    status: str
    tag: int
    val: int
    effects: list = field(default_factory=list)
    violations: list = field(default_factory=list)
    clearance: object = None
    receipt: str = ""


def _sim_cap_value(op: str, a0: int) -> int:
    low = (op or "").lower()
    if any(k in low for k in ("commit", "write", "store", "release", "approve", "pay", "log")):
        return 1
    return int(a0)


def simulate(prog_or_src, node_name=None, int_args=None, str_arg="", policy=None,
             scenario=None, signing_key=None, signer_did: str = "") -> ShadowResult:
    prog = parse_l1(prog_or_src) if isinstance(prog_or_src, str) else prog_or_src
    tn = prog.nodes[0] if node_name is None else next(
        (n for n in prog.nodes if n.name == node_name), None)
    if tn is None:
        raise ValueError(f"simulate target {node_name!r} not found")
    node_hash = compute_node_merkle_hash(tn)
    effects = []
    states = {"violations": []}

    # Verified capsules only: a non-accepted target never executes.
    results = {r.node_name: r for r in verify_program_smt(prog)}
    sr = results.get(tn.name)
    if sr is None or not is_accepted_verdict(sr.status):
        violations = [f"NOT_VERIFIED: {tn.name} status={getattr(sr, 'status', None)}"]
        receipt = _receipt(tn.name, node_hash, [], violations, None, None)
        return ShadowResult(tn.name, node_hash, str(getattr(sr, "status", "REJECTED")),
                            1, 0, [], violations, None, receipt)

    cap_names = [c.name for c in prog.caps]
    def cap_sim(cap_id, op, a0, a1):
        op_s = op.decode("utf-8", "replace") if isinstance(op, (bytes, bytearray)) else str(op)
        cap_name = cap_names[cap_id] if isinstance(cap_id, int) and 0 <= cap_id < len(cap_names) else f"cap#{cap_id}"
        effects.append({"kind": "cap", "cap": cap_name, "op": op_s, "args": [int(a0), int(a1)]})
        if policy is not None:
            grant = policy.caps.get(cap_name)
            if grant is None or op_s not in grant.get("allow", []):
                states["violations"].append(f"POLICY_DENIED_OP: {cap_name}.{op_s} not allowlisted")
        return _sim_cap_value(op_s, int(a0))

    def _make_extern_sim(decl):
        def _handler(*argv):
            effects.append({"kind": "extern", "name": decl.name,
                            "op": decl.op, "args": [int(a) for a in argv]})
            return _sim_cap_value(decl.op, int(argv[0]) if argv else 0)
        return _handler
    extern_sim = {}
    for _decl in prog.externs:
        _h = _make_extern_sim(_decl)
        extern_sim[_decl.name] = _h
        extern_sim[_decl.symbol] = _h

    cache = AxiomMerkleCache(policy=policy)
    res, tel, _art, _rcpt_text = cache.invoke_node(
        prog, node_name=tn.name, int_args=list(int_args or []), str_arg=str_arg or "",
        cap_handler=cap_sim, extern_handlers=extern_sim, policy=policy,
        allow_mock_infer=bool(prog.infers))
    violations = list(states["violations"])

    # Session invariants.
    calls_budget = tn.budget.get("Calls")
    ceiling = (scenario or {}).get("max_calls")
    if ceiling is None and calls_budget is not None:
        try:
            ceiling = int(str(calls_budget).split("<", 1)[-1])
        except ValueError:
            ceiling = None
    if ceiling is not None and len(effects) > int(ceiling):
        violations.append(f"CALLS_CEILING: {len(effects)} simulated effects > Calls<={ceiling}")
    required = (scenario or {}).get("required_order") or []
    if required:
        ops = [e.get("op", "") for e in effects]
        pos = 0
        for want in required:
            found = next((i for i in range(pos, len(ops)) if want in ops[i]), None)
            if found is None:
                violations.append(f"ORDER_VIOLATION: required effect '{want}' not in order")
                break
            pos = found + 1
    if int(res.tag) != 0 and effects:
        violations.append("EFFECT_ON_REJECTED_PATH: effects recorded on a non-OK outcome")

    clearance = None
    if not violations:
        payload = {
            "target_hash": node_hash,
            "node": tn.name,
            "policy_sha256": policy_hash(policy),
            "inputs": list(int_args or []),
            "intents": effects,
        }
        clearance = {"payload": payload, "signer_did": signer_did, "signature": ""}
        if signing_key is not None:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
            if not isinstance(signing_key, Ed25519PrivateKey):
                raise TypeError("shadow clearance key must be an Ed25519PrivateKey")
            clearance["signature"] = base64.b64encode(
                signing_key.sign(canonical_json(payload).encode("utf-8"))).decode("ascii")
        clearance["intents_sha256"] = hashlib.sha256(
            canonical_json(effects).encode("utf-8")).hexdigest()
    receipt = _receipt(tn.name, node_hash, effects, violations, clearance, tel)
    return ShadowResult(tn.name, node_hash, str(res.tag), int(res.tag), int(res.val),
                        effects, violations, clearance, receipt)


def _receipt(name, node_hash, effects, violations, clearance, tel):
    lines = ["!AXIOM-SHADOW-EFFECTS v0.1",
             f"TARGET: @node {name} ({node_hash})",
             f"INTENTS: {len(effects)}"]
    for i, e in enumerate(effects):
        lines.append(f"  [{i}] {e.get('kind')} {e.get('cap') or e.get('name')}.{e.get('op')} args={e.get('args')}")
    if tel is not None:
        lines.append(f"COUNTS: infer={tel.infer_calls} caps={tel.cap_calls} extern={tel.extern_calls} "
                     f"spawned={tel.tasks_spawned} awaited={tel.tasks_awaited} "
                     f"stream={tel.stream_sends}/{tel.stream_recvs} tx={tel.tx_commits}c/{tel.tx_rollbacks}r")
    lines.append("VIOLATIONS: " + ("; ".join(violations) if violations else "none"))
    lines.append("CLEARANCE: " + ("issued" if clearance else "none"))
    return "\n".join(lines)


def verify_shadow_clearance(clearance, trusted=None, trust_store=None) -> bool:
    """Verify a shadow clearance signature against trusted Ed25519 keys."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        if not clearance or not clearance.get("signature"):
            return False
        # Peer R1 mandatory correction: a signed envelope must reject
        # unknown top-level keys (outside the signed payload), exactly
        # as the Phase 30 journal effectively does via its signature.
        if set(clearance.keys()) - {"payload", "signature", "signer_did", "intents_sha256"}:
            return False
        did = str(clearance.get("signer_did", ""))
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
        # intents_sha256/signature/signer are envelope fields; the signed
        # payload is exactly clearance["payload"].
        pub.verify(base64.b64decode(clearance["signature"], validate=True),
                   canonical_json(clearance["payload"]).encode("utf-8"))
        import hashlib as _h
        return clearance.get("intents_sha256") == _h.sha256(
            canonical_json(clearance["payload"].get("intents", [])).encode("utf-8")).hexdigest()
    except Exception:
        return False
