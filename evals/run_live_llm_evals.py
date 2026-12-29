#!/usr/bin/env python3
"""
AXIOM-0 evaluation harness (`evals/run_live_llm_evals.py` — 25 tasks).

Two honest modes (Phase 25, P0-26):

- `--backend simulated` (default): deterministic INTERNAL fixture check over
  hand-written sloppy/repaired program pairs. No LLM is invoked, so the
  report carries `mode="simulated_internal"`, `empirical_claim=False` and
  NO pass@k keys; Python/Rust token columns are fixture annotations
  (`python_tokens_est`/`rust_tokens_est`), never executed baselines.
- `--backend llamacpp|ollama|openai`: live mode. Requires an endpoint
  (fail-closed `EvalUnavailableError` otherwise — there is NO fallback to
  the hand-written repairs). Every adapter receives the generated primer
  plus scoped GBNF and an explicit seed (P1-27). Pre-registered multi-seed
  evaluation with executed baselines lives in `evals/heldout_eval.py`
  (AX-EVAL-PROTO-001).
"""
import argparse, json, os, sys, time, urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from examples.operator_policy import operator_policy
from axiomc.gbnf_gen import generate_scoped_gbnf, validate_line_against_scoped_gbnf
from axiomc.graph_workspace import AxiomGraphWorkspace
from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, emit_l1, encode_l0_v3_binary
from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
from axiomc.smt_verifier import verify_program_smt
from axiomc.static_analyzer import analyze_program_static
from axiomc.step_checker import check_partial_step
from axiomc.synth import synthesize_program_cegis
from axiomc.resources import get_gbnf_grammar_text, get_primer_text
from evals.bpe_counter import try_resolve_counter
from evals.tasks import EVAL_TASKS


@dataclass
class LiveEvalTask:
    task_id: str
    domain: str
    title: str
    sloppy_ax: str
    repaired_ax: str
    python_tokens_est: int
    rust_tokens_est: int
    special_mode: str = "standard"  # "standard" | "cegis" | "typed_gbnf" | "unsat_prune" | "live_graph" | "l0v2"


def build_25_v2_tasks() -> List[LiveEvalTask]:
    tasks: List[LiveEvalTask] = []
    # E01..E10 from canonical Anti-Slop suite
    for t in EVAL_TASKS:
        tasks.append(LiveEvalTask(
            task_id=t.task_id, domain="@core/@verified", title=t.failure_mode,
            sloppy_ax=t.sloppy_ax, repaired_ax=t.repaired_ax,
            python_tokens_est=max(50, t.py_tokens * 2),
            rust_tokens_est=max(65, t.rust_tokens * 2),
        ))

    # E11..E25: Multi-Domain v1.1..v2.0 Benchmark Tasks
    extra = [
        LiveEvalTask(
            "E11", "@systems", "QF_BV Bitmask Shift OOB Capture",
            "!AXIOM v0.1 @systems\n@node #hdr_bad\n  IN: [h: UInt8]\n  OUT: UInt8\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: h >= 0 AND h <= 255\n    POST: OUT >= 0 AND OUT <= 15\n  BODY:\n    %0 = SHR [h, 12]\n    RET %0\n",
            "!AXIOM v0.1 @systems\n@node #hdr_ok\n  IN: [h: UInt8]\n  OUT: UInt8\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: h >= 0 AND h <= 255\n    POST: OUT >= 0 AND OUT <= 15\n  BODY:\n    %0 = SHR [h, 4]\n    RET %0\n",
            62, 78,
        ),
        LiveEvalTask(
            "E12", "@tensor", "IEEE-754 FDIV Zero-Crossing Interval Capture",
            "!AXIOM v0.1 @tensor\n@node #norm_bad\n  IN: [x: Float64, d: Float64]\n  OUT: Float64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= -10.0 AND x <= 10.0 AND d >= -1.0 AND d <= 5.0\n    POST: OUT >= 0.0 AND OUT <= 1.0\n  BODY:\n    %0 = FABS [x]\n    %1 = FDIV [%0, d]\n    %2 = FCLAMP [%1, 0.0, 1.0]\n    RET %2\n",
            "!AXIOM v0.1 @tensor\n@node #norm_ok\n  IN: [x: Float64, d: Float64]\n  OUT: Float64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= -10.0 AND x <= 10.0 AND d >= 1.0 AND d <= 5.0\n    POST: OUT >= 0.0 AND OUT <= 1.0\n  BODY:\n    %0 = FABS [x]\n    %1 = FDIV [%0, d]\n    %2 = FCLAMP [%1, 0.0, 1.0]\n    RET %2\n",
            70, 88,
        ),
        LiveEvalTask(
            "E13", "@finance", "Decimal<2> Exact Fixed-Point VAT Over-Bound Capture",
            "!AXIOM v0.1 @finance\n@node #vat_bad\n  IN: [s: Decimal<2>]\n  OUT: Decimal<2>\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: s >= 0.00 AND s <= 1000.00\n    POST: OUT >= 0.00 AND OUT <= 1050.00\n  BODY:\n    %0 = DMUL [s, 0.20]\n    %1 = DADD [s, %0]\n    RET %1\n",
            "!AXIOM v0.1 @finance\n@node #vat_ok\n  IN: [s: Decimal<2>]\n  OUT: Decimal<2>\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: s >= 0.00 AND s <= 1000.00\n    POST: OUT >= 0.00 AND OUT <= 1050.00\n  BODY:\n    %0 = DMUL [s, 0.05]\n    %1 = DADD [s, %0]\n    RET %1\n",
            68, 84,
        ),
        LiveEvalTask(
            "E14", "@verified", "Fuel-Bounded LOOP Exhaustion Prevention",
            "!AXIOM v0.1 @verified\n@node #lp_bad\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=5, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 20\n    POST: OUT >= 0\n  BODY:\n    %0 = LOOP [i: 0, a: 0] WHILE (i < n) STEP [i: i + 1, a: a + 1] YIELD a\n    RET %0\n",
            "!AXIOM v0.1 @verified\n@node #lp_ok\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=20, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 20\n    INV: a >= 0 AND i >= 0 AND i <= n\n    POST: OUT >= 0\n  BODY:\n    %0 = LOOP [i: 0, a: 0] WHILE (i < n) STEP [i: i + 1, a: a + 1] YIELD a\n    RET %0\n",
            72, 92,
        ),
        LiveEvalTask(
            "E15", "@verified", "Unbounded Self-Recursion Fuel Rejection",
            "!AXIOM v0.1 @verified\n@node #rec_bad\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 10\n    POST: OUT >= 0 AND OUT <= n * 10\n    DECREASES: n\n  BODY:\n    %0 = GUARD (n > 0) ELSE RET 0\n    %1 = SUB [n, 1]\n    %2 = CALL #rec_bad [%1]\n    %3 = ADD [%2, n]\n    RET %3\n",
            "!AXIOM v0.1 @verified\n@node #rec_ok\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=12, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 10\n    POST: OUT >= 0 AND OUT <= n * 10\n    DECREASES: n\n  BODY:\n    %0 = GUARD (n > 0) ELSE RET 0\n    %1 = SUB [n, 1]\n    %2 = CALL #rec_ok [%1]\n    %3 = ADD [%2, n]\n    RET %3\n",
            66, 86,
        ),
        LiveEvalTask(
            "E16", "@async", "Structured Concurrency Orphan SPAWN Rejection",
            "!AXIOM v0.1 @async\n@node #w\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n@node #parent_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Tasks<=2]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = SPAWN #w [x]\n    RET x\n",
            "!AXIOM v0.1 @async\n@node #w\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n@node #parent_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Tasks<=2]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = SPAWN #w [x]\n    %1 = AWAIT [%0]\n    RET %1\n",
            90, 115,
        ),
        LiveEvalTask(
            "E17", "@async", "Static Stream Backpressure Overflow Capture",
            "!AXIOM v0.1 @async\n@node #bp_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Queue<=2]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = CHAN_NEW [1]\n    %1 = SEND [%0, x]\n    %2 = SEND [%0, x]\n    %3 = RECV [%0]\n    RET %3\n",
            "!AXIOM v0.1 @async\n@node #bp_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Queue<=2]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = CHAN_NEW [2]\n    %1 = SEND [%0, x]\n    %2 = RECV [%0]\n    RET %2\n",
            78, 96,
        ),
        LiveEvalTask(
            "E18", "@verified", "Capability-FFI @extern Transitive Taint Isolation",
            '!AXIOM v0.1 @verified\n@cap #DB\n  ALLOW: [Read, Write]\n  DENY: [Drop]\n@extern #db_r\n  CAP: #DB\n  OP: Read\n  ABI: C\n  SYMBOL: "r"\n  IN: [id: Int64]\n  OUT: Int64<Origin:External>\n  BUDGET: [Latency<=5ms]\n@extern #db_w\n  CAP: #DB\n  OP: Write\n  ABI: C\n  SYMBOL: "w"\n  IN: [v: Int64]\n  OUT: Int64<Origin:External>\n  BUDGET: [Latency<=5ms]\n@node #ffi_bad\n  IN: [id: Int64]\n  OUT: Int64\n  CAPS: [#DB]\n  BUDGET: [Latency<=20ms, Calls<=2]\n  SPEC:\n    PRE: id >= 1\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL #db_r [id]\n    %1 = CALL #db_w [%0]\n    RET %1\n',
            '!AXIOM v0.1 @verified\n@cap #DB\n  ALLOW: [Read, Write]\n  DENY: [Drop]\n@extern #db_r\n  CAP: #DB\n  OP: Read\n  ABI: C\n  SYMBOL: "r"\n  IN: [id: Int64]\n  OUT: Int64<Origin:External>\n  BUDGET: [Latency<=5ms]\n@extern #db_w\n  CAP: #DB\n  OP: Write\n  ABI: C\n  SYMBOL: "w"\n  IN: [v: Int64]\n  OUT: Int64<Origin:External>\n  BUDGET: [Latency<=5ms]\n@node #ffi_ok\n  IN: [id: Int64]\n  OUT: Int64\n  CAPS: [#DB]\n  BUDGET: [Latency<=20ms, Calls<=2]\n  SPEC:\n    PRE: id >= 1\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL #db_r [id]\n    %1 = GATE %0 REQUIRE (val >= 0 AND val <= 1000) ELSE RET Rejected(0)\n    %2 = CALL #db_w [%1]\n    %3 = GATE %2 REQUIRE (val >= 0 AND val <= 1000) ELSE RET Rejected(0)\n    RET %3\n',
            98, 124,
        ),
        LiveEvalTask(
            "E19", "@core", "Higher-Order PAR_MAP Effectful Purity Enforcement",
            "!AXIOM v0.1 @core\n@cap #Net\n  ALLOW: [Send]\n  DENY: [Drop]\n@node #impure_fn\n  IN: [x: Int64, net: @cap#Net]\n  OUT: Int64\n  CAPS: [#Net]\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL net.Send [x]\n    RET %0\n@node #ho_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n  BODY:\n    %0 = CONSTRUCT Slice [x, 1]\n    %1 = PAR_MAP [%0, #impure_fn]\n    %2 = FOLD [%1, 0]\n    RET %2\n",
            "!AXIOM v0.1 @core\n@node #pure_fn\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0 AND OUT <= 2000000\n  BODY:\n    %0 = MUL [x, 2]\n    RET %0\n@node #ho_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = CONSTRUCT Slice [x, 1]\n    %1 = PAR_MAP [%0, #pure_fn]\n    %2 = FOLD [%1, 0]\n    RET %2\n",
            86, 108,
        ),
        LiveEvalTask(
            "E20", "@core", "Total String PARSE_INT Exhaustive Error Handling",
            '!AXIOM v0.1 @core\n@node #str_bad\n  IN: [s: Str]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: 1 == 1\n    POST: OUT >= 0\n  BODY:\n    %0 = PARSE_INT [s]\n    %1 = MATCH %0 [Ok(v) => v, Err(e) => -1]\n    RET %1\n',
            '!AXIOM v0.1 @core\n@node #str_ok\n  IN: [s: Str]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: 1 == 1\n    POST: OUT >= 0\n  BODY:\n    %0 = PARSE_INT [s]\n    %1 = MATCH %0 [Ok(v) => max(0, v), Err(e) => 0]\n    RET %1\n',
            64, 82,
        ),
        LiveEvalTask(
            "E21", "@multitheory", "Per-Capsule Multi-Theory Isolation & Composition",
            "!AXIOM v0.1 @multitheory\n@node #mix_bad\n  IN: [x: Decimal<2>]\n  OUT: Decimal<2>\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  DOMAIN: @finance\n  SPEC:\n    PRE: x >= 0.00\n  BODY:\n    %0 = BAND [x, 0xFF]\n    RET %0\n",
            "!AXIOM v0.1 @multitheory\n@node #sys_part\n  IN: [h: UInt32]\n  OUT: UInt32\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  DOMAIN: @systems\n  SPEC:\n    PRE: h >= 0 AND h <= 65535\n    POST: OUT >= 0 AND OUT <= 255\n  BODY:\n    %0 = BAND [h, 0xFF]\n    RET %0\n@node #fin_part\n  IN: [h: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  DOMAIN: @core\n  SPEC:\n    PRE: h >= 0 AND h <= 65535\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL #sys_part [h]\n    %1 = BV_TO_INT [%0]\n    %2 = INT_TO_DEC [%1, 2]\n    RET %2\n",
            105, 130,
        ),
        LiveEvalTask(
            "E22", "@verified", "CEGIS Symbolic Constant Synthesis (?c_scale, ?c_bias)",
            "!AXIOM v0.1 @verified\n@node #cegis_t\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 100\n    POST: OUT >= 10 AND OUT <= 510\n    TEST: [0] => 10\n    TEST: [4] => 30\n  BODY:\n    %0 = MUL [x, ?c_scale]\n    %1 = ADD [%0, ?c_bias]\n    RET %1\n",
            "", 75, 95, special_mode="cegis",
        ),
        LiveEvalTask(
            "E23", "@stochastic", "Zero-Wildcard Operand-Typed & Taint-Aware GBNF Lock",
            '!AXIOM v0.1 @stochastic\n@cap #Vault\n  ALLOW: [Pay]\n  DENY: [Wipe]\n@infer #slm\n  IN: [s: Str<Origin:External>]\n  OUT: Int64<Origin:Model, Conf>=0.95>\n  MODEL: Fast\n  BUDGET: [Latency<=15ms]\n  PROMPT: "score"\n  VERIFY: OUT >= 0\n  FALLBACK: 0\n@node #gbnf_t\n  IN: [amt: Int64, s: Str<Origin:External>, v: @cap#Vault]\n  OUT: Int64\n  CAPS: [#Vault]\n  BUDGET: [Latency<=30ms, Calls<=1]\n  SPEC:\n    PRE: amt >= 1\n  BODY:\n    %0 = INFER #slm [s]\n    %1 = GATE %0 REQUIRE (Conf>=0.95 AND val >= 0 AND val <= 100) ELSE RET Rejected(0)\n    %2 = CALL v.Pay [%1]\n    RET %2\n',
            "", 88, 112, special_mode="typed_gbnf",
        ),
        LiveEvalTask(
            "E24", "@verified", "Incremental Early UNSAT Dead-Branch Pruning",
            "!AXIOM v0.1 @verified\n@node #prune_t\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 100 AND x <= 500\n  BODY:\n    %0 = GUARD (x >= 250) ELSE RET Rejected(0)\n",
            "", 60, 76, special_mode="unsat_prune",
        ),
        LiveEvalTask(
            "E25", "@core", "Live 55-Node Graph Incremental Upsert & L0 v2 Binary Density",
            "", "", 420, 560, special_mode="live_graph",
        ),
    ]
    tasks.extend(extra)
    assert len(tasks) == 25
    return tasks


def _verify_ax_src(src: str) -> Tuple[bool, str]:
    try:
        prog = parse_l1(src)
    except SyntaxErrorAxiom as exc:
        return False, str(exc)
    st = analyze_program_static(prog, policy=operator_policy())
    if st:
        return False, "\n".join(st)
    for r in verify_program_smt(prog):
        if r.status not in ("PROVED", "FUZZ_BOUNDED_5K_OK", "RUNTIME_CHECKED_ONLY"):
            return False, (r.delta_report or "SMT_REJECTED")
    return True, "PROVED"


class EvalUnavailableError(RuntimeError):
    """Live backend requested without a reachable configuration (fail-closed)."""


def build_live_prompt(task: "LiveEvalTask", delta: str = "") -> str:
    """Prompt for live adapters: primer + scoped GBNF are ALWAYS injected
    (P1-27), for every backend — no raw-prompt path exists."""
    try:
        prog = parse_l1(task.sloppy_ax)
        gbnf = generate_scoped_gbnf(prog, target_name=prog.nodes[0].name,
                                     defined_regs=[], policy=operator_policy())
    except Exception:
        gbnf = get_gbnf_grammar_text()
    return (
        f"{get_primer_text()}\n--- SCOPED GBNF ---\n{gbnf}\n"
        f"--- TASK ---\nFix this AXIOM-0 program.\n{task.title}\n"
        f"--- VERIFIER DELTA ---\n{delta}\n--- DRAFT PROGRAM ---\n{task.sloppy_ax}\n"
        "Reply with ONLY the complete corrected AXIOM-0 program.\n"
    )


def _call_live_llm(backend: str, endpoint: str, model: str, prompt: str,
                   gbnf: Optional[str] = None, seed: int = 0,
                   temperature: float = 0.0,
                   max_output_tokens: Optional[int] = None) -> str:
    """Live HTTP adapter (llama.cpp / Ollama / OpenAI-compatible).

    The caller injects primer+GBNF into `prompt` via build_live_prompt;
    llama.cpp additionally receives the grammar natively. Every backend
    gets an explicit seed + temperature (P1-27). No silent fallbacks."""
    if not endpoint:
        raise EvalUnavailableError(f"live backend {backend!r} requires an endpoint")
    if backend == "llamacpp":
        payload: Dict[str, Any] = {"prompt": prompt, "temperature": temperature,
                                   "n_predict": 512, "seed": seed}
        if max_output_tokens is not None:
            payload["n_predict"] = min(512, int(max_output_tokens))
        if gbnf: payload["grammar"] = gbnf
        req = urllib.request.Request(endpoint, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode()).get("content", "")
    if backend == "ollama":
        options: Dict[str, Any] = {"temperature": temperature, "seed": seed}
        if max_output_tokens is not None:
            options["num_predict"] = int(max_output_tokens)
        payload = {"model": model, "prompt": prompt, "stream": False,
                   "options": options}
        req = urllib.request.Request(endpoint, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode()).get("response", "")
    payload = {"model": model, "temperature": temperature, "seed": seed,
               "messages": [{"role": "user", "content": prompt}]}
    if max_output_tokens is not None:
        payload["max_tokens"] = int(max_output_tokens)
    headers = {"Content-Type": "application/json"}
    if os.environ.get("OPENAI_API_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['OPENAI_API_KEY']}"
    req = urllib.request.Request(endpoint, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode())
        return data["choices"][0]["message"]["content"]


def _run_standard_task_live(t: "LiveEvalTask", transport, seed: int, max_attempts: int):
    """Live repair loop for a standard task: returns (caught, solved_at, rows_bpe)."""
    ok_slop, delta = _verify_ax_src(t.sloppy_ax)
    caught = not ok_slop
    feedback = delta
    for attempt in range(1, max_attempts + 1):
        prompt = build_live_prompt(t, feedback)
        try:
            cand = transport(prompt, seed)
        except Exception as exc:
            return caught, None, f"transport_error: {type(exc).__name__}: {exc}"
        ok_fix, why = _verify_ax_src(cand)
        if ok_fix:
            return caught, attempt, ""
        feedback = why
    return caught, None, feedback


def run_v2_eval_suite(backend: str = "simulated", endpoint: str = "", model: str = "",
                      transport=None, seeds=(0,), max_attempts: int = 2,
                      counter=None) -> Dict[str, Any]:
    """Phase 25 (P0-26) semantics:

    - simulated: internal fixture check. Report has NO pass@k keys and NO
      baseline-reduction claims (`empirical_claim=False`).
    - live (llamacpp/ollama/openai): requires endpoint (or an injected
      transport for mechanics tests). pass@1/pass@2 aggregates are emitted
      only for real HTTP runs over standard tasks with a responded
      transport and at least one LLM-solved task (Phase 25 R2); special
      deterministic mechanisms are reported separately, never counted.
    """
    t0 = time.perf_counter()
    tasks = build_25_v2_tasks()
    live = backend != "simulated"
    if live and transport is None and not endpoint:
        raise EvalUnavailableError(
            f"live backend {backend!r} requires an endpoint; refusing to fall "
            "back to hand-written repairs (P0-26)")
    if live and transport is None:
        def transport(prompt, seed):  # noqa: F811 - HTTP closure
            return _call_live_llm(backend, endpoint, model, prompt, seed=seed)
        transport_kind = "http"
    else:
        transport_kind = "injected" if live else "none"
    counter_fn, counter_mode = try_resolve_counter(counter)
    rows = []
    fixture_caught = 0
    fixture_repair_ok = 0
    # Live pass@k denominator (Phase 25 R2): ONLY standard tasks whose
    # transport responded (no transport_error). Special deterministic
    # mechanisms (cegis/typed_gbnf/unsat_prune/live_graph) are reported
    # separately and NEVER enter the empirical denominator.
    runs_total = 0
    standard_runs_attempted = 0
    transport_error_runs = 0
    solved_at_1 = 0
    solved_within_k = 0
    special_total = 0
    special_solved = 0
    l0_v1_total = 0
    l0_v2_total = 0

    for t in tasks:
        t_start = time.perf_counter()
        per_seed = seeds if (live and t.special_mode == "standard") else (seeds[0],)
        task_solved = []
        seed_transport_error = []
        caught_any = False
        first_row = None
        for seed in per_seed:
            transport_error = False
            if t.special_mode == "standard":
                ok_slop, delta = _verify_ax_src(t.sloppy_ax)
                caught = not ok_slop
                caught_any = caught_any or caught
                if not live:
                    ok_fix, _ = _verify_ax_src(t.repaired_ax)
                    solved_at = 2 if ok_fix else None
                    llm_generated = False
                else:
                    _c, solved_at, _why = _run_standard_task_live(t, transport, seed, max_attempts)
                    transport_error = str(_why).startswith("transport_error")
                    llm_generated = True
                prog_ok = parse_l1(t.repaired_ax)
                l2_t = len(emit_l1(prog_ok).split())
                v1_b = len(emit_l1(prog_ok).encode("utf-8")) + 40
                v2_b = len(encode_l0_v3_binary(prog_ok))
                assert compute_node_merkle_hash(decode_l0_binary(encode_l0_v3_binary(prog_ok)).nodes[0]) == compute_node_merkle_hash(prog_ok.nodes[0])
            elif t.special_mode == "cegis":
                sr = synthesize_program_cegis(t.sloppy_ax, policy=operator_policy())
                caught = True
                ok_fix = (sr.status == "SYNTHESIZED_PROVED" and sr.bindings == {"?c_scale": 5, "?c_bias": 10})
                solved_at = 2 if ok_fix else None
                llm_generated = False
                l2_t = len(emit_l1(sr.synthesized_program).split())
                v1_b = len(emit_l1(sr.synthesized_program).encode("utf-8")) + 40
                v2_b = len(encode_l0_v3_binary(sr.synthesized_program))
            elif t.special_mode == "typed_gbnf":
                prog = parse_l1(t.sloppy_ax)
                gbnf = generate_scoped_gbnf(prog, target_name="#gbnf_t", defined_regs=["%0"], policy=operator_policy())
                bad_taint = not validate_line_against_scoped_gbnf(prog, "%1 = CALL v.Pay [%0]", "#gbnf_t", ["%0"], policy=operator_policy())[0]
                bad_type = not validate_line_against_scoped_gbnf(prog, "%1 = ADD [amt, s]", "#gbnf_t", ["%0"], policy=operator_policy())[0]
                ok_gate = validate_line_against_scoped_gbnf(prog, "%1 = GATE %0 REQUIRE (Conf>=0.95 AND val >= 0 AND val <= 100) ELSE RET Rejected(0)", "#gbnf_t", ["%0"], policy=operator_policy())[0]
                caught = ("[^\\n;]+" not in gbnf) and bad_taint and bad_type
                ok_fix = caught and ok_gate
                solved_at = 2 if ok_fix else None
                llm_generated = False
                l2_t = len(emit_l1(prog).split())
                v1_b = len(emit_l1(prog).encode("utf-8")) + 40; v2_b = len(encode_l0_v3_binary(prog))
            elif t.special_mode == "unsat_prune":
                dead = check_partial_step(t.sloppy_ax, candidate_line="%1 = GUARD (x <= 120) ELSE RET Rejected(0)", policy=operator_policy())
                live_r = check_partial_step(t.sloppy_ax, candidate_line="%1 = GUARD (x <= 400) ELSE RET Rejected(0)", policy=operator_policy())
                caught = (dead.status == "PRUNE_UNSAT_DEAD_BRANCH")
                ok_fix = caught and (live_r.status == "STEP_OK")
                solved_at = 2 if ok_fix else None
                llm_generated = False
                l2_t = 22; v1_b = 260; v2_b = 148
            else:
                from examples.graph_workspace.run_phase15_showcase import build_55_capsule_graph_src
                ws = AxiomGraphWorkspace("eval_55", profile="@core", policy=operator_policy())
                ws.load_program(build_55_capsule_graph_src())
                patch = "@node #base_fee\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms, Mem<=4KB]\n  SPEC:\n    PRE: x >= 0 AND x <= 10000\n    POST: OUT >= 0 AND OUT <= 1000\n  BODY:\n    %0 = DIV [x, 40]\n    RET %0\n"
                ur = ws.upsert(patch)
                prog_g = ws.to_program_ast()
                caught = (ur.reverified_nodes == ["#base_fee"] and ur.skipped_cached_nodes == 54)
                ok_fix = caught and (ur.status == "APPLIED_PROVED")
                solved_at = 2 if ok_fix else None
                llm_generated = False
                l2_t = 38
                v1_b = len(emit_l1(prog_g).encode("utf-8")) + 40; v2_b = len(encode_l0_v3_binary(prog_g))
            caught_any = caught_any or bool(caught)
            task_solved.append(solved_at)
            seed_transport_error.append(bool(transport_error))
            if first_row is None:
                first_row = (caught, solved_at, l2_t, v1_b, v2_b, llm_generated, bool(transport_error))
        caught, solved_at_first, l2_t, v1_b, v2_b, llm_generated, first_transport_error = first_row
        if caught_any: fixture_caught += 1
        if live:
            if t.special_mode == "standard":
                for s_at, terr in zip(task_solved, seed_transport_error):
                    standard_runs_attempted += 1
                    if terr:
                        transport_error_runs += 1
                    else:
                        runs_total += 1
                        if s_at == 1: solved_at_1 += 1
                        if s_at is not None: solved_within_k += 1
            else:
                # Deterministic internal mechanisms: never an LLM result.
                special_total += 1
                if task_solved and task_solved[0] is not None: special_solved += 1
        else:
            if task_solved and task_solved[0] is not None: fixture_repair_ok += 1
        l0_v1_total += v1_b; l0_v2_total += v2_b
        rows.append({
            "id": t.task_id, "domain": t.domain, "title": t.title,
            "fixture_caught": bool(caught_any),
            "llm_generated": bool(llm_generated),
            "special_internal": t.special_mode != "standard",
            "transport_error": bool(first_transport_error),
            "counts_toward_live_pass_at": bool(
                live and t.special_mode == "standard" and not first_transport_error),
            "solved_at_attempt": task_solved[0] if task_solved else None,
            "l2_tokens_est": l2_t,
            "python_tokens_annotation": t.python_tokens_est,
            "rust_tokens_annotation": t.rust_tokens_est,
            "l0_v1_bytes": v1_b, "l0_v2_bytes": v2_b,
            "elapsed_ms": round((time.perf_counter() - t_start) * 1000.0, 2),
        })

    n = len(tasks)
    rep: Dict[str, Any] = {
        "version": "0.9.0a0",
        "backend": backend,
        "transport": transport_kind,
        "counter_mode": counter_mode,
        "total_tasks": n,
        "fixture_capture_pct": round(100.0 * fixture_caught / n, 1),
        "l0_v2_vs_v1_size_reduction_pct": round(100.0 * (1.0 - l0_v2_total / max(1, l0_v1_total)), 1),
        "total_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "rows": rows,
    }
    if not live:
        rep.update({
            "mode": "simulated_internal",
            "empirical_claim": False,
            "fixture_repair_pct": round(100.0 * fixture_repair_ok / n, 1),
            "note": ("deterministic internal fixture check over hand-written "
                     "sloppy/repaired pairs; no LLM invoked; python/rust token "
                     "columns are fixture annotations, not executed baselines; "
                     "no pass@k claim is made (P0-26)"),
        })
    else:
        # Claim gate (Phase 25 R2, peer blocker): pass@k percentages are an
        # empirical claim ONLY when at least one standard task was actually
        # solved through a real HTTP transport. A dead/garbage endpoint —
        # or a run whose only "successes" are the deterministic special
        # mechanisms — emits raw counts, blocked_reasons, and NO pass@k.
        blocked_reasons = []
        if transport_kind != "http":
            blocked_reasons.append("transport_not_http")
        if runs_total == 0:
            blocked_reasons.append("no_standard_live_transport_success")
        if solved_within_k == 0:
            blocked_reasons.append("no_standard_task_solved_via_live_transport")
        empirical_claim = not blocked_reasons
        rep.update({
            "mode": "live_http" if transport_kind == "http" else "live_injected_transport",
            "empirical_claim": empirical_claim,
            "blocked_reasons": blocked_reasons,
            "live_runs": runs_total,
            "standard_live_runs_attempted": standard_runs_attempted,
            "transport_error_runs": transport_error_runs,
            "solved_at_1_runs": solved_at_1,
            "solved_within_k_runs": solved_within_k,
            "internal_special_tasks": special_total,
            "internal_special_solved": special_solved,
            "max_attempts": max_attempts,
            "seeds": list(seeds),
            "note": ("live pass@k denominator = standard tasks with a responded "
                     "transport only; deterministic special mechanisms "
                     "(cegis/typed_gbnf/unsat_prune/live_graph) are reported "
                     "separately and never counted as LLM results"),
        })
        if empirical_claim:
            rep["pass_at_1_pct"] = round(100.0 * solved_at_1 / runs_total, 1)
            rep["pass_at_2_pct"] = round(100.0 * solved_within_k / runs_total, 1)
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AXIOM-0 evaluation harness (internal fixtures or live, fail-closed)")
    ap.add_argument("--backend", choices=["simulated", "llamacpp", "ollama", "openai"], default="simulated")
    ap.add_argument("--endpoint", default=os.environ.get("AXIOM_EVAL_ENDPOINT", ""))
    ap.add_argument("--model", default=os.environ.get("AXIOM_EVAL_MODEL", ""))
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        rep = run_v2_eval_suite(backend=args.backend, endpoint=args.endpoint, model=args.model)
    except EvalUnavailableError as exc:
        print(json.dumps({"backend": args.backend, "status": "unavailable", "reason": str(exc)}, indent=2))
        return 2
    if args.json:
        print(json.dumps(rep, indent=2))
    elif args.markdown:
        print(f"# AX-EVAL-002: AXIOM-0 internal fixture check ({rep['total_tasks']} Tasks | Mode: {rep.get('mode')})\n")
        print(f"- **Fixture fault capture:** `{rep['fixture_capture_pct']}%`")
        if rep.get("mode") == "simulated_internal":
            print(f"- **Fixture repair verification:** `{rep['fixture_repair_pct']}%`")
            print("- No LLM was invoked; this is NOT an empirical pass@k result.")
        else:
            print(f"- **Live runs solved@1 / within-{rep['max_attempts']}:** `{rep['solved_at_1_runs']}` / `{rep['solved_within_k_runs']}` of `{rep['live_runs']}`")
        print(f"- **L0 v2 vs v1 size:** `{rep['l0_v2_vs_v1_size_reduction_pct']}%`\n")
    else:
        if rep.get("mode") == "simulated_internal":
            print(f"AX-EVAL-002 INTERNAL FIXTURE SUMMARY ({rep['total_tasks']} tasks): Capture={rep['fixture_capture_pct']}% | FixtureRepair={rep['fixture_repair_pct']}% | L0v2={rep['l0_v2_vs_v1_size_reduction_pct']}% smaller | mode=simulated_internal (no LLM, no pass@k claim)")
        else:
            print(f"AX-EVAL-002 LIVE SUMMARY: solved@1={rep['solved_at_1_runs']} within{rep['max_attempts']}={rep['solved_within_k_runs']} runs={rep['live_runs']} backend={rep['backend']}")
    if rep.get("mode") == "simulated_internal":
        return 0 if rep["fixture_capture_pct"] == 100.0 and rep["fixture_repair_pct"] == 100.0 else 1
    return 0 if rep.get("empirical_claim") else 2


if __name__ == "__main__":
    sys.exit(main())
