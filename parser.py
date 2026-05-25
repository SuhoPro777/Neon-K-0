"""
Neon K-0 — Parser
Converts token stream → AST
"""

from typing import List, Optional
from lexer import TT, Token, REGISTERS, TYPES
from ast_nodes import *


class ParseError(Exception):
    def __init__(self, msg, tok: Token):
        super().__init__(f"[Parser] Line {tok.line}:{tok.col} — {msg} (got {tok.type.name} '{tok.value}')")
        self.tok = tok


class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos    = 0

    # ─── Helpers ──────────────────────────────────────────────────────────────

    def peek(self, offset=0) -> Token:
        p = self.pos + offset
        return self.tokens[p] if p < len(self.tokens) else self.tokens[-1]

    def cur(self) -> Token:
        return self.peek()

    def advance(self) -> Token:
        t = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return t

    def check(self, *types) -> bool:
        return self.cur().type in types

    def match(self, *types) -> Optional[Token]:
        if self.check(*types):
            return self.advance()
        return None

    def expect(self, tt: TT, hint='') -> Token:
        if self.cur().type == tt:
            return self.advance()
        raise ParseError(f"Expected {tt.name}{' ('+hint+')' if hint else ''}", self.cur())

    def is_type(self) -> bool:
        return self.cur().type in TYPES or (
            self.cur().type == TT.IDENT and self.peek(1).type == TT.COLON
        )

    def is_register(self) -> bool:
        return self.cur().type in REGISTERS

    # ─── Type ─────────────────────────────────────────────────────────────────

    def parse_type(self) -> TypeNode:
        depth = 0
        while self.match(TT.STAR):
            depth += 1
        if self.cur().type in TYPES:
            name = self.advance().value
        elif self.cur().type == TT.IDENT:
            name = self.advance().value
        else:
            raise ParseError("Expected type", self.cur())
        return TypeNode(name, depth)

    # ─── Expressions ──────────────────────────────────────────────────────────

    def parse_expr(self) -> Expr:
        return self.parse_assign()

    def parse_assign(self) -> Expr:
        left = self.parse_or()
        ops = {TT.ASSIGN, TT.PLUS_ASSIGN, TT.MINUS_ASSIGN,
               TT.STAR_ASSIGN, TT.SLASH_ASSIGN, TT.AND_ASSIGN, TT.OR_ASSIGN}
        if self.cur().type in ops:
            op  = self.advance().value
            val = self.parse_assign()
            return Assign(op, left, val)
        return left

    def parse_or(self) -> Expr:
        left = self.parse_and()
        while self.check(TT.OR):
            op = self.advance().value
            left = BinOp(op, left, self.parse_and())
        return left

    def parse_and(self) -> Expr:
        left = self.parse_cmp()
        while self.check(TT.AND):
            op = self.advance().value
            left = BinOp(op, left, self.parse_cmp())
        return left

    def parse_cmp(self) -> Expr:
        left = self.parse_bitor()
        cmp_ops = {TT.EQ, TT.NEQ, TT.LT, TT.GT, TT.LEQ, TT.GEQ}
        while self.cur().type in cmp_ops:
            op = self.advance().value
            left = BinOp(op, left, self.parse_bitor())
        return left

    def parse_bitor(self) -> Expr:
        left = self.parse_bitxor()
        while self.check(TT.PIPE):
            op = self.advance().value
            left = BinOp(op, left, self.parse_bitxor())
        return left

    def parse_bitxor(self) -> Expr:
        left = self.parse_bitand()
        while self.check(TT.CARET):
            op = self.advance().value
            left = BinOp(op, left, self.parse_bitand())
        return left

    def parse_bitand(self) -> Expr:
        left = self.parse_shift()
        while self.check(TT.AMP):
            op = self.advance().value
            left = BinOp(op, left, self.parse_shift())
        return left

    def parse_shift(self) -> Expr:
        left = self.parse_add()
        while self.cur().type in {TT.LSHIFT, TT.RSHIFT}:
            op = self.advance().value
            left = BinOp(op, left, self.parse_add())
        return left

    def parse_add(self) -> Expr:
        left = self.parse_mul()
        while self.cur().type in {TT.PLUS, TT.MINUS}:
            op = self.advance().value
            left = BinOp(op, left, self.parse_mul())
        return left

    def parse_mul(self) -> Expr:
        left = self.parse_unary()
        while self.cur().type in {TT.STAR, TT.SLASH, TT.PERCENT}:
            op = self.advance().value
            left = BinOp(op, left, self.parse_unary())
        return left

    def parse_unary(self) -> Expr:
        if self.check(TT.MINUS):
            self.advance()
            return UnOp('-', self.parse_unary())
        if self.check(TT.NOT):
            self.advance()
            return UnOp('!', self.parse_unary())
        if self.check(TT.TILDE):
            self.advance()
            return UnOp('~', self.parse_unary())
        if self.check(TT.AMP):
            self.advance()
            return AddrOf(self.parse_unary())
        if self.check(TT.STAR):
            self.advance()
            return Deref(self.parse_unary())
        return self.parse_postfix()

    def parse_postfix(self) -> Expr:
        expr = self.parse_primary()
        while True:
            if self.check(TT.DOT):
                self.advance()
                fname = self.expect(TT.IDENT, 'field name').value
                expr = FieldAccess(expr, fname)
            elif self.check(TT.LBRACKET):
                self.advance()
                idx = self.parse_expr()
                self.expect(TT.RBRACKET)
                expr = Index(expr, idx)
            else:
                break
        return expr

    def parse_primary(self) -> Expr:
        tok = self.cur()

        # integer literal
        if tok.type == TT.INT:
            self.advance()
            val = tok.value
            if val.startswith('0x') or val.startswith('0X'):
                return IntLit(int(val, 16))
            return IntLit(int(val, 10))

        # string literal
        if tok.type == TT.STRING:
            self.advance()
            return StrLit(tok.value)

        # register
        if tok.type in REGISTERS:
            self.advance()
            return RegExpr(tok.value)

        # identifier or function call or macro call
        if tok.type == TT.IDENT:
            self.advance()
            name = tok.value
            if self.check(TT.LPAREN):
                self.advance()
                args = []
                while not self.check(TT.RPAREN) and not self.check(TT.EOF):
                    args.append(self.parse_expr())
                    if not self.match(TT.COMMA):
                        break
                self.expect(TT.RPAREN)
                return Call(name, args)
            if self.check(TT.HASH):  # macro call: name#(...)
                self.advance()
                return self._parse_macro_call(name)
            return Ident(name)

        # parenthesized
        if tok.type == TT.LPAREN:
            self.advance()
            e = self.parse_expr()
            self.expect(TT.RPAREN)
            return e

        raise ParseError("Expected expression", tok)

    def _parse_macro_call(self, name: str) -> MacroCall:
        self.expect(TT.LPAREN)
        args = []
        while not self.check(TT.RPAREN) and not self.check(TT.EOF):
            if self.check(TT.LBRACE):
                args.append(self.parse_block())
            else:
                args.append(self.parse_expr())
            if not self.match(TT.COMMA):
                break
        self.expect(TT.RPAREN)
        return MacroCall(name, args)

    # ─── Statements ───────────────────────────────────────────────────────────

    def parse_block(self) -> Block:
        self.expect(TT.LBRACE)
        stmts = []
        while not self.check(TT.RBRACE) and not self.check(TT.EOF):
            s = self.parse_stmt()
            if s is not None:
                stmts.append(s)
        self.expect(TT.RBRACE)
        return Block(stmts)

    def parse_stmt(self) -> Optional[Stmt]:
        tok = self.cur()

        # return
        if tok.type == TT.RETURN:
            self.advance()
            val = None
            if not self.check(TT.RBRACE) and not self.check(TT.EOF):
                val = self.parse_expr()
            self.match(TT.SEMICOLON)
            return ReturnStmt(val)

        # ret (low-level)
        if tok.type == TT.RET:
            self.advance()
            self.match(TT.SEMICOLON)
            return RetStmt()

        # asm block
        if tok.type == TT.ASM:
            return self.parse_asm_block()

        # syscall
        if tok.type == TT.SYSCALL:
            return self.parse_syscall()

        # if
        if tok.type == TT.IF:
            return self.parse_if()

        # while
        if tok.type == TT.WHILE:
            return self.parse_while()

        # loop
        if tok.type == TT.LOOP:
            self.advance()
            body = self.parse_block()
            return LoopStmt(body)

        # variable declaration: name : type [= expr]
        if tok.type == TT.IDENT and self.peek(1).type == TT.COLON:
            return self.parse_var_decl()

        # register assignment: rax = expr
        if tok.type in REGISTERS:
            reg = self.advance().value
            ops = {TT.ASSIGN, TT.PLUS_ASSIGN, TT.MINUS_ASSIGN,
                   TT.STAR_ASSIGN, TT.SLASH_ASSIGN}
            if self.cur().type in ops:
                op  = self.advance().value
                val = self.parse_expr()
                self.match(TT.SEMICOLON)
                if op == '=':
                    return RegAssign(reg, val)
                else:
                    # desugar: rax += x  →  rax = rax op x
                    sym = op[0]  # + - * /
                    return RegAssign(reg, BinOp(sym, RegExpr(reg), val))
            raise ParseError("Expected assignment after register", self.cur())

        # macro invocation as statement: name(args)  where name is known macro
        # We handle all IDENT(...) as expr-stmt and let macro expander sort it
        # expression statement
        expr = self.parse_expr()
        self.match(TT.SEMICOLON)
        return ExprStmt(expr)

    def parse_var_decl(self) -> VarDecl:
        name = self.expect(TT.IDENT, 'variable name').value
        self.expect(TT.COLON)
        typ  = self.parse_type()
        val  = None
        if self.match(TT.ASSIGN):
            val = self.parse_expr()
        self.match(TT.SEMICOLON)
        return VarDecl(name, typ, val)

    def parse_if(self) -> IfStmt:
        self.expect(TT.IF)
        cond = self.parse_expr()
        then = self.parse_block()
        else_ = None
        if self.match(TT.ELSE):
            if self.check(TT.IF):
                else_ = Block([self.parse_if()])
            else:
                else_ = self.parse_block()
        return IfStmt(cond, then, else_)

    def parse_while(self) -> WhileStmt:
        self.expect(TT.WHILE)
        cond = self.parse_expr()
        body = self.parse_block()
        return WhileStmt(cond, body)

    def parse_asm_block(self) -> AsmBlock:
        self.expect(TT.ASM)
        self.expect(TT.LBRACE)
        lines = []
        while not self.check(TT.RBRACE) and not self.check(TT.EOF):
            start_line = self.cur().line
            parts = []
            while (not self.check(TT.RBRACE) and
                   not self.check(TT.EOF) and
                   self.cur().line == start_line):
                parts.append(self.advance())
            if parts:
                # Reconstruct with smart spacing: no space before comma
                buf = parts[0].value
                for i in range(1, len(parts)):
                    tok = parts[i]
                    if tok.value == ',':
                        buf += ','
                    elif i > 0 and parts[i-1].value == ',':
                        buf += ' ' + tok.value
                    else:
                        buf += ' ' + tok.value
                lines.append(buf)
        self.expect(TT.RBRACE)
        return AsmBlock(lines)

    def parse_syscall(self) -> SyscallStmt:
        self.expect(TT.SYSCALL)
        if self.check(TT.IDENT):
            name = self.advance().value
            self.expect(TT.LPAREN)
            args = []
            while not self.check(TT.RPAREN) and not self.check(TT.EOF):
                args.append(self.parse_expr())
                if not self.match(TT.COMMA):
                    break
            self.expect(TT.RPAREN)
            return SyscallStmt(name, args)
        self.match(TT.SEMICOLON)
        return SyscallStmt(None, [])

    # ─── Top-level ────────────────────────────────────────────────────────────

    def parse_fn(self) -> FnDecl:
        self.expect(TT.FN)
        name = self.expect(TT.IDENT, 'function name').value
        params = []
        ret_type = TypeNode('void')
        is_lowlevel = False

        if self.check(TT.LPAREN):
            self.advance()
            while not self.check(TT.RPAREN) and not self.check(TT.EOF):
                pname = self.expect(TT.IDENT, 'param name').value
                self.expect(TT.COLON)
                ptype = self.parse_type()
                params.append(Param(pname, ptype))
                if not self.match(TT.COMMA):
                    break
            self.expect(TT.RPAREN)
            if self.match(TT.ARROW):
                ret_type = self.parse_type()
        else:
            # low-level: fn name { ... }
            is_lowlevel = True

        body = self.parse_block()
        return FnDecl(name, params, ret_type, body, is_lowlevel)

    def parse_struct(self) -> StructDecl:
        self.expect(TT.STRUCT)
        name = self.expect(TT.IDENT, 'struct name').value
        self.expect(TT.LBRACE)
        fields = []
        while not self.check(TT.RBRACE) and not self.check(TT.EOF):
            fname = self.expect(TT.IDENT, 'field name').value
            self.expect(TT.COLON)
            ftype = self.parse_type()
            fields.append(Param(fname, ftype))
            self.match(TT.SEMICOLON)
            self.match(TT.COMMA)
        self.expect(TT.RBRACE)
        return StructDecl(name, fields)

    def parse_macro(self) -> MacroDef:
        self.expect(TT.MACRO)
        name = self.expect(TT.IDENT, 'macro name').value
        self.expect(TT.LPAREN)
        params = []
        while not self.check(TT.RPAREN) and not self.check(TT.EOF):
            params.append(self.expect(TT.IDENT, 'macro param').value)
            if not self.match(TT.COMMA):
                break
        self.expect(TT.RPAREN)
        body = self.parse_block()
        return MacroDef(name, params, body)

    def parse_program(self) -> Program:
        prog = Program()
        while not self.check(TT.EOF):
            if self.check(TT.FN):
                prog.fns.append(self.parse_fn())
            elif self.check(TT.STRUCT):
                prog.structs.append(self.parse_struct())
            elif self.check(TT.MACRO):
                prog.macros.append(self.parse_macro())
            elif self.cur().type == TT.IDENT and self.peek(1).type == TT.COLON:
                # global var
                prog.globals_.append(self.parse_var_decl())
            else:
                raise ParseError("Unexpected top-level token", self.cur())
        return prog
