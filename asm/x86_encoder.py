"""
Neon K-0 — x86_64 Instruction Encoder
Converts assembly instructions → raw machine code bytes
No NASM required.

Supported:
  - MOV reg, imm64
  - MOV reg, reg
  - MOV [mem], reg
  - MOV reg, [mem]
  - ADD, SUB, IMUL, IDIV
  - AND, OR, XOR, NOT, NEG
  - SHL, SHR, SAR
  - CMP, TEST
  - PUSH, POP
  - CALL, RET
  - JMP, JZ, JNZ, JE, JNE, JL, JG, JLE, JGE
  - SETCC (sete, setne, setl, setg, setle, setge)
  - MOVZX, MOVSX
  - LEA
  - SYSCALL
  - NOP
  - CQO
"""

import struct
from typing import List, Optional, Tuple, Dict


# ─── Register encoding ────────────────────────────────────────────────────────

# (code, is_extended, size_bits)
REG64 = {
    'rax': (0, False), 'rcx': (1, False), 'rdx': (2, False), 'rbx': (3, False),
    'rsp': (4, False), 'rbp': (5, False), 'rsi': (6, False), 'rdi': (7, False),
    'r8':  (0, True),  'r9':  (1, True),  'r10': (2, True),  'r11': (3, True),
    'r12': (4, True),  'r13': (5, True),  'r14': (6, True),  'r15': (7, True),
}

REG32 = {
    'eax': (0, False), 'ecx': (1, False), 'edx': (2, False), 'ebx': (3, False),
    'esp': (4, False), 'ebp': (5, False), 'esi': (6, False), 'edi': (7, False),
}

REG8 = {
    'al': (0, False), 'cl': (1, False), 'dl': (2, False), 'bl': (3, False),
}

ALL_REGS = {**REG64, **REG32, **REG8}

def reg_info(name: str):
    """Returns (code, is_extended, size) for a register name."""
    name = name.lower()
    if name in REG64:
        c, ext = REG64[name]
        return c, ext, 64
    if name in REG32:
        c, ext = REG32[name]
        return c, ext, 32
    if name in REG8:
        c, ext = REG8[name]
        return c, ext, 8
    raise ValueError(f"Unknown register: {name}")

def is_reg(name: str) -> bool:
    return name.lower() in ALL_REGS


# ─── REX prefix ───────────────────────────────────────────────────────────────

def rex(w=0, r=0, x=0, b=0) -> Optional[int]:
    """Build REX prefix byte. Returns None if not needed."""
    val = 0x40 | (w << 3) | (r << 2) | (x << 1) | b
    return val if val != 0x40 else None

def rex_needed(w, r_ext, b_ext, force=False):
    val = 0x40 | (w << 3) | (r_ext << 2) | (0) | (b_ext)
    if val != 0x40 or force:
        return bytes([val])
    return b''


# ─── ModRM / SIB ─────────────────────────────────────────────────────────────

def modrm(mod: int, reg: int, rm: int) -> int:
    return ((mod & 3) << 6) | ((reg & 7) << 3) | (rm & 7)

def modrm_rr(dst_code: int, src_code: int) -> int:
    """Register-register ModRM (mod=11)."""
    return modrm(3, src_code, dst_code)


# ─── Immediate packing ────────────────────────────────────────────────────────

def imm8(v: int)  -> bytes:
    v = v & 0xFF
    if v > 127: v -= 256
    return struct.pack('<b', v)
def imm16(v: int) -> bytes:
    v = v & 0xFFFF
    if v > 32767: v -= 65536
    return struct.pack('<h', v)
def imm32(v: int) -> bytes:
    v = v & 0xFFFFFFFF
    if v > 2147483647: v -= 4294967296
    return struct.pack('<i', v)
def imm64(v: int) -> bytes: return struct.pack('<q', v & 0xFFFFFFFFFFFFFFFF)

def uimm8(v: int)  -> bytes: return struct.pack('<B', v & 0xFF)
def uimm32(v: int) -> bytes: return struct.pack('<I', v & 0xFFFFFFFF)

def fits_imm8(v: int)  -> bool: return -128 <= v <= 127
def fits_imm32(v: int) -> bool: return -2147483648 <= v <= 2147483647


# ─── Encoder class ────────────────────────────────────────────────────────────

class Encoder:
    """
    Encodes x86_64 instructions to bytes.
    Also tracks labels and fixups for jump patching.
    """

    def __init__(self):
        self.buf:     bytearray         = bytearray()
        self.labels:  Dict[str, int]    = {}   # label → offset
        self.fixups:  List[Tuple]       = []   # (offset, label, type, base)
        # type: 'rel32', 'rel8', 'abs64'

    def pos(self) -> int:
        return len(self.buf)

    def emit(self, *bs) -> 'Encoder':
        for b in bs:
            if isinstance(b, (bytes, bytearray)):
                self.buf.extend(b)
            elif isinstance(b, int):
                self.buf.append(b & 0xFF)
            elif b is None:
                pass
        return self

    # ── Labels ────────────────────────────────────────────────────────────────

    def define_label(self, name: str):
        if name in self.labels:
            raise ValueError(f"Duplicate label: {name}")
        self.labels[name] = self.pos()

    def label_offset(self, name: str) -> Optional[int]:
        return self.labels.get(name)

    # ── Fixups ────────────────────────────────────────────────────────────────

    def add_fixup(self, label: str, typ: str):
        """Record that current position needs patching."""
        self.fixups.append((self.pos(), label, typ, self.pos()))

    def resolve_fixups(self):
        """Patch all forward/backward jumps."""
        for (fix_pos, label, typ, base) in self.fixups:
            if label not in self.labels:
                raise ValueError(f"Undefined label: '{label}'")
            target = self.labels[label]
            if typ == 'rel32':
                # rel32: instruction after fixup is at fix_pos+4
                rel = target - (fix_pos + 4)
                struct.pack_into('<i', self.buf, fix_pos, rel)
            elif typ == 'rel8':
                rel = target - (fix_pos + 1)
                if not fits_imm8(rel):
                    raise ValueError(
                        f"rel8 overflow for label '{label}': {rel}"
                    )
                struct.pack_into('<b', self.buf, fix_pos, rel)
            elif typ == 'abs64':
                struct.pack_into('<Q', self.buf, fix_pos, target)

    # ── NOP ───────────────────────────────────────────────────────────────────

    def nop(self):
        self.emit(0x90)

    # ── SYSCALL ───────────────────────────────────────────────────────────────

    def syscall(self):
        self.emit(0x0F, 0x05)

    # ── RET ───────────────────────────────────────────────────────────────────

    def ret(self):
        self.emit(0xC3)

    # ── PUSH / POP ────────────────────────────────────────────────────────────

    def push_reg(self, reg: str):
        c, ext, sz = reg_info(reg)
        if ext:
            self.emit(0x41)           # REX.B
        self.emit(0x50 | c)

    def pop_reg(self, reg: str):
        c, ext, sz = reg_info(reg)
        if ext:
            self.emit(0x41)
        self.emit(0x58 | c)

    def push_imm32(self, v: int):
        if fits_imm8(v):
            self.emit(0x6A, *imm8(v))
        else:
            self.emit(0x68, *imm32(v))

    # ── MOV ───────────────────────────────────────────────────────────────────

    def mov_reg_imm64(self, dst: str, value: int):
        """MOV reg, imm64"""
        c, ext, sz = reg_info(dst)
        if sz == 64:
            if 0 <= value <= 0xFFFFFFFF and not ext:
                # 32-bit zero-extended (shorter encoding)
                if ext:
                    self.emit(rex(w=0, b=1))
                self.emit(0xB8 | c, *uimm32(value))
            else:
                self.emit(*rex_needed(1, 0, int(ext)))
                self.emit(0xB8 | c, *imm64(value))
        elif sz == 32:
            if ext:
                self.emit(rex(b=int(ext)))
            self.emit(0xB8 | c, *uimm32(value & 0xFFFFFFFF))
        elif sz == 8:
            self.emit(0xB0 | c, *uimm8(value & 0xFF))

    def mov_reg_reg(self, dst: str, src: str):
        """MOV dst, src (both 64-bit)"""
        dc, d_ext, dsz = reg_info(dst)
        sc, s_ext, ssz = reg_info(src)
        if dsz == 64 and ssz == 64:
            rx = rex(w=1, r=int(s_ext), b=int(d_ext))
            self.emit(rx, 0x89, modrm(3, sc, dc))
        elif dsz == 32 and ssz == 32:
            if d_ext or s_ext:
                self.emit(rex(r=int(s_ext), b=int(d_ext)))
            self.emit(0x89, modrm(3, sc, dc))
        elif dsz == 8 and ssz == 8:
            self.emit(0x88, modrm(3, sc, dc))
        else:
            raise ValueError(f"MOV size mismatch: {dst}({dsz}) ← {src}({ssz})")

    def mov_mem_reg(self, base: str, offset: int, src: str):
        """MOV [base+offset], src"""
        bc, b_ext, _ = reg_info(base)
        sc, s_ext, ssz = reg_info(src)
        w = 1 if ssz == 64 else 0
        self.emit(*rex_needed(w, int(s_ext), int(b_ext)))
        op = 0x89 if ssz >= 32 else 0x88
        self._emit_modrm_mem(op, sc, bc, offset)

    def mov_reg_mem(self, dst: str, base: str, offset: int):
        """MOV dst, [base+offset]"""
        dc, d_ext, dsz = reg_info(dst)
        bc, b_ext, _ = reg_info(base)
        w = 1 if dsz == 64 else 0
        self.emit(*rex_needed(w, int(d_ext), int(b_ext)))
        op = 0x8B if dsz >= 32 else 0x8A
        self._emit_modrm_mem(op, dc, bc, offset)

    def lea_reg_mem(self, dst: str, base: str, offset: int):
        """LEA dst, [base+offset]"""
        dc, d_ext, dsz = reg_info(dst)
        bc, b_ext, _ = reg_info(base)
        self.emit(*rex_needed(1, int(d_ext), int(b_ext)))
        self._emit_modrm_mem(0x8D, dc, bc, offset)

    def lea_reg_rip(self, dst: str, label: str):
        """LEA dst, [rip + disp32]  — used for data addressing"""
        dc, d_ext, _ = reg_info(dst)
        self.emit(*rex_needed(1, int(d_ext), 0))
        self.emit(0x8D, modrm(0, dc, 5))   # mod=00, rm=101 = RIP-rel
        self.add_fixup(label, 'rel32')
        self.emit(0x00, 0x00, 0x00, 0x00)  # placeholder

    def _emit_modrm_mem(self, op: int, reg_code: int, base_code: int, offset: int):
        """Helper: emit opcode + ModRM + optional SIB + disp for [base+offset]."""
        if base_code == 4:  # rsp/r12 needs SIB
            sib = (0 << 6) | (4 << 3) | 4   # scale=1, idx=none, base=rsp
            if offset == 0:
                self.emit(op, modrm(0, reg_code, 4), sib)
            elif fits_imm8(offset):
                self.emit(op, modrm(1, reg_code, 4), sib, *imm8(offset))
            else:
                self.emit(op, modrm(2, reg_code, 4), sib, *imm32(offset))
        elif base_code == 5 and offset == 0:  # rbp/r13 needs disp8=0
            self.emit(op, modrm(1, reg_code, base_code), 0x00)
        elif offset == 0:
            self.emit(op, modrm(0, reg_code, base_code))
        elif fits_imm8(offset):
            self.emit(op, modrm(1, reg_code, base_code), *imm8(offset))
        else:
            self.emit(op, modrm(2, reg_code, base_code), *imm32(offset))

    # ── Arithmetic ────────────────────────────────────────────────────────────

    def _alu_rr(self, op_ext: int, dst: str, src: str):
        """Generic ALU reg,reg: ADD(0), OR(1), AND(4), SUB(5), XOR(6), CMP(7)"""
        dc, d_ext, dsz = reg_info(dst)
        sc, s_ext, ssz = reg_info(src)
        self.emit(*rex_needed(1, int(s_ext), int(d_ext)))
        self.emit(0x01 | (op_ext << 3), modrm(3, sc, dc))

    def _alu_ri(self, op_ext: int, dst: str, value: int):
        """Generic ALU reg,imm"""
        dc, d_ext, dsz = reg_info(dst)
        self.emit(*rex_needed(1, 0, int(d_ext)))
        if fits_imm8(value):
            self.emit(0x83, modrm(3, op_ext, dc), *imm8(value))
        else:
            self.emit(0x81, modrm(3, op_ext, dc), *imm32(value))

    def add_rr(self, dst: str, src: str):  self._alu_rr(0, dst, src)
    def or_rr (self, dst: str, src: str):  self._alu_rr(1, dst, src)
    def and_rr(self, dst: str, src: str):  self._alu_rr(4, dst, src)
    def sub_rr(self, dst: str, src: str):  self._alu_rr(5, dst, src)
    def xor_rr(self, dst: str, src: str):  self._alu_rr(6, dst, src)
    def cmp_rr(self, dst: str, src: str):  self._alu_rr(7, dst, src)

    def add_ri(self, dst: str, v: int):    self._alu_ri(0, dst, v)
    def or_ri (self, dst: str, v: int):    self._alu_ri(1, dst, v)
    def and_ri(self, dst: str, v: int):    self._alu_ri(4, dst, v)
    def sub_ri(self, dst: str, v: int):    self._alu_ri(5, dst, v)
    def xor_ri(self, dst: str, v: int):    self._alu_ri(6, dst, v)
    def cmp_ri(self, dst: str, v: int):    self._alu_ri(7, dst, v)

    def test_rr(self, dst: str, src: str):
        dc, d_ext, _ = reg_info(dst)
        sc, s_ext, _ = reg_info(src)
        self.emit(*rex_needed(1, int(s_ext), int(d_ext)))
        self.emit(0x85, modrm(3, sc, dc))

    def test_ri(self, dst: str, v: int):
        dc, d_ext, _ = reg_info(dst)
        self.emit(*rex_needed(1, 0, int(d_ext)))
        if dc == 0 and not d_ext:   # rax short form
            self.emit(0xA9, *imm32(v))
        else:
            self.emit(0xF7, modrm(3, 0, dc), *imm32(v))

    def imul_rr(self, dst: str, src: str):
        """IMUL dst, src  (dst = dst * src)"""
        dc, d_ext, _ = reg_info(dst)
        sc, s_ext, _ = reg_info(src)
        self.emit(*rex_needed(1, int(d_ext), int(s_ext)))
        self.emit(0x0F, 0xAF, modrm(3, dc, sc))

    def idiv_r(self, src: str):
        """IDIV src  (rdx:rax / src → rax=quot, rdx=rem)"""
        sc, s_ext, _ = reg_info(src)
        self.emit(*rex_needed(1, 0, int(s_ext)))
        self.emit(0xF7, modrm(3, 7, sc))

    def cqo(self):
        """CQO — sign-extend rax into rdx:rax"""
        self.emit(0x48, 0x99)

    def neg_r(self, reg: str):
        c, ext, _ = reg_info(reg)
        self.emit(*rex_needed(1, 0, int(ext)))
        self.emit(0xF7, modrm(3, 3, c))

    def not_r(self, reg: str):
        c, ext, _ = reg_info(reg)
        self.emit(*rex_needed(1, 0, int(ext)))
        self.emit(0xF7, modrm(3, 2, c))

    # ── Shifts ────────────────────────────────────────────────────────────────

    def _shift(self, op_ext: int, reg: str, count):
        c, ext, _ = reg_info(reg)
        self.emit(*rex_needed(1, 0, int(ext)))
        if count == 1:
            self.emit(0xD1, modrm(3, op_ext, c))
        elif isinstance(count, int):
            self.emit(0xC1, modrm(3, op_ext, c), *uimm8(count))
        else:  # cl register
            self.emit(0xD3, modrm(3, op_ext, c))

    def shl(self, reg: str, count): self._shift(4, reg, count)
    def shr(self, reg: str, count): self._shift(5, reg, count)
    def sar(self, reg: str, count): self._shift(7, reg, count)

    # ── SETCC ─────────────────────────────────────────────────────────────────

    def _setcc(self, opcode2: int, reg: str):
        c, ext, _ = reg_info(reg)
        if ext:
            self.emit(rex(b=1))
        self.emit(0x0F, opcode2, modrm(3, 0, c))

    def sete (self, r): self._setcc(0x94, r)
    def setne(self, r): self._setcc(0x95, r)
    def setl (self, r): self._setcc(0x9C, r)
    def setge(self, r): self._setcc(0x9D, r)
    def setle(self, r): self._setcc(0x9E, r)
    def setg (self, r): self._setcc(0x9F, r)

    # ── MOVZX / MOVSX ─────────────────────────────────────────────────────────

    def movzx_r64_r8(self, dst: str, src: str):
        """MOVZX dst64, src8"""
        dc, d_ext, _ = reg_info(dst)
        sc, s_ext, _ = reg_info(src)
        self.emit(*rex_needed(1, int(d_ext), int(s_ext)))
        self.emit(0x0F, 0xB6, modrm(3, dc, sc))

    def movsx_r64_r32(self, dst: str, src: str):
        """MOVSXD dst64, src32"""
        dc, d_ext, _ = reg_info(dst)
        sc, s_ext, _ = reg_info(src)
        self.emit(*rex_needed(1, int(d_ext), int(s_ext)))
        self.emit(0x63, modrm(3, dc, sc))

    def movsx_r64_mem32(self, dst: str, base: str, offset: int):
        """MOVSXD dst64, [base+offset]"""
        dc, d_ext, _ = reg_info(dst)
        bc, b_ext, _ = reg_info(base)
        self.emit(*rex_needed(1, int(d_ext), int(b_ext)))
        self._emit_modrm_mem(0x63, dc, bc, offset)

    def movzx_r64_mem8(self, dst: str, base: str, offset: int):
        """MOVZX dst64, byte [base+offset]"""
        dc, d_ext, _ = reg_info(dst)
        bc, b_ext, _ = reg_info(base)
        self.emit(*rex_needed(1, int(d_ext), int(b_ext)))
        self._emit_modrm_mem2(0x0F, 0xB6, dc, bc, offset)

    def _emit_modrm_mem2(self, op1, op2, reg_code, base_code, offset):
        bc = base_code
        if bc == 4:
            sib = (0 << 6) | (4 << 3) | 4
            if offset == 0:
                self.emit(op1, op2, modrm(0, reg_code, 4), sib)
            elif fits_imm8(offset):
                self.emit(op1, op2, modrm(1, reg_code, 4), sib, *imm8(offset))
            else:
                self.emit(op1, op2, modrm(2, reg_code, 4), sib, *imm32(offset))
        elif bc == 5 and offset == 0:
            self.emit(op1, op2, modrm(1, reg_code, bc), 0x00)
        elif offset == 0:
            self.emit(op1, op2, modrm(0, reg_code, bc))
        elif fits_imm8(offset):
            self.emit(op1, op2, modrm(1, reg_code, bc), *imm8(offset))
        else:
            self.emit(op1, op2, modrm(2, reg_code, bc), *imm32(offset))

    # ── Jumps ─────────────────────────────────────────────────────────────────

    def _jmp_rel(self, label: str, short_op: int, near_op2: int):
        """Emit near (rel32) jump — always use rel32 for simplicity."""
        self.emit(0x0F, near_op2)
        self.add_fixup(label, 'rel32')
        self.emit(0x00, 0x00, 0x00, 0x00)

    def jmp(self, label: str):
        self.emit(0xE9)
        self.add_fixup(label, 'rel32')
        self.emit(0x00, 0x00, 0x00, 0x00)

    def jz (self, label: str): self._jmp_rel(label, 0x74, 0x84)
    def jnz(self, label: str): self._jmp_rel(label, 0x75, 0x85)
    def je (self, label: str): self._jmp_rel(label, 0x74, 0x84)
    def jne(self, label: str): self._jmp_rel(label, 0x75, 0x85)
    def jl (self, label: str): self._jmp_rel(label, 0x7C, 0x8C)
    def jge(self, label: str): self._jmp_rel(label, 0x7D, 0x8D)
    def jle(self, label: str): self._jmp_rel(label, 0x7E, 0x8E)
    def jg (self, label: str): self._jmp_rel(label, 0x7F, 0x8F)

    def jmp_reg(self, reg: str):
        c, ext, _ = reg_info(reg)
        if ext:
            self.emit(rex(b=1))
        self.emit(0xFF, modrm(3, 4, c))

    # ── CALL ──────────────────────────────────────────────────────────────────

    def call(self, label: str):
        self.emit(0xE8)
        self.add_fixup(label, 'rel32')
        self.emit(0x00, 0x00, 0x00, 0x00)

    def call_reg(self, reg: str):
        c, ext, _ = reg_info(reg)
        if ext:
            self.emit(rex(b=1))
        self.emit(0xFF, modrm(3, 2, c))

    # ── Finalize ──────────────────────────────────────────────────────────────

    def finalize(self) -> bytes:
        self.resolve_fixups()
        return bytes(self.buf)
