"""
Neon K-0 — Type Checker
Static analysis pass over the AST
"""

from typing import Dict, Optional, List
from ast_nodes import *


class TypeError(Exception):
    def __init__(self, msg, node=None):
        loc = ''
        super().__init__(f"[TypeCheck] {msg}")


# ─── Type representation ──────────────────────────────────────────────────────

INT_TYPES  = {'i8','i16','i32','i64','u8','u16','u32','u64'}
ALL_TYPES  = INT_TYPES | {'ptr','bool','void'}
INT_SIZES  = {'i8':1,'i16':2,'i32':4,'i64':8,
              'u8':1,'u16':2,'u32':4,'u64':8}

def is_numeric(t: TypeNode) -> bool:
    return t.name in INT_TYPES or t.ptr_depth > 0

def is_int(t: TypeNode) -> bool:
    return t.name in INT_TYPES and t.ptr_depth == 0

def types_compat(a: TypeNode, b: TypeNode) -> bool:
    """Loose compatibility check (no strict width enforcement yet)"""
    if a.ptr_depth > 0 and b.ptr_depth > 0:
        return True
    if a.ptr_depth > 0 and b.name in INT_TYPES:
        return True  # implicit int→ptr (null pointer, address)
    if b.ptr_depth > 0 and a.name in INT_TYPES:
        return True  # int←ptr (storing address as int)
    if a.name == 'ptr' and b.name in INT_TYPES:
        return True
    if b.name == 'ptr' and a.name in INT_TYPES:
        return True
    return a.name == b.name and a.ptr_depth == b.ptr_depth

def widen(a: TypeNode, b: TypeNode) -> TypeNode:
    if a.ptr_depth > 0:    return a
    if b.ptr_depth > 0:    return b
    aw = INT_SIZES.get(a.name, 8)
    bw = INT_SIZES.get(b.name, 8)
    return a if aw >= bw else b


# ─── Environment ──────────────────────────────────────────────────────────────

class Env:
    def __init__(self, parent: Optional['Env'] = None):
        self.vars:   Dict[str, TypeNode]    = {}
        self.parent: Optional[Env]          = parent

    def define(self, name: str, typ: TypeNode):
        self.vars[name] = typ

    def lookup(self, name: str) -> Optional[TypeNode]:
        if name in self.vars:
            return self.vars[name]
        if self.parent:
            return self.parent.lookup(name)
        return None

    def child(self) -> 'Env':
        return Env(self)


# ─── Checker ─────────────────────────────────────────────────────────────────

class TypeChecker:
    def __init__(self, program: Program):
        self.program  = program
        self.fns:     Dict[str, FnDecl]     = {}
        self.structs: Dict[str, StructDecl] = {}
        self.macros:  Dict[str, MacroDef]   = {}
        self.global_env = Env()
        self.errors:  List[str]             = []

    def error(self, msg: str):
        self.errors.append(f"[TypeCheck] {msg}")

    def check(self):
        # Register top-level names
        for s in self.program.structs:
            self.structs[s.name] = s
        for m in self.program.macros:
            self.macros[m.name] = m
        for f in self.program.fns:
            self.fns[f.name] = f

        # Global variables
        for g in self.program.globals_:
            t = self.check_var_decl(g, self.global_env)
            self.global_env.define(g.name, t)

        # Functions
        for f in self.program.fns:
            self.check_fn(f)

        if self.errors:
            for e in self.errors:
                print(e)
            raise TypeError(f"{len(self.errors)} type error(s) found.")

    def check_fn(self, fn: FnDecl):
        env = self.global_env.child()
        for p in fn.params:
            env.define(p.name, p.typ)
        self.check_block(fn.body, env, fn.ret_type)

    def check_block(self, block: Block, env: Env, ret_type: TypeNode):
        inner = env.child()
        for stmt in block.stmts:
            self.check_stmt(stmt, inner, ret_type)

    def check_stmt(self, stmt: Stmt, env: Env, ret_type: TypeNode):
        if isinstance(stmt, VarDecl):
            t = self.check_var_decl(stmt, env)
            env.define(stmt.name, t)

        elif isinstance(stmt, ReturnStmt):
            if stmt.value is not None:
                vt = self.check_expr(stmt.value, env)
                if not types_compat(ret_type, vt):
                    self.error(f"Return type mismatch: expected {ret_type.name}, got {vt.name}")
            elif ret_type.name != 'void':
                self.error(f"Expected return value of type {ret_type.name}")

        elif isinstance(stmt, IfStmt):
            ct = self.check_expr(stmt.cond, env)
            self.check_block(stmt.then, env, ret_type)
            if stmt.else_:
                self.check_block(stmt.else_, env, ret_type)

        elif isinstance(stmt, WhileStmt):
            self.check_expr(stmt.cond, env)
            self.check_block(stmt.body, env, ret_type)

        elif isinstance(stmt, LoopStmt):
            self.check_block(stmt.body, env, ret_type)

        elif isinstance(stmt, ExprStmt):
            self.check_expr(stmt.expr, env)

        elif isinstance(stmt, RegAssign):
            self.check_expr(stmt.value, env)

        elif isinstance(stmt, (AsmBlock, SyscallStmt, RetStmt)):
            pass  # trusted by programmer

    def check_var_decl(self, decl: VarDecl, env: Env) -> TypeNode:
        if decl.value is not None:
            vt = self.check_expr(decl.value, env)
            if not types_compat(decl.typ, vt):
                self.error(
                    f"Type mismatch in '{decl.name}': declared {decl.typ.name}, "
                    f"got {vt.name}"
                )
        return decl.typ

    def check_expr(self, expr: Expr, env: Env) -> TypeNode:
        if isinstance(expr, IntLit):
            return TypeNode('i64')

        elif isinstance(expr, StrLit):
            return TypeNode('ptr')

        elif isinstance(expr, RegExpr):
            return TypeNode('i64')  # registers are always 64-bit

        elif isinstance(expr, Ident):
            t = env.lookup(expr.name)
            if t is None:
                self.error(f"Undefined variable '{expr.name}'")
                return TypeNode('i64')
            return t

        elif isinstance(expr, BinOp):
            lt = self.check_expr(expr.left,  env)
            rt = self.check_expr(expr.right, env)
            if expr.op in ('==','!=','<','>','<=','>='):
                return TypeNode('bool')
            if expr.op in ('&&','||'):
                return TypeNode('bool')
            return widen(lt, rt)

        elif isinstance(expr, UnOp):
            t = self.check_expr(expr.operand, env)
            if expr.op == '!':
                return TypeNode('bool')
            return t

        elif isinstance(expr, AddrOf):
            t = self.check_expr(expr.expr, env)
            return TypeNode(t.name, t.ptr_depth + 1)

        elif isinstance(expr, Deref):
            t = self.check_expr(expr.expr, env)
            if t.ptr_depth == 0:
                self.error("Cannot dereference non-pointer")
                return TypeNode('i64')
            return TypeNode(t.name, t.ptr_depth - 1)

        elif isinstance(expr, Assign):
            lt = self.check_expr(expr.target, env)
            rt = self.check_expr(expr.value,  env)
            if not types_compat(lt, rt):
                self.error(f"Assignment type mismatch: {lt.name} vs {rt.name}")
            return lt

        elif isinstance(expr, Call):
            fn = self.fns.get(expr.func)
            if fn is None:
                # might be a builtin or macro — warn but continue
                return TypeNode('i64')
            if len(expr.args) != len(fn.params):
                self.error(
                    f"Function '{expr.func}' expects {len(fn.params)} args, "
                    f"got {len(expr.args)}"
                )
            for a, p in zip(expr.args, fn.params):
                at = self.check_expr(a, env)
                if not types_compat(p.typ, at):
                    self.error(
                        f"Arg type mismatch in call to '{expr.func}': "
                        f"expected {p.typ.name}, got {at.name}"
                    )
            return fn.ret_type

        elif isinstance(expr, FieldAccess):
            ot = self.check_expr(expr.obj, env)
            struct = self.structs.get(ot.name)
            if struct is None:
                self.error(f"Type '{ot.name}' is not a struct")
                return TypeNode('i64')
            for f in struct.fields:
                if f.name == expr.field:
                    return f.typ
            self.error(f"Struct '{ot.name}' has no field '{expr.field}'")
            return TypeNode('i64')

        elif isinstance(expr, Index):
            self.check_expr(expr.idx, env)
            bt = self.check_expr(expr.obj, env)
            if bt.ptr_depth > 0:
                return TypeNode(bt.name, bt.ptr_depth - 1)
            return TypeNode('i64')

        elif isinstance(expr, (MacroCall,)):
            return TypeNode('void')

        return TypeNode('i64')
