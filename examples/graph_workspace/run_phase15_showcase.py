#!/usr/bin/env python3
"""AXIOM-0 v1.3.0 Phase 15 Showcase: Live 55-Capsule Transactional Graph, Zero-Wildcard Typed GBNF & Early UNSAT Pruning."""
import os, shutil, sys, tempfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from examples.operator_policy import operator_policy
from axiomc.gbnf_gen import generate_scoped_gbnf, validate_line_against_scoped_gbnf
from axiomc.graph_workspace import AxiomGraphWorkspace
from axiomc.lexer_parser import parse_l1
from axiomc.step_checker import check_partial_step


def build_55_capsule_graph_src() -> str:
    lines = ["!AXIOM v0.1 @core", ""]
    lines.append("""@node #base_fee
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 10000
    POST: OUT >= 0 AND OUT <= 1000
  BODY:
    %0 = DIV [x, 10]
    RET %0
""")
    lines.append("""@node #checkout_total
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 10000
    POST: OUT >= 0 AND OUT <= 11000
  BODY:
    %0 = CALL #base_fee [x]
    %1 = ADD [x, %0]
    RET %1
""")
    for i in range(53):
        lines.append(f"""@node #service_leaf_{i:02d}
  IN: [v: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: v >= 0 AND v <= 1000
    POST: OUT >= {i}
  BODY:
    %0 = ADD [v, {i}]
    RET %0
""")
    return "\n".join(lines)


def run_showcase() -> dict:
    tmp = tempfile.mkdtemp(prefix="axiom_p15_show_")
    try:
        ws = AxiomGraphWorkspace("show_55", profile="@core", policy=operator_policy())
        open_res = ws.load_program(build_55_capsule_graph_src())
        assert open_res["status"] == "OPEN_PROVED" and open_res["counts"]["nodes"] == 55

        body_patch = """@node #base_fee
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 10000
    POST: OUT >= 0 AND OUT <= 1000
  BODY:
    %0 = DIV [x, 20]
    RET %0
"""
        ur_body = ws.upsert(body_patch)
        assert ur_body.status == "APPLIED_PROVED"
        assert ur_body.change_kind == "BODY_ONLY_CHANGE"
        assert ur_body.reverified_nodes == ["#base_fee"]
        assert ur_body.skipped_cached_nodes == 54

        contract_patch = body_patch.replace("POST: OUT >= 0 AND OUT <= 1000", "POST: OUT >= 0 AND OUT <= 500")
        ur_ct = ws.upsert(contract_patch)
        assert ur_ct.status == "APPLIED_PROVED"
        assert ur_ct.change_kind == "CONTRACT_CHANGE"
        assert sorted(ur_ct.reverified_nodes) == ["#base_fee", "#checkout_total"]
        assert ur_ct.skipped_cached_nodes == 53

        out_ax = os.path.join(tmp, "committed.ax")
        out_l0 = os.path.join(tmp, "committed.l0")
        cr = ws.commit(out_ax_path=out_ax, out_l0_path=out_l0)
        assert cr.status == "COMMITTED"

        taint_src = """!AXIOM v0.1 @stochastic
@cap #Ledger
  ALLOW: [Commit]
  DENY: [Delete]
@infer #risk_slm
  IN: [note: Str<Origin:External>]
  OUT: Int64<Origin:Model, Conf>=0.95>
  MODEL: Fast
  BUDGET: [Latency<=15ms]
  PROMPT: "Score risk"
  VERIFY: OUT >= 0 AND OUT <= 100
  FALLBACK: 0
@node #pay
  IN: [amt: Int64, note: Str<Origin:External>, l: @cap#Ledger]
  OUT: Int64
  CAPS: [#Ledger]
  BUDGET: [Latency<=30ms, Calls<=1]
  SPEC:
    PRE: amt >= 10
  BODY:
    %0 = INFER #risk_slm [note]
    %1 = GATE %0 REQUIRE (Conf>=0.95 AND val >= 0 AND val <= 100) ELSE RET Rejected(0)
    %2 = CALL l.Commit [amt]
    RET %2
"""
        tp = parse_l1(taint_src)
        gbnf = generate_scoped_gbnf(tp, target_name="#pay", defined_regs=["%0"], policy=operator_policy())
        assert "[^\\n;]+" not in gbnf
        ok_bad_taint, r_taint = validate_line_against_scoped_gbnf(tp, "%1 = CALL l.Commit [%0]", target_name="#pay", defined_regs=["%0"], policy=operator_policy())
        ok_bad_type, r_type = validate_line_against_scoped_gbnf(tp, "%1 = ADD [amt, note]", target_name="#pay", defined_regs=["%0"], policy=operator_policy())
        assert (not ok_bad_taint) and (not ok_bad_type)

        partial_src = """!AXIOM v0.1 @verified
@node #branch_demo
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE: x >= 100
  BODY:
    %0 = GUARD (x <= 500) ELSE RET Rejected(0)
"""
        pruned = check_partial_step(partial_src, candidate_line="%1 = GUARD (x <= 50) ELSE RET Rejected(0)", policy=operator_policy())
        assert pruned.status == "PRUNE_UNSAT_DEAD_BRANCH"

        print("=== AXIOM-0 v1.3.0 PHASE 15 SHOWCASE: Live 55-Node Graph, Typed GBNF & UNSAT Pruning ===\n")
        print(f"1. Live 55-Node Graph (BODY_ONLY) : reverified={len(ur_body.reverified_nodes)}/55 ({ur_body.elapsed_ms:.3f} ms), skipped={ur_body.skipped_cached_nodes}")
        print(f"2. Live 55-Node Graph (CONTRACT)  : reverified={ur_ct.reverified_nodes} ({ur_ct.elapsed_ms:.3f} ms), skipped={ur_ct.skipped_cached_nodes}")
        print(f"3. Atomic Commit (.ax + .l0)      : root={cr.graph_merkle_root} | L0={cr.l0_size_bytes} B")
        print(f"4. Zero-Wildcard Typed GBNF       : tainted CALL blocked ({r_taint}); Str-in-ADD blocked ({r_type})")
        print(f"5. Incremental Early Pruning      : {pruned.status} in {pruned.elapsed_ms:.3f} ms\n")
        print(pruned.receipt_text)
        return {
            "total_nodes": 55,
            "body_reverified": len(ur_body.reverified_nodes),
            "body_ms": ur_body.elapsed_ms,
            "contract_reverified": ur_ct.reverified_nodes,
            "contract_ms": ur_ct.elapsed_ms,
            "commit_root": cr.graph_merkle_root,
            "prune_status": pruned.status,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run_showcase()
