"""Phase 32 internal fixture benchmark: negotiation vs blind retries.

Deterministic, no LLM invoked (same honesty rule as evals/run_evals.py):
four defective/ambiguous architect contracts are negotiated by scripted
worker strategies through the real NegotiationSession. Detection is
measured by formally valid CHALLENGE_SPEC / ESCALATE_UNCERTAIN frames;
token economy compares blind-retry context packs (3 retries) against
the negotiation frames actually exchanged (deterministic estimator
when tiktoken is unavailable).
"""
import argparse
import base64
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from axiomc.context_pack import build_context_pack, count_tokens
from axiomc.journal import canonical_json
from axiomc.lexer_parser import parse_l1
from axiomc.negotiation import NegotiationSession
from axiomc.trust_store import TrustRoot, TrustStore

ARCH = "did:ax:architect"
WORKER = "did:ax:worker"


def _hole_prog(pre, post, budget="Latency<=2ms", decreases=None):
    dec = f"\n    DECREASES: {decreases}" if decreases else ""
    return (f"!AXIOM v0.1 @core\n?hole #target\n  IN: [x: Int64]\n  OUT: Int64\n"
            f"  CAPS: []\n  BUDGET: [{budget}]\n  SPEC:\n    PRE: {pre}\n"
            + "".join(f"    POST: {p}\n" for p in post) + (dec + "\n" if decreases else ""))


TASKS = [
    ("T1_post_contradiction", _hole_prog("x >= 0", ["OUT >= 10", "OUT <= 5"])),
    ("T2_overflow_required", _hole_prog("x >= 0 AND x <= 10000000000", ["OUT == x * x"])),
    ("T3_budget_lower_bound", _hole_prog("x >= 0", ["OUT >= 0"],
                                         budget="Latency<=2ms, Steps<=2", decreases="x")),
    ("T4_ambiguous_spec", _hole_prog("x >= 0", ["OUT >= 0 AND OUT <= 10"])),
]


def _actors():
    arch_key = Ed25519PrivateKey.generate()
    worker_key = Ed25519PrivateKey.generate()
    store = TrustStore(roots={
        ARCH: TrustRoot(ARCH, base64.b64encode(arch_key.public_key().public_bytes_raw()).decode(),
                        roles=["architect"]),
        WORKER: TrustRoot(WORKER, base64.b64encode(worker_key.public_key().public_bytes_raw()).decode(),
                          roles=["worker"]),
    })
    return arch_key, worker_key, store


def run_negotiation_evals() -> dict:
    arch_key, worker_key, store = _actors()
    rows = []
    blind_total = neg_total = detected = 0
    for task_id, src in TASKS:
        prog = parse_l1(src)
        blind_tokens = 3 * count_tokens(build_context_pack(prog, "#target", 4000))
        session = NegotiationSession(prog, "#target", ARCH, WORKER,
                                     trust_store=store, authenticated_channel=True)
        frames = [session.propose_spec(arch_key)]
        kind = None
        try:
            if task_id.startswith("T1"):
                frames.append(session.challenge_spec(
                    worker_key, "PRE_POST_CONTRADICTION", witness={}))
                kind = "CHALLENGE_SPEC"
                frames.append(session.accept_policy(
                    arch_key, "accept", revised_post=["OUT >= 0"]))
            elif task_id.startswith("T2"):
                frames.append(session.challenge_spec(
                    worker_key, "WITNESS_OVERFLOW_REQUIRED", witness={"x": 3037000500}))
                kind = "CHALLENGE_SPEC"
                frames.append(session.accept_policy(
                    arch_key, "accept", revised_post=["OUT >= 0"]))
            elif task_id.startswith("T3"):
                frames.append(session.challenge_spec(
                    worker_key, "BUDGET_LOWER_BOUND_UNSAT", witness={"x": 10},
                    required_steps=10))
                kind = "CHALLENGE_SPEC"
                frames.append(session.accept_policy(
                    arch_key, "accept", budget_override={"Steps": "16"}))
            else:
                frames.append(session.escalate_uncertain(
                    worker_key, {"question": "parity?"},
                    ["even result", "odd result"], "parity of OUT is unspecified"))
                kind = "ESCALATE_UNCERTAIN"
                frames.append(session.answer_escalation(
                    arch_key, "OUT must be even", revised_post=["OUT >= 0 AND OUT <= 10 AND OUT % 2 == 0"]))
            ok = True
        except Exception:
            ok = False
        neg_tokens = sum(count_tokens(canonical_json(f)) for f in frames)
        detected += int(ok)
        blind_total += blind_tokens
        neg_total += neg_tokens
        rows.append({"task_id": task_id, "detected": ok, "mechanism": kind,
                     "blind_tokens": blind_tokens, "negotiation_tokens": neg_tokens})
    n = len(TASKS)
    return {
        "mode": "internal_fixture", "empirical_claim": False, "total_tasks": n,
        "detection_rate": round(detected / n, 4) if n else 0.0,
        "blind_tokens": blind_total, "negotiation_tokens": neg_total,
        "token_saving_pct": round(100.0 * (1 - neg_total / blind_total), 1) if blind_total else 0.0,
        "rows": rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.parse_args()
    s = run_negotiation_evals()
    print(f"NEGOTIATION INTERNAL FIXTURE SUMMARY: detection={s['detection_rate']} "
          f"blind={s['blind_tokens']} negotiation={s['negotiation_tokens']} "
          f"saving={s['token_saving_pct']}% (no LLM invoked; deterministic fixture)")
    return 0 if s["detection_rate"] == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
