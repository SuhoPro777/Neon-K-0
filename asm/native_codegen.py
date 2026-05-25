"""
Neon K-0 — Native Code Generator
Emits x86_64 machine code directly using the Encoder + ELF64 builder.
No NASM. No LD. Pure Python → binary.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import Dict, List, Optional, Tuple
from ast_nodes import *
from asm.x86_encoder import Encoder, is_reg
from asm.elf64       import ELF64Builder


# ─── Constants ────────────────────────────────────────────────────────────────

SYSCALL_NUMBERS = {
    'read':   0,  'write':  1,  'open':   2,  'close':  3,
    'mmap':   9,  'brk':    12, 'exit':   60, 'fork':   57,
    'execve': 59, 'getpid': 39, 'kill':   62,
}

ARG_REGS = ['rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9']

TYPE_SIZES = {
    'i8':1,'i16':2,'i32':4,'i64':8,
    'u8':1,'u16':2,'u32':4,'u64':8,
    'ptr':8,'bool':1,'void':0
}


class NativeCodeGenError(Exception):
    def __init__(self, msg):
        super().__init__(f"[NativeGen] {msg}")


# ─── Variable slot ────────────────────────────────────────────────────────────

class VarSlot:
    def __init__(self, rbp_offset: int, typ: TypeNode):
        self.offset = rbp_offset
        self.typ    = typ
        self.size   = 8 if typ.ptr_depth > 0 else TYPE_SIZES.get(typ.name, 8)
        self.size   = max(self.size, 8)


# ─── Native Code Generator ────────────────────────────────────────────────────

class NativeCodeGen:
    """
    Walks the AST and emits x86_64 machine code via Encoder.
    Convention: expression result always in rax.
    Calling convention: System V AMD64 ABI.
    """

    def __init__(self, program: Program):
        self.program  = program
        self.structs: Dict[str, StructDecl] = {}
        self.fns:     Dict[str, FnDecl]     = {}

        self.enc      = Encoder()
        self.elf      = ELF64Builder()

        # Per-function
        self._vars:      Dict[str, VarSlot] = {}
        self._stack_off: int                = 0
        self._cur_fn:    Optional[FnDecl]   = None
        self._loop_end:  List[str]          = []   # break targets
        self._loop_top:  List[str]          = []   # continue targets

        # Data strings: value → label
        self._strings:   Dict[str, str]     = {}
        self._str_ctr:   int                = 0

        # Function entry offsets in .text
        self._fn_offsets: Dict[str, int]    = {}
        self._fn_labels:  Dict[str, int]    = {}   # resolved after all fns

    # ─── Entry ────────────────────────────────────────────────────────────────

    def generate(self) -> bytes:
        """Full pipeline: AST → ELF64 binary bytes."""

        for s in self.program.structs:
            self.structs[s.name] = s
        for f in self.program.fns:
            self.fns[f.name] = f

        # Encode all functions
        entry_offset = 0
        for fn in self.program.fns:
            if fn.name == '_start':
                entry_offset = self.enc.pos()
            self._gen_fn(fn)

        # Resolve all label fixups
        self.enc.resolve_fixups()
        text_bytes = bytes(self.enc.buf)

        # Build data section
        data_labels: Dict[str, int] = {}
        data_buf = bytearray()
        for (s_val, s_name) in self._strings.items():
            data_labels[s_name] = len(data_buf)
            encoded = s_val.encode('utf-8') + b'\x00'
            data_buf.extend(encoded)

        # Build ELF
        self.elf.set_text(text_bytes, entry_offset)
        if data_buf:
            self.elf.data_bytes   = data_buf
            self.elf.data_labels  = data_labels
            # Transfer RIP fixups from encoder
            for (fix_off, label, typ, _) in self.enc.fixups:
                if typ == 'rip_data':
                    self.elf.add_rip_fixup(fix_off, label, fix_off + 4)

        return self.elf.build()

    def write(self, path: str) -> int:
        data = self.generate()
        import os
        with open(path, 'wb') as f:
            f.write(data)
        os.chmod(path, 0o755)
        return len(data)

    # ─── Strings ──────────────────────────────────────────────────────────────

    def _str_label(self, s: str) -> str:
        if s in self._strings:
            return self._strings[s]
        self._str_ctr += 1
        lbl = f'__str_{self._str_ctr}'
        self._strings[s] = lbl
        return lbl

    # ─── Function ─────────────────────────────────────────────────────────────

    def _gen_fn(self, fn: FnDecl):
        self._cur_fn    = fn
        self._vars      = {}
        self._stack_off = 0
        self._loop_end  = []
        self._loop_top  = []

        self.enc.define_label(fn.name)

        if fn.is_lowlevel:
            self._gen_block(fn.body)
            return

        # Prologue
        self.enc.push_reg('rbp')
        self.enc.mov_reg_reg('rbp', 'rsp')
        # Reserve 512 bytes for locals (generous fixed frame)
        self.enc.sub_ri('rsp', 512)

        # Save parameters from arg registers to stack slots
        for i, p in enumerate(fn.params):
            slot = self._alloc_var(p.name, p.typ)
            if i < len(ARG_REGS):
                self.enc.mov_mem_reg('rbp', slot.offset, ARG_REGS[i])

        self._gen_block(fn.body)

        # Epilogue label
        self.enc.define_label(f'.{fn.name}_ret')
        self.enc.mov_reg_reg('rsp', 'rbp')
        self.enc.pop_reg('rbp')
        self.enc.ret()

    def _alloc_var(self, name: str, typ: TypeNode) -> VarSlot:
        self._stack_off -= 8
        slot = VarSlot(self._stack_off, typ)
        self._vars[name] = slot
        return slot

    def _get_var(self, name: str) -> Optional[VarSlot]:
        return self._vars.get(name)

    # ─── Block ────────────────────────────────────────────────────────────────

    def _gen_block(self, block: Block):
        for stmt in block.stmts:
            self._gen_stmt(stmt)

    # ─── Statements ───────────────────────────────────────────────────────────

    def _gen_stmt(self, stmt: Stmt):
        if isinstance(stmt, VarDecl):
            slot = self._alloc_var(stmt.name, stmt.typ)
            if stmt.value:
                self._gen_expr(stmt.value)
                self.enc.mov_mem_reg('rbp', slot.offset, 'rax')

        elif isinstance(stmt, ExprStmt):
            self._gen_expr(stmt.expr)

        elif isinstance(stmt, ReturnStmt):
            if stmt.value:
                self._gen_expr(stmt.value)
            fn_name = self._cur_fn.name if self._cur_fn else ''
            self.enc.jmp(f'.{fn_name}_ret')

        elif isinstance(stmt, RetStmt):
            self.enc.ret()

        elif isinstance(stmt, RegAssign):
            self._gen_expr(stmt.value)
            if stmt.reg != 'rax':
                self.enc.mov_reg_reg(stmt.reg, 'rax')

        elif isinstance(stmt, IfStmt):
            self._gen_if(stmt)

        elif isinstance(stmt, WhileStmt):
            self._gen_while(stmt)

        elif isinstance(stmt, LoopStmt):
            self._gen_loop(stmt)

        elif isinstance(stmt, AsmBlock):
            self._gen_asm_block(stmt)

        elif isinstance(stmt, SyscallStmt):
            self._gen_syscall(stmt)

    def _gen_if(self, stmt: IfStmt):
        else_lbl = self._new_label('else')
        end_lbl  = self._new_label('endif')

        self._gen_expr(stmt.cond)
        self.enc.test_rr('rax', 'rax')
        self.enc.jz(else_lbl)
        self._gen_block(stmt.then)
        self.enc.jmp(end_lbl)
        self.enc.define_label(else_lbl)
        if stmt.else_:
            self._gen_block(stmt.else_)
        self.enc.define_label(end_lbl)

    def _gen_while(self, stmt: WhileStmt):
        top_lbl = self._new_label('while')
        end_lbl = self._new_label('endwhile')
        self._loop_top.append(top_lbl)
        self._loop_end.append(end_lbl)

        self.enc.define_label(top_lbl)
        self._gen_expr(stmt.cond)
        self.enc.test_rr('rax', 'rax')
        self.enc.jz(end_lbl)
        self._gen_block(stmt.body)
        self.enc.jmp(top_lbl)
        self.enc.define_label(end_lbl)

        self._loop_top.pop()
        self._loop_end.pop()

    def _gen_loop(self, stmt: LoopStmt):
        top_lbl = self._new_label('loop')
        end_lbl = self._new_label('endloop')
        self._loop_top.append(top_lbl)
        self._loop_end.append(end_lbl)

        self.enc.define_label(top_lbl)
        self._gen_block(stmt.body)
        self.enc.jmp(top_lbl)
        self.enc.define_label(end_lbl)

        self._loop_top.pop()
        self._loop_end.pop()

    def _gen_syscall(self, stmt: SyscallStmt):
        if stmt.name:
            num = SYSCALL_NUMBERS.get(stmt.name)
            if num is None:
                raise NativeCodeGenError(f"Unknown syscall '{stmt.name}'")
            # Evaluate args, push them
            for arg in stmt.args[:6]:
                self._gen_expr(arg)
                self.enc.push_reg('rax')
            # Pop into arg registers in reverse
            for i in range(min(len(stmt.args), 6) - 1, -1, -1):
                self.enc.pop_reg(ARG_REGS[i])
            self.enc.mov_reg_imm64('rax', num)
            self.enc.syscall()
        else:
            self.enc.syscall()

    def _gen_asm_block(self, stmt: AsmBlock):
        """Parse and emit simple inline ASM lines."""
        for line in stmt.lines:
            self._emit_asm_line(line.strip())

    def _emit_asm_line(self, line: str):
        """Very simple inline asm parser for common instructions."""
        if not line or line.startswith(';'):
            return
        parts = line.replace(',', ' ').split()
        if not parts:
            return
        op = parts[0].lower()
        args = parts[1:]

        def a(i): return args[i].lower() if i < len(args) else ''
        def ival(s):
            s = s.lower().strip()
            if s.startswith('0x'): return int(s, 16)
            return int(s)

        if op == 'syscall':
            self.enc.syscall()
        elif op == 'ret':
            self.enc.ret()
        elif op == 'nop':
            self.enc.nop()
        elif op == 'push':
            if is_reg(a(0)): self.enc.push_reg(a(0))
            else: self.enc.push_imm32(ival(a(0)))
        elif op == 'pop':
            self.enc.pop_reg(a(0))
        elif op == 'mov':
            dst, src = a(0), a(1)
            if is_reg(dst) and is_reg(src):
                self.enc.mov_reg_reg(dst, src)
            elif is_reg(dst):
                self.enc.mov_reg_imm64(dst, ival(src))
        elif op == 'xor':
            if is_reg(a(0)) and is_reg(a(1)):
                self.enc.xor_rr(a(0), a(1))
            elif is_reg(a(0)):
                self.enc.xor_ri(a(0), ival(a(1)))
        elif op == 'add':
            if is_reg(a(0)) and is_reg(a(1)): self.enc.add_rr(a(0), a(1))
            elif is_reg(a(0)): self.enc.add_ri(a(0), ival(a(1)))
        elif op == 'sub':
            if is_reg(a(0)) and is_reg(a(1)): self.enc.sub_rr(a(0), a(1))
            elif is_reg(a(0)): self.enc.sub_ri(a(0), ival(a(1)))
        elif op == 'cmp':
            if is_reg(a(0)) and is_reg(a(1)): self.enc.cmp_rr(a(0), a(1))
            elif is_reg(a(0)): self.enc.cmp_ri(a(0), ival(a(1)))
        elif op == 'test':
            if is_reg(a(0)) and is_reg(a(1)): self.enc.test_rr(a(0), a(1))
        elif op == 'neg':
            self.enc.neg_r(a(0))
        elif op == 'not':
            self.enc.not_r(a(0))
        elif op == 'cqo':
            self.enc.cqo()
        elif op == 'imul':
            if is_reg(a(0)) and is_reg(a(1)):
                self.enc.imul_rr(a(0), a(1))
        elif op == 'idiv':
            self.enc.idiv_r(a(0))
        elif op == 'jmp':
            self.enc.jmp(a(0))
        elif op in ('jz','je'):   self.enc.jz(a(0))
        elif op in ('jnz','jne'): self.enc.jnz(a(0))
        elif op == 'jl':  self.enc.jl(a(0))
        elif op == 'jge': self.enc.jge(a(0))
        elif op == 'jle': self.enc.jle(a(0))
        elif op == 'jg':  self.enc.jg(a(0))
        elif op == 'call': self.enc.call(a(0))
        # Unknown — silently skip (advanced asm not supported inline)

    # ─── Expressions ──────────────────────────────────────────────────────────
    # Result always in rax.

    def _gen_expr(self, expr: Expr):
        if isinstance(expr, IntLit):
            self.enc.mov_reg_imm64('rax', expr.value)

        elif isinstance(expr, StrLit):
            lbl = self._str_label(expr.value)
            # LEA rax, [rip + disp]  — patched by ELF builder
            self._emit_lea_data('rax', lbl)

        elif isinstance(expr, RegExpr):
            if expr.name.lower() != 'rax':
                self.enc.mov_reg_reg('rax', expr.name)

        elif isinstance(expr, Ident):
            slot = self._get_var(expr.name)
            if slot:
                self.enc.mov_reg_mem('rax', 'rbp', slot.offset)
            else:
                # global — not implemented here (treat as 0)
                self.enc.mov_reg_imm64('rax', 0)

        elif isinstance(expr, BinOp):
            self._gen_binop(expr)

        elif isinstance(expr, UnOp):
            self._gen_unop(expr)

        elif isinstance(expr, AddrOf):
            self._gen_addrof(expr)

        elif isinstance(expr, Deref):
            self._gen_expr(expr.expr)
            self.enc.mov_reg_mem('rax', 'rax', 0)

        elif isinstance(expr, Assign):
            self._gen_assign(expr)

        elif isinstance(expr, Call):
            self._gen_call(expr)

    def _gen_binop(self, expr: BinOp):
        cmp_map = {
            '==': 'sete', '!=': 'setne',
            '<':  'setl', '>':  'setg',
            '<=': 'setle','>=': 'setge',
        }

        if expr.op in cmp_map:
            self._gen_expr(expr.left)
            self.enc.push_reg('rax')
            self._gen_expr(expr.right)
            self.enc.mov_reg_reg('rbx', 'rax')
            self.enc.pop_reg('rax')
            self.enc.cmp_rr('rax', 'rbx')
            setter = getattr(self.enc, cmp_map[expr.op])
            setter('al')
            self.enc.movzx_r64_r8('rax', 'al')
            return

        if expr.op == '&&':
            false_lbl = self._new_label('and_false')
            end_lbl   = self._new_label('and_end')
            self._gen_expr(expr.left)
            self.enc.test_rr('rax', 'rax')
            self.enc.jz(false_lbl)
            self._gen_expr(expr.right)
            self.enc.test_rr('rax', 'rax')
            self.enc.jz(false_lbl)
            self.enc.mov_reg_imm64('rax', 1)
            self.enc.jmp(end_lbl)
            self.enc.define_label(false_lbl)
            self.enc.mov_reg_imm64('rax', 0)
            self.enc.define_label(end_lbl)
            return

        if expr.op == '||':
            true_lbl = self._new_label('or_true')
            end_lbl  = self._new_label('or_end')
            self._gen_expr(expr.left)
            self.enc.test_rr('rax', 'rax')
            self.enc.jnz(true_lbl)
            self._gen_expr(expr.right)
            self.enc.test_rr('rax', 'rax')
            self.enc.jnz(true_lbl)
            self.enc.mov_reg_imm64('rax', 0)
            self.enc.jmp(end_lbl)
            self.enc.define_label(true_lbl)
            self.enc.mov_reg_imm64('rax', 1)
            self.enc.define_label(end_lbl)
            return

        # Arithmetic
        self._gen_expr(expr.left)
        self.enc.push_reg('rax')
        self._gen_expr(expr.right)
        self.enc.mov_reg_reg('rbx', 'rax')
        self.enc.pop_reg('rax')

        if   expr.op == '+': self.enc.add_rr('rax', 'rbx')
        elif expr.op == '-': self.enc.sub_rr('rax', 'rbx')
        elif expr.op == '*': self.enc.imul_rr('rax', 'rbx')
        elif expr.op == '/':
            self.enc.cqo()
            self.enc.idiv_r('rbx')
        elif expr.op == '%':
            self.enc.cqo()
            self.enc.idiv_r('rbx')
            self.enc.mov_reg_reg('rax', 'rdx')
        elif expr.op == '&': self.enc.and_rr('rax', 'rbx')
        elif expr.op == '|': self.enc.or_rr('rax', 'rbx')
        elif expr.op == '^': self.enc.xor_rr('rax', 'rbx')
        elif expr.op == '<<':
            self.enc.mov_reg_reg('rcx', 'rbx')
            self.enc.shl('rax', 'cl')
        elif expr.op == '>>':
            self.enc.mov_reg_reg('rcx', 'rbx')
            self.enc.sar('rax', 'cl')

    def _gen_unop(self, expr: UnOp):
        self._gen_expr(expr.operand)
        if expr.op == '-':
            self.enc.neg_r('rax')
        elif expr.op == '!':
            self.enc.test_rr('rax', 'rax')
            self.enc.sete('al')
            self.enc.movzx_r64_r8('rax', 'al')
        elif expr.op == '~':
            self.enc.not_r('rax')

    def _gen_addrof(self, expr: AddrOf):
        inner = expr.expr
        if isinstance(inner, Ident):
            slot = self._get_var(inner.name)
            if slot:
                self.enc.lea_reg_mem('rax', 'rbp', slot.offset)

    def _gen_assign(self, expr: Assign):
        self._gen_expr(expr.value)

        target = expr.target
        if isinstance(target, Ident):
            slot = self._get_var(target.name)
            if slot:
                if expr.op == '=':
                    self.enc.mov_mem_reg('rbp', slot.offset, 'rax')
                else:
                    # compound: load, operate, store
                    self.enc.push_reg('rax')            # new value
                    self.enc.mov_reg_mem('rbx', 'rbp', slot.offset)  # old
                    self.enc.pop_reg('rax')
                    op = expr.op[0]
                    if op == '+': self.enc.add_rr('rbx', 'rax'); self.enc.mov_reg_reg('rax','rbx')
                    elif op=='-': self.enc.sub_rr('rbx', 'rax'); self.enc.mov_reg_reg('rax','rbx')
                    elif op=='*': self.enc.imul_rr('rax', 'rbx')
                    self.enc.mov_mem_reg('rbp', slot.offset, 'rax')

        elif isinstance(target, Deref):
            self.enc.push_reg('rax')           # value
            self._gen_expr(target.expr)        # address in rax
            self.enc.pop_reg('rbx')
            self.enc.mov_mem_reg('rax', 0, 'rbx')

        elif isinstance(target, RegExpr):
            if target.name.lower() != 'rax':
                self.enc.mov_reg_reg(target.name, 'rax')

    def _gen_call(self, expr: Call):
        # Push args in order, then pop into registers
        for arg in expr.args[:6]:
            self._gen_expr(arg)
            self.enc.push_reg('rax')
        for i in range(min(len(expr.args), 6) - 1, -1, -1):
            self.enc.pop_reg(ARG_REGS[i])
        self.enc.call(expr.func)

    # ─── RIP-relative LEA for data ────────────────────────────────────────────

    def _emit_lea_data(self, dst_reg: str, label: str):
        """
        Emit: LEA rax, [rip + disp32]
        The disp32 will be patched by ELF builder.
        """
        from asm.x86_encoder import REG64, rex_needed, modrm
        name = dst_reg.lower()
        if name in REG64:
            dc, d_ext = REG64[name]
        else:
            dc, d_ext = 0, False

        # REX.W + 8D /r  (LEA r64, m)
        self.enc.emit(*rex_needed(1, int(d_ext), 0))
        self.enc.emit(0x8D, modrm(0, dc, 5))  # ModRM: mod=00 rm=101 = RIP-rel

        fix_pos = self.enc.pos()
        self.enc.emit(0x00, 0x00, 0x00, 0x00)   # placeholder disp32
        instr_end = self.enc.pos()

        # Record as RIP fixup for ELF
        self.elf.rip_fixups.append((fix_pos, label, instr_end))

    # ─── Label factory ────────────────────────────────────────────────────────

    _lbl_ctr = 0

    def _new_label(self, prefix='L') -> str:
        NativeCodeGen._lbl_ctr += 1
        return f'{prefix}_{NativeCodeGen._lbl_ctr}'
