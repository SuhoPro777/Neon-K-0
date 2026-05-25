"""
Neon K-0 — Macro Expander
Compile-time AST transformation (zero runtime cost)
"""

import copy
from typing import Dict, List, Any, Optional
from ast_nodes import *


class MacroError(Exception):
    def __init__(self, msg):
        super().__init__(f"[Macro] {msg}")


class MacroExpander:
    """
    Expands macro invocations in-place on the AST.
    Each macro definition is stored and when a Call/MacroCall node
    matches a known macro name, it is expanded by substituting
    parameters into a deep copy of the macro body.
    """

    def __init__(self, program: Program):
        self.program = program
        self.macros: Dict[str, MacroDef] = {}

    def expand(self) -> Program:
        # Register all macros
        for m in self.program.macros:
            self.macros[m.name] = m

        # Expand globals
        expanded_globals = []
        for g in self.program.globals_:
            expanded_globals.append(self._expand_var_decl(g))
        self.program.globals_ = expanded_globals

        # Expand each function
        for fn in self.program.fns:
            fn.body = self._expand_block(fn.body)

        return self.program

    # ─── Block / Statement expansion ──────────────────────────────────────────

    def _expand_block(self, block: Block) -> Block:
        new_stmts = []
        for stmt in block.stmts:
            result = self._expand_stmt(stmt)
            if isinstance(result, list):
                new_stmts.extend(result)
            elif isinstance(result, Block):
                new_stmts.extend(result.stmts)
            elif result is not None:
                new_stmts.append(result)
        return Block(new_stmts)

    def _expand_stmt(self, stmt: Stmt):
        if isinstance(stmt, VarDecl):
            return self._expand_var_decl(stmt)

        elif isinstance(stmt, ExprStmt):
            expr = stmt.expr
            # macro call as statement: foo(args)
            if isinstance(expr, Call) and expr.func in self.macros:
                return self._expand_macro_call(expr.func, expr.args)
            if isinstance(expr, MacroCall) and expr.name in self.macros:
                return self._expand_macro_call(expr.name, expr.args)
            return ExprStmt(self._expand_expr(expr))

        elif isinstance(stmt, ReturnStmt):
            if stmt.value:
                stmt.value = self._expand_expr(stmt.value)
            return stmt

        elif isinstance(stmt, IfStmt):
            stmt.cond = self._expand_expr(stmt.cond)
            stmt.then = self._expand_block(stmt.then)
            if stmt.else_:
                stmt.else_ = self._expand_block(stmt.else_)
            return stmt

        elif isinstance(stmt, WhileStmt):
            stmt.cond = self._expand_expr(stmt.cond)
            stmt.body = self._expand_block(stmt.body)
            return stmt

        elif isinstance(stmt, LoopStmt):
            stmt.body = self._expand_block(stmt.body)
            return stmt

        elif isinstance(stmt, RegAssign):
            stmt.value = self._expand_expr(stmt.value)
            return stmt

        elif isinstance(stmt, MacroCallStmt):
            if stmt.name in self.macros:
                return self._expand_macro_call(stmt.name, stmt.args)
            return stmt

        return stmt

    def _expand_var_decl(self, decl: VarDecl) -> VarDecl:
        if decl.value:
            decl.value = self._expand_expr(decl.value)
        return decl

    # ─── Expression expansion ─────────────────────────────────────────────────

    def _expand_expr(self, expr: Expr) -> Expr:
        if isinstance(expr, Call) and expr.func in self.macros:
            result = self._expand_macro_call(expr.func, expr.args)
            # if macro returns a block, wrap as void expr
            if isinstance(result, Block):
                # We can't embed blocks in expr context easily.
                # The macro should have been an ExprStmt.
                return IntLit(0)
            return expr  # leave to codegen

        if isinstance(expr, MacroCall) and expr.name in self.macros:
            self._expand_macro_call(expr.name, expr.args)
            return IntLit(0)

        if isinstance(expr, BinOp):
            expr.left  = self._expand_expr(expr.left)
            expr.right = self._expand_expr(expr.right)

        if isinstance(expr, UnOp):
            expr.operand = self._expand_expr(expr.operand)

        if isinstance(expr, Assign):
            expr.target = self._expand_expr(expr.target)
            expr.value  = self._expand_expr(expr.value)

        if isinstance(expr, AddrOf):
            expr.expr = self._expand_expr(expr.expr)

        if isinstance(expr, Deref):
            expr.expr = self._expand_expr(expr.expr)

        if isinstance(expr, Call):
            expr.args = [self._expand_expr(a) for a in expr.args]

        return expr

    # ─── Macro expansion core ─────────────────────────────────────────────────

    def _expand_macro_call(self, name: str, args: List[Any]):
        macro = self.macros[name]
        if len(args) != len(macro.params):
            raise MacroError(
                f"Macro '{name}' expects {len(macro.params)} args, "
                f"got {len(args)}"
            )

        # Build substitution map
        subst: Dict[str, Any] = {}
        for pname, arg in zip(macro.params, args):
            subst[pname] = arg

        # Deep-copy body and substitute
        body_copy = copy.deepcopy(macro.body)
        return self._subst_block(body_copy, subst)

    def _subst_block(self, block: Block, subst: Dict[str, Any]) -> Block:
        new_stmts = []
        for stmt in block.stmts:
            result = self._subst_stmt(stmt, subst)
            if isinstance(result, list):
                new_stmts.extend(result)
            elif result is not None:
                new_stmts.append(result)
        return Block(new_stmts)

    def _subst_stmt(self, stmt: Stmt, subst: Dict[str, Any]):
        if isinstance(stmt, VarDecl):
            if stmt.value:
                stmt.value = self._subst_expr(stmt.value, subst)
            return stmt

        elif isinstance(stmt, ExprStmt):
            # if the whole stmt is a bare identifier matching a block param
            if isinstance(stmt.expr, Ident) and stmt.expr.name in subst:
                val = subst[stmt.expr.name]
                if isinstance(val, Block):
                    return self._subst_block(val, subst).stmts
            stmt.expr = self._subst_expr(stmt.expr, subst)
            return stmt

        elif isinstance(stmt, ReturnStmt):
            if stmt.value:
                stmt.value = self._subst_expr(stmt.value, subst)
            return stmt

        elif isinstance(stmt, RegAssign):
            stmt.value = self._subst_expr(stmt.value, subst)
            return stmt

        elif isinstance(stmt, IfStmt):
            stmt.cond = self._subst_expr(stmt.cond, subst)
            stmt.then = self._subst_block(stmt.then, subst)
            if stmt.else_:
                stmt.else_ = self._subst_block(stmt.else_, subst)
            return stmt

        elif isinstance(stmt, WhileStmt):
            stmt.cond = self._subst_expr(stmt.cond, subst)
            stmt.body = self._subst_block(stmt.body, subst)
            return stmt

        elif isinstance(stmt, LoopStmt):
            stmt.body = self._subst_block(stmt.body, subst)
            return stmt

        return stmt

    def _subst_expr(self, expr: Expr, subst: Dict[str, Any]) -> Expr:
        if isinstance(expr, Ident) and expr.name in subst:
            val = subst[expr.name]
            if isinstance(val, Expr):
                return copy.deepcopy(val)
            # if it's a block substituted in expr context — skip
            return expr

        if isinstance(expr, BinOp):
            expr.left  = self._subst_expr(expr.left,  subst)
            expr.right = self._subst_expr(expr.right, subst)

        if isinstance(expr, UnOp):
            expr.operand = self._subst_expr(expr.operand, subst)

        if isinstance(expr, Assign):
            expr.target = self._subst_expr(expr.target, subst)
            expr.value  = self._subst_expr(expr.value,  subst)

        if isinstance(expr, Call):
            expr.args = [self._subst_expr(a, subst)
                         for a in expr.args if isinstance(a, Expr)]

        if isinstance(expr, AddrOf):
            expr.expr = self._subst_expr(expr.expr, subst)

        if isinstance(expr, Deref):
            expr.expr = self._subst_expr(expr.expr, subst)

        return expr
