"""Unified CLI (`axiom` / `axiomc` v0.11.0 — Merkle Registry, Distributed Swarm & Deterministic Replay)."""
import argparse, json, os, subprocess, sys, tempfile
from typing import List, Optional
from .tiers import VerdictStatus
from . import __version__
from .codegen_c import _c_ident, generate_c11_module
from .experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
from .codegen_wasm import emit_wit, generate_wasm_module
from .experimental.codegen_aarch64 import generate_aarch64_elf
from .codegen_x86_64 import generate_x86_64_elf
from .wasm_vm import AxiomWasmVM
from .gbnf_gen import generate_scoped_gbnf
from .infer_bridge import generate_return_gbnf
from .ir import compute_node_merkle_hash, emit_l1, encode_l0_v3_binary
from .lens import reanchor_lens_edits, render_lens
from .lexer_parser import SyntaxErrorAxiom, parse_l1
from .lsp_server import AxiomLSPServer
from .mcp_server import AxiomMCPServer
from .merkle_cache import AxiomMerkleCache
from .query_index import entries_to_json_dicts, index_workspace, query_capsules
from .registry import AxiomMerkleRegistry, RegistryError
from .replay import ExecutionTape, ReplayError, record_execution, replay_execution
from .resources import get_gbnf_grammar_text, get_native_compiler_source_path, get_primer_text, get_runtime_header_path
from .smt_verifier import aggregate_verdict, assurance_kind_for_result, is_accepted_verdict, verify_equivalence, verify_program_smt
from .policy import PolicyError, load_policy_file, program_requires_policy
from .static_analyzer import analyze_program_static
from .graph_workspace import AxiomGraphWorkspace
from .step_checker import check_partial_step
from .synth import synthesize_program_cegis


def _load_program(src: str, registry_dir: Optional[str] = None):
    prog = parse_l1(src)
    if prog.imports and registry_dir:
        prog = AxiomMerkleRegistry(registry_dir).link_program(prog)
    return prog


def check_source(src: str, as_json: bool = False, registry_dir: Optional[str] = None,
                 policy_path: Optional[str] = None, require_policy: bool = True,
                 policy=None, allow_unsigned_policy: bool = False,
                 trusted_keys_path: Optional[str] = None) -> int:
    """Static + SMT check.

    Phase 20 policy boundary: structural GATE/taint soundness is always
    enforced. An Architect policy (``--policy``) additionally governs every
    @cap grant and GATE declassification bound; ``--require-policy`` makes
    that policy mandatory whenever the program declassifies via GATE or
    declares @cap authority. Without a policy, a capsule's own @cap
    declaration is only a request shape -- runtime authority still requires
    an explicit host cap_handler (see AxiomMerkleCache strict mode).
    """
    try:
        prog = _load_program(src, registry_dir=registry_dir)
    except (SyntaxErrorAxiom, RegistryError) as exc:
        print(json.dumps({"status": VerdictStatus.REJECTED, "stage": "LL1_SYNTAX", "error": str(exc)}, indent=2) if as_json else str(exc))
        return 1
    if policy_path and policy is None:
        try:
            policy = load_policy_file(policy_path, allow_unsigned_policy=allow_unsigned_policy,
                                      trusted_keys_path=trusted_keys_path)
        except (PolicyError, OSError) as exc:
            print(json.dumps({"status": VerdictStatus.REJECTED, "stage": "POLICY_LOAD", "error": str(exc)}, indent=2) if as_json else f"POLICY REJECTED: {exc}")
            return 1
    if require_policy and policy is None and program_requires_policy(prog):
        msg = "Architect policy required (--policy policy.axpolicy.json): program declares @cap/GATE declassification"
        print(json.dumps({"status": VerdictStatus.REJECTED, "stage": "POLICY_REQUIRED", "error": msg}, indent=2) if as_json else f"REJECTED: {msg}")
        return 1
    audit_log = []
    st_errs = analyze_program_static(prog, policy=policy, audit_log=audit_log)
    if st_errs:
        print(json.dumps({"status": VerdictStatus.REJECTED, "stage": "STATIC_BOUNDARY", "deltas": st_errs}, indent=2) if as_json else "\n".join(st_errs))
        return 1
    results, jrecs = verify_program_smt(prog), []
    for res in results:
        jrecs.append({"target": res.node_name, "hash": res.node_hash, "engine": res.engine, "tier": res.proof_tier, "obligations": res.obligations_checked, "tests_passed": res.tests_passed, "status": res.status,
                      "assurance_kind": assurance_kind_for_result(res), "properties_checked": res.properties_checked,
                      "properties_instrumented": res.properties_instrumented, "samples_checked": res.samples_checked})
        if not as_json:
            print(f"{res.status} ✓  {res.node_name} ({res.node_hash}) [{res.proof_tier}/{res.engine}, {res.obligations_checked} obligations, {res.tests_passed} TESTs]")
    _agg_status, _agg_kind = aggregate_verdict(results)
    if _agg_status in (VerdictStatus.PARTIAL_REJECTED, VerdictStatus.INCONCLUSIVE_PARTIAL):
        _offender = next((r for r in results if not is_accepted_verdict(r.status)), results[0])
        print(json.dumps({"status": _agg_status, "stage": "BATCH_PARTIAL_REJECTED" if _agg_status == VerdictStatus.PARTIAL_REJECTED else "BATCH_INCONCLUSIVE_PARTIAL", "target": _offender.node_name, "hash": _offender.node_hash, "delta": _offender.delta_report, "capsules": jrecs}, indent=2) if as_json else (_offender.delta_report or _agg_status))
        return 1
    if as_json:
        print(json.dumps({"status": _agg_status, "verification_status": _agg_status, "assurance_kind": _agg_kind, "capsules": jrecs, "declassify_audit": audit_log}, indent=2))
    return 0


def build_standalone_elf(src, out_bin: str, rt_header_path: Optional[str] = None, extra_cflags: Optional[List[str]] = None, policy=None, cap_bridge: Optional[str] = None, infer_mock: bool = False) -> None:
    resolved_rt = rt_header_path or get_runtime_header_path()
    prog = parse_l1(src) if isinstance(src, str) else src
    AxiomMerkleCache(rt_header_path=resolved_rt).build_verified(prog, policy=policy)
    fn_node = prog.nodes[0]
    fn_c, node_hash = f"ax_invoke_{_c_ident(fn_node.name)}", compute_node_merkle_hash(fn_node)
    c_mod = generate_c11_module(prog, runtime_header=resolved_rt)
    driver = "\n".join([
        "#include <stdio.h>", "#include <stdlib.h>", "#include <inttypes.h>", "",
        "static void ax_default_standalone_infer(int32_t infer_id, const char* txt, int64_t aux, ax_infer_res_t* out_r) {",
        ("    (void)infer_id; (void)txt; (void)aux; out_r->value = 10; out_r->conf_bps = 9900; out_r->status = 0; /* explicit --standalone-infer-mock */" if infer_mock else
         "    (void)infer_id; (void)txt; (void)aux; out_r->value = 0; out_r->conf_bps = 0; out_r->status = 1008; /* no infer backend: abstain */"), "}",
        "static int64_t __attribute__((unused)) ax_standalone_cap_bridge(int32_t cap_id, int32_t op_id, int64_t arg0, int64_t arg1) {",
        "    (void)cap_id; (void)op_id; (void)arg1; return arg0; /* explicit operator bridge: --standalone-cap-bridge identity */", "}", "",
        "int main(int argc, char** argv) {",
        "    int64_t int_args[16] = {0}; const char* str_arg = \"\"; int int_idx = 0; int repeat_n = 1;",
        "    for (int i = 1; i < argc; ++i) {",
        "        if (strncmp(argv[i], \"--repeat=\", 9) == 0) { repeat_n = (int)strtol(argv[i] + 9, NULL, 10); if (repeat_n < 1) repeat_n = 1; continue; }",
        "        char* endp = NULL; long long v = strtoll(argv[i], &endp, 10);",
        "        if (endp != argv[i] && *endp == '\\0' && int_idx < 16) { int_args[int_idx++] = (int64_t)v; } else { str_arg = argv[i]; }",
        "    }",
        "    ax_telemetry_t tel = {0}; ax_res_t res = ax_ok(0); uint64_t total_ns = 0;",
        "    for (int r = 0; r < repeat_n; ++r) {",
        f"        res = {fn_c}(int_args, str_arg, ax_default_standalone_infer, {'ax_standalone_cap_bridge' if cap_bridge == 'identity' else 'NULL'}, &tel); total_ns += tel.elapsed_ns;",
        "    }",
        '    const char* tag_s = (res.tag == 0) ? "OK" : ((res.tag == 2) ? "REJECTED" : "ERR");',
        '    printf("!AXIOM-TELEMETRY v0.1\\n");',
        f'    printf("TARGET:      @node {fn_node.name} ({node_hash}) [STANDALONE_ELF]\\n");',
        '    printf("OUTCOME:     %s(val=%" PRId64 ", err=%d)\\n", tag_s, res.val, (int)res.err_code);',
        '    printf("LATENCY:     %" PRIu64 " ns (iters=%d, avg=%" PRIu64 " ns)\\n", total_ns, repeat_n, total_ns / (uint64_t)repeat_n);',
        '    printf("ARENA_MEM:   %" PRIu64 " / %" PRIu64 " B (allocs=%" PRIu64 ", traps=%" PRIu64 ")\\n", tel.arena_peak_bytes, tel.arena_budget_bytes, tel.arena_alloc_calls, tel.budget_traps);',
        '    printf("FBIP_REUSE:  inplace=%" PRIu64 ", cow=%" PRIu64 "\\n", tel.fbip_inplace_hits, tel.fbip_copy_fallbacks);',
        "    return (res.tag == 0) ? 0 : 1;", "}",
    ])
    with tempfile.NamedTemporaryFile("w", suffix=".c", delete=False, encoding="utf-8") as tf:
        tf.write(c_mod + "\n" + driver + "\n"); c_tmp = tf.name
    try:
        cmd = ["gcc", "-std=c11", "-O2" if extra_cflags else "-O3", "-Wall", "-Wextra", "-Werror", f"-I{os.path.dirname(resolved_rt)}", "-I."]
        cmd.extend(extra_cflags if extra_cflags else ["-march=native"])
        cmd.extend([c_tmp, "-o", out_bin, "-lm", "-pthread"])
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    finally:
        if os.path.exists(c_tmp): os.remove(c_tmp)


def _add_policy_args(parser):
    parser.add_argument("--policy", default=None)
    parser.add_argument("--allow-unsigned-policy", action="store_true")
    parser.add_argument("--trusted-keys", default=None)
    return parser


def _cli_policy(args):
    if getattr(args, "policy", None):
        return load_policy_file(args.policy,
                                allow_unsigned_policy=getattr(args, "allow_unsigned_policy", False),
                                trusted_keys_path=getattr(args, "trusted_keys", None))
    return None


def _workspace_cli(rest) -> int:
    """Phase 40: `axiom pkg workspace --root DIR <op>` — arg translation only."""
    from . import workspace as _ws
    ap = argparse.ArgumentParser(prog="axiom pkg workspace")
    ap.add_argument("--root", required=True)
    sub = ap.add_subparsers(dest="op", required=True)
    p_pub = sub.add_parser("publish"); p_pub.add_argument("--package", required=True); p_pub.add_argument("--registry", required=True); p_pub.add_argument("--policy", required=True); p_pub.add_argument("--json", action="store_true")
    p_lok = sub.add_parser("lock"); p_lok.add_argument("--manifest", required=True); p_lok.add_argument("--registry", required=True); p_lok.add_argument("--policy", required=True); p_lok.add_argument("--output", required=True); p_lok.add_argument("--json", action="store_true")
    p_bld = sub.add_parser("build"); p_bld.add_argument("--lock", required=True); p_bld.add_argument("--offline", action="store_true"); p_bld.add_argument("--policy", required=True); p_bld.add_argument("--json", action="store_true")
    p_grp = sub.add_parser("graph"); p_grp.add_argument("--snapshot", required=True); p_grp.add_argument("--json", action="store_true")
    p_ctx = sub.add_parser("context"); p_ctx.add_argument("--snapshot", required=True); p_ctx.add_argument("--target", required=True); p_ctx.add_argument("--budget-tokens", type=int, default=4000); p_ctx.add_argument("--json", action="store_true")
    p_prv = sub.add_parser("preview"); p_prv.add_argument("--proposal", required=True); p_prv.add_argument("--authorization", required=True); p_prv.add_argument("--policy", required=True); p_prv.add_argument("--output", required=True); p_prv.add_argument("--json", action="store_true")
    p_app = sub.add_parser("apply"); p_app.add_argument("--plan", required=True); p_app.add_argument("--authorization", required=True); p_app.add_argument("--policy", required=True); p_app.add_argument("--expected-current", required=True); p_app.add_argument("--json", action="store_true")
    p_rbk = sub.add_parser("rollback"); p_rbk.add_argument("--snapshot", required=True); p_rbk.add_argument("--policy", required=True); p_rbk.add_argument("--expected-current", required=True); p_rbk.add_argument("--json", action="store_true")
    args = ap.parse_args(rest)
    if args.op == "publish":
        result, rc = _ws.op_publish(args.root, args.package, args.registry, args.policy)
    elif args.op == "lock":
        result, rc = _ws.op_lock(args.root, args.manifest, args.registry, args.policy, args.output)
    elif args.op == "build":
        result, rc = _ws.op_build(args.root, args.lock, args.offline, args.policy)
    elif args.op == "graph":
        result, rc = _ws.op_graph(args.root, args.snapshot)
    elif args.op == "context":
        result, rc = _ws.op_context(args.root, args.snapshot, args.target, args.budget_tokens)
    elif args.op == "preview":
        result, rc = _ws.op_preview(args.root, args.proposal, args.authorization, args.policy, args.output)
    elif args.op == "apply":
        result, rc = _ws.op_apply(args.root, args.plan, args.authorization, args.policy, args.expected_current)
    else:
        result, rc = _ws.op_rollback(args.root, args.snapshot, args.policy, args.expected_current)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{result['status']}  {result['subject']}")
    return rc


def _host_cli(rest) -> int:
    """Phase 41: `axiom host serve|migrate --workspace DIR --workspace-policy F --host-policy F`."""
    from . import host_abi as _host
    ap = argparse.ArgumentParser(prog="axiom host")
    sub = ap.add_subparsers(dest="op", required=True)
    p_srv = sub.add_parser("serve")
    p_srv.add_argument("--workspace", required=True)
    p_srv.add_argument("--workspace-policy", required=True)
    p_srv.add_argument("--host-policy", required=True)
    p_mig = sub.add_parser("migrate")
    p_mig.add_argument("--workspace", required=True)
    p_mig.add_argument("--workspace-policy", required=True)
    p_mig.add_argument("--host-policy", required=True)
    args = ap.parse_args(rest)
    if args.op == "serve":
        return _host.serve_main(args.workspace, args.workspace_policy, args.host_policy)
    return _host.migrate_main(args.workspace, args.workspace_policy, args.host_policy)


def _service_cli(rest) -> int:
    """Phase 43: `axiom service serve|verify-receipt` (private Unix-socket pilot)."""
    from . import verify_service as _svc
    ap = argparse.ArgumentParser(prog="axiom service")
    sub = ap.add_subparsers(dest="op", required=True)
    p_srv = sub.add_parser("serve")
    p_srv.add_argument("--config", required=True)
    p_srv.add_argument("--socket", required=True)
    p_srv.add_argument("--state-dir", required=True)
    p_ver = sub.add_parser("verify-receipt")
    p_ver.add_argument("--receipt", required=True)
    p_ver.add_argument("--public-key", required=True)
    args = ap.parse_args(rest)
    if args.op == "serve":
        return _svc.serve_main(args.config, args.socket, args.state_dir)
    return _svc.verify_receipt_main(args.receipt, args.public_key)


def _dogfood_cli(rest) -> int:
    """Phase 44: `axiom dogfood batch|proxy ...` pilots (private, synthetic)."""
    if not rest:
        print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
        return 2
    pilot, sub = rest[0], rest[1:]
    if pilot == "batch":
        from . import dogfood_batch as _batch
        return _batch.main(["batch", *sub])
    if pilot == "proxy":
        from . import dogfood_proxy as _proxy
        return _proxy.main(sub)
    print(json.dumps({"status": "REFUSED", "error": "USAGE"}))
    return 2


def main(argv=None) -> int:
    _argv = list(sys.argv[1:] if argv is None else argv)
    if _argv[:2] == ["pkg", "workspace"]:
        return _workspace_cli(_argv[2:])
    if _argv[:1] == ["host"]:
        return _host_cli(_argv[1:])
    if _argv[:1] == ["service"]:
        return _service_cli(_argv[1:])
    if _argv[:1] == ["dogfood"]:
        return _dogfood_cli(_argv[1:])
    ap = argparse.ArgumentParser(prog="axiom", description=f"AXIOM-0 AI-Native Language Toolchain (v{__version__})")
    ap.add_argument("-V", "--version", action="version", version=f"axiom {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("primer")
    p_gr = sub.add_parser("grammar"); p_gr.add_argument("--scoped", default=None); p_gr.add_argument("--target", default=None); _add_policy_args(p_gr)
    p_ig = sub.add_parser("infer-gbnf"); p_ig.add_argument("file"); p_ig.add_argument("--infer", default=None)
    p_sy = sub.add_parser("synth"); p_sy.add_argument("file"); p_sy.add_argument("--node", default=None); p_sy.add_argument("--emit-l1", action="store_true")
    _add_policy_args(p_sy)
    p_sc = sub.add_parser("step-check"); p_sc.add_argument("file"); p_sc.add_argument("--node", default=None); p_sc.add_argument("--line", default=None); p_sc.add_argument("--json", action="store_true")
    _add_policy_args(p_sc)
    p_gw = sub.add_parser("graph"); p_gw.add_argument("action", choices=["impact", "upsert"]); p_gw.add_argument("file"); p_gw.add_argument("arg"); p_gw.add_argument("-o", "--output", default=None); p_gw.add_argument("--l0", default=None); p_gw.add_argument("--json", action="store_true")
    _add_policy_args(p_gw)
    p_chk = sub.add_parser("check"); p_chk.add_argument("file"); p_chk.add_argument("--json", action="store_true"); p_chk.add_argument("--registry", default=None); p_chk.add_argument("--policy", default=None); p_chk.add_argument("--require-policy", action="store_true", default=True); p_chk.add_argument("--allow-unsigned-policy", action="store_true"); p_chk.add_argument("--trusted-keys", default=None)
    p_eq = sub.add_parser("equiv"); p_eq.add_argument("file"); p_eq.add_argument("node_a"); p_eq.add_argument("node_b")
    _add_policy_args(p_eq)
    p_smt = sub.add_parser("smt2"); p_smt.add_argument("file")
    _add_policy_args(p_smt)
    p_emc = sub.add_parser("emit-c"); p_emc.add_argument("file")
    _add_policy_args(p_emc)
    p_wat = sub.add_parser("emit-wat"); p_wat.add_argument("file")
    _add_policy_args(p_wat)
    p_wit = sub.add_parser("emit-wit"); p_wit.add_argument("file")
    _add_policy_args(p_wit)
    p_wgsl = sub.add_parser("emit-wgsl"); p_wgsl.add_argument("file"); p_wgsl.add_argument("--experimental-target", action="store_true")
    _add_policy_args(p_wgsl)
    p_cuda = sub.add_parser("emit-cuda"); p_cuda.add_argument("file"); p_cuda.add_argument("--experimental-target", action="store_true")
    _add_policy_args(p_cuda)
    p_bc = sub.add_parser("build-compiler"); p_bc.add_argument("-o", "--output", default="axiom-native"); p_bc.add_argument("--strip", action="store_true")
    p_bld = sub.add_parser("build"); p_bld.add_argument("file"); p_bld.add_argument("-o", "--output", default=None); p_bld.add_argument("--target", choices=["c11", "wasm", "x86_64", "aarch64", "wgsl", "cuda"], default="c11"); p_bld.add_argument("--experimental-target", action="store_true"); p_bld.add_argument("--registry", default=None); p_bld.add_argument("--policy", default=None); p_bld.add_argument("--allow-unsigned-policy", action="store_true"); p_bld.add_argument("--trusted-keys", default=None); p_bld.add_argument("--standalone-cap-bridge", choices=["identity"], default=None); p_bld.add_argument("--standalone-infer-mock", action="store_true")
    p_run = sub.add_parser("run"); p_run.add_argument("file"); p_run.add_argument("--node", default=None); p_run.add_argument("--ints", default=""); p_run.add_argument("--str", default=""); p_run.add_argument("--target", choices=["c11", "wasm"], default="c11"); p_run.add_argument("--registry", default=None); p_run.add_argument("--policy", default=None); p_run.add_argument("--allow-unsigned-policy", action="store_true"); p_run.add_argument("--trusted-keys", default=None); p_run.add_argument("--cap-handler", choices=["identity"], default=None); p_run.add_argument("--allow-mock-infer", action="store_true")
    p_lens = sub.add_parser("lens"); p_lens.add_argument("file"); p_lens.add_argument("--contracts-only", action="store_true"); p_lens.add_argument("--reanchor", default=None)
    _add_policy_args(p_lens)
    p_tr = sub.add_parser("transcode"); p_tr.add_argument("file"); p_tr.add_argument("--to", choices=["l0", "l0v3", "l1"], required=True)
    p_mg = sub.add_parser("migrate"); p_mg.add_argument("file"); p_mg.add_argument("--to", choices=["v1.0"], required=True); p_mg.add_argument("-o", "--output", default=None)
    p_ctx = sub.add_parser("context"); p_ctx.add_argument("file"); p_ctx.add_argument("--target", default=None); p_ctx.add_argument("--budget-tokens", type=int, default=4000); p_ctx.add_argument("--tokenizer", default="cl100k_base"); p_ctx.add_argument("--journal", default=None); _add_policy_args(p_ctx)
    p_ed = sub.add_parser("edit"); p_ed.add_argument("file"); p_ed.add_argument("--op", required=True, choices=["replace_instr", "add_guard", "replace_body", "swap_callee", "tighten_post", "weaken_pre"]); p_ed.add_argument("--node", required=True); p_ed.add_argument("--reg", default=None); p_ed.add_argument("--new-op", default=None); p_ed.add_argument("--new-args", default=None); p_ed.add_argument("--before", default=None); p_ed.add_argument("--cond", default=None); p_ed.add_argument("--else-ret", default="Rejected(0)"); p_ed.add_argument("--body-file", default=None); p_ed.add_argument("--ret", default=None); p_ed.add_argument("--callee", default=None); p_ed.add_argument("--post", default=None); p_ed.add_argument("--pre", action="append", default=None); p_ed.add_argument("--role", default="architect"); p_ed.add_argument("--role-token", default=None); p_ed.add_argument("--trust-roots", default=None); p_ed.add_argument("--revocations", default=None); p_ed.add_argument("-o", "--output", default=None); _add_policy_args(p_ed)
    p_sim = sub.add_parser("simulate"); p_sim.add_argument("file"); p_sim.add_argument("--node", default=None); p_sim.add_argument("--ints", default=""); p_sim.add_argument("--str", default=""); p_sim.add_argument("--signing-key", default=None); p_sim.add_argument("--signer-did", default=""); p_sim.add_argument("--json", action="store_true"); _add_policy_args(p_sim)
    from .negotiation_mp import build_parser as _negotiate_parser
    _negotiate_parser(sub.add_parser("negotiate"))
    p_q = sub.add_parser("query"); p_q.add_argument("root", nargs="?", default="."); p_q.add_argument("--in", dest="in_types", default=None); p_q.add_argument("--out", dest="out_type", default=None); p_q.add_argument("--caps", default=None); p_q.add_argument("--tier", default=None); p_q.add_argument("--spec", default=None); p_q.add_argument("--hash", dest="hash_prefix", default=None); p_q.add_argument("--json", action="store_true")
    p_pkg = sub.add_parser("pkg")
    _add_policy_args(p_pkg)
    p_pkg.add_argument("action", choices=["publish", "resolve", "list", "verify"])
    p_pkg.add_argument("target", nargs="?", default=None)
    p_pkg.add_argument("--registry", default=None)
    p_pkg.add_argument("--json", action="store_true")
    p_rec = sub.add_parser("record")
    _add_policy_args(p_rec)
    p_rec.add_argument("file")
    p_rec.add_argument("-o", "--output", required=True)
    p_rec.add_argument("--node", default=None)
    p_rec.add_argument("--ints", default="")
    p_rec.add_argument("--str", default="")
    p_rec.add_argument("--registry", default=None)
    p_rep = sub.add_parser("replay")
    _add_policy_args(p_rep)
    p_rep.add_argument("tape")
    p_rep.add_argument("--targets", default="c11,wasm")
    _add_policy_args(sub.add_parser("mcp"))
    _add_policy_args(sub.add_parser("lsp"))
    p_or = sub.add_parser("oracle")
    _or_sub = p_or.add_subparsers(dest="oracle_op", required=True)
    _or_sub.add_parser("describe").add_argument("--json", action="store_true")
    _p_oc = _or_sub.add_parser("check"); _p_oc.add_argument("file"); _p_oc.add_argument("--json", action="store_true")
    _p_op = _or_sub.add_parser("preview"); _p_op.add_argument("file"); _p_op.add_argument("--proposal", required=True); _p_op.add_argument("--task", required=True); _p_op.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "primer": sys.stdout.write(get_primer_text()); return 0
    if args.cmd == "grammar":
        if args.scoped:
            with open(args.scoped, "r", encoding="utf-8") as _f: prog = parse_l1(_f.read())
            try:
                sys.stdout.write(generate_scoped_gbnf(prog, target_name=args.target,
                                                      policy=_cli_policy(args)))
            except ValueError as exc:
                print(json.dumps({"status": VerdictStatus.REJECTED, "stage": "POLICY_REQUIRED",
                                  "error": str(exc)}, indent=2))
                return 1
        else:
            sys.stdout.write(get_gbnf_grammar_text())
        return 0
    if args.cmd == "build-compiler":
        src_c = get_native_compiler_source_path()
        subprocess.run(["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", src_c, "-o", args.output], check=True, capture_output=True, text=True)
        if args.strip:
            subprocess.run(["strip", args.output], check=True, capture_output=True, text=True)
        print(f"AUTONOMOUS COMPILER BUILT ✓  binary={args.output} ({os.path.getsize(args.output)} bytes, zero-python/zero-gcc runtime)")
        return 0
    if args.cmd == "mcp":
        AxiomMCPServer(policy=_cli_policy(args)).serve_stdio(); return 0
    if args.cmd == "negotiate":
        from .negotiation_mp import main as _negotiate_main
        return _negotiate_main(args)
    if args.cmd == "lsp":
        AxiomLSPServer(policy=_cli_policy(args)).serve_stdio(); return 0
    if args.cmd == "oracle":
        from .local_oracle import cli_rc as _oracle_rc, describe as _oracle_describe
        from .local_oracle import run_check as _oracle_check, run_preview as _oracle_preview
        from .oracle_contracts import SCHEMA as _ORACLE_SCHEMA
        if args.oracle_op == "describe":
            print(json.dumps(_oracle_describe(), indent=2, ensure_ascii=False)); return 0
        with open(args.file, "r", encoding="utf-8") as _of: _osrc = _of.read()
        if args.oracle_op == "check":
            _res = _oracle_check({"schema": _ORACLE_SCHEMA, "operation": "check", "source": _osrc})
            print(json.dumps(_res, indent=2, ensure_ascii=False)); return _oracle_rc(_res)
        try:
            with open(args.proposal, "r", encoding="utf-8") as _pf: _prop = json.load(_pf)
            with open(args.task, "r", encoding="utf-8") as _tf: _task = json.load(_tf)
        except Exception as _exc:
            _bad = {"schema": _ORACLE_SCHEMA, "operation": "preview", "status": "INVALID_REQUEST",
                    "verification_status": None, "assurance_kind": None, "subject_sha256": None,
                    "target": None, "receipt": None, "preview": None,
                    "diagnostic": {"code": "INVALID_REQUEST:unreadable_json", "stage": "SCHEMA",
                                   "source_sha256": None, "target": None, "obligation_id": None,
                                   "span": None, "observed_reason": str(_exc), "witness": None,
                                   "actual": None, "delta": None, "hint": None}}
            print(json.dumps(_bad, indent=2, ensure_ascii=False)); return 2
        _res = _oracle_preview({"schema": _ORACLE_SCHEMA, "operation": "preview", "source": _osrc,
                                "task": _task, "proposal": _prop})
        print(json.dumps(_res, indent=2, ensure_ascii=False)); return _oracle_rc(_res)
    if args.cmd == "query":
        entries = index_workspace(args.root)
        matched = query_capsules(entries, args.in_types, args.out_type, args.caps, args.tier, args.spec, args.hash_prefix)
        if args.json: print(json.dumps(entries_to_json_dicts(matched), indent=2))
        else:
            for e in matched: print(e.format_compact_card())
        return 0
    if args.cmd == "pkg":
        reg = AxiomMerkleRegistry(args.registry, policy=_cli_policy(args))
        try:
            if args.action == "publish":
                with open(args.target, "r", encoding="utf-8") as _pf: src_p = _pf.read()
                pmeta, cmetas = reg.publish(src_p)
                out_d = {"status": VerdictStatus.PUBLISHED, "package_id": pmeta.package_id, "capsules": [c.merkle_hash for c in cmetas]}
                print(json.dumps(out_d, indent=2) if args.json else f"PUBLISHED ✓  {pmeta.package_id} | capsules={out_d['capsules']}")
                return 0
            elif args.action == "resolve":
                if args.target.startswith("#h3_"):
                    print(emit_l1(reg.fetch_capsule(args.target)))
                elif args.target.startswith("#pkg3_"):
                    print(emit_l1(reg.fetch_package(args.target)))
                else:
                    with open(args.target, "r", encoding="utf-8") as _pf: src_p = _pf.read()
                    print(emit_l1(reg.link_program(src_p)))
                return 0
            elif args.action == "list":
                data = {"packages": reg.list_packages(), "capsules": reg.list_capsules()}
                print(json.dumps(data, indent=2) if args.json else f"REGISTRY: {len(data['packages'])} package(s), {len(data['capsules'])} capsule(s)")
                return 0
            elif args.action == "verify":
                pc, cc = reg.verify_all()
                print(json.dumps({"status": "VERIFIED", "packages": pc, "capsules": cc}, indent=2) if args.json else f"REGISTRY VERIFIED ✓  {pc} package(s), {cc} capsule(s)")
                return 0
        except RegistryError as exc:
            print(str(exc), file=sys.stderr); return 1
    if args.cmd == "replay":
        try:
            tape = ExecutionTape.load(args.tape)
            tlist = [t.strip() for t in args.targets.split(",") if t.strip()]
            rrep = replay_execution(tape, targets=tlist, policy=_cli_policy(args))
            print(rrep.receipt_text)
            return 0
        except ReplayError as exc:
            print(f"REPLAY FAILED: {exc}", file=sys.stderr); return 1

    with open(args.file, "r", encoding="utf-8") as _sf: src = _sf.read()
    if args.cmd == "check": return check_source(src, as_json=args.json, registry_dir=args.registry, policy_path=args.policy, require_policy=True, allow_unsigned_policy=args.allow_unsigned_policy, trusted_keys_path=args.trusted_keys)
    elif args.cmd == "record":
        prog = _load_program(src, registry_dir=args.registry)
        int_list = [(float(x.strip()) if "." in x.strip() else int(x.strip(), 0)) for x in args.ints.split(",") if x.strip()]
        tape = record_execution(prog, node_name=args.node, int_args=int_list, str_arg=args.str, policy=_cli_policy(args))
        tape.save(args.output)
        print(f"TAPE RECORDED ✓  file={args.output} | root={tape.tape_merkle_root[:16]}... | events={len(tape.events)}")
        return 0
    elif args.cmd == "equiv":
        _st = analyze_program_static(parse_l1(src), policy=_cli_policy(args))
        if _st: print("\n".join(_st)); return 1
        er = verify_equivalence(parse_l1(src), args.node_a, args.node_b)
        if er.status in (VerdictStatus.EQUIV_PROVED, VerdictStatus.EQUIV_FUZZ_BOUNDED): print(f"{er.status} ✓  {er.node_a} === {er.node_b} [{er.engine}] samples={er.samples_checked}"); return 0
        print(er.delta_report or f"NOT_EQUIVALENT: {er.witness}"); return 1
    elif args.cmd == "smt2":
        _st = analyze_program_static(parse_l1(src), policy=_cli_policy(args))
        if _st: print("\n".join(_st)); return 1
        for res in verify_program_smt(parse_l1(src)):
            if res.smtlib2_script: print(res.smtlib2_script)
        return 0
    elif args.cmd == "synth":
        sr = synthesize_program_cegis(src, node_name=args.node, policy=_cli_policy(args))
        print(sr.synthesized_l1 if (args.emit_l1 and sr.synthesized_l1) else sr.receipt_text)
        return 0 if sr.status == VerdictStatus.SYNTHESIZED_PROVED else 1
    elif args.cmd == "step-check":
        sc = check_partial_step(src, candidate_line=args.line, node_name=args.node, policy=_cli_policy(args))
        if args.json:
            print(json.dumps({"status": sc.status, "node": sc.node_name, "step": sc.step_index, "feasible": sc.path_feasible, "remaining_budget": sc.remaining_budget, "prune_reason": sc.prune_reason, "elapsed_ms": sc.elapsed_ms}, indent=2))
        else:
            print(sc.receipt_text)
        return 0 if sc.status == "STEP_OK" else 1
    elif args.cmd == "graph":
        ws = AxiomGraphWorkspace("cli_ws", policy=_cli_policy(args)); _load = ws.load_program(src)
        if _load.get("status") == VerdictStatus.OPEN_WITH_ERRORS:
            print(_load.get("error") or VerdictStatus.OPEN_WITH_ERRORS); return 1
        if args.action == "impact":
            imp = ws.compute_impact(args.arg)
            if args.json:
                print(json.dumps({"target": imp.target, "change_kind": imp.change_kind, "direct_dependents": imp.direct_dependents, "transitive_dependents": imp.transitive_dependents, "nodes_to_reverify": imp.nodes_to_reverify, "nodes_unaffected": imp.nodes_unaffected}, indent=2))
            else:
                print(f"IMPACT {imp.target}: direct={imp.direct_dependents} | transitive={imp.transitive_dependents} | reverify={imp.nodes_to_reverify}")
            return 0
        else:
            with open(args.arg, "r", encoding="utf-8") as _pf: patch_txt = _pf.read()
            ur = ws.upsert(patch_txt, transactional=True)
            if not ur.status.startswith("APPLIED_"):
                print(json.dumps({"status": ur.status, "delta": ur.delta_report}, indent=2) if args.json else (ur.delta_report or ur.status))
                return 1
            cr = ws.commit(out_ax_path=args.output, out_l0_path=args.l0)
            out_j = {"status": ur.status, "target": ur.target, "change_kind": ur.change_kind, "reverified": ur.reverified_nodes, "skipped_cached": ur.skipped_cached_nodes, "graph_root": cr.graph_merkle_root, "elapsed_ms": ur.elapsed_ms}
            print(json.dumps(out_j, indent=2) if args.json else f"GRAPH UPSERT COMMITTED ✓  {ur.target} ({ur.change_kind}) | reverified={len(ur.reverified_nodes)}/{ur.total_nodes} | {ur.elapsed_ms:.3f} ms | root={cr.graph_merkle_root}")
            return 0
    elif args.cmd == "infer-gbnf":
        _p = parse_l1(src); _tm = {t.name: t for t in _p.types}
        _d = next(d for d in _p.infers if (args.infer is None or d.name == args.infer))
        sys.stdout.write(generate_return_gbnf(_d, _tm)); return 0
    elif args.cmd in ("emit-c", "emit-wat", "emit-wit", "emit-wgsl", "emit-cuda"):
        if args.cmd in ("emit-wgsl", "emit-cuda") and not args.experimental_target:
            tgt_e = "wgsl" if args.cmd == "emit-wgsl" else "cuda"
            print(f"EXPERIMENTAL TARGET GATE: `{tgt_e}` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
        with open(os.devnull, "w", encoding="utf-8") as _dn:
            _old_out = sys.stdout; sys.stdout = _dn
            try: _rc_e = check_source(src, as_json=False, policy_path=getattr(args, 'policy', None), allow_unsigned_policy=getattr(args, 'allow_unsigned_policy', False), trusted_keys_path=getattr(args, 'trusted_keys', None))
            finally: sys.stdout = _old_out
        if _rc_e != 0: check_source(src, as_json=False, policy_path=getattr(args, 'policy', None), allow_unsigned_policy=getattr(args, 'allow_unsigned_policy', False), trusted_keys_path=getattr(args, 'trusted_keys', None)); return 1
        prog_e = parse_l1(src)
        if args.cmd == "emit-c": print(generate_c11_module(prog_e, runtime_header=get_runtime_header_path()))
        elif args.cmd == "emit-wat": print(generate_wasm_module(prog_e).wat_text)
        elif args.cmd == "emit-wit": print(emit_wit(prog_e))
        elif args.cmd == "emit-wgsl": print(emit_wgsl_kernel(prog_e).source_code)
        elif args.cmd == "emit-cuda": print(emit_cuda_kernel(prog_e).source_code)
    elif args.cmd == "build":
        prog = _load_program(src, registry_dir=args.registry)
        if args.target == "wasm":
            if check_source(emit_l1(prog), as_json=False, policy_path=getattr(args, 'policy', None), allow_unsigned_policy=getattr(args, 'allow_unsigned_policy', False), trusted_keys_path=getattr(args, 'trusted_keys', None)) != 0: return 1
            wart = generate_wasm_module(prog)
            out_p = args.output or (os.path.splitext(args.file)[0] + ".wasm")
            with open(out_p, "wb") as _wf: _wf.write(wart.wasm_bytes)
            print(f"WASM 1.0 MODULE BUILT ✓  binary={out_p} ({len(wart.wasm_bytes)} bytes, sha256={wart.sha256[:16]}..., exports={wart.exports})")
        elif args.target == "x86_64":
            if check_source(emit_l1(prog), as_json=False, policy_path=getattr(args, 'policy', None), allow_unsigned_policy=getattr(args, 'allow_unsigned_policy', False), trusted_keys_path=getattr(args, 'trusted_keys', None)) != 0: return 1
            xart = generate_x86_64_elf(prog)
            out_p = args.output or (os.path.splitext(args.file)[0] + ".x86_64")
            with open(out_p, "wb") as _xf: _xf.write(xart.elf_bytes)
            os.chmod(out_p, 0o755)
            print(f"X86-64 ELF64 BUILT DIRECTLY ✓  binary={out_p} ({len(xart.elf_bytes)} bytes, code={xart.code_size_bytes} B, zero-gcc/zero-ld)")
        elif args.target == "aarch64":
            if not args.experimental_target:
                print("EXPERIMENTAL TARGET GATE: `aarch64` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
            if check_source(emit_l1(prog), as_json=False, policy_path=getattr(args, 'policy', None), allow_unsigned_policy=getattr(args, 'allow_unsigned_policy', False), trusted_keys_path=getattr(args, 'trusted_keys', None)) != 0: return 1
            aart = generate_aarch64_elf(prog)
            out_p = args.output or (os.path.splitext(args.file)[0] + ".aarch64")
            with open(out_p, "wb") as _af: _af.write(aart.elf_bytes)
            os.chmod(out_p, 0o755)
            print(f"AARCH64 ELF64 BUILT DIRECTLY ✓  binary={out_p} ({len(aart.elf_bytes)} bytes, insns={aart.instruction_count}, zero-gcc/zero-ld)")
        elif args.target in ("wgsl", "cuda"):
            if not args.experimental_target:
                print(f"EXPERIMENTAL TARGET GATE: `{args.target}` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
            if check_source(emit_l1(prog), as_json=False, policy_path=getattr(args, 'policy', None), allow_unsigned_policy=getattr(args, 'allow_unsigned_policy', False), trusted_keys_path=getattr(args, 'trusted_keys', None)) != 0: return 1
            gart = emit_wgsl_kernel(prog) if args.target == "wgsl" else emit_cuda_kernel(prog)
            ext_s = ".wgsl" if args.target == "wgsl" else ".cu"
            out_p = args.output or (os.path.splitext(args.file)[0] + ext_s)
            with open(out_p, "w", encoding="utf-8") as _gf: _gf.write(gart.source_code)
            print(f"GPU KERNEL BUILT ✓  target={args.target} | kernel={gart.kernel_name} | out={out_p} ({len(gart.source_code)} bytes)")
        elif args.output:
            _pol = load_policy_file(args.policy, allow_unsigned_policy=args.allow_unsigned_policy, trusted_keys_path=args.trusted_keys) if args.policy else None
            build_standalone_elf(prog, args.output, policy=_pol, cap_bridge=args.standalone_cap_bridge, infer_mock=args.standalone_infer_mock)
            print(f"STANDALONE ELF BUILT ✓  binary={args.output} ({os.path.getsize(args.output)} bytes, Zero-GC C11 -O3)")
        else:
            _pol = load_policy_file(args.policy, allow_unsigned_policy=args.allow_unsigned_policy, trusted_keys_path=args.trusted_keys) if args.policy else None
            art = AxiomMerkleCache().build_verified(prog, policy=_pol)
            print(f"BUILD OK ✓  key={art.cache_key} | cache_hit={art.cache_hit} | time={art.build_ms:.3f} ms | binary={art.so_path}")
    elif args.cmd == "run":
        prog = _load_program(src, registry_dir=args.registry)
        int_list = [(float(x.strip()) if "." in x.strip() else int(x.strip(), 0)) for x in args.ints.split(",") if x.strip()]
        if args.target == "wasm":
            _pol = load_policy_file(args.policy, allow_unsigned_policy=args.allow_unsigned_policy, trusted_keys_path=args.trusted_keys) if args.policy else None
            if _pol is None and program_requires_policy(prog):
                print("REJECTED: Architect policy required for @cap/GATE program"); return 1
            st_errs = analyze_program_static(prog, policy=_pol)
            if st_errs: print("\n".join(st_errs)); return 1
            for sr in verify_program_smt(prog):
                if not is_accepted_verdict(sr.status): print(sr.delta_report); return 1
            wart = generate_wasm_module(prog)
            tn = prog.nodes[0].name if args.node is None else args.node
            wres = AxiomWasmVM(wart.wasm_bytes).invoke(tn, int_list, out_type=next((n.out_type for n in prog.nodes if n.name == tn), ""))
            print(wres.telemetry_text)
            return 0 if wres.tag == 0 else 1
        _pol = load_policy_file(args.policy, allow_unsigned_policy=args.allow_unsigned_policy, trusted_keys_path=args.trusted_keys) if args.policy else None
        try:
            _, _, _, receipt = AxiomMerkleCache().invoke_node(prog, node_name=args.node, int_args=int_list, str_arg=args.str, policy=_pol, cap_handler=(lambda c, o, a0, a1: a0) if args.cap_handler == 'identity' else None, allow_mock_infer=args.allow_mock_infer)
        except ValueError as _exc:
            # Unproved module: typed receipt on stderr, rc=1 (never a traceback).
            print(f"REJECTED: {_exc}", file=sys.stderr); return 1
        print(receipt)
    elif args.cmd == "lens":
        prog = parse_l1(src)
        if args.reanchor:
            with open(args.reanchor, "r", encoding="utf-8") as _rf: edited = _rf.read()
            rep = reanchor_lens_edits(prog, edited, policy=_cli_policy(args))
            for c_st in rep.capsules:
                print(f"LENS REANCHOR: {c_st.capsule_name} | {c_st.old_hash} -> {c_st.new_hash} | {c_st.status}")
                if c_st.delta_report: print(c_st.delta_report)
                if c_st.resynthesis_hole_l1: print("GENERATED SWARM RESYNTHESIS HOLE:\n" + c_st.resynthesis_hole_l1); return 1
            return 0
        print(render_lens(prog, contracts_only=args.contracts_only, policy=_cli_policy(args)))
    elif args.cmd == "migrate":
        from .migrate import migrate_source
        _mig = migrate_source(src)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as _mf: _mf.write(_mig)
        else:
            print(_mig, end="")
    elif args.cmd == "context":
        from .context_pack import build_context_pack, ContextBudgetTooSmallError
        from .policy import policy_hash as _ph
        _journal_entries = None
        if args.journal:
            import json as _json
            with open(args.journal, encoding="utf-8") as _jf: _journal_entries = _json.load(_jf)
        try:
            _pack = build_context_pack(parse_l1(src), args.target, args.budget_tokens,
                                       tokenizer=args.tokenizer, policy=_cli_policy(args),
                                       journal_entries=_journal_entries)
        except ContextBudgetTooSmallError as _exc:
            print(f"ERR_CONTEXT_BUDGET_TOO_SMALL: {_exc}"); return 1
        print(_pack)
    elif args.cmd == "edit":
        from .edit_algebra import EditError, add_guard, replace_body, replace_instr, swap_callee, tighten_post, weaken_pre
        _pol = _cli_policy(args)
        _prog = parse_l1(src)
        try:
            if args.op == "replace_instr":
                _res = replace_instr(_prog, args.node, args.reg, args.new_op, args.new_args, policy=_pol)
            elif args.op == "add_guard":
                _res = add_guard(_prog, args.node, args.before, args.cond, args.else_ret, policy=_pol)
            elif args.op == "replace_body":
                with open(args.body_file, encoding="utf-8") as _bf: _blines = [ln.rstrip("\n") for ln in _bf if ln.strip() and not ln.strip().startswith("RET ")]
                _res = replace_body(_prog, args.node, _blines, args.ret, policy=_pol)
            elif args.op == "swap_callee":
                _res = swap_callee(_prog, args.node, args.reg, args.callee, policy=_pol)
            elif args.op == "tighten_post":
                _res = tighten_post(_prog, args.node, args.post, role=args.role, policy=_pol)
            else:
                from .trust_store import load_trust_store
                _tok = None
                if args.role_token:
                    with open(args.role_token, encoding="utf-8") as _tf: _tok = json.load(_tf)
                _store = load_trust_store(args.trust_roots, args.revocations) if args.trust_roots else None
                _res = weaken_pre(_prog, args.node, list(args.pre or []), role_token=_tok, trust_store=_store, policy=_pol)
        except EditError as _exc:
            print(f"REJECTED: {_exc}"); return 1
        print(_res.diff_text)
        _new_src = emit_l1(_res.program)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as _of: _of.write(_new_src)
        else:
            print(_new_src, end="")
    elif args.cmd == "simulate":
        from .shadow_sim import simulate as _simulate
        _prog = parse_l1(src)
        _key = None
        if args.signing_key:
            from cryptography.hazmat.primitives.serialization import load_pem_private_key
            with open(args.signing_key, "rb") as _kf: _key = load_pem_private_key(_kf.read(), password=None)
        _ints = [int(x) for x in args.ints.split(",") if x.strip()] if args.ints else []
        _sim = _simulate(_prog, node_name=args.node, int_args=_ints, str_arg=args.str,
                         policy=_cli_policy(args), signing_key=_key, signer_did=args.signer_did)
        if args.json:
            print(json.dumps({"status": _sim.status, "val": _sim.val, "effects": _sim.effects,
                              "violations": _sim.violations, "clearance": _sim.clearance,
                              "receipt": _sim.receipt}, indent=2))
        else:
            print(_sim.receipt)
        return 0 if not _sim.violations else 1
    elif args.cmd == "transcode":
        prog = parse_l1(src)
        if args.to == "l1": print(emit_l1(prog))
        elif args.to in ("l0", "l0v3"): blob = encode_l0_v3_binary(prog); print(f"L0v3 Pure Binary Graph (AX0\\x03): {len(blob)} bytes | SHA-256: {blob[8:40].hex()[:16]}...")
    return 0

if __name__ == "__main__":
    sys.exit(main())
