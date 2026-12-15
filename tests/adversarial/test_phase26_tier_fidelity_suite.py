"""Phase 26 (AX-TIER-FIDELITY): tier fidelity across every adapter.

Covers PLAN item 10 as amended (A-G + B-01..B-06 + V2-01..V2-03):
recursive PROVED sweep, NO_OUTPUT_PROPERTY guard on five surfaces,
batch precedence, homogeneous/mixed aggregates, instrumented vs
evaluated properties, RUNTIME_GUARDED naming, valid proofs[]
artifacts, graph_commit/build separation, equiv rename, registry
publish_status compatibility, synth/swarm honest labels, LSP tier
diagnostic. Environment: Z3 + gcc required (SMT/native cases);
Node only for the pre-existing playground JS test (skip counted).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.registry import AxiomMerkleRegistry, RegistryVerificationError
from axiomc.smt_verifier import verify_equivalence, verify_program_smt, verify_node_smt
from axiomc.synth import synthesize_program_cegis
from axiomc.lsp_server import AxiomLSPServer
from examples.operator_policy import operator_policy


def _node(name="#n", tier=None, post=None, pre="x >= -10 AND x <= 10",
          body="%0 = VAL x", ret="%0", profile="@core", extra_spec=""):
    tier_line = f"  TIER: {tier}\n" if tier else ""
    post_line = f"    POST: {post}\n" if post else ""
    return (f"!AXIOM v0.1 {profile}\n@node {name}\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
            f"  BUDGET: [Latency<=2ms]\n{tier_line}  SPEC:\n    PRE: {pre}\n{post_line}{extra_spec}"
            f"  BODY:\n    {body}\n    RET {ret}\n")


SMT_OK = _node(name="#s", post="OUT >= 1", pre="x >= 0 AND x <= 1000000",
               body="%0 = ADD [x, 1]")
RUNTIME_OK = _node(tier="RUNTIME_CHECKED", post="OUT >= 0")
RUNTIME_FALSE = _node(tier="RUNTIME_CHECKED", post="OUT >= 100")
FUZZ_NOPROP = _node(tier="FUZZ_BOUNDED", pre="x >= -100000 AND x <= 100000")
FUZZ_PROP = _node(tier="FUZZ_BOUNDED", pre="x >= -100000 AND x <= 100000",
                  post="OUT >= -100000 AND OUT <= 100000", extra_spec="    TEST: [1] => 1\n")


class TestPhase26TierFidelity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p26_")
        self.cache = AxiomMerkleCache(cache_dir=os.path.join(self.tmp, "cache"))
        self.srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp"), policy=None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _call(self, name, arguments, srv=None):
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": name, "arguments": arguments}}
        return (srv or self.srv).handle_request(req)["result"]["structuredContent"]

    def _check(self, source, srv=None):
        return self._call("axiom_check", {"source": source}, srv=srv)

    # ---- Recursive PROVED sweep by stable site (BF26-01 v3) -------------------
    @staticmethod
    def _collect_proved_sites(root):
        """Collect per-OCCURRENCE PROVED emission sites (BF26-R2-01).

        Key: (relpath, AST/C context, folded literal, ordinal). Constant
        folding covers statically evaluable string composition:
        BinOp +/%, JoinedStr with constant interpolations, chr(),
        str.join/format/format_map over constants, bytes([...]).decode().
        Residual (declared): composition involving non-constant values
        (variables/calls/subscripts) is not folded — except JoinedStr,
        whose constant fragments are also joined so a PROVED token split
        around an interpolation still registers. Tier-name tokens
        ("SMT_PROVED") are exempt by design. Handles always closed.
        """
        import ast as _ast
        sites = set()
        pat = re.compile(r'"[^"\n]*PROVED[^"\n]*"|\'[^\'\n]*PROVED[^\'\n]*\'')

        def _fold(node):
            if isinstance(node, _ast.Constant):
                if isinstance(node.value, (str, int, bytes)) and not isinstance(node.value, bool):
                    return node.value
                return None
            if isinstance(node, _ast.BinOp):
                left = _fold(node.left)
                right = _fold(node.right)
                if left is None or right is None:
                    return None
                try:
                    if isinstance(node.op, _ast.Add):
                        r = left + right
                    elif isinstance(node.op, _ast.Mod):
                        r = left % right
                    elif isinstance(node.op, _ast.Mult):
                        if isinstance(left, (str, bytes)) and isinstance(right, int) and not isinstance(right, bool):
                            if right < 0 or len(left) * right > 10000:
                                return None
                            r = left * right
                        elif isinstance(right, (str, bytes)) and isinstance(left, int) and not isinstance(left, bool):
                            if left < 0 or len(right) * left > 10000:
                                return None
                            r = left * right
                        else:
                            return None
                    else:
                        return None
                except Exception:
                    return None
                if isinstance(r, (str, bytes)) and len(r) > 10000:
                    return None
                return r
            if isinstance(node, _ast.JoinedStr):
                parts = []
                for v in node.values:
                    if isinstance(v, _ast.Constant) and isinstance(v.value, str):
                        parts.append(v.value)
                    elif isinstance(v, _ast.FormattedValue):
                        fv = _fold(v.value)
                        if fv is None:
                            return None
                        if v.format_spec is not None:
                            spec = _fold(v.format_spec)
                            if not isinstance(spec, str):
                                return None
                            try:
                                parts.append(format(fv, spec))
                            except Exception:
                                return None
                        else:
                            parts.append(str(fv))
                    else:
                        return None
                return "".join(parts)
            if isinstance(node, (_ast.List, _ast.Tuple)):
                vals = [_fold(e) for e in node.elts]
                if any(v is None for v in vals):
                    return None
                return vals
            if isinstance(node, _ast.Dict):
                out = {}
                for k_node, v_node in zip(node.keys, node.values):
                    if k_node is None:
                        return None
                    k = _fold(k_node)
                    v = _fold(v_node)
                    if not isinstance(k, str) or v is None:
                        return None
                    out[k] = v
                return out
            if isinstance(node, _ast.Call):
                if isinstance(node.func, _ast.Name) and node.func.id == "chr" and len(node.args) == 1 and not node.keywords:
                    a = _fold(node.args[0])
                    if isinstance(a, int) and not isinstance(a, bool):
                        try:
                            return chr(a)
                        except Exception:
                            return None
                    return None
                if isinstance(node.func, _ast.Name) and node.func.id == "bytes" and len(node.args) == 1 and not node.keywords:
                    a = _fold(node.args[0])
                    if isinstance(a, list) and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 255 for x in a):
                        return bytes(a)
                    if isinstance(a, str):
                        return a.encode()
                    return None
                if isinstance(node.func, _ast.Attribute):
                    attr = node.func.attr
                    recv = _fold(node.func.value)
                    if recv is None:
                        return None
                    if attr == "join" and isinstance(recv, str) and len(node.args) == 1 and not node.keywords:
                        seq = _fold(node.args[0])
                        if isinstance(seq, list) and all(isinstance(x, str) for x in seq):
                            return recv.join(seq)
                        return None
                    if attr == "format" and isinstance(recv, str):
                        args = [_fold(a) for a in node.args]
                        kwargs = {kw.arg: _fold(kw.value) for kw in node.keywords if kw.arg}
                        if len(kwargs) != len(node.keywords) or any(a is None for a in args) or any(v is None for v in kwargs.values()):
                            return None
                        try:
                            return recv.format(*args, **kwargs)
                        except Exception:
                            return None
                    if attr == "format_map" and isinstance(recv, str) and len(node.args) == 1:
                        m = _fold(node.args[0])
                        if isinstance(m, dict):
                            try:
                                return recv.format_map(m)
                            except Exception:
                                return None
                        return None
                    if attr == "decode" and isinstance(recv, (bytes, bytearray)):
                        enc = "utf-8"
                        if node.args:
                            e = _fold(node.args[0])
                            if isinstance(e, str):
                                enc = e
                            else:
                                return None
                        try:
                            return bytes(recv).decode(enc)
                        except Exception:
                            return None
                return None
            return None

        def _scan_c(path, rel, counter):
            fn_ctx = "<module>"
            with open(path, encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    m = re.match(r"^(?:static\s+|inline\s+)*[\w\*]+\s+([A-Za-z_]\w*)\s*\([^)]*\)\s*\{", line)
                    if m:
                        fn_ctx = "<c:" + m.group(1) + ">"
                    for mm in pat.finditer(line):
                        if mm.group(0) in ('"SMT_PROVED"', "'SMT_PROVED'"):
                            continue
                        key = (rel, fn_ctx, mm.group(0))
                        ordinal = counter.get(key, 0)
                        counter[key] = ordinal + 1
                        sites.add((rel, fn_ctx, mm.group(0), ordinal))

        axiomc_root = os.path.join(root, "axiomc")
        for dirpath, dirs, files in os.walk(axiomc_root):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for fn in sorted(files):
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, root)
                if fn.endswith(".py"):
                    with open(path, encoding="utf-8", errors="ignore") as fh:
                        src = fh.read()
                    try:
                        tree = _ast.parse(src)
                    except SyntaxError:
                        continue
                    consts = []

                    def visit(node, ctx):
                        for child in _ast.iter_child_nodes(node):
                            nctx = ctx
                            if isinstance(child, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                                nctx = f"{ctx}.{child.name}" if ctx != "<module>" else child.name
                            elif isinstance(child, _ast.ClassDef):
                                nctx = f"{ctx}.{child.name}" if ctx != "<module>" else child.name
                            if isinstance(child, (_ast.BinOp, _ast.JoinedStr, _ast.Call)):
                                fv = _fold(child)
                                if isinstance(fv, str) and "PROVED" in fv and fv != "SMT_PROVED":
                                    consts.append((child.lineno, child.col_offset, nctx, fv))
                                elif isinstance(child, _ast.JoinedStr):
                                    joined = "".join(
                                        c.value for c in child.values
                                        if isinstance(c, _ast.Constant) and isinstance(c.value, str))
                                    if "PROVED" in joined:
                                        consts.append((child.lineno, child.col_offset, nctx, joined))
                            if isinstance(child, _ast.Constant) and isinstance(child.value, str):
                                v = child.value
                                if "PROVED" in v and v != "SMT_PROVED":
                                    consts.append((child.lineno, child.col_offset, nctx, v))
                            visit(child, nctx)
                    visit(tree, "<module>")
                    counter = {}
                    for _ln, _col, ctx, v in sorted(consts):
                        key = (rel, ctx, v)
                        ordinal = counter.get(key, 0)
                        counter[key] = ordinal + 1
                        sites.add((rel, ctx, v, ordinal))
                elif fn.endswith((".c", ".gbnf")):
                    _scan_c(path, rel, {})
        native_c = os.path.join(root, "native", "axiom_native.c")
        if os.path.exists(native_c):
            _scan_c(native_c, "native/axiom_native.c", {})
        return sites


    _EXPECTED_PROVED_SITES = {
        ('axiomc/cli.py', 'main', 'EQUIV_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/cli.py', 'main', 'SYNTHESIZED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/data/axiom_native.c', '<c:ax_subset_gate>', '"UNSUPPORTED_IN_NATIVE_SUBSET: proof tier \'%s\' on @node %s outside native subset (check requires SMT_PROVED)"', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', 'APPLIED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', 'APPLIED_PROVED', 1): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.commit', 'REJECTED_UNPROVED', 0): 'badge/comparison gated on SMT verdict at this site',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', 'OPEN_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'APPLIED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'APPLIED_PROVED', 1): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'EQUIV_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'EQUIV_PROVED', 1): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'EQUIV_PROVED', 2): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'reanchor_lens_edits', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'reanchor_lens_edits', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'reanchor_lens_edits', 'REANCHORED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/lens.py', 'render_lens', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'render_lens', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'render_lens', 'PROVED ✓', 0): 'badge/comparison gated on SMT verdict at this site',
        ('axiomc/lens.py', 'render_node_lens', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'render_node_lens', '[FORMALLY PROVED ✓]', 0): 'badge/comparison gated on SMT verdict at this site',
        ('axiomc/lens.py', 'render_node_lens', '[REQUIRES RESYNTHESIS / UNPROVED ⚠]', 0): 'badge/comparison gated on SMT verdict at this site',
        ('axiomc/lsp_server.py', 'AxiomLSPServer._compute_diagnostics', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_build_aarch64', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_build_wasm', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_build_x86_64', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_check', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_check', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_emit_gpu', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_run_wasm', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/multi_theory.py', 'verify_systems_qfbv', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/multi_theory.py', 'verify_tensor_intervals', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/net_swarm.py', 'AxiomDistributedSwarmClient.execute_distributed', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.publish', 'PUBLISHED_SMT_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/smt_verifier.py', '<module>', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', ' higher-order callee  is not PROVED', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', ' is not PROVED', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', ' is not PROVED', 1): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', "' under TIER: SMT_PROVED", 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', 'FOLD reducer  is not PROVED', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', "Unsupported opcode '' under TIER: SMT_PROVED", 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', 'aggregate_verdict', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', 'output_property_clauses', 'POST + INV + OUT type-rule clauses (the evaluated output property).\n\n    Phase 26 counted-set declaration (per tier): SMT_PROVED and fuzz\n    evaluate exactly this set; RUNTIME_CHECKED compiles only POST\n    predicates as runtime assertions, so its properties_instrumented\n    counts POST clauses (properties_checked stays 0 until an observed\n    run evaluates them). MCP records mirror these fields verbatim.\n    ', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/smt_verifier.py', 'verify_equivalence', 'EQUIV_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/smt_verifier.py', 'verify_equivalence', "Equivalence = equality of outputs over PRE. Nodes declared\n    RUNTIME_CHECKED are still SMT-proved *for the equivalence relation*\n    (engine Z3-QF_BV ⇒ EQUIV_PROVED refers to that proof, not to the\n    nodes' declared tier); fuzz-tier nodes use bounded sampling\n    (⇒ EQUIV_FUZZ_BOUNDED). Documented per Phase 26 corrective round.", 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/smt_verifier.py', 'verify_node_smt', '!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    MISSING_POST_SMT_PROVED (', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', 'verify_node_smt', '!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    MISSING_POST_SMT_PROVED ()\nVIOLATED: capsule has no POST obligation (and no OUT type rules) - PROVED requires a real postcondition', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', 'verify_node_smt', ')\nVIOLATED: capsule has no POST obligation (and no OUT type rules) - PROVED requires a real postcondition', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/smt_verifier.py', 'verify_node_smt', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', 'verify_node_smt', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', 'verify_node_smt', 'PROVED', 2): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', 'verify_program_smt', 'EQUIV_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/smt_verifier.py', 'verify_program_smt', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/swarm.py', 'SwarmOrchestrator.execute_swarm', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/swarm.py', 'format_swarm_receipt', 'ARCHITECT_SPEC: PROVED_MODULAR_ASSUME_GUARANTEE ✓', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/swarm.py', 'format_swarm_receipt', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/synth.py', 'synthesize_program_cegis', '!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS:     SYNTHESIZED_PROVED ✓\nTARGET:     @node ', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/synth.py', 'synthesize_program_cegis', '!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS:     SYNTHESIZED_PROVED ✓\nTARGET:     @node  ()\nBINDINGS:   []\nCEGIS_LOOP:  round(s),  ms\nENGINE:     ', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/synth.py', 'synthesize_program_cegis', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/synth.py', 'synthesize_program_cegis', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/synth.py', 'synthesize_program_cegis', 'SYNTHESIZED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/synth.py', 'synthesize_program_cegis', 'SYNTHESIZED_PROVED', 1): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('native/axiom_native.c', '<c:ax_subset_gate>', '"UNSUPPORTED_IN_NATIVE_SUBSET: proof tier \'%s\' on @node %s outside native subset (check requires SMT_PROVED)"', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
    }

    def test_proved_sweep_sites_exact(self):
        found = self._collect_proved_sites(REPO_ROOT)
        expected = set(self._EXPECTED_PROVED_SITES)
        self.assertEqual(found - expected, set(),
                         f"new PROVED emission sites outside inventory: {sorted(found - expected)}")
        self.assertEqual(expected - found, set(),
                         f"inventory sites no longer present: {sorted(expected - found)}")
        for _site, why in self._EXPECTED_PROVED_SITES.items():
            self.assertTrue(why.strip(), f"empty justification for {_site}")

    def test_sweep_counterproof_injected_emissions_fail(self):
        # BF26-01: (1) new emission inside an already-authorized function
        # (same context, same literal) must be a NEW site and fail;
        # (2) new function in an authorized file must fail;
        # (3) new literal in an unauthorized file must fail.
        tmp_root = os.path.join(self.tmp, "sweep_tree")
        os.makedirs(os.path.join(tmp_root, "axiomc"))
        shutil.copy(os.path.join(REPO_ROOT, "axiomc", "synth.py"),
                    os.path.join(tmp_root, "axiomc", "synth.py"))
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), encoding="utf-8") as fh:
            src = fh.read()
        marker = "    from .static_analyzer import analyze_program_static as _analyze\n"
        assert marker in src
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "w", encoding="utf-8") as fh:
            fh.write(src.replace(marker, marker + "    _unauthorized_same_fn = 'SYNTHESIZED_PROVED'\n", 1))
        found = self._collect_proved_sites(tmp_root)
        injected = [s for s in found if s[1] == "synthesize_program_cegis" and s[2] == "SYNTHESIZED_PROVED"]
        self.assertGreaterEqual(len(injected), 2)
        unexpected = found - set(self._EXPECTED_PROVED_SITES)
        self.assertTrue(unexpected, "same-function injection not detected")

        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "a", encoding="utf-8") as fh:
            fh.write("\n\ndef unauthorized_status():\n    return 'SYNTHESIZED_PROVED'\n")
        found2 = self._collect_proved_sites(tmp_root)
        self.assertIn(("axiomc/synth.py", "unauthorized_status", "SYNTHESIZED_PROVED", 0), found2)

        os.makedirs(os.path.join(tmp_root, "axiomc", "experimental"), exist_ok=True)
        with open(os.path.join(tmp_root, "axiomc", "experimental", "newmod.py"), "w", encoding="utf-8") as fh:
            fh.write("X = 'PHASE26_NEW_PROVED_STATUS'\n")
        found3 = self._collect_proved_sites(tmp_root)
        self.assertIn(("axiomc/experimental/newmod.py", "<module>", "PHASE26_NEW_PROVED_STATUS", 0), found3)

    def test_sweep_dynamic_forms_detected(self):
        # BF26-R2-01: dynamic composition forms must register sites.
        tmp_root = os.path.join(self.tmp, "sweep_dyn")
        os.makedirs(os.path.join(tmp_root, "axiomc", "experimental"))
        mutant = '''def via_concat():
    return "PRO" + "VED"


def via_join():
    return "".join(["PRO", "VED"])


def via_chr():
    return chr(80) + "ROVED"


def via_format():
    return "{}VED".format("PRO")


def via_fstring():
    return f"{'PRO'}VED"


def via_bytes():
    return bytes([80, 82, 79, 86, 69, 68]).decode()


def via_percent():
    return "%sVED" % "PRO"
'''
        ns = {}
        exec(mutant, ns)
        for name in ("via_concat", "via_join", "via_chr", "via_format",
                     "via_fstring", "via_bytes", "via_percent"):
            self.assertEqual(ns[name](), "PROVED", name)
        with open(os.path.join(tmp_root, "axiomc", "experimental", "mutant.py"), "w", encoding="utf-8") as fh:
            fh.write(mutant)
        found = self._collect_proved_sites(tmp_root)
        for name in ("via_concat", "via_join", "via_chr", "via_format",
                     "via_fstring", "via_bytes", "via_percent"):
            self.assertTrue(
                any(s[1] == name and "PROVED" in s[2] for s in found),
                f"dynamic form {name} escaped the sweep")

        # Same-function injection with concat form inside the authorized
        # synthesize_program_cegis must be a NEW unexpected site.
        shutil.copy(os.path.join(REPO_ROOT, "axiomc", "synth.py"),
                    os.path.join(tmp_root, "axiomc", "synth.py"))
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), encoding="utf-8") as fh:
            src = fh.read()
        marker = "    from .static_analyzer import analyze_program_static as _analyze\n"
        assert marker in src
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "w", encoding="utf-8") as fh:
            fh.write(src.replace(marker, marker + "    _unauthorized = 'SYNTHESIZED_' + 'PRO' + 'VED'\n", 1))
        found2 = self._collect_proved_sites(tmp_root)
        unexpected = found2 - set(self._EXPECTED_PROVED_SITES)
        self.assertTrue(
            any(s[0] == "axiomc/synth.py" and s[1] == "synthesize_program_cegis"
                and s[2] == "SYNTHESIZED_PROVED" for s in unexpected),
            f"same-function concat injection not detected: {sorted(unexpected)[:5]}")

    def test_phase5_nested_docs_build_not_excluded(self):
        # BF26-02 counterproof: a nested .docs-build must NOT hide markers;
        # the root staging dir remains excluded.
        import tests.test_phase5_packaging_suite as p5_mod
        orig_root = p5_mod.REPO_ROOT
        try:
            # nested marker must be DETECTED (test_03 raises)
            nested_root = os.path.join(self.tmp, "p5nested", "axiomc", ".docs-build")
            os.makedirs(nested_root)
            with open(os.path.join(nested_root, "hidden.md"), "w", encoding="utf-8") as fh:
                fh.write("Rascu" + "nho\n")
            p5_mod.REPO_ROOT = os.path.join(self.tmp, "p5nested")
            case = p5_mod.TestAxiomPhase5Packaging("test_03_oss_governance_and_100pct_english_audit")
            with self.assertRaises(AssertionError):
                case.test_03_oss_governance_and_100pct_english_audit()
            # root staging excluded: same marker under root .docs-build passes
            root_root = os.path.join(self.tmp, "p5root")
            os.makedirs(os.path.join(root_root, ".docs-build"))
            with open(os.path.join(root_root, ".docs-build", "mkdocs.yml"), "w", encoding="utf-8") as fh:
                fh.write("x: Rascu" + "nho\n")
            with open(os.path.join(root_root, "ok.py"), "w", encoding="utf-8") as fh:
                fh.write("x = 1\n")
            p5_mod.REPO_ROOT = root_root
            case2 = p5_mod.TestAxiomPhase5Packaging("test_03_oss_governance_and_100pct_english_audit")
            case2.test_03_oss_governance_and_100pct_english_audit()
        finally:
            p5_mod.REPO_ROOT = orig_root


    # ---- Guard F-02 on five surfaces -------------------------------------
    def test_guard_no_property_api_and_cli(self):
        res = verify_program_smt(parse_l1(FUZZ_NOPROP))
        self.assertEqual(res[0].status, "NO_OUTPUT_PROPERTY")
        self.assertEqual(res[0].properties_checked, 0)
        self.assertFalse(res[0].status in ("FUZZ_BOUNDED_5K_OK", "PROVED"))
        pos = verify_program_smt(parse_l1(FUZZ_PROP))[0]
        self.assertEqual(pos.status, "FUZZ_BOUNDED_5K_OK")
        self.assertGreater(pos.properties_checked, 0)
        self.assertGreaterEqual(pos.samples_checked, 1000)

        src_path = os.path.join(self.tmp, "fuzz.ax")
        with open(src_path, "w", encoding="utf-8") as fh:
            fh.write(FUZZ_NOPROP)
        r = subprocess.run([sys.executable, "-m", "axiomc.cli", "check", src_path, "--json"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertNotEqual(r.returncode, 0)
        cj = json.loads(r.stdout)
        self.assertEqual(cj["status"], "PARTIAL_REJECTED")
        self.assertIn("NO_OUTPUT_PROPERTY", cj["delta"] or "")

    def test_guard_no_property_mcp_graph_registry(self):
        out = self._check(FUZZ_NOPROP)
        self.assertEqual(out["status"], "PARTIAL_REJECTED")
        self.assertEqual(out["capsules"][0]["status"], "NO_OUTPUT_PROPERTY")

        opened = self._call("axiom_graph_open", {"source": FUZZ_NOPROP})
        self.assertEqual(opened["status"], "OPEN_WITH_ERRORS")

        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(FUZZ_NOPROP)
        # positive control publishes
        meta, _ = reg.publish(FUZZ_PROP)
        self.assertEqual(meta.publish_status, "PUBLISHED_FUZZ_BOUNDED")

    # ---- Batch precedence (V2-01) -----------------------------------------
    def test_batch_smt_plus_fuzz_noprop_is_partial_rejected(self):
        mixed = SMT_OK + FUZZ_NOPROP.split("\n", 1)[1]
        out = self._check(mixed)
        self.assertEqual(out["status"], "PARTIAL_REJECTED")
        by_target = {c["target"]: c["status"] for c in out["capsules"]}
        self.assertEqual(by_target["#s"], "PROVED")
        self.assertEqual(by_target["#n"], "NO_OUTPUT_PROPERTY")
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "regmix"), policy=None)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(mixed)

    def test_batch_smt_plus_unknown_timeout_is_inconclusive(self):
        import axiomc.mcp_server as mcp_mod
        from types import SimpleNamespace

        def fake_verify(prog):
            res = []
            for n in prog.nodes:
                base = dict(node_name=n.name, node_hash="#h3_x", engine="Z3-QF_BV",
                            proof_tier="SMT_PROVED", obligations_checked=1, tests_passed=0,
                            properties_checked=1, properties_instrumented=1, samples_checked=0,
                            smtlib2_script="(assert true)")
                if n.name == "#n":
                    res.append(SimpleNamespace(status="UNKNOWN_TIMEOUT", delta_report="!AXIOM-DELTA timeout", **base))
                else:
                    res.append(SimpleNamespace(status="PROVED", delta_report=None, **base))
            return res
        orig = mcp_mod.verify_program_smt
        mcp_mod.verify_program_smt = fake_verify
        try:
            srv2 = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_to"), policy=None)
            mixed = SMT_OK + FUZZ_NOPROP.split("\n", 1)[1]
            out = self._check(mixed, srv=srv2)
        finally:
            mcp_mod.verify_program_smt = orig
        self.assertEqual(out["status"], "INCONCLUSIVE_PARTIAL")
        self.assertEqual({c["target"]: c["status"] for c in out["capsules"]}["#n"], "UNKNOWN_TIMEOUT")

    # ---- Aggregates (V2-01/V2-03) -----------------------------------------
    def test_homogeneous_and_mixed_aggregates(self):
        rt = self._check(RUNTIME_OK)
        self.assertEqual(rt["status"], "RUNTIME_GUARDED")
        self.assertEqual(rt["assurance_kind"], "runtime_check")
        self.assertEqual(rt["capsules"][0]["properties_checked"], 0)
        self.assertEqual(rt["capsules"][0]["properties_instrumented"], 1)

        fz = self._check(FUZZ_PROP)
        self.assertEqual(fz["status"], "VERIFIED_FUZZ_BOUNDED")
        self.assertEqual(fz["assurance_kind"], "bounded_sampling")
        self.assertGreater(fz["capsules"][0]["properties_checked"], 0)
        self.assertGreaterEqual(fz["capsules"][0]["samples_checked"], 1000)

        smt = self._check(SMT_OK)
        self.assertEqual(smt["status"], "PROVED")
        self.assertEqual(smt["assurance_kind"], "formal")

        mixed = SMT_OK + RUNTIME_OK.split("\n", 1)[1]
        mx = self._check(mixed)
        self.assertEqual(mx["status"], "VERIFIED_MIXED_TIERS")
        self.assertEqual(mx["assurance_kind"], "mixed")

    def test_runtime_run_observed_upgrades_to_verified(self):
        chk = self._check(RUNTIME_OK)
        self.assertEqual(chk["status"], "RUNTIME_GUARDED")
        run = self._call("axiom_run", {"source": RUNTIME_OK, "int_args": [5]})
        self.assertEqual(run["verification_status"], "VERIFIED_RUNTIME_CHECKED")
        self.assertGreater(run["properties_checked"], 0)
        self.assertEqual(run["assurance_kind"], "runtime_check")

    # ---- proofs[] validity (V2-02) ----------------------------------------
    def test_proofs_encode_obligation_and_reexecute(self):
        out = self._check(SMT_OK)
        self.assertEqual(out["status"], "PROVED")
        self.assertEqual(len(out["proofs"]), 1)
        entry = out["proofs"][0]
        smt2 = entry["smt2"]
        self.assertIn("(assert", smt2)
        self.assertEqual(entry["smt2_sha256"], hashlib.sha256(smt2.encode()).hexdigest())
        import z3
        parsed = z3.parse_smt2_string(smt2)
        solver = z3.Solver()
        solver.add(parsed)
        # Script = PRE + negated POST from the proof: must be UNSAT
        # (i.e. no counterexample), which is what an auditor re-executes.
        self.assertEqual(solver.check(), z3.unsat)

    def test_proofs_exclude_non_smt_tiers(self):
        out = self._check(RUNTIME_OK)
        self.assertEqual(out["proofs"], [])
        arts = out.get("verification_artifacts") or []
        for a in arts:
            self.assertFalse(a["proved"])
            self.assertEqual(a["kind"], "obligation_script_unproved")

    # ---- Build tools separation -------------------------------------------
    def test_build_wasm_declares_verification_separately(self):
        out = self._call("axiom_build_wasm", {"source": RUNTIME_FALSE})
        self.assertEqual(out["status"], "BUILT")
        self.assertEqual(out["verification_status"], "RUNTIME_GUARDED")
        self.assertEqual(out["assurance_kind"], "runtime_check")
        bad = self._call("axiom_build_wasm", {"source": _node(post="OUT >= 100", pre="x >= 0 AND x <= 10")})
        self.assertNotEqual(bad.get("status"), "BUILT")

    # ---- Graph commit explicit assurance -----------------------------------
    def test_graph_commit_runtime_false_explicit_assurance(self):
        root = os.path.join(self.tmp, "wsroot")
        os.makedirs(os.path.join(root, "sub"))
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_g"), workspace_root=root, policy=None)
        opened = self._call("axiom_graph_open", {"source": RUNTIME_FALSE}, srv=srv)
        self.assertEqual(opened["status"], "OPEN_RUNTIME_GUARDED")
        committed = self._call("axiom_graph_commit",
                               {"workspace_id": opened["workspace_id"], "out_ax_path": "sub/out.ax"}, srv=srv)
        self.assertEqual(committed["status"], "COMMITTED")
        self.assertIn("runtime_check", committed["assurances_present"])
        self.assertEqual(committed["aggregate_status"], "RUNTIME_GUARDED")
        self.assertTrue(os.path.exists(os.path.join(root, "sub", "out.ax")))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        desc = next(t["description"] for t in tools if t["name"] == "axiom_graph_commit")
        self.assertNotIn("100% proved", desc)

    # ---- Synth honest label -------------------------------------------------
    def test_synth_static_only_without_smt_proof(self):
        false_post = _node(post="OUT >= 100", pre="x >= 0 AND x <= 10")
        sr = synthesize_program_cegis(false_post, policy=operator_policy())
        self.assertEqual(sr.status, "SYNTHESIZED_STATIC_ONLY")
        self.assertNotIn("PROVED", sr.status.replace("STATIC_ONLY", ""))

    def test_synth_cegis_with_holes_still_proved(self):
        cegis_src = (
            "!AXIOM v0.1 @verified\n@node #cegis_t\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
            "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 100\n"
            "    POST: OUT >= 10 AND OUT <= 510\n    TEST: [0] => 10\n    TEST: [4] => 30\n  BODY:\n"
            "    %0 = MUL [x, ?c_scale]\n    %1 = ADD [%0, ?c_bias]\n    RET %1\n")
        sr = synthesize_program_cegis(cegis_src, policy=operator_policy())
        self.assertEqual(sr.status, "SYNTHESIZED_PROVED")
        self.assertEqual(sr.bindings, {"?c_scale": 5, "?c_bias": 10})

    # ---- Equivalence rename --------------------------------------------------
    def test_equiv_fuzz_renamed_and_smt_kept(self):
        def pair(tier):
            tier_line = f"  TIER: {tier}\n" if tier else ""
            return ("!AXIOM v0.1 @core\n"
                    "@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n    POST: OUT >= -1000 AND OUT <= 1000\n    TEST: [1] => 1\n  BODY:\n    %0 = VAL x\n    RET %0\n"
                    "@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n    POST: OUT >= -1000 AND OUT <= 1000\n  BODY:\n    %0 = VAL x\n    RET %0\n")
        er_f = verify_equivalence(parse_l1(pair("FUZZ_BOUNDED")), "#a", "#b")
        self.assertEqual(er_f.status, "EQUIV_FUZZ_BOUNDED")
        self.assertGreater(er_f.samples_checked, 0)
        er_s = verify_equivalence(parse_l1(pair(None)), "#a", "#b")
        self.assertEqual(er_s.status, "EQUIV_PROVED")
        out = self._call("axiom_equiv", {"source": pair("FUZZ_BOUNDED"), "node_a": "#a", "node_b": "#b"})
        self.assertEqual(out["status"], "EQUIV_FUZZ_BOUNDED")

    # ---- Registry publish_status + legacy compatibility ----------------------
    def test_registry_publish_status_and_legacy_field(self):
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        cases = [
            (SMT_OK, "PUBLISHED_SMT_PROVED", "formal"),
            (FUZZ_PROP, "PUBLISHED_FUZZ_BOUNDED", "bounded_sampling"),
            (RUNTIME_OK, "PUBLISHED_RUNTIME_GUARDED", "runtime_check"),
            (RUNTIME_FALSE, "PUBLISHED_RUNTIME_GUARDED", "runtime_check"),
        ]
        for src, want_status, want_kind in cases:
            meta, cmetas = reg.publish(src)
            self.assertEqual(meta.publish_status, want_status)
            self.assertEqual(meta.assurance_kind, want_kind)
            self.assertTrue(cmetas[0].assurance_kind)
        # MCP surface: legacy status + qualified publish_status together;
        # legacy PUBLISHED means only "published", never "verified".
        out = self._call("axiom_pkg_publish", {"source": RUNTIME_OK, "registry_dir": os.path.join(self.tmp, "regmcp")})
        self.assertEqual(out["status"], "PUBLISHED")
        self.assertEqual(out["publish_status"], "PUBLISHED_RUNTIME_GUARDED")

    # ---- LSP tier diagnostic ---------------------------------------------------
    def test_lsp_informs_weak_tier(self):
        lsp = AxiomLSPServer(policy=None)
        diags = lsp._compute_diagnostics(RUNTIME_OK)
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0]["severity"], 3)
        self.assertEqual(diags[0]["source"], "axiom-tier")
        self.assertIn("RUNTIME_CHECKED_ONLY", diags[0]["message"])
        self.assertIn("not an SMT proof", diags[0]["message"])
        fz = lsp._compute_diagnostics(FUZZ_NOPROP)
        self.assertTrue(any("FUZZ_NO_OUTPUT_PROPERTY" in (d["message"] or "") for d in fz))
        smt_diags = lsp._compute_diagnostics(SMT_OK)
        self.assertEqual(smt_diags, [])

    # ---- Swarm attempt records preserve real tier ------------------------------
    def test_swarm_attempt_record_preserves_weak_tier(self):
        from axiomc.net_swarm import AxiomDistributedSwarmClient, AxiomWorkerNodeServer, RemoteWorkerRoute
        from axiomc.swarm import CallableSwarmWorker

        def worker(hole, sl, delta, attempt):
            return "@fill #h BY W\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        arch = """!AXIOM v0.1 @core
?hole #h
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0
@node #app
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0
  BODY:
    %0 = HOLE #h [x]
    RET %0
"""
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": CallableSwarmWorker("W", worker)},
                                    root_key=b"f26-swarm-key")
        host, port = srv.start()
        try:
            client = AxiomDistributedSwarmClient(
                architect_did="did:arch", root_key=b"f26-swarm-key",
                routes={"#h": RemoteWorkerRoute(host, port, "did:worker-1")},
                cache=self.cache)
            rep = client.execute_distributed(arch, compile_native=False)
            self.assertTrue(rep.all_holes_resolved)
            rec = rep.resolutions["#h"].attempts[0]
            self.assertEqual(rec.status, "RUNTIME_CHECKED_ONLY")
            self.assertEqual(rec.stage, "ALL_GATES_PASSED")
        finally:
            srv.stop()

    # ---- CLI aggregate ----------------------------------------------------------
    def test_cli_check_aggregate_runtime_guarded(self):
        src_path = os.path.join(self.tmp, "rt.ax")
        with open(src_path, "w", encoding="utf-8") as fh:
            fh.write(RUNTIME_OK)
        r = subprocess.run([sys.executable, "-m", "axiomc.cli", "check", src_path, "--json"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cj = json.loads(r.stdout)
        self.assertEqual(cj["status"], "RUNTIME_GUARDED")
        self.assertEqual(cj["assurance_kind"], "runtime_check")


    # ---- BF26-02: swarm receipt carries the real architect guarantee ----
    def _swarm_arch_run(self, arch_src):
        from axiomc.net_swarm import AxiomDistributedSwarmClient, AxiomWorkerNodeServer, RemoteWorkerRoute
        from axiomc.swarm import CallableSwarmWorker

        def worker(hole, sl, delta, attempt):
            return "@fill #h BY W\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": CallableSwarmWorker("W", worker)},
                                    root_key=b"f26r-swarm-key")
        host, port = srv.start()
        try:
            client = AxiomDistributedSwarmClient(
                architect_did="did:arch", root_key=b"f26r-swarm-key",
                routes={"#h": RemoteWorkerRoute(host, port, "did:worker-1")},
                cache=self.cache)
            return client.execute_distributed(arch_src, compile_native=False)
        finally:
            srv.stop()

    @staticmethod
    def _arch_src(app_tier_line, app_post="OUT >= 0"):
        return ("!AXIOM v0.1 @core\n"
                "?hole #h\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n"
                + app_tier_line +
                "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n"
                "@node #app\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n"
                + app_tier_line +
                "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: " + app_post + "\n"
                "  BODY:\n    %0 = HOLE #h [x]\n    RET %0\n")

    def test_swarm_receipt_runtime_architect_no_proved(self):
        rep = self._swarm_arch_run(self._arch_src("  TIER: RUNTIME_CHECKED\n"))
        self.assertTrue(rep.all_holes_resolved)
        self.assertFalse(rep.architect_proved)
        self.assertEqual(rep.architect_status, "RUNTIME_GUARDED")
        self.assertNotIn("PROVED", rep.receipt_text)
        self.assertIn("ARCHITECT_SPEC: RUNTIME_GUARDED", rep.receipt_text)

    def test_swarm_receipt_fuzz_architect_no_proved(self):
        rep = self._swarm_arch_run(self._arch_src(
            "  TIER: FUZZ_BOUNDED\n", app_post="OUT >= -1000000 AND OUT <= 2000000"))
        self.assertTrue(rep.all_holes_resolved)
        self.assertFalse(rep.architect_proved)
        self.assertEqual(rep.architect_status, "VERIFIED_FUZZ_BOUNDED")
        self.assertNotIn("PROVED", rep.receipt_text)

    def test_swarm_receipt_smt_architect_keeps_proved_label(self):
        rep = self._swarm_arch_run(self._arch_src(""))
        self.assertTrue(rep.all_holes_resolved)
        self.assertTrue(rep.architect_proved)
        self.assertEqual(rep.architect_status, "PROVED")
        self.assertIn("PROVED_MODULAR_ASSUME_GUARANTEE", rep.receipt_text)

    # ---- BF26-03: non-node upsert is neutral, never formal -----------------
    def test_graph_upsert_non_node_neutral_status(self):
        from axiomc.graph_workspace import AxiomGraphWorkspace
        ws = AxiomGraphWorkspace("bf03", profile="@core", policy=None)
        opened = ws.load_program(SMT_OK)
        self.assertEqual(opened["status"], "OPEN_PROVED")
        r_type = ws.upsert("@type #Unrelated\n  BASE: Int64\n  RULE: self >= 0\n")
        self.assertEqual(r_type.status, "APPLIED_VALIDATED")
        self.assertEqual(r_type.assurance_kind, "")
        self.assertEqual(r_type.reverified_nodes, [])
        r_cap = ws.upsert("@type #Other\n  BASE: Int64\n  RULE: self <= 100\n")
        self.assertEqual(r_cap.status, "APPLIED_VALIDATED")
        self.assertEqual(r_cap.assurance_kind, "")

    def test_graph_upsert_non_node_reverifying_dependent_not_proved(self):
        from axiomc.graph_workspace import AxiomGraphWorkspace
        src = ("!AXIOM v0.1 @core\n@type #T\n  BASE: Int64\n  RULE: self >= 0\n"
               "@node #n\n  IN: [x: #T]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n"
               "  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n"
               "  BODY:\n    %0 = VAL x\n    RET %0\n")
        ws = AxiomGraphWorkspace("bf03b", profile="@core", policy=None)
        opened = ws.load_program(src)
        self.assertEqual(opened["status"], "OPEN_RUNTIME_GUARDED")
        r = ws.upsert("@type #T\n  BASE: Int64\n  RULE: self >= -5\n")
        self.assertEqual(r.status, "APPLIED_VALIDATED")
        self.assertNotIn("PROVED", r.status)

    # ---- Pending branches (Luna matrix) --------------------------------------
    def test_exporter_empty_creates_no_false_proof(self):
        import axiomc.mcp_server as mcp_mod
        import axiomc.smt_verifier as smt_mod
        from types import SimpleNamespace
        orig_verify = mcp_mod.verify_program_smt
        orig_export = smt_mod.export_smtlib2
        fake = SimpleNamespace(status="PROVED", node_name="#s", node_hash="#h3_x",
                               proof_tier="SMT_PROVED", engine="Z3-QF_BV",
                               obligations_checked=1, tests_passed=0, delta_report=None,
                               properties_checked=1, properties_instrumented=1,
                               samples_checked=0, smtlib2_script="")
        mcp_mod.verify_program_smt = lambda prog: [fake]
        smt_mod.export_smtlib2 = lambda *a, **k: ""
        try:
            srv2 = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_exp"), policy=None)
            out = self._check(SMT_OK, srv=srv2)
        finally:
            mcp_mod.verify_program_smt = orig_verify
            smt_mod.export_smtlib2 = orig_export
        self.assertEqual(out["proofs"], [])
        for art in out.get("verification_artifacts") or []:
            self.assertFalse(art["proved"])

    def test_graph_commit_smt_false_refused_no_file(self):
        root = os.path.join(self.tmp, "wsroot2")
        os.makedirs(root)
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_gc"), workspace_root=root, policy=None)
        false_src = _node(post="OUT >= 100", pre="x >= 0 AND x <= 10")
        opened = self._call("axiom_graph_open", {"source": false_src}, srv=srv)
        self.assertEqual(opened["status"], "OPEN_WITH_ERRORS")
        committed = self._call("axiom_graph_commit",
                               {"workspace_id": opened["workspace_id"], "out_ax_path": "out.ax"}, srv=srv)
        self.assertEqual(committed["status"], "REJECTED_UNPROVED")
        self.assertFalse(os.path.exists(os.path.join(root, "out.ax")))

    def test_equiv_fuzz_no_property_refused_api_and_mcp(self):
        def pair(tier_line, post_line):
            return ("!AXIOM v0.1 @core\n"
                    "@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n" + post_line + "  BODY:\n    %0 = VAL x\n    RET %0\n"
                    "@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n" + post_line + "  BODY:\n    %0 = VAL x\n    RET %0\n")
        src = pair("  TIER: FUZZ_BOUNDED\n", "")
        er = verify_equivalence(parse_l1(src), "#a", "#b")
        self.assertEqual(er.status, "REJECTED")
        out = self._call("axiom_equiv", {"source": src, "node_a": "#a", "node_b": "#b"})
        self.assertEqual(out["status"], "REJECTED")

    def test_equiv_runtime_nodes_smt_proved_documented(self):
        def _strip_hdr(s):
            return s.split("\n", 1)[1]
        src_eq = _node(name="#a", tier="RUNTIME_CHECKED", post="OUT >= -1000 AND OUT <= 1000", pre="x >= -1000 AND x <= 1000") + \
                 _strip_hdr(_node(name="#b", tier="RUNTIME_CHECKED", post="OUT >= -1000 AND OUT <= 1000", pre="x >= -1000 AND x <= 1000"))
        er = verify_equivalence(parse_l1(src_eq), "#a", "#b")
        self.assertEqual(er.status, "EQUIV_PROVED")
        self.assertEqual(er.engine, "Z3-QF_BV")
        src_ne = _node(name="#a", tier="RUNTIME_CHECKED", post="OUT >= -1000 AND OUT <= 1000", pre="x >= -1000 AND x <= 1000") + \
                 _strip_hdr(_node(name="#b", tier="RUNTIME_CHECKED", post="OUT >= -1000 AND OUT <= 1000", pre="x >= -1000 AND x <= 1000",
                       body="%0 = ADD [x, 1]"))
        er2 = verify_equivalence(parse_l1(src_ne), "#a", "#b")
        self.assertEqual(er2.status, "NOT_EQUIVALENT")
        self.assertIsNotNone(er2.witness)

    def test_properties_counted_set_declared(self):
        # Declared counted sets (Phase 26): SMT/fuzz evaluate
        # POST + INV + OUT type rules; runtime compiles only POST
        # predicates as assertions (instrumented), checked stays 0 pre-run.
        def typed_out(tier_line):
            return ("!AXIOM v0.1 @core\n@type #NonNeg\n  BASE: Int64\n  RULE: self >= 0\n"
                    "@node #n\n  IN: [x: Int64]\n  OUT: #NonNeg\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n"
                    + tier_line +
                    "  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = VAL x\n    RET %0\n")
        r_smt = verify_program_smt(parse_l1(typed_out("")))[0]
        self.assertEqual(r_smt.status, "PROVED")
        self.assertEqual(r_smt.properties_checked, 2)  # POST + OUT type rule
        r_rt = verify_program_smt(parse_l1(typed_out("  TIER: RUNTIME_CHECKED\n")))[0]
        self.assertEqual(r_rt.status, "RUNTIME_CHECKED_ONLY")
        self.assertEqual(r_rt.properties_instrumented, 1)  # POST only, declared
        self.assertEqual(r_rt.properties_checked, 0)


if __name__ == "__main__":
    unittest.main()
