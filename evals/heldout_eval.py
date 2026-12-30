#!/usr/bin/env python3
"""Phase 25 (AX-EVAL-REAL / AX-EVAL-PROTO-001): independent held-out eval.

Four tasks (H01..H04) authored for this phase, disjoint from the internal
E01..E25 fixture suite. Arms: axiom / python / rust with equivalent effort
(<=2 attempts, same feedback budget, N>=5 seeds required for any claim).

Honesty rules enforced here (P0-26):
- baselines are EXECUTED (subprocess python3; rustc when present, else the
  arm is ``unavailable``) — never hardcoded annotations;
- token cost is the TOTAL loop cost (primer + scoped GBNF + prompt + every
  response + every feedback delta) in real BPE when a counter exists
  (``evals/bpe_counter.py``); otherwise fields are null and claims blocked;
- ``pass_at_1_pct``/``pass_at_2_pct`` are emitted ONLY when the run is
  claim-eligible (live transport + real BPE counter + >=5 seeds + every arm
  executed); otherwise raw counts + ``blocked_reasons`` only;
- every attempt is appended as a raw JSONL line when ``log_path`` is given.
"""
import argparse
import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.gbnf_gen import generate_scoped_gbnf
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.replay import record_execution
from axiomc.resources import get_gbnf_grammar_text, get_primer_text
from examples.operator_policy import operator_policy
from evals.baselines import grade_int_output, run_python_source, run_rust_source
from evals.bpe_counter import try_resolve_counter

PROTOCOL_ID = "AX-EVAL-PROTO-001"
MIN_SEEDS_FOR_CLAIM = 5


@dataclass
class HeldoutTask:
    task_id: str
    title: str
    instruction: str
    node_name: str
    sloppy_axiom: str
    reference_axiom: str
    python_ref: str
    rust_ref: str
    vectors: List[Tuple[List[int], int]] = field(default_factory=list)


def _py_ref(expr: str, n_inputs: int) -> str:
    names = [f"vals[{i}]" for i in range(n_inputs)]
    assigns = "\n".join(f"v{i} = {names[i]}" for i in range(n_inputs))
    return (
        "import sys\n"
        "vals = [int(x) for x in sys.stdin.read().split()]\n"
        f"{assigns}\n"
        f"print({expr})\n"
    )


def _rs_ref(expr: str, n_inputs: int) -> str:
    assigns = "\n".join(
        f"    let v{i}: i64 = vals[{i}];" for i in range(n_inputs))
    return (
        "use std::io::Read;\n"
        "fn main() {\n"
        "    let mut s = String::new();\n"
        "    std::io::stdin().read_to_string(&mut s).unwrap();\n"
        "    let vals: Vec<i64> = s.split_whitespace().map(|x| x.parse().unwrap()).collect();\n"
        f"{assigns}\n"
        f"    println!(\"{{}}\", {expr});\n"
        "}\n"
    )


def heldout_tasks() -> List[HeldoutTask]:
    return [
        HeldoutTask(
            task_id="H01_affine_scale",
            title="Affine scale: f(x) = 3*x + 7",
            instruction=("Write a program computing f(x) = 3*x + 7 for integer x with "
                         "0 <= x <= 1000. The AXIOM draft below drops the +7 term."),
            node_name="#h01_f",
            sloppy_axiom=(
                "!AXIOM v0.1 @core\n@node #h01_f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
                "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000\n"
                "    POST: OUT >= 7 AND OUT <= 3007\n  BODY:\n    %0 = MUL [x, 3]\n    RET %0\n"),
            reference_axiom=(
                "!AXIOM v0.1 @core\n@node #h01_f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
                "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000\n"
                "    POST: OUT >= 7 AND OUT <= 3007\n  BODY:\n    %0 = MUL [x, 3]\n    %1 = ADD [%0, 7]\n    RET %1\n"),
            python_ref=_py_ref("v0 * 3 + 7", 1),
            rust_ref=_rs_ref("v0 * 3 + 7", 1),
            vectors=[([0], 7), ([1], 10), ([10], 37), ([1000], 3007)],
        ),
        HeldoutTask(
            task_id="H02_ordered_subtract",
            title="Ordered subtract: f(a, b) = a - b (a >= b guaranteed)",
            instruction=("Write a program computing a - b for integers with b <= a. "
                         "The AXIOM draft subtracts in the wrong order."),
            node_name="#h02_f",
            sloppy_axiom=(
                "!AXIOM v0.1 @core\n@node #h02_f\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n"
                "  BUDGET: [Latency<=2ms]\n  SPEC:\n"
                "    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= a\n"
                "    POST: OUT >= 0 AND OUT <= 1000000\n  BODY:\n    %0 = SUB [b, a]\n"
                "    %1 = GUARD (%0 >= 0) ELSE RET Rejected(1001)\n    RET %0\n"),
            reference_axiom=(
                "!AXIOM v0.1 @core\n@node #h02_f\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n"
                "  BUDGET: [Latency<=2ms]\n  SPEC:\n"
                "    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= a\n"
                "    POST: OUT >= 0 AND OUT <= 1000000\n  BODY:\n    %0 = SUB [a, b]\n"
                "    %1 = GUARD (%0 >= 0) ELSE RET Rejected(1001)\n    RET %0\n"),
            python_ref=_py_ref("v0 - v1", 2),
            rust_ref=_rs_ref("v0 - v1", 2),
            vectors=[([10, 3], 7), ([5, 5], 0), ([1000000, 1], 999999)],
        ),
        HeldoutTask(
            task_id="H03_decade_floor",
            title="Decade floor: f(x) = floor(x / 10)",
            instruction=("Write a program computing floor(x / 10) for integer x with "
                         "0 <= x <= 10000. The AXIOM draft multiplies by 10 instead."),
            node_name="#h03_f",
            sloppy_axiom=(
                "!AXIOM v0.1 @core\n@node #h03_f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
                "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 10000\n"
                "    POST: OUT >= 0 AND OUT <= 1000\n  BODY:\n    %0 = DIV [x, 10]\n    RET %0\n".replace(
                    "%0 = DIV [x, 10]", "%0 = MUL [x, 10]")),
            reference_axiom=(
                "!AXIOM v0.1 @core\n@node #h03_f\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
                "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 10000\n"
                "    POST: OUT >= 0 AND OUT <= 1000\n  BODY:\n    %0 = DIV [x, 10]\n    RET %0\n"),
            python_ref=_py_ref("v0 // 10", 1),
            rust_ref=_rs_ref("v0 / 10", 1),
            vectors=[([0], 0), ([9], 0), ([10], 1), ([99], 9), ([10000], 1000)],
        ),
        HeldoutTask(
            task_id="H04_loop_double_count",
            title="Loop double-count: f(n) = 2*n via bounded LOOP",
            instruction=("Write a program computing 2*n for integer n with 0 <= n <= 100, "
                         "using a fuel-bounded LOOP that adds 2 per iteration. The AXIOM "
                         "draft adds only 1 per iteration."),
            node_name="#h04_f",
            sloppy_axiom=(
                "!AXIOM v0.1 @verified\n@node #h04_f\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n"
                "  BUDGET: [Steps<=200, Latency<=5ms]\n  SPEC:\n"
                "    PRE: n >= 0 AND n <= 100\n"
                "    INV: a == i AND i >= 0 AND i <= n\n"
                "    POST: OUT >= 0 AND OUT <= 200\n    DECREASES: n - i\n  BODY:\n"
                "    %0 = LOOP [i: 0, a: 0] WHILE (i < n) STEP [i: i + 1, a: a + 1] YIELD a\n    RET %0\n"),
            reference_axiom=(
                "!AXIOM v0.1 @verified\n@node #h04_f\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n"
                "  BUDGET: [Steps<=200, Latency<=5ms]\n  SPEC:\n"
                "    PRE: n >= 0 AND n <= 100\n"
                "    INV: a == 2 * i AND i >= 0 AND i <= n\n"
                "    POST: OUT >= 0 AND OUT <= 200\n    DECREASES: n - i\n  BODY:\n"
                "    %0 = LOOP [i: 0, a: 0] WHILE (i < n) STEP [i: i + 1, a: a + 2] YIELD a\n    RET %0\n"),
            python_ref=_py_ref("2 * v0", 1),
            rust_ref=_rs_ref("2 * v0", 1),
            vectors=[([0], 0), ([1], 2), ([5], 10), ([100], 200)],
        ),
    ]


def _scoped_gbnf_for(task: HeldoutTask) -> str:
    try:
        prog = parse_l1(task.sloppy_axiom)
        return generate_scoped_gbnf(prog, target_name=task.node_name,
                                    defined_regs=[], policy=operator_policy())
    except Exception:
        return get_gbnf_grammar_text()


def build_prompt(task: HeldoutTask, arm: str, feedback: str = "") -> str:
    """Arm prompt. The axiom arm always carries primer + scoped GBNF (P1-27);
    python/rust arms get the equivalent natural-language contract only."""
    fb = f"\nPrevious attempt feedback:\n{feedback}\n" if feedback else ""
    if arm == "axiom":
        return (
            f"{get_primer_text()}\n--- SCOPED GBNF ---\n{_scoped_gbnf_for(task)}\n"
            f"--- TASK ---\n{task.instruction}\n--- DRAFT PROGRAM ---\n{task.sloppy_axiom}\n"
            f"{fb}\nReply with ONLY the complete corrected AXIOM-0 program.\n"
        )
    io_contract = ("Read all integers from stdin (one per line, in order) and print "
                   "exactly one integer (the result) on stdout.")
    lang = "Python 3" if arm == "python" else "Rust (single main.rs, std only)"
    return (
        f"--- TASK ---\n{task.instruction}\n--- I/O CONTRACT ---\n{io_contract}\n"
        f"{fb}\nReply with ONLY the complete {lang} source code.\n"
    )


def grade_axiom(candidate: str, task: HeldoutTask, cache: AxiomMerkleCache) -> Tuple[Optional[bool], str]:
    from axiomc.smt_verifier import verify_program_smt
    from axiomc.static_analyzer import analyze_program_static

    try:
        prog = parse_l1(candidate)
    except Exception as exc:
        return False, f"parse: {exc}"
    st = analyze_program_static(prog, policy=operator_policy())
    if st:
        return False, "static: " + st[0][:300]
    for r in verify_program_smt(prog):
        if r.status not in ("PROVED", "FUZZ_BOUNDED_5K_OK", "RUNTIME_CHECKED_ONLY"):
            return False, f"smt {r.status}: {(r.delta_report or '')[:300]}"
    for args, expected in task.vectors:
        try:
            tape = record_execution(candidate, node_name=task.node_name,
                                    int_args=list(args), cache=cache)
        except Exception as exc:
            return False, f"exec args={args}: {exc}"
        out = tape.expected_outcome
        if out.get("tag") != 0 or out.get("val") != expected:
            return False, f"vector {args}: expected {expected}, got tag={out.get('tag')} val={out.get('val')}"
    return True, "all vectors pass"


def grade_python(candidate: str, task: HeldoutTask) -> Tuple[Optional[bool], str]:
    for args, expected in task.vectors:
        r = run_python_source(candidate, list(args))
        if not grade_int_output(r, expected):
            return False, (f"vector {args}: expected {expected}, rc={r.get('rc')} "
                           f"stdout={r.get('stdout')!r} stderr={r.get('stderr', '')[:200]!r}")
    return True, "all vectors pass"


def grade_rust(candidate: str, task: HeldoutTask) -> Tuple[Optional[bool], str]:
    for args, expected in task.vectors:
        r = run_rust_source(candidate, list(args))
        if r.get("status") == "unavailable":
            return None, "rustc unavailable"
        if not grade_int_output(r, expected):
            return False, (f"vector {args}: expected {expected}, status={r.get('status')} "
                           f"rc={r.get('rc')} stdout={r.get('stdout')!r}")
    return True, "all vectors pass"


_GRADERS = {"axiom": grade_axiom, "python": grade_python, "rust": grade_rust}
Transport = Callable[[str, int, str], str]


class TransportQuotaError(RuntimeError):
    """Budget/window/limit breach by the transport layer.

    This is never a model-capacity result: callers must propagate it
    instead of recording per-attempt failures (live entry maps it to
    UNAVAILABLE with the typed reason)."""


def validate_reference_baselines(tasks: Optional[List[HeldoutTask]] = None,
                                  cache: Optional[AxiomMerkleCache] = None) -> Dict[str, Any]:
    """Execute the reference implementations: vectors must match reality."""
    tasks = tasks or heldout_tasks()
    cache = cache or AxiomMerkleCache(cache_dir="/tmp/ax_heldout_refcache")
    out: Dict[str, Any] = {}
    for t in tasks:
        ok_ax, d_ax = grade_axiom(t.reference_axiom, t, cache)
        ok_py, d_py = grade_python(t.python_ref, t)
        ok_rs, d_rs = grade_rust(t.rust_ref, t)
        out[t.task_id] = {
            "axiom_reference": {"ok": ok_ax, "detail": d_ax},
            "python_reference_executed": {"ok": ok_py, "detail": d_py},
            "rust_reference_executed": {"ok": ok_rs, "detail": d_rs},
        }
    return out


def run_heldout_eval(
    transport: Transport,
    counter: Optional[Callable[[str], int]] = None,
    seeds: Sequence[int] = (0, 1, 2, 3, 4),
    arms: Sequence[str] = ("axiom", "python", "rust"),
    tasks: Optional[List[HeldoutTask]] = None,
    log_path: Optional[str] = None,
    max_attempts: int = 2,
    backend: str = "injected",
    model: str = "",
    cache: Optional[AxiomMerkleCache] = None,
    allow_small_seeds: bool = False,
) -> Dict[str, Any]:
    """Run the protocol. `transport(prompt, seed, arm) -> text` is injected by
    callers (HTTP in the CLI, fakes in tests — always labeled in the report)."""
    if len(seeds) < MIN_SEEDS_FOR_CLAIM and not allow_small_seeds:
        raise ValueError(
            f"AX-EVAL-PROTO-001 requires N>={MIN_SEEDS_FOR_CLAIM} seeds for any run "
            f"(got {len(seeds)}); pass allow_small_seeds=True only for mechanics tests")
    tasks = tasks or heldout_tasks()
    cache = cache or AxiomMerkleCache(cache_dir="/tmp/ax_heldout_cache")
    counter_fn, counter_mode = try_resolve_counter(counter)
    blocked: List[str] = []
    if backend == "injected":
        blocked.append("transport_injected_not_live")
    if counter_mode != "tiktoken:cl100k_base":
        blocked.append(f"bpe_counter_{counter_mode}_not_real")
    if len(seeds) < MIN_SEEDS_FOR_CLAIM:
        blocked.append("n_seeds_below_5")

    def _bpe(text: str) -> Optional[int]:
        return counter_fn(text) if counter_fn else None

    primer_text = get_primer_text()
    log_fh = open(log_path, "a", encoding="utf-8") if log_path else None
    runs: List[Dict[str, Any]] = []
    try:
        for task in tasks:
            gbnf_text = _scoped_gbnf_for(task) if "axiom" in arms else ""
            for arm in arms:
                grader = _GRADERS[arm]
                for seed in seeds:
                    feedback = ""
                    solved_at = None
                    attempt_rows = []
                    cumulative_bpe = 0
                    verdict_final: Optional[bool] = None
                    for attempt in range(1, max_attempts + 1):
                        prompt = build_prompt(task, arm, feedback)
                        prompt_chars = len(prompt)
                        prompt_bpe = _bpe(prompt)
                        t0 = time.perf_counter()
                        try:
                            response = transport(prompt, seed, arm)
                            transport_error = ""
                        except TransportQuotaError:
                            raise  # quota/window breach is not a model result
                        except Exception as exc:  # recorded, never silently repaired
                            response, transport_error = "", f"{type(exc).__name__}: {exc}"
                        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                        delta_bpe = _bpe(feedback) if feedback else 0
                        response_bpe = _bpe(response) if response else 0
                        if prompt_bpe is not None:
                            cumulative_bpe += prompt_bpe + (response_bpe or 0)
                        if transport_error:
                            # no response arrived: this is unavailable
                            # transport, never a model-capacity failure
                            verdict, detail = None, f"transport_error: {transport_error}"
                        elif arm == "axiom":
                            verdict, detail = grader(response, task, cache)
                        else:
                            verdict, detail = grader(response, task)
                        if verdict is None:
                            verdict_str = "unavailable"
                        else:
                            verdict_str = "pass" if verdict else "fail"
                        row = {
                            "ts": time.time(), "protocol": PROTOCOL_ID,
                            "task_id": task.task_id, "arm": arm, "seed": seed,
                            "attempt": attempt, "backend": backend, "model": model,
                            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                            "prompt_chars": prompt_chars, "response_chars": len(response),
                            "primer_bpe": _bpe(primer_text) if arm == "axiom" else 0,
                            "gbnf_bpe": _bpe(gbnf_text) if arm == "axiom" else 0,
                            "prompt_bpe": prompt_bpe, "response_bpe": response_bpe,
                            "delta_bpe": delta_bpe, "counter_mode": counter_mode,
                            "verdict": verdict_str, "detail": detail[:500],
                            "elapsed_ms": elapsed_ms,
                        }
                        attempt_rows.append(row)
                        if log_fh:
                            log_fh.write(json.dumps(row) + "\n")
                            log_fh.flush()
                        if verdict is True:
                            solved_at = attempt
                            verdict_final = True
                            break
                        if verdict is None:
                            verdict_final = None
                            break
                        verdict_final = False
                        feedback = detail[:500]
                    runs.append({
                        "task_id": task.task_id, "arm": arm, "seed": seed,
                        "solved_at_attempt": solved_at, "verdict": verdict_final,
                        "attempts": len(attempt_rows), "cumulative_bpe": cumulative_bpe if counter_fn else None,
                        "cumulative_chars": sum(r["prompt_chars"] + r["response_chars"] for r in attempt_rows),
                    })
                    if verdict_final is None and "rust_toolchain_unavailable" not in blocked:
                        blocked.append("rust_toolchain_unavailable")
    finally:
        if log_fh:
            log_fh.close()

    arms_summary: Dict[str, Any] = {}
    for arm in arms:
        arm_runs = [r for r in runs if r["arm"] == arm]
        s1 = sum(1 for r in arm_runs if r["solved_at_attempt"] == 1)
        s2 = sum(1 for r in arm_runs if r["solved_at_attempt"] is not None and r["solved_at_attempt"] <= max_attempts)
        entry: Dict[str, Any] = {
            "runs": len(arm_runs), "solved_at_1": s1, "solved_within_k": s2,
            "max_attempts": max_attempts,
            "unavailable_runs": sum(1 for r in arm_runs if r["verdict"] is None),
        }
        arms_summary[arm] = entry
    eligible = not blocked
    if eligible:
        for arm, entry in arms_summary.items():
            n = entry["runs"]
            entry["pass_at_1_pct"] = round(100.0 * entry["solved_at_1"] / n, 1) if n else 0.0
            entry["pass_at_k_pct"] = round(100.0 * entry["solved_within_k"] / n, 1) if n else 0.0
    return {
        "protocol": PROTOCOL_ID,
        "backend": backend, "model": model,
        "transport": "injected" if backend == "injected" else "http",
        "counter_mode": counter_mode,
        "seeds": list(seeds), "n_seeds": len(seeds),
        "tasks": [t.task_id for t in tasks],
        "arms": arms_summary,
        "runs": runs,
        "claim_eligible": eligible,
        "blocked_reasons": blocked,
        "empirical_claim": eligible,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AX-EVAL-PROTO-001 held-out evaluation")
    ap.add_argument("--backend", choices=["llamacpp", "ollama", "openai"], default="openai")
    ap.add_argument("--endpoint", default=os.environ.get("AXIOM_EVAL_ENDPOINT", ""))
    ap.add_argument("--model", default=os.environ.get("AXIOM_EVAL_MODEL", ""))
    ap.add_argument("--seeds", default="0,1,2,3,4")
    ap.add_argument("--log", default="")
    ap.add_argument("--validate-refs", action="store_true")
    args = ap.parse_args(argv)
    if args.validate_refs:
        print(json.dumps(validate_reference_baselines(), indent=2))
        return 0
    if not args.endpoint:
        print(json.dumps({
            "protocol": PROTOCOL_ID, "status": "unavailable",
            "reason": "no live endpoint configured (AXIOM_EVAL_ENDPOINT); "
                      "no empirical claim is emitted without a live model",
        }, indent=2))
        return 2
    from evals.run_live_llm_evals import _call_live_llm

    def http_transport(prompt: str, seed: int, arm: str) -> str:
        return _call_live_llm(args.backend, args.endpoint, args.model, prompt,
                              gbnf=None, seed=seed)

    seeds = tuple(int(s) for s in args.seeds.split(",") if s.strip() != "")
    rep = run_heldout_eval(http_transport, seeds=seeds, log_path=args.log or None,
                           backend=args.backend, model=args.model)
    print(json.dumps(rep, indent=2))
    return 0 if rep["claim_eligible"] else 2


if __name__ == "__main__":
    sys.exit(main())
