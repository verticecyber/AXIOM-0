"""Global O(1) Content-Addressed Merkle Compilation Cache for AXIOM-0 v0.9.0."""
import ctypes
from dataclasses import dataclass
import hashlib, hmac, json, os, secrets, subprocess, tempfile, time
from typing import Any, Callable, Dict, List, Optional, Tuple
from .ast_nodes import ProgramAST, effective_domain, is_decimal_type, is_tensor_type
from .codegen_c import _c_ident, generate_c11_module
from .infer_bridge import AxiomInferRuntime, InferBackend
from .ir import compute_fill_merkle_hash, compute_node_merkle_hash
from .lexer_parser import parse_l1
from .multi_theory import decimal_literal_to_scaled_int, get_node_decimal_scale
from .resources import get_runtime_header_path
from .smt_verifier import is_accepted_verdict, verify_program_smt
from .policy import policy_hash, program_requires_policy
from .static_analyzer import analyze_program_static
from .telemetry import CAxRes, CAxStructOut, CAxTelemetry, C_CAP_FN, C_EXTERN_FN, C_EXTERN_STRUCT_FN, C_INFER_FN, format_axiom_telemetry, pack_f64_bits

def compute_program_merkle_key(prog: ProgramAST, rt_header_path: Optional[str] = None, force_cow: bool = False) -> str:
    resolved_rt = rt_header_path or get_runtime_header_path()
    hole_map = {h.name: h for h in prog.holes}
    parts = [f"AX_CACHE_V2000|{prog.version}|{prog.profile}|COW={int(force_cow)}"]
    for t in sorted(prog.types, key=lambda x: x.name): parts.append(f"TYPE:{t.name}|{t.base}|RULES:{';'.join(t.rules)}")
    for c in sorted(prog.caps, key=lambda x: x.name): parts.append(f"CAP:{c.name}|ALLOW:{','.join(sorted(c.allow))}|DENY:{','.join(sorted(c.deny))}")
    for e in sorted(prog.externs, key=lambda x: x.name): parts.append(f"EXT:{e.name}|CAP:{e.cap}|OP:{e.op}|ABI:{e.abi}|SYM:{e.symbol}|OUT:{e.out_type}")
    for inf in sorted(prog.infers, key=lambda x: x.name):
        ibud = ",".join(f"{k}{v}" for k, v in sorted(inf.budget.items()))
        parts.append(f"INF:{inf.name}|OUT:{inf.out_type}|CONF:{inf.min_conf}|MODEL:{inf.model_selector}|BUD:{ibud}|PROMPT:{inf.prompt}|VERIFY:{inf.verify}|FB:{inf.fallback}")
    for h in sorted(prog.holes, key=lambda x: x.name):
        hbud = ",".join(f"{k}{v}" for k, v in sorted(h.budget.items()))
        parts.append(f"HOLE:{h.name}|IN:{','.join(t for _, t in h.inputs)}|OUT:{h.out_type}|CAPS:{','.join(sorted(h.caps))}|BUD:{hbud}|TIER:{h.proof_tier}|SPEC:{';'.join(h.spec.pre)}|{';'.join(h.spec.post)}|{';'.join(h.spec.inv)}")
    for n in prog.nodes: parts.append(f"NODE:{compute_node_merkle_hash(n)}")
    for fl in sorted(prog.fills, key=lambda x: x.hole_name):
        parts.append(f"FILL:{compute_fill_merkle_hash(hole_map[fl.hole_name], fl)}" if fl.hole_name in hole_map else f"FILL_RAW:{fl.hole_name}:{';'.join(f'{i.reg}={i.op}({i.args})' for i in fl.body)}->{fl.ret_expr}")
    if os.path.exists(resolved_rt):
        with open(resolved_rt, "rb") as _rf:
            parts.append(f"RT:{hashlib.sha256(_rf.read()).hexdigest()[:12]}")
    return "ax_" + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]

@dataclass
class BuildArtifact:
    cache_key: str; so_path: str; c_path: str; cache_hit: bool; build_ms: float; node_hashes: Dict[str, str]; lib: ctypes.CDLL

class AxiomMerkleCache:
    def __init__(self, cache_dir: Optional[str] = None, rt_header_path: Optional[str] = None, force_cow: bool = False, policy=None, cap_handler=None, allow_mock_infer: bool = False):
        # Operator-supplied defaults (Phase 20 r2): explicit Architect
        # policy / host cap handler / mock opt-in for this cache instance.
        self.policy = policy
        self.cap_handler = cap_handler
        self.allow_mock_infer = allow_mock_infer
        self.cache_dir = cache_dir or os.path.join(tempfile.gettempdir(), "axiom_merkle_cache_v200")
        self.rt_header_path = rt_header_path or get_runtime_header_path()
        self.force_cow = force_cow
        os.makedirs(self.cache_dir, exist_ok=True)
        self._loaded_libs: Dict[str, Tuple[ctypes.CDLL, Dict[str, str], str, str]] = {}

    def _cache_secret(self) -> bytes:
        path = os.path.join(self.cache_dir, ".cache_secret")
        try:
            with open(path, "rb") as f:
                data = f.read()
            if len(data) >= 32:
                return data
        except OSError:
            pass
        data = secrets.token_bytes(32)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
        return data

    def _manifest_mac(self, ck, policy, so_path) -> str:
        with open(so_path, "rb") as f:
            so_sha = hashlib.sha256(f.read()).hexdigest()
        msg = f"{ck}|{policy_hash(policy)}|{so_sha}".encode("utf-8")
        return hmac.new(self._cache_secret(), msg, hashlib.sha256).hexdigest()

    def build_verified(self, src_or_ast, policy=None, audit_log=None) -> BuildArtifact:
        t0 = time.perf_counter()
        prog = parse_l1(src_or_ast) if isinstance(src_or_ast, str) else src_or_ast
        policy = policy if policy is not None else self.policy
        # Phase 20 r3: cache key binds the operator policy hash; a verdict
        # under one policy is never reused under another.
        ck = compute_program_merkle_key(prog, self.rt_header_path, force_cow=self.force_cow) + "_" + policy_hash(policy)[:12]
        nh = {n.name: compute_node_merkle_hash(n) for n in prog.nodes}
        so_p, c_p, man_p = os.path.join(self.cache_dir, f"{ck}.so"), os.path.join(self.cache_dir, f"{ck}.c"), os.path.join(self.cache_dir, f"{ck}.json")
        if policy is None and program_requires_policy(prog):
            raise ValueError("Architect policy required: program declares @cap/GATE declassification (fail-closed, no self-granting)")
        # Phase 20 r3 latency: cache hit (same source key + same policy
        # hash) does NOT re-run static analysis. Analysis runs exactly
        # once, on the miss path below, before SMT/codegen.
        if ck in self._loaded_libs:
            lib, _, cp, sp = self._loaded_libs[ck]
            return BuildArtifact(ck, sp, cp, True, (time.perf_counter() - t0) * 1000.0, nh, lib)
        if os.path.exists(so_p) and os.path.exists(man_p):
            try:
                with open(man_p, encoding="utf-8") as _mf:
                    _man = json.load(_mf)
            except Exception:
                _man = {}
            if (_man.get("cache_key") == ck and _man.get("policy_hash") == policy_hash(policy)
                    and hmac.compare_digest(str(_man.get("mac", "")), self._manifest_mac(ck, policy, so_p))):
                lib = ctypes.CDLL(os.path.abspath(so_p)); self._loaded_libs[ck] = (lib, nh, c_p, so_p)
                return BuildArtifact(ck, so_p, c_p, True, (time.perf_counter() - t0) * 1000.0, nh, lib)
        st_errs = analyze_program_static(prog, policy=policy, audit_log=audit_log)
        if st_errs: raise ValueError("\n".join(st_errs))
        for sr in verify_program_smt(prog):
            if not is_accepted_verdict(sr.status): raise ValueError(sr.delta_report or f"SMT Proof Failed for {sr.node_name} ({sr.status})")
        with open(c_p, "w", encoding="utf-8") as _cf:
            _cf.write(generate_c11_module(prog, runtime_header=self.rt_header_path, force_cow=self.force_cow))
        tmp_so = f"{so_p}.tmp.{os.getpid()}"
        subprocess.run(["gcc", "-std=c11", "-O3", "-march=native", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", f"-I{os.path.dirname(self.rt_header_path)}", "-I.", c_p, "-o", tmp_so, "-lm", "-pthread"], check=True, capture_output=True, text=True)
        os.replace(tmp_so, so_p)
        with open(man_p, "w", encoding="utf-8") as _mf:
            json.dump({"cache_key": ck, "nodes": nh, "policy_hash": policy_hash(policy), "mac": self._manifest_mac(ck, policy, so_p)}, _mf, indent=2)
        lib = ctypes.CDLL(os.path.abspath(so_p)); self._loaded_libs[ck] = (lib, nh, c_p, so_p)
        return BuildArtifact(ck, so_p, c_p, False, (time.perf_counter() - t0) * 1000.0, nh, lib)

    def invoke_node(self, src_or_ast, node_name=None, int_args=None, str_arg="", infer_backend=None, cap_handler=None, extern_handlers=None, raw_str_bytes=None, require_cap_handler=True, policy=None, audit_log=None, allow_mock_infer=False):
        prog = parse_l1(src_or_ast) if isinstance(src_or_ast, str) else src_or_ast
        policy = policy if policy is not None else self.policy
        cap_handler = cap_handler if cap_handler is not None else self.cap_handler
        allow_mock_infer = allow_mock_infer or self.allow_mock_infer
        art = self.build_verified(prog, policy=policy, audit_log=audit_log)
        tn = prog.nodes[0] if node_name is None else next(n for n in prog.nodes if n.name == node_name)
        fn = getattr(art.lib, f"ax_invoke_ext_{_c_ident(tn.name)}", None) or getattr(art.lib, f"ax_invoke_ext_h_{art.node_hashes[tn.name][3:]}")
        fn.argtypes = [ctypes.POINTER(ctypes.c_int64), ctypes.c_char_p, C_INFER_FN, C_CAP_FN, C_EXTERN_FN, ctypes.POINTER(CAxTelemetry)]
        fn.restype = CAxRes
        dec_scale = get_node_decimal_scale(tn) if effective_domain(tn, prog.profile) == "@finance" else 0
        raw_vals = list(int_args or [])
        packed_vals: List[int] = []
        scalar_types = [pt for _, pt in tn.inputs if "@cap" not in pt and "Str" not in pt and "List" not in pt and "Array" not in pt and pt.split("<", 1)[0].strip() != "Bytes"]
        for i, v in enumerate(raw_vals):
            pt = scalar_types[i] if i < len(scalar_types) else ""
            if is_tensor_type(pt) and isinstance(v, float):
                packed_vals.append(pack_f64_bits(v))
            elif is_decimal_type(pt) and isinstance(v, float):
                packed_vals.append(decimal_literal_to_scaled_int(str(v), dec_scale))
            else:
                packed_vals.append(int(v))
        c_ints = (ctypes.c_int64 * max(1, len(packed_vals)))(*(packed_vals if packed_vals else [0]))
        c_str = raw_str_bytes if raw_str_bytes is not None else str_arg.encode("utf-8")
        inf_rt = AxiomInferRuntime(prog.infers, backend=infer_backend, type_map={t.name: t for t in prog.types}, allow_mock=allow_mock_infer)
        # Phase 20 r2 / P1-11: no explicit host handler => NULL callback =>
        # generated C returns AX_ERR_CAP_DENIED (1007). No identity default.
        c_cap_cb = C_CAP_FN(cap_handler) if cap_handler else C_CAP_FN(0)
        ext_by_id = {idx: e for idx, e in enumerate(prog.externs)}
        ext_map = extern_handlers or {}

        def _ext_trampoline(ext_id, a0, a1, a2, status_ptr):
            decl = ext_by_id.get(ext_id)
            if decl is None:
                status_ptr[0] = 1012
                return 0
            handler = ext_map.get(decl.name) or ext_map.get(decl.symbol)
            if handler is None:
                status_ptr[0] = 1012
                return 0
            try:
                argc = len(decl.inputs)
                argv = [a0, a1, a2][:argc]
                out_v = int(handler(*argv))
                status_ptr[0] = 0
                return out_v
            except Exception:
                status_ptr[0] = 1012
                return 0

        c_ext_cb = C_EXTERN_FN(_ext_trampoline) if extern_handlers is not None else C_EXTERN_FN(0)
        tel = CAxTelemetry()
        res = fn(c_ints, c_str, inf_rt.c_callback, c_cap_cb, c_ext_cb, ctypes.byref(tel))
        return res, tel, art, format_axiom_telemetry(tn.name, art.node_hashes[tn.name], res, tel, art.cache_hit)

    def invoke_node_structured(self, src_or_ast, node_name=None, int_args=None, str_arg="", infer_backend=None, cap_handler=None, extern_handlers=None, raw_str_bytes=None, require_cap_handler=True, policy=None, audit_log=None, allow_mock_infer=False):
        """Phase 13: Invokes a verified native C11 capsule and decodes structured Arena return values (Record/List/Str/Bytes/Map)."""
        prog = parse_l1(src_or_ast) if isinstance(src_or_ast, str) else src_or_ast
        policy = policy if policy is not None else self.policy
        cap_handler = cap_handler if cap_handler is not None else self.cap_handler
        allow_mock_infer = allow_mock_infer or self.allow_mock_infer
        art = self.build_verified(prog, policy=policy, audit_log=audit_log)
        tn = prog.nodes[0] if node_name is None else next(n for n in prog.nodes if n.name == node_name)
        fn = getattr(art.lib, f"ax_invoke_data_{_c_ident(tn.name)}")
        fn.argtypes = [ctypes.POINTER(ctypes.c_int64), ctypes.c_char_p, C_INFER_FN, C_CAP_FN, C_EXTERN_FN, C_EXTERN_STRUCT_FN, ctypes.POINTER(CAxStructOut), ctypes.POINTER(CAxTelemetry)]
        fn.restype = CAxRes
        raw_vals = list(int_args or [])
        c_ints = (ctypes.c_int64 * max(1, len(raw_vals)))(*([int(v) for v in raw_vals] if raw_vals else [0]))
        c_str = raw_str_bytes if raw_str_bytes is not None else str_arg.encode("utf-8")
        inf_rt = AxiomInferRuntime(prog.infers, backend=infer_backend, type_map={t.name: t for t in prog.types}, allow_mock=allow_mock_infer)
        # Phase 20 r2 / P1-11: no explicit host handler => NULL callback =>
        # generated C returns AX_ERR_CAP_DENIED (1007). No identity default.
        c_cap_cb = C_CAP_FN(cap_handler) if cap_handler else C_CAP_FN(0)
        ext_by_id = {idx: e for idx, e in enumerate(prog.externs)}
        ext_map = extern_handlers or {}
        def _ext_t(ext_id, a0, a1, a2, status_ptr):
            decl = ext_by_id.get(ext_id)
            if decl is None: status_ptr[0] = 1012; return 0
            h = ext_map.get(decl.name) or ext_map.get(decl.symbol)
            if h is None: status_ptr[0] = 1012; return 0
            try: status_ptr[0] = 0; return int(h(*[a0, a1, a2][:len(decl.inputs)]))
            except Exception: status_ptr[0] = 1012; return 0
        c_ext_cb = C_EXTERN_FN(_ext_t) if extern_handlers is not None else C_EXTERN_FN(0)
        sout = CAxStructOut()
        tel = CAxTelemetry()
        res = fn(c_ints, c_str, inf_rt.c_callback, c_cap_cb, c_ext_cb, C_EXTERN_STRUCT_FN(0), ctypes.byref(sout), ctypes.byref(tel))
        decoded = None
        if res.tag == 0:
            if sout.kind == 2: decoded = sout.str_buf[:sout.str_len].decode("utf-8", errors="replace")
            elif sout.kind == 3: decoded = bytes(sout.str_buf[:sout.str_len])
            elif sout.kind == 6: decoded = [int(sout.fields[i]) for i in range(sout.count)]
            elif sout.kind == 7: decoded = {int(sout.fields[i*2]): int(sout.fields[i*2+1]) for i in range(sout.count)}
            elif sout.kind == 4:
                decoded = {"fields": [int(sout.fields[i]) for i in range(sout.count)]}
                if sout.str_len > 0:
                    decoded["str"] = sout.str_buf[:sout.str_len].decode("utf-8", errors="replace")
            else:
                decoded = int(res.val)
        return res, decoded, tel, art, format_axiom_telemetry(tn.name, art.node_hashes[tn.name], res, tel, art.cache_hit)
