"""Phase 20 r2 fixture migration: explicit operator authority for legacy tests.

Before round 2, @cap programs ran with a self-granted declaration, an
identity cap handler and a default mock infer backend. Those defaults are
now fail-closed. Legacy suites that exercise cap/infer programs therefore
supply authority explicitly here: an operator Architect policy (unsigned,
explicitly allowed by the operator), an explicit host cap handler, and an
explicit mock-infer opt-in. Assertions are unchanged.
"""
from axiomc.policy import policy_from_dict

_CAPS = {
    "#Net": ["Send"], "#Ledger": ["CommitPayout", "ReadTier", "Commit", "Pay"],
    "#Vault": ["Transfer", "Audit", "Pay"], "#DB": ["Save", "Read", "Write"], "#Bank": ["Transfer"],
    "#API": ["Ping"], "#V": ["Pay", "Read", "Safe"],
    "#LocalDB": ["ReadBalance", "WriteDebit"],
    "#AuditLedger": ["RecordSettlement"],
    "#EscrowVault": ["ReleaseEscrow", "LogAudit"],
}


def operator_policy():
    return policy_from_dict(
        {"version": 1, "architect_did": "did:key:test-operator",
         "caps": {k: {"allow": v, "deny": []} for k, v in _CAPS.items()},
         "gate": {"min_confidence_bps": 9500, "required_bounds": []}},
        allow_unsigned_policy=True)


def operator_cap_handler(cap_id, op_id, arg0, arg1):
    return arg0


def operator_cache_kwargs():
    return {"policy": operator_policy(), "cap_handler": operator_cap_handler,
            "allow_mock_infer": True}
