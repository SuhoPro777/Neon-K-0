"""
Neon K-0 — AST Node Definitions
"""

from dataclasses import dataclass, field
from typing import List, Optional, Any


# ─── Base ─────────────────────────────────────────────────────────────────────

class Node:
    pass

class Expr(Node):
    pass

class Stmt(Node):
    pass


# ─── Types ────────────────────────────────────────────────────────────────────

@dataclass
class TypeNode(Node):
    name: str          # i32, u64, ptr, bool, void, struct-name
    ptr_depth: int = 0 # number of * prefixes


# ─── Expressions ──────────────────────────────────────────────────────────────

@dataclass
class IntLit(Expr):
    value: int

@dataclass
class StrLit(Expr):
    value: str
    label: str = ''   # filled by codegen

@dataclass
class Ident(Expr):
    name: str

@dataclass
class RegExpr(Expr):
    name: str   # rax, rdi, …

@dataclass
class BinOp(Expr):
    op: str
    left: Expr
    right: Expr

@dataclass
class UnOp(Expr):
    op: str      # -, !, ~, &, *
    operand: Expr

@dataclass
class Assign(Expr):
    op: str      # =, +=, -=, *=, /=, &=, |=
    target: Expr
    value: Expr

@dataclass
class Call(Expr):
    func: str
    args: List[Expr] = field(default_factory=list)

@dataclass
class MacroCall(Expr):
    name: str
    args: List[Any] = field(default_factory=list)   # Expr or Block

@dataclass
class FieldAccess(Expr):
    obj: Expr
    field: str

@dataclass
class Index(Expr):
    obj: Expr
    idx: Expr

@dataclass
class Deref(Expr):
    expr: Expr

@dataclass
class AddrOf(Expr):
    expr: Expr

@dataclass
class Cast(Expr):
    typ: TypeNode
    expr: Expr


# ─── Statements ───────────────────────────────────────────────────────────────

@dataclass
class Block(Stmt):
    stmts: List[Stmt] = field(default_factory=list)

@dataclass
class VarDecl(Stmt):
    name: str
    typ: TypeNode
    value: Optional[Expr] = None

@dataclass
class ExprStmt(Stmt):
    expr: Expr

@dataclass
class ReturnStmt(Stmt):
    value: Optional[Expr] = None

@dataclass
class RetStmt(Stmt):
    """Low-level ret instruction"""
    pass

@dataclass
class IfStmt(Stmt):
    cond: Expr
    then: Block
    else_: Optional[Block] = None

@dataclass
class WhileStmt(Stmt):
    cond: Expr
    body: Block

@dataclass
class LoopStmt(Stmt):
    body: Block

@dataclass
class BreakStmt(Stmt):
    pass

@dataclass
class ContinueStmt(Stmt):
    pass

@dataclass
class AsmBlock(Stmt):
    lines: List[str]    # raw asm strings

@dataclass
class SyscallStmt(Stmt):
    """syscall wrapper: syscall write(fd, buf, size)"""
    name: Optional[str]   # None = raw syscall
    args: List[Expr] = field(default_factory=list)

@dataclass
class RegAssign(Stmt):
    """rax = rdi + rsi  — low-level register assignment"""
    reg: str
    value: Expr

@dataclass
class MacroCallStmt(Stmt):
    name: str
    args: List[Any] = field(default_factory=list)


# ─── Top-level declarations ───────────────────────────────────────────────────

@dataclass
class Param(Node):
    name: str
    typ: TypeNode

@dataclass
class FnDecl(Node):
    name: str
    params: List[Param]
    ret_type: TypeNode
    body: Block
    is_lowlevel: bool = False   # fn add { rax = ... }
    exported: bool = False

@dataclass
class StructDecl(Node):
    name: str
    fields: List[Param]

@dataclass
class MacroDef(Node):
    name: str
    params: List[str]   # param names (no types — macro language)
    body: Block

@dataclass
class Program(Node):
    structs:  List[StructDecl] = field(default_factory=list)
    macros:   List[MacroDef]   = field(default_factory=list)
    fns:      List[FnDecl]     = field(default_factory=list)
    globals_: List[VarDecl]    = field(default_factory=list)
