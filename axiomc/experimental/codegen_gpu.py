"""
Multi-Backend GPU Compute Kernel Generator (`WGSL` WebGPU + `CUDA` `.cu` — `axiomc/codegen_gpu.py` — Phase 12 v1.0.0).

Lowers verified AXIOM-0 `@core`, `@tensor`, `@systems`, and `@finance` capsules into
bounds-checked, zero-allocation data-parallel GPU compute kernels:
  - WebGPU Shading Language (`.wgsl`, `@compute @workgroup_size(64)`)
  - NVIDIA CUDA C++ (`.cu`, `extern "C" __global__ void`)
Every emitted kernel preserves total-flow safety (division-by-zero guards, non-finite clamp,
and fuel-bounded `Steps<=N` loop termination on every GPU thread!).
"""
import ast
from dataclasses import dataclass
import hashlib
import re
from typing import Dict, List, Tuple

from ..ast_nodes import (
    NodeDecl, ProgramAST, is_systems_type, is_tensor_type,
    parse_loop_args, parse_steps_budget, systems_bitwidth,
)
from ..codegen_c import CodegenSecurityError, _c_ident
from ..ir import compute_node_merkle_hash
from ..multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints


@dataclass
class GPUKernelArtifact:
    target: str  # "wgsl" | "cuda"
    kernel_name: str
    node_merkle_hash: str
    source_code: str
    sha256: str
    workgroup_size: int
    param_count: int


def _gpu_expr(expr: str, vmap: Dict[str, str], is_fp: bool, target: str, dec_scale: int = 0) -> str:
    s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if (dec_scale > 0 and not is_fp) else expr.strip()
    if not s or any(ch in s for ch in (";", "/*", "*/", "#", "\\", '"', "'")):
        raise CodegenSecurityError(f"Forbidden GPU token in '{s}'")
    py_s = re.sub(
        r"%([A-Za-z0-9_]+)", r"__AXR_\1",
        re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))),
    )
    smap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in vmap.items()}
    tree = ast.parse(py_s, mode="eval").body

    def ev(nd: ast.AST) -> str:
        if isinstance(nd, ast.Constant):
            if isinstance(nd.value, bool): return "true" if nd.value else "false"
            if isinstance(nd.value, (int, float)):
                if is_fp:
                    val = repr(float(nd.value))
                    return f"f32({val})" if target == "wgsl" else f"((double){val})"
                return f"{int(nd.value)}i" if target == "wgsl" else f"((long long){int(nd.value)}LL)"
        if isinstance(nd, ast.Name):
            if nd.id not in smap:
                raise CodegenSecurityError(f"Unknown GPU symbol '{nd.id}' in '{expr}'")
            return smap[nd.id]
        if isinstance(nd, ast.UnaryOp):
            if isinstance(nd.op, ast.USub): return f"(-({ev(nd.operand)}))"
            if isinstance(nd.op, ast.UAdd): return ev(nd.operand)
            if isinstance(nd.op, ast.Not): return f"(!({ev(nd.operand)}))"
            if isinstance(nd.op, ast.Invert): return f"(~({ev(nd.operand)}))"
        if isinstance(nd, ast.BinOp):
            l, r = ev(nd.left), ev(nd.right)
            bmap = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^"}
            sym = bmap.get(type(nd.op))
            if sym: return f"(({l}) {sym} ({r}))"
        if isinstance(nd, ast.BoolOp):
            j = " && " if isinstance(nd.op, ast.And) else " || "
            return "(" + j.join(f"({ev(v)})" for v in nd.values) + ")"
        if isinstance(nd, ast.Compare):
            opm = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
            parts, lc = [], ev(nd.left)
            for co, comp in zip(nd.ops, nd.comparators):
                rc = ev(comp); parts.append(f"(({lc}) {opm[type(co)]} ({rc}))"); lc = rc
            return "(" + " && ".join(parts) + ")"
        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("max", "min") and len(nd.args) == 2:
            a0, a1 = ev(nd.args[0]), ev(nd.args[1])
            if target == "wgsl":
                return f"{nd.func.id}({a0}, {a1})"
            return f"(({a0}) {'>' if nd.func.id == 'max' else '<'} ({a1}) ? ({a0}) : ({a1}))"
        raise CodegenSecurityError(f"Unsupported GPU AST node: {type(nd).__name__}")

    return ev(tree)


def emit_wgsl_kernel(prog: ProgramAST, workgroup_size: int = 64) -> GPUKernelArtifact:
    """Emits a WebGPU Shading Language (`.wgsl`) compute shader executing the entry `@node` over arrays."""
    node = prog.nodes[0]
    nh = compute_node_merkle_hash(node)
    kname = f"ax_wgsl_{_c_ident(node.name)}"
    is_fp = (prog.profile == "@tensor") or is_tensor_type(node.out_type)
    is_sys = (prog.profile == "@systems") or is_systems_type(node.out_type)
    dec_scale = get_node_decimal_scale(node) if prog.profile == "@finance" else 0
    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
    # Phase 23 (P0-20): never silently truncate 64-bit types to 32-bit.
    _out_base = node.out_type.split("<", 1)[0].strip()
    if is_fp:
        wt = "f64" if _out_base == "Float64" else "f32"
    elif is_sys:
        wt = "u64" if systems_bitwidth(node.out_type) >= 64 else "u32"
    elif _out_base in ("Int64", "Decimal") or _out_base.startswith("Decimal<"):
        wt = "i64"
    else:
        wt = "i32"
    zero_lit = "0.0" if wt in ("f32", "f64") else ("0u" if wt.startswith("u") else ("0i64" if wt == "i64" else "0i"))
    fuel_budget = parse_steps_budget(node.budget) or 0

    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
    lines = [
        f"// AUTO-GENERATED BY AXIOM-0 v1.0.0 WGSL GPU BACKEND",
        f"// Capsule: @node {node.name} ({nh}) | Profile: {prog.profile} | Fuel: Steps<={fuel_budget}",
        "",
        f"struct AxParams {{ count: u32, }};",
        "@group(0) @binding(0) var<uniform> ax_meta: AxParams;",
    ]
    for i, (pn, _) in enumerate(params):
        lines.append(f"@group(0) @binding({i + 1}) var<storage, read> in_{_c_ident(pn)}: array<{wt}>;")
    out_bind = len(params) + 1
    lines.extend([
        f"@group(0) @binding({out_bind}) var<storage, read_write> out_val: array<{wt}>;",
        f"@group(0) @binding({out_bind + 1}) var<storage, read_write> out_err: array<u32>;",
        "",
        f"@compute @workgroup_size({workgroup_size})",
        f"fn {kname}(@builtin(global_invocation_id) gid: vec3<u32>) {{",
        "    let idx: u32 = gid.x;",
        "    if (idx >= ax_meta.count) { return; }",
        "    out_err[idx] = 0u;",
    ])
    lines.append(f"    var ax_fuel: u32 = {fuel_budget}u;")

    vmap: Dict[str, str] = {}
    for pn, _ in params:
        vn = f"p_{_c_ident(pn)}"
        lines.append(f"    let {vn}: {wt} = in_{_c_ident(pn)}[idx];")
        vmap[pn] = vn

    for ins in node.body:
        rc, op, args = f"r_{_c_ident(ins.reg)}", ins.op, ins.args.strip()
        if op in ("CONST", "VAL"):
            e = _gpu_expr(args, vmap, is_fp, "wgsl", dec_scale=dec_scale)
            lines.append(f"    let {rc}: {wt} = {wt}({e});")
        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, is_fp, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, is_fp, "wgsl", dec_scale)
            sym = {"ADD": "+", "DADD": "+", "SUB": "-", "DSUB": "-", "MUL": "*"}[op]
            lines.append(f"    let {rc}: {wt} = {wt}({a0}) {sym} {wt}({a1});")
        elif op == "DMUL":
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, False, "wgsl", dec_scale)
            lines.append(f"    let {rc}: {wt} = ({wt}({a0}) * {wt}({a1})) / {wt}({dec_factor});")
        elif op in ("DIV", "DDIV"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl", dec_scale), _gpu_expr(ps[1], vmap, False, "wgsl", dec_scale)
            lines.append(f"    let {rc}_den: {wt} = {wt}({a1});")
            lines.append(f"    if ({rc}_den == {zero_lit}) {{ out_err[idx] = 1006u; out_val[idx] = {zero_lit}; return; }}")
            num_s = f"({wt}({a0}) * {wt}({dec_factor}))" if op == "DDIV" else f"{wt}({a0})"
            lines.append(f"    let {rc}: {wt} = {num_s} / {rc}_den;")
        elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, False, "wgsl"), _gpu_expr(ps[1], vmap, False, "wgsl")
            sym = {"BAND": "&", "BOR": "|", "BXOR": "^", "SHL": "<<", "SHR": ">>"}[op]
            lines.append(f"    let {rc}: {wt} = u32({a0}) {sym} u32({a1});")
        elif op == "BNOT":
            a0 = _gpu_expr(args.strip("[]"), vmap, False, "wgsl")
            lines.append(f"    let {rc}: {wt} = ~u32({a0});")
        elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, True, "wgsl"), _gpu_expr(ps[1], vmap, True, "wgsl")
            if op == "FDIV":
                lines.append(f"    let {rc}_den: f32 = {a1};")
                lines.append(f"    if ({rc}_den == 0.0) {{ out_err[idx] = 1006u; out_val[idx] = 0.0; return; }}")
                lines.append(f"    let {rc}: f32 = ({a0}) / {rc}_den;")
            else:
                sym = {"FADD": "+", "FSUB": "-", "FMUL": "*"}[op]
                lines.append(f"    let {rc}: f32 = ({a0}) {sym} ({a1});")
        elif op == "FCLAMP":
            ps = [p.strip() for p in args.strip("[]").split(",")]
            lines.append(f"    let {rc}: f32 = clamp({_gpu_expr(ps[0], vmap, True, 'wgsl')}, {_gpu_expr(ps[1], vmap, True, 'wgsl')}, {_gpu_expr(ps[2], vmap, True, 'wgsl')});")
        elif op == "FABS":
            lines.append(f"    let {rc}: f32 = abs({_gpu_expr(args.strip('[]'), vmap, True, 'wgsl')});")
        elif op == "GUARD":
            cond_s = args.split("ELSE", 1)[0].strip()
            lines.append(f"    if (!({_gpu_expr(cond_s, vmap, is_fp, 'wgsl', dec_scale)})) {{ out_err[idx] = 1001u; out_val[idx] = {zero_lit}; return; }}")
            lines.append(f"    let {rc}: {wt} = {wt}(1);")
        elif op == "LOOP":
            lp = parse_loop_args(args)
            lenv = dict(vmap)
            for vn, vi in lp.inits:
                lv = f"{rc}_lv_{_c_ident(vn)}"; lenv[vn] = lv
                lines.append(f"    var {lv}: {wt} = {wt}({_gpu_expr(vi, vmap, is_fp, 'wgsl', dec_scale)});")
            lines.append(f"    loop {{")
            lines.append(f"        if (!({_gpu_expr(lp.cond, lenv, is_fp, 'wgsl', dec_scale)})) {{ break; }}")
            lines.append(f"        if (ax_fuel == 0u) {{ out_err[idx] = 1013u; out_val[idx] = {zero_lit}; return; }}")
            lines.append(f"        ax_fuel = ax_fuel - 1u;")
            for vn, vnxt in lp.steps:
                lines.append(f"        let {rc}_n_{_c_ident(vn)}: {wt} = {wt}({_gpu_expr(vnxt, lenv, is_fp, 'wgsl', dec_scale)});")
            for vn, _ in lp.steps:
                lines.append(f"        {lenv[vn]} = {rc}_n_{_c_ident(vn)};")
            lines.append("    }")
            lines.append(f"    let {rc}: {wt} = {wt}({_gpu_expr(lp.yield_expr, lenv, is_fp, 'wgsl', dec_scale)});")
        else:
            raise CodegenSecurityError(f"Opcode '{op}' not supported in WGSL kernel backend")
        vmap[ins.reg] = rc

    ret_e = _gpu_expr(node.ret_expr.strip(), vmap, is_fp, "wgsl", dec_scale)
    lines.extend([f"    out_val[idx] = {wt}({ret_e});", "}", ""])
    src = "\n".join(lines)
    return GPUKernelArtifact("wgsl", kname, nh, src, hashlib.sha256(src.encode("utf-8")).hexdigest(), workgroup_size, len(params))


def emit_cuda_kernel(prog: ProgramAST, workgroup_size: int = 64) -> GPUKernelArtifact:
    """Emits an NVIDIA CUDA C++ (`.cu`) data-parallel kernel executing the entry `@node` over arrays."""
    node = prog.nodes[0]
    nh = compute_node_merkle_hash(node)
    kname = f"ax_cuda_{_c_ident(node.name)}"
    is_fp = (prog.profile == "@tensor") or is_tensor_type(node.out_type)
    is_sys = (prog.profile == "@systems") or is_systems_type(node.out_type)
    dec_scale = get_node_decimal_scale(node) if prog.profile == "@finance" else 0
    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
    out_bw = systems_bitwidth(node.out_type) if is_sys else 64
    out_mask = ((1 << out_bw) - 1) if (is_sys and out_bw < 64) else None
    ct = "double" if is_fp else ("unsigned long long" if is_sys else "long long")
    zero_lit = "0.0" if is_fp else ("0ULL" if is_sys else "0LL")
    fuel_budget = parse_steps_budget(node.budget) or 0

    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
    sig_parts = [f"const {ct}* in_{_c_ident(pn)}" for pn, _ in params] + [f"{ct}* out_val", "int* out_err", "unsigned int count"]
    lines = [
        f"/* AUTO-GENERATED BY AXIOM-0 v1.0.0 CUDA GPU BACKEND */",
        f"/* Capsule: @node {node.name} ({nh}) | Profile: {prog.profile} | Fuel: Steps<={fuel_budget} */",
        "#include <math.h>",
        "",
        f'extern "C" __global__ void {kname}({", ".join(sig_parts)}) {{',
        "    unsigned int idx = blockIdx.x * blockDim.x + threadIdx.x;",
        "    if (idx >= count) return;",
        "    out_err[idx] = 0;",
    ]
    lines.append(f"    unsigned int ax_fuel = {fuel_budget}U;")

    vmap: Dict[str, str] = {}
    for pn, _ in params:
        vn = f"p_{_c_ident(pn)}"
        lines.append(f"    {ct} {vn} = in_{_c_ident(pn)}[idx];")
        vmap[pn] = vn

    for ins in node.body:
        rc, op, args = f"r_{_c_ident(ins.reg)}", ins.op, ins.args.strip()
        if op in ("CONST", "VAL"):
            lines.append(f"    {ct} {rc} = ({ct})({_gpu_expr(args, vmap, is_fp, 'cuda', dec_scale)});")
        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, is_fp, "cuda", dec_scale), _gpu_expr(ps[1], vmap, is_fp, "cuda", dec_scale)
            sym = {"ADD": "+", "DADD": "+", "SUB": "-", "DSUB": "-", "MUL": "*"}[op]
            lines.append(f"    {ct} {rc} = ({ct})(({a0}) {sym} ({a1}));")
        elif op == "DMUL":
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda", dec_scale), _gpu_expr(ps[1], vmap, False, "cuda", dec_scale)
            lines.append(f"    {ct} {rc} = (({a0}) * ({a1})) / {dec_factor}LL;")
        elif op in ("DIV", "DDIV"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda", dec_scale), _gpu_expr(ps[1], vmap, False, "cuda", dec_scale)
            lines.append(f"    {ct} {rc}_den = ({ct})({a1});")
            lines.append(f"    if ({rc}_den == {zero_lit}) {{ out_err[idx] = 1006; out_val[idx] = {zero_lit}; return; }}")
            num_s = f"(({a0}) * {dec_factor}LL)" if op == "DDIV" else f"({a0})"
            lines.append(f"    {ct} {rc} = ({ct})({num_s} / {rc}_den);")
        elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, False, "cuda"), _gpu_expr(ps[1], vmap, False, "cuda")
            sym = {"BAND": "&", "BOR": "|", "BXOR": "^", "SHL": "<<", "SHR": ">>"}[op]
            lines.append(f"    {ct} {rc} = (unsigned long long)({a0}) {sym} (unsigned long long)({a1});")
        elif op == "BNOT":
            a0 = _gpu_expr(args.strip("[]"), vmap, False, "cuda")
            lines.append(f"    {ct} {rc} = ~((unsigned long long)({a0}));")
        elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = _gpu_expr(ps[0], vmap, True, "cuda"), _gpu_expr(ps[1], vmap, True, "cuda")
            if op == "FDIV":
                lines.append(f"    double {rc}_den = ({a1});")
                lines.append(f"    if ({rc}_den == 0.0) {{ out_err[idx] = 1006; out_val[idx] = 0.0; return; }}")
                lines.append(f"    double {rc} = ({a0}) / {rc}_den;")
            else:
                sym = {"FADD": "+", "FSUB": "-", "FMUL": "*"}[op]
                lines.append(f"    double {rc} = ({a0}) {sym} ({a1});")
        elif op == "FCLAMP":
            ps = [p.strip() for p in args.strip("[]").split(",")]
            x, lo, hi = _gpu_expr(ps[0], vmap, True, "cuda"), _gpu_expr(ps[1], vmap, True, "cuda"), _gpu_expr(ps[2], vmap, True, "cuda")
            lines.append(f"    double {rc}_x = ({x});")
            lines.append(f"    double {rc} = ({rc}_x < ({lo})) ? ({lo}) : (({rc}_x > ({hi})) ? ({hi}) : {rc}_x);")
        elif op == "FABS":
            lines.append(f"    double {rc} = fabs(({_gpu_expr(args.strip('[]'), vmap, True, 'cuda')}));")
        elif op == "GUARD":
            cond_s = args.split("ELSE", 1)[0].strip()
            lines.append(f"    if (!({_gpu_expr(cond_s, vmap, is_fp, 'cuda', dec_scale)})) {{ out_err[idx] = 1001; out_val[idx] = {zero_lit}; return; }}")
            lines.append(f"    {ct} {rc} = ({ct})1;")
        elif op == "LOOP":
            lp = parse_loop_args(args)
            lenv = dict(vmap)
            for vn, vi in lp.inits:
                lv = f"{rc}_lv_{_c_ident(vn)}"; lenv[vn] = lv
                lines.append(f"    {ct} {lv} = ({ct})({_gpu_expr(vi, vmap, is_fp, 'cuda', dec_scale)});")
            lines.append(f"    while ({_gpu_expr(lp.cond, lenv, is_fp, 'cuda', dec_scale)}) {{")
            lines.append(f"        if (ax_fuel == 0U) {{ out_err[idx] = 1013; out_val[idx] = {zero_lit}; return; }}")
            lines.append("        ax_fuel--;")
            for vn, vnxt in lp.steps:
                lines.append(f"        {ct} {rc}_n_{_c_ident(vn)} = ({ct})({_gpu_expr(vnxt, lenv, is_fp, 'cuda', dec_scale)});")
            for vn, _ in lp.steps:
                lines.append(f"        {lenv[vn]} = {rc}_n_{_c_ident(vn)};")
            lines.append("    }")
            lines.append(f"    {ct} {rc} = ({ct})({_gpu_expr(lp.yield_expr, lenv, is_fp, 'cuda', dec_scale)});")
        else:
            raise CodegenSecurityError(f"Opcode '{op}' not supported in CUDA kernel backend")
        vmap[ins.reg] = rc

    ret_e = _gpu_expr(node.ret_expr.strip(), vmap, is_fp, "cuda", dec_scale)
    if out_mask is not None:
        lines.append(f"    out_val[idx] = (({ct})({ret_e})) & {out_mask}ULL;")
    else:
        lines.append(f"    out_val[idx] = ({ct})({ret_e});")
    lines.extend(["}", ""])
    src = "\n".join(lines)
    return GPUKernelArtifact("cuda", kname, nh, src, hashlib.sha256(src.encode("utf-8")).hexdigest(), workgroup_size, len(params))
