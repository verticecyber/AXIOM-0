"""Zero-Trust Multi-Model Swarm Orchestrator for AXIOM-0."""
from concurrent.futures import ThreadPoolExecutor
import copy, json, os, threading, time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple
import urllib.request
from .tiers import AssuranceKind, VerdictStatus
from .ast_nodes import FillDecl, HoleDecl, ProgramAST
from .ir import compute_node_merkle_hash
from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast
from .merkle_cache import AxiomMerkleCache, BuildArtifact
from .resources import get_primer_text
from .smt_verifier import is_accepted_verdict, verify_node_smt
from .static_analyzer import analyze_node_static, analyze_program_static, compute_taint_summaries, synthesize_filled_hole_node


@dataclass
class HoleAttemptRecord:
    attempt: int; agent_id: str; status: str; stage: str; elapsed_ms: float
    delta_feedback: Optional[str] = None; merkle_hash: Optional[str] = None


@dataclass
class HoleResolutionResult:
    hole_name: str; resolved: bool; accepted_fill: Optional[FillDecl] = None
    merkle_hash: str = ""; attempts: List[HoleAttemptRecord] = field(default_factory=list)


@dataclass
class SwarmExecutionReport:
    architect_proved: bool; all_holes_resolved: bool; total_ms: float
    holes_total: int; holes_resolved: int; initial_rejections_caught: int; auto_repairs_succeeded: int
    resolutions: Dict[str, HoleResolutionResult] = field(default_factory=dict)
    merged_program: Optional[ProgramAST] = None; native_artifact: Optional[BuildArtifact] = None; receipt_text: str = ""
    architect_status: str = ""; architect_assurance: str = ""


def extract_minimal_hole_slice_l1(prog: ProgramAST, hole: HoleDecl) -> str:
    needed_caps = set(hole.caps)
    lines = [f"// ISOLATED ZERO-TRUST TASK SLICE FOR {hole.name}"]
    for c in prog.caps:
        if c.name in needed_caps:
            lines.extend([f"@cap {c.name}", f"  ALLOW: [{', '.join(c.allow)}]", f"  DENY: [{', '.join(c.deny)}]"])
    params = ", ".join(f"{k}: {v}" for k, v in hole.inputs)
    bud = ", ".join(f"{k}{v}" for k, v in hole.budget.items())
    lines.extend([f"?hole {hole.name}", f"  IN: [{params}]", f"  OUT: {hole.out_type}", f"  CAPS: [{', '.join(hole.caps)}]", f"  BUDGET: [{bud}]", "  SPEC:"])
    lines.extend([f"    PRE: {p}" for p in hole.spec.pre] + [f"    POST: {p}" for p in hole.spec.post] + [f"    INV: {p}" for p in hole.spec.inv])
    return "\n".join(lines) + "\n"


class SwarmWorker:
    def __init__(self, agent_id: str): self.agent_id = agent_id
    def synthesize_fill(self, hole: HoleDecl, hole_slice_l1: str, delta_feedback: Optional[str], attempt: int) -> str: raise NotImplementedError


class CallableSwarmWorker(SwarmWorker):
    def __init__(self, agent_id: str, fn: Callable[[HoleDecl, str, Optional[str], int], str]):
        super().__init__(agent_id); self._fn = fn
    def synthesize_fill(self, hole, hole_slice_l1, delta_feedback, attempt):
        return self._fn(hole, hole_slice_l1, delta_feedback, attempt)


class LocalHTTPFillWorker(SwarmWorker):
    def __init__(self, agent_id: str, endpoint: str, primer_path: str = "AXIOM_PRIMER.txt", mode: str = "llamacpp"):
        super().__init__(agent_id); self.endpoint = endpoint; self.mode = mode
        self.primer = open(primer_path, encoding="utf-8").read() if os.path.exists(primer_path) else get_primer_text()
    def synthesize_fill(self, hole, hole_slice_l1, delta_feedback, attempt):
        prompt = f"{self.primer}\n\n[TASK]: Emit ONLY `@fill {hole.name} BY {self.agent_id}` satisfying:\n{hole_slice_l1}"
        if delta_feedback: prompt += f"\n[PREVIOUS ATTEMPT REJECTED]:\n{delta_feedback}\n"
        payload = {"prompt": prompt, "temperature": 0.0, "n_predict": 128} if self.mode == "llamacpp" else {"model": self.agent_id, "prompt": prompt, "stream": False, "options": {"temperature": 0.0}}
        req = urllib.request.Request(self.endpoint, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return (body.get("content") or body.get("response") or "").strip()


def _parse_single_fill(fill_l1: str, hole_name: str) -> Tuple[Optional[FillDecl], Optional[str]]:
    try: parsed = parse_l1(f"!AXIOM v0.1 @core\n\n{fill_l1.strip()}\n", validate_symbols=False)
    except SyntaxErrorAxiom as exc:
        return None, f"!AXIOM-DELTA v0.1\nSTATUS: REJECTED\nTARGET: ?hole {hole_name}\nSTAGE: LL1_SYNTAX_CHECK\nVIOLATED: {exc}"
    if len(parsed.fills) != 1 or parsed.fills[0].hole_name != hole_name:
        return None, f"!AXIOM-DELTA v0.1\nSTATUS: REJECTED\nTARGET: ?hole {hole_name}\nSTAGE: SWARM_HOLE_CHECK\nVIOLATED: Invalid @fill block"
    return parsed.fills[0], None


class SwarmOrchestrator:
    def __init__(self, workers: Dict[str, SwarmWorker], default_worker: Optional[SwarmWorker] = None, max_attempts: int = 3, cache: Optional[AxiomMerkleCache] = None, max_parallel: int = 4, policy=None):
        self.policy = policy
        self.workers = workers; self.default_worker = default_worker or next(iter(workers.values()))
        self.max_attempts = max_attempts; self.cache = cache or AxiomMerkleCache(); self.max_parallel = max_parallel; self._verifier_lock = threading.Lock()

    def execute_swarm(self, architect_src_or_ast, compile_native: bool = True) -> SwarmExecutionReport:
        t_start = time.perf_counter()
        base_prog = parse_l1(architect_src_or_ast) if isinstance(architect_src_or_ast, str) else copy.deepcopy(architect_src_or_ast)
        cap_map, infer_map, hole_map = {c.name: c for c in base_prog.caps}, {i.name: i for i in base_prog.infers}, {h.name: h for h in base_prog.holes}
        already_filled = {fl.hole_name: fl for fl in base_prog.fills}
        arch_errs = analyze_program_static(base_prog, policy=self.policy)
        if arch_errs: raise ValueError("Architect Blueprint Static Failure:\n" + "\n".join(arch_errs))
        _arch_results = []
        with self._verifier_lock:
            for node in base_prog.nodes:
                r = verify_node_smt(node, holes_by_name=hole_map, target_kind="@node")
                _arch_results.append(r)
                if not is_accepted_verdict(r.status): raise ValueError(f"Architect Blueprint SMT Failure:\n{r.delta_report}")
        from .smt_verifier import aggregate_verdict as _agg_arch
        _arch_status, _arch_kind = _agg_arch(_arch_results) if _arch_results else (VerdictStatus.PARTIAL_REJECTED, AssuranceKind.FORMAL)
        unresolved = [h for h in base_prog.holes if h.name not in already_filled]

        def _solve_one(hole: HoleDecl) -> HoleResolutionResult:
            worker, slice_l1 = self.workers.get(hole.name, self.default_worker), extract_minimal_hole_slice_l1(base_prog, hole)
            rec, delta_fb = HoleResolutionResult(hole_name=hole.name, resolved=False), None
            for att in range(1, self.max_attempts + 1):
                ta = time.perf_counter()
                fl, syn_d = _parse_single_fill(worker.synthesize_fill(hole, slice_l1, delta_fb, att), hole.name)
                if syn_d or fl is None:
                    rec.attempts.append(HoleAttemptRecord(att, worker.agent_id, VerdictStatus.REJECTED, "LL1_SYNTAX_CHECK", (time.perf_counter() - ta) * 1000.0, syn_d)); delta_fb = syn_d; continue
                synth = synthesize_filled_hole_node(hole, fl)
                try:
                    validate_wellformed_ast(ProgramAST(base_prog.version, base_prog.profile, types=base_prog.types, caps=base_prog.caps, externs=base_prog.externs, infers=base_prog.infers, holes=[h2 for h2 in base_prog.holes if h2.name != hole.name], nodes=[synth]))
                except SyntaxErrorAxiom as wf_exc:
                    wf_d = f'!AXIOM-DELTA v0.1\nSTATUS: REJECTED\nTARGET: ?hole {hole.name}\nSTAGE: LL1_SYNTAX_CHECK\nVIOLATED: {wf_exc}'
                    rec.attempts.append(HoleAttemptRecord(att, fl.agent_meta, VerdictStatus.REJECTED, 'LL1_SYNTAX_CHECK', (time.perf_counter() - ta) * 1000.0, wf_d)); delta_fb = wf_d; continue
                _rt,_ht,_rm,_hm = compute_taint_summaries(base_prog, policy=self.policy)
                st_errs = analyze_node_static(synth, cap_map, infer_map, hole_map, already_filled, {t.name: t for t in base_prog.types}, {n.name: n for n in base_prog.nodes}, target_kind=f"@fill({fl.agent_meta})", policy=self.policy, return_taint=_rt, hole_taint=_ht, return_meta=_rm, hole_meta=_hm)
                if st_errs:
                    je = "\n".join(st_errs)
                    stg = next((ln.split(":", 1)[1].strip() for ln in je.splitlines() if ln.startswith("STAGE:")), "CAPABILITY_OR_TAINT_CHECK")
                    rec.attempts.append(HoleAttemptRecord(att, fl.agent_meta, VerdictStatus.REJECTED, stg, (time.perf_counter() - ta) * 1000.0, je)); delta_fb = je; continue
                with self._verifier_lock:
                    sr = verify_node_smt(synth, holes_by_name=hole_map, types_by_name={t.name: t for t in base_prog.types}, nodes_by_name={n.name: n for n in base_prog.nodes}, fills_by_name=already_filled, target_kind=f"@fill({fl.agent_meta})")
                dt = (time.perf_counter() - ta) * 1000.0
                if not is_accepted_verdict(sr.status):
                    rec.attempts.append(HoleAttemptRecord(att, fl.agent_meta, VerdictStatus.REJECTED, "SMT_SPEC_CHECK", dt, sr.delta_report)); delta_fb = sr.delta_report; continue
                mh = compute_node_merkle_hash(synth)
                rec.attempts.append(HoleAttemptRecord(att, fl.agent_meta, sr.status, "ALL_GATES_PASSED", dt, None, mh))
                rec.resolved, rec.accepted_fill, rec.merkle_hash = True, fl, mh
                return rec
            return rec

        resolutions: Dict[str, HoleResolutionResult] = {}
        if unresolved:
            with ThreadPoolExecutor(max_workers=min(self.max_parallel, len(unresolved))) as pool:
                futs = {h.name: pool.submit(_solve_one, h) for h in unresolved}
                for hn, fut in futs.items(): resolutions[hn] = fut.result()
        merged, init_rej, auto_rep, all_ok = copy.deepcopy(base_prog), 0, 0, True
        for h in unresolved:
            r = resolutions[h.name]; rc = sum(1 for a in r.attempts if a.status == VerdictStatus.REJECTED); init_rej += rc
            if r.resolved and r.accepted_fill:
                merged.fills.append(r.accepted_fill)
                if rc > 0: auto_rep += 1
            else: all_ok = False
        art = self.cache.build_verified(merged, policy=self.policy) if (all_ok and compile_native) else None
        rep = SwarmExecutionReport(_arch_status == VerdictStatus.PROVED, all_ok, (time.perf_counter() - t_start) * 1000.0, len(base_prog.holes), len(already_filled) + sum(1 for r in resolutions.values() if r.resolved), init_rej, auto_rep, resolutions, merged if all_ok else None, art,
                                   architect_status=_arch_status, architect_assurance=_arch_kind)
        rep.receipt_text = format_swarm_receipt(rep)
        return rep


def format_swarm_receipt(rep: SwarmExecutionReport) -> str:
    lines = [
        "!AXIOM-SWARM-RECEIPT v0.1",
        f"STATUS: {VerdictStatus.CONVERGED_VERIFIED if (rep.all_holes_resolved and rep.architect_proved and all(a.status == VerdictStatus.PROVED for r in rep.resolutions.values() for a in r.attempts if a.status != VerdictStatus.REJECTED)) else ('CONVERGED' if rep.all_holes_resolved else 'INCOMPLETE_REJECTED')}",
        (f"ARCHITECT_SPEC: {VerdictStatus.PROVED}_MODULAR_ASSUME_GUARANTEE ✓" if rep.architect_proved
         else f"ARCHITECT_SPEC: {getattr(rep, 'architect_status', '') or 'UNVERIFIED'} (assurance={getattr(rep, 'architect_assurance', '') or 'unknown'}; modular guarantee not SMT-proven)"),
        f"HOLES_RESOLVED: {rep.holes_resolved} / {rep.holes_total}",
        f"ZERO_TRUST_BLOCKS: {rep.initial_rejections_caught} unsafe/buggy @fills blocked",
        f"AUTO_REPAIRS: {rep.auto_repairs_succeeded} converged via !AXIOM-DELTA",
        f"TOTAL_SWARM_TIME: {rep.total_ms:.2f} ms",
    ]
    if rep.native_artifact:
        lines.append(f"FUSED_BINARY: {rep.native_artifact.cache_key} (cache_hit={rep.native_artifact.cache_hit}, {rep.native_artifact.so_path})")
    lines.append("HOLE_LEDGER:")
    for hn, res in rep.resolutions.items():
        ch = " -> ".join(f"#{a.attempt}:{a.status}[{a.stage}]" for a in res.attempts)
        ag = res.accepted_fill.agent_meta if res.accepted_fill else "UNRESOLVED"
        lines.append(f"  {hn:<24} | {res.merkle_hash or 'NONE':<15} | BY {ag:<24} | {ch}")
    return "\n".join(lines)
