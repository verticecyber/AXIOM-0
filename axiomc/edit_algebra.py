"""Phase 31 (AX-EDIT-ALGEBRA): verified surgical edit algebra.

Six typed operators over the AST (deep-copied; inputs never mutated),
each finishing through a common gate: well-formedness, static
analysis, the semantic-diff engine (`!AXIOM-SEMANTIC-DIFF v0.1`), and
a regression check that a previously accepted target/cone stays
accepted. Authorization: `tighten_post` by a worker requires a
strictly stronger clause (Z3-proved non-implication by the old POST);
`weaken_pre` requires an Ed25519 role token signed by an architect
trust root over the canonical edit payload.
"""
import base64
import copy
import itertools
from dataclasses import dataclass

from .ast_nodes import effective_domain
from .ir import compute_program_hashes_v3, emit_l1
from .lexer_parser import VALID_OPCODES, AxiomLL1Parser, SyntaxErrorAxiom, parse_l1, validate_wellformed_ast
from .smt_verifier import (
    SMTTimeoutError, SMTUnknownError, _CapsuleZ3Prover, _bv128_spec_bool,
    _eval_concrete_expr, _is_int_like_type, eval_node_concrete,
    is_accepted_verdict, verify_equivalence, verify_program_smt,
)
from .static_analyzer import analyze_program_static
from .journal import canonical_json


class EditError(ValueError):
    pass


class EditRejectedError(EditError):
    def __init__(self, stage, message):
        super().__init__(f"{stage}: {message}")
        self.stage = stage


class EditAuthorizationError(EditError):
    pass


@dataclass
class EditResult:
    program: object
    diff: dict
    diff_text: str
    op: str
    target: str

    def new_source(self) -> str:
        return emit_l1(self.program)


def _find_node(prog, target):
    for n in prog.nodes:
        if n.name == target:
            return n
    raise EditRejectedError("TARGET_NOT_FOUND", f"@node {target} not found")


def _type_map(prog):
    return {t.name: t for t in prog.types}


def _int_vars(node, type_map):
    return [pn for pn, pt in node.inputs if _is_int_like_type(pt, type_map)]


def _fresh_out(prover):
    import z3
    return z3.BitVec("OUT", 128)


def _implies(prover, hyp_clauses, target_clause, env):
    """(holds, witness) for hyps => target; witness None when holds."""
    import z3
    hyps = [_bv128_spec_bool(c, env) for c in hyp_clauses]
    try:
        hit = prover.check_sat(hyps, z3.Not(_bv128_spec_bool(target_clause, env)),
                               extra_vars={"OUT": env["OUT"]})
    except (SMTTimeoutError, SMTUnknownError):
        return None, None
    if hit is None:
        return True, None
    wit = {k: v for k, v in hit[0].items() if k != "OUT"}
    return False, wit


def _domain_delta(old_prog, old_node, new_node, type_map, guard_info=None):
    """INPUT_DOMAIN_DELTA classification for Int64 nodes (symbolic when possible)."""
    if list(old_node.spec.pre) == list(new_node.spec.pre) and guard_info is None:
        return "IDENTICAL"
    iv = _int_vars(old_node, type_map)
    if len(iv) != len(_int_vars(new_node, type_map)):
        return "INCONCLUSIVE (arity)"
    # Expanded: new PRE allows inputs old PRE forbids.
    def _wit(pre_for_prover, sat_clauses, not_clause):
        import z3
        prover = _CapsuleZ3Prover(iv, list(pre_for_prover))
        env = dict(prover.param_bvs)
        env["OUT"] = _fresh_out(prover)
        hyps = [_bv128_spec_bool(c, env) for c in sat_clauses]
        extra = z3.Not(_bv128_spec_bool(not_clause, env)) if not_clause else z3.BoolVal(False)
        try:
            hit = prover.check_sat(hyps, extra)
        except (SMTTimeoutError, SMTUnknownError):
            return None
        return hit[0] if hit else None
    expanded = None
    shrunk = None
    if list(old_node.spec.pre) != list(new_node.spec.pre):
        # sat(new_pre ∧ ¬old_pre) via one clause at a time negation of the conjunction:
        prover_n = _CapsuleZ3Prover(iv, list(new_node.spec.pre))
        env_n = dict(prover_n.param_bvs); env_n["OUT"] = _fresh_out(prover_n)
        import z3
        hyps_n = [_bv128_spec_bool(c, env_n) for c in new_node.spec.pre]
        negs = [z3.Not(_bv128_spec_bool(c, env_n)) for c in old_node.spec.pre]
        try:
            hit = prover_n.check_sat(hyps_n, z3.Or(*negs) if negs else z3.BoolVal(False))
            expanded = hit[0] if hit else None
        except (SMTTimeoutError, SMTUnknownError):
            expanded = None
        prover_o = _CapsuleZ3Prover(iv, list(old_node.spec.pre))
        env_o = dict(prover_o.param_bvs); env_o["OUT"] = _fresh_out(prover_o)
        hyps_o = [_bv128_spec_bool(c, env_o) for c in old_node.spec.pre]
        negs_o = [z3.Not(_bv128_spec_bool(c, env_o)) for c in new_node.spec.pre]
        try:
            hit = prover_o.check_sat(hyps_o, z3.Or(*negs_o) if negs_o else z3.BoolVal(False))
            shrunk = hit[0] if hit else None
        except (SMTTimeoutError, SMTUnknownError):
            shrunk = None
        if expanded is not None and shrunk is not None:
            return f"CHANGED expanded_witness={expanded} shrunk_witness={shrunk}"
        if expanded is not None:
            return f"EXPANDED witness={expanded}"
        if shrunk is not None:
            return f"SHRUNK witness={shrunk}"
        return "IDENTICAL"
    # Guard-restricted domain: boundary-sample search for a PRE input the guard rejects.
    if guard_info is not None:
        wit = _guard_witness(old_prog, old_node, guard_info)
        if wit is not None:
            return f"RESTRICTED_BY_GUARD witness={wit}"
        return "IDENTICAL_ON_SAMPLES"
    return "IDENTICAL"


def _partial_env(old_node, upto_idx, vec, prog):
    """Concrete env (inputs + regs defined before upto_idx) for one sample."""
    type_map = _type_map(prog)
    node_map = {n.name: n for n in prog.nodes}
    hole_map = {h.name: h for h in prog.holes}
    fill_map = {f.hole_name: f for f in prog.fills}
    env = {pn: vec[i] for i, (pn, _pt) in enumerate(old_node.inputs)}
    for k in range(upto_idx):
        partial = copy.deepcopy(old_node)
        partial.body = old_node.body[: k + 1]
        partial.ret_expr = old_node.body[k].reg
        partial.spec.post = []
        try:
            st, val = eval_node_concrete(partial, vec, node_map, hole_map, fill_map,
                                         profile=prog.profile)
        except Exception:
            return None
        if st != "OK":
            return None
        env[old_node.body[k].reg] = val
    return env


def _guard_witness(prog, old_node, guard_info):
    idx, cond = guard_info
    type_map = _type_map(prog)
    iv_names = [pn for pn, _pt in old_node.inputs]
    boundary = [-10, -2, -1, 0, 1, 2, 5, 10, 100]
    combos = itertools.product(boundary, repeat=len(iv_names)) if len(iv_names) <= 3 else \
        itertools.islice(itertools.product(boundary, repeat=len(iv_names)), 2000)
    for vec in combos:
        env_pre = {pn: vec[i] for i, pn in enumerate(iv_names)}
        try:
            if not all(bool(_eval_concrete_expr(c, env_pre)) for c in old_node.spec.pre):
                continue
        except Exception:
            continue
        env = _partial_env(old_node, idx, list(vec), prog)
        if env is None:
            continue
        try:
            if not bool(_eval_concrete_expr(cond, env)):
                return env_pre
        except Exception:
            continue
    return None


def _strength_delta(old_node, new_node, type_map):
    old_post = list(old_node.spec.post)
    new_post = list(new_node.spec.post)
    if set(old_post) == set(new_post):
        return "IDENTICAL"
    iv = _int_vars(old_node, type_map)
    if iv and len(iv) == len(_int_vars(new_node, type_map)):
        # old => new ?  new => old ?  (under PRE, OUT fresh)
        def _impl(hyp_post, target_post):
            prover = _CapsuleZ3Prover(iv, list(old_node.spec.pre))
            env = dict(prover.param_bvs); env["OUT"] = _fresh_out(prover)
            hyps = [_bv128_spec_bool(c, env) for c in list(old_node.spec.pre) + list(hyp_post)]
            holds_all = True
            for tc in target_post:
                import z3
                try:
                    hit = prover.check_sat(hyps, z3.Not(_bv128_spec_bool(tc, env)))
                except (SMTTimeoutError, SMTUnknownError):
                    return None
                if hit is not None:
                    holds_all = False
                    break
            return holds_all
        old_to_new = _impl(old_post, new_post)
        new_to_old = _impl(new_post, old_post)
        if old_to_new is None or new_to_old is None:
            pass
        elif old_to_new and new_to_old:
            return "IDENTICAL"
        elif new_to_old and not old_to_new:
            return "STRONGER"
        elif old_to_new and not new_to_old:
            return "WEAKER"
        else:
            return "INCOMPARABLE"
    # Syntactic fallback (non-Int64 nodes): set inclusion.
    if set(old_post) < set(new_post):
        return "STRONGER"
    if set(new_post) < set(old_post):
        return "WEAKER"
    return "INCOMPARABLE"


def _budget_delta(old_node, new_node):
    if dict(old_node.budget) == dict(new_node.budget):
        return "IDENTICAL"
    parts = []
    for k in sorted(set(old_node.budget) | set(new_node.budget)):
        o, n = old_node.budget.get(k), new_node.budget.get(k)
        if o != n:
            parts.append(f"{k}: {o} -> {n}")
    return "; ".join(parts) if parts else "IDENTICAL"


def compute_semantic_diff(old_prog, new_prog, target, guard_info=None):
    type_map = _type_map(old_prog)
    old_node = _find_node(old_prog, target)
    new_node = _find_node(new_prog, target)
    domain = _domain_delta(old_prog, old_node, new_node, type_map, guard_info)
    # Output equivalence on the shared (old PRE) domain via verify_equivalence.
    merged = copy.deepcopy(new_prog)
    old_copy = copy.deepcopy(old_node)
    old_copy.name = target + "__old"
    merged.nodes.append(old_copy)
    try:
        eq = verify_equivalence(merged, old_copy.name, target)
        if str(eq.status) == "EQUIV_PROVED":
            out_eq = "PROVED_IDENTICAL"
        elif str(eq.status) == "NOT_EQUIVALENT":
            out_eq = f"DIVERGENT witness={eq.witness}"
        else:
            out_eq = f"INCONCLUSIVE ({eq.status})"
    except Exception as exc:  # equivalence engine limits (non-Int64 theories)
        out_eq = f"INCONCLUSIVE ({type(exc).__name__})"
    diff = {
        "target": target,
        "input_domain_delta": domain,
        "output_equivalence_on_shared_ok": out_eq,
        "contract_strength_delta": _strength_delta(old_node, new_node, type_map),
        "budget_delta": _budget_delta(old_node, new_node),
    }
    text = ("!AXIOM-SEMANTIC-DIFF v0.1\n"
            f"TARGET: {target}\n"
            f"INPUT_DOMAIN_DELTA: {diff['input_domain_delta']}\n"
            f"OUTPUT_EQUIVALENCE_ON_SHARED_OK: {diff['output_equivalence_on_shared_ok']}\n"
            f"CONTRACT_STRENGTH_DELTA: {diff['contract_strength_delta']}\n"
            f"BUDGET_DELTA: {diff['budget_delta']}")
    return diff, text


def _finish(old_prog, new_prog, target, op, policy=None, guard_info=None, cone_check=False):
    try:
        validate_wellformed_ast(new_prog)
    except SyntaxErrorAxiom as exc:
        raise EditRejectedError("POST_EDIT_WELLFORMED", str(exc)) from exc
    if policy is not None or not _requires_policy(new_prog):
        errs = [e for e in analyze_program_static(new_prog, policy=policy)
                if "POLICY_REQUIRED" not in e]
        if errs:
            raise EditRejectedError("POST_EDIT_STATIC", errs[0][:400])
    old_res = {r.node_name: r for r in verify_program_smt(old_prog)}
    new_res = {r.node_name: r for r in verify_program_smt(new_prog)}
    names = [target]
    if cone_check:
        names += sorted(_reverse_cone(old_prog, target) - {target})
    for nm in names:
        o = old_res.get(nm)
        if o is not None and is_accepted_verdict(o.status):
            n = new_res.get(nm)
            if n is None or not is_accepted_verdict(n.status):
                raise EditRejectedError(
                    "REGRESSION",
                    f"{nm} was accepted ({o.status}) and is not accepted after the edit "
                    f"({getattr(n, 'status', None)}: {(getattr(n, 'delta_report', '') or '')[:200]})")
    diff, text = compute_semantic_diff(old_prog, new_prog, target, guard_info)
    return EditResult(program=new_prog, diff=diff, diff_text=text, op=op, target=target)


def _requires_policy(prog):
    from .static_analyzer import program_requires_policy
    return program_requires_policy(prog)


def _reverse_cone(prog, target):
    refs = {}
    for n in prog.nodes:
        refs[n.name] = {m for ins in n.body
                        for m in _hash_refs(ins.args)}
    cone, frontier = set(), {target}
    while frontier:
        nxt = set()
        for nm, rs in refs.items():
            if rs & frontier and nm not in cone:
                cone.add(nm); nxt.add(nm)
        frontier = nxt
    return cone


import re as _re_hash
def _hash_refs(args):
    return set(_re_hash.findall(r"#[A-Za-z_][A-Za-z0-9_]*", args or ""))


def _bracket_items(args_rest):
    return AxiomLL1Parser._parse_bracket_list(args_rest, 1)


def replace_instr(prog, target, reg_name, new_op, new_args, policy=None):
    if new_op not in VALID_OPCODES:
        raise EditRejectedError("INVALID_OPCODE", f"'{new_op}' is not a valid opcode")
    new = copy.deepcopy(prog)
    node = _find_node(new, target)
    idx = next((i for i, ins in enumerate(node.body) if ins.reg == reg_name), None)
    if idx is None:
        raise EditRejectedError("REG_NOT_FOUND", f"no instruction defines {reg_name} in {target}")
    node.body[idx].op = new_op
    node.body[idx].args = new_args
    return _finish(prog, new, target, "replace_instr", policy=policy)


def add_guard(prog, target, before_reg, cond_expr, else_ret="Rejected(0)", policy=None):
    new = copy.deepcopy(prog)
    node = _find_node(new, target)
    idx = next((i for i, ins in enumerate(node.body) if ins.reg == before_reg), None)
    if idx is None:
        raise EditRejectedError("REG_NOT_FOUND", f"no instruction defines {before_reg} in {target}")
    existing = {ins.reg for ins in node.body}
    gname, k = "%guard", 0
    while gname in existing:
        k += 1; gname = f"%guard{k}"
    from .ast_nodes import Instruction
    guard = Instruction(reg=gname, op="GUARD",
                        args=f"({cond_expr}) ELSE RET {else_ret}")
    node.body.insert(idx, guard)
    return _finish(prog, new, target, "add_guard", policy=policy,
                   guard_info=(idx, cond_expr))


def _parse_body_lines(template_node, body_lines, ret_expr):
    tmpl = ("!AXIOM v0.1 @core\n@node #tmpl\n  IN: [" +
            ", ".join(f"{k}: {v}" for k, v in template_node.inputs) +
            f"]\n  OUT: {template_node.out_type}\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n"
            "    PRE: 1 == 1\n  BODY:\n" +
            "\n".join("    " + ln.strip() for ln in body_lines) +
            f"\n    RET {ret_expr}\n")
    parsed = parse_l1(tmpl)
    return parsed.nodes[0].body, parsed.nodes[0].ret_expr


def replace_body(prog, target, body_lines, ret_expr, policy=None):
    new = copy.deepcopy(prog)
    node = _find_node(new, target)
    try:
        body, rex = _parse_body_lines(node, list(body_lines), ret_expr)
    except SyntaxErrorAxiom as exc:
        raise EditRejectedError("BODY_PARSE", str(exc)) from exc
    node.body, node.ret_expr = body, rex
    return _finish(prog, new, target, "replace_body", policy=policy)


def swap_callee(prog, target, call_reg, new_callee_ref, policy=None):
    new = copy.deepcopy(prog)
    node = _find_node(new, target)
    idx = next((i for i, ins in enumerate(node.body) if ins.reg == call_reg), None)
    if idx is None:
        raise EditRejectedError("REG_NOT_FOUND", f"no instruction defines {call_reg} in {target}")
    ins = node.body[idx]
    parts = (ins.args or "").strip().split(None, 1)
    if not parts:
        raise EditRejectedError("NOT_A_CALL", f"{call_reg} has no callee reference")
    old_ref = parts[0]
    nodes_by_name = {n.name: n for n in new.nodes}
    by_hash = compute_program_hashes_v3(new)
    ref = new_callee_ref
    if ref.startswith("#h3_"):
        inv = {v: k for k, v in by_hash.items()}
        if ref not in inv:
            raise EditRejectedError("CALLEE_NOT_FOUND", f"unknown callee hash {ref}")
        ref_name = inv[ref]
    else:
        ref_name = ref
    if ref_name not in nodes_by_name:
        raise EditRejectedError("CALLEE_NOT_FOUND", f"unknown callee {ref_name}")
    callee = nodes_by_name[ref_name]
    old_callee = nodes_by_name.get(old_ref)
    args_rest = parts[1] if len(parts) > 1 else ""
    try:
        call_args = _bracket_items(args_rest) if args_rest.strip() else []
    except Exception:
        call_args = []
    expected = len([1 for _pn, pt in callee.inputs if "@cap" not in pt])
    if len(call_args) != expected:
        raise EditRejectedError(
            "CALLEE_ARITY",
            f"{ref_name} expects {expected} scalar args, call supplies {len(call_args)}")
    if old_callee is not None:
        if callee.out_type.split("<Origin:", 1)[0].strip() != old_callee.out_type.split("<Origin:", 1)[0].strip():
            raise EditRejectedError(
                "CALLEE_OUT_TYPE",
                f"out type {callee.out_type} != current callee out {old_callee.out_type}")
    if not set(callee.caps) <= set(node.caps):
        raise EditRejectedError(
            "CALLEE_CAPS",
            f"callee caps {sorted(set(callee.caps) - set(node.caps))} exceed {target} CAPS")
    ins.args = ref_name + ((" " + args_rest) if args_rest else "")
    return _finish(prog, new, target, "swap_callee", policy=policy)


def tighten_post(prog, target, added_post_expr, role="architect", policy=None):
    if role not in ("architect", "worker"):
        raise EditAuthorizationError(f"unknown role '{role}'")
    new = copy.deepcopy(prog)
    node = _find_node(new, target)
    if role == "worker":
        type_map = _type_map(prog)
        iv = _int_vars(node, type_map)
        if not iv:
            raise EditAuthorizationError(
                "worker tighten_post requires an Int64 symbolic strictness proof")
        prover = _CapsuleZ3Prover(iv, list(node.spec.pre))
        env = dict(prover.param_bvs); env["OUT"] = _fresh_out(prover)
        hyp_clauses = list(node.spec.pre) + list(node.spec.post)
        holds, _w = _implies(prover, hyp_clauses, added_post_expr, env)
        if holds is None:
            raise EditAuthorizationError("worker tighten_post strictness is inconclusive (Z3 timeout/unknown)")
        if holds:
            raise EditAuthorizationError(
                "worker tighten_post rejected: the added clause is already implied "
                "by PRE+POST (not strictly stronger)")
    node.spec.post = list(node.spec.post) + [added_post_expr]
    return _finish(prog, new, target, "tighten_post", policy=policy)


def sign_edit_token(private_key, signer_did: str, payload: dict) -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    if not isinstance(private_key, Ed25519PrivateKey):
        raise TypeError("edit token key must be an Ed25519PrivateKey")
    token = {"signer_did": signer_did, "payload": payload}
    sig = private_key.sign(canonical_json(payload).encode("utf-8"))
    token["signature"] = base64.b64encode(sig).decode("ascii")
    return token


def verify_architect_token(token, trust_store, payload: dict) -> bool:
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        if not token or trust_store is None:
            return False
        did = str(token.get("signer_did", ""))
        root = trust_store.roots.get(did)
        if root is None or "architect" not in (root.roles or []):
            return False
        if trust_store.is_revoked(did):
            return False
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(root.public_key_b64, validate=True))
        pub.verify(base64.b64decode(str(token.get("signature", "")), validate=True),
                   canonical_json(payload).encode("utf-8"))
        return True
    except Exception:
        return False


def weaken_pre(prog, target, new_pre_list, role_token=None, trust_store=None, policy=None):
    payload = {"op": "weaken_pre", "target": target, "new_pre": list(new_pre_list)}
    if not verify_architect_token(role_token, trust_store, payload):
        raise EditAuthorizationError(
            "weaken_pre requires an Ed25519 role token signed by an architect trust root")
    new = copy.deepcopy(prog)
    node = _find_node(new, target)
    node.spec.pre = list(new_pre_list)
    return _finish(prog, new, target, "weaken_pre", policy=policy, cone_check=True)
