#!/usr/bin/env python3
"""AXIOM-0 Anti-Slop INTERNAL fixture check (Phase 25 honesty pass, P0-26).

Deterministic compiler check over hand-written sloppy/repaired Axiom pairs.
No LLM is invoked. The Python/Rust columns are static fixture annotations
from `evals.tasks` (`py_caught_statically`/`rust_caught_statically`), NOT
executed baselines — executed baselines live in `evals/heldout_eval.py`.
Reports carry `mode="internal_fixture"` and `empirical_claim=False`; there
is no pass@k claim here.
"""
import argparse, os, re, shutil, sys, tempfile, time
from typing import Dict, List
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from examples.operator_policy import operator_policy
from axiomc.ir import emit_l1
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from evals.tasks import EVAL_TASKS
from examples.operator_policy import operator_cache_kwargs

def _est_tokens(s: str) -> int:
    return len(re.findall(r" |\t|\n|[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)|[0-9]+|==|!=|<=|>=|->|=>|[^\sA-Za-z0-9]", s))

def _check_gate_stage(src: str) -> str:
    prog = parse_l1(src)
    st_errs = analyze_program_static(prog, policy=operator_policy())
    if st_errs:
        for line in st_errs[0].splitlines():
            if line.startswith("STAGE:"): return line.split(":", 1)[1].strip()
        return "STATIC_REJECTED"
    for r in verify_program_smt(prog):
        if r.status not in ("PROVED", "FUZZ_BOUNDED_5K_OK", "RUNTIME_CHECKED_ONLY"):
            for line in (r.delta_report or "").splitlines():
                if line.startswith("STAGE:"): return line.split(":", 1)[1].strip()
            return "SMT_REJECTED"
    return "PROVED"

def run_eval_suite() -> Dict:
    tmp_cache = tempfile.mkdtemp(prefix="axiom_evals_cache_")
    cache = AxiomMerkleCache(cache_dir=tmp_cache, **operator_cache_kwargs())
    rows = []
    tot_py = tot_rs = tot_l1 = py_c = rs_c = ax_c = ax_p2 = ax_c11 = 0
    try:
        for t in EVAL_TASKS:
            t0 = time.perf_counter()
            sloppy_st = _check_gate_stage(t.sloppy_ax)
            caught = sloppy_st != "PROVED" and t.expected_axiom_stage in sloppy_st
            p2 = _check_gate_stage(t.repaired_ax) == "PROVED"
            c11 = os.path.exists(cache.build_verified(t.repaired_ax).so_path) if p2 else False
            dt = (time.perf_counter() - t0) * 1000.0
            pok = parse_l1(t.repaired_ax)
            tot_py += t.py_tokens; tot_rs += t.rust_tokens
            tot_l1 += _est_tokens(emit_l1(pok))
            py_c += int(t.py_caught_statically); rs_c += int(t.rust_caught_statically)
            ax_c += int(caught); ax_p2 += int(p2); ax_c11 += int(c11)
            rows.append({"task_id": t.task_id, "failure_mode": t.failure_mode, "py_caught_annotation": t.py_caught_statically, "rust_caught_annotation": t.rust_caught_statically, "axiom_stage": sloppy_st, "axiom_caught": caught, "fixture_repair_ok": p2, "c11_ok": c11, "ms": round(dt, 2)})
    finally:
        shutil.rmtree(tmp_cache, ignore_errors=True)
    n = len(EVAL_TASKS)
    return {"mode": "internal_fixture", "empirical_claim": False, "total_tasks": n, "python_fixture_annotation_pct": round(py_c/n*100, 1), "rust_fixture_annotation_pct": round(rs_c/n*100, 1), "axiom_fixture_capture_pct": round(ax_c/n*100, 1), "axiom_fixture_repair_pct": round(ax_p2/n*100, 1), "axiom_c11_pct": round(ax_c11/n*100, 1), "tokens_annotation": {"python": tot_py, "rust": tot_rs, "axiom_l1_est": tot_l1}, "rows": rows}

def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--markdown", action="store_true"); ap.parse_args()
    s = run_eval_suite()
    print(f"EVALS INTERNAL FIXTURE SUMMARY: AXIOM-0 capture={s['axiom_fixture_capture_pct']}% fixture-repair={s['axiom_fixture_repair_pct']}% C11={s['axiom_c11_pct']}% (no LLM invoked; Python/Rust columns are fixture annotations, not executed baselines)")
    return 0 if (s["axiom_fixture_capture_pct"] == 100.0 and s["axiom_fixture_repair_pct"] == 100.0 and s["axiom_c11_pct"] == 100.0) else 1

if __name__ == "__main__": sys.exit(main())
