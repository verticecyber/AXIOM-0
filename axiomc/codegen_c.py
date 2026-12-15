"""C11 / SIMD Zero-GC Native Code Generator for AXIOM-0 v0.9.0 (Multi-Theory Numeric & Fuel-Bounded Loops)."""
import ast, re
from typing import Dict, List, Optional
from .tiers import DeclaredTier
from .ast_nodes import (
    Instruction, ProgramAST, TypeDecl,
    effective_domain, is_decimal_type, is_systems_type, is_tensor_type,
    parse_loop_args, parse_persist_budget_bytes, parse_steps_budget, parse_tasks_budget, systems_bitwidth,
)
from .ir import compute_node_merkle_hash
from .multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints
from .static_analyzer import parse_match_arms

class CodegenSecurityError(ValueError): pass

def _c_ident(raw: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_]", "_", raw.lstrip("#?%@"))
    return ("id_" + safe) if (not safe or safe[0].isdigit()) else safe

def _sanitize_comment(text: str) -> str:
    return text.replace("/*", "").replace("*/", "").replace("\n", " ").replace("\r", " ")

def parse_mem_budget_bytes(budget: Dict[str, str], default_bytes: int = 65536) -> int:
    m = re.search(r"([0-9]+)\s*(MB|KB|B)?", budget.get("Mem", ""), re.IGNORECASE)
    if not m: return default_bytes
    val, unit = int(m.group(1)), (m.group(2) or "B").upper()
    return max(64, val * (1024 * 1024 if unit == "MB" else (1024 if unit == "KB" else 1)))

def compute_ssa_last_uses(body: List[Instruction], ret_expr: str) -> Dict[str, int]:
    last_use: Dict[str, int] = {}
    ident_re = re.compile(r"%[0-9A-Za-z_]+|[A-Za-z_][A-Za-z0-9_]*")
    for idx, ins in enumerate(body):
        for tok in ident_re.findall(ins.args): last_use[tok] = idx
    for tok in ident_re.findall(ret_expr): last_use[tok] = len(body)
    return last_use

def _compile_safe_c_expr(expr: str, reg_c_names: Dict[str, str], ovf_var: str = "ax_ovf", dec_scale: int = 0) -> str:
    s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if dec_scale > 0 else expr.strip()
    if not s or any(ch in s for ch in (";", "/*", "*/", "#", "\\", '"', "'")):
        raise CodegenSecurityError(f"Forbidden C metacharacter in expression: '{s}'")
    py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXREG_\1", re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))))
    safe_map = {("__AXREG_" + k[1:] if k.startswith("%") else k): v for k, v in reg_c_names.items()}
    try: tree = ast.parse(py_s, mode="eval")
    except SyntaxError as exc: raise CodegenSecurityError(f"Invalid expression syntax '{s}': {exc}")

    def emit(node: ast.AST) -> str:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool): return "1LL" if node.value else "0LL"
            if isinstance(node.value, int):
                v = node.value
                if v == -(1 << 63): return "INT64_MIN"
                if v < -(1 << 63) or v > (1 << 63) - 1: raise CodegenSecurityError(f"Literal {v} out of Int64 range")
                return f"((int64_t){v}LL)"
            raise CodegenSecurityError(f"Disallowed literal type: {type(node.value)}")
        if isinstance(node, ast.Name):
            if node.id == "True": return "1LL"
            if node.id == "False": return "0LL"
            if node.id not in safe_map: raise CodegenSecurityError(f"Unauthorized symbol '{node.id}'")
            return safe_map[node.id]
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub): return f"ax_sneg_i64({emit(node.operand)}, &{ovf_var})"
            if isinstance(node.op, ast.UAdd): return emit(node.operand)
            if isinstance(node.op, ast.Not): return f"(!({emit(node.operand)}))"
            if isinstance(node.op, ast.Invert): return f"((int64_t)(~((uint64_t)({emit(node.operand)}))))"
            raise CodegenSecurityError(f"Disallowed unary op: {type(node.op)}")
        if isinstance(node, ast.BinOp):
            l_c, r_c = emit(node.left), emit(node.right)
            if isinstance(node.op, ast.Add): return f"ax_sadd_i64({l_c}, {r_c}, &{ovf_var})"
            if isinstance(node.op, ast.Sub): return f"ax_ssub_i64({l_c}, {r_c}, &{ovf_var})"
            if isinstance(node.op, ast.Mult): return f"ax_smul_i64({l_c}, {r_c}, &{ovf_var})"
            if isinstance(node.op, ast.BitAnd): return f"((int64_t)(((uint64_t)({l_c})) & ((uint64_t)({r_c}))))"
            if isinstance(node.op, ast.BitOr): return f"((int64_t)(((uint64_t)({l_c})) | ((uint64_t)({r_c}))))"
            if isinstance(node.op, ast.BitXor): return f"((int64_t)(((uint64_t)({l_c})) ^ ((uint64_t)({r_c}))))"
            raise CodegenSecurityError(f"Disallowed binary op: {type(node.op)}")
        if isinstance(node, ast.BoolOp):
            return "(" + (" && " if isinstance(node.op, ast.And) else " || ").join(f"({emit(v)})" for v in node.values) + ")"
        if isinstance(node, ast.Compare):
            op_map = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
            parts, lc = [], emit(node.left)
            for co, comp in zip(node.ops, node.comparators):
                sym = op_map.get(type(co))
                if not sym: raise CodegenSecurityError(f"Disallowed comparator: {type(co)}")
                rc = emit(comp); parts.append(f"(({lc}) {sym} ({rc}))"); lc = rc
            return "(" + " && ".join(parts) + ")"
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ("max", "min") or len(node.args) != 2 or node.keywords:
                raise CodegenSecurityError(f"Unauthorized function call in '{s}'")
            return f"{'ax_max_i64' if node.func.id == 'max' else 'ax_min_i64'}({emit(node.args[0])}, {emit(node.args[1])})"
        raise CodegenSecurityError(f"Disallowed AST node: {type(node).__name__}")
    return emit(tree.body)

def _compile_safe_c_float_expr(expr: str, reg_c_names: Dict[str, str]) -> str:
    s = expr.strip()
    if not s or any(ch in s for ch in (";", "/*", "*/", "#", "\\", '"', "'")):
        raise CodegenSecurityError(f"Forbidden C metacharacter in float expression: '{s}'")
    py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXREG_\1", re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))))
    safe_map = {("__AXREG_" + k[1:] if k.startswith("%") else k): v for k, v in reg_c_names.items()}
    try: tree = ast.parse(py_s, mode="eval")
    except SyntaxError as exc: raise CodegenSecurityError(f"Invalid float expression syntax '{s}': {exc}")

    def emit(node: ast.AST) -> str:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool): return "1.0" if node.value else "0.0"
            if isinstance(node.value, (int, float)): return f"((double){repr(float(node.value))})"
            raise CodegenSecurityError(f"Disallowed float literal: {type(node.value)}")
        if isinstance(node, ast.Name):
            if node.id not in safe_map: raise CodegenSecurityError(f"Unauthorized float symbol '{node.id}'")
            return safe_map[node.id]
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub): return f"(-({emit(node.operand)}))"
            if isinstance(node.op, ast.UAdd): return emit(node.operand)
            if isinstance(node.op, ast.Not): return f"(!({emit(node.operand)}))"
            raise CodegenSecurityError(f"Disallowed unary float op: {type(node.op)}")
        if isinstance(node, ast.BinOp):
            l_c, r_c = emit(node.left), emit(node.right)
            if isinstance(node.op, ast.Add): return f"(({l_c}) + ({r_c}))"
            if isinstance(node.op, ast.Sub): return f"(({l_c}) - ({r_c}))"
            if isinstance(node.op, ast.Mult): return f"(({l_c}) * ({r_c}))"
            raise CodegenSecurityError(f"Disallowed binary float op: {type(node.op)}")
        if isinstance(node, ast.BoolOp):
            return "(" + (" && " if isinstance(node.op, ast.And) else " || ").join(f"({emit(v)})" for v in node.values) + ")"
        if isinstance(node, ast.Compare):
            op_map = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
            parts, lc = [], emit(node.left)
            for co, comp in zip(node.ops, node.comparators):
                sym = op_map.get(type(co))
                if not sym: raise CodegenSecurityError(f"Disallowed float comparator: {type(co)}")
                rc = emit(comp); parts.append(f"(({lc}) {sym} ({rc}))"); lc = rc
            return "(" + " && ".join(parts) + ")"
        raise CodegenSecurityError(f"Disallowed float AST node: {type(node).__name__}")
    return emit(tree.body)

def _c_str_literal(raw_quoted: str) -> str:
    """Safely encodes a parsed quoted string literal as a C11 ax_str_t literal (0 injection!)."""
    s = raw_quoted.strip()
    if not (s.startswith('"') and s.endswith('"')):
        raise CodegenSecurityError(f"Expected quoted string literal, got '{raw_quoted}'")
    inner = s[1:-1]
    if any(ch in inner for ch in ('\\', '"', '\n', '\r', '\0')):
        raise CodegenSecurityError(f"Forbidden character in string literal: '{raw_quoted}'")
    raw_b = inner.encode("utf-8")
    return f'((ax_str_t){{ (const uint8_t*)"{inner}", {len(raw_b)}ULL }})'

def _c_field_type(ftype: str, type_map: Dict[str, TypeDecl]) -> str:
    bt = ftype.split("<Origin:", 1)[0].strip()
    bt0 = bt.split("<", 1)[0].strip()
    if bt0 == "Str": return "ax_str_t"
    if bt0 == "Bytes": return "ax_bytes_t"
    if bt0 in ("List", "Array", "Slice"): return "ax_i64_slice_t"
    if bt0 == "Map": return "ax_map_t"
    if bt0 in type_map and type_map[bt0].kind == "RECORD": return f"ax_rec_{_c_ident(bt0)}_t"
    if bt0 in type_map and type_map[bt0].kind in ("UNION", "ENUM"): return "ax_union_t"
    return "int64_t"

def _c_param_type(ptype: str, type_map: Dict[str, TypeDecl]) -> str:
    bt = ptype.split("<Origin:", 1)[0].strip()
    if is_tensor_type(bt): return "double"
    if bt == "Bytes": return "ax_bytes_t"
    bt0 = bt.split("<", 1)[0].strip()
    if "Str" in bt0: return "const char*"
    if "List" in bt0 or "Array" in bt0: return "ax_i64_slice_t"
    if bt0 == "Map": return "ax_map_t"
    if bt0 in type_map and type_map[bt0].kind == "RECORD": return f"ax_rec_{_c_ident(bt0)}_t"
    if bt0 in type_map and type_map[bt0].kind in ("UNION", "ENUM"): return "ax_union_t"
    return "int64_t"

def generate_c11_module(prog: ProgramAST, runtime_header: str = "runtime/axiom_rt.h", force_cow: bool = False) -> str:
    type_map = {t.name: t for t in prog.types}
    infer_ids = {d.name: idx for idx, d in enumerate(prog.infers)}
    infer_out_types = {d.name: d.out_type.split("<Origin:", 1)[0].strip() for d in prog.infers}
    extern_ids = {e.name: idx for idx, e in enumerate(prog.externs)}
    op_ids, op_ctr = {}, 1
    for c in prog.caps:
        for op_name in c.allow + c.deny:
            if op_name not in op_ids: op_ids[op_name] = op_ctr; op_ctr += 1
    hole_map, fill_map, node_map = {h.name: h for h in prog.holes}, {fl.hole_name: fl for fl in prog.fills}, {n.name: n for n in prog.nodes}
    lines = ["/* AUTO-GENERATED BY AXIOM-0 C11/SIMD BACKEND (v0.9.0) */", f'#include "{_sanitize_comment(runtime_header)}"', ""]
    # PHASE13_DATA_CODEGEN: emit typed Record structs (nested Records, Str, Bytes, Slice, Map, Union)
    for t in prog.types:
        tc = _c_ident(t.name)
        if t.kind == "RECORD":
            lines.append("typedef struct {")
            for fname, ftype in t.fields:
                lines.append(f"    {_c_field_type(ftype, type_map)} f_{_c_ident(fname)};")
            lines.extend([f"}} ax_rec_{tc}_t;", ""])
        elif t.kind in ("UNION", "ENUM"):
            lines.append("typedef enum {")
            for idx_v, (vname, _) in enumerate(t.variants): lines.append(f"    AX_TAG_{tc}_{_c_ident(vname)} = {idx_v},")
            lines.extend([f"}} ax_tag_{tc}_t;", ""])
    for node in prog.nodes:
        cp = ["ax_ctx_t* ctx"] + [f"{_c_param_type(pt, type_map)} p_{_c_ident(pn)}" for pn, pt in node.inputs if "@cap" not in pt]
        lines.append(f"ax_res_t ax_node_{_c_ident(node.name)}({', '.join(cp)});")
    if prog.nodes: lines.append("")
    # Emit POSIX pthread structured-concurrency trampolines for all SPAWN sites
    for _sn in prog.nodes:
        _snc = _c_ident(_sn.name)
        for _sidx, _sins in enumerate(_sn.body):
            if _sins.op == "SPAWN":
                _stgt = _sins.args.split()[0]
                if _stgt in node_map:
                    _callee = node_map[_stgt]
                    _cal_c = _c_ident(_callee.name)
                    _cal_arena = min(parse_mem_budget_bytes(_callee.budget, default_bytes=4096), 16384)
                    _cal_fuel = parse_steps_budget(_callee.budget) or 0
                    _cal_params = [(pn, pt) for pn, pt in _callee.inputs if "@cap" not in pt]
                    _fname = f"ax_spfrm_{_snc}_{_sidx}_t"
                    lines.append("typedef struct {")
                    lines.append(f"    AX_ALIGN64 uint8_t arena_buf[{_cal_arena}];")
                    lines.append("    ax_telemetry_t child_tel;")
                    lines.append("    ax_infer_fn_t infer_cb; ax_cap_fn_t cap_cb; ax_extern_fn_t extern_cb;")
                    for _pi, (_, _pt) in enumerate(_cal_params):
                        lines.append(f"    {_c_param_type(_pt, type_map)} a{_pi};")
                    lines.append("    ax_res_t res;")
                    lines.append(f"}} {_fname};")
                    lines.append(f"static void* ax_sptramp_{_snc}_{_sidx}(void* raw_p) {{")
                    lines.append(f"    {_fname}* f = ({_fname}*)raw_p;")
                    lines.append("    memset(&f->child_tel, 0, sizeof(f->child_tel));")
                    lines.append(f"    ax_arena_t a; ax_arena_init(&a, f->arena_buf, {_cal_arena}ULL, &f->child_tel);")
                    lines.append(f"    ax_ctx_t c = {{ &a, &f->child_tel, f->infer_cb, f->cap_cb, f->extern_cb, {_cal_fuel}ULL, NULL, NULL, NULL, NULL }};")
                    _cargs = ["&c"] + [f"f->a{_pi}" for _pi in range(len(_cal_params))]
                    lines.append(f"    f->res = ax_node_{_cal_c}({', '.join(_cargs)});")
                    lines.append("    return NULL;")
                    lines.append("}")
                    lines.append("")
    for h_name, h_decl in hole_map.items():
        if h_name in fill_map:
            fl = fill_map[h_name]
            c_params, reg_c, reg_types = ["ax_ctx_t* ctx"], {}, {}
            for pname, ptype in h_decl.inputs:
                cp = f"p_{_c_ident(pname)}"; reg_c[pname] = cp; reg_types[pname] = ptype.split("<Origin:", 1)[0].strip()
                c_params.append(f"{_c_param_type(ptype, type_map)} {cp}")
            lines.append(f"AX_INLINE ax_res_t ax_hole_{_c_ident(h_name)}({', '.join(c_params)}) {{")
            lines.append("    bool ax_ovf = false; (void)ax_ovf; (void)ctx;")
            for _hv in reg_c.values(): lines.append(f"    (void){_hv};")
            lines.extend(_emit_body_instructions(
                fl.body, fl.ret_expr, reg_c, reg_types, infer_ids, extern_ids, op_ids, type_map, node_map, infer_out_types,
                h_decl.spec.post if h_decl.proof_tier == DeclaredTier.RUNTIME_CHECKED else [], force_cow,
                profile=prog.profile, self_name=h_name, out_type=h_decl.out_type, dec_scale=0,
            ))
            lines.extend(["}", ""])
    _seen_h_wrappers = set()
    for node in prog.nodes:
        node_c, node_hash = _c_ident(node.name), compute_node_merkle_hash(node)
        arena_bytes = parse_mem_budget_bytes(node.budget, default_bytes=65536)
        fuel_budget = parse_steps_budget(node.budget) or 0
        node_eff_prof = effective_domain(node, prog.profile)
        dec_scale = get_node_decimal_scale(node) if node_eff_prof == "@finance" else 0
        c_params, reg_c, reg_types, str_params = ["ax_ctx_t* ctx"], {}, {}, []
        for pname, ptype in node.inputs:
            if "@cap" in ptype: continue
            cp = f"p_{_c_ident(pname)}"; reg_c[pname] = cp; reg_types[pname] = ptype.split("<Origin:", 1)[0].strip()
            c_params.append(f"{_c_param_type(ptype, type_map)} {cp}")
            if "Str" in ptype: str_params.append(cp)
        lines.append(f"/* Capsule {_sanitize_comment(node.name)} | Canonical Merkle ID: {node_hash} | Profile: {node_eff_prof} | Tier: {node.proof_tier} | Arena: {arena_bytes} B | Fuel: {fuel_budget} */")
        lines.append(f"ax_res_t ax_node_{node_c}({', '.join(c_params)}) {{")
        lines.append("    bool ax_ovf = false; (void)ax_ovf; (void)ctx;")
        _has_spawns = any(ins.op == "SPAWN" for ins in node.body)
        if _has_spawns:
            lines.append("    ax_task_t* ax_open_tasks[64]; size_t ax_open_task_cnt = 0; (void)ax_open_tasks; (void)ax_open_task_cnt;")
        for _v in reg_c.values(): lines.append(f"    (void){_v};")
        for pname, ptype in node.inputs:
            if is_systems_type(ptype) and ptype.split("<", 1)[0].strip() != "Bytes":
                bw = systems_bitwidth(ptype)
                cp = f"p_{_c_ident(pname)}"
                lines.append(f"    {cp} = (int64_t)(((uint64_t){cp}) & ax_bv_mask({bw}U));")
        for sp_c in str_params:
            lines.append(f"    ax_str_t {sp_c}_s = ax_str_from_cstr({sp_c}); (void){sp_c}_s;")
            lines.append(f"    if (AX_UNLIKELY(!ax_utf8_validate({sp_c}_s.ptr, {sp_c}_s.len))) {{ return ax_err(AX_TAG_REJECTED, AX_ERR_INVALID_UTF8, 0); }}")
        _body_lines = _emit_body_instructions(
            node.body, node.ret_expr, reg_c, reg_types, infer_ids, extern_ids, op_ids, type_map, node_map, infer_out_types,
            list(node.spec.post) if node.proof_tier == DeclaredTier.RUNTIME_CHECKED else [], force_cow,
            profile=node_eff_prof, self_name=node.name, out_type=node.out_type, dec_scale=dec_scale,
        )
        if _has_spawns:
            _body_lines = [
                ln.replace("return ", "for (size_t _ti = 0; _ti < ax_open_task_cnt; ++_ti) { ax_task_join_if_open(ax_open_tasks[_ti], ctx->telemetry); } return ")
                if "return " in ln else ln
                for ln in _body_lines
            ]
        lines.extend(_body_lines)
        lines.extend(["}", ""])
        call_args, int_idx = ["&ctx"], 0
        for pname, ptype in node.inputs:
            if "@cap" in ptype: continue
            bt = ptype.split("<Origin:", 1)[0].strip()
            bt0 = bt.split("<", 1)[0].strip()
            if "Str" in bt0: call_args.append('str_arg ? str_arg : ""')
            elif "List" in bt0 or "Array" in bt0: call_args.append("empty_slice")
            elif bt0 == "Bytes": call_args.append("empty_bytes")
            elif is_tensor_type(bt): call_args.append(f"ax_bits_to_f64(int_args[{int_idx}])"); int_idx += 1
            elif bt0 in type_map and type_map[bt0].kind in ("UNION", "ENUM"):
                call_args.append(f"(ax_union_t){{(int32_t)int_args[{int_idx}], 0, int_args[{int_idx + 1}]}}"); int_idx += 2
            else: call_args.append(f"int_args[{int_idx}]"); int_idx += 1
        persist_b = parse_persist_budget_bytes(node.budget) or 0
        persist_slots = max(0, persist_b // 8)
        persist_decl_lines = (
            [
                f"    static AX_ALIGN64 int64_t persist_slots_buf[{persist_slots}];",
                f"    ax_persist_region_t persist_reg = {{ persist_slots_buf, {persist_slots}ULL }};",
                "    ax_tx_log_t tx_log; memset(&tx_log, 0, sizeof(tx_log));",
                f"    ax_ctx_t ctx = {{ &arena, &local_tel, infer_cb, cap_cb, extern_cb, {fuel_budget}ULL, &persist_reg, &tx_log, out_struct, ext_struct_cb }};",
            ]
            if persist_slots > 0
            else [
                f"    ax_ctx_t ctx = {{ &arena, &local_tel, infer_cb, cap_cb, extern_cb, {fuel_budget}ULL, NULL, NULL, out_struct, ext_struct_cb }};",
            ]
        )
        tx_finalize_lines = (
            [
                "    if (res.tag == AX_TAG_OK) { ax_tx_commit(&persist_reg, &tx_log, &local_tel); } else { ax_tx_rollback(&tx_log, &local_tel); }",
            ]
            if persist_slots > 0
            else []
        )
        _h_lines = [] if node_hash in _seen_h_wrappers else [
            f"ax_res_t ax_invoke_ext_h_{node_hash[4:]}(const int64_t* int_args, const char* str_arg, ax_infer_fn_t infer_cb, ax_cap_fn_t cap_cb, ax_extern_fn_t extern_cb, ax_telemetry_t* out_tel) {{",
            f"    return ax_invoke_data_{node_c}(int_args, str_arg, infer_cb, cap_cb, extern_cb, NULL, NULL, out_tel);",
            "}",
        ]
        _seen_h_wrappers.add(node_hash)
        lines.extend([
            f"ax_res_t ax_invoke_data_{node_c}(const int64_t* int_args, const char* str_arg, ax_infer_fn_t infer_cb, ax_cap_fn_t cap_cb, ax_extern_fn_t extern_cb, ax_extern_struct_fn_t ext_struct_cb, ax_struct_out_t* out_struct, ax_telemetry_t* out_tel) {{",
            f"    static AX_ALIGN64 uint8_t arena_buf[{arena_bytes}];",
            "    ax_telemetry_t local_tel; memset(&local_tel, 0, sizeof(local_tel));",
            f"    local_tel.fuel_budget = {fuel_budget}ULL;",
            f"    ax_arena_t arena; ax_arena_init(&arena, arena_buf, {arena_bytes}ULL, &local_tel);",
        ] + persist_decl_lines + [
            "    ax_i64_slice_t empty_slice = { NULL, 0 }; (void)empty_slice;",
            "    ax_bytes_t empty_bytes = { NULL, 0 }; (void)empty_bytes; (void)int_args; (void)str_arg;",
            "    uint64_t t0 = ax_clock_ns();",
            f"    ax_res_t res = ax_node_{node_c}({', '.join(call_args)});",
        ] + tx_finalize_lines + [
            "    local_tel.elapsed_ns = ax_clock_ns() - t0;",
            "    ax_arena_reset(&arena);",
            "    if (out_tel) { *out_tel = local_tel; }",
            "    return res;",
            "}",
            f"ax_res_t ax_invoke_ext_{node_c}(const int64_t* int_args, const char* str_arg, ax_infer_fn_t infer_cb, ax_cap_fn_t cap_cb, ax_extern_fn_t extern_cb, ax_telemetry_t* out_tel) {{",
            f"    return ax_invoke_data_{node_c}(int_args, str_arg, infer_cb, cap_cb, extern_cb, NULL, NULL, out_tel);",
            "}",
            *_h_lines,
            f"ax_res_t ax_invoke_{node_c}(const int64_t* int_args, const char* str_arg, ax_infer_fn_t infer_cb, ax_cap_fn_t cap_cb, ax_telemetry_t* out_tel) {{",
            f"    return ax_invoke_ext_{node_c}(int_args, str_arg, infer_cb, cap_cb, NULL, out_tel);",
            "}", "",
        ])
    return "\n".join(lines)

def _emit_body_instructions(
    body, ret_expr, initial_regs, initial_types, infer_ids, extern_ids, op_ids, type_map, node_map, infer_out_types,
    runtime_post_checks, force_cow=False, profile="@core", self_name="", out_type="Int64", dec_scale=0,
) -> List[str]:
    out, reg_c, reg_types, owned_slices = [], dict(initial_regs), dict(initial_types), set()
    str_c_map = {k: f"{v}_s" for k, v in initial_regs.items() if "Str" in initial_types.get(k, "")}
    def _as_ax_str(tok: str) -> str:
        t = tok.strip()
        if t.startswith('"') and t.endswith('"'): return _c_str_literal(t)
        if t in str_c_map: return str_c_map[t]
        if t in reg_c and reg_types.get(t, "").startswith("Str"): return reg_c[t]
        raise CodegenSecurityError(f"Expected Str operand, got '{tok}'")
    last_uses = compute_ssa_last_uses(body, ret_expr)
    is_fp_node = (profile == "@tensor") or is_tensor_type(out_type)
    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
    out_bw = systems_bitwidth(out_type) if is_systems_type(out_type) else 64

    for idx, ins in enumerate(body):
        rc, op, args = f"r_{_c_ident(ins.reg)}", ins.op, ins.args.strip()
        if op in ("CONST", "VAL"):
            if args.startswith('"') and args.endswith('"'):
                out.append(f"    ax_str_t {rc} = {_c_str_literal(args)}; (void){rc};")
                reg_c[ins.reg] = rc; str_c_map[ins.reg] = rc; reg_types[ins.reg] = "Str"
            elif is_fp_node:
                vc = _compile_safe_c_float_expr(args, reg_c)
                out.append(f"    double {rc} = (double)({vc});")
                out.append(f"    if (AX_UNLIKELY(!isfinite({rc}))) {{ return ax_err(AX_TAG_ERR, AX_ERR_FLOAT_NONFINITE, 0); }}")
                out.append(f"    (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Float64"
            else:
                vc = _compile_safe_c_expr(args, reg_c, dec_scale=dec_scale)
                out.append(f"    int64_t {rc} = (int64_t)({vc});")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                if profile == "@systems":
                    out.append(f"    {rc} = (int64_t)(((uint64_t){rc}) & ax_bv_mask({out_bw}U));")
                out.append(f"    (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = out_type.split("<Origin:", 1)[0].strip() if profile in ("@systems", "@finance") else "Int64"
        elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2: raise CodegenSecurityError(f"{op} requires 2 operands")
            lhs_t = reg_types.get(parts[0], out_type)
            bw = systems_bitwidth(lhs_t) if is_systems_type(lhs_t) else out_bw
            ac, bc = _compile_safe_c_expr(parts[0], reg_c), _compile_safe_c_expr(parts[1], reg_c)
            if op in ("BAND", "BOR", "BXOR"):
                sym = {"BAND": "&", "BOR": "|", "BXOR": "^"}[op]
                out.append(f"    int64_t {rc} = (int64_t)((((uint64_t)({ac})) {sym} ((uint64_t)({bc}))) & ax_bv_mask({bw}U));")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            else:
                fn = "ax_bv_shl" if op == "SHL" else "ax_bv_shr"
                out.append(f"    bool {rc}_serr = false;")
                out.append(f"    int64_t {rc} = (int64_t){fn}((uint64_t)({ac}), (uint64_t)({bc}), {bw}U, &{rc}_serr);")
                out.append(f"    if (AX_UNLIKELY({rc}_serr || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_SHIFT_OOB, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = lhs_t if is_systems_type(lhs_t) else out_type
        elif op == "BNOT":
            inner = args.strip("[]").strip()
            lhs_t = reg_types.get(inner, out_type)
            bw = systems_bitwidth(lhs_t) if is_systems_type(lhs_t) else out_bw
            ac = _compile_safe_c_expr(inner, reg_c)
            out.append(f"    int64_t {rc} = (int64_t)((~((uint64_t)({ac}))) & ax_bv_mask({bw}U));")
            out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = lhs_t if is_systems_type(lhs_t) else out_type
        elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2: raise CodegenSecurityError(f"{op} requires 2 operands")
            ac, bc = _compile_safe_c_float_expr(parts[0], reg_c), _compile_safe_c_float_expr(parts[1], reg_c)
            out.append(f"    double {rc}_a = ({ac}), {rc}_b = ({bc});")
            if op == "FDIV":
                out.append(f"    if (AX_UNLIKELY({rc}_b == 0.0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_DIV_BY_ZERO, 0); }}")
                out.append(f"    double {rc} = {rc}_a / {rc}_b;")
            else:
                sym = {"FADD": "+", "FSUB": "-", "FMUL": "*"}[op]
                out.append(f"    double {rc} = {rc}_a {sym} {rc}_b;")
            out.append(f"    if (AX_UNLIKELY(!isfinite({rc}))) {{ return ax_err(AX_TAG_ERR, AX_ERR_FLOAT_NONFINITE, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Float64"
        elif op == "FCLAMP":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 3: raise CodegenSecurityError("FCLAMP requires 3 operands")
            xc, loc, hic = _compile_safe_c_float_expr(parts[0], reg_c), _compile_safe_c_float_expr(parts[1], reg_c), _compile_safe_c_float_expr(parts[2], reg_c)
            out.append(f"    double {rc} = ax_fclamp_f64(({xc}), ({loc}), ({hic}));")
            out.append(f"    if (AX_UNLIKELY(!isfinite({rc}))) {{ return ax_err(AX_TAG_ERR, AX_ERR_FLOAT_NONFINITE, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Float64"
        elif op == "FABS":
            ac = _compile_safe_c_float_expr(args.strip("[]").strip(), reg_c)
            out.append(f"    double {rc} = fabs(({ac}));")
            out.append(f"    if (AX_UNLIKELY(!isfinite({rc}))) {{ return ax_err(AX_TAG_ERR, AX_ERR_FLOAT_NONFINITE, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Float64"
        elif op in ("DADD", "DSUB", "DMUL", "DDIV"):
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2: raise CodegenSecurityError(f"{op} requires 2 operands")
            ac, bc = _compile_safe_c_expr(parts[0], reg_c, dec_scale=dec_scale), _compile_safe_c_expr(parts[1], reg_c, dec_scale=dec_scale)
            out.append(f"    int64_t {rc} = 0;")
            if op == "DADD":
                out.append(f"    if (AX_UNLIKELY(!ax_checked_add_i64({ac}, {bc}, &{rc}) || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }}")
            elif op == "DSUB":
                out.append(f"    if (AX_UNLIKELY(!ax_checked_sub_i64({ac}, {bc}, &{rc}) || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }}")
            elif op == "DMUL":
                out.append(f"    {rc} = ax_dec_mul_i64({ac}, {bc}, {dec_factor}LL, &ax_ovf);")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            else:
                out.append(f"    int32_t {rc}_de = ax_dec_div_i64({ac}, {bc}, {dec_factor}LL, &{rc});")
                out.append(f'    if (AX_UNLIKELY({rc}_de != AX_ERR_NONE || ax_ovf)) {{ int32_t _ec = ({rc}_de != AX_ERR_NONE ? {rc}_de : AX_ERR_ARITH_OVERFLOW); ax_record_trap(ctx->telemetry, (uint32_t)_ec, {idx}, "{ins.reg}", "DIV", (int64_t)({ac}), (int64_t)({bc}), 0); return ax_err(AX_TAG_ERR, _ec, 0); }}')
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = out_type.split("<Origin:", 1)[0].strip()
        elif op == "LOOP":
            lp = parse_loop_args(args)
            if lp is None: raise CodegenSecurityError(f"Malformed LOOP: '{args}'")
            loop_env = dict(reg_c)
            for vn, vinit in lp.inits:
                cv = f"{rc}_lv_{_c_ident(vn)}"
                loop_env[vn] = cv
                if is_fp_node:
                    out.append(f"    double {cv} = (double)({_compile_safe_c_float_expr(vinit, reg_c)});")
                else:
                    out.append(f"    int64_t {cv} = (int64_t)({_compile_safe_c_expr(vinit, reg_c, dec_scale=dec_scale)});")
                    out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            cond_c = _compile_safe_c_float_expr(lp.cond, loop_env) if is_fp_node else _compile_safe_c_expr(lp.cond, loop_env, dec_scale=dec_scale)
            out.append(f"    while ({cond_c}) {{")
            out.append(f'        if (AX_UNLIKELY(ctx->fuel_remaining == 0ULL)) {{ if (ctx->telemetry) ctx->telemetry->budget_traps++; ax_record_trap(ctx->telemetry, AX_ERR_FUEL_EXHAUSTED, {idx}, "{ins.reg}", "LOOP", (int64_t)(ctx->telemetry ? ctx->telemetry->steps_executed : 0ULL), (int64_t)(ctx->telemetry ? ctx->telemetry->fuel_budget : 0ULL), 0); return ax_err(AX_TAG_ERR, AX_ERR_FUEL_EXHAUSTED, 0); }}')
            out.append("        ctx->fuel_remaining--;")
            out.append("        if (ctx->telemetry) ctx->telemetry->steps_executed++;")
            nxt_names = []
            for vn, vnext in lp.steps:
                nv = f"{rc}_nxt_{_c_ident(vn)}"
                nxt_names.append((loop_env[vn], nv))
                if is_fp_node:
                    out.append(f"        double {nv} = (double)({_compile_safe_c_float_expr(vnext, loop_env)});")
                    out.append(f"        if (AX_UNLIKELY(!isfinite({nv}))) {{ return ax_err(AX_TAG_ERR, AX_ERR_FLOAT_NONFINITE, 0); }}")
                else:
                    out.append(f"        int64_t {nv} = (int64_t)({_compile_safe_c_expr(vnext, loop_env, dec_scale=dec_scale)});")
                    out.append("        if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            for cv, nv in nxt_names:
                out.append(f"        {cv} = {nv};")
            out.append("    }")
            if is_fp_node:
                yc = _compile_safe_c_float_expr(lp.yield_expr, loop_env)
                out.append(f"    double {rc} = (double)({yc}); (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Float64"
            else:
                yc = _compile_safe_c_expr(lp.yield_expr, loop_env, dec_scale=dec_scale)
                out.append(f"    int64_t {rc} = (int64_t)({yc});")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                if profile == "@systems":
                    out.append(f"    {rc} = (int64_t)(((uint64_t){rc}) & ax_bv_mask({out_bw}U));")
                out.append(f"    (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = out_type.split("<Origin:", 1)[0].strip() if profile in ("@systems", "@finance") else "Int64"
        elif op in ("ADD", "SUB", "MUL"):
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2: raise CodegenSecurityError(f"{op} requires 2 operands")
            ac, bc = _compile_safe_c_expr(parts[0], reg_c, dec_scale=dec_scale), _compile_safe_c_expr(parts[1], reg_c, dec_scale=dec_scale)
            if profile == "@systems":
                sym = {"ADD": "+", "SUB": "-", "MUL": "*"}[op]
                out.append(f"    int64_t {rc} = (int64_t)((((uint64_t)({ac})) {sym} ((uint64_t)({bc}))) & ax_bv_mask({out_bw}U));")
            else:
                fn = {"ADD": "ax_checked_add_i64", "SUB": "ax_checked_sub_i64", "MUL": "ax_checked_mul_i64"}[op]
                out.append(f"    int64_t {rc} = 0;")
                out.append(f'    if (AX_UNLIKELY(!{fn}({ac}, {bc}, &{rc}) || ax_ovf)) {{ ax_record_trap(ctx->telemetry, AX_ERR_ARITH_OVERFLOW, {idx}, "{ins.reg}", "{op}", (int64_t)({ac}), (int64_t)({bc}), 0); return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }}')
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = out_type if profile == "@systems" else "Int64"
        elif op == "DIV":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2: raise CodegenSecurityError("DIV requires 2 operands")
            ac, bc = _compile_safe_c_expr(parts[0], reg_c, dec_scale=dec_scale), _compile_safe_c_expr(parts[1], reg_c, dec_scale=dec_scale)
            out.append(f"    int64_t {rc} = 0;")
            out.append(f"    int32_t {rc}_de = ax_checked_div_i64({ac}, {bc}, &{rc});")
            out.append(f'    if (AX_UNLIKELY({rc}_de != AX_ERR_NONE || ax_ovf)) {{ int32_t _ec = ({rc}_de != AX_ERR_NONE ? {rc}_de : AX_ERR_ARITH_OVERFLOW); ax_record_trap(ctx->telemetry, (uint32_t)_ec, {idx}, "{ins.reg}", "DIV", (int64_t)({ac}), (int64_t)({bc}), 0); return ax_err(AX_TAG_ERR, _ec, 0); }}')
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op in ("EQ", "LT", "GT"):
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2: raise CodegenSecurityError(f"{op} requires 2 operands")
            ac, bc = _compile_safe_c_expr(parts[0], reg_c, dec_scale=dec_scale), _compile_safe_c_expr(parts[1], reg_c, dec_scale=dec_scale)
            sym = {"EQ": "==", "LT": "<", "GT": ">"}[op]
            out.append(f"    int64_t {rc} = (({ac}) {sym} ({bc})) ? 1LL : 0LL;")
            out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "CONSTRUCT":
            m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$", args)
            m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", args)
            m_fill = re.match(r"Fill\s*\[\s*([^,]+)\s*,\s*([^\]]+)\s*\]", args)
            if m_u:
                tname, vname = m_u.group(1), m_u.group(2)
                pay_c = _compile_safe_c_expr(m_u.group(3), reg_c) if (m_u.group(3) and m_u.group(3).strip()) else "0LL"
                out.append(f"    ax_union_t {rc} = {{ (int32_t)AX_TAG_{_c_ident(tname)}_{_c_ident(vname)}, 0, (int64_t)({pay_c}) }};")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                out.append(f"    (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = tname
            elif m_rec:
                tname, inner_f = m_rec.group(1), m_rec.group(2).strip()
                fmap_decl = dict(type_map[tname].fields) if tname in type_map else {}
                inits = []
                for kv in inner_f.split(","):
                    if ":" not in kv: continue
                    fn_k, fv_s = kv.split(":", 1); fn_k, fv_s = fn_k.strip(), fv_s.strip()
                    ft_decl = fmap_decl.get(fn_k, "Int64").split("<Origin:", 1)[0].strip()
                    ft0 = ft_decl.split("<", 1)[0].strip()
                    if ft0 == "Str":
                        inits.append(f".f_{_c_ident(fn_k)} = {_as_ax_str(fv_s)}")
                    elif ft0 in ("Bytes", "List", "Array", "Slice", "Map") or (ft0 in type_map and type_map[ft0].kind in ("RECORD", "UNION", "ENUM")):
                        inits.append(f".f_{_c_ident(fn_k)} = {reg_c[fv_s]}")
                    else:
                        inits.append(f".f_{_c_ident(fn_k)} = (int64_t)({_compile_safe_c_expr(fv_s, reg_c, dec_scale=dec_scale)})")
                out.append(f"    ax_rec_{_c_ident(tname)}_t {rc} = {{ {', '.join(inits)} }};")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                out.append(f"    (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = tname
            elif args.startswith("Map["):
                inner = args[args.find("[") + 1 : args.rfind("]")]
                pairs = [kv.strip() for kv in inner.split(",") if ":" in kv]
                out.append(f"    ax_map_t {rc} = ax_map_new(ctx->arena, {max(4, len(pairs) * 2)}ULL);")
                out.append(f"    if (AX_UNLIKELY(!{rc}.keys)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                out.append(f"    bool {rc}_mok = true;")
                for kv in pairs:
                    mk, mv = kv.split(":", 1)
                    out.append(f"    {rc} = ax_map_put_inplace(ctx->arena, {rc}, (int64_t)({_compile_safe_c_expr(mk.strip(), reg_c)}), (int64_t)({_compile_safe_c_expr(mv.strip(), reg_c)}), &{rc}_mok);")
                    out.append(f"    if (AX_UNLIKELY(!{rc}_mok || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Map"
            elif args.startswith("Bytes["):
                inner = args[args.find("[") + 1 : args.rfind("]")]
                elems = [e.strip() for e in inner.split(",") if e.strip()]
                out.append(f"    ax_bytes_t {rc} = ax_bytes_new(ctx->arena, {len(elems)}ULL);")
                out.append(f"    if (AX_UNLIKELY(!{rc}.data && {len(elems)}ULL > 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, {len(elems)}); }}")
                for ei, el in enumerate(elems):
                    out.append(f"    {rc}.data[{ei}] = (uint8_t)(((uint64_t)({_compile_safe_c_expr(el, reg_c)})) & 0xFFULL);")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Bytes"
            elif m_fill:
                lc, vc = _compile_safe_c_expr(m_fill.group(1), reg_c), _compile_safe_c_expr(m_fill.group(2), reg_c)
                out.append(f"    int64_t {rc}_len = (int64_t)({lc});")
                out.append(f"    if (AX_UNLIKELY(ax_ovf || {rc}_len < 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, {rc}_len); }}")
                out.append(f"    ax_i64_slice_t {rc} = ax_slice_new_i64(ctx->arena, {rc}_len);")
                out.append(f"    if (AX_UNLIKELY(!{rc}.data && {rc}_len > 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, {rc}_len); }}")
                out.append(f"    int64_t {rc}_fv = (int64_t)({vc});")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                out.append(f"    for (size_t _i = 0; _i < {rc}.len; ++_i) {{ {rc}.data[_i] = {rc}_fv; }}")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Slice"; owned_slices.add(ins.reg)
            else:
                inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else args
                elems = [e.strip() for e in inner.split(",") if e.strip()]
                out.append(f"    ax_i64_slice_t {rc} = ax_slice_new(ctx->arena, {len(elems)}ULL);")
                out.append(f"    if (AX_UNLIKELY(!{rc}.data && {len(elems)}ULL > 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, {len(elems)}); }}")
                for ei, el in enumerate(elems): out.append(f"    {rc}.data[{ei}] = (int64_t)({_compile_safe_c_expr(el, reg_c)});")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Slice"; owned_slices.add(ins.reg)
        elif op == "PROJECT":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2 or parts[0] not in reg_c: raise CodegenSecurityError(f"Invalid PROJECT: '{args}'")
            src_r, sc = parts[0], reg_c[parts[0]]; src_t = reg_types.get(src_r, "")
            if src_t == "Bytes":
                ic = _compile_safe_c_expr(parts[1], reg_c)
                out.append(f"    int64_t {rc}_idx = (int64_t)({ic});")
                out.append(f"    int64_t {rc} = ({rc}_idx >= 0 && (size_t){rc}_idx < {sc}.len && {sc}.data != NULL) ? (int64_t){sc}.data[(size_t){rc}_idx] : 0LL; (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "UInt8"
            elif src_t in type_map and type_map[src_t].kind == "RECORD":
                fmap_decl = dict(type_map[src_t].fields)
                ft_decl = fmap_decl.get(parts[1], "Int64").split("<Origin:", 1)[0].strip()
                ft0 = ft_decl.split("<", 1)[0].strip()
                c_ft = _c_field_type(ft_decl, type_map)
                out.append(f"    {c_ft} {rc} = {sc}.f_{_c_ident(parts[1])}; (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = ft0
                if ft0 == "Str": str_c_map[ins.reg] = rc
            else:
                ic = _compile_safe_c_expr(parts[1], reg_c)
                out.append(f"    int64_t {rc}_idx = (int64_t)({ic});")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                out.append(f"    int64_t {rc} = ({rc}_idx >= 0 && (size_t){rc}_idx < {sc}.len && {sc}.data != NULL) ? {sc}.data[(size_t){rc}_idx] : 0LL; (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "UPDATE_LINEAR":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 3 or parts[0] not in reg_c: raise CodegenSecurityError(f"Invalid UPDATE_LINEAR: '{args}'")
            src_reg, sc = parts[0], reg_c[parts[0]]; ic, vc = _compile_safe_c_expr(parts[1], reg_c), _compile_safe_c_expr(parts[2], reg_c)
            if reg_types.get(src_reg) == "Map":
                out.append(f"    bool {rc}_mok = true;")
                out.append(f"    ax_map_t {rc} = ax_map_put_inplace(ctx->arena, {sc}, (int64_t)({ic}), (int64_t)({vc}), &{rc}_mok);")
                out.append(f"    if (AX_UNLIKELY(!{rc}_mok || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Map"
            else:
                is_lu = (not force_cow) and (src_reg in owned_slices) and (last_uses.get(src_reg, len(body)) <= idx)
                if is_lu: out.append(f"    ax_i64_slice_t {rc} = ax_slice_update_inplace(ctx, {sc}, (int64_t)({ic}), (int64_t)({vc}));")
                else:
                    out.append(f"    ax_i64_slice_t {rc} = ax_slice_update_cow(ctx, {sc}, (int64_t)({ic}), (int64_t)({vc}));")
                    out.append(f"    if (AX_UNLIKELY(!{rc}.data && {sc}.len > 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Slice"; owned_slices.add(ins.reg)
        elif op in ("MAP", "PAR_MAP"):
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if not parts or parts[0] not in reg_c: raise CodegenSecurityError(f"Invalid {op}: '{args}'")
            src_reg, sc = parts[0], reg_c[parts[0]]
            can_ip = (not force_cow) and (src_reg in owned_slices) and (last_uses.get(src_reg, len(body)) <= idx)
            if len(parts) >= 2 and parts[1].startswith("#") and parts[1] in node_map:
                fn_c = f"ax_node_{_c_ident(parts[1])}"
                if can_ip:
                    out.append(f"    ax_i64_slice_t {rc} = {sc};")
                else:
                    out.append(f"    ax_i64_slice_t {rc} = ax_slice_new(ctx->arena, {sc}.len);")
                    out.append(f"    if (AX_UNLIKELY(!{rc}.data && {sc}.len > 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                out.append(f"    for (size_t _mi = 0; _mi < {sc}.len; ++_mi) {{")
                out.append(f"        ax_res_t _mr = {fn_c}(ctx, {sc}.data[_mi]);")
                out.append(f"        if (AX_UNLIKELY(_mr.tag != AX_TAG_OK)) {{ return _mr; }}")
                out.append(f"        {rc}.data[_mi] = _mr.val;")
                out.append("    }")
                out.append(f"    if (ctx->telemetry) {{ ctx->telemetry->{'fbip_inplace_hits' if can_ip else 'fbip_copy_fallbacks'}++; }}")
            else:
                scale_c = _compile_safe_c_expr(parts[1], reg_c) if len(parts) > 1 else "1LL"
                bias_c = _compile_safe_c_expr(parts[2], reg_c) if len(parts) > 2 else "0LL"
                out.append(f"    ax_i64_slice_t {rc} = ax_simd_map_affine_i64(ctx->arena, {sc}, {scale_c}, {bias_c}, {'true' if can_ip else 'false'}, &ax_ovf);")
                out.append(f"    if (AX_UNLIKELY(!{rc}.data && {sc}.len > 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                out.append(f"    if (ctx->telemetry) {{ ctx->telemetry->{'fbip_inplace_hits' if can_ip else 'fbip_copy_fallbacks'}++; }}")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Slice"; owned_slices.add(ins.reg)
        elif op == "FILTER":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2 or parts[0] not in reg_c: raise CodegenSecurityError(f"Invalid FILTER: '{args}'")
            sc = reg_c[parts[0]]
            if parts[1].startswith("#") and parts[1] in node_map:
                fn_c = f"ax_node_{_c_ident(parts[1])}"
                out.append(f"    ax_i64_slice_t {rc} = ax_slice_new(ctx->arena, {sc}.len);")
                out.append(f"    if (AX_UNLIKELY(!{rc}.data && {sc}.len > 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                out.append(f"    size_t {rc}_w = 0;")
                out.append(f"    for (size_t _fi = 0; _fi < {sc}.len; ++_fi) {{")
                out.append(f"        ax_res_t _fr = {fn_c}(ctx, {sc}.data[_fi]);")
                out.append(f"        if (AX_UNLIKELY(_fr.tag != AX_TAG_OK)) {{ return _fr; }}")
                out.append(f"        if (_fr.val != 0) {{ {rc}.data[{rc}_w++] = {sc}.data[_fi]; }}")
                out.append("    }")
                out.append(f"    {rc}.len = {rc}_w;")
            else:
                tc = _compile_safe_c_expr(parts[1], reg_c)
                out.append(f"    ax_i64_slice_t {rc} = ax_filter_gt_i64(ctx->arena, {sc}, {tc});")
                out.append(f"    if (AX_UNLIKELY(!{rc}.data && {sc}.len > 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Slice"; owned_slices.add(ins.reg)
        elif op == "FOLD":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if not parts or parts[0] not in reg_c: raise CodegenSecurityError(f"Invalid FOLD: '{args}'")
            sc = reg_c[parts[0]]; ic = _compile_safe_c_expr(parts[1], reg_c) if len(parts) > 1 else "0LL"
            if len(parts) >= 3 and parts[2].startswith("#") and parts[2] in node_map:
                fn_c = f"ax_node_{_c_ident(parts[2])}"
                out.append(f"    int64_t {rc} = (int64_t)({ic});")
                out.append(f"    for (size_t _ri = 0; _ri < {sc}.len; ++_ri) {{")
                out.append(f"        ax_res_t _rr = {fn_c}(ctx, {rc}, {sc}.data[_ri]);")
                out.append(f"        if (AX_UNLIKELY(_rr.tag != AX_TAG_OK)) {{ return _rr; }}")
                out.append(f"        {rc} = _rr.val;")
                out.append("    }")
            else:
                out.append(f"    int64_t {rc} = ax_simd_fold_sum_i64({sc}, {ic}, &ax_ovf);")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "LEN":
            tgt_l = args.strip("[]").strip()
            if tgt_l.startswith('"') and tgt_l.endswith('"'):
                out.append(f"    int64_t {rc} = (int64_t){len(tgt_l[1:-1].encode('utf-8'))}LL; (void){rc};")
            elif tgt_l in str_c_map:
                out.append(f"    int64_t {rc} = ax_str_len_i64({str_c_map[tgt_l]}); (void){rc};")
            else:
                out.append(f"    int64_t {rc} = (int64_t){reg_c[tgt_l]}.len; (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "SLICE":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            a0, s0, s1 = parts[0], _compile_safe_c_expr(parts[1], reg_c), _compile_safe_c_expr(parts[2], reg_c)
            if a0.startswith('"') or a0 in str_c_map or reg_types.get(a0, "").startswith("Str"):
                out.append(f"    bool {rc}_sok = true;")
                out.append(f"    ax_str_t {rc} = ax_str_slice_arena(ctx->arena, {_as_ax_str(a0)}, (int64_t)({s0}), (int64_t)({s1}), &{rc}_sok);")
                out.append(f"    if (AX_UNLIKELY(!{rc}_sok || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                reg_c[ins.reg] = rc; str_c_map[ins.reg] = rc; reg_types[ins.reg] = "Str"
            else:
                out.append(f"    bool {rc}_sok = true;")
                out.append(f"    ax_i64_slice_t {rc} = ax_slice_sub_arena(ctx->arena, {reg_c[a0]}, (int64_t)({s0}), (int64_t)({s1}), &{rc}_sok);")
                out.append(f"    if (AX_UNLIKELY(!{rc}_sok || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Slice"; owned_slices.add(ins.reg)
        elif op == "CONCAT":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            a0, a1 = parts[0], parts[1]
            if a0.startswith('"') or a0 in str_c_map or reg_types.get(a0, "").startswith("Str"):
                out.append(f"    bool {rc}_cok = true;")
                out.append(f"    ax_str_t {rc} = ax_str_concat_arena(ctx->arena, {_as_ax_str(a0)}, {_as_ax_str(a1)}, &{rc}_cok);")
                out.append(f"    if (AX_UNLIKELY(!{rc}_cok)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                reg_c[ins.reg] = rc; str_c_map[ins.reg] = rc; reg_types[ins.reg] = "Str"
            elif reg_types.get(a0) == "Bytes":
                out.append(f"    bool {rc}_cok = true;")
                out.append(f"    ax_bytes_t {rc} = ax_bytes_concat_arena(ctx->arena, {reg_c[a0]}, {reg_c[a1]}, &{rc}_cok);")
                out.append(f"    if (AX_UNLIKELY(!{rc}_cok)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Bytes"
            else:
                out.append(f"    bool {rc}_cok = true;")
                out.append(f"    ax_i64_slice_t {rc} = ax_slice_concat_arena(ctx->arena, {reg_c[a0]}, {reg_c[a1]}, &{rc}_cok);")
                out.append(f"    if (AX_UNLIKELY(!{rc}_cok)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Slice"; owned_slices.add(ins.reg)
        elif op == "FIND":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if reg_types.get(parts[0]) == "Map":
                kc = _compile_safe_c_expr(parts[1], reg_c)
                out.append(f"    int64_t {rc} = ax_map_find_i64({reg_c[parts[0]]}, (int64_t)({kc})); (void){rc};")
            else:
                out.append(f"    int64_t {rc} = ax_str_find_i64({_as_ax_str(parts[0])}, {_as_ax_str(parts[1])}); (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "PARSE_INT":
            a0 = args.strip("[]").strip()
            out.append(f"    ax_union_t {rc} = ax_str_parse_i64({_as_ax_str(a0)}); (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "__ParseResult"
        elif op == "BYTES_VIEW":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            a0 = parts[0]
            if a0.startswith('"') or a0 in str_c_map or reg_types.get(a0, "").startswith("Str"):
                out.append(f"    bool {rc}_bok = true;")
                out.append(f"    ax_bytes_t {rc}_full = ax_bytes_from_str(ctx->arena, {_as_ax_str(a0)}, &{rc}_bok);")
                out.append(f"    if (AX_UNLIKELY(!{rc}_bok)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
                if len(parts) >= 3:
                    out.append(f"    ax_bytes_t {rc} = ax_bytes_view({rc}_full, (int64_t)({_compile_safe_c_expr(parts[1], reg_c)}), (int64_t)({_compile_safe_c_expr(parts[2], reg_c)}));")
                else:
                    out.append(f"    ax_bytes_t {rc} = {rc}_full;")
            else:
                if len(parts) >= 3:
                    out.append(f"    ax_bytes_t {rc} = ax_bytes_view({reg_c[a0]}, (int64_t)({_compile_safe_c_expr(parts[1], reg_c)}), (int64_t)({_compile_safe_c_expr(parts[2], reg_c)}));")
                else:
                    out.append(f"    ax_bytes_t {rc} = {reg_c[a0]};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Bytes"
        elif op == "BV_TO_INT":
            vc = _compile_safe_c_expr(args.strip("[]").strip(), reg_c)
            out.append(f"    int64_t {rc} = (int64_t)({vc}); (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "INT_TO_DEC":
            parts_d = [p.strip() for p in args.strip("[]").split(",") if p.strip()]
            sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
            vc = _compile_safe_c_expr(parts_d[0], reg_c)
            out.append(f"    int64_t {rc} = ax_smul_i64((int64_t)({vc}), {10 ** sc_d}LL, &ax_ovf);")
            out.append(f'    if (AX_UNLIKELY(ax_ovf)) {{ ax_record_trap(ctx->telemetry, AX_ERR_ARITH_OVERFLOW, {idx}, "{ins.reg}", "INT_TO_DEC", (int64_t)({vc}), {10 ** sc_d}LL, 0); return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }}')
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = f"Decimal<{sc_d}>"
        elif op == "DEC_TO_FLOAT":
            parts_d = [p.strip() for p in args.strip("[]").split(",") if p.strip()]
            sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
            vc = _compile_safe_c_expr(parts_d[0], reg_c)
            out.append(f"    double {rc} = ((double)({vc})) / {float(10 ** sc_d)}; (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Float64"
        elif op == "STATE_DELTA":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            if len(parts) != 2: raise CodegenSecurityError("STATE_DELTA requires 2 operands")
            sc, dc = _compile_safe_c_expr(parts[0], reg_c, dec_scale=dec_scale), _compile_safe_c_expr(parts[1], reg_c, dec_scale=dec_scale)
            out.append(f"    int64_t {rc} = 0;")
            out.append(f"    if (AX_UNLIKELY(!ax_checked_add_i64({sc}, {dc}, &{rc}) || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "GUARD":
            if "ELSE" not in args: raise CodegenSecurityError("GUARD missing ELSE")
            cond_raw, else_raw = args.split("ELSE", 1)
            cc = _compile_safe_c_float_expr(cond_raw, reg_c) if is_fp_node else _compile_safe_c_expr(cond_raw, reg_c, dec_scale=dec_scale)
            out.append("    if (ctx->telemetry) { ctx->telemetry->guard_checks++; }")
            out.append(f"    bool {rc}_ok = ({cc});")
            out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            et = else_raw.strip()
            # Support base-case early `GUARD (n > 0) ELSE RET 0` returning OK value when not Err/Rejected!
            m_ok_ret = re.match(r"^RET\s+(.+)$", et)
            if m_ok_ret and not any(et.startswith(f"RET {kw}") for kw in ("Err", "Rejected", "Escalated")):
                rv_raw = m_ok_ret.group(1).strip()
                if is_fp_node:
                    rvc = _compile_safe_c_float_expr(rv_raw, reg_c)
                    out.append(f"    if (AX_UNLIKELY(!{rc}_ok)) {{ if (ctx->telemetry) {{ ctx->telemetry->guard_trips++; }} return ax_ok(ax_f64_to_bits((double)({rvc}))); }}")
                elif profile == "@core" and not self_name:
                    out.append(f'    if (AX_UNLIKELY(!{rc}_ok)) {{ if (ctx->telemetry) {{ ctx->telemetry->guard_trips++; }} ax_record_trap(ctx->telemetry, AX_ERR_GUARD_FAILED, {idx}, "{ins.reg}", "GUARD", 0, 0, {idx}); return ax_err(AX_TAG_REJECTED, AX_ERR_GUARD_FAILED, {idx}); }}')
                else:
                    # Preserve backward-compat for GUARD ELSE RET 0 returning REJECTED unless self-recursive base case!
                    has_self_rec = any(i2.op == "CALL" and i2.args.split()[0] == self_name for i2 in body)
                    if has_self_rec:
                        rvc = _compile_safe_c_expr(rv_raw, reg_c, dec_scale=dec_scale)
                        out.append(f"    if (AX_UNLIKELY(!{rc}_ok)) {{ if (ctx->telemetry) {{ ctx->telemetry->guard_trips++; }} return ax_ok((int64_t)({rvc})); }}")
                    else:
                        out.append(f'    if (AX_UNLIKELY(!{rc}_ok)) {{ if (ctx->telemetry) {{ ctx->telemetry->guard_trips++; }} ax_record_trap(ctx->telemetry, AX_ERR_GUARD_FAILED, {idx}, "{ins.reg}", "GUARD", 0, 0, {idx}); return ax_err(AX_TAG_REJECTED, AX_ERR_GUARD_FAILED, {idx}); }}')
            else:
                out.append(f'    if (AX_UNLIKELY(!{rc}_ok)) {{ if (ctx->telemetry) {{ ctx->telemetry->guard_trips++; }} ax_record_trap(ctx->telemetry, AX_ERR_GUARD_FAILED, {idx}, "{ins.reg}", "GUARD", 0, 0, {idx}); return ax_err(AX_TAG_REJECTED, AX_ERR_GUARD_FAILED, {idx}); }}')
            out.append(f"    int64_t {rc} = 1LL; (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "MATCH":
            tgt_r, arms = parse_match_arms(args); tgt_t = reg_types.get(tgt_r, ""); tc_val = reg_c[tgt_r]
            if arms and tgt_t == "__ParseResult":
                out.append(f"    int64_t {rc} = 0;")
                out.append(f"    switch ({tc_val}.tag) {{")
                for pat, bv, aexpr in arms:
                    ae = dict(reg_c)
                    if bv: ae[bv] = f"({tc_val}.payload)"
                    ec = _compile_safe_c_expr(aexpr, ae)
                    if pat == "Ok": out.append(f"        case 0: {rc} = (int64_t)({ec}); break;")
                    elif pat == "Err": out.append(f"        case 1: case 2: {rc} = (int64_t)({ec}); break;")
                    else: out.append(f"        default: {rc} = (int64_t)({ec}); break;")
                out.append("    }")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                out.append(f"    (void){rc};")
            elif arms and tgt_t in type_map and type_map[tgt_t].kind in ("UNION", "ENUM"):
                tc_name = _c_ident(tgt_t)
                out.append(f"    int64_t {rc} = 0;")
                out.append(f"    switch ({tc_val}.tag) {{")
                has_def = False
                for pat, bv, aexpr in arms:
                    ae = dict(reg_c)
                    if bv: ae[bv] = f"({tc_val}.payload)"
                    ec = _compile_safe_c_expr(aexpr, ae)
                    if pat == "_": has_def = True; out.append(f"        default: {rc} = (int64_t)({ec}); break;")
                    else: out.append(f"        case AX_TAG_{tc_name}_{_c_ident(pat)}: {rc} = (int64_t)({ec}); break;")
                if not has_def: out.append(f"        default: return ax_err(AX_TAG_ERR, AX_ERR_GUARD_FAILED, {tc_val}.tag);")
                out.append("    }")
                out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
                out.append(f"    (void){rc};")
            else: out.append(f"    int64_t {rc} = {_compile_safe_c_expr(tgt_r, reg_c)}; (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "INFER":
            inf_name = args.split()[0]
            inf_id = infer_ids.get(inf_name, 0)
            inf_ot = infer_out_types.get(inf_name, "Int64")
            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
            al = [x.strip() for x in inner.split(",") if x.strip()]
            if al and al[0] in str_c_map:
                str_c = f"(const char*)({str_c_map[al[0]]}.ptr)"
            else:
                str_c = reg_c.get(al[0], '""') if al else '""'
            aux_c = _compile_safe_c_expr(al[1], reg_c) if len(al) > 1 else "0LL"
            out.append("    if (ctx->telemetry) { ctx->telemetry->infer_calls++; }")
            out.append(f"    ax_infer_res_t {rc}_inf; memset(&{rc}_inf, 0, sizeof({rc}_inf)); {rc}_inf.status = AX_ERR_INFER_FALLBACK;")
            out.append(f"    if (ctx->infer_bridge) {{ ctx->infer_bridge({inf_id}, {str_c}, {aux_c}, &{rc}_inf); }}")
            reg_c[ins.reg] = f"{rc}_inf"
            reg_types[ins.reg] = f"InferRecord:{inf_ot}" if (inf_ot in type_map and type_map[inf_ot].kind == "RECORD") else "Infer"
        elif op == "GATE":
            src_reg = args.split()[0]
            if src_reg not in reg_c: raise CodegenSecurityError(f"GATE unknown reg '{src_reg}'")
            inf_c = reg_c[src_reg]
            ri = args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip().strip("()") if ("REQUIRE" in args and "ELSE" in args) else ""
            out.append("    if (ctx->telemetry) { ctx->telemetry->gate_checks++; }")
            src_rt = reg_types.get(src_reg, "")
            if src_rt.startswith("InferRecord:"):
                rec_tn = src_rt.split(":", 1)[1]
                td_rec = type_map[rec_tn]
                mc = re.search(r"Conf\s*>=\s*([0-9.]+)", args); min_bps = int(round(float(mc.group(1)) * 10000.0)) if mc else 9500
                out.append(f"    if (AX_UNLIKELY({inf_c}.status != 0 || {inf_c}.conf_bps < {min_bps})) {{ if (ctx->telemetry) {{ ctx->telemetry->gate_trips++; }} return ax_err(AX_TAG_REJECTED, AX_ERR_GATE_LOW_CONFIDENCE, {inf_c}.conf_bps); }}")
                ge = {**reg_c, "OUT": f"({inf_c}.fields[0])", "val": f"({inf_c}.fields[0])"}
                inits_ir = []
                for fi, (fn_k, ft_k) in enumerate(td_rec.fields):
                    ft0 = ft_k.split("<", 1)[0].strip()
                    if ft0 == "Str":
                        inits_ir.append(f".f_{_c_ident(fn_k)} = ax_str_from_cstr({inf_c}.str_buf)")
                    else:
                        ge[fn_k] = f"({inf_c}.fields[{fi}])"
                        inits_ir.append(f".f_{_c_ident(fn_k)} = {inf_c}.fields[{fi}]")
                ex = [_compile_safe_c_expr(a.strip(), ge) for a in re.split(r"\bAND\b", ri) if a.strip() and "Conf" not in a]
                for chk in ex:
                    out.append(f"    if (AX_UNLIKELY(!({chk}))) {{ if (ctx->telemetry) {{ ctx->telemetry->gate_trips++; }} return ax_err(AX_TAG_REJECTED, AX_ERR_GATE_VERIFY_FAILED, {inf_c}.fields[0]); }}")
                out.append(f"    ax_rec_{_c_ident(rec_tn)}_t {rc} = {{ {', '.join(inits_ir)} }}; (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = rec_tn
            elif src_rt == "Infer":
                mc = re.search(r"Conf\s*>=\s*([0-9.]+)", args); min_bps = int(round(float(mc.group(1)) * 10000.0)) if mc else 9500
                ge = {**reg_c, "OUT": f"({inf_c}.value)", "risk": f"({inf_c}.value)", "val": f"({inf_c}.value)"}
                ex = [_compile_safe_c_expr(a.strip(), ge) for a in re.split(r"\bAND\b", ri) if a.strip() and "Conf" not in a]
                out.append(f"    if (AX_UNLIKELY({inf_c}.status != 0 || {inf_c}.conf_bps < {min_bps})) {{ if (ctx->telemetry) {{ ctx->telemetry->gate_trips++; }} return ax_err(AX_TAG_REJECTED, AX_ERR_GATE_LOW_CONFIDENCE, {inf_c}.conf_bps); }}")
                for chk in ex:
                    out.append(f"    if (AX_UNLIKELY(!({chk}))) {{ if (ctx->telemetry) {{ ctx->telemetry->gate_trips++; }} return ax_err(AX_TAG_REJECTED, AX_ERR_GATE_VERIFY_FAILED, {inf_c}.value); }}")
                out.append(f"    int64_t {rc} = {inf_c}.value; (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
            else:
                ge = {**reg_c, "OUT": inf_c, "risk": inf_c, "val": inf_c}
                ex = [_compile_safe_c_expr(a.strip(), ge) for a in re.split(r"\bAND\b", ri) if a.strip() and "Conf" not in a]
                for chk in ex:
                    out.append(f"    if (AX_UNLIKELY(!({chk}) || ax_ovf)) {{ if (ctx->telemetry) {{ ctx->telemetry->gate_trips++; }} return ax_err(AX_TAG_REJECTED, AX_ERR_GATE_VERIFY_FAILED, {inf_c}); }}")
                out.append(f"    int64_t {rc} = {inf_c}; (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "SPAWN":
            target = args.split()[0]
            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
            ral = [x.strip() for x in inner.split(",") if x.strip()]
            snc = _c_ident(self_name)
            fname = f"ax_spfrm_{snc}_{idx}_t"
            tname = f"ax_sptramp_{snc}_{idx}"
            out.append(f"    {fname} {rc}_frm; memset(&{rc}_frm, 0, sizeof({rc}_frm));")
            out.append(f"    {rc}_frm.infer_cb = ctx->infer_bridge; {rc}_frm.cap_cb = ctx->cap_bridge; {rc}_frm.extern_cb = ctx->extern_bridge;")
            for _pi, _x in enumerate(ral):
                out.append(f"    {rc}_frm.a{_pi} = (int64_t)({_compile_safe_c_expr(_x, reg_c, dec_scale=dec_scale)});")
            out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            out.append(f"    ax_task_t {rc}; memset(&{rc}, 0, sizeof({rc})); {rc}.res_ptr = &{rc}_frm.res;")
            out.append(f"    if (AX_UNLIKELY(pthread_create(&{rc}.thread, NULL, {tname}, &{rc}_frm) != 0)) {{ return ax_err(AX_TAG_ERR, AX_ERR_TASK_BUDGET, 0); }}")
            out.append(f"    {rc}.active = true; ax_open_tasks[ax_open_task_cnt++] = &{rc};")
            out.append("    if (ctx->telemetry) { ctx->telemetry->tasks_spawned++; }")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Task"
        elif op == "AWAIT":
            t_ref = args.strip("[]").strip()
            tc_t = reg_c[t_ref]
            out.append(f"    ax_task_join_if_open(&{tc_t}, ctx->telemetry);")
            out.append(f"    ax_res_t {rc}_res = *({tc_t}.res_ptr);")
            out.append(f"    if (AX_UNLIKELY({rc}_res.tag != AX_TAG_OK)) {{ return {rc}_res; }}")
            out.append(f"    int64_t {rc} = {rc}_res.val; (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "CHAN_NEW":
            cap_c = _compile_safe_c_expr(args.strip("[]").strip(), reg_c)
            out.append(f"    ax_stream_t* {rc} = ax_stream_new(ctx->arena, (int64_t)({cap_c}));")
            out.append(f"    if (AX_UNLIKELY(!{rc} || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_MEM_BUDGET_EXCEEDED, 0); }}")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Stream"
        elif op == "SEND":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            ch_c, val_c = reg_c[parts[0]], _compile_safe_c_expr(parts[1], reg_c, dec_scale=dec_scale)
            out.append(f"    int64_t {rc} = 0;")
            out.append(f"    int32_t {rc}_se = ax_stream_send({ch_c}, (int64_t)({val_c}), &{rc}, ctx->telemetry);")
            out.append(f"    if (AX_UNLIKELY({rc}_se != AX_ERR_NONE || ax_ovf)) {{ return ax_err(AX_TAG_ERR, {rc}_se != AX_ERR_NONE ? {rc}_se : AX_ERR_ARITH_OVERFLOW, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "RECV":
            ch_c = reg_c[args.strip("[]").strip()]
            out.append(f"    int64_t {rc} = 0;")
            out.append(f"    int32_t {rc}_re = ax_stream_recv({ch_c}, &{rc}, ctx->telemetry);")
            out.append(f"    if (AX_UNLIKELY({rc}_re != AX_ERR_NONE)) {{ return ax_err(AX_TAG_ERR, {rc}_re, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "PERSIST_LOAD":
            sl_c = _compile_safe_c_expr(args.strip("[]").strip(), reg_c)
            out.append(f"    int64_t {rc} = 0;")
            out.append(f"    int32_t {rc}_pe = ax_persist_read(ctx->persist, ctx->tx, (int64_t)({sl_c}), &{rc});")
            out.append(f"    if (AX_UNLIKELY({rc}_pe != AX_ERR_NONE || ax_ovf)) {{ return ax_err(AX_TAG_ERR, {rc}_pe != AX_ERR_NONE ? {rc}_pe : AX_ERR_ARITH_OVERFLOW, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "PERSIST_STORE":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            sl_c, vc = _compile_safe_c_expr(parts[0], reg_c), _compile_safe_c_expr(parts[1], reg_c, dec_scale=dec_scale)
            out.append(f"    int64_t {rc} = (int64_t)({vc});")
            out.append(f"    int32_t {rc}_pe = ax_persist_stage(ctx->persist, ctx->tx, (int64_t)({sl_c}), {rc});")
            out.append(f"    if (AX_UNLIKELY({rc}_pe != AX_ERR_NONE || ax_ovf)) {{ return ax_err(AX_TAG_ERR, {rc}_pe != AX_ERR_NONE ? {rc}_pe : AX_ERR_ARITH_OVERFLOW, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "PERSIST_DELTA":
            parts = [p.strip() for p in args.strip("[]").split(",")]
            sl_c, dc = _compile_safe_c_expr(parts[0], reg_c), _compile_safe_c_expr(parts[1], reg_c, dec_scale=dec_scale)
            out.append(f"    int64_t {rc}_slot = (int64_t)({sl_c}), {rc}_cur = 0, {rc} = 0;")
            out.append(f"    int32_t {rc}_re = ax_persist_read(ctx->persist, ctx->tx, {rc}_slot, &{rc}_cur);")
            out.append(f"    if (AX_UNLIKELY({rc}_re != AX_ERR_NONE)) {{ return ax_err(AX_TAG_ERR, {rc}_re, 0); }}")
            out.append(f"    if (AX_UNLIKELY(!ax_checked_add_i64({rc}_cur, (int64_t)({dc}), &{rc}) || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }}")
            out.append(f"    int32_t {rc}_we = ax_persist_stage(ctx->persist, ctx->tx, {rc}_slot, {rc});")
            out.append(f"    if (AX_UNLIKELY({rc}_we != AX_ERR_NONE)) {{ return ax_err(AX_TAG_ERR, {rc}_we, 0); }}")
            out.append(f"    (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "HOLE":
            fn_c = f"ax_hole_{_c_ident(args.split()[0])}"
            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
            ha = ["ctx"] + [_compile_safe_c_expr(x.strip(), reg_c) for x in inner.split(",") if x.strip()]
            out.append(f"    ax_res_t {rc}_res = {fn_c}({', '.join(ha)});")
            out.append(f"    if (AX_UNLIKELY({rc}_res.tag != AX_TAG_OK)) {{ return {rc}_res; }}")
            out.append(f"    int64_t {rc} = {rc}_res.val; (void){rc};")
            reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
        elif op == "CALL":
            target = args.split()[0]
            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
            ral = [x.strip() for x in inner.split(",") if x.strip()]
            if target.startswith("#") and target in extern_ids:
                ext_id = extern_ids[target]
                ca = [_compile_safe_c_expr(x, reg_c) for x in ral]
                a0, a1, a2 = (ca[0] if len(ca) > 0 else "0LL"), (ca[1] if len(ca) > 1 else "0LL"), (ca[2] if len(ca) > 2 else "0LL")
                out.append("    if (ctx->telemetry) { ctx->telemetry->extern_calls++; }")
                out.append(f"    if (AX_UNLIKELY(!ctx->extern_bridge)) {{ return ax_err(AX_TAG_ERR, AX_ERR_EXTERN_FAILED, {ext_id}); }}")
                out.append(f"    int32_t {rc}_est = 0;")
                out.append(f"    int64_t {rc} = ctx->extern_bridge({ext_id}, {a0}, {a1}, {a2}, &{rc}_est);")
                out.append(f"    if (AX_UNLIKELY({rc}_est != 0 || ax_ovf)) {{ return ax_err(AX_TAG_ERR, AX_ERR_EXTERN_FAILED, {rc}_est); }}")
                out.append(f"    (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"
            elif target.startswith("#") and target in node_map:
                if target == self_name:
                    out.append("    if (AX_UNLIKELY(ctx->fuel_remaining == 0ULL)) { if (ctx->telemetry) ctx->telemetry->budget_traps++; return ax_err(AX_TAG_ERR, AX_ERR_FUEL_EXHAUSTED, 0); }")
                    out.append("    ctx->fuel_remaining--;")
                    out.append("    if (ctx->telemetry) ctx->telemetry->steps_executed++;")
                c_fn = f"ax_node_{_c_ident(target)}"; ce = ["ctx"]
                for x in ral:
                    if x in reg_c and ((reg_types.get(x, "") in type_map and type_map[reg_types[x]].kind in ("RECORD", "UNION", "ENUM")) or "Str" in reg_types.get(x, "")):
                        ce.append(reg_c[x])
                    else: ce.append(_compile_safe_c_expr(x, reg_c, dec_scale=dec_scale))
                out.append(f"    ax_res_t {rc}_res = {c_fn}({', '.join(ce)});")
                out.append(f"    if (AX_UNLIKELY({rc}_res.tag != AX_TAG_OK)) {{ return {rc}_res; }}")
                out.append(f"    int64_t {rc} = {rc}_res.val; (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = node_map[target].out_type.split("<Origin:", 1)[0].strip()
            else:
                op_id = op_ids.get(target.split(".", 1)[1] if "." in target else target, 0)
                ca = [_compile_safe_c_expr(x, reg_c) for x in ral]
                a0, a1 = (ca[0] if len(ca) > 0 else "0LL"), (ca[1] if len(ca) > 1 else "0LL")
                out.append("    if (ctx->telemetry) { ctx->telemetry->cap_calls++; }")
                # Phase 20 / P1-11: no host cap_handler => CAP_DENIED (1007),
                # never an implicit identity approval.
                out.append("    if (AX_UNLIKELY(!ctx->cap_bridge)) { return ax_err(AX_TAG_ERR, AX_ERR_CAP_DENIED, 0); }")
                out.append(f"    int64_t {rc} = ctx->cap_bridge(0, {op_id}, {a0}, {a1});")
                out.append(f"    (void){rc};")
                reg_c[ins.reg] = rc; reg_types[ins.reg] = "Int64"

    ret_raw = ret_expr.strip()
    ret_t = reg_types.get(ret_raw, "")
    if ret_raw in reg_c and (ret_t in ("Str", "Slice", "Bytes", "Map") or (ret_t in type_map and type_map[ret_t].kind == "RECORD")):
        rv_c = reg_c[ret_raw]
        if ret_t == "Str":
            out.append("    if (ctx->struct_out) {")
            out.append(f"        ctx->struct_out->kind = AX_VAL_STR; ctx->struct_out->str_len = ({rv_c}.len < 511ULL) ? {rv_c}.len : 511ULL;")
            out.append(f"        if (ctx->struct_out->str_len > 0 && {rv_c}.ptr) memcpy(ctx->struct_out->str_buf, {rv_c}.ptr, ctx->struct_out->str_len);")
            out.append("        ctx->struct_out->str_buf[ctx->struct_out->str_len] = 0;")
            out.append("    }")
            out.append(f"    return ax_ok((int64_t){rv_c}.len);")
            return out
        if ret_t == "Slice":
            out.append("    if (ctx->struct_out) {")
            out.append(f"        ctx->struct_out->kind = AX_VAL_LIST; ctx->struct_out->count = (int32_t)({rv_c}.len < 16ULL ? {rv_c}.len : 16ULL);")
            out.append(f"        for (int32_t _oi = 0; _oi < ctx->struct_out->count; ++_oi) ctx->struct_out->fields[_oi] = {rv_c}.data[_oi];")
            out.append("    }")
            out.append(f"    return ax_ok((int64_t){rv_c}.len);")
            return out
        if ret_t == "Bytes":
            out.append("    if (ctx->struct_out) {")
            out.append(f"        ctx->struct_out->kind = AX_VAL_BYTES; ctx->struct_out->str_len = ({rv_c}.len < 511ULL) ? {rv_c}.len : 511ULL;")
            out.append(f"        if (ctx->struct_out->str_len > 0 && {rv_c}.data) memcpy(ctx->struct_out->str_buf, {rv_c}.data, ctx->struct_out->str_len);")
            out.append("    }")
            out.append(f"    return ax_ok((int64_t){rv_c}.len);")
            return out
        if ret_t == "Map":
            out.append("    if (ctx->struct_out) {")
            out.append(f"        ctx->struct_out->kind = AX_VAL_MAP; ctx->struct_out->count = (int32_t)({rv_c}.len < 8ULL ? {rv_c}.len : 8ULL);")
            out.append(f"        for (int32_t _oi = 0; _oi < ctx->struct_out->count; ++_oi) {{ ctx->struct_out->fields[_oi*2] = {rv_c}.keys[_oi]; ctx->struct_out->fields[_oi*2+1] = {rv_c}.vals[_oi]; }}")
            out.append("    }")
            out.append(f"    return ax_ok((int64_t){rv_c}.len);")
            return out
        # Flattened Arena Record serialization into ctx->struct_out (supports nested Records & Str!)
        td_r = type_map[ret_t]
        out.append("    if (ctx->struct_out) {")
        out.append("        ctx->struct_out->kind = AX_VAL_RECORD;")
        slot_i = 0
        def _emit_pack_rec(expr_c: str, td_cur: TypeDecl):
            nonlocal slot_i
            for fn_k, ft_k in td_cur.fields:
                ft0 = ft_k.split("<", 1)[0].strip()
                fexpr = f"{expr_c}.f_{_c_ident(fn_k)}"
                if ft0 == "Str":
                    out.append(f"        ctx->struct_out->str_len = ({fexpr}.len < 511ULL) ? {fexpr}.len : 511ULL;")
                    out.append(f"        if (ctx->struct_out->str_len > 0 && {fexpr}.ptr) memcpy(ctx->struct_out->str_buf, {fexpr}.ptr, ctx->struct_out->str_len);")
                    out.append("        ctx->struct_out->str_buf[ctx->struct_out->str_len] = 0;")
                elif ft0 in type_map and type_map[ft0].kind == "RECORD":
                    _emit_pack_rec(fexpr, type_map[ft0])
                elif slot_i < 16:
                    out.append(f"        ctx->struct_out->fields[{slot_i}] = (int64_t)({fexpr});")
                    slot_i += 1
        _emit_pack_rec(rv_c, td_r)
        out.append(f"        ctx->struct_out->count = {slot_i};")
        out.append("    }")
        first_f = td_r.fields[0]
        f0_t = first_f[1].split("<", 1)[0].strip()
        if f0_t in type_map and type_map[f0_t].kind == "RECORD":
            sub0 = type_map[f0_t].fields[0][0]
            out.append(f"    return ax_ok((int64_t){rv_c}.f_{_c_ident(first_f[0])}.f_{_c_ident(sub0)});")
        elif f0_t == "Str":
            out.append(f"    return ax_ok((int64_t){rv_c}.f_{_c_ident(first_f[0])}.len);")
        else:
            out.append(f"    return ax_ok((int64_t){rv_c}.f_{_c_ident(first_f[0])});")
        return out
    m_wrap = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", ret_expr.strip())
    is_err_ret = False
    if m_wrap:
        tl = m_wrap.group(1)
        if tl in ("Err", "Rejected", "Escalated"):
            is_err_ret = True
            vc = _compile_safe_c_expr(m_wrap.group(2), reg_c, dec_scale=dec_scale) if not is_fp_node else "0LL"
            tc = "AX_TAG_REJECTED" if tl == "Rejected" else ("AX_TAG_ESCALATED" if tl == "Escalated" else "AX_TAG_ERR")
            out.append(f"    return ax_err({tc}, AX_ERR_GUARD_FAILED, {vc});")
        else:
            vc = _compile_safe_c_float_expr(m_wrap.group(2), reg_c) if is_fp_node else _compile_safe_c_expr(m_wrap.group(2), reg_c, dec_scale=dec_scale)
    else:
        vc = _compile_safe_c_float_expr(ret_expr, reg_c) if is_fp_node else _compile_safe_c_expr(ret_expr, reg_c, dec_scale=dec_scale)

    if not is_err_ret:
        if is_fp_node:
            out.append(f"    double ax_ret_f64 = (double)({vc});")
            out.append("    if (AX_UNLIKELY(!isfinite(ax_ret_f64))) { return ax_err(AX_TAG_ERR, AX_ERR_FLOAT_NONFINITE, 0); }")
            for p_raw in runtime_post_checks:
                ov, prop = "OUT", p_raw.strip()
                chk_c = _compile_safe_c_float_expr(prop, {**reg_c, "OUT": "ax_ret_f64", ov: "ax_ret_f64"})
                out.append(f"    if (AX_UNLIKELY(!({chk_c}))) {{ return ax_err(AX_TAG_ERR, AX_ERR_POST_VIOLATED, ax_f64_to_bits(ax_ret_f64)); }}")
            out.append("    return ax_ok(ax_f64_to_bits(ax_ret_f64));")
        else:
            out.append(f"    int64_t ax_ret_val = (int64_t)({vc});")
            out.append("    if (AX_UNLIKELY(ax_ovf)) { return ax_err(AX_TAG_ERR, AX_ERR_ARITH_OVERFLOW, 0); }")
            if profile == "@systems":
                out.append(f"    ax_ret_val = (int64_t)(((uint64_t)ax_ret_val) & ax_bv_mask({out_bw}U));")
            for p_raw in runtime_post_checks:
                ov, prop = "OUT", p_raw.strip()
                if "=>" in prop:
                    lh, rh = prop.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
                    if mb: ov = mb.group(1)
                    prop = rh.strip()
                chk_c = _compile_safe_c_expr(prop, {**reg_c, "OUT": "ax_ret_val", ov: "ax_ret_val"}, dec_scale=dec_scale)
                out.append(f"    if (AX_UNLIKELY(!({chk_c}))) {{ return ax_err(AX_TAG_ERR, AX_ERR_POST_VIOLATED, ax_ret_val); }}")
            out.append("    return ax_ok(ax_ret_val);")
    return out
