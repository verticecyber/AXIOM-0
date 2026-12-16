"""Central tier/status point (Phase 26 corrective rounds 7-8).

BF26-R6-PEER-01 structural correction: reserved tier tokens and verdict
statuses are BORN only here, as closed StrEnum vocabularies. Surfaces
(MCP, registry, graph, LSP, swarm, synth, CLI, native) consume these
members; no surface assembles a reserved status by string construction.
Provenance (round 8): formal births require ``SmtEvidence`` minted by
the private capability ``_mint_evidence`` at verifier-internal points
that just executed a solver check — there is no public mint, direct
``SmtEvidence`` construction raises, and ``_derived_formal_status``
takes evidence, never a bare enum/string basis. Deliberate in-process
forgery (pickle, ``object.__new__``, monkeypatch, reading this module's
privates) is the declared residual of the registered threat model.
Enum members are ``str`` subclass values, so wire formats, JSON
serialization and equality with plain strings are unchanged.

C twin: ``AX_TIER_*`` / ``AX_STATUS_REJECTED`` macros in
``axiom_native.c`` (``native/`` and its byte-identical ``axiomc/data/``
copy) are the native central token definitions.
"""
from dataclasses import dataclass, field
from enum import StrEnum


class DeclaredTier(StrEnum):
    SMT_PROVED = "SMT_PROVED"
    FUZZ_BOUNDED = "FUZZ_BOUNDED"
    FUZZ_100K = "FUZZ_100K"
    RUNTIME_CHECKED = "RUNTIME_CHECKED"


class VerdictStatus(StrEnum):
    PROVED = "PROVED"
    EQUIV_PROVED = "EQUIV_PROVED"
    EQUIV_FUZZ_BOUNDED = "EQUIV_FUZZ_BOUNDED"
    SYNTHESIZED_PROVED = "SYNTHESIZED_PROVED"
    SYNTHESIZED_STATIC_ONLY = "SYNTHESIZED_STATIC_ONLY"
    APPLIED_PROVED = "APPLIED_PROVED"
    APPLIED_FUZZ_BOUNDED = "APPLIED_FUZZ_BOUNDED"
    APPLIED_RUNTIME_GUARDED = "APPLIED_RUNTIME_GUARDED"
    APPLIED_RUNTIME_CHECKED = "APPLIED_RUNTIME_CHECKED"
    APPLIED_VERIFIED_MIXED_TIERS = "APPLIED_VERIFIED_MIXED_TIERS"
    APPLIED_VALIDATED = "APPLIED_VALIDATED"
    OPEN_PROVED = "OPEN_PROVED"
    OPEN_VERIFIED_FUZZ_BOUNDED = "OPEN_VERIFIED_FUZZ_BOUNDED"
    OPEN_VERIFIED_RUNTIME_CHECKED = "OPEN_VERIFIED_RUNTIME_CHECKED"
    OPEN_RUNTIME_GUARDED = "OPEN_RUNTIME_GUARDED"
    OPEN_VERIFIED_MIXED_TIERS = "OPEN_VERIFIED_MIXED_TIERS"
    OPEN_WITH_ERRORS = "OPEN_WITH_ERRORS"
    OPEN_EMPTY = "OPEN_EMPTY"
    REANCHORED_PROVED = "REANCHORED_PROVED"
    PUBLISHED = "PUBLISHED"
    PUBLISHED_SMT_PROVED = "PUBLISHED_SMT_PROVED"
    PUBLISHED_FUZZ_BOUNDED = "PUBLISHED_FUZZ_BOUNDED"
    PUBLISHED_RUNTIME_GUARDED = "PUBLISHED_RUNTIME_GUARDED"
    PUBLISHED_RUNTIME_CHECKED = "PUBLISHED_RUNTIME_CHECKED"
    PUBLISHED_MIXED_TIERS = "PUBLISHED_MIXED_TIERS"
    VERIFIED_FUZZ_BOUNDED = "VERIFIED_FUZZ_BOUNDED"
    VERIFIED_RUNTIME_CHECKED = "VERIFIED_RUNTIME_CHECKED"
    VERIFIED_MIXED_TIERS = "VERIFIED_MIXED_TIERS"
    VERIFIED_DETERMINISTIC = "VERIFIED_DETERMINISTIC"
    RUNTIME_GUARDED = "RUNTIME_GUARDED"
    FUZZ_BOUNDED_5K_OK = "FUZZ_BOUNDED_5K_OK"
    RUNTIME_CHECKED_ONLY = "RUNTIME_CHECKED_ONLY"
    PARTIAL_REJECTED = "PARTIAL_REJECTED"
    INCONCLUSIVE_PARTIAL = "INCONCLUSIVE_PARTIAL"
    NO_OUTPUT_PROPERTY = "NO_OUTPUT_PROPERTY"
    UNKNOWN_TIMEOUT = "UNKNOWN_TIMEOUT"
    REJECTED = "REJECTED"
    REJECTED_UNPROVED = "REJECTED_UNPROVED"
    UNSAT_NO_SOLUTION = "UNSAT_NO_SOLUTION"
    CONVERGED_VERIFIED = "CONVERGED_VERIFIED"


class AssuranceKind(StrEnum):
    FORMAL = "formal"
    BOUNDED_SAMPLING = "bounded_sampling"
    RUNTIME_CHECK = "runtime_check"
    MIXED = "mixed"


ACCEPTED_VERDICTS = frozenset({
    VerdictStatus.PROVED,
    VerdictStatus.FUZZ_BOUNDED_5K_OK,
    VerdictStatus.RUNTIME_CHECKED_ONLY,
})

FORMAL_CLAIMING_STATUSES = frozenset({
    VerdictStatus.PROVED,
    VerdictStatus.EQUIV_PROVED,
    VerdictStatus.EQUIV_FUZZ_BOUNDED,
    VerdictStatus.SYNTHESIZED_PROVED,
    VerdictStatus.SYNTHESIZED_STATIC_ONLY,
    VerdictStatus.APPLIED_PROVED,
    VerdictStatus.APPLIED_FUZZ_BOUNDED,
    VerdictStatus.APPLIED_RUNTIME_GUARDED,
    VerdictStatus.APPLIED_RUNTIME_CHECKED,
    VerdictStatus.APPLIED_VERIFIED_MIXED_TIERS,
    VerdictStatus.OPEN_PROVED,
    VerdictStatus.OPEN_VERIFIED_FUZZ_BOUNDED,
    VerdictStatus.OPEN_VERIFIED_RUNTIME_CHECKED,
    VerdictStatus.OPEN_RUNTIME_GUARDED,
    VerdictStatus.OPEN_VERIFIED_MIXED_TIERS,
    VerdictStatus.REANCHORED_PROVED,
    VerdictStatus.PUBLISHED_SMT_PROVED,
    VerdictStatus.PUBLISHED_FUZZ_BOUNDED,
    VerdictStatus.PUBLISHED_RUNTIME_GUARDED,
    VerdictStatus.PUBLISHED_RUNTIME_CHECKED,
    VerdictStatus.PUBLISHED_MIXED_TIERS,
    VerdictStatus.VERIFIED_FUZZ_BOUNDED,
    VerdictStatus.VERIFIED_RUNTIME_CHECKED,
    VerdictStatus.VERIFIED_MIXED_TIERS,
    VerdictStatus.VERIFIED_DETERMINISTIC,
    VerdictStatus.RUNTIME_GUARDED,
    VerdictStatus.FUZZ_BOUNDED_5K_OK,
    VerdictStatus.RUNTIME_CHECKED_ONLY,
    VerdictStatus.CONVERGED_VERIFIED,
})

_DERIVABLE_FORMAL = {
    VerdictStatus.PROVED: frozenset({"node"}),
    VerdictStatus.EQUIV_PROVED: frozenset({"equivalence"}),
    VerdictStatus.SYNTHESIZED_PROVED: frozenset({"node"}),
    VerdictStatus.APPLIED_PROVED: frozenset({"node", "equivalence"}),
    VerdictStatus.OPEN_PROVED: frozenset({"node"}),
    VerdictStatus.PUBLISHED_SMT_PROVED: frozenset({"node"}),
    VerdictStatus.REANCHORED_PROVED: frozenset({"node"}),
}

# Private mint capability (R8 proveniência). The token object itself is
# never exported; only verifier-internal birth points (same package,
# immediately after executing and validating a solver result) may mint,
# via _mint_evidence. Threat model (registered decision): hostile
# in-process code (pickle, object.__new__, monkeypatch, reading this
# module's privates) is a declared residual — the gate closes every
# PUBLIC, documented path that emits a formal status without a solver.
_MINT_TOKEN = object()


@dataclass(frozen=True)
class SmtEvidence:
    """Verifier-minted receipt bound to a proof kind and subject digest."""
    engine: str
    obligations: int
    proof_kind: str
    subject_digest: str
    _token: object = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        if self._token is not _MINT_TOKEN:
            raise TypeError(
                "SmtEvidence is minted only by verifier internals; direct construction is not accepted")
        if self.proof_kind not in {"node", "equivalence"} or not self.subject_digest:
            raise ValueError("SmtEvidence requires a supported proof kind and subject digest")


def _mint_evidence(engine: str, obligations: int, *, proof_kind: str, subject_digest: str) -> SmtEvidence:
    """Private mint, called only after the scoped solver obligation was discharged."""
    if int(obligations) <= 0:
        raise ValueError("SMT evidence requires at least one discharged obligation")
    return SmtEvidence(
        engine=engine, obligations=int(obligations), proof_kind=proof_kind,
        subject_digest=subject_digest, _token=_MINT_TOKEN)


def require_smt_evidence(
    evidence: SmtEvidence, *, expected_kind: str = None,
    expected_subject: str = None,
) -> SmtEvidence:
    """Validate mint provenance and, when supplied, proof kind and subject."""
    if not isinstance(evidence, SmtEvidence):
        raise TypeError("formal status requires SmtEvidence minted by the verifier")
    if getattr(evidence, "_token", None) is not _MINT_TOKEN:
        raise TypeError("SmtEvidence was not minted by the verifier (missing mint token)")
    if evidence.obligations <= 0:
        raise ValueError("formal status requires at least one discharged obligation")
    if expected_kind is not None and evidence.proof_kind != expected_kind:
        raise ValueError(
            f"SMT evidence kind mismatch: expected {expected_kind}, got {evidence.proof_kind}")
    if expected_subject is not None and evidence.subject_digest != expected_subject:
        raise ValueError("SMT evidence subject does not match the verified subject")
    return evidence


def _formal_verdict(evidence: SmtEvidence, *, expected_subject: str) -> VerdictStatus:
    """Private birth point for a node verdict, bound to that node hash."""
    require_smt_evidence(evidence, expected_kind="node", expected_subject=expected_subject)
    return VerdictStatus.PROVED


def _formal_equiv_verdict(evidence: SmtEvidence, *, expected_subject: str) -> VerdictStatus:
    """Private birth point for an equivalence verdict, bound to the node pair."""
    require_smt_evidence(evidence, expected_kind="equivalence", expected_subject=expected_subject)
    return VerdictStatus.EQUIV_PROVED


def _derived_formal_status(
    member: VerdictStatus, evidence: SmtEvidence, *,
    expected_kind: str, expected_subject: str,
) -> VerdictStatus:
    """Private, inventoried derivation from evidence matching the proof scope."""
    if not isinstance(member, VerdictStatus):
        raise TypeError("derived formal status target must be a VerdictStatus member")
    allowed_kinds = _DERIVABLE_FORMAL.get(member)
    if allowed_kinds is None:
        raise ValueError(f"{member!r} is not a derivable formal status")
    if expected_kind not in allowed_kinds:
        raise ValueError(f"{member!r} cannot derive from proof kind {expected_kind!r}")
    require_smt_evidence(
        evidence, expected_kind=expected_kind, expected_subject=expected_subject)
    return member


__all__ = [
    "ACCEPTED_VERDICTS",
    "AssuranceKind",
    "DeclaredTier",
    "FORMAL_CLAIMING_STATUSES",
    "SmtEvidence",
    "VerdictStatus",
    "require_smt_evidence",
]
