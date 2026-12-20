"""Phase 32 (AX-NEGOTIATE): Z3-assisted typed negotiation protocol.

Extends the ?hole lifecycle over the authenticated channel (Phase 24
axucan2 delegation) with five auditable frame kinds
(`!AXIOM-MSG v0.3`): MSG_PROPOSE_SPEC, MSG_CHALLENGE_SPEC,
MSG_COUNTER_BUDGET, MSG_ESCALATE_UNCERTAIN and MSG_ACCEPT_POLICY.
The channel requirement is satisfied either by the modelled
in-process flag or by a verified real mTLS binding (Phase 33,
`axiomc/mtls_channel.py`); `receive_frame` applies peer frames over
the wire only after signature, envelope, sender and state checks.

Zero-trust challenge verification: the architect independently
re-executes every worker refutation in its own Z3 (≤2s per check);
a challenge that does not mathematically confirm is rejected as
`ERR_INVALID_CHALLENGE_PROOF` and counted against the worker quota.
`weaken` of the contract happens only through a signed architect
MSG_ACCEPT_POLICY, recorded in the provenance journal.
"""
import base64
import copy
import hashlib
import re
from dataclasses import dataclass, field

from .context_pack import build_context_pack
from .journal import build_journal, canonical_json
from .mtls_channel import validate_binding
from .smt_verifier import (
    SMTTimeoutError, SMTUnknownError, _CapsuleZ3Prover, _bv128_spec_bool,
    _eval_concrete_expr, _is_int_like_type, verify_node_smt,
)
from .static_analyzer import analyze_program_static, synthesize_filled_hole_node

INT64_MAX = 9223372036854775807
INT64_MIN = -9223372036854775808

CHALLENGE_KINDS = ("WITNESS_OVERFLOW_REQUIRED", "PRE_POST_CONTRADICTION",
                   "BUDGET_LOWER_BOUND_UNSAT")


class NegotiationError(ValueError):
    pass


class NegotiationStateError(NegotiationError):
    pass


class InvalidChallengeProof(NegotiationError):
    code = "ERR_INVALID_CHALLENGE_PROOF"


def _sign(key, did, kind, payload):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    if not isinstance(key, Ed25519PrivateKey):
        raise NegotiationError("negotiation frames require an Ed25519 signing key")
    body = {"kind": kind, "from": did, "payload": payload}
    try:
        _data = canonical_json(body).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise NegotiationError("frame payload is not encodable as UTF-8 (fail-closed)") from exc
    sig = key.sign(_data)
    return {**body, "signature": base64.b64encode(sig).decode("ascii")}


_FRAME_PAYLOAD_KEYS = {
    "MSG_PROPOSE_SPEC": {"target", "context_sha256", "context"},
    "MSG_CHALLENGE_SPEC": {"target", "challenge_kind", "witness", "smt2", "required_steps"},
    "MSG_COUNTER_BUDGET": {"target", "fill_sha256", "fill_source", "required_budget", "telemetry"},
    "MSG_ESCALATE_UNCERTAIN": {"target", "question_schema", "finite_options", "blocking_ambiguity"},
    "MSG_ACCEPT_POLICY": {"target", "decision", "revised_pre", "revised_post",
                          "budget_override", "clarification"},
}


def verify_frame(frame, trust_store) -> bool:
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        if trust_store is None or not frame or not frame.get("signature"):
            return False
        if set(frame.keys()) - {"kind", "from", "payload", "signature"}:
            return False
        _allowed = _FRAME_PAYLOAD_KEYS.get(frame.get("kind"))
        _payload = frame.get("payload")
        if _allowed is not None and (not isinstance(_payload, dict)
                                     or set(_payload.keys()) - _allowed):
            return False
        did = str(frame.get("from", ""))
        if trust_store.is_revoked(did):
            return False
        root = trust_store.roots.get(did)
        if root is None:
            return False
        if set(frame.keys()) - {"kind", "from", "payload", "signature"}:
            return False
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(root.public_key_b64, validate=True))
        body = {"kind": frame.get("kind"), "from": did, "payload": frame.get("payload")}
        pub.verify(base64.b64decode(frame["signature"], validate=True),
                   canonical_json(body).encode("utf-8"))
        return True
    except Exception:
        return False


@dataclass
class NegotiationSession:
    prog: object
    hole_name: str
    architect_did: str
    worker_did: str
    trust_store: object = None
    authenticated_channel: bool = False
    tls_binding: object = None
    max_invalid_challenges: int = 3
    state: str = "OPEN"
    context_sha256: str = ""
    context_text: str = ""
    strikes: int = 0
    challenge_record: dict = field(default_factory=dict)
    pending_counter: object = None
    escalation: object = None
    journal_rejected: list = field(default_factory=list)

    def __post_init__(self):
        if self.tls_binding is not None:
            if not validate_binding(self.tls_binding):
                raise NegotiationError(
                    "tls_binding must be a socket-minted MtlsBinding from "
                    "verify_peer_binding/channel_binding (loose dicts refused)")
        elif not self.authenticated_channel:
            raise NegotiationError(
                "negotiation requires an authenticated channel: the modelled "
                "in-process flag or a verified mTLS binding (Phase 33)")
        self.hole_name = self.hole_name if self.hole_name.startswith("#") else "#" + self.hole_name
        if not any(h.name == self.hole_name for h in self.prog.holes):
            raise NegotiationError(f"?hole {self.hole_name} not found in program")

    # -- helpers -----------------------------------------------------------
    def _hole(self):
        return next(h for h in self.prog.holes if h.name == self.hole_name)

    def _frame(self, kind, did, key, payload, expect_state):
        if self.state == "CLOSED_REJECTED":
            raise NegotiationStateError(f"session closed (rejected); cannot {kind}")
        if self.state == "BLOCKED":
            raise NegotiationStateError(f"worker quota exhausted; cannot {kind}")
        if expect_state is not None and self.state not in expect_state:
            raise NegotiationStateError(
                f"{kind} requires state {sorted(expect_state)}, session is {self.state}")
        frame = _sign(key, did, kind, payload)
        if not verify_frame(frame, self.trust_store):
            raise NegotiationError(f"{kind}: signature does not verify for {did} (fail-closed)")
        return frame

    # -- architect: propose -------------------------------------------------
    def propose_spec(self, key, budget_tokens: int = 4000):
        pack = build_context_pack(self.prog, self.hole_name, budget_tokens)
        payload = {"target": self.hole_name,
                   "context_sha256": hashlib.sha256(pack.encode("utf-8")).hexdigest(),
                   "context": pack}
        frame = self._frame("MSG_PROPOSE_SPEC", self.architect_did, key, payload, {"OPEN", "PROPOSED", "CHALLENGED", "COUNTERED", "ESCALATED"})
        self.context_text = pack
        self.context_sha256 = payload["context_sha256"]
        self.state = "PROPOSED"
        return frame

    # -- worker: challenge (zero-trust re-verification) ----------------------
    def _verify_challenge(self, kind, witness, smt2, required_steps):
        hole = self._hole()
        type_map = {t.name: t for t in self.prog.types}
        witness = dict(witness or {})
        # QF_BV wrap-around guard: witness values must fit Int64.
        for _wv in witness.values():
            if isinstance(_wv, int) and not isinstance(_wv, bool) \
                    and not (INT64_MIN <= _wv <= INT64_MAX):
                return False, "witness value outside Int64 range (QF_BV wrap-around fail-closed)"
        # Concrete PRE sanity for witness-carrying kinds.
        if kind in ("WITNESS_OVERFLOW_REQUIRED", "BUDGET_LOWER_BOUND_UNSAT"):
            try:
                if not all(bool(_eval_concrete_expr(c, witness)) for c in hole.spec.pre):
                    return False, "witness does not satisfy PRE"
            except Exception:
                return False, "witness does not satisfy PRE"
        iv = [pn for pn, pt in hole.inputs if _is_int_like_type(pt, type_map)]
        if kind == "PRE_POST_CONTRADICTION":
            # BF32-PEER-01: a worker-supplied .smt2 artifact is recorded
            # for audit but NEVER trusted — the architect always
            # re-executes the obligation derived from the spec itself.
            prover = _CapsuleZ3Prover(iv, list(hole.spec.pre))
            import z3
            out_bv = z3.BitVec("OUT", 128)
            env = {**prover.param_bvs, "OUT": out_bv}
            hyps = [_bv128_spec_bool(c, env) for c in list(hole.spec.pre) + list(hole.spec.post)]
            try:
                hit = prover.check_sat(hyps)
            except (SMTTimeoutError, SMTUnknownError):
                return False, "architect Z3 inconclusive"
            return (hit is None), "PRE+POST unsat in architect Z3" if hit is None else "PRE+POST satisfiable"
        if kind == "WITNESS_OVERFLOW_REQUIRED":
            # Valid iff the witness satisfies PRE and, with inputs pinned
            # to the witness, POST is satisfiable only by an OUT outside
            # the Int64 range (128-bit OUT in the architect's Z3).
            prover = _CapsuleZ3Prover(iv, list(hole.spec.pre))
            import z3
            out_bv = z3.BitVec("OUT", 128)
            env = {**prover.param_bvs, "OUT": out_bv}
            hyps = [_bv128_spec_bool(c, env) for c in list(hole.spec.pre) + list(hole.spec.post)]
            for pn, pv in witness.items():
                if pn in prover.param_bvs:
                    hyps.append(prover.param_bvs[pn] == z3.BitVecVal(int(pv) & ((1 << 64) - 1), 64))
            in_range = z3.And(out_bv >= z3.BitVecVal(INT64_MIN, 128),
                              out_bv <= z3.BitVecVal(INT64_MAX, 128))
            try:
                hit_range = prover.check_sat(hyps, in_range)
                hit_any = prover.check_sat(hyps)
            except (SMTTimeoutError, SMTUnknownError):
                return False, "architect Z3 inconclusive"
            return (hit_any is not None and hit_range is None), \
                "POST satisfiable only with OUT outside Int64 for this witness"
        if kind == "BUDGET_LOWER_BOUND_UNSAT":
            steps_budget = hole.budget.get("Steps")
            if steps_budget is None:
                return False, "hole declares no Steps budget"
            _m = re.search(r"(\d+)", str(steps_budget))
            if not _m:
                return False, "malformed Steps budget"
            budget_n = int(_m.group(1))
            dec = next((c for c in hole.spec.decreases
                        if re.match(r"\s*\w+\s*(-\s*\w+)?\s*$", c)), None)
            if dec is None:
                return False, "no DECREASES lower-bound shape to recompute"
            # BF32-PEER-02: the subtrahend counts — needed = var - subtrahend.
            m2 = re.match(r"\s*(\w+)\s*-\s*(\w+)\s*$", dec)
            var = m2.group(1) if m2 else re.match(r"\s*(\w+)\s*$", dec).group(1)
            if var not in witness:
                return False, f"witness lacks decrease variable '{var}'"
            if m2:
                sub = m2.group(2)
                if sub not in witness:
                    return False, f"witness lacks subtrahend '{sub}' for DECREASES recomputation"
                needed = int(witness[var]) - int(witness[sub])
            else:
                needed = int(witness[var])
            if required_steps is not None and int(required_steps) != needed:
                return False, f"claimed required_steps {required_steps} != recomputed lower bound {needed}"
            return (needed > budget_n), f"lower bound {needed} > Steps<={budget_n}"
        return False, f"unknown challenge kind {kind!r}"

    def _register_strike(self, payload, why):
        _wit = payload.get("witness") if isinstance(payload, dict) else None
        self.strikes += 1
        self.journal_rejected.append({
            "rejected_attempt_sha256": hashlib.sha256(
                canonical_json(payload).encode("utf-8", "surrogatepass")).hexdigest(),
            "delta_stage": "ERR_INVALID_CHALLENGE_PROOF",
            "z3_witness": dict(_wit) if isinstance(_wit, dict) else {},
            "fault_slice": []})
        if self.strikes >= self.max_invalid_challenges:
            self.state = "BLOCKED"
        raise InvalidChallengeProof(
            f"ERR_INVALID_CHALLENGE_PROOF: {why} (strike {self.strikes}/{self.max_invalid_challenges})")

    def challenge_spec(self, key, challenge_kind, witness=None, smt2=None, required_steps=None):
        # Strict type validation (closed envelope regime): malformed
        # kinds/witness/steps/artifacts strike cleanly, never raise raw.
        _type_err = None
        if not isinstance(challenge_kind, str):
            _type_err = f"challenge_kind must be str, got {type(challenge_kind).__name__}"
        elif witness is not None and (not isinstance(witness, dict)
                                      or any(not isinstance(k, str) or not isinstance(v, int)
                                             or isinstance(v, bool) for k, v in witness.items())):
            _type_err = "witness must be dict[str, int]"
        elif required_steps is not None and (not isinstance(required_steps, int)
                                             or isinstance(required_steps, bool)):
            _type_err = "required_steps must be int or None"
        elif smt2 is not None and (not isinstance(smt2, str)
                                   or len(smt2.encode("utf-8", "ignore")) > 65536):
            _type_err = "smt2 artifact must be str of at most 64KiB"
        _clean_witness = dict(witness) if isinstance(witness, dict) else {}
        # The worker .smt2 artifact is discarded (neutral None in the
        # signed payload): unvalidated arbitrary content is never
        # persisted in or echoed by the accepted record/journal.
        payload = {"target": self.hole_name, "challenge_kind": challenge_kind,
                   "witness": _clean_witness, "smt2": None,
                   "required_steps": required_steps if (required_steps is None or
                   (isinstance(required_steps, int) and not isinstance(required_steps, bool))) else None}
        frame = self._frame("MSG_CHALLENGE_SPEC", self.worker_did, key, payload, {"PROPOSED"})
        if _type_err is not None:
            self._register_strike(payload, _type_err)
        if challenge_kind not in CHALLENGE_KINDS:
            # Unknown kinds consume quota exactly like failed proofs:
            # spam with bogus kinds cannot free-ride the anti-bluff bound.
            self._register_strike(payload, f"unknown challenge_kind {challenge_kind!r}")
        ok, why = self._verify_challenge(challenge_kind, _clean_witness, None, required_steps)
        if not ok:
            self._register_strike(payload, why)
        self.challenge_record = {"kind": challenge_kind, "witness": dict(_clean_witness), "why": why}
        self.state = "CHALLENGED"
        return frame

    # -- worker: counter-budget ----------------------------------------------
    @staticmethod
    def _is_str_str_dict(v) -> bool:
        return isinstance(v, dict) and all(
            isinstance(k, str) and isinstance(x, str) for k, x in v.items())

    @staticmethod
    def _is_telemetry(v) -> bool:
        return isinstance(v, dict) and all(
            isinstance(k, str) and isinstance(x, (str, int, float, bool))
            for k, x in v.items())

    def _prove_counter_fill(self, fill_source):
        """100% PRE=>POST proof of a counter fill (local and wire paths)."""
        from .lexer_parser import parse_l1 as _parse
        if (not isinstance(fill_source, str) or not fill_source
                or len(fill_source.encode("utf-8", "ignore")) > 1048576):
            raise NegotiationError(
                "counter fill_source must be a str of at most 1 MiB (fail-closed)")
        try:
            fill_prog = _parse(fill_source)
        except Exception as exc:
            raise NegotiationError(f"counter fill does not parse: {exc}") from exc
        fill = next((f for f in fill_prog.fills if f.hole_name == self.hole_name), None)
        if fill is None:
            raise NegotiationError(f"counter fill does not fill {self.hole_name}")
        synth = synthesize_filled_hole_node(self._hole(), fill)
        res = verify_node_smt(synth, holes_by_name={h.name: h for h in self.prog.holes},
                              types_by_name={t.name: t for t in self.prog.types},
                              nodes_by_name={n.name: n for n in self.prog.nodes},
                              fills_by_name={f.hole_name: f for f in fill_prog.fills})
        if str(res.status) != "PROVED":
            raise NegotiationError(
                f"counter fill is not 100% PRE=>POST (status {res.status}); rejected")
        return str(res.status)

    def _verify_counter_payload(self, payload):
        """Re-prove a wire counter (BF33-PEER-01): hash, types, SMT."""
        src = payload.get("fill_source")
        if not isinstance(src, str) or not src:
            raise NegotiationError(
                "counter frame must carry the fill source (fail-closed)")
        try:
            src_bytes = src.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise NegotiationError(
                "counter fill_source must be valid UTF-8 text (fail-closed)") from exc
        if len(src_bytes) > 1048576:
            raise NegotiationError(
                "counter fill_source exceeds the 1 MiB cap (fail-closed)")
        if payload.get("fill_sha256") != hashlib.sha256(src_bytes).hexdigest():
            raise NegotiationError("counter fill_sha256 does not match fill_source (fail-closed)")
        if not self._is_str_str_dict(payload.get("required_budget")):
            raise NegotiationError("counter required_budget must be dict[str, str] (fail-closed)")
        if not self._is_telemetry(payload.get("telemetry")):
            raise NegotiationError("counter telemetry must be dict[str, scalar] (fail-closed)")
        try:
            return self._prove_counter_fill(src)
        except NegotiationError:
            raise
        except Exception as exc:
            raise NegotiationError(f"counter fill does not parse/verify: {exc}") from exc

    def counter_budget(self, key, fill_source, required_budget, telemetry=None):
        if not self._is_str_str_dict(required_budget or {}):
            raise NegotiationError("required_budget must be dict[str, str]")
        if not self._is_telemetry(telemetry or {}):
            raise NegotiationError("telemetry must be dict[str, scalar]")
        status = self._prove_counter_fill(fill_source)
        payload = {"target": self.hole_name,
                   "fill_sha256": hashlib.sha256(fill_source.encode("utf-8")).hexdigest(),
                   "fill_source": fill_source,
                   "required_budget": dict(required_budget or {}),
                   "telemetry": dict(telemetry or {})}
        frame = self._frame("MSG_COUNTER_BUDGET", self.worker_did, key, payload, {"PROPOSED", "CHALLENGED"})
        self.pending_counter = {"fill_source": fill_source, **payload,
                                "verified_status": status}
        self.state = "COUNTERED"
        return frame

    # -- worker: escalate uncertain -------------------------------------------
    @staticmethod
    def _validate_escalation_fields(question_schema, finite_options, blocking_ambiguity):
        """Shared local/wire escalation validation (R2 items 1-2, one helper)."""
        if not isinstance(question_schema, dict):
            raise NegotiationError("question_schema must be a dict")
        if (not isinstance(finite_options, list) or not finite_options
                or any(not isinstance(o, str) or not o.strip() for o in finite_options)):
            raise NegotiationError(
                "finite_options must be a non-empty list of non-empty strings")
        if not isinstance(blocking_ambiguity, str) or not blocking_ambiguity.strip():
            raise NegotiationError("blocking_ambiguity must be a non-empty string")
        for _s in list(finite_options) + [blocking_ambiguity]:
            try:
                _s.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise NegotiationError(
                    "escalation fields must be valid UTF-8 text") from exc

    def escalate_uncertain(self, key, question_schema, finite_options, blocking_ambiguity):
        _schema = {} if question_schema is None else question_schema
        self._validate_escalation_fields(_schema, finite_options, blocking_ambiguity)
        payload = {"target": self.hole_name, "question_schema": dict(_schema),
                   "finite_options": list(finite_options), "blocking_ambiguity": blocking_ambiguity}
        frame = self._frame("MSG_ESCALATE_UNCERTAIN", self.worker_did, key, payload, {"PROPOSED"})
        self.escalation = payload
        self.state = "ESCALATED"
        return frame

    # -- architect: accept policy / answer escalation --------------------------
    @staticmethod
    def _validate_policy_types(revised_pre, revised_post, budget_override, clarification):
        for _nm, _v in (("revised_pre", revised_pre), ("revised_post", revised_post)):
            if _v is not None and (not isinstance(_v, list)
                                   or any(not isinstance(c, str) or not c.strip() for c in _v)):
                raise NegotiationError(f"{_nm} must be a list of non-empty strings or None")
        if budget_override is not None and (not NegotiationSession._is_str_str_dict(budget_override)
                                            or any(not k.strip() or not v.strip()
                                                   for k, v in budget_override.items())):
            raise NegotiationError("budget_override must be dict[str, str] with non-empty entries or None")
        if clarification is not None and not isinstance(clarification, str):
            raise NegotiationError("clarification must be str or None")

    def accept_policy(self, key, decision, revised_pre=None, revised_post=None,
                      budget_override=None, clarification=None):
        if decision not in ("accept", "reject"):
            raise NegotiationError(f"unknown accept_policy decision {decision!r}")
        self._validate_policy_types(revised_pre, revised_post, budget_override, clarification)
        payload = {"target": self.hole_name, "decision": decision,
                   "revised_pre": list(revised_pre) if revised_pre is not None else None,
                   "revised_post": list(revised_post) if revised_post is not None else None,
                   "budget_override": dict(budget_override) if budget_override else None,
                   "clarification": clarification}
        frame = self._frame("MSG_ACCEPT_POLICY", self.architect_did, key, payload,
                            {"CHALLENGED", "COUNTERED", "ESCALATED", "PROPOSED"})
        self._apply_policy_payload(payload)
        return frame

    def _apply_policy_payload(self, payload):
        self._validate_policy_types(payload.get("revised_pre"), payload.get("revised_post"),
                                     payload.get("budget_override"), payload.get("clarification"))
        decision = payload.get("decision")
        if decision == "reject":
            self.state = "CLOSED_REJECTED"
            return
        if decision != "accept":
            raise NegotiationError(f"unknown accept_policy decision {decision!r}")
        hole = self._hole()
        if payload.get("revised_pre") is not None:
            hole.spec.pre = list(payload["revised_pre"])
        if payload.get("revised_post") is not None:
            hole.spec.post = list(payload["revised_post"])
        if payload.get("budget_override"):
            hole.budget.update(payload["budget_override"])
        # Record the motivating challenge/counter in the journal lineage.
        self.journal_rejected.append({
            "rejected_attempt_sha256": hashlib.sha256(
                canonical_json({"challenge": self.challenge_record,
                                "counter": (self.pending_counter or {}).get("fill_sha256", "")}
                               ).encode("utf-8")).hexdigest(),
            "delta_stage": (self.challenge_record.get("kind") or "COUNTER_BUDGET"),
            "z3_witness": dict(self.challenge_record.get("witness") or {}),
            "fault_slice": []})
        self.state = "ACCEPTED_COUNTER" if (self.pending_counter and payload.get("budget_override")) else "PROPOSED"
        self.pending_counter = None
        self.escalation = None

    def receive_frame(self, frame, expected_from):
        """Apply a peer frame received over the wire (Phase 33).

        Signature, closed envelope, expected sender DID and session
        state are all verified before any transition; a failed
        challenge proof received from the worker costs the same
        quota strike as a locally submitted one.
        """
        if self.state == "CLOSED_REJECTED":
            raise NegotiationStateError("session closed (rejected); cannot receive frames")
        if self.state == "BLOCKED":
            raise NegotiationStateError("worker quota exhausted; cannot receive frames")
        if not verify_frame(frame, self.trust_store):
            raise NegotiationError("received frame signature/envelope does not verify (fail-closed)")
        kind = frame.get("kind")
        payload = frame.get("payload") or {}
        sender = str(frame.get("from", ""))
        if sender != expected_from:
            raise NegotiationError(
                f"frame from {sender!r} != expected peer {expected_from!r} (fail-closed)")
        if payload.get("target") != self.hole_name:
            raise NegotiationError(
                f"frame targets {payload.get('target')!r}, this session is "
                f"{self.hole_name} (fail-closed, BF33-PEER-02)")

        def _expect(want):
            if sender != want:
                raise NegotiationError(
                    f"{kind} must come from {want}, got {sender!r} (fail-closed)")

        def _require_state(allowed):
            if self.state not in allowed:
                raise NegotiationStateError(
                    f"{kind} requires state {sorted(allowed)}, session is {self.state}")

        if kind == "MSG_PROPOSE_SPEC":
            _expect(self.architect_did)
            _require_state({"OPEN", "PROPOSED", "CHALLENGED", "COUNTERED", "ESCALATED"})
            _ctx = payload.get("context")
            _csha = payload.get("context_sha256")
            if not isinstance(_ctx, str) or not isinstance(_csha, str):
                raise NegotiationError(
                    "propose frame context/context_sha256 must be str (fail-closed)")
            try:
                _ctx_bytes = _ctx.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise NegotiationError(
                    "propose context must be valid UTF-8 text (fail-closed)") from exc
            if hashlib.sha256(_ctx_bytes).hexdigest() != _csha:
                raise NegotiationError(
                    "propose frame context_sha256 does not match context (fail-closed)")
            # BF34-PEER-01: the hash must also bind to THIS session's
            # local context pack (same program/hole, budget from the
            # pack header) — self-consistent foreign contexts fail.
            _hdr = re.search(r"BUDGET_TOKENS: \d+ / (\d+)", _ctx)
            if _hdr is None:
                raise NegotiationError(
                    "propose context carries no BUDGET_TOKENS header (fail-closed)")
            _local_pack = build_context_pack(self.prog, self.hole_name, int(_hdr.group(1)))
            if _local_pack != _ctx:
                raise NegotiationError(
                    "propose context does not match this session's local "
                    "context pack (fail-closed)")
            self.context_text = _ctx
            self.context_sha256 = _csha
            self.state = "PROPOSED"
            return frame
        if kind == "MSG_CHALLENGE_SPEC":
            _expect(self.worker_did)
            _require_state({"PROPOSED"})
            ck = payload.get("challenge_kind")
            wit = payload.get("witness")
            if not isinstance(ck, str) or ck not in CHALLENGE_KINDS:
                self._register_strike(payload, f"unknown challenge_kind {ck!r}")
            if not isinstance(wit, dict) or any(
                    not isinstance(k, str) or not isinstance(v, int) or isinstance(v, bool)
                    for k, v in wit.items()):
                self._register_strike(payload, "witness must be dict[str, int]")
            rs = payload.get("required_steps")
            if rs is not None and (not isinstance(rs, int) or isinstance(rs, bool)):
                self._register_strike(payload, "required_steps must be int or None")
            ok, why = self._verify_challenge(ck, wit, None, rs)
            if not ok:
                self._register_strike(payload, why)
            self.challenge_record = {"kind": ck, "witness": dict(wit), "why": why}
            self.state = "CHALLENGED"
            return frame
        if kind == "MSG_COUNTER_BUDGET":
            _expect(self.worker_did)
            _require_state({"PROPOSED", "CHALLENGED"})
            try:
                _status = self._verify_counter_payload(payload)
            except NegotiationError as exc:
                # Anti-DoS/quota parity with challenges: a wire counter
                # that is missing, oversized, hash-mismatched or fails
                # the Z3 proof costs a strike, so spam cannot force
                # unbounded re-execution for free.
                self._register_strike(payload, str(exc))
            self.pending_counter = {**dict(payload), "verified_status": _status}
            self.state = "COUNTERED"
            return frame
        if kind == "MSG_ESCALATE_UNCERTAIN":
            _expect(self.worker_did)
            _require_state({"PROPOSED"})
            self._validate_escalation_fields(payload.get("question_schema"),
                                             payload.get("finite_options"),
                                             payload.get("blocking_ambiguity"))
            self.escalation = dict(payload)
            self.state = "ESCALATED"
            return frame
        if kind == "MSG_ACCEPT_POLICY":
            _expect(self.architect_did)
            _require_state({"CHALLENGED", "COUNTERED", "ESCALATED", "PROPOSED"})
            self._apply_policy_payload(payload)
            return frame
        raise NegotiationError(f"unknown negotiation frame kind {kind!r} (fail-closed)")

    def answer_escalation(self, key, clarification, revised_pre=None, revised_post=None):
        return self.accept_policy(key, "accept", revised_pre=revised_pre,
                                  revised_post=revised_post, clarification=clarification)

    # -- journal ---------------------------------------------------------------
    def export_journal(self, signing_key=None):
        return build_journal(
            capsule_merkle_id=("#h3_" + hashlib.sha256(
                repr(self._hole()).encode("utf-8")).hexdigest()[:32]),
            generator={"agent_did": self.worker_did, "model_id": "negotiation-worker",
                       "temperature": 0.0, "seed": 0,
                       "channel": (self.tls_binding.to_dict() if self.tls_binding else
                                   {"kind": "in-process-modelled",
                                    "authenticated_channel": True})},
            context_sha256=self.context_sha256,
            rejected_attempts=list(self.journal_rejected),
            pinned_tests_lineage=[],
            private_key=signing_key, signer_did=self.architect_did if signing_key else "")


def encode_negotiation_frame(frame) -> bytes:
    """Encode a signed negotiation frame over the !AXIOM-MSG v0.3 wire type."""
    from .net_swarm import encode_axiom_msg
    kind = frame.get("kind", "")
    msg_type = _WIRE_TYPES.get(kind, 0x7F)
    return encode_axiom_msg(msg_type, frame)


_WIRE_TYPES = {
    "MSG_PROPOSE_SPEC": 0x30,
    "MSG_CHALLENGE_SPEC": 0x31,
    "MSG_COUNTER_BUDGET": 0x32,
    "MSG_ESCALATE_UNCERTAIN": 0x33,
    "MSG_ACCEPT_POLICY": 0x34,
}
