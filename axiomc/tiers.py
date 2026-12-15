"""Central tier/status point (Phase 26 corrective round 7).

BF26-R6-PEER-01 structural correction: reserved tier tokens and verdict
statuses are BORN only here, as closed StrEnum vocabularies. Surfaces
(MCP, registry, graph, LSP, swarm, synth, CLI, native) consume these
members; no surface assembles a reserved status by string construction.
The primary formal verdicts additionally require an ``SmtEvidence``
attestation minted by the verifier internals only after an SMT check
actually executed (``formal_verdict`` / ``formal_equiv_verdict``), and
derived formal statuses require a formal basis
(``derived_formal_status``). Enum members are ``str`` subclass values,
so wire formats, JSON serialization and equality with plain strings are
unchanged.

C twin: ``AX_TIER_SMT_PROVED`` in ``runtime/axiom_rt.h`` (and its
``axiomc/data/`` copy) is the native central token definition.
"""
from dataclasses import dataclass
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

_FORMAL_BASES = frozenset({
    VerdictStatus.PROVED,
    VerdictStatus.EQUIV_PROVED,
})


@dataclass(frozen=True)
class SmtEvidence:
    """Attestation that an SMT check executed and discharged. Minted
    only by ``attest_smt_proof`` at verifier birth sites (solver sat /
    unsat-as-required), never by surfaces."""
    engine: str
    obligations: int


def attest_smt_proof(engine: str, obligations: int) -> SmtEvidence:
    return SmtEvidence(engine=engine, obligations=int(obligations))


def _require_evidence(evidence: SmtEvidence) -> None:
    if not isinstance(evidence, SmtEvidence):
        raise TypeError("formal verdict requires SmtEvidence from an executed SMT check")
    if evidence.obligations <= 0:
        raise ValueError("formal verdict requires at least one discharged obligation")


def formal_verdict(evidence: SmtEvidence) -> VerdictStatus:
    """The single birth point of the primary formal verdict."""
    _require_evidence(evidence)
    return VerdictStatus.PROVED


def formal_equiv_verdict(evidence: SmtEvidence) -> VerdictStatus:
    """The single birth point of the formal equivalence verdict."""
    _require_evidence(evidence)
    return VerdictStatus.EQUIV_PROVED


def derived_formal_status(member: VerdictStatus, basis: object) -> VerdictStatus:
    """Birth of a derived formal status (APPLIED_/OPEN_/SYNTHESIZED_/
    PUBLISHED_SMT_...): requires a formal basis verdict/status."""
    if VerdictStatus(basis) not in _FORMAL_BASES:
        raise ValueError(f"derived formal status {member!r} requires a formal basis, got {basis!r}")
    return member
