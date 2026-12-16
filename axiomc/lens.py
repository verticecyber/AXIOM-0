"""AXIOM Lens: Bidirectional Human Projection & Spec-Driven Re-Anchoring."""
import copy, re
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from .tiers import VerdictStatus, _derived_formal_status, require_smt_evidence
from .ast_nodes import HoleDecl, NodeDecl, ProgramAST, SpecBlock
from .codegen_c import compute_ssa_last_uses
from .ir import compute_node_merkle_hash
from .smt_verifier import verify_node_smt
from .static_analyzer import analyze_program_static, synthesize_filled_hole_node


@dataclass
class CapsuleReanchorStatus:
    capsule_name: str
    old_hash: str
    new_hash: str
    spec_changed: bool
    status: str
    delta_report: Optional[str] = None
    resynthesis_hole_l1: Optional[str] = None


@dataclass
class LensReanchorReport:
    updated_program: ProgramAST
    capsules: List[CapsuleReanchorStatus] = field(default_factory=list)
    static_errors: List[str] = field(default_factory=list)


def _format_budget_inline(budget: Dict[str, str]) -> str:
    return ", ".join(f"{k}{v}" for k, v in budget.items())


def _render_node_lens(node: NodeDecl, holes_by_name: Optional[Dict[str, HoleDecl]] = None,
                      contracts_only: bool = False, evidence=None) -> str:
    node_hash = compute_node_merkle_hash(node)
    is_proved = False
    if evidence is not None:
        try:
            require_smt_evidence(
                evidence, expected_kind="node", expected_subject=node_hash)
        except (TypeError, ValueError):
            pass
        else:
            is_proved = True
    badge = f"[FORMALLY {VerdictStatus.PROVED} ✓]" if is_proved else f"[REQUIRES RESYNTHESIS / UN{VerdictStatus.PROVED} ⚠]"
    params = ", ".join(f"{k}: {v}" for k, v in node.inputs)
    lines = [
        f"// Canonical L0 Merkle ID: {node_hash}",
        f"capsule {node.name.lstrip('#')}({params}) -> {node.out_type}",
        f"  capabilities: [{', '.join(node.caps)}]",
        f"  budget: [{_format_budget_inline(node.budget)}]",
        f"  guarantees {badge}:",
    ]
    for pre in node.spec.pre: lines.append(f"    require {pre}")
    for post in node.spec.post: lines.append(f"    ensure {post}")
    for inv in node.spec.inv: lines.append(f"    invariant {inv}")
    if contracts_only:
        return "\n".join(lines)
    lines.append("{")
    last_uses = compute_ssa_last_uses(node.body, node.ret_expr)
    def pretty_ref(s: str) -> str:
        return re.sub(r"%([0-9A-Za-z_]+)", r"s\1", s)
    for idx, ins in enumerate(node.body):
        vname, op, args = f"s{ins.reg.lstrip('%')}", ins.op, ins.args.strip()
        if op == "GUARD":
            cond, els = args.split("ELSE", 1)
            ret_branch = els.strip()
            if ret_branch.startswith("RET "): ret_branch = "return " + pretty_ref(ret_branch[4:].strip())
            lines.append(f"  guard ({pretty_ref(cond.strip())}) else {{ {ret_branch} }}")
        elif op == "INFER":
            lines.append(f"  val {vname} = infer {pretty_ref(args)} // [Epistemic: Origin:Model (Unverified)]")
        elif op == "GATE":
            lines.append(f"  val {vname} = epistemicGate({pretty_ref(args)}) // [Promoted -> Origin:Verified ✓]")
        elif op in ("UPDATE_LINEAR", "MAP", "PAR_MAP"):
            parts = [p.strip() for p in args.strip("[]").split(",")]
            src_reg = parts[0] if parts else ""
            fbip_tag = "[FBIP 0-Copy In-Place ✓]" if last_uses.get(src_reg, len(node.body)) <= idx else "[Safe Arena CoW]"
            lines.append(f"  val {vname} = {op.lower()}({pretty_ref(args)}) // {fbip_tag}")
        elif op == "HOLE":
            lines.append(f"  val {vname} = swarmHole {pretty_ref(args)} // [Compositional Contract Call]")
        elif op == "CALL":
            lines.append(f"  val {vname} = effectCall {pretty_ref(args)} // [Audited Capability]")
        else:
            lines.append(f"  val {vname} = {op.lower()}({pretty_ref(args)})")
    lines.append(f"  return {pretty_ref(node.ret_expr)}")
    lines.append("}")
    return "\n".join(lines)


def render_node_lens(node: NodeDecl, holes_by_name: Optional[Dict[str, HoleDecl]] = None,
                     contracts_only: bool = False) -> str:
    result = verify_node_smt(node, holes_by_name=holes_by_name)
    evidence = result.evidence if result.status == VerdictStatus.PROVED else None
    return _render_node_lens(
        node, holes_by_name=holes_by_name, contracts_only=contracts_only,
        evidence=evidence)


def render_lens(prog: ProgramAST, contracts_only: bool = False, policy=None) -> str:
    _static_ok = not analyze_program_static(prog, policy=policy)
    hole_map = {h.name: h for h in prog.holes}
    fill_map = {fl.hole_name: fl for fl in prog.fills}
    out = [
        "// ==========================================================================",
        f"// AXIOM Lens Bidirectional Audit Projection | Profile: {prog.version} {prog.profile}",
        f"// Mode: {'CONTRACT-ONLY AUDIT VIEW' if contracts_only else 'FULL DE-SSA + EPISTEMIC HEATMAP VIEW'}",
        "// ==========================================================================",
        "",
    ]
    for t in prog.types:
        rule_suffix = f" where {' AND '.join(t.rules)}" if t.rules else ""
        out.append(f"type {t.name.lstrip('#')} = {t.base}{rule_suffix}")
    if prog.types: out.append("")
    for c in prog.caps:
        out.extend([f"capability {c.name.lstrip('#')} {{", f"  allow: [{', '.join(c.allow)}]", f"  deny: [{', '.join(c.deny)}]", "}", ""])
    for inf in prog.infers:
        params = ", ".join(f"{k}: {v}" for k, v in inf.inputs)
        out.extend([f"neural {inf.name.lstrip('#')}({params}) -> {inf.out_type}", f"  model: {inf.model_selector}", f"  budget: [{_format_budget_inline(inf.budget)}]", f"  verify: {inf.verify}", f"  fallback: {inf.fallback}", ""])
    for h in prog.holes:
        params = ", ".join(f"{k}: {v}" for k, v in h.inputs)
        if h.name in fill_map:
            fl = fill_map[h.name]
            synth = synthesize_filled_hole_node(h, fl)
            h_res = verify_node_smt(synth, holes_by_name=hole_map)
            status = f"[FILLED BY {fl.agent_meta} | {compute_node_merkle_hash(synth)} | {(VerdictStatus.PROVED + ' ✓') if h_res.status == VerdictStatus.PROVED and _static_ok else 'REJECTED ⚠'}]"
        else:
            status = "[OPEN ?HOLE — AWAITING SWARM WORKER]"
        out.append(f"hole {h.name.lstrip('#')}({params}) -> {h.out_type} {status}")
        for pre in h.spec.pre: out.append(f"  require {pre}")
        for post in h.spec.post: out.append(f"  ensure {post}")
        out.append("")
    for n in prog.nodes:
        result = verify_node_smt(n, holes_by_name=hole_map)
        evidence = result.evidence if _static_ok and result.status == VerdictStatus.PROVED else None
        out.append(_render_node_lens(
            n, holes_by_name=hole_map, contracts_only=contracts_only,
            evidence=evidence))
        out.append("")
    return "\n".join(out).strip() + "\n"


def _parse_budget_inline(raw: str) -> Dict[str, str]:
    inner, out = raw.strip().strip("[]"), {}
    for item in inner.split(","):
        s = item.strip()
        for op in ("<=", ">=", "=="):
            if op in s:
                k, v = s.split(op, 1)
                out[k.strip()] = f"{op}{v.strip()}"
                break
    return out


def reanchor_lens_edits(prog: ProgramAST, edited_lens_text: str, policy=None) -> LensReanchorReport:
    updated = copy.deepcopy(prog)
    hole_map = {h.name: h for h in updated.holes}
    parsed_specs: Dict[str, SpecBlock] = {}
    parsed_budgets: Dict[str, Dict[str, str]] = {}
    current_cap, in_body = None, False
    for raw_line in edited_lens_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("//"): continue
        m_cap = re.match(r"^capsule\s+([A-Za-z0-9_]+)\s*\(", line)
        if m_cap:
            current_cap = "#" + m_cap.group(1)
            parsed_specs[current_cap] = SpecBlock()
            in_body = False
            continue
        if current_cap is None: continue
        if line.startswith("{"): in_body = True; continue
        if line.startswith("}"): current_cap = None; in_body = False; continue
        if not in_body:
            if line.startswith("budget:"): parsed_budgets[current_cap] = _parse_budget_inline(line[7:])
            elif line.startswith("require "): parsed_specs[current_cap].pre.append(line[8:].strip())
            elif line.startswith("ensure "): parsed_specs[current_cap].post.append(line[7:].strip())
            elif line.startswith("invariant "): parsed_specs[current_cap].inv.append(line[10:].strip())
    report = LensReanchorReport(updated_program=updated)
    for idx, orig_node in enumerate(prog.nodes):
        new_node = updated.nodes[idx]
        old_hash = compute_node_merkle_hash(orig_node)
        spec_changed = False
        if new_node.name in parsed_specs:
            cs = parsed_specs[new_node.name]
            if cs.pre != orig_node.spec.pre or cs.post != orig_node.spec.post or cs.inv != orig_node.spec.inv:
                new_node.spec = cs; spec_changed = True
        if new_node.name in parsed_budgets and parsed_budgets[new_node.name] and parsed_budgets[new_node.name] != orig_node.budget:
            new_node.budget = parsed_budgets[new_node.name]; spec_changed = True
        new_hash = compute_node_merkle_hash(new_node)
        smt_res = verify_node_smt(new_node, holes_by_name=hole_map)
        if not spec_changed and smt_res.status == VerdictStatus.PROVED:
            report.capsules.append(CapsuleReanchorStatus(new_node.name, old_hash, new_hash, False, "UNCHANGED"))
        elif smt_res.status == VerdictStatus.PROVED:
            report.capsules.append(CapsuleReanchorStatus(new_node.name, old_hash, new_hash, True, _derived_formal_status(VerdictStatus.REANCHORED_PROVED, smt_res.evidence, expected_kind="node", expected_subject=smt_res.node_hash)))
        else:
            params_l1 = ", ".join(f"{k}: {v}" for k, v in new_node.inputs)
            hole_lines = [
                f"?hole {new_node.name}_resynth", f"  IN: [{params_l1}]", f"  OUT: {new_node.out_type}",
                f"  CAPS: [{', '.join(new_node.caps)}]", f"  BUDGET: [{_format_budget_inline(new_node.budget)}]", "  SPEC:",
            ] + [f"    PRE: {p}" for p in new_node.spec.pre] + [f"    POST: {p}" for p in new_node.spec.post] + [f"    INV: {p}" for p in new_node.spec.inv]
            report.capsules.append(CapsuleReanchorStatus(new_node.name, old_hash, new_hash, spec_changed, "BODY_INVALIDATED_NEEDS_RESYNTHESIS", smt_res.delta_report, "\n".join(hole_lines)))
    report.static_errors = analyze_program_static(updated, policy=policy)
    return report
