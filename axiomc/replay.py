"""
Deterministic Execution Record & Bit-for-Bit Offline Replay (`axiomc/replay.py` — Phase 11 v0.11.0).
"""
import base64
from dataclasses import asdict, dataclass, field
import hashlib
import json
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .tiers import VerdictStatus
from .ast_nodes import ProgramAST
from .codegen_c import _c_ident
from .codegen_wasm import generate_wasm_module
from .infer_bridge import DeterministicMockBackend, InferBackend, InferOutput
from .ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_v3_binary
from .lexer_parser import parse_l1
from .merkle_cache import AxiomMerkleCache
from .telemetry import ERR_NAMES, TAG_NAMES
from .wasm_vm import AxiomWasmVM


class ReplayError(Exception):
    pass


class ReplayIntegrityError(ReplayError):
    pass


class ReplayDivergenceError(ReplayError):
    pass


def _canon_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass
class BoundaryEvent:
    seq: int
    kind: str  # "INFER" | "EXTERN" | "CAP"
    target: str
    args: List[Any]
    output: Dict[str, Any]
    prev_hash: str
    event_hash: str


def _compute_event_hash(seq: int, kind: str, target: str, args: List[Any], output: Dict[str, Any], prev_hash: str) -> str:
    payload = {"args": args, "kind": kind, "output": output, "prev_hash": prev_hash, "seq": seq, "target": target}
    return hashlib.sha256(_canon_json(payload)).hexdigest()


@dataclass
class ExecutionTape:
    tape_version: str
    program_l0_hex: str
    node_name: str
    node_merkle_hash: str
    int_args: List[Any]
    str_arg_b64: str
    events: List[BoundaryEvent] = field(default_factory=list)
    expected_outcome: Dict[str, int] = field(default_factory=dict)
    expected_boundaries: Dict[str, int] = field(default_factory=dict)
    tape_merkle_root: str = ""
    signature: str = ""
    signer_did: str = ""

    def to_dict(self) -> Dict:
        return {
            "tape_version": self.tape_version,
            "program_l0_hex": self.program_l0_hex,
            "node_name": self.node_name,
            "node_merkle_hash": self.node_merkle_hash,
            "int_args": self.int_args,
            "str_arg_b64": self.str_arg_b64,
            "events": [asdict(e) for e in self.events],
            "expected_outcome": self.expected_outcome,
            "expected_boundaries": self.expected_boundaries,
            "tape_merkle_root": self.tape_merkle_root,
            "signature": self.signature,
            "signer_did": self.signer_did,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True)

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as wf:
            wf.write(self.to_json() + "\n")

    @classmethod
    def from_dict(cls, d: Dict) -> "ExecutionTape":
        evs = [BoundaryEvent(**e) for e in d.get("events", [])]
        return cls(
            tape_version=d["tape_version"],
            program_l0_hex=d["program_l0_hex"],
            node_name=d["node_name"],
            node_merkle_hash=d["node_merkle_hash"],
            int_args=list(d["int_args"]),
            str_arg_b64=d["str_arg_b64"],
            events=evs,
            expected_outcome=dict(d["expected_outcome"]),
            expected_boundaries=dict(d["expected_boundaries"]),
            tape_merkle_root=d["tape_merkle_root"],
            signature=d.get("signature", ""),
            signer_did=d.get("signer_did", ""),
        )

    @classmethod
    def load(cls, path: str) -> "ExecutionTape":
        with open(path, "r", encoding="utf-8") as rf:
            return cls.from_dict(json.load(rf))


def _compute_tape_merkle_root(
    tape_version: str,
    program_l0_hex: str,
    node_name: str,
    node_merkle_hash: str,
    int_args: List[Any],
    str_arg_b64: str,
    tail_event_hash: str,
    expected_outcome: Dict[str, int],
    expected_boundaries: Dict[str, int],
) -> str:
    root_obj = {
        "expected_boundaries": expected_boundaries,
        "expected_outcome": expected_outcome,
        "int_args": int_args,
        "node_merkle_hash": node_merkle_hash,
        "node_name": node_name,
        "program_l0_sha256": hashlib.sha256(bytes.fromhex(program_l0_hex)).hexdigest(),
        "str_arg_b64": str_arg_b64,
        "tail_event_hash": tail_event_hash,
        "tape_version": tape_version,
    }
    return hashlib.sha256(_canon_json(root_obj)).hexdigest()


class _RecordingInferBackend(InferBackend):
    def __init__(self, inner: InferBackend, log_fn: Callable[[str, str, List[Any], Dict[str, Any]], None]):
        self.inner = inner
        self.log_fn = log_fn

    def infer(self, decl, input_text: str, aux_arg: int) -> InferOutput:
        out = self.inner.infer(decl, input_text, aux_arg)
        self.log_fn("INFER", decl.name, [input_text, int(aux_arg)], {
            "value": int(out.value),
            "token_logprobs": [float(x) for x in out.token_logprobs],
            "raw_text": out.raw_text,
            "timed_out": bool(out.timed_out),
        })
        return out


def record_execution(
    src_or_prog,
    node_name: Optional[str] = None,
    int_args: Optional[List[Any]] = None,
    str_arg: str = "",
    infer_backend: Optional[InferBackend] = None,
    cap_handler: Optional[Callable] = None,
    extern_handlers: Optional[Dict[str, Callable]] = None,
    cache: Optional[AxiomMerkleCache] = None,
    policy=None,
    signing_key=None,
    signer_did: str = "",
) -> ExecutionTape:
    prog = parse_l1(src_or_prog) if isinstance(src_or_prog, str) else src_or_prog
    l0_hex = encode_l0_v3_binary(prog).hex()
    tn = prog.nodes[0] if node_name is None else next(n for n in prog.nodes if n.name == node_name)
    nh = compute_node_merkle_hash(tn)
    i_args = list(int_args or [])
    s_b64 = base64.b64encode(str_arg.encode("utf-8")).decode("ascii")

    events: List[BoundaryEvent] = []

    def _append_event(kind: str, target: str, args_l: List[Any], out_d: Dict[str, Any]) -> None:
        seq = len(events)
        prev_h = events[-1].event_hash if events else ("0" * 64)
        ev_h = _compute_event_hash(seq, kind, target, args_l, out_d, prev_h)
        events.append(BoundaryEvent(seq=seq, kind=kind, target=target, args=args_l, output=out_d, prev_hash=prev_h, event_hash=ev_h))

    rec_infer = _RecordingInferBackend(infer_backend or DeterministicMockBackend(), _append_event)

    def _rec_cap(cid: int, oid: int, a0: int, a1: int) -> int:
        rv = int(cap_handler(cid, oid, a0, a1)) if cap_handler else int(a0)
        _append_event("CAP", f"cap:{cid}:{oid}", [int(cid), int(oid), int(a0), int(a1)], {"ret_val": rv})
        return rv

    rec_externs: Optional[Dict[str, Callable]] = None
    if extern_handlers is not None:
        rec_externs = {}
        for ext in prog.externs:
            orig_fn = extern_handlers.get(ext.name) or extern_handlers.get(ext.symbol)
            if orig_fn is not None:
                def _make_wrap(ename: str, fn: Callable):
                    def _wrapped(*eargs):
                        arg_list = [int(x) for x in eargs]
                        rv = int(fn(*arg_list))
                        _append_event("EXTERN", ename, arg_list, {"ret_val": rv, "status": 0})
                        return rv
                    return _wrapped
                rec_externs[ext.name] = _make_wrap(ext.name, orig_fn)

    c_engine = cache or AxiomMerkleCache()
    res, tel, _, _ = c_engine.invoke_node(
        prog, node_name=tn.name, int_args=i_args, str_arg=str_arg,
        infer_backend=rec_infer, cap_handler=_rec_cap, extern_handlers=rec_externs, policy=policy,
    )

    exp_out = {"tag": int(res.tag), "err_code": int(res.err_code), "val": int(res.val)}
    exp_bnd = {
        "guard_checks": int(tel.guard_checks),
        "guard_trips": int(tel.guard_trips),
        "gate_checks": int(tel.gate_checks),
        "gate_trips": int(tel.gate_trips),
        "infer_calls": int(tel.infer_calls),
        "cap_calls": int(tel.cap_calls),
        "extern_calls": int(tel.extern_calls),
        "steps_executed": int(tel.steps_executed),
        "tasks_spawned": int(tel.tasks_spawned),
        "tasks_awaited": int(tel.tasks_awaited),
        "stream_sends": int(tel.stream_sends),
        "stream_recvs": int(tel.stream_recvs),
        "tx_commits": int(tel.tx_commits),
        "tx_rollbacks": int(tel.tx_rollbacks),
    }
    tail_h = events[-1].event_hash if events else ("0" * 64)
    root_h = _compute_tape_merkle_root("0.1", l0_hex, tn.name, nh, i_args, s_b64, tail_h, exp_out, exp_bnd)
    _sig_b64, _signer = "", ""
    if signing_key is not None:
        if not signer_did:
            raise ValueError("signer_did is required when signing_key is provided")
        from .ucan import ed25519_priv_from_material
        _priv = signing_key if hasattr(signing_key, "sign") else ed25519_priv_from_material(signing_key)
        _sig_b64 = base64.b64encode(_priv.sign(bytes.fromhex(root_h))).decode("ascii")
        _signer = signer_did
    return ExecutionTape(
        tape_version="0.1",
        program_l0_hex=l0_hex,
        node_name=tn.name,
        node_merkle_hash=nh,
        int_args=i_args,
        str_arg_b64=s_b64,
        events=events,
        expected_outcome=exp_out,
        expected_boundaries=exp_bnd,
        tape_merkle_root=root_h,
        signature=_sig_b64,
        signer_did=_signer,
    )


def verify_tape_integrity(tape: ExecutionTape) -> ProgramAST:
    if tape.tape_version != "0.1":
        raise ReplayIntegrityError(f"Unsupported tape_version '{tape.tape_version}'")
    prev_h = "0" * 64
    for idx, ev in enumerate(tape.events):
        if ev.seq != idx or ev.prev_hash != prev_h:
            raise ReplayIntegrityError(f"Broken event chain linkage at seq={ev.seq}")
        expected_ev_h = _compute_event_hash(ev.seq, ev.kind, ev.target, ev.args, ev.output, prev_h)
        if ev.event_hash != expected_ev_h:
            raise ReplayIntegrityError(f"Tampered boundary event at seq={idx} ({ev.kind} {ev.target})")
        prev_h = ev.event_hash

    try:
        l0_bytes = bytes.fromhex(tape.program_l0_hex)
    except ValueError as exc:
        raise ReplayIntegrityError(f"Corrupted hex L0 in tape: {exc}")

    expected_root = _compute_tape_merkle_root(
        tape.tape_version, tape.program_l0_hex, tape.node_name, tape.node_merkle_hash,
        tape.int_args, tape.str_arg_b64, prev_h, tape.expected_outcome, tape.expected_boundaries,
    )
    if tape.tape_merkle_root != expected_root:
        raise ReplayIntegrityError(
            f"Tape Merkle root mismatch: declared {tape.tape_merkle_root[:16]}... != computed {expected_root[:16]}..."
        )

    try:
        prog = decode_l0_binary(l0_bytes)
    except ValueError as exc:
        raise ReplayIntegrityError(f"Embedded L0 binary failed integrity check: {exc}")

    matches = [n for n in prog.nodes if n.name == tape.node_name]
    if not matches:
        raise ReplayIntegrityError(f"Target node '{tape.node_name}' missing from embedded L0 program")
    actual_nh = compute_node_merkle_hash(matches[0])
    if actual_nh != tape.node_merkle_hash:
        raise ReplayIntegrityError(f"Capsule Merkle hash mismatch: {actual_nh} != {tape.node_merkle_hash}")
    return prog


@dataclass
class ReplayVerificationReport:
    status: str
    node_name: str
    node_merkle_hash: str
    tape_merkle_root: str
    events_replayed: int
    targets_verified: List[str]
    outcome: Dict[str, int]
    receipt_text: str


class _ReplayInferOracle(InferBackend):
    def __init__(self, cursor: List[int], events: List[BoundaryEvent]):
        self._cursor = cursor
        self._events = events

    def infer(self, decl, input_text: str, aux_arg: int) -> InferOutput:
        idx = self._cursor[0]
        if idx >= len(self._events):
            raise ReplayDivergenceError(f"Unexpected extra INFER '{decl.name}' beyond recorded tape length ({len(self._events)})")
        ev = self._events[idx]
        if ev.kind != "INFER" or ev.target != decl.name or ev.args != [input_text, int(aux_arg)]:
            raise ReplayDivergenceError(
                f"Boundary divergence at seq={idx}: expected {ev.kind} {ev.target}{ev.args}, got INFER {decl.name}{[input_text, int(aux_arg)]}"
            )
        self._cursor[0] += 1
        return InferOutput(
            value=int(ev.output["value"]),
            token_logprobs=[float(x) for x in ev.output["token_logprobs"]],
            raw_text=str(ev.output.get("raw_text", "")),
            timed_out=bool(ev.output.get("timed_out", False)),
        )


def _verify_tape_signature(tape: ExecutionTape, trusted_pubkeys=None, root_key=None, require_signature: bool = False) -> None:
    """Phase 24 (P0-23): Ed25519 signature over the tape Merkle root.
    Unsigned tapes are accepted only in legacy mode
    (require_signature=False); a present-but-invalid signature, or a
    signed tape with no configured trust anchor, always fails."""
    if not tape.signature:
        if require_signature:
            raise ReplayIntegrityError("unsigned tape rejected (signature required)")
        return
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from .ucan import ed25519_priv_from_material, ed25519_pub_raw
    pub_raw = None
    if trusted_pubkeys is not None and tape.signer_did in trusted_pubkeys:
        pub_raw = ed25519_pub_raw(trusted_pubkeys[tape.signer_did])
    elif root_key is not None:
        pub_raw = ed25519_pub_raw(ed25519_priv_from_material(root_key).public_key())
    else:
        raise ReplayIntegrityError("signed tape but no trusted keys configured (fail-closed)")
    try:
        sig = base64.b64decode(tape.signature, validate=True)
        Ed25519PublicKey.from_public_bytes(pub_raw).verify(sig, bytes.fromhex(tape.tape_merkle_root))
    except InvalidSignature as exc:
        raise ReplayIntegrityError(f"tape signature verification failed: {exc}")
    except Exception as exc:
        raise ReplayIntegrityError(f"tape signature malformed: {exc}")


def replay_execution(
    tape: ExecutionTape,
    targets: Sequence[str] = ("c11", "wasm"),
    cache: Optional[AxiomMerkleCache] = None,
    policy=None,
    trusted_pubkeys=None,
    root_key=None,
    require_signature: bool = False,
) -> ReplayVerificationReport:
    # Phase 24 (P0-23): empty/unknown targets never verify vacuously,
    # the tape signature (when required/present) must verify, and SMT
    # re-verification runs before ANY backend replay (incl. wasm-only).
    _allowed_targets = ("c11", "wasm")
    if not targets:
        raise ReplayError("replay targets empty: no backend selected (fail-closed)")
    _unknown = [t for t in targets if t not in _allowed_targets]
    if _unknown:
        raise ReplayError(f"unknown replay targets: {_unknown} (allowed: {', '.join(_allowed_targets)})")
    prog = verify_tape_integrity(tape)
    _verify_tape_signature(tape, trusted_pubkeys=trusted_pubkeys, root_key=root_key, require_signature=require_signature)
    from .smt_verifier import is_accepted_verdict as _is_acc, verify_program_smt as _vpsmt
    for _sr in _vpsmt(prog):
        if not _is_acc(_sr.status):
            raise ReplayIntegrityError(f"pre-replay SMT verification failed for {_sr.node_name}: {_sr.delta_report or _sr.status}")
    raw_str_bytes = base64.b64decode(tape.str_arg_b64)
    str_arg = raw_str_bytes.decode("utf-8", errors="replace")
    verified_targets: List[str] = []

    if "c11" in targets:
        cursor = [0]
        inf_oracle = _ReplayInferOracle(cursor, tape.events)

        def _cap_oracle(cid: int, oid: int, a0: int, a1: int) -> int:
            idx = cursor[0]
            if idx >= len(tape.events):
                raise ReplayDivergenceError(f"Extra CAP call cap:{cid}:{oid} beyond tape")
            ev = tape.events[idx]
            got_args = [int(cid), int(oid), int(a0), int(a1)]
            if ev.kind != "CAP" or ev.target != f"cap:{cid}:{oid}" or ev.args != got_args:
                raise ReplayDivergenceError(f"CAP divergence at seq={idx}: expected {ev.target}{ev.args}, got {got_args}")
            cursor[0] += 1
            return int(ev.output["ret_val"])

        ext_oracles: Optional[Dict[str, Callable]] = {} if prog.externs else None
        if ext_oracles is not None:
            for ext in prog.externs:
                def _make_ext_oracle(ename: str):
                    def _ext_fn(*eargs):
                        idx = cursor[0]
                        if idx >= len(tape.events):
                            raise ReplayDivergenceError(f"Extra EXTERN call '{ename}' beyond tape")
                        ev = tape.events[idx]
                        got_a = [int(x) for x in eargs]
                        if ev.kind != "EXTERN" or ev.target != ename or ev.args != got_a:
                            raise ReplayDivergenceError(
                                f"EXTERN divergence at seq={idx}: expected {ev.target}{ev.args}, got {ename}{got_a}"
                            )
                        cursor[0] += 1
                        return int(ev.output["ret_val"])
                    return _ext_fn
                ext_oracles[ext.name] = _make_ext_oracle(ext.name)

        c_engine = cache or AxiomMerkleCache()
        res_c, tel_c, _, _ = c_engine.invoke_node(
            prog, node_name=tape.node_name, int_args=tape.int_args, str_arg=str_arg,
            infer_backend=inf_oracle, cap_handler=_cap_oracle, extern_handlers=ext_oracles,
            raw_str_bytes=raw_str_bytes, policy=policy,
        )
        if cursor[0] != len(tape.events):
            raise ReplayDivergenceError(f"C11 replay consumed {cursor[0]}/{len(tape.events)} recorded boundary events")

        got_c = {"tag": int(res_c.tag), "err_code": int(res_c.err_code), "val": int(res_c.val)}
        if got_c != tape.expected_outcome:
            raise ReplayDivergenceError(f"C11 outcome divergence: {got_c} != expected {tape.expected_outcome}")

        for bk in ("guard_checks", "guard_trips", "gate_checks", "gate_trips", "infer_calls", "cap_calls", "extern_calls", "steps_executed"):
            if bk in tape.expected_boundaries and int(getattr(tel_c, bk)) != int(tape.expected_boundaries[bk]):
                raise ReplayDivergenceError(
                    f"C11 telemetry boundary '{bk}' diverged: {getattr(tel_c, bk)} != {tape.expected_boundaries[bk]}"
                )
        verified_targets.append("c11")

    if "wasm" in targets:
        tn = next(n for n in prog.nodes if n.name == tape.node_name)
        has_low_conf_infer = tape.expected_outcome.get("err_code") in (1002, 1008, 1011)
        if not has_low_conf_infer:
            wart = generate_wasm_module(prog)
            w_cursor = [0]
            host_imps: Dict[Tuple[str, str], Callable] = {}

            for ext in prog.externs:
                mod_n = f"axiom:{_c_ident(ext.cap)}"
                def _mk_w_ext(ename: str):
                    def _wfn(*wargs):
                        idx = w_cursor[0]
                        if idx >= len(tape.events):
                            raise ReplayDivergenceError(f"Wasm extra EXTERN '{ename}' beyond tape")
                        ev = tape.events[idx]
                        got_a = [int(x) for x in wargs]
                        if ev.kind != "EXTERN" or ev.target != ename or ev.args != got_a:
                            raise ReplayDivergenceError(f"Wasm EXTERN divergence at seq={idx}: {ename}{got_a} != {ev.target}{ev.args}")
                        w_cursor[0] += 1
                        return int(ev.output["ret_val"])
                    return _wfn
                host_imps[(mod_n, ext.symbol)] = _mk_w_ext(ext.name)

            for inf in prog.infers:
                def _mk_w_inf(iname: str):
                    def _wfn(_arg0: int) -> int:
                        idx = w_cursor[0]
                        if idx >= len(tape.events):
                            raise ReplayDivergenceError(f"Wasm extra INFER '{iname}' beyond tape")
                        ev = tape.events[idx]
                        if ev.kind != "INFER" or ev.target != iname:
                            raise ReplayDivergenceError(f"Wasm INFER divergence at seq={idx}")
                        w_cursor[0] += 1
                        return int(ev.output["value"])
                    return _wfn
                host_imps[("axiom:infer", _c_ident(inf.name))] = _mk_w_inf(inf.name)

            for mod_n, fld_n, _arity in wart.imports:
                if (mod_n, fld_n) not in host_imps:
                    def _mk_w_cap():
                        def _wfn(a0: int, a1: int) -> int:
                            idx = w_cursor[0]
                            if idx >= len(tape.events) or tape.events[idx].kind != "CAP":
                                raise ReplayDivergenceError(f"Wasm CAP divergence at seq={idx}")
                            ev = tape.events[idx]
                            if [int(a0), int(a1)] != ev.args[2:4]:
                                raise ReplayDivergenceError(f"Wasm CAP args divergence at seq={idx}")
                            w_cursor[0] += 1
                            return int(ev.output["ret_val"])
                        return _wfn
                    host_imps[(mod_n, fld_n)] = _mk_w_cap()

            w_args = list(tape.int_args)
            if prog.profile == "@finance":
                from .multi_theory import decimal_literal_to_scaled_int, get_node_decimal_scale
                sc = get_node_decimal_scale(tn)
                w_args = [decimal_literal_to_scaled_int(str(v), sc) if isinstance(v, float) else int(v) for v in w_args]

            wres = AxiomWasmVM(wart.wasm_bytes, host_imports=host_imps).invoke(tn.name, w_args)
            if w_cursor[0] != len(tape.events):
                raise ReplayDivergenceError(f"Wasm replay consumed {w_cursor[0]}/{len(tape.events)} boundary events")
            got_w = {"tag": int(wres.tag), "err_code": int(wres.err_code), "val": int(wres.val)}
            if got_w != tape.expected_outcome:
                raise ReplayDivergenceError(f"Wasm outcome divergence: {got_w} != expected {tape.expected_outcome}")
            verified_targets.append("wasm")

    t_name = TAG_NAMES.get(tape.expected_outcome["tag"], str(tape.expected_outcome["tag"]))
    e_name = ERR_NAMES.get(tape.expected_outcome["err_code"], str(tape.expected_outcome["err_code"]))
    receipt = (
        f"!AXIOM-REPLAY-RECEIPT v0.1\n"
        f"STATUS:      VERIFIED_DETERMINISTIC ✓\n"
        f"TARGET:      @node {tape.node_name} ({tape.node_merkle_hash})\n"
        f"TAPE_ROOT:   {tape.tape_merkle_root}\n"
        f"BOUNDARIES:  {len(tape.events)} recorded event(s) replayed offline (0 DB / 0 LLM / 0 Net)\n"
        f"BACKENDS:    {', '.join(verified_targets)} (bit-for-bit parity)\n"
        f"OUTCOME:     {t_name}(val={tape.expected_outcome['val']}, err={e_name})"
    )
    return ReplayVerificationReport(
        status=VerdictStatus.VERIFIED_DETERMINISTIC,
        node_name=tape.node_name,
        node_merkle_hash=tape.node_merkle_hash,
        tape_merkle_root=tape.tape_merkle_root,
        events_replayed=len(tape.events),
        targets_verified=verified_targets,
        outcome=tape.expected_outcome,
        receipt_text=receipt,
    )
