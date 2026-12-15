"""
Direct Zero-Toolchain Linux x86-64 Machine-Code & ELF64 Binary Emitter (`axiomc/codegen_x86_64.py` — Phase 12 v1.0.0).

Zero external dependencies: NO gcc, NO clang, NO gas/as, NO ld, NO libc!
Compiles verified AXIOM-0 AST directly into raw x86-64 machine instructions wrapped in a
minimal static Linux ELF64 executable (`PT_LOAD` at `0x400000`) with freestanding `_start`,
command-line integer parser (decimal & `0x` hex), hardware overflow/div0/shift/fuel traps,
and Linux `syscall` stdout formatting (`OK(val=N)\n`, `REJECTED(code=C)\n`, `ERR(code=C)\n`).
"""
import ast
from dataclasses import dataclass
import hashlib
import re
import struct
from typing import Dict, List, Optional, Tuple

from .tiers import DeclaredTier
from .ast_nodes import (
    Instruction, NodeDecl, ProgramAST,
    is_systems_type, parse_loop_args, parse_steps_budget, systems_bitwidth,
)
from .codegen_c import CodegenSecurityError, _c_ident
from .multi_theory import get_node_decimal_scale, rewrite_decimal_literals_to_scaled_ints

ELF_LOAD_VADDR = 0x400000
ELF_HDR_SIZE = 64
ELF_PHDR_SIZE = 56
ELF_CODE_OFF = ELF_HDR_SIZE + ELF_PHDR_SIZE  # 120 bytes (0x78)

# Error codes matching runtime/axiom_rt.h & codegen_wasm.py identically
AX_ERR_NONE = 0
AX_ERR_GUARD_FAILED = 1001
AX_ERR_ARITH_OVERFLOW = 1005
AX_ERR_DIV_BY_ZERO = 1006
AX_ERR_POST_VIOLATED = 1010
AX_ERR_FUEL_EXHAUSTED = 1013
AX_ERR_SHIFT_OOB = 1015

# System V AMD64 argument registers: rdi(7), rsi(6), rdx(2), rcx(1), r8(8), r9(9)
SYSV_ARG_REGS = [7, 6, 2, 1, 8, 9]


@dataclass
class X86BuildArtifact:
    elf_bytes: bytes
    sha256: str
    entry_vaddr: int
    code_size_bytes: int
    exports: List[str]
    disasm_summary: str


class X86_64Assembler:
    """Minimal, exact x86-64 instruction encoder with label & rel32 fixup support."""

    def __init__(self):
        self.buf = bytearray()
        self.labels: Dict[str, int] = {}
        self.fixups: List[Tuple[int, str]] = []  # (patch_offset, label_name)
        self.asm_lines: List[str] = []

    def pos(self) -> int:
        return len(self.buf)

    def label(self, name: str) -> None:
        self.labels[name] = len(self.buf)
        self.asm_lines.append(f"{name}:")

    def emit(self, data: bytes, note: str = "") -> None:
        self.buf.extend(data)
        if note:
            self.asm_lines.append(f"  {note}")

    def _rex(self, w: int = 1, r: int = 0, x: int = 0, b: int = 0) -> int:
        return 0x40 | ((w & 1) << 3) | ((r & 1) << 2) | ((x & 1) << 1) | (b & 1)

    def _modrm(self, mod: int, reg: int, rm: int) -> int:
        return ((mod & 3) << 6) | ((reg & 7) << 3) | (rm & 7)

    def push_r64(self, r: int) -> None:
        if r >= 8:
            self.emit(bytes([0x41, 0x50 + (r & 7)]), f"push r{r}")
        else:
            self.emit(bytes([0x50 + r]), f"push r{r}")

    def pop_r64(self, r: int) -> None:
        if r >= 8:
            self.emit(bytes([0x41, 0x58 + (r & 7)]), f"pop r{r}")
        else:
            self.emit(bytes([0x58 + r]), f"pop r{r}")

    def mov_r64_r64(self, dst: int, src: int) -> None:
        rex = self._rex(1, src >> 3, 0, dst >> 3)
        self.emit(bytes([rex, 0x89, self._modrm(3, src, dst)]), f"mov r{dst}, r{src}")

    def mov_r64_imm64(self, dst: int, imm: int) -> None:
        imm &= 0xFFFFFFFFFFFFFFFF
        if imm == 0:
            # xor r32, r32 (zero-extends to 64-bit)
            rex = self._rex(0, dst >> 3, 0, dst >> 3)
            if dst >= 8:
                self.emit(bytes([rex, 0x31, self._modrm(3, dst, dst)]), f"xor r{dst}d, r{dst}d")
            else:
                self.emit(bytes([0x31, self._modrm(3, dst, dst)]), f"xor r{dst}d, r{dst}d")
            return
        rex = self._rex(1, 0, 0, dst >> 3)
        self.emit(bytes([rex, 0xB8 + (dst & 7)]) + struct.pack("<Q", imm), f"movabs r{dst}, {imm}")

    def mov_r64_rbp_disp(self, dst: int, disp: int) -> None:
        rex = self._rex(1, dst >> 3, 0, 0)
        self.emit(bytes([rex, 0x8B, self._modrm(2, dst, 5)]) + struct.pack("<i", disp), f"mov r{dst}, [rbp{disp:+d}]")

    def mov_rbp_disp_r64(self, disp: int, src: int) -> None:
        rex = self._rex(1, src >> 3, 0, 0)
        self.emit(bytes([rex, 0x89, self._modrm(2, src, 5)]) + struct.pack("<i", disp), f"mov [rbp{disp:+d}], r{src}")

    def add_r64_r64(self, dst: int, src: int) -> None:
        rex = self._rex(1, src >> 3, 0, dst >> 3)
        self.emit(bytes([rex, 0x01, self._modrm(3, src, dst)]), f"add r{dst}, r{src}")

    def sub_r64_r64(self, dst: int, src: int) -> None:
        rex = self._rex(1, src >> 3, 0, dst >> 3)
        self.emit(bytes([rex, 0x29, self._modrm(3, src, dst)]), f"sub r{dst}, r{src}")

    def sub_rsp_imm32(self, imm: int) -> None:
        self.emit(bytes([0x48, 0x81, 0xEC]) + struct.pack("<I", imm), f"sub rsp, {imm}")

    def imul_r64_r64(self, dst: int, src: int) -> None:
        rex = self._rex(1, dst >> 3, 0, src >> 3)
        self.emit(bytes([rex, 0x0F, 0xAF, self._modrm(3, dst, src)]), f"imul r{dst}, r{src}")

    def neg_r64(self, dst: int) -> None:
        rex = self._rex(1, 0, 0, dst >> 3)
        self.emit(bytes([rex, 0xF7, self._modrm(3, 3, dst)]), f"neg r{dst}")

    def not_r64(self, dst: int) -> None:
        rex = self._rex(1, 0, 0, dst >> 3)
        self.emit(bytes([rex, 0xF7, self._modrm(3, 2, dst)]), f"not r{dst}")

    def and_r64_r64(self, dst: int, src: int) -> None:
        rex = self._rex(1, src >> 3, 0, dst >> 3)
        self.emit(bytes([rex, 0x21, self._modrm(3, src, dst)]), f"and r{dst}, r{src}")

    def or_r64_r64(self, dst: int, src: int) -> None:
        rex = self._rex(1, src >> 3, 0, dst >> 3)
        self.emit(bytes([rex, 0x09, self._modrm(3, src, dst)]), f"or r{dst}, r{src}")

    def xor_r64_r64(self, dst: int, src: int) -> None:
        rex = self._rex(1, src >> 3, 0, dst >> 3)
        self.emit(bytes([rex, 0x31, self._modrm(3, src, dst)]), f"xor r{dst}, r{src}")

    def shl_r64_cl(self, dst: int) -> None:
        rex = self._rex(1, 0, 0, dst >> 3)
        self.emit(bytes([rex, 0xD3, self._modrm(3, 4, dst)]), f"shl r{dst}, cl")

    def shr_r64_cl(self, dst: int) -> None:
        rex = self._rex(1, 0, 0, dst >> 3)
        self.emit(bytes([rex, 0xD3, self._modrm(3, 5, dst)]), f"shr r{dst}, cl")

    def cqo(self) -> None:
        self.emit(b"\x48\x99", "cqo")

    def idiv_r64(self, src: int) -> None:
        rex = self._rex(1, 0, 0, src >> 3)
        self.emit(bytes([rex, 0xF7, self._modrm(3, 7, src)]), f"idiv r{src}")

    def mul_r64(self, src: int) -> None:
        rex = self._rex(1, 0, 0, src >> 3)
        self.emit(bytes([rex, 0xF7, self._modrm(3, 4, src)]), f"mul r{src}")

    def div_r64(self, src: int) -> None:
        rex = self._rex(1, 0, 0, src >> 3)
        self.emit(bytes([rex, 0xF7, self._modrm(3, 6, src)]), f"div r{src}")

    def sar_r64_imm8(self, dst: int, imm: int) -> None:
        rex = self._rex(1, 0, 0, dst >> 3)
        self.emit(bytes([rex, 0xC1, self._modrm(3, 7, dst), imm & 0xFF]), f"sar r{dst}, {imm}")

    def cmp_r64_r64(self, a: int, b: int) -> None:
        rex = self._rex(1, b >> 3, 0, a >> 3)
        self.emit(bytes([rex, 0x39, self._modrm(3, b, a)]), f"cmp r{a}, r{b}")

    def cmp_r64_imm8(self, a: int, imm: int) -> None:
        rex = self._rex(1, 0, 0, a >> 3)
        self.emit(bytes([rex, 0x83, self._modrm(3, 7, a), imm & 0xFF]), f"cmp r{a}, {imm}")

    def test_r64_r64(self, a: int, b: int) -> None:
        rex = self._rex(1, b >> 3, 0, a >> 3)
        self.emit(bytes([rex, 0x85, self._modrm(3, b, a)]), f"test r{a}, r{b}")

    def dec_r64(self, dst: int) -> None:
        rex = self._rex(1, 0, 0, dst >> 3)
        self.emit(bytes([rex, 0xFF, self._modrm(3, 1, dst)]), f"dec r{dst}")

    def setcc_al(self, cc: str) -> None:
        cc_map = {"e": 0x94, "ne": 0x95, "l": 0x9C, "ge": 0x9D, "le": 0x9E, "g": 0x9F}
        self.emit(bytes([0x0F, cc_map[cc], 0xC0]), f"set{cc} al")
        self.emit(b"\x48\x0F\xB6\xC0", "movzx rax, al")

    def cmov_rax_rcx(self, cc: str) -> None:
        cc_map = {"g": 0x4F, "l": 0x4C, "e": 0x44, "ne": 0x45}
        self.emit(bytes([0x48, 0x0F, cc_map[cc], 0xC1]), f"cmov{cc} rax, rcx")

    def jmp(self, target: str) -> None:
        self.emit(b"\xE9", f"jmp {target}")
        self.fixups.append((len(self.buf), target))
        self.buf.extend(b"\x00\x00\x00\x00")

    def jcc(self, cc: str, target: str) -> None:
        cc_map = {
            "o": 0x80, "no": 0x81, "b": 0x82, "ae": 0x83, "e": 0x84, "z": 0x84,
            "ne": 0x85, "nz": 0x85, "be": 0x86, "a": 0x87, "l": 0x8C, "ge": 0x8D, "le": 0x8E, "g": 0x8F,
        }
        self.emit(bytes([0x0F, cc_map[cc]]), f"j{cc} {target}")
        self.fixups.append((len(self.buf), target))
        self.buf.extend(b"\x00\x00\x00\x00")

    def call(self, target: str) -> None:
        self.emit(b"\xE8", f"call {target}")
        self.fixups.append((len(self.buf), target))
        self.buf.extend(b"\x00\x00\x00\x00")

    def leave(self) -> None:
        self.emit(b"\xC9", "leave")

    def ret(self) -> None:
        self.emit(b"\xC3", "ret")

    def syscall(self) -> None:
        self.emit(b"\x0F\x05", "syscall")

    def finalize(self) -> bytes:
        for off, tgt in self.fixups:
            if tgt not in self.labels:
                raise CodegenSecurityError(f"Unresolved x86-64 label '{tgt}'")
            rel = self.labels[tgt] - (off + 4)
            struct.pack_into("<i", self.buf, off, rel)
        return bytes(self.buf)


def _emit_parse_i64_helper(a: X86_64Assembler) -> None:
    """
    Hand-assembled x86-64 freestanding helper:
      rdi = NUL-terminated ASCII string -> returns signed int64 in rax.
      Supports optional '-', optional '0x'/'0X' hex, and decimal digits.
    Clobbers: rax, rcx, rdx, rsi, rdi.
    """
    a.label("_ax_parse_i64")
    # xor rax, rax (acc=0); xor rsi, rsi (neg=0)
    a.emit(b"\x48\x31\xC0\x48\x31\xF6", "acc=0, neg=0")
    # test rdi, rdi; jz .done
    a.test_r64_r64(7, 7)
    a.jcc("z", "_ax_parse_done")
    # movzx rcx, byte [rdi]; cmp cl, '-' (0x2d); jne .chk_hex
    a.emit(b"\x48\x0F\xB6\x0F\x80\xF9\x2D", "check '-'")
    a.jcc("ne", "_ax_parse_chk_hex")
    # mov esi, 1; inc rdi
    a.emit(b"\xBE\x01\x00\x00\x00\x48\xFF\xC7", "neg=1; rdi++")

    a.label("_ax_parse_chk_hex")
    # if [rdi]=='0' and ([rdi+1]=='x' or 'X') -> hex loop
    a.emit(b"\x48\x0F\xB6\x0F\x80\xF9\x30", "check '0'")
    a.jcc("ne", "_ax_parse_dec_loop")
    a.emit(b"\x48\x0F\xB6\x4F\x01\x80\xF9\x78", "check 'x'")
    a.jcc("e", "_ax_parse_hex_enter")
    a.emit(b"\x80\xF9\x58", "check 'X'")
    a.jcc("ne", "_ax_parse_dec_loop")

    a.label("_ax_parse_hex_enter")
    a.emit(b"\x48\x83\xC7\x02", "rdi += 2")
    a.label("_ax_parse_hex_loop")
    a.emit(b"\x48\x0F\xB6\x0F", "movzx rcx, byte [rdi]")
    a.emit(b"\x48\x85\xC9", "test rcx, rcx")
    a.jcc("z", "_ax_parse_apply_sign")
    # '0'..'9'
    a.emit(b"\x80\xF9\x30"); a.jcc("b", "_ax_parse_apply_sign")
    a.emit(b"\x80\xF9\x39"); a.jcc("a", "_ax_parse_hex_upper")
    a.emit(b"\x48\x83\xE9\x30")  # rcx -= '0'
    a.jmp("_ax_parse_hex_acc")
    a.label("_ax_parse_hex_upper")
    a.emit(b"\x80\xF9\x41"); a.jcc("b", "_ax_parse_apply_sign")
    a.emit(b"\x80\xF9\x46"); a.jcc("a", "_ax_parse_hex_lower")
    a.emit(b"\x48\x83\xE9\x37")  # rcx -= 'A' - 10
    a.jmp("_ax_parse_hex_acc")
    a.label("_ax_parse_hex_lower")
    a.emit(b"\x80\xF9\x61"); a.jcc("b", "_ax_parse_apply_sign")
    a.emit(b"\x80\xF9\x66"); a.jcc("a", "_ax_parse_apply_sign")
    a.emit(b"\x48\x83\xE9\x57")  # rcx -= 'a' - 10
    a.label("_ax_parse_hex_acc")
    a.mov_r64_imm64(8, 0x0FFFFFFFFFFFFFFF)
    a.cmp_r64_r64(0, 8); a.jcc("a", "_ax_parse_overflow")
    a.emit(b"\x48\xC1\xE0\x04\x48\x01\xC8\x48\xFF\xC7", "rax=(rax<<4)+rcx; rdi++")
    a.jmp("_ax_parse_hex_loop")

    a.label("_ax_parse_dec_loop")
    a.emit(b"\x48\x0F\xB6\x0F", "movzx rcx, byte [rdi]")
    a.emit(b"\x80\xF9\x30"); a.jcc("b", "_ax_parse_apply_sign")
    a.emit(b"\x80\xF9\x39"); a.jcc("a", "_ax_parse_apply_sign")
    a.emit(b"\x48\x83\xE9\x30", "rcx -= '0'")
    a.mov_r64_imm64(8, 922337203685477580)
    a.cmp_r64_r64(0, 8); a.jcc("a", "_ax_parse_overflow")
    a.emit(b"\x48\x6B\xC0\x0A\x48\x01\xC8\x48\xFF\xC7", "rax = rax*10 + rcx; rdi++")
    a.jmp("_ax_parse_dec_loop")

    a.label("_ax_parse_apply_sign")
    a.test_r64_r64(6, 6)
    a.jcc("nz", "_ax_parse_neg")
    a.cmp_r64_imm8(0, 0)
    a.jcc("ge", "_ax_parse_done")
    a.jmp("_ax_parse_overflow")
    a.label("_ax_parse_neg")
    a.neg_r64(0)
    a.label("_ax_parse_done")
    a.ret()
    a.label("_ax_parse_overflow")
    a.mov_r64_imm64(7, 0)
    a.mov_r64_imm64(6, AX_ERR_ARITH_OVERFLOW)
    a.call("_ax_print_outcome")
    a.mov_r64_r64(7, 0)
    a.mov_r64_imm64(0, 60)
    a.syscall()


def _emit_print_outcome_helper(a: X86_64Assembler) -> None:
    """
    Freestanding Linux x86-64 outcome formatter & syscall printer:
      rdi = val (int64), rsi = err_code (0 -> OK, 1001 -> REJECTED, else ERR)
    Prints:
      OK(val=<val>, err=0)\n
      REJECTED(val=<val>, err=1001)\n
      ERR(val=<val>, err=<code>)\n
    Returns exit status in rax (0 if err_code == 0 else 1).
    """
    a.label("_ax_print_outcome")
    a.push_r64(5)  # rbp
    a.mov_r64_r64(5, 4)  # rbp = rsp
    a.sub_rsp_imm32(128)  # [rbp-128 .. rbp-1] buffer
    # Save val=[rbp-8], err=[rbp-16]
    a.mov_rbp_disp_r64(-8, 7)
    a.mov_rbp_disp_r64(-16, 6)

    # Helper write_bytes macro using r8 = cursor pointer starting at rbp-128
    # lea r8, [rbp-128]
    a.emit(b"\x4C\x8D\x85" + struct.pack("<i", -128), "lea r8, [rbp-128]")

    def _emit_str_lit(s: str):
        for ch in s.encode("ascii"):
            # mov byte [r8], imm8; inc r8
            a.emit(bytes([0x41, 0xC6, 0x00, ch, 0x49, 0xFF, 0xC0]))

    # Branch on err_code in rsi
    a.mov_r64_rbp_disp(6, -16)
    a.test_r64_r64(6, 6)
    a.jcc("ne", "_ax_po_not_ok")
    _emit_str_lit("OK(val=")
    a.jmp("_ax_po_write_val")

    a.label("_ax_po_not_ok")
    a.mov_r64_imm64(0, AX_ERR_GUARD_FAILED)
    a.cmp_r64_r64(6, 0)
    a.jcc("ne", "_ax_po_is_err")
    _emit_str_lit("REJECTED(val=")
    a.jmp("_ax_po_write_val")

    a.label("_ax_po_is_err")
    _emit_str_lit("ERR(val=")

    a.label("_ax_po_write_val")
    a.mov_r64_rbp_disp(7, -8)   # rdi = val
    a.call("_ax_append_i64")
    _emit_str_lit(", err=")
    a.mov_r64_rbp_disp(7, -16)  # rdi = err_code
    a.call("_ax_append_i64")
    _emit_str_lit(")\n")

    # sys_write(1, rbp-128, r8 - (rbp-128))
    a.emit(b"\x48\x8D\xB5" + struct.pack("<i", -128), "lea rsi, [rbp-128]")
    a.mov_r64_r64(2, 8)  # rdx = r8
    a.sub_r64_r64(2, 6)  # rdx = len
    a.mov_r64_imm64(7, 1)  # fd = stdout
    a.mov_r64_imm64(0, 1)  # SYS_write = 1
    a.syscall()

    # return (err_code == 0) ? 0 : 1
    a.mov_r64_rbp_disp(0, -16)
    a.test_r64_r64(0, 0)
    a.setcc_al("ne")
    a.leave()
    a.ret()

    # Sub-helper `_ax_append_i64`: appends signed int64 in rdi into buffer at r8 (updates r8)
    a.label("_ax_append_i64")
    a.push_r64(5); a.mov_r64_r64(5, 4); a.sub_rsp_imm32(48)
    # r9 = &tmp[32] (lea r9, [rbp-16])
    a.emit(b"\x4C\x8D\x8D" + struct.pack("<i", -16), "lea r9, [rbp-16]")
    a.mov_r64_r64(0, 7)  # rax = val
    # Check negative
    a.test_r64_r64(0, 0)
    a.jcc("ge", "_ax_ai_pos")
    # Write '-' to [r8]; inc r8
    a.emit(b"\x41\xC6\x00\x2D\x49\xFF\xC0")
    # Unsigned negate via neg rax (handles INT64_MIN cleanly since we use unsigned div!)
    a.neg_r64(0)

    a.label("_ax_ai_pos")
    a.mov_r64_imm64(1, 10)  # rcx = 10
    a.label("_ax_ai_divloop")
    a.emit(b"\x48\x31\xD2", "xor rdx, rdx")
    a.emit(b"\x48\xF7\xF1", "div rcx (unsigned)")
    a.emit(b"\x80\xC2\x30", "add dl, '0'")
    a.emit(b"\x49\xFF\xC9\x41\x88\x11", "dec r9; mov [r9], dl")
    a.test_r64_r64(0, 0)
    a.jcc("nz", "_ax_ai_divloop")

    # Copy [r9 .. rbp-16) to [r8++]
    a.emit(b"\x4C\x8D\x95" + struct.pack("<i", -16), "lea r10, [rbp-16]")
    a.label("_ax_ai_cploop")
    a.cmp_r64_r64(9, 10)
    a.jcc("ae", "_ax_ai_done")
    a.emit(b"\x41\x8A\x01\x41\x88\x00\x49\xFF\xC1\x49\xFF\xC0", "mov al,[r9]; mov [r8],al; inc r9; inc r8")
    a.jmp("_ax_ai_cploop")
    a.label("_ax_ai_done")
    a.leave()
    a.ret()


def _build_elf64_image(machine_code: bytes) -> bytes:
    """Wraps flat position-fixed x86-64 code (loaded at 0x400078) in a valid static Linux ELF64 executable."""
    total_size = ELF_CODE_OFF + len(machine_code)
    entry_vaddr = ELF_LOAD_VADDR + ELF_CODE_OFF

    ehdr = struct.pack(
        "<16sHHIQQQIHHHHHH",
        b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 8,  # EI_CLASS=64, EI_DATA=LE, EV_CURRENT=1
        2,              # ET_EXEC
        62,             # EM_X86_64
        1,              # EV_CURRENT
        entry_vaddr,    # e_entry
        ELF_HDR_SIZE,   # e_phoff
        0,              # e_shoff
        0,              # e_flags
        ELF_HDR_SIZE,   # e_ehsize (64)
        ELF_PHDR_SIZE,  # e_phentsize (56)
        1,              # e_phnum
        0, 0, 0,        # e_shentsize, e_shnum, e_shstrndx
    )
    phdr = struct.pack(
        "<IIQQQQQQ",
        1,              # PT_LOAD
        5,              # PF_R | PF_X (RX executable segment)
        0,              # p_offset
        ELF_LOAD_VADDR, # p_vaddr
        ELF_LOAD_VADDR, # p_paddr
        total_size,     # p_filesz
        total_size,     # p_memsz
        0x1000,         # p_align
    )
    assert len(ehdr) == ELF_HDR_SIZE and len(phdr) == ELF_PHDR_SIZE
    return ehdr + phdr + machine_code


def generate_x86_64_elf(prog: ProgramAST) -> X86BuildArtifact:
    """
    Directly compiles a verified AXIOM-0 `ProgramAST` into a standalone Linux `x86-64`
    ELF64 executable binary with ZERO external compiler/assembler/linker dependencies!
    """
    if not prog.nodes:
        raise CodegenSecurityError("Cannot emit x86-64 ELF for program with 0 @nodes")

    a = X86_64Assembler()
    node_map = {n.name: n for n in prog.nodes}
    entry_node = prog.nodes[0]
    entry_params = [(pn, pt) for pn, pt in entry_node.inputs if "@cap" not in pt and "Str" not in pt]
    if len(entry_params) > 6:
        raise CodegenSecurityError("x86-64 direct backend supports up to 6 scalar parameters")

    # 1. `_start` entry point at 0x400078
    a.label("_start")
    # Save initial rsp in r13 (callee-saved): [r13] = argc, [r13+8] = argv[0], [r13+16+i*8] = argv[1+i]
    a.mov_r64_r64(13, 4)
    # Allocate aligned stack frame to store up to 6 parsed integer arguments at [rsp + i*8]
    a.emit(b"\x48\x83\xE4\xF0", "and rsp, -16")
    a.sub_rsp_imm32(64)

    for i in range(len(entry_params)):
        # Default arg[i] = 0
        a.mov_r64_imm64(0, 0)
        a.emit(b"\x48\x89\x44\x24" + bytes([i * 8]), f"mov [rsp+{i*8}], 0")
        # Check argc > i+1
        a.emit(b"\x49\x8B\x45\x00", "mov rax, [r13] (argc)")
        a.cmp_r64_imm8(0, i + 1)
        a.jcc("le", f"_start_arg_done_{i}")
        # rdi = argv[i+1] = [r13 + 16 + i*8]
        a.emit(b"\x49\x8B\x7D" + bytes([16 + i * 8]), f"mov rdi, [r13+{16+i*8}]")
        a.call("_ax_parse_i64")
        a.emit(b"\x48\x89\x44\x24" + bytes([i * 8]), f"mov [rsp+{i*8}], rax")
        a.label(f"_start_arg_done_{i}")

    # Load parsed arguments into System V AMD64 registers (rdi, rsi, rdx, rcx, r8, r9)
    for i in range(len(entry_params)):
        reg = SYSV_ARG_REGS[i]
        rex = a._rex(1, reg >> 3, 0, 0)
        a.emit(bytes([rex, 0x8B, a._modrm(1, reg, 4), 0x24, i * 8]), f"mov r{reg}, [rsp+{i*8}]")

    # Initialize hardware fuel counter in r12 from entry node BUDGET: [Steps<=N]
    entry_fuel = parse_steps_budget(entry_node.budget) or 0
    a.mov_r64_imm64(12, entry_fuel)
    a.call(f"fn_{_c_ident(entry_node.name)}")

    # Print formatted outcome: rdi=rax (val), rsi=rdx (err_code)
    a.mov_r64_r64(7, 0)
    a.mov_r64_r64(6, 2)
    a.call("_ax_print_outcome")

    # sys_exit(rax)
    a.mov_r64_r64(7, 0)
    a.mov_r64_imm64(0, 60)
    a.syscall()

    # 2. Emit built-in freestanding helpers
    _emit_parse_i64_helper(a)
    _emit_print_outcome_helper(a)

    # 3. Compile every `@node` to native x86-64 machine code!
    lbl_ctr = [0]
    def fresh_lbl(pfx: str) -> str:
        lbl_ctr[0] += 1
        return f".L_{pfx}_{lbl_ctr[0]}"

    for node in prog.nodes:
        _compile_node_x86_64(a, node, prog.profile, node_map, fresh_lbl)

    code = a.finalize()
    elf = _build_elf64_image(code)
    return X86BuildArtifact(
        elf_bytes=elf,
        sha256=hashlib.sha256(elf).hexdigest(),
        entry_vaddr=ELF_LOAD_VADDR + ELF_CODE_OFF,
        code_size_bytes=len(code),
        exports=[_c_ident(n.name) for n in prog.nodes],
        disasm_summary="\n".join(a.asm_lines[:120]),
    )


def _compile_node_x86_64(
    a: X86_64Assembler,
    node: NodeDecl,
    profile: str,
    node_map: Dict[str, NodeDecl],
    fresh_lbl,
) -> None:
    """
    Calling convention:
      Inputs: System V AMD64 regs (rdi, rsi, rdx, rcx, r8, r9), r12 = fuel remaining.
      Outputs: rax = return value (int64), rdx = err_code (0 == OK).
    """
    fn_name = f"fn_{_c_ident(node.name)}"
    lbl_ok = f"{fn_name}_ret_ok"
    lbl_err = f"{fn_name}_ret_err"
    dec_scale = get_node_decimal_scale(node) if profile == "@finance" else 0
    dec_factor = (10 ** dec_scale) if dec_scale > 0 else 1
    out_bw = systems_bitwidth(node.out_type) if is_systems_type(node.out_type) else 64
    out_mask = ((1 << out_bw) - 1) if out_bw < 64 else None

    params = [(pn, pt) for pn, pt in node.inputs if "@cap" not in pt and "Str" not in pt]
    if len(params) > 6:
        raise CodegenSecurityError(f"x86-64 direct backend supports up to 6 scalar parameters per @node, got {len(params)} on {node.name}")
    slot_map: Dict[str, int] = {}  # var/reg name -> negative rbp displacement
    next_slot = [1]

    def alloc_slot(name: str) -> int:
        if name not in slot_map:
            slot_map[name] = -8 * next_slot[0]
            next_slot[0] += 1
        return slot_map[name]

    def alloc_temp() -> int:
        d = -8 * next_slot[0]
        next_slot[0] += 1
        return d

    # Pre-allocate parameter slots & instruction slots
    for pn, _ in params:
        alloc_slot(pn)
    for ins in node.body:
        alloc_slot(ins.reg)
        if ins.op == "LOOP":
            lp = parse_loop_args(ins.args)
            if lp:
                for vn, _ in lp.inits:
                    alloc_slot(f"__lp_{ins.reg}_{vn}")
                    alloc_slot(f"__lpnxt_{ins.reg}_{vn}")

    # Reserve generous 16-byte aligned stack frame for parameters, SSA regs, and expression temps
    frame_size = ((next_slot[0] + 32) * 8 + 15) & ~15

    a.label(fn_name)
    a.push_r64(5)          # push rbp
    a.mov_r64_r64(5, 4)    # mov rbp, rsp
    a.sub_rsp_imm32(frame_size)

    # Spill incoming arguments into stack slots (masking @systems unsigned bitwidths)
    for i, (pn, pt) in enumerate(params):
        reg = SYSV_ARG_REGS[i]
        if is_systems_type(pt) and pt.split("<", 1)[0].strip() != "Bytes":
            pw = systems_bitwidth(pt)
            if pw < 64:
                a.mov_r64_r64(0, reg)
                a.mov_r64_imm64(1, (1 << pw) - 1)
                a.and_r64_r64(0, 1)
                a.mov_rbp_disp_r64(slot_map[pn], 0)
                continue
        a.mov_rbp_disp_r64(slot_map[pn], reg)

    def emit_trap(code: int) -> None:
        a.mov_r64_imm64(0, 0)
        a.mov_r64_imm64(2, code)
        a.jmp(lbl_err)

    def emit_expr(expr: str, env_slots: Dict[str, int]) -> None:
        """Evaluates an AST-whitelisted integer expression into `rax` (with overflow trap)."""
        s = rewrite_decimal_literals_to_scaled_ints(expr.strip(), dec_scale) if dec_scale > 0 else expr.strip()
        if not s or any(ch in s for ch in (";", "/*", "*/", "#", "\\", '"', "'")):
            raise CodegenSecurityError(f"Forbidden token in x86-64 expression: '{s}'")
        py_s = re.sub(
            r"%([A-Za-z0-9_]+)", r"__AXR_\1",
            re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))),
        )
        smap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env_slots.items()}
        tree = ast.parse(py_s, mode="eval").body

        def ev(nd: ast.AST) -> None:
            if isinstance(nd, ast.Constant):
                if isinstance(nd.value, bool):
                    a.mov_r64_imm64(0, 1 if nd.value else 0); return
                if isinstance(nd.value, int):
                    a.mov_r64_imm64(0, nd.value); return
                raise CodegenSecurityError(f"Unsupported x86-64 literal: {type(nd.value)}")
            if isinstance(nd, ast.Name):
                if nd.id == "True": a.mov_r64_imm64(0, 1); return
                if nd.id == "False": a.mov_r64_imm64(0, 0); return
                if nd.id not in smap:
                    raise CodegenSecurityError(f"Unknown x86-64 symbol '{nd.id}' in '{expr}'")
                a.mov_r64_rbp_disp(0, smap[nd.id]); return
            if isinstance(nd, ast.UnaryOp):
                ev(nd.operand)
                if isinstance(nd.op, ast.USub):
                    a.neg_r64(0)
                    l_ov = fresh_lbl("ovf")
                    a.jcc("no", l_ov); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(l_ov)
                    return
                if isinstance(nd.op, ast.UAdd): return
                if isinstance(nd.op, ast.Invert): a.not_r64(0); return
                if isinstance(nd.op, ast.Not):
                    a.test_r64_r64(0, 0); a.setcc_al("e"); return
                raise CodegenSecurityError(f"Unsupported unary op: {type(nd.op)}")
            if isinstance(nd, ast.BinOp):
                ev(nd.left)
                a.push_r64(0)
                ev(nd.right)
                a.mov_r64_r64(1, 0)  # rcx = right
                a.pop_r64(0)         # rax = left
                if isinstance(nd.op, ast.Add):
                    a.add_r64_r64(0, 1)
                    if profile != "@systems":
                        l_ok = fresh_lbl("addok"); a.jcc("no", l_ok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(l_ok)
                elif isinstance(nd.op, ast.Sub):
                    a.sub_r64_r64(0, 1)
                    if profile != "@systems":
                        l_ok = fresh_lbl("subok"); a.jcc("no", l_ok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(l_ok)
                elif isinstance(nd.op, ast.Mult):
                    a.imul_r64_r64(0, 1)
                    if profile != "@systems":
                        l_ok = fresh_lbl("mulok"); a.jcc("no", l_ok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(l_ok)
                elif isinstance(nd.op, ast.BitAnd): a.and_r64_r64(0, 1)
                elif isinstance(nd.op, ast.BitOr): a.or_r64_r64(0, 1)
                elif isinstance(nd.op, ast.BitXor): a.xor_r64_r64(0, 1)
                else:
                    raise CodegenSecurityError(f"Unsupported binop in x86-64 expr: {type(nd.op)}")
                return
            if isinstance(nd, ast.BoolOp):
                is_and = isinstance(nd.op, ast.And)
                l_end = fresh_lbl("bool_end")
                ev(nd.values[0])
                a.test_r64_r64(0, 0); a.setcc_al("ne")
                for v in nd.values[1:]:
                    a.test_r64_r64(0, 0)
                    a.jcc("z" if is_and else "nz", l_end)
                    ev(v)
                    a.test_r64_r64(0, 0); a.setcc_al("ne")
                a.label(l_end)
                return
            if isinstance(nd, ast.Compare):
                cmap = {ast.Eq: "e", ast.NotEq: "ne", ast.Lt: "l", ast.LtE: "le", ast.Gt: "g", ast.GtE: "ge"}
                l_false = fresh_lbl("cmp_f")
                l_done = fresh_lbl("cmp_d")
                ev(nd.left)
                for co, comp in zip(nd.ops, nd.comparators):
                    cc = cmap.get(type(co))
                    if not cc: raise CodegenSecurityError(f"Unsupported comparator: {type(co)}")
                    a.push_r64(0)
                    ev(comp)
                    a.mov_r64_r64(1, 0)  # rcx = right
                    a.pop_r64(0)         # rax = left
                    a.cmp_r64_r64(0, 1)
                    a.setcc_al(cc)
                    a.test_r64_r64(0, 0)
                    a.jcc("z", l_false)
                    a.mov_r64_r64(0, 1)  # carry right for chained cmp
                a.mov_r64_imm64(0, 1)
                a.jmp(l_done)
                a.label(l_false)
                a.mov_r64_imm64(0, 0)
                a.label(l_done)
                return
            if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("max", "min") and len(nd.args) == 2:
                ev(nd.args[0]); a.push_r64(0)
                ev(nd.args[1]); a.mov_r64_r64(1, 0); a.pop_r64(0)  # rax=a, rcx=b
                a.cmp_r64_r64(0, 1)
                a.cmov_rax_rcx("l" if nd.func.id == "max" else "g")
                return
            raise CodegenSecurityError(f"Unsupported x86-64 AST node: {type(nd).__name__}")

        ev(tree)

    reg_types = {pn: pt.split("<Origin:", 1)[0].strip() for pn, pt in params}
    has_self_rec = any(i2.op == "CALL" and i2.args.split()[0] == node.name for i2 in node.body)

    for ins in node.body:
        op, args, dst_disp = ins.op, ins.args.strip(), slot_map[ins.reg]
        if op in ("CONST", "VAL"):
            emit_expr(args, slot_map)
            if profile == "@systems" and out_mask is not None:
                a.mov_r64_imm64(1, out_mask); a.and_r64_r64(0, 1)
            a.mov_rbp_disp_r64(dst_disp, 0)
            reg_types[ins.reg] = node.out_type if profile == "@systems" else "Int64"
        elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            emit_expr(ps[0], slot_map); a.push_r64(0)
            emit_expr(ps[1], slot_map); a.mov_r64_r64(1, 0); a.pop_r64(0)
            if op in ("ADD", "DADD"): a.add_r64_r64(0, 1)
            elif op in ("SUB", "DSUB"): a.sub_r64_r64(0, 1)
            else: a.imul_r64_r64(0, 1)
            if profile != "@systems":
                l_ok = fresh_lbl("aok"); a.jcc("no", l_ok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(l_ok)
            elif out_mask is not None:
                a.mov_r64_imm64(1, out_mask); a.and_r64_r64(0, 1)
            a.mov_rbp_disp_r64(dst_disp, 0)
        elif op == "DMUL":
            # Phase 23 (P1-19): exact 128-bit scaled multiply (Spec 2.3),
            # matching C11 __int128: |a*b| in rdx:rax, divide by 10^S,
            # trap (1, 1005) iff the quotient leaves Int64.
            ps = [p.strip() for p in args.strip("[]").split(",")]
            emit_expr(ps[0], slot_map); a.push_r64(0)
            emit_expr(ps[1], slot_map); a.mov_r64_r64(1, 0); a.pop_r64(0)  # rax=a rcx=b
            a.mov_r64_r64(8, 0); a.sar_r64_imm8(8, 63)
            a.mov_r64_r64(9, 1); a.sar_r64_imm8(9, 63); a.xor_r64_r64(8, 9)  # r8 = sign mask
            a.mov_r64_r64(10, 0); a.sar_r64_imm8(10, 63); a.xor_r64_r64(0, 10); a.sub_r64_r64(0, 10)  # rax=|a|
            a.mov_r64_r64(11, 1); a.sar_r64_imm8(11, 63); a.xor_r64_r64(1, 11); a.sub_r64_r64(1, 11)  # rcx=|b|
            a.mul_r64(1)  # rdx:rax = |a|*|b|
            a.mov_r64_imm64(1, dec_factor)
            a.push_r64(0)  # save lo
            a.mov_r64_r64(0, 2); a.mov_r64_imm64(2, 0); a.div_r64(1)  # rax=q_hi rdx=rem
            l_qok = fresh_lbl("dmqok"); a.test_r64_r64(0, 0); a.jcc("z", l_qok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(l_qok)
            a.pop_r64(0); a.div_r64(1)  # rax=q_lo
            l_done = fresh_lbl("dmdone"); l_pos = fresh_lbl("dmpos")
            a.mov_r64_imm64(10, (1 << 63) - 1)
            a.cmp_r64_imm8(8, 0); a.jcc("ge", l_pos)
            a.mov_r64_imm64(10, 1 << 63); a.cmp_r64_r64(0, 10); a.jcc("be", l_done); emit_trap(AX_ERR_ARITH_OVERFLOW)
            a.label(l_pos)
            a.cmp_r64_r64(0, 10); a.jcc("be", l_done); emit_trap(AX_ERR_ARITH_OVERFLOW)
            a.label(l_done)
            a.cmp_r64_imm8(8, 0); l_nz = fresh_lbl("dmnz"); a.jcc("ge", l_nz); a.neg_r64(0); a.label(l_nz)
            a.mov_rbp_disp_r64(dst_disp, 0)
        elif op == "DDIV":
            # Phase 23 (P1-19): exact 128-bit numerator (Spec 2.3):
            # |a|*10^S in rdx:rax, unsigned div by |b| with the
            # hi>=|b| pre-check (quotient would exceed u64), then
            # the signed Int64 range check. Mirrors C11 __int128.
            ps = [p.strip() for p in args.strip("[]").split(",")]
            emit_expr(ps[0], slot_map); a.push_r64(0)
            emit_expr(ps[1], slot_map); a.mov_r64_r64(1, 0); a.pop_r64(0)  # rax=a rcx=b
            l_dnz = fresh_lbl("ddnz"); a.test_r64_r64(1, 1); a.jcc("nz", l_dnz); emit_trap(AX_ERR_DIV_BY_ZERO); a.label(l_dnz)
            a.mov_r64_r64(8, 0); a.sar_r64_imm8(8, 63)
            a.mov_r64_r64(9, 1); a.sar_r64_imm8(9, 63); a.xor_r64_r64(8, 9)
            a.mov_r64_r64(10, 0); a.sar_r64_imm8(10, 63); a.xor_r64_r64(0, 10); a.sub_r64_r64(0, 10)
            a.mov_r64_r64(11, 1); a.sar_r64_imm8(11, 63); a.xor_r64_r64(1, 11); a.sub_r64_r64(1, 11)
            a.mov_r64_imm64(10, dec_factor); a.mul_r64(10)  # rdx:rax = |a|*10^S
            l_dok = fresh_lbl("ddok"); a.cmp_r64_r64(2, 1); a.jcc("b", l_dok); emit_trap(AX_ERR_ARITH_OVERFLOW); a.label(l_dok)
            a.div_r64(1)  # rax=quotient magnitude (fits u64 by pre-check)
            l_ddone = fresh_lbl("dddone"); l_dpos = fresh_lbl("ddpos")
            a.mov_r64_imm64(10, (1 << 63) - 1)
            a.cmp_r64_imm8(8, 0); a.jcc("ge", l_dpos)
            a.mov_r64_imm64(10, 1 << 63); a.cmp_r64_r64(0, 10); a.jcc("be", l_ddone); emit_trap(AX_ERR_ARITH_OVERFLOW)
            a.label(l_dpos)
            a.cmp_r64_r64(0, 10); a.jcc("be", l_ddone); emit_trap(AX_ERR_ARITH_OVERFLOW)
            a.label(l_ddone)
            a.cmp_r64_imm8(8, 0); l_dnz2 = fresh_lbl("ddnz2"); a.jcc("ge", l_dnz2); a.neg_r64(0); a.label(l_dnz2)
            a.mov_rbp_disp_r64(dst_disp, 0)
        elif op == "DIV":
            ps = [p.strip() for p in args.strip("[]").split(",")]
            emit_expr(ps[0], slot_map)
            a.push_r64(0)
            emit_expr(ps[1], slot_map); a.mov_r64_r64(1, 0); a.pop_r64(0)  # rax=num, rcx=den
            l_nz = fresh_lbl("divnz"); a.test_r64_r64(1, 1); a.jcc("nz", l_nz); emit_trap(AX_ERR_DIV_BY_ZERO); a.label(l_nz)
            # Check INT64_MIN / -1
            l_safe = fresh_lbl("divsafe")
            a.mov_r64_imm64(2, 1 << 63); a.cmp_r64_r64(0, 2); a.jcc("ne", l_safe)
            a.cmp_r64_imm8(1, -1); a.jcc("ne", l_safe)
            emit_trap(AX_ERR_ARITH_OVERFLOW)
            a.label(l_safe)
            a.cqo(); a.idiv_r64(1)
            a.mov_rbp_disp_r64(dst_disp, 0)
        elif op in ("EQ", "LT", "GT"):
            ps = [p.strip() for p in args.strip("[]").split(",")]
            emit_expr(ps[0], slot_map); a.push_r64(0)
            emit_expr(ps[1], slot_map); a.mov_r64_r64(1, 0); a.pop_r64(0)
            a.cmp_r64_r64(0, 1); a.setcc_al({"EQ": "e", "LT": "l", "GT": "g"}[op])
            a.mov_rbp_disp_r64(dst_disp, 0)
        elif op in ("BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR"):
            ps = [p.strip() for p in args.strip("[]").split(",") if p.strip()]
            lhs_t = reg_types.get(ps[0], node.out_type)
            bw = systems_bitwidth(lhs_t) if is_systems_type(lhs_t) else out_bw
            mask = ((1 << bw) - 1) if bw < 64 else None
            if op == "BNOT":
                emit_expr(ps[0], slot_map); a.not_r64(0)
            else:
                emit_expr(ps[0], slot_map); a.push_r64(0)
                emit_expr(ps[1], slot_map); a.mov_r64_r64(1, 0); a.pop_r64(0)
                if op == "BAND": a.and_r64_r64(0, 1)
                elif op == "BOR": a.or_r64_r64(0, 1)
                elif op == "BXOR": a.xor_r64_r64(0, 1)
                else:
                    l_sok = fresh_lbl("shok")
                    a.mov_r64_imm64(2, bw); a.cmp_r64_r64(1, 2); a.jcc("b", l_sok)
                    emit_trap(AX_ERR_SHIFT_OOB)
                    a.label(l_sok)
                    if mask is not None:
                        a.mov_r64_imm64(2, mask); a.and_r64_r64(0, 2)
                    if op == "SHL": a.shl_r64_cl(0)
                    else: a.shr_r64_cl(0)
            if mask is not None:
                a.mov_r64_imm64(1, mask); a.and_r64_r64(0, 1)
            a.mov_rbp_disp_r64(dst_disp, 0)
            reg_types[ins.reg] = lhs_t if is_systems_type(lhs_t) else node.out_type
        elif op == "GUARD":
            cond_raw, else_raw = args.split("ELSE", 1)
            emit_expr(cond_raw.strip(), slot_map)
            l_pass = fresh_lbl("gpass")
            a.test_r64_r64(0, 0); a.jcc("nz", l_pass)
            et = else_raw.strip()
            m_ok = re.match(r"^RET\s+(.+)$", et)
            if m_ok and has_self_rec and not any(et.startswith(f"RET {kw}") for kw in ("Err", "Rejected", "Escalated")):
                emit_expr(m_ok.group(1).strip(), slot_map)
                a.jmp(lbl_ok)
            else:
                emit_trap(AX_ERR_GUARD_FAILED)
            a.label(l_pass)
            a.mov_r64_imm64(0, 1); a.mov_rbp_disp_r64(dst_disp, 0)
        elif op == "LOOP":
            lp = parse_loop_args(args)
            loop_env = dict(slot_map)
            for vn, vinit in lp.inits:
                sl = slot_map[f"__lp_{ins.reg}_{vn}"]
                loop_env[vn] = sl
                emit_expr(vinit, slot_map)
                a.mov_rbp_disp_r64(sl, 0)
            l_head, l_exit = fresh_lbl("lp_head"), fresh_lbl("lp_exit")
            a.label(l_head)
            emit_expr(lp.cond, loop_env)
            a.test_r64_r64(0, 0); a.jcc("z", l_exit)
            # Hardware fuel check on r12!
            l_fok = fresh_lbl("fok")
            a.test_r64_r64(12, 12); a.jcc("nz", l_fok)
            emit_trap(AX_ERR_FUEL_EXHAUSTED)
            a.label(l_fok)
            a.dec_r64(12)
            for vn, vnext in lp.steps:
                emit_expr(vnext, loop_env)
                a.mov_rbp_disp_r64(slot_map[f"__lpnxt_{ins.reg}_{vn}"], 0)
            for vn, _ in lp.steps:
                a.mov_r64_rbp_disp(0, slot_map[f"__lpnxt_{ins.reg}_{vn}"])
                a.mov_rbp_disp_r64(loop_env[vn], 0)
            a.jmp(l_head)
            a.label(l_exit)
            emit_expr(lp.yield_expr, loop_env)
            if profile == "@systems" and out_mask is not None:
                a.mov_r64_imm64(1, out_mask); a.and_r64_r64(0, 1)
            a.mov_rbp_disp_r64(dst_disp, 0)
        elif op == "CALL":
            tgt = args.split()[0]
            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
            ral = [x.strip() for x in inner.split(",") if x.strip()]
            if tgt not in node_map:
                raise CodegenSecurityError(f"Direct x86-64 backend only supports local @node CALLs, got '{tgt}'")
            if len(ral) > 6:
                raise CodegenSecurityError(f"x86-64 direct backend supports up to 6 CALL args, got {len(ral)} on '{tgt}'")
            # Phase 23: fuel is spent on every CALL hop (mutual recursion
            # also terminates), mirroring the native evaluator.
            l_rf = fresh_lbl("rfok")
            a.test_r64_r64(12, 12); a.jcc("nz", l_rf)
            emit_trap(AX_ERR_FUEL_EXHAUSTED)
            a.label(l_rf)
            a.dec_r64(12)
            # Evaluate args onto stack first, then pop into SysV regs
            for x in ral:
                emit_expr(x, slot_map); a.push_r64(0)
            for i in range(len(ral) - 1, -1, -1):
                a.pop_r64(SYSV_ARG_REGS[i])
            a.call(f"fn_{_c_ident(tgt)}")
            l_cok = fresh_lbl("callok")
            a.test_r64_r64(2, 2); a.jcc("z", l_cok)
            a.jmp(lbl_err)
            a.label(l_cok)
            a.mov_rbp_disp_r64(dst_disp, 0)
        else:
            raise CodegenSecurityError(f"Opcode '{op}' not supported in freestanding x86-64 backend")

    ret_slot = alloc_temp()
    # RET expression
    m_wrap = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", node.ret_expr.strip())
    if m_wrap and m_wrap.group(1) in ("Err", "Rejected", "Escalated"):
        emit_trap(AX_ERR_GUARD_FAILED)
    else:
        emit_expr(m_wrap.group(2).strip() if m_wrap else node.ret_expr.strip(), slot_map)
        if profile == "@systems" and out_mask is not None:
            a.mov_r64_imm64(1, out_mask); a.and_r64_r64(0, 1)

    a.label(lbl_ok)
    if node.proof_tier == DeclaredTier.RUNTIME_CHECKED and node.spec.post:
        a.mov_rbp_disp_r64(ret_slot, 0)
        for raw_post in node.spec.post:
            out_v, prop = "OUT", raw_post.strip()
            if "=>" in prop:
                lh, rh = prop.split("=>", 1)
                mb = re.search(r"\(([A-Za-z_][A-Za-z0-9_]*)\)", lh)
                if mb: out_v = mb.group(1)
                prop = rh.strip()
            emit_expr(prop, {**slot_map, "OUT": ret_slot, out_v: ret_slot})
            l_pok = fresh_lbl("post_ok")
            a.test_r64_r64(0, 0); a.jcc("nz", l_pok)
            a.mov_r64_rbp_disp(0, ret_slot); a.mov_r64_imm64(2, AX_ERR_POST_VIOLATED); a.jmp(lbl_err)
            a.label(l_pok)
        a.mov_r64_rbp_disp(0, ret_slot)
    a.mov_r64_imm64(2, AX_ERR_NONE)
    a.label(lbl_err)
    a.leave()
    a.ret()
