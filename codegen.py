"""
Neon K-0 — x86_64 NASM Code Generator
Emits Intel-syntax assembly suitable for NASM + LD on Linux
"""

from typing import Dict, List, Optional, Tuple
from ast_nodes import *


# System call numbers (Linux x86_64)
SYSCALL_NUMBERS = {
    'read':    0,  'write':   1,  'open':    2,  'close':   3,
    'stat':    4,  'fstat':   5,  'lstat':   6,  'poll':    7,
    'lseek':   8,  'mmap':    9,  'mprotect':10, 'munmap':  11,
    'brk':     12, 'exit':    60, 'fork':    57, 'execve':  59,
    'wait4':   61, 'kill':    62, 'getpid':  39, 'socket':  41,
    'connect': 42, 'accept':  43, 'send':    44, 'recv':    45,
    'bind':    49, 'listen':  50,
}

# Argument registers (System V AMD64 ABI)
ARG_REGS = ['rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9']

# Type sizes
TYPE_SIZES = {
    'i8':1,'i16':2,'i32':4,'i64':8,
    'u8':1,'u16':2,'u32':4,'u64':8,
    'ptr':8,'bool':1,'void':0
}

NASM_WORD = {1:'byte',2:'word',4:'dword',8:'qword'}
NASM_DEFS = {1:'db',2:'dw',4:'dd',8:'dq'}


class CodeGenError(Exception):
    def __init__(self, msg):
        super().__init__(f"[CodeGen] {msg}")


class VariableInfo:
    def __init__(self, offset: int, typ: TypeNode):
        self.offset = offset   # negative from rbp
        self.typ    = typ

    def ref(self) -> str:
        sz = TYPE_SIZES.get(self.typ.name, 8)
        if self.typ.ptr_depth > 0:
            sz = 8
        word = NASM_WORD.get(sz, 'qword')
        return f"{word} [rbp{self.offset:+d}]"


class CodeGen:
    def __init__(self, program: Program):
        self.program  = program
        self.structs: Dict[str, StructDecl] = {}
        self.fns:     Dict[str, FnDecl]     = {}

        self.text_lines:  List[str] = []
        self.data_lines:  List[str] = []
        self.bss_lines:   List[str] = []

        self._label_ctr   = 0
        self._str_ctr     = 0
        self._str_cache:  Dict[str, str] = {}

        # per-function state
        self._vars:       Dict[str, VariableInfo] = {}
        self._stack_off   = 0
        self._loop_labels: List[Tuple[str,str]] = []  # (continue_label, break_label)
        self._cur_fn:     Optional[FnDecl] = None

    # ─── Label helpers ────────────────────────────────────────────────────────

    def _new_label(self, prefix='L') -> str:
        self._label_ctr += 1
        return f"{prefix}_{self._label_ctr}"

    def _str_label(self, s: str) -> str:
        if s in self._str_cache:
            return self._str_cache[s]
        self._str_ctr += 1
        lbl = f"__str_{self._str_ctr}"
        self._str_cache[s] = lbl
        # Build db directive: use quoted strings for printable chars, decimal for special
        parts = []
        i = 0
        while i < len(s):
            # Collect a run of printable ASCII
            run = []
            while i < len(s) and 32 <= ord(s[i]) <= 126:
                run.append(s[i])
                i += 1
            if run:
                parts.append('"' + ''.join(run) + '"')
            # Collect non-printable bytes
            while i < len(s) and not (32 <= ord(s[i]) <= 126):
                parts.append(str(ord(s[i])))
                i += 1
        parts.append('0')  # null terminator
        self.data_lines.append(f"  {lbl}: db {', '.join(parts)}")
        return lbl

    # ─── Emit helpers ─────────────────────────────────────────────────────────

    def _emit(self, line: str):
        self.text_lines.append('  ' + line)

    def _emit_label(self, lbl: str):
        self.text_lines.append(lbl + ':')

    def _emit_comment(self, msg: str):
        self.text_lines.append(f"  ; {msg}")

    # ─── Variable management ──────────────────────────────────────────────────

    def _alloc_var(self, name: str, typ: TypeNode) -> VariableInfo:
        sz = 8 if typ.ptr_depth > 0 else TYPE_SIZES.get(typ.name, 8)
        sz = max(sz, 8)  # align to 8
        self._stack_off -= sz
        info = VariableInfo(self._stack_off, typ)
        self._vars[name] = info
        return info

    def _get_var(self, name: str) -> Optional[VariableInfo]:
        return self._vars.get(name)

    # ─── Main entry ───────────────────────────────────────────────────────────

    def generate(self) -> str:
        for s in self.program.structs:
            self.structs[s.name] = s
        for f in self.program.fns:
            self.fns[f.name] = f

        # Data section: global strings will be added as we encounter them
        self.data_lines.append('section .data')
        self.bss_lines.append('section .bss')

        # Global variables (static storage)
        for g in self.program.globals_:
            sz = 8 if g.typ.ptr_depth > 0 else TYPE_SIZES.get(g.typ.name, 8)
            dw = NASM_DEFS.get(sz, 'dq')
            init = 0
            if g.value and isinstance(g.value, IntLit):
                init = g.value.value
            self.data_lines.append(f"  {g.name}: {dw} {init}")

        # Text section
        self.text_lines.append('section .text')

        # Declare globals
        exports = [f.name for f in self.program.fns]
        for e in exports:
            self.text_lines.append(f"global {e}")

        # Generate each function
        for fn in self.program.fns:
            self._gen_fn(fn)

        # Assemble output
        parts = self.data_lines + [''] + self.bss_lines + [''] + self.text_lines
        return '\n'.join(parts)

    # ─── Function ─────────────────────────────────────────────────────────────

    def _gen_fn(self, fn: FnDecl):
        self._cur_fn   = fn
        self._vars     = {}
        self._stack_off = 0

        self._emit_comment(f"─── fn {fn.name} ───")
        self._emit_label(fn.name)

        if fn.is_lowlevel:
            # low-level: no prologue, direct body
            self._gen_block(fn.body)
        else:
            # standard prologue
            self._emit('push rbp')
            self._emit('mov rbp, rsp')

            # allocate space for params
            for i, p in enumerate(fn.params):
                info = self._alloc_var(p.name, p.typ)
                if i < len(ARG_REGS):
                    sz = 8 if p.typ.ptr_depth > 0 else TYPE_SIZES.get(p.typ.name, 8)
                    mov = self._mov_for_size(sz)
                    self._emit(f"{mov} {info.ref()}, {ARG_REGS[i]}")

            # Reserve stack space (we'll patch this later via a placeholder)
            # For simplicity, reserve a generous 512 bytes
            self._emit('sub rsp, 512')

            self._gen_block(fn.body)

            # epilogue
            self._emit_label(f".{fn.name}_ret")
            self._emit('mov rsp, rbp')
            self._emit('pop rbp')
            self._emit('ret')

        self._emit('')

    def _mov_for_size(self, sz: int) -> str:
        return {1:'mov byte',2:'mov word',4:'mov dword',8:'mov'}.get(sz,'mov')

    # ─── Block ────────────────────────────────────────────────────────────────

    def _gen_block(self, block: Block):
        for stmt in block.stmts:
            self._gen_stmt(stmt)

    # ─── Statements ───────────────────────────────────────────────────────────

    def _gen_stmt(self, stmt: Stmt):
        if isinstance(stmt, VarDecl):
            self._gen_var_decl(stmt)

        elif isinstance(stmt, ExprStmt):
            expr = stmt.expr
            # If it's a call to a known macro (not expanded yet), skip — expander handles it
            # Otherwise generate expression (result discarded)
            self._gen_expr(expr)

        elif isinstance(stmt, ReturnStmt):
            if stmt.value:
                self._gen_expr(stmt.value)
                # result in rax
            fn_name = self._cur_fn.name if self._cur_fn else ''
            self._emit(f"jmp .{fn_name}_ret")

        elif isinstance(stmt, RetStmt):
            self._emit('ret')

        elif isinstance(stmt, RegAssign):
            self._gen_reg_assign(stmt)

        elif isinstance(stmt, IfStmt):
            self._gen_if(stmt)

        elif isinstance(stmt, WhileStmt):
            self._gen_while(stmt)

        elif isinstance(stmt, LoopStmt):
            self._gen_loop(stmt)

        elif isinstance(stmt, AsmBlock):
            self._emit_comment('inline asm')
            for line in stmt.lines:
                self._emit(line)

        elif isinstance(stmt, SyscallStmt):
            self._gen_syscall(stmt)

    def _gen_var_decl(self, decl: VarDecl):
        info = self._alloc_var(decl.name, decl.typ)
        if decl.value:
            self._gen_expr(decl.value)
            sz = 8 if decl.typ.ptr_depth > 0 else TYPE_SIZES.get(decl.typ.name, 8)
            reg = {8:'rax',4:'eax',2:'ax',1:'al'}.get(sz,'rax')
            self._emit(f"mov {info.ref()}, {reg}")

    def _gen_reg_assign(self, stmt: RegAssign):
        self._gen_expr(stmt.value)
        # result in rax; move to target register if different
        if stmt.reg != 'rax':
            self._emit(f"mov {stmt.reg}, rax")

    def _gen_if(self, stmt: IfStmt):
        else_lbl = self._new_label('else')
        end_lbl  = self._new_label('endif')

        self._gen_expr(stmt.cond)
        self._emit('test rax, rax')
        self._emit(f"jz {else_lbl}")
        self._gen_block(stmt.then)
        self._emit(f"jmp {end_lbl}")
        self._emit_label(else_lbl)
        if stmt.else_:
            self._gen_block(stmt.else_)
        self._emit_label(end_lbl)

    def _gen_while(self, stmt: WhileStmt):
        loop_lbl = self._new_label('while')
        end_lbl  = self._new_label('endwhile')
        self._loop_labels.append((loop_lbl, end_lbl))
        self._emit_label(loop_lbl)
        self._gen_expr(stmt.cond)
        self._emit('test rax, rax')
        self._emit(f"jz {end_lbl}")
        self._gen_block(stmt.body)
        self._emit(f"jmp {loop_lbl}")
        self._emit_label(end_lbl)
        self._loop_labels.pop()

    def _gen_loop(self, stmt: LoopStmt):
        loop_lbl = self._new_label('loop')
        end_lbl  = self._new_label('endloop')
        self._loop_labels.append((loop_lbl, end_lbl))
        self._emit_label(loop_lbl)
        self._gen_block(stmt.body)
        self._emit(f"jmp {loop_lbl}")
        self._emit_label(end_lbl)
        self._loop_labels.pop()

    def _gen_syscall(self, stmt: SyscallStmt):
        if stmt.name:
            num = SYSCALL_NUMBERS.get(stmt.name)
            if num is None:
                raise CodeGenError(f"Unknown syscall '{stmt.name}'")
            # Evaluate args into arg registers first
            arg_vals = []
            for arg in stmt.args[:6]:
                self._gen_expr(arg)
                self._emit('push rax')
                arg_vals.append(ARG_REGS[len(arg_vals)])

            # Pop into arg registers in order
            for i in range(min(len(stmt.args), 6) - 1, -1, -1):
                reg = ARG_REGS[i]
                self._emit(f"pop {reg}")

            self._emit(f"mov rax, {num}")
            self._emit('syscall')
        else:
            self._emit('syscall')

    # ─── Expressions ──────────────────────────────────────────────────────────
    # Convention: result always in rax

    def _gen_expr(self, expr: Expr):
        if isinstance(expr, IntLit):
            self._emit(f"mov rax, {expr.value}")

        elif isinstance(expr, StrLit):
            lbl = self._str_label(expr.value)
            self._emit(f"lea rax, [{lbl}]")

        elif isinstance(expr, RegExpr):
            if expr.name != 'rax':
                self._emit(f"mov rax, {expr.name}")

        elif isinstance(expr, Ident):
            info = self._get_var(expr.name)
            if info:
                sz = 8 if info.typ.ptr_depth > 0 else TYPE_SIZES.get(info.typ.name, 8)
                if sz == 8:
                    self._emit(f"mov rax, {info.ref()}")
                elif sz == 4:
                    self._emit(f"movsx rax, {info.ref()}")
                elif sz == 2:
                    self._emit(f"movsx rax, {info.ref()}")
                elif sz == 1:
                    self._emit(f"movsx rax, {info.ref()}")
            else:
                # global or extern
                self._emit(f"mov rax, [{expr.name}]")

        elif isinstance(expr, BinOp):
            self._gen_binop(expr)

        elif isinstance(expr, UnOp):
            self._gen_unop(expr)

        elif isinstance(expr, AddrOf):
            self._gen_addrof(expr)

        elif isinstance(expr, Deref):
            self._gen_expr(expr.expr)
            self._emit('mov rax, [rax]')

        elif isinstance(expr, Assign):
            self._gen_assign(expr)

        elif isinstance(expr, Call):
            self._gen_call(expr)

        elif isinstance(expr, FieldAccess):
            self._gen_field_access(expr)

        elif isinstance(expr, Index):
            self._gen_index(expr)

    def _gen_binop(self, expr: BinOp):
        # Comparison operators
        cmp_map = {
            '==': 'sete', '!=': 'setne',
            '<':  'setl', '>':  'setg',
            '<=': 'setle','>=': 'setge',
        }
        if expr.op in cmp_map:
            self._gen_expr(expr.left)
            self._emit('push rax')
            self._gen_expr(expr.right)
            self._emit('pop rcx')
            self._emit('cmp rcx, rax')
            self._emit(f"{cmp_map[expr.op]} al")
            self._emit('movzx rax, al')
            return

        if expr.op == '&&':
            self._gen_expr(expr.left)
            self._emit('test rax, rax')
            false_lbl = self._new_label('and_false')
            end_lbl   = self._new_label('and_end')
            self._emit(f"jz {false_lbl}")
            self._gen_expr(expr.right)
            self._emit('test rax, rax')
            self._emit(f"jz {false_lbl}")
            self._emit('mov rax, 1')
            self._emit(f"jmp {end_lbl}")
            self._emit_label(false_lbl)
            self._emit('mov rax, 0')
            self._emit_label(end_lbl)
            return

        if expr.op == '||':
            self._gen_expr(expr.left)
            self._emit('test rax, rax')
            true_lbl = self._new_label('or_true')
            end_lbl  = self._new_label('or_end')
            self._emit(f"jnz {true_lbl}")
            self._gen_expr(expr.right)
            self._emit('test rax, rax')
            self._emit(f"jnz {true_lbl}")
            self._emit('mov rax, 0')
            self._emit(f"jmp {end_lbl}")
            self._emit_label(true_lbl)
            self._emit('mov rax, 1')
            self._emit_label(end_lbl)
            return

        # Arithmetic / bitwise
        self._gen_expr(expr.left)
        self._emit('push rax')
        self._gen_expr(expr.right)
        self._emit('mov rbx, rax')
        self._emit('pop rax')

        op_map = {
            '+': 'add rax, rbx',
            '-': 'sub rax, rbx',
            '*': 'imul rax, rbx',
            '&': 'and rax, rbx',
            '|': 'or rax, rbx',
            '^': 'xor rax, rbx',
            '<<':'shl rax, cl',
            '>>':'sar rax, cl',
        }
        if expr.op == '/':
            self._emit('cqo')
            self._emit('idiv rbx')
        elif expr.op == '%':
            self._emit('cqo')
            self._emit('idiv rbx')
            self._emit('mov rax, rdx')
        elif expr.op in ('<<', '>>'):
            self._emit('mov rcx, rbx')
            self._emit(op_map[expr.op])
        elif expr.op in op_map:
            self._emit(op_map[expr.op])

    def _gen_unop(self, expr: UnOp):
        self._gen_expr(expr.operand)
        if expr.op == '-':
            self._emit('neg rax')
        elif expr.op == '!':
            self._emit('test rax, rax')
            self._emit('setz al')
            self._emit('movzx rax, al')
        elif expr.op == '~':
            self._emit('not rax')

    def _gen_addrof(self, expr: AddrOf):
        inner = expr.expr
        if isinstance(inner, Ident):
            info = self._get_var(inner.name)
            if info:
                self._emit(f"lea rax, [rbp{info.offset:+d}]")
            else:
                self._emit(f"lea rax, [{inner.name}]")
        elif isinstance(inner, Index):
            self._gen_index_addr(inner)
        else:
            self._gen_expr(inner)

    def _gen_assign(self, expr: Assign):
        val = expr.value
        target = expr.target

        self._gen_expr(val)

        if isinstance(target, Ident):
            info = self._get_var(target.name)
            if info:
                sz = 8 if info.typ.ptr_depth > 0 else TYPE_SIZES.get(info.typ.name, 8)
                reg = {8:'rax',4:'eax',2:'ax',1:'al'}.get(sz,'rax')
                op = expr.op
                if op == '=':
                    self._emit(f"mov {info.ref()}, {reg}")
                else:
                    arith = op[0]  # + - * /
                    arith_map = {'+':'add','-':'sub','*':'imul','&':'and','|':'or'}
                    self._emit(f"push rax")
                    self._emit(f"mov rax, {info.ref()}")  # current val
                    self._emit(f"pop rbx")
                    if arith in arith_map:
                        self._emit(f"{arith_map[arith]} rax, rbx")
                    self._emit(f"mov {info.ref()}, {reg}")
            else:
                self._emit(f"mov [{target.name}], rax")

        elif isinstance(target, Deref):
            # *ptr = val
            self._emit('push rax')
            self._gen_expr(target.expr)
            self._emit('pop rbx')
            self._emit('mov [rax], rbx')

        elif isinstance(target, RegExpr):
            if target.name != 'rax':
                self._emit(f"mov {target.name}, rax")

        elif isinstance(target, FieldAccess):
            self._gen_field_assign(target, expr.op)

        elif isinstance(target, Index):
            self._emit('push rax')          # value
            self._gen_index_addr(target)    # address in rax
            self._emit('pop rbx')
            self._emit('mov [rax], rbx')

    def _gen_call(self, expr: Call):
        # Push args in reverse (we use registers)
        for i, arg in enumerate(expr.args[:6]):
            self._gen_expr(arg)
            if ARG_REGS[i] != 'rax':
                self._emit(f"push rax")

        # Pop into arg registers
        for i in range(min(len(expr.args), 6) - 1, -1, -1):
            if ARG_REGS[i] != 'rax':
                self._emit(f"pop {ARG_REGS[i]}")

        self._emit(f"call {expr.func}")

    def _gen_field_access(self, expr: FieldAccess):
        self._gen_expr(expr.obj)
        # rax = base pointer, find field offset
        if isinstance(expr.obj, Ident):
            info = self._get_var(expr.obj.name)
            if info:
                struct = self._get_struct_for_type(info.typ)
                if struct:
                    off = self._field_offset(struct, expr.field)
                    self._emit(f"mov rax, qword [rax+{off}]")

    def _gen_field_assign(self, target: FieldAccess, op: str):
        # pop value, compute address, store
        pass  # simplified

    def _gen_index(self, expr: Index):
        self._gen_index_addr(expr)
        self._emit('mov rax, [rax]')

    def _gen_index_addr(self, expr: Index):
        self._gen_expr(expr.idx)
        self._emit('push rax')
        self._gen_expr(expr.obj)
        self._emit('pop rbx')
        self._emit('lea rax, [rax + rbx*8]')

    def _get_struct_for_type(self, typ: TypeNode) -> Optional[StructDecl]:
        return self.structs.get(typ.name)

    def _field_offset(self, struct: StructDecl, fname: str) -> int:
        off = 0
        for f in struct.fields:
            if f.name == fname:
                return off
            sz = TYPE_SIZES.get(f.typ.name, 8)
            off += max(sz, 8)
        return 0
