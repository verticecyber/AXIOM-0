"""
Direct Zero-Toolchain Linux AArch64 (ARM64) Machine-Code & ELF64 Binary Emitter
(`axiomc/codegen_aarch64.py` — Phase 16 0.9.0-alpha EXPERIMENTAL PROTOTYPE — AX-V2).

Zero external dependencies: NO gcc, NO clang, NO aarch64-linux-gnu-as, NO ld!
Compiles verified AXIOM-0 AST directly into fixed-width 32-bit ARM64 (AArch64)
machine instructions wrapped in a static Linux ELF64 executable (`EM_AARCH64 = 183`,
`PT_LOAD` RX at `0x400000`, `e_entry = 0x400078`) with AAPCS64 stack frames,
hardware fuel counter (`x19`), div-by-zero/guard/shift/fuel traps, and Linux ARM64
`SVC #0` syscalls (`SYS_exit = 93`).
"""
import ast
from dataclasses import dataclass
import hashlib
import re
import struct
from typing import Dict, List, Optional, Tuple

from ..ast_nodes import (
    NodeDecl, ProgramAST, is_systems_type, parse_loop_args, parse_steps_budget, systems_bitwidth,
)
from ..codegen_c import CodegenSecurityError, _c_ident
from ..multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints

ELF_LOAD_VADDR = 0x400000
ELF_HDR_SIZE = 64
ELF_PHDR_SIZE = 56
ELF_CODE_OFF = ELF_HDR_SIZE + ELF_PHDR_SIZE  # 120 bytes -> aligned to 4 bytes (0x78)
EM_AARCH64 = 183

AX_ERR_NONE = 0
AX_ERR_GUARD_FAILED = 1001
AX_ERR_ARITH_OVERFLOW = 1005
AX_ERR_DIV_BY_ZERO = 1006
AX_ERR_FUEL_EXHAUSTED = 1013
AX_ERR_SHIFT_OOB = 1015


@dataclass
class AArch64BuildArtifact:
    elf_bytes: bytes
    sha256: str
    entry_vaddr: int
    code_size_bytes: int
    instruction_count: int
    exports: List[str]
    disasm_summary: str


class AArch64Assembler:
    """Exact 32-bit fixed-width ARMv8-A (AArch64) instruction encoder with PC-relative label fixups."""

    def __init__(self):
        self.words: List[int] = []
        self.labels: Dict[str, int] = {}
        self.fixups: List[Tuple[int, str, str]] = []  # (word_idx, kind, label)
        self.asm_lines: List[str] = []

    def emit32(self, insn: int, note: str = "") -> None:
        self.words.append(insn & 0xFFFFFFFF)
        if note:
            self.asm_lines.append(f"  {note}")

    def label(self, name: str) -> None:
        self.labels[name] = len(self.words)
        self.asm_lines.append(f"{name}:")

    # Core ARM64 encodings (ARM Architecture Reference Manual ARMv8-A)
    def mov_r_r(self, rd: int, rm: int) -> None:
        # ORR Xd, XZR, Xm  (0xAA0003E0 | (rm<<16) | rd)
        self.emit32(0xAA0003E0 | ((rm & 31) << 16) | (rd & 31), f"mov x{rd}, x{rm}")

    def mov_sp_to_x29(self) -> None:
        # ADD x29, sp, #0  (0x910003FD)
        self.emit32(0x910003FD, "mov x29, sp")

    def mov_x29_to_sp(self) -> None:
        # ADD sp, x29, #0  (0x910003BF)
        self.emit32(0x910003BF, "mov sp, x29")

    def mov_imm64(self, rd: int, val: int) -> None:
        u = val & 0xFFFFFFFFFFFFFFFF
        # MOVZ Xd, imm16, LSL #0  (0xD2800000 | (imm16<<5) | rd)
        self.emit32(0xD2800000 | ((u & 0xFFFF) << 5) | (rd & 31), f"movz x{rd}, #{u & 0xFFFF}")
        for hw in (1, 2, 3):
            chunk = (u >> (16 * hw)) & 0xFFFF
            if chunk:
                # MOVK Xd, imm16, LSL #(hw*16)  (0xF2800000 | (hw<<21) | (chunk<<5) | rd)
                self.emit32(0xF2800000 | (hw << 21) | (chunk << 5) | (rd & 31), f"movk x{rd}, #{chunk}, lsl #{hw * 16}")

    def stp_pre_x29_x30(self) -> None:
        # STP x29, x30, [sp, #-16]!  (0xA9BF7BFD)
        self.emit32(0xA9BF7BFD, "stp x29, x30, [sp, #-16]!")

    def ldp_post_x29_x30(self) -> None:
        # LDP x29, x30, [sp], #16    (0xA8C17BFD)
        self.emit32(0xA8C17BFD, "ldp x29, x30, [sp], #16")

    def sub_sp_imm(self, imm12: int) -> None:
        self.emit32(0xD10003FF | ((imm12 & 0xFFF) << 10), f"sub sp, sp, #{imm12}")

    def add_sp_imm(self, imm12: int) -> None:
        self.emit32(0x910003FF | ((imm12 & 0xFFF) << 10), f"add sp, sp, #{imm12}")

    def push_x(self, rt: int) -> None:
        # STR Xt, [sp, #-16]!  (0xF81F0FE0 | rt)
        self.emit32(0xF81F0FE0 | (rt & 31), f"str x{rt}, [sp, #-16]!")

    def pop_x(self, rt: int) -> None:
        # LDR Xt, [sp], #16    (0xF84107E0 | rt)
        self.emit32(0xF84107E0 | (rt & 31), f"ldr x{rt}, [sp], #16")

    def stur_x29(self, rt: int, simm9: int) -> None:
        # Phase 23 (P0-19): slots are SP-relative unsigned scaled offsets
        # (STR Xt, [sp, #imm12] with imm12 = off/8). The old x29-relative
        # simm9 encoding wrapped offsets below -256 onto [x29, #+248].
        if simm9 < 0 or simm9 % 8 or simm9 > 32760:
            raise CodegenSecurityError(f"AArch64 slot offset out of encodable range: {simm9}")
        self.emit32(0xF9000000 | (((simm9 >> 3) & 0xFFF) << 10) | (31 << 5) | (rt & 31), f"str x{rt}, [sp, #{simm9}]")

    def ldur_x29(self, rt: int, simm9: int) -> None:
        if simm9 < 0 or simm9 % 8 or simm9 > 32760:
            raise CodegenSecurityError(f"AArch64 slot offset out of encodable range: {simm9}")
        self.emit32(0xF9400000 | (((simm9 >> 3) & 0xFFF) << 10) | (31 << 5) | (rt & 31), f"ldr x{rt}, [sp, #{simm9}]")

    def add_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0x8B000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"add x{rd}, x{rn}, x{rm}")

    def adds_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0xAB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"adds x{rd}, x{rn}, x{rm}")

    def sub_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0xCB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"sub x{rd}, x{rn}, x{rm}")

    def subs_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0xEB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"subs x{rd}, x{rn}, x{rm}")

    def sub_imm(self, rd: int, rn: int, imm12: int) -> None:
        self.emit32(0xD1000000 | ((imm12 & 0xFFF) << 10) | ((rn & 31) << 5) | (rd & 31), f"sub x{rd}, x{rn}, #{imm12}")

    def mul_r(self, rd: int, rn: int, rm: int) -> None:
        # MADD Xd, Xn, Xm, XZR  (0x9B007C00)
        self.emit32(0x9B007C00 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"mul x{rd}, x{rn}, x{rm}")

    def sdiv_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0x9AC00C00 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"sdiv x{rd}, x{rn}, x{rm}")

    def and_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0x8A000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"and x{rd}, x{rn}, x{rm}")

    def orr_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0xAA000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"orr x{rd}, x{rn}, x{rm}")

    def eor_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0xCA000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"eor x{rd}, x{rn}, x{rm}")

    def mvn_r(self, rd: int, rm: int) -> None:
        self.emit32(0xAA2003E0 | ((rm & 31) << 16) | (rd & 31), f"mvn x{rd}, x{rm}")

    def lslv_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0x9AC02000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"lslv x{rd}, x{rn}, x{rm}")

    def lsrv_r(self, rd: int, rn: int, rm: int) -> None:
        self.emit32(0x9AC02400 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31), f"lsrv x{rd}, x{rn}, x{rm}")

    def cmp_r(self, rn: int, rm: int) -> None:
        self.subs_r(31, rn, rm)

    def cset(self, rd: int, cond: str) -> None:
        # CSET Xd, cond  == CSINC Xd, XZR, XZR, invert(cond)
        inv = {"eq": 1, "ne": 0, "lt": 10, "ge": 11, "le": 12, "gt": 13}[cond]
        self.emit32(0x9A9F07E0 | (inv << 12) | (rd & 31), f"cset x{rd}, {cond}")

    def csel(self, rd: int, rn: int, rm: int, cond: str) -> None:
        cc = {"eq": 0, "ne": 1, "ge": 10, "lt": 11, "gt": 12, "le": 13}[cond]
        self.emit32(0x9A800000 | ((rm & 31) << 16) | (cc << 12) | ((rn & 31) << 5) | (rd & 31), f"csel x{rd}, x{rn}, x{rm}, {cond}")

    def b(self, target: str) -> None:
        self.fixups.append((len(self.words), "b26", target))
        self.emit32(0x14000000, f"b {target}")

    def bl(self, target: str) -> None:
        self.fixups.append((len(self.words), "bl26", target))
        self.emit32(0x94000000, f"bl {target}")

    def b_cond(self, cond: str, target: str) -> None:
        cc = {"eq": 0, "ne": 1, "hs": 2, "lo": 3, "vs": 6, "vc": 7, "ge": 10, "lt": 11, "gt": 12, "le": 13}[cond]
        self.fixups.append((len(self.words), f"b19:{cc}", target))
        self.emit32(0x54000000 | cc, f"b.{cond} {target}")

    def cbz(self, rt: int, target: str) -> None:
        self.fixups.append((len(self.words), f"cbz:{rt}", target))
        self.emit32(0xB4000000 | (rt & 31), f"cbz x{rt}, {target}")

    def cbnz(self, rt: int, target: str) -> None:
        self.fixups.append((len(self.words), f"cbnz:{rt}", target))
        self.emit32(0xB5000000 | (rt & 31), f"cbnz x{rt}, {target}")

    def ret(self) -> None:
        self.emit32(0xD65F03C0, "ret")

    def svc0(self) -> None:
        self.emit32(0xD4000001, "svc #0")

    def finalize(self) -> bytes:
        for widx, kind, tgt in self.fixups:
            if tgt not in self.labels:
                raise CodegenSecurityError(f"Unresolved AArch64 label '{tgt}'")
            rel = self.labels[tgt] - widx
            if kind in ("b26", "bl26"):
                base = 0x14000000 if kind == "b26" else 0x94000000
                self.words[widx] = base | (rel & 0x03FFFFFF)
            elif kind.startswith("b19:"):
                cc = int(kind.split(":")[1])
                self.words[widx] = 0x54000000 | ((rel & 0x7FFFF) << 5) | cc
            elif kind.startswith("cbz:"):
                rt = int(kind.split(":")[1])
                self.words[widx] = 0xB4000000 | ((rel & 0x7FFFF) << 5) | (rt & 31)
            elif kind.startswith("cbnz:"):
                rt = int(kind.split(":")[1])
                self.words[widx] = 0xB5000000 | ((rel & 0x7FFFF) << 5) | (rt & 31)
        return b"".join(struct.pack("<I", w) for w in self.words)


def _build_aarch64_elf64_image(machine_code: bytes) -> bytes:
    total_size = ELF_CODE_OFF + len(machine_code)
    entry_vaddr = ELF_LOAD_VADDR + ELF_CODE_OFF
    ehdr = struct.pack(
        "<16sHHIQQQIHHHHHH",
        b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 8,
        2,              # ET_EXEC
        EM_AARCH64,     # EM_AARCH64 (183)
        1,              # EV_CURRENT
        entry_vaddr,    # e_entry (0x400078, 4-byte aligned!)
        ELF_HDR_SIZE,   # e_phoff
        0, 0,
        ELF_HDR_SIZE, ELF_PHDR_SIZE, 1,
        0, 0, 0,
    )
    phdr = struct.pack(
        "<IIQQQQQQ",
        1, 5, 0, ELF_LOAD_VADDR, ELF_LOAD_VADDR, total_size, total_size, 0x1000,
    )
    return ehdr + phdr + machine_code


def generate_aarch64_elf(prog: ProgramAST) -> AArch64BuildArtifact:
    """Compiles a verified AXIOM-0 `ProgramAST` directly to a static Linux AArch64 (ARM64) ELF64 binary."""
    if not prog.nodes:
        raise CodegenSecurityError("Cannot emit AArch64 ELF for program with 0 @nodes")

    a = AArch64Assembler()
    node_map = {n.name: n for n in prog.nodes}
    entry_node = prog.nodes[0]
    entry_params = [(pn, pt) for pn, pt in entry_node.inputs if "@cap" not in pt and "Str" not in pt]
    if len(entry_params) > 6:
        raise CodegenSecurityError("AArch64 direct backend supports up to 6 scalar parameters")

    # _start: zero-initialize arg regs x0..x5, initialize hardware fuel in x19, BL entry, SYS_exit(93)
    a.label("_start")
    for i in range(len(entry_params)):
        a.mov_imm64(i, 0)
    a.mov_imm64(19, parse_steps_budget(entry_node.budget) or 0)
    a.bl(f"fn_{_c_ident(entry_node.name)}")
    # Exit code = (x1 == 0 ? 0 : 1) via Linux ARM64 SYS_exit (x8 = 93, x0 = status)
    a.mov_imm64(2, 0)
    a.cmp_r(1, 2)
    a.cset(0, "ne")
    a.mov_imm64(8, 93)
    a.svc0()

    lbl_n = [0]
    def fresh(pfx: str) -> str:
        lbl_n[0] += 1
        return f".L_{pfx}_{lbl_n[0]}"

    for node in prog.nodes:
        _compile_node_aarch64(a, node, prog.profile, node_map, fresh)

    code = a.finalize()
    elf = _build_aarch64_elf64_image(code)
    return AArch64BuildArtifact(
        elf_bytes=elf,
        sha256=hashlib.sha256(elf).hexdigest(),
        entry_vaddr=ELF_LOAD_VADDR + ELF_CODE_OFF,
        code_size_bytes=len(code),
        instruction_count=len(a.words),
        exports=[_c_ident(n.name) for n in prog.nodes],
        disasm_summary="\n".join(a.asm_lines[:120]),
    )


def _compile_node_aarch64(a: AArch64Assembler, node: NodeDecl, profile: str, node_map: Dict[str, NodeDecl], fresh) -> None:
    """
    AAPCS64 calling convention:
      Inputs: x0..x5, x19 = fuel remaining.
      Outputs: x0 = return value (int64), x1 = err_code (0 == OK).
    """
    fn = f"fn_{_c_ident(node.name)}"
    lbl_ok, lbl_err = f"{fn}_ok", f"{fn}_err"
    dec_scale = get_node_decimal_scale(node) if profile == "@finance" else 0
    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
    out_bw = systems_bitwidth(node.out_type) if is_systems_type(node.out_type) else 64
    out_mask = ((1 << out_bw) - 1) if out_bw < 64 else None

    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
    if len(params) > 8:
        raise CodegenSecurityError(f"AArch64 backend supports up to 8 scalar parameters, got {len(params)} on {node.name}")
    slots: Dict[str, int] = {}
    nxt = [1]
    def slot_of(name: str) -> int:
        if name not in slots:
            slots[name] = 8 * (nxt[0] - 1); nxt[0] += 1
        return slots[name]

    for pn, _ in params: slot_of(pn)
    for ins in node.body:
        slot_of(ins.reg)
        if ins.op == "LOOP":
            lp = parse_loop_args(ins.args)
            if lp:
                for vn, _ in lp.inits:
                    slot_of(f"__lp_{ins.reg}_{vn}"); slot_of(f"__lpn_{ins.reg}_{vn}")

    frame = ((nxt[0] + 4) * 8 + 15) & ~15
    if frame > 4095:
        raise CodegenSecurityError(f"AArch64 frame {frame} bytes exceeds sub-sp imm12 range")
    a.label(fn)
    a.stp_pre_x29_x30()
    a.mov_sp_to_x29()
    if frame > 0:
        a.sub_sp_imm(frame)

    for i, (pn, pt) in enumerate(params):
        if is_systems_type(pt) and pt.split("<", 1)[0].strip() != "Bytes":
            pw = systems_bitwidth(pt)
            if pw < 64:
                a.mov_imm64(9, (1 << pw) - 1); a.and_r(i, i, 9)
        a.stur_x29(i, slots[pn])

    def emit_trap(code: int) -> None:
        a.mov_imm64(0, 0); a.mov_imm64(1, code); a.b(lbl_err)

    def emit_expr(expr: str, env_s: Dict[str, int]) -> None:
        s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if dec_scale > 0 else expr.strip()
        py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))))
        smap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env_s.items()}
        tree = ast.parse(py_s, mode="eval").body

        def ev(nd: ast.AST) -> None:
            if isinstance(nd, ast.Constant) and isinstance(nd.value, (int, bool)):
                a.mov_imm64(0, int(nd.value)); return
            if isinstance(nd, ast.Name):
                if nd.id in ("True", "False"): a.mov_imm64(0, 1 if nd.id == "True" else 0); return
                a.ldur_x29(0, smap[nd.id]); return
            if isinstance(nd, ast.UnaryOp):
                ev(nd.operand)
                if isinstance(nd.op, ast.USub): a.mov_imm64(9, 0); a.subs_r(0, 9, 0); return
                if isinstance(nd.op, ast.Invert): a.mvn_r(0, 0); return
                if isinstance(nd.op, ast.Not): a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "eq"); return
                return
            if isinstance(nd, ast.BinOp):
                ev(nd.left); a.push_x(0)
                ev(nd.right); a.mov_r_r(1, 0); a.pop_x(0)
                if isinstance(nd.op, ast.Add): a.adds_r(0, 0, 1)
                elif isinstance(nd.op, ast.Sub): a.subs_r(0, 0, 1)
                elif isinstance(nd.op, ast.Mult): a.mul_r(0, 0, 1)
                elif isinstance(nd.op, ast.BitAnd): a.and_r(0, 0, 1)
                elif isinstance(nd.op, ast.BitOr): a.orr_r(0, 0, 1)
                elif isinstance(nd.op, ast.BitXor): a.eor_r(0, 0, 1)
                return
            if isinstance(nd, ast.BoolOp):
                is_and = isinstance(nd.op, ast.And)
                l_end = fresh("bend")
                ev(nd.values[0]); a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "ne")
                for v in nd.values[1:]:
                    if is_and: a.cbz(0, l_end)
                    else: a.cbnz(0, l_end)
                    ev(v); a.mov_imm64(9, 0); a.cmp_r(0, 9); a.cset(0, "ne")
                a.label(l_end); return
            if isinstance(nd, ast.Compare):
                cm = {ast.Eq: "eq", ast.NotEq: "ne", ast.Lt: "lt", ast.LtE: "le", ast.Gt: "gt", ast.GtE: "ge"}
                ev(nd.left); a.push_x(0); ev(nd.comparators[0]); a.mov_r_r(1, 0); a.pop_x(0)
                a.cmp_r(0, 1); a.cset(0, cm[type(nd.ops[0])]); return
            if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("max", "min"):
                ev(nd.args[0]); a.push_x(0); ev(nd.args[1]); a.mov_r_r(1, 0); a.pop_x(0)
                a.cmp_r(0, 1); a.csel(0, 0, 1, "gt" if nd.func.id == "max" else "lt"); return
            raise CodegenSecurityError(f"Unsupported AArch64 AST node: {type(nd).__name__}")

        ev(tree)

    for ins in node.body:
        op, args, ds = ins.op, ins.args.strip(), slots[ins.reg]
        if op in ("CONST", "VAL"):
            emit_expr(args, slots)
            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
            a.stur_x29(0, ds)
        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
            if op in ("ADD", "DADD"):
                a.adds_r(0, 0, 1)
                if profile != "@systems":
                    lok = fresh("aok"); a.b_cond("vc", lok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(lok)
            elif op in ("SUB", "DSUB"):
                a.subs_r(0, 0, 1)
                if profile != "@systems":
                    lok = fresh("sok"); a.b_cond("vc", lok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(lok)
            else:
                a.mul_r(0, 0, 1)
            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
            a.stur_x29(0, ds)
        elif op == "DMUL":
            ps = [p.strip() for p in args.strip("[]").split(",")]
            emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
            a.mul_r(0, 0, 1); a.mov_imm64(1, dec_factor); a.sdiv_r(0, 0, 1); a.stur_x29(0, ds)
        elif op in ("DIV", "DDIV"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            emit_expr(ps[0], slots)
            if op == "DDIV": a.mov_imm64(9, dec_factor); a.mul_r(0, 0, 9)
            a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
            lnz = fresh("dnz"); a.cbnz(1, lnz); emit_trap(AX_ERR_DIV_BY_ZERO); a.label(lnz)
            a.sdiv_r(0, 0, 1); a.stur_x29(0, ds)
        elif op in ("BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"):
            ps = [p.strip() for p in args.strip("[]").split(",") if p.strip()]
            if op == "BNOT": emit_expr(ps[0], slots); a.mvn_r(0, 0)
            else:
                emit_expr(ps[0], slots); a.push_x(0); emit_expr(ps[1], slots); a.mov_r_r(1, 0); a.pop_x(0)
                if op == "BAND": a.and_r(0, 0, 1)
                elif op == "BOR": a.orr_r(0, 0, 1)
                elif op == "BXOR": a.eor_r(0, 0, 1)
                else:
                    lsok = fresh("shok"); a.mov_imm64(9, out_bw); a.cmp_r(1, 9); a.b_cond("lo", lsok); emit_trap(AX_ERR_SHIFT_OOB); a.label(lsok)
                    if op == "SHL": a.lslv_r(0, 0, 1)
                    else: a.lsrv_r(0, 0, 1)
            if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)
            a.stur_x29(0, ds)
        elif op == "GUARD":
            cond_s = args.split("ELSE", 1)[0].strip()
            emit_expr(cond_s, slots); lpass = fresh("gok"); a.cbnz(0, lpass); emit_trap(AX_ERR_GUARD_FAILED); a.label(lpass)
            a.mov_imm64(0, 1); a.stur_x29(0, ds)
        elif op == "LOOP":
            lp = parse_loop_args(args)
            lenv = dict(slots)
            for vn, vi in lp.inits:
                sl = slots[f"__lp_{ins.reg}_{vn}"]; lenv[vn] = sl
                emit_expr(vi, slots); a.stur_x29(0, sl)
            lh, le = fresh("lh"), fresh("le")
            a.label(lh)
            emit_expr(lp.cond, lenv); a.cbz(0, le)
            lfok = fresh("fok"); a.cbnz(19, lfok); emit_trap(AX_ERR_FUEL_EXHAUSTED); a.label(lfok)
            a.sub_imm(19, 19, 1)
            for vn, vnxt in lp.steps:
                emit_expr(vnxt, lenv); a.stur_x29(0, slots[f"__lpn_{ins.reg}_{vn}"])
            for vn, _ in lp.steps:
                a.ldur_x29(0, slots[f"__lpn_{ins.reg}_{vn}"]); a.stur_x29(0, lenv[vn])
            a.b(lh)
            a.label(le)
            emit_expr(lp.yield_expr, lenv); a.stur_x29(0, ds)
        elif op == "CALL":
            tgt = args.split()[0]
            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
            ral = [x.strip() for x in inner.split(",") if x.strip()]
            if len(ral) > 8:
                raise CodegenSecurityError(f"AArch64 backend supports up to 8 CALL args, got {len(ral)} on '{tgt}'")
            for x in ral: emit_expr(x, slots); a.push_x(0)
            for i in range(len(ral) - 1, -1, -1): a.pop_x(i)
            a.bl(f"fn_{_c_ident(tgt)}")
            lcok = fresh("cok"); a.cbz(1, lcok); a.b(lbl_err); a.label(lcok)
            a.stur_x29(0, ds)
        else:
            raise CodegenSecurityError(f"Opcode '{op}' not supported in AArch64 backend")

    m_w = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", node.ret_expr.strip())
    if m_w and m_w.group(1) in ("Err", "Rejected", "Escalated"):
        emit_trap(AX_ERR_GUARD_FAILED)
    else:
        emit_expr(m_w.group(2).strip() if m_w else node.ret_expr.strip(), slots)
        if out_mask is not None: a.mov_imm64(9, out_mask); a.and_r(0, 0, 9)

    a.label(lbl_ok)
    a.mov_imm64(1, AX_ERR_NONE)
    a.label(lbl_err)
    a.mov_x29_to_sp()
    a.ldp_post_x29_x30()
    a.ret()
