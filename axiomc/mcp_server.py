"""
Persistent Model Context Protocol (MCP) Server for AXIOM-0 v0.7.0 (`axiom mcp`).
Protocol: JSON-RPC 2.0 (`protocolVersion: 2024-11-05`) over dual stdio transport:
  - Supports BOTH newline-delimited JSON-RPC (standard MCP stdio) AND `Content-Length:` framing!
Keeps the compiler, SMT verification cache, and `AxiomMerkleCache` hot in memory
so AI coding agents (Gemini CLI, Claude Code, Codex, Cursor) achieve `< 5 ms` warm
verification and native C11 execution with zero cross-request state leakage.

Exposed Tools (8):
  1. `axiom_check`       — LL(1) + Static Boundary + Fail-Closed SMT + TEST: verification (hot cached!)
  2. `axiom_run`         — Zero-GC C11 native execution returning `!AXIOM-TELEMETRY`
  3. `axiom_lens`        — Bidirectional Human Projection (`contracts_only` or full De-SSA)
  4. `axiom_equiv`       — Differential SMT refactoring proof (`@equiv #a #b`)
  5. `axiom_smt2`        — Executable SMT-LIB2 (`.smt2`) proof obligation export
  6. `axiom_query`       — Semantic Merkle Index low-token capsule discovery
  7. `axiom_transcode`   — Lossless L0 / L1 / L2 transcoding & L2 Merkle decode
  8. `axiom_scoped_gbnf` — Type-Directed Scoped GBNF grammar generation

Exposed Resources (2):
  1. `axiom://primer`    — Canonical 289-token `!AXIOM-PRIMER` zero-shot bootloader
  2. `axiom://grammar`   — Official strict `LL(1)` `.gbnf` constrained decoding grammar
"""
import base64
import hashlib
import io
import json
import os
import re
import sys
import time
from typing import Any, BinaryIO, Dict, List, Optional, Tuple

from .tiers import VerdictStatus
from . import __version__
from .experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
from .codegen_wasm import generate_wasm_module
from .experimental.codegen_aarch64 import generate_aarch64_elf
from .codegen_x86_64 import generate_x86_64_elf
from .gbnf_gen import generate_scoped_gbnf
from .infer_bridge import generate_return_gbnf
from .wasm_vm import AxiomWasmVM
from .ir import compute_node_merkle_hash, emit_l1, encode_l0_v3_binary
from .lens import render_lens
from .lexer_parser import SyntaxErrorAxiom, parse_l1
from .merkle_cache import AxiomMerkleCache
from .query_index import entries_to_json_dicts, index_workspace, query_capsules
from .registry import AxiomMerkleRegistry, RegistryError
from .replay import ExecutionTape, ReplayError, replay_execution
from .resources import get_gbnf_grammar_text, get_primer_text
from .smt_verifier import aggregate_verdict, assurance_kind_for_result, is_accepted_verdict, verify_equivalence, verify_program_smt
from .ucan import UCANReplayGuard, UCANSecurityError, UCANToken, verify_ucan_chain
from .policy import PolicyError, load_policy_file, policy_hash
from .static_analyzer import analyze_program_static
from .graph_workspace import GraphWorkspaceManager
from .step_checker import check_partial_step
from .synth import synthesize_program_cegis


MCP_PROTOCOL_VERSION = "2024-11-05"

MCP_TOOLS_SPEC: List[Dict[str, Any]] = [
    {"name": "axiom_check", "description": "Verify AXIOM-0 source (LL(1), CAPS/BUDGET/Taint, SMT & TEST: vectors). @cap/GATE authority comes only from operator server config (AXIOM_POLICY_PATH), never from tool arguments.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_run", "description": "Compile/fetch from hot O(1) Merkle Cache, execute native Zero-GC C11 binary, and return !AXIOM-TELEMETRY.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "int_args": {"type": "array", "items": {"type": "integer"}}, "str_arg": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_lens", "description": "Render AXIOM Lens human audit projection (Contract-Only or Full De-SSA).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "contracts_only": {"type": "boolean"}}, "required": ["source"]}},
    {"name": "axiom_equiv", "description": "Prove semantic equivalence between two @nodes via SMT.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node_a": {"type": "string"}, "node_b": {"type": "string"}}, "required": ["source", "node_a", "node_b"]}},
    {"name": "axiom_smt2", "description": "Export executable SMT-LIB2 proof obligations.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_query", "description": "Query workspace .ax files via Semantic Merkle Index for compact ~20-token capsule cards.", "inputSchema": {"type": "object", "properties": {"root_dir": {"type": "string"}, "in_types": {"type": "string"}, "out_type": {"type": "string"}, "caps": {"type": "string"}, "tier": {"type": "string"}, "spec": {"type": "string"}, "hash_prefix": {"type": "string"}}, "required": ["root_dir"]}},
    {"name": "axiom_transcode", "description": "Transcode AXIOM-0 between L0v3 (binary, AX0x03) and L1 (canonical ASCII). Legacy l0v2 is rejected.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "to": {"type": "string", "enum": ["l0", "l0v3", "l1"]}}, "required": ["source", "to"]}},
    {"name": "axiom_scoped_gbnf", "description": "Generate Type-Directed Scoped GBNF grammar restricted to in-scope regs and granted CAPS.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "target": {"type": "string"}, "defined_regs": {"type": "array", "items": {"type": "string"}}}, "required": ["source"]}},
    {"name": "axiom_build_wasm", "description": "Verify and compile AXIOM-0 source to W3C WebAssembly 1.0 binary (.wasm), WAT, and WASI Component Model (.wit).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_run_wasm", "description": "Verify, compile to WebAssembly 1.0, execute on sandboxed AxiomWasmVM, and return !AXIOM-TELEMETRY [WASM_VM].", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "int_args": {"type": "array", "items": {"type": "integer"}}}, "required": ["source"]}},
    {"name": "axiom_pkg_publish", "description": "Verify and publish an AXIOM-0 module into a content-addressed Merkle Package Registry.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "registry_dir": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_replay_verify", "description": "Deterministically replay and cryptographically verify an ExecutionTape JSON offline across C11 and WebAssembly 1.0.", "inputSchema": {"type": "object", "properties": {"tape_json": {"type": "string"}, "targets": {"type": "array", "items": {"type": "string"}}}, "required": ["tape_json"]}},
    {"name": "axiom_build_x86_64", "description": "Verify and directly emit a standalone static Linux x86-64 ELF64 binary with zero external GCC/AS/LD.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_emit_gpu", "description": "[EXPERIMENTAL PROTOTYPE — NOT SILICON-VERIFIED] Emit an experimental WGSL or CUDA prototype (requires experimental_ack=true).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "target": {"type": "string", "enum": ["wgsl", "cuda"]}, "experimental_ack": {"type": "boolean"}}, "required": ["source", "target"]}},
    {"name": "axiom_infer_gbnf", "description": "Derive strict type-directed GBNF decoding grammar for structured @infer Record/Union/Enum outputs.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "infer_name": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_synth", "description": "Synthesize exact integer constants for ?c_<name> holes via CEGIS SMT solver and return canonical L1.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_context_pack", "description": "Compile deterministic !AXIOM-CONTEXT v0.1 briefing (P0-P3 layers, explicit TRUNCATED ledger) under a token budget.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "target": {"type": "string"}, "budget_tokens": {"type": "integer"}, "tokenizer": {"type": "string"}, "journal": {"type": "object"}}, "required": ["source"]}},
    {"name": "axiom_edit_replace_instr", "description": "Replace one SSA instruction (typed edit algebra, Phase 31) and return the semantic diff + new source.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "reg": {"type": "string"}, "new_op": {"type": "string"}, "new_args": {"type": "string"}}, "required": ["source", "node", "reg", "new_op", "new_args"]}},
    {"name": "axiom_edit_add_guard", "description": "Insert a GUARD before a register (Phase 31 edit algebra) and return the semantic diff + new source.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "before": {"type": "string"}, "cond": {"type": "string"}, "else_ret": {"type": "string"}}, "required": ["source", "node", "before", "cond"]}},
    {"name": "axiom_edit_replace_body", "description": "Replace only BODY/RET of a capsule (IN/OUT/CAPS/BUDGET/SPEC frozen) and return the semantic diff + new source.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "body_lines": {"type": "array", "items": {"type": "string"}}, "ret": {"type": "string"}}, "required": ["source", "node", "body_lines", "ret"]}},
    {"name": "axiom_edit_swap_callee", "description": "Swap a call target (#node or #h3_ hash) with assume-guarantee validation; returns semantic diff + new source.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "reg": {"type": "string"}, "callee": {"type": "string"}}, "required": ["source", "node", "reg", "callee"]}},
    {"name": "axiom_edit_tighten_post", "description": "Conjoin a POST clause (worker only if strictly stronger, Z3-proved); returns semantic diff + new source.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "post": {"type": "string"}, "role": {"type": "string"}}, "required": ["source", "node", "post"]}},
    {"name": "axiom_edit_weaken_pre", "description": "Replace PRE list; requires an Ed25519 architect role token (fail-closed without a trust store on the server).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "pre": {"type": "array", "items": {"type": "string"}}, "role_token": {"type": "object"}}, "required": ["source", "node", "pre"]}},
    {"name": "axiom_simulate", "description": "Shadow-execute a capsule against the deterministic simulated host; returns !AXIOM-SHADOW-EFFECTS receipt (real handlers disconnected).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "int_args": {"type": "array", "items": {"type": "integer"}}, "str_arg": {"type": "string"}}, "required": ["source"]}},
    {"name": "axiom_graph_open", "description": "Open a live transactional Merkle-DAG graph workspace in RAM for incremental ~60-token capsule patching.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "profile": {"type": "string"}, "workspace_id": {"type": "string"}}}},
    {"name": "axiom_graph_upsert", "description": "Surgically insert/update a single declaration in a live graph workspace, re-verifying ONLY affected capsules with atomic rollback.", "inputSchema": {"type": "object", "properties": {"workspace_id": {"type": "string"}, "declaration_l1": {"type": "string"}, "transactional": {"type": "boolean"}}, "required": ["workspace_id", "declaration_l1"]}},
    {"name": "axiom_graph_impact", "description": "Compute exact forward/reverse dependency cone and BODY_ONLY_CHANGE vs CONTRACT_CHANGE impact in a live graph workspace.", "inputSchema": {"type": "object", "properties": {"workspace_id": {"type": "string"}, "target": {"type": "string"}, "proposed_declaration_l1": {"type": "string"}}, "required": ["workspace_id", "target"]}},
    {"name": "axiom_graph_commit", "description": "Verify workspace contract tiers (assurance reported per node, never overstated) and atomically commit canonical .ax and .l0 artifacts.", "inputSchema": {"type": "object", "properties": {"workspace_id": {"type": "string"}, "out_ax_path": {"type": "string"}, "out_l0_path": {"type": "string"}}, "required": ["workspace_id"]}},
    {"name": "axiom_step_check", "description": "Run incremental step-by-step verification and early UNSAT dead-branch / budget / taint pruning on a partial capsule body.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "candidate_line": {"type": "string"}, "node": {"type": "string"}, "include_next_gbnf": {"type": "boolean"}}, "required": ["source"]}},
    {"name": "axiom_build_aarch64", "description": "[EXPERIMENTAL PROTOTYPE — NOT EXECUTED ON ARM64 IN CI] Emit an experimental AArch64 ELF64 prototype (requires experimental_ack=true).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "experimental_ack": {"type": "boolean"}}, "required": ["source"]}},
    {"name": "axiom_oracle_check_v1", "description": "Phase 39 local oracle check (axiom.local-oracle.v1): verify pure @core Int64 source text in a disposable worker; returns domain payload with obligation receipt.", "inputSchema": {"type": "object", "properties": {"schema": {"type": "string"}, "operation": {"type": "string"}, "source": {"type": "string"}}, "required": ["schema", "operation", "source"]}},
    {"name": "axiom_oracle_preview_v1", "description": "Phase 39 local oracle preview (axiom.local-oracle.v1): scope/revision-gated replace_body preview against operator task; never writes files.", "inputSchema": {"type": "object", "properties": {"schema": {"type": "string"}, "operation": {"type": "string"}, "source": {"type": "string"}, "task": {"type": "object"}, "proposal": {"type": "object"}}, "required": ["schema", "operation", "source", "task", "proposal"]}},
]

MCP_RESOURCES_SPEC: List[Dict[str, Any]] = [
    {"uri": "axiom://primer", "name": "AXIOM-0 Zero-Shot Cognitive Bootloader", "mimeType": "text/plain"},
    {"uri": "axiom://grammar", "name": "AXIOM-0 Strict LL(1) GBNF Grammar", "mimeType": "text/plain"},
    {"uri": "axiom://oracle/v1/descriptor", "name": "AXIOM-0 local oracle v1 descriptor (axiom.local-oracle.v1)", "mimeType": "application/json"},
]


class AxiomMCPServer:
    """Stateless-per-request, hot-cached persistent MCP server."""

    def __init__(self, cache_dir: Optional[str] = None, policy=None,
                 policy_path: Optional[str] = None,
                 trusted_pubkeys=None, trusted_keys_path: Optional[str] = None,
                 allow_unsigned_policy: bool = False,
                 workspace_root: Optional[str] = None,
                 role_pubkeys: Optional[Dict[str, object]] = None,
                 architect_dids: Optional[object] = None,
                 server_did: str = "axiom-mcp-server"):
        """Authority is operator server config only (Phase 20 r3 / P0-12).

        Policy/trusted keys come from constructor arguments supplied by
        the process owner or env AXIOM_POLICY_PATH /
        AXIOM_TRUSTED_KEYS_PATH / AXIOM_ALLOW_UNSIGNED_POLICY=1 read once
        at startup. Tool-call arguments can never supply authority.
        """
        if policy is None:
            _pp = policy_path or os.environ.get("AXIOM_POLICY_PATH")
            if _pp:
                policy = load_policy_file(
                    _pp, trusted_pubkeys=trusted_pubkeys,
                    trusted_keys_path=trusted_keys_path or os.environ.get("AXIOM_TRUSTED_KEYS_PATH"),
                    allow_unsigned_policy=allow_unsigned_policy or os.environ.get("AXIOM_ALLOW_UNSIGNED_POLICY") == "1")
        self.policy = policy
        self._trusted_hash = hashlib.sha256(json.dumps(
            sorted(trusted_pubkeys or []), sort_keys=True).encode()).hexdigest()
        self._allow_unsigned = bool(allow_unsigned_policy)
        self.cache = AxiomMerkleCache(cache_dir=cache_dir, policy=policy)
        self._check_memo: Dict[str, Dict[str, Any]] = {}
        self.graphs = GraphWorkspaceManager(policy=policy)
        # Phase 24 (P0-24/P0-25): sandbox root for graph_commit writes and
        # Ed25519 role tokens. With no role pubkeys configured this is the
        # legacy local-operator channel (trusted process owner); with
        # pubkeys configured, requests without a valid architect token
        # run as least-privilege worker.
        self.workspace_root = os.path.abspath(
            workspace_root or cache_dir or os.path.join(os.path.expanduser("~"), ".cache", "axiom0", "v3"))
        self._role_pubkeys = role_pubkeys
        # Phase 24 R2 (P0-25): the architect role derives from the token
        # ISSUER, never from a self-declared cap. Only DIDs explicitly
        # configured here may grant architect; with role_pubkeys set
        # but no architect_dids configured, NO token grants architect
        # (fail-closed). The legacy no-pubkeys local-operator channel
        # above is the only architect-by-default path.
        self._architect_dids = frozenset(architect_dids or ())
        self._server_did = server_did
        self._role_replay_guard = UCANReplayGuard()
        self._current_role = "architect" if role_pubkeys is None else "worker"

    _AUTHORITY_ARGS = ("policy", "trusted_pubkeys", "allow_unsigned_policy",
                       "require_policy", "policy_path", "trusted_keys_path")

    def _resolve_role(self, params) -> str:
        """Phase 24: derive caller role from an axucan2 role token.
        Token lives at params['role_token'] (or arguments['role_token'])
        and must verify for this server's audience. The architect role
        additionally requires the token ISSUER to be an operator-
        configured architect DID (`architect_dids`) carrying the
        'architect' cap — any trusted worker DID self-minting a root
        token with caps=['architect'] stays a worker (P0-25 R2).
        No pubkeys configured means the legacy local-operator channel
        (architect); pubkeys configured + missing/invalid/unconfigured-
        issuer token means worker (fail-closed)."""
        if not self._role_pubkeys:
            return "architect"
        tok_wire = None
        if isinstance(params, dict):
            tok_wire = params.get("role_token") or (params.get("arguments") or {}).get("role_token")
        if not tok_wire:
            return "worker"
        try:
            tok = UCANToken.decode_wire(tok_wire)
            eff = verify_ucan_chain(tok, None, expected_aud=self._server_did,
                                    trusted_pubkeys=self._role_pubkeys,
                                    replay_guard=self._role_replay_guard)
        except Exception:
            return "worker"
        if tok.iss not in self._architect_dids:
            return "worker"
        return "architect" if "architect" in eff.caps else "worker"

    def _confined_path(self, p) -> Optional[str]:
        """Resolve a commit output path inside workspace_root (realpath
        confinement: absolute escapes and symlink escapes rejected)."""
        if p is None:
            return None
        root = os.path.realpath(self.workspace_root)
        cand = os.path.realpath(p) if os.path.isabs(p) else os.path.realpath(os.path.join(root, p))
        if cand != root and not cand.startswith(root + os.sep):
            raise ValueError(f"path '{p}' escapes MCP workspace_root '{root}'")
        return cand

    def _reject_authority_args(self, args):
        bad = [k for k in self._AUTHORITY_ARGS if k in (args or {})]
        if bad:
            return {"status": VerdictStatus.REJECTED, "stage": "AUTHORITY_FROM_CALLER",
                    "error": f"Authority argument(s) {bad} forbidden in MCP tool calls; policy/trusted keys come from operator server config only",
                    "cache_hit": False}
        return None

    def _tool_check(self, args: Dict[str, Any]) -> Dict[str, Any]:
        bad = self._reject_authority_args(args)
        if bad:
            return bad
        src = args.get("source", "")
        t0 = time.perf_counter()
        # Memo key binds source + operator policy hash + trusted + unsigned.
        digest = hashlib.sha256(
            (src + "\x00" + policy_hash(self.policy) + "\x00" + self._trusted_hash
             + "\x00" + str(self._allow_unsigned)).encode("utf-8")).hexdigest()
        if digest in self._check_memo:
            cached = dict(self._check_memo[digest])
            cached["cache_hit"] = True
            cached["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
            return cached
        try:
            prog = parse_l1(src)
        except SyntaxErrorAxiom as exc:
            return {"status": VerdictStatus.REJECTED, "stage": "LL1_SYNTAX", "error": str(exc), "cache_hit": False}
        policy = self.policy
        audit_log = []
        st_errs = analyze_program_static(prog, policy=policy, audit_log=audit_log)
        if st_errs:
            return {"status": VerdictStatus.REJECTED, "stage": "STATIC_BOUNDARY", "deltas": st_errs, "cache_hit": False}

        smt_results = verify_program_smt(prog)
        records = []
        for r in smt_results:
            records.append({
                "target": r.node_name, "hash": r.node_hash, "status": r.status, "tier": r.proof_tier,
                "engine": r.engine, "assurance_kind": assurance_kind_for_result(r),
                "properties_checked": r.properties_checked,
                "properties_instrumented": r.properties_instrumented,
                "samples_checked": r.samples_checked,
                "obligations": r.obligations_checked, "tests_passed": r.tests_passed,
            })
        _agg_status, _agg_kind = aggregate_verdict(smt_results)
        if _agg_status in (VerdictStatus.PARTIAL_REJECTED, VerdictStatus.INCONCLUSIVE_PARTIAL):
            _offender = next((r for r in smt_results if not is_accepted_verdict(r.status)), smt_results[0])
            return {
                "status": _agg_status,
                "stage": "BATCH_PARTIAL_REJECTED" if _agg_status == VerdictStatus.PARTIAL_REJECTED else "BATCH_INCONCLUSIVE_PARTIAL",
                "target": _offender.node_name, "hash": _offender.node_hash, "delta": _offender.delta_report,
                "assurance_kind": _agg_kind, "capsules": records, "cache_hit": False,
            }
        _proofs = []
        _artifacts = []
        _type_map = {t.name: t for t in prog.types}
        for r in smt_results:
            _script = r.smtlib2_script or ""
            if r.status == VerdictStatus.PROVED and not _script:
                try:
                    from .smt_verifier import export_smtlib2 as _exp_smt2
                    _node_r = next(n for n in prog.nodes if n.name == r.node_name)
                    _script = _exp_smt2(_node_r, _type_map)
                except Exception:
                    _script = ""
            if r.status == VerdictStatus.PROVED and "(assert" in _script:
                _proofs.append({"target": r.node_name, "smt2_sha256": hashlib.sha256(_script.encode("utf-8")).hexdigest(), "smt2": _script})
            elif _script:
                _artifacts.append({"target": r.node_name, "kind": "obligation_script_unproved", "proved": False,
                                   "smt2_sha256": hashlib.sha256(_script.encode("utf-8")).hexdigest(), "smt2": _script})
        res = {
            "status": _agg_status, "verification_status": _agg_status, "assurance_kind": _agg_kind,
            "capsules": records, "declassify_audit": audit_log, "cache_hit": False,
            "proofs": _proofs, "verification_artifacts": _artifacts,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
        self._check_memo[digest] = dict(res)
        return res

    def _tool_run(self, args: Dict[str, Any]) -> Dict[str, Any]:
        bad = self._reject_authority_args(args)
        if bad: return bad
        t0 = time.perf_counter()
        res, tel, art, receipt = self.cache.invoke_node(
            args["source"], policy=self.policy,
            node_name=args.get("node"),
            int_args=args.get("int_args") or [],
            str_arg=args.get("str_arg") or "",
        )
        _prog_run = parse_l1(args["source"])
        _vres = self.cache.verification_results(art.cache_key) or verify_program_smt(_prog_run)
        _vagg, _vkind = aggregate_verdict(_vres)
        _tgt = args.get("node") or (_prog_run.nodes[0].name if _prog_run.nodes else "")
        _post_n = len(next((n.spec.post for n in _prog_run.nodes if n.name == _tgt), []))
        _evaluated = _post_n if (int(res.tag) == 0 and _vagg == VerdictStatus.RUNTIME_GUARDED) else 0
        _vstatus = VerdictStatus.VERIFIED_RUNTIME_CHECKED if (_vagg == VerdictStatus.RUNTIME_GUARDED and _evaluated > 0) else _vagg
        return {
            "tag": int(res.tag), "err_code": int(res.err_code), "val": int(res.val),
            "cache_hit": art.cache_hit, "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            "verification_status": _vstatus, "assurance_kind": _vkind,
            "properties_checked": _evaluated, "properties_instrumented": _post_n,
            "telemetry": receipt,
        }

    def _tool_lens(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prog = parse_l1(args["source"])
        return {"lens": render_lens(prog, contracts_only=bool(args.get("contracts_only", False)), policy=self.policy)}

    def _tool_equiv(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prog = parse_l1(args["source"])
        er = verify_equivalence(prog, args["node_a"], args["node_b"])
        return {"status": er.status, "engine": er.engine, "witness": er.witness, "delta": er.delta_report, "samples_checked": getattr(er, "samples_checked", 0), "properties_checked": getattr(er, "properties_checked", 0)}

    def _tool_smt2(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prog = parse_l1(args["source"])
        scripts = {r.node_name: r.smtlib2_script for r in verify_program_smt(prog)}
        return {"smtlib2": scripts}

    def _tool_query(self, args: Dict[str, Any]) -> Dict[str, Any]:
        entries = index_workspace(args["root_dir"])
        matched = query_capsules(
            entries,
            in_filter=args.get("in_types"),
            out_filter=args.get("out_type"),
            caps_filter=args.get("caps"),
            tier_filter=args.get("tier"),
            spec_filter=args.get("spec"),
            hash_filter=args.get("hash_prefix"),
        )
        return {"count": len(matched), "cards": [e.format_compact_card() for e in matched], "entries": entries_to_json_dicts(matched)}

    def _tool_transcode(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prog = parse_l1(args["source"])
        to_layer = args["to"]
        if to_layer == "l1":
            return {"l1": emit_l1(prog)}
        if to_layer == "l0":
            blob = encode_l0_v3_binary(prog)
            return {"l0_bytes": len(blob), "magic": "AX0\x03", "sha256": blob[8:40].hex()}
        if to_layer == "l0v3":
            blob = encode_l0_v3_binary(prog)
            return {"l0v3_bytes": len(blob), "magic": "AX0\x03", "sha256": blob[8:40].hex()}
        return {"status": VerdictStatus.REJECTED, "error": f"Unsupported transcode target '{to_layer}' (L2 retired in Phase 18; legacy l0v2 rejected in Phase 21, use l0v3)"}

    def _tool_scoped_gbnf(self, args: Dict[str, Any]) -> Dict[str, Any]:
        # Phase 20 r4: operator policy is forwarded (r3 ressalva: it was
        # dropped, so the grammar was generated without the authority
        # that governs @cap/GATE). generate_scoped_gbnf fails closed
        # when the program requires a policy and none is configured.
        prog = parse_l1(args["source"])
        try:
            gbnf = generate_scoped_gbnf(prog, target_name=args.get("target"),
                                        defined_regs=args.get("defined_regs"),
                                        policy=self.policy)
        except ValueError as exc:
            return {"status": VerdictStatus.REJECTED, "stage": "POLICY_REQUIRED", "error": str(exc)}
        return {"gbnf": gbnf}


    def _tool_build_wasm(self, args: Dict[str, Any]) -> Dict[str, Any]:
        chk = self._tool_check({"source": args["source"]})
        if chk.get("status") not in (VerdictStatus.PROVED, VerdictStatus.VERIFIED_FUZZ_BOUNDED, VerdictStatus.RUNTIME_GUARDED, VerdictStatus.VERIFIED_RUNTIME_CHECKED, VerdictStatus.VERIFIED_MIXED_TIERS):
            return chk
        wart = generate_wasm_module(parse_l1(args["source"]))
        return {
            "status": "BUILT",
            "verification_status": chk.get("status"), "assurance_kind": chk.get("assurance_kind"), "tiers": chk.get("capsules"),
            "wasm_bytes_len": len(wart.wasm_bytes),
            "wasm_base64": base64.b64encode(wart.wasm_bytes).decode("ascii"),
            "sha256": wart.sha256,
            "exports": wart.exports,
            "imports": [list(x) for x in wart.imports],
            "wat": wart.wat_text,
            "wit": wart.wit_text,
        }

    def _tool_run_wasm(self, args: Dict[str, Any]) -> Dict[str, Any]:
        chk = self._tool_check({"source": args["source"]})
        if chk.get("status") not in (VerdictStatus.PROVED, VerdictStatus.VERIFIED_FUZZ_BOUNDED, VerdictStatus.RUNTIME_GUARDED, VerdictStatus.VERIFIED_RUNTIME_CHECKED, VerdictStatus.VERIFIED_MIXED_TIERS):
            return chk
        prog = parse_l1(args["source"])
        wart = generate_wasm_module(prog)
        tn = args.get("node") or prog.nodes[0].name
        wres = AxiomWasmVM(wart.wasm_bytes).invoke(tn, args.get("int_args") or [], out_type=next((n.out_type for n in prog.nodes if n.name == tn), ""))
        _prog_rw = parse_l1(args["source"])
        _tgt_rw = args.get("node") or (_prog_rw.nodes[0].name if _prog_rw.nodes else "")
        _post_rw = len(next((n.spec.post for n in _prog_rw.nodes if n.name == _tgt_rw), []))
        _run_vstatus = chk.get("status")
        if _run_vstatus == VerdictStatus.RUNTIME_GUARDED and int(wres.tag) == 0 and _post_rw > 0:
            _run_vstatus = VerdictStatus.VERIFIED_RUNTIME_CHECKED
        return {
            "status": "OK" if wres.tag == 0 else VerdictStatus.REJECTED,
            "verification_status": _run_vstatus, "assurance_kind": chk.get("assurance_kind"),
            "properties_checked": _post_rw if _run_vstatus == VerdictStatus.VERIFIED_RUNTIME_CHECKED else 0,
            "properties_instrumented": _post_rw,
            "tag": wres.tag, "err_code": wres.err_code, "val": wres.val,
            "wasm_ops": wres.instructions_executed,
            "telemetry": wres.telemetry_text,
        }

    def _tool_pkg_publish(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if getattr(self, "_current_role", "architect") != "architect":
            return {"status": VerdictStatus.REJECTED, "stage": "ROLE_AUTHORIZATION", "error": "axiom_pkg_publish requires architect role"}
        reg = AxiomMerkleRegistry(args.get("registry_dir"), policy=self.policy)
        try:
            pmeta, cmetas = reg.publish(args["source"])
            return {
                "status": VerdictStatus.PUBLISHED,
                "publish_status": getattr(pmeta, "publish_status", ""),
                "assurance_kind": getattr(pmeta, "assurance_kind", ""),
                "package_id": pmeta.package_id,
                "l0_sha256": pmeta.l0_sha256,
                "capsules": [c.merkle_hash for c in cmetas],
            }
        except RegistryError as exc:
            return {"status": VerdictStatus.REJECTED, "error": str(exc)}

    def _tool_replay_verify(self, args: Dict[str, Any]) -> Dict[str, Any]:
        try:
            tape = ExecutionTape.from_dict(json.loads(args["tape_json"]))
            tlist = args.get("targets") or ["c11", "wasm"]
            rrep = replay_execution(tape, targets=tlist, cache=self.cache, policy=self.policy)
            return {
                "status": rrep.status,
                "node_name": rrep.node_name,
                "node_merkle_hash": rrep.node_merkle_hash,
                "tape_merkle_root": rrep.tape_merkle_root,
                "events_replayed": rrep.events_replayed,
                "targets_verified": rrep.targets_verified,
                "outcome": rrep.outcome,
                "receipt": rrep.receipt_text,
            }
        except (ReplayError, json.JSONDecodeError, KeyError) as exc:
            return {"status": VerdictStatus.REJECTED, "error": str(exc)}

    def _tool_build_aarch64(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if not args.get("experimental_ack", False):
            return {"status": "REJECTED_EXPERIMENTAL_GATE", "experimental": True, "error": "aarch64 is an unverified experimental prototype in 0.9.0-alpha; pass experimental_ack=true."}
        chk = self._tool_check({"source": args["source"]})
        if chk.get("status") not in (VerdictStatus.PROVED, VerdictStatus.VERIFIED_FUZZ_BOUNDED, VerdictStatus.RUNTIME_GUARDED, VerdictStatus.VERIFIED_RUNTIME_CHECKED, VerdictStatus.VERIFIED_MIXED_TIERS):
            return chk
        aart = generate_aarch64_elf(parse_l1(args["source"]))
        return {
            "status": "BUILT", "verification_status": chk.get("status"), "assurance_kind": chk.get("assurance_kind"), "tiers": chk.get("capsules"),
            "arch": "aarch64-linux-elf64",
            "elf_bytes_len": len(aart.elf_bytes), "code_size_bytes": aart.code_size_bytes,
            "instruction_count": aart.instruction_count, "entry_vaddr": hex(aart.entry_vaddr),
            "sha256": aart.sha256, "elf_base64": base64.b64encode(aart.elf_bytes).decode("ascii"),
            "exports": aart.exports,
        }

    def _tool_build_x86_64(self, args: Dict[str, Any]) -> Dict[str, Any]:
        chk = self._tool_check({"source": args["source"]})
        if chk.get("status") not in (VerdictStatus.PROVED, VerdictStatus.VERIFIED_FUZZ_BOUNDED, VerdictStatus.RUNTIME_GUARDED, VerdictStatus.VERIFIED_RUNTIME_CHECKED, VerdictStatus.VERIFIED_MIXED_TIERS):
            return chk
        xart = generate_x86_64_elf(parse_l1(args["source"]))
        return {
            "status": "BUILT",
            "verification_status": chk.get("status"), "assurance_kind": chk.get("assurance_kind"), "tiers": chk.get("capsules"),
            "arch": "x86_64-linux-elf64",
            "elf_bytes_len": len(xart.elf_bytes),
            "code_size_bytes": xart.code_size_bytes,
            "entry_vaddr": hex(xart.entry_vaddr),
            "sha256": xart.sha256,
            "elf_base64": base64.b64encode(xart.elf_bytes).decode("ascii"),
            "exports": xart.exports,
        }

    def _tool_context_pack(self, args: Dict[str, Any]) -> Dict[str, Any]:
        from .context_pack import ContextBudgetTooSmallError, build_context_pack
        prog = parse_l1(args["source"])
        try:
            pack = build_context_pack(
                prog, args.get("target"), int(args.get("budget_tokens") or 4000),
                tokenizer=args.get("tokenizer") or "cl100k_base",
                policy=self.policy, journal_entries=args.get("journal"))
        except ContextBudgetTooSmallError as exc:
            return {"status": VerdictStatus.REJECTED, "code": "ERR_CONTEXT_BUDGET_TOO_SMALL", "error": str(exc)}
        m = re.search(r"BUDGET_TOKENS: (\d+) / (\d+)", pack)
        return {"status": "OK", "context": pack,
                "tokens_used": int(m.group(1)) if m else None,
                "tokens_max": int(m.group(2)) if m else None,
                "truncated": "TRUNCATED:" in pack}

    def _tool_oracle_check_v1(self, args):
        from .local_oracle import run_check as _oracle_run_check
        return _oracle_run_check(args)

    def _tool_oracle_preview_v1(self, args):
        from .local_oracle import run_preview as _oracle_run_preview
        return _oracle_run_preview(args)

    def _tool_edit_common(self, args, fn):
        from .edit_algebra import EditError
        try:
            res = fn(parse_l1(args["source"]))
        except EditError as exc:
            return {"status": VerdictStatus.REJECTED,
                    "stage": getattr(exc, "stage", "EDIT_REJECTED"), "error": str(exc)}
        except Exception as exc:
            return {"status": VerdictStatus.REJECTED, "stage": "EDIT_ERROR", "error": str(exc)}
        return {"status": "OK", "op": res.op, "target": res.target,
                "semantic_diff": res.diff_text, "diff": res.diff,
                "source": emit_l1(res.program)}

    def _tool_edit_replace_instr(self, args):
        from .edit_algebra import replace_instr
        return self._tool_edit_common(args, lambda p: replace_instr(
            p, args["node"], args["reg"], args["new_op"], args["new_args"], policy=self.policy))

    def _tool_edit_add_guard(self, args):
        from .edit_algebra import add_guard
        return self._tool_edit_common(args, lambda p: add_guard(
            p, args["node"], args["before"], args["cond"], args.get("else_ret") or "Rejected(0)", policy=self.policy))

    def _tool_edit_replace_body(self, args):
        from .edit_algebra import replace_body
        return self._tool_edit_common(args, lambda p: replace_body(
            p, args["node"], list(args.get("body_lines") or []), args["ret"], policy=self.policy))

    def _tool_edit_swap_callee(self, args):
        from .edit_algebra import swap_callee
        return self._tool_edit_common(args, lambda p: swap_callee(
            p, args["node"], args["reg"], args["callee"], policy=self.policy))

    def _tool_edit_tighten_post(self, args):
        from .edit_algebra import tighten_post
        return self._tool_edit_common(args, lambda p: tighten_post(
            p, args["node"], args["post"], role=args.get("role") or "architect", policy=self.policy))

    def _tool_edit_weaken_pre(self, args):
        from .edit_algebra import weaken_pre
        return self._tool_edit_common(args, lambda p: weaken_pre(
            p, args["node"], list(args.get("pre") or []),
            role_token=args.get("role_token"), trust_store=None, policy=self.policy))

    def _tool_simulate(self, args):
        from .shadow_sim import simulate
        res = simulate(parse_l1(args["source"]), node_name=args.get("node"),
                       int_args=args.get("int_args") or [], str_arg=args.get("str_arg") or "",
                       policy=self.policy)
        return {"status": "OK" if not res.violations else VerdictStatus.REJECTED,
                "tag": res.tag, "val": res.val, "effects": res.effects,
                "violations": res.violations, "clearance": res.clearance,
                "receipt": res.receipt}

    def _tool_graph_open(self, args: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return self.graphs.open_workspace(
                source=args.get("source"),
                profile=args.get("profile", "@core"),
                workspace_id=args.get("workspace_id"),
            )
        except ValueError as exc:
            return {"status": VerdictStatus.REJECTED, "stage": "WORKSPACE_EXISTS", "error": str(exc), "workspace_id": args.get("workspace_id")}

    def _tool_graph_upsert(self, args: Dict[str, Any]) -> Dict[str, Any]:
        ws = self.graphs.get(args["workspace_id"])
        # Phase 24 (P0-24/P0-25): transactional is never caller-controlled,
        # and a worker-role caller cannot apply CONTRACT_CHANGE upserts
        # (weakening POST / deleting TESTs) — architect token required.
        if getattr(self, "_current_role", "architect") != "architect":
            try:
                _kind, _nm, _obj = ws._parse_single_declaration(args["declaration_l1"])
                _imp = ws.compute_impact(_nm, args["declaration_l1"])
                if _imp.change_kind == "CONTRACT_CHANGE":
                    return {"status": VerdictStatus.REJECTED, "stage": "ROLE_AUTHORIZATION", "workspace_id": args["workspace_id"], "target": _nm, "kind": _kind, "change_kind": _imp.change_kind, "error": "CONTRACT_CHANGE upsert requires architect role"}
            except Exception:
                pass  # let upsert itself produce the authoritative rejection
        r = ws.upsert(args["declaration_l1"], transactional=True)
        return {
            "status": r.status, "workspace_id": r.workspace_id, "target": r.target, "kind": r.kind,
            "change_kind": r.change_kind, "merkle_hash": r.merkle_hash,
            "reverified_nodes": r.reverified_nodes, "skipped_cached_nodes": r.skipped_cached_nodes,
            "total_nodes": r.total_nodes, "elapsed_ms": r.elapsed_ms, "delta": r.delta_report,
        }

    def _tool_graph_impact(self, args: Dict[str, Any]) -> Dict[str, Any]:
        ws = self.graphs.get(args["workspace_id"])
        imp = ws.compute_impact(args["target"], proposed_decl_l1=args.get("proposed_declaration_l1"))
        return {
            "status": "OK", "target": imp.target, "kind": imp.kind, "change_kind": imp.change_kind,
            "direct_dependents": imp.direct_dependents, "transitive_dependents": imp.transitive_dependents,
            "nodes_to_reverify": imp.nodes_to_reverify, "nodes_unaffected": imp.nodes_unaffected,
        }

    def _tool_graph_commit(self, args: Dict[str, Any]) -> Dict[str, Any]:
        ws = self.graphs.get(args["workspace_id"])
        try:
            _ax = self._confined_path(args.get("out_ax_path"))
            _l0 = self._confined_path(args.get("out_l0_path"))
        except ValueError as exc:
            return {"status": VerdictStatus.REJECTED, "stage": "SANDBOX_ESCAPE", "workspace_id": args["workspace_id"], "error": str(exc)}
        cr = ws.commit(out_ax_path=_ax, out_l0_path=_l0)
        return {
            "status": cr.status, "workspace_id": cr.workspace_id,
            "graph_merkle_root": cr.graph_merkle_root, "total_nodes": cr.total_nodes,
            "l0_size_bytes": cr.l0_size_bytes, "out_ax_path": cr.out_ax_path,
            "out_l0_path": cr.out_l0_path, "error": cr.error,
            "assurances_present": list(getattr(cr, "assurances_present", ())),
            "aggregate_status": getattr(cr, "aggregate_status", ""),
        }

    def _tool_step_check(self, args: Dict[str, Any]) -> Dict[str, Any]:
        sc = check_partial_step(
            args["source"],
            candidate_line=args.get("candidate_line"),
            node_name=args.get("node"),
            include_next_gbnf=bool(args.get("include_next_gbnf", False)),
            policy=self.policy,
        )
        return {
            "status": sc.status, "node_name": sc.node_name, "step_index": sc.step_index,
            "path_feasible": sc.path_feasible, "elapsed_ms": sc.elapsed_ms,
            "remaining_budget": sc.remaining_budget, "defined_regs": sc.defined_regs,
            "tainted_regs": sc.tainted_regs, "witness": sc.witness,
            "prune_reason": sc.prune_reason, "next_scoped_gbnf": sc.next_scoped_gbnf,
            "receipt": sc.receipt_text,
        }

    def _tool_synth(self, args: Dict[str, Any]) -> Dict[str, Any]:
        sr = synthesize_program_cegis(args["source"], node_name=args.get("node"), policy=self.policy)
        return {
            "status": sr.status, "node_name": sr.node_name, "bindings": sr.bindings,
            "cegis_rounds": sr.cegis_rounds, "elapsed_ms": round(sr.elapsed_ms, 3),
            "merkle_hash": sr.merkle_hash, "synthesized_l1": sr.synthesized_l1,
            "receipt": sr.receipt_text, "error": sr.error_detail,
        }

    def _tool_infer_gbnf(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prog = parse_l1(args["source"])
        tmap = {t.name: t for t in prog.types}
        target = args.get("infer_name")
        decl = next((d for d in prog.infers if (target is None or d.name == target)), None)
        if decl is None:
            return {"status": VerdictStatus.REJECTED, "error": f"No @infer declaration found for '{target}'"}
        return {"status": "OK", "infer_name": decl.name, "out_type": decl.out_type, "gbnf": generate_return_gbnf(decl, tmap)}

    def _tool_emit_gpu(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if not args.get("experimental_ack", False):
            return {"status": "REJECTED_EXPERIMENTAL_GATE", "experimental": True, "error": "wgsl/cuda are unverified experimental prototypes in 0.9.0-alpha; pass experimental_ack=true."}
        chk = self._tool_check({"source": args["source"]})
        if chk.get("status") not in (VerdictStatus.PROVED, VerdictStatus.VERIFIED_FUZZ_BOUNDED, VerdictStatus.RUNTIME_GUARDED, VerdictStatus.VERIFIED_RUNTIME_CHECKED, VerdictStatus.VERIFIED_MIXED_TIERS):
            return chk
        tgt = args.get("target", "wgsl")
        gart = emit_wgsl_kernel(parse_l1(args["source"])) if tgt == "wgsl" else emit_cuda_kernel(parse_l1(args["source"]))
        return {
            "status": "EMITTED",
            "verification_status": chk.get("status"), "assurance_kind": chk.get("assurance_kind"),
            "target": gart.target,
            "kernel_name": gart.kernel_name,
            "node_merkle_hash": gart.node_merkle_hash,
            "workgroup_size": gart.workgroup_size,
            "sha256": gart.sha256,
            "source_code": gart.source_code,
        }

    def handle_request(self, req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(req, dict):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request: expected JSON object"}}
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "notifications/initialized":
            return None

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "axiom-mcp", "version": __version__},
                }
            elif method == "tools/list":
                result = {"tools": MCP_TOOLS_SPEC}
            elif method == "resources/list":
                result = {"resources": MCP_RESOURCES_SPEC}
            elif method == "resources/read":
                uri = params.get("uri", "")
                if uri == "axiom://primer":
                    result = {"contents": [{"uri": uri, "mimeType": "text/plain", "text": get_primer_text()}]}
                elif uri == "axiom://grammar":
                    result = {"contents": [{"uri": uri, "mimeType": "text/plain", "text": get_gbnf_grammar_text()}]}
                elif uri == "axiom://oracle/v1/descriptor":
                    from .local_oracle import describe as _oracle_describe
                    result = {"contents": [{"uri": uri, "mimeType": "application/json",
                                             "text": json.dumps(_oracle_describe(), sort_keys=True)}]}
                else:
                    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown resource URI '{uri}'"}}
            elif method == "tools/call":
                self._current_role = self._resolve_role(params)
                tname = params.get("name", "")
                targs = params.get("arguments") or {}
                _bad_auth = self._reject_authority_args(targs)
                if _bad_auth is not None:
                    result = {"content": [{"type": "text", "text": json.dumps(_bad_auth)}],
                              "structuredContent": _bad_auth, "isError": True}
                    return {"jsonrpc": "2.0", "id": req_id, "result": result}
                dispatch = {
                    "axiom_check": self._tool_check,
                    "axiom_run": self._tool_run,
                    "axiom_lens": self._tool_lens,
                    "axiom_equiv": self._tool_equiv,
                    "axiom_smt2": self._tool_smt2,
                    "axiom_query": self._tool_query,
                    "axiom_transcode": self._tool_transcode,
                    "axiom_scoped_gbnf": self._tool_scoped_gbnf,
                    "axiom_build_wasm": self._tool_build_wasm,
                    "axiom_run_wasm": self._tool_run_wasm,
                    "axiom_pkg_publish": self._tool_pkg_publish,
                    "axiom_replay_verify": self._tool_replay_verify,
                    "axiom_build_x86_64": self._tool_build_x86_64,
                    "axiom_emit_gpu": self._tool_emit_gpu,
                    "axiom_infer_gbnf": self._tool_infer_gbnf,
                    "axiom_synth": self._tool_synth,
                    "axiom_context_pack": self._tool_context_pack,
                    "axiom_edit_replace_instr": self._tool_edit_replace_instr,
                    "axiom_edit_add_guard": self._tool_edit_add_guard,
                    "axiom_edit_replace_body": self._tool_edit_replace_body,
                    "axiom_edit_swap_callee": self._tool_edit_swap_callee,
                    "axiom_edit_tighten_post": self._tool_edit_tighten_post,
                    "axiom_edit_weaken_pre": self._tool_edit_weaken_pre,
                    "axiom_simulate": self._tool_simulate,
                    "axiom_graph_open": self._tool_graph_open,
                    "axiom_graph_upsert": self._tool_graph_upsert,
                    "axiom_graph_impact": self._tool_graph_impact,
                    "axiom_graph_commit": self._tool_graph_commit,
                    "axiom_step_check": self._tool_step_check,
                    "axiom_build_aarch64": self._tool_build_aarch64,
                    "axiom_oracle_check_v1": self._tool_oracle_check_v1,
                    "axiom_oracle_preview_v1": self._tool_oracle_preview_v1,
                }
                if tname not in dispatch:
                    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool '{tname}'"}}
                payload = dispatch[tname](targs)
                result = {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "structuredContent": payload,
                    "isError": str(payload.get("status", "")).startswith((VerdictStatus.REJECTED, VerdictStatus.PARTIAL_REJECTED, VerdictStatus.INCONCLUSIVE_PARTIAL, "PRUNE_", VerdictStatus.UNKNOWN_TIMEOUT)),
                }
            else:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: '{method}'"}}

            if req_id is None:
                return None
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:
            if req_id is None:
                return None
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}

    def serve_stdio(self, in_stream: Optional[BinaryIO] = None, out_stream: Optional[BinaryIO] = None) -> None:
        """
        Dual-transport stdio loop supporting BOTH:
          - `Content-Length: N\\r\\n\\r\\n{...}` framing
          - Newline-delimited JSON-RPC (`{...}\\n`)
        Responds using the same framing mode detected per incoming message!
        """
        inp = in_stream or sys.stdin.buffer
        out = out_stream or sys.stdout.buffer

        while True:
            raw_line = inp.readline()
            if not raw_line:
                break
            stripped = raw_line.strip()
            if not stripped:
                continue

            use_content_length = False
            if stripped.lower().startswith(b"content-length:"):
                use_content_length = True
                length = int(stripped.split(b":", 1)[1].strip())
                # Consume remaining headers until blank line
                while True:
                    hdr = inp.readline()
                    if not hdr or hdr in (b"\r\n", b"\n"):
                        break
                body_bytes = inp.read(length)
            else:
                body_bytes = stripped

            try:
                req = json.loads(body_bytes.decode("utf-8"))
            except json.JSONDecodeError as exc:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            else:
                if not isinstance(req, dict):
                    resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request: expected JSON object"}}
                else:
                    try:
                        resp = self.handle_request(req)
                    except Exception as exc:
                        resp = {"jsonrpc": "2.0", "id": req.get("id"), "error": {"code": -32603, "message": f"Internal error: {exc}"}}

            if resp is not None:
                encoded = json.dumps(resp).encode("utf-8")
                if use_content_length:
                    out.write(f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii") + encoded)
                else:
                    out.write(encoded + b"\n")
                out.flush()
