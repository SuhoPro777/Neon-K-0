"""
Neon K-0 (Kernel Zero) - Lexer
Tokenizes .ast source files
"""

import re
from dataclasses import dataclass
from enum import Enum, auto
from typing import List, Optional


class TT(Enum):
    # Literals
    INT         = auto()
    STRING      = auto()
    IDENT       = auto()

    # Keywords
    FN          = auto()
    RETURN      = auto()
    IF          = auto()
    ELSE        = auto()
    WHILE       = auto()
    LOOP        = auto()
    STRUCT      = auto()
    MACRO       = auto()
    ASM         = auto()
    SYSCALL     = auto()
    RET         = auto()
    LET         = auto()  # reserved but unused

    # Types
    I8  = auto(); I16 = auto(); I32 = auto(); I64 = auto()
    U8  = auto(); U16 = auto(); U32 = auto(); U64 = auto()
    PTR = auto(); BOOL = auto(); VOID = auto()

    # Registers
    RAX = auto(); RBX = auto(); RCX = auto(); RDX = auto()
    RSI = auto(); RDI = auto(); RSP = auto(); RBP = auto()
    R8  = auto(); R9  = auto(); R10 = auto(); R11 = auto()
    R12 = auto(); R13 = auto(); R14 = auto(); R15 = auto()
    EAX = auto(); EBX = auto(); ECX = auto(); EDX = auto()
    AL  = auto(); BL  = auto(); CL  = auto(); DL  = auto()

    # Operators
    PLUS    = auto(); MINUS   = auto(); STAR    = auto(); SLASH   = auto()
    PERCENT = auto(); AMP     = auto(); PIPE    = auto(); CARET   = auto()
    TILDE   = auto(); LSHIFT  = auto(); RSHIFT  = auto()

    # Comparison
    EQ  = auto(); NEQ = auto(); LT  = auto(); GT  = auto()
    LEQ = auto(); GEQ = auto()

    # Logical
    AND = auto(); OR  = auto(); NOT = auto()

    # Assignment
    ASSIGN      = auto()
    PLUS_ASSIGN = auto(); MINUS_ASSIGN = auto()
    STAR_ASSIGN = auto(); SLASH_ASSIGN = auto()
    AND_ASSIGN  = auto(); OR_ASSIGN   = auto()

    # Punctuation
    LPAREN  = auto(); RPAREN  = auto()
    LBRACE  = auto(); RBRACE  = auto()
    LBRACKET= auto(); RBRACKET= auto()
    COMMA   = auto(); COLON   = auto(); SEMICOLON = auto()
    DOT     = auto(); ARROW   = auto(); HASH      = auto()

    # Special
    EOF     = auto()
    NEWLINE = auto()


KEYWORDS = {
    'fn':       TT.FN,
    'return':   TT.RETURN,
    'if':       TT.IF,
    'else':     TT.ELSE,
    'while':    TT.WHILE,
    'loop':     TT.LOOP,
    'struct':   TT.STRUCT,
    'macro':    TT.MACRO,
    'asm':      TT.ASM,
    'syscall':  TT.SYSCALL,
    'ret':      TT.RET,
    # types
    'i8':  TT.I8,  'i16': TT.I16, 'i32': TT.I32, 'i64': TT.I64,
    'u8':  TT.U8,  'u16': TT.U16, 'u32': TT.U32, 'u64': TT.U64,
    'ptr': TT.PTR, 'bool':TT.BOOL,'void':TT.VOID,
    'true': TT.INT, 'false': TT.INT,
    # registers
    'rax': TT.RAX, 'rbx': TT.RBX, 'rcx': TT.RCX, 'rdx': TT.RDX,
    'rsi': TT.RSI, 'rdi': TT.RDI, 'rsp': TT.RSP, 'rbp': TT.RBP,
    'r8':  TT.R8,  'r9':  TT.R9,  'r10': TT.R10, 'r11': TT.R11,
    'r12': TT.R12, 'r13': TT.R13, 'r14': TT.R14, 'r15': TT.R15,
    'eax': TT.EAX, 'ebx': TT.EBX, 'ecx': TT.ECX, 'edx': TT.EDX,
    'al':  TT.AL,  'bl':  TT.BL,  'cl':  TT.CL,  'dl':  TT.DL,
}

REGISTERS = {
    TT.RAX, TT.RBX, TT.RCX, TT.RDX, TT.RSI, TT.RDI, TT.RSP, TT.RBP,
    TT.R8,  TT.R9,  TT.R10, TT.R11, TT.R12, TT.R13, TT.R14, TT.R15,
    TT.EAX, TT.EBX, TT.ECX, TT.EDX,
    TT.AL,  TT.BL,  TT.CL,  TT.DL,
}

TYPES = {TT.I8, TT.I16, TT.I32, TT.I64,
         TT.U8, TT.U16, TT.U32, TT.U64,
         TT.PTR, TT.BOOL, TT.VOID}


@dataclass
class Token:
    type: TT
    value: str
    line: int
    col: int

    def __repr__(self):
        return f"Token({self.type.name}, {self.value!r}, {self.line}:{self.col})"


class LexError(Exception):
    def __init__(self, msg, line, col):
        super().__init__(f"[Lexer] Line {line}:{col} — {msg}")
        self.line = line
        self.col  = col


class Lexer:
    def __init__(self, source: str):
        self.src   = source
        self.pos   = 0
        self.line  = 1
        self.col   = 1
        self.tokens: List[Token] = []

    def peek(self, offset=0) -> str:
        p = self.pos + offset
        return self.src[p] if p < len(self.src) else '\0'

    def advance(self) -> str:
        ch = self.src[self.pos]
        self.pos += 1
        if ch == '\n':
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def make(self, tt: TT, val: str, line=None, col=None) -> Token:
        return Token(tt, val, line or self.line, col or self.col)

    def skip_whitespace_and_comments(self):
        while self.pos < len(self.src):
            ch = self.peek()
            if ch in ' \t\r':
                self.advance()
            elif ch == '/' and self.peek(1) == '/':
                while self.pos < len(self.src) and self.peek() != '\n':
                    self.advance()
            elif ch == '/' and self.peek(1) == '*':
                self.advance(); self.advance()
                while self.pos < len(self.src):
                    if self.peek() == '*' and self.peek(1) == '/':
                        self.advance(); self.advance()
                        break
                    self.advance()
            else:
                break

    def read_string(self, line, col) -> Token:
        self.advance()  # consume "
        buf = []
        while self.pos < len(self.src):
            ch = self.advance()
            if ch == '"':
                break
            if ch == '\\':
                esc = self.advance()
                ch = {'n': '\n', 't': '\t', 'r': '\r',
                      '\\': '\\', '"': '"', '0': '\0'}.get(esc, esc)
            buf.append(ch)
        return Token(TT.STRING, ''.join(buf), line, col)

    def read_number(self, line, col) -> Token:
        buf = []
        if self.peek() == '0' and self.peek(1) in 'xX':
            self.advance(); self.advance()  # consume 0x
            while re.match(r'[0-9a-fA-F_]', self.peek()):
                ch = self.advance()
                if ch != '_': buf.append(ch)
            return Token(TT.INT, '0x' + ''.join(buf), line, col)
        else:
            while re.match(r'[0-9_]', self.peek()):
                ch = self.advance()
                if ch != '_': buf.append(ch)
        return Token(TT.INT, ''.join(buf), line, col)

    def read_ident(self, line, col) -> Token:
        buf = []
        while re.match(r'[a-zA-Z0-9_]', self.peek()):
            buf.append(self.advance())
        val = ''.join(buf)
        tt  = KEYWORDS.get(val, TT.IDENT)
        # handle true/false
        if val == 'true':
            return Token(TT.INT, '1', line, col)
        if val == 'false':
            return Token(TT.INT, '0', line, col)
        return Token(tt, val, line, col)

    def tokenize(self) -> List[Token]:
        while self.pos < len(self.src):
            self.skip_whitespace_and_comments()
            if self.pos >= len(self.src):
                break

            line, col = self.line, self.col
            ch = self.peek()

            if ch == '\n':
                self.advance()
                continue  # skip newlines at token level

            elif ch == '"':
                self.tokens.append(self.read_string(line, col))

            elif ch.isdigit():
                self.tokens.append(self.read_number(line, col))

            elif ch.isalpha() or ch == '_':
                self.tokens.append(self.read_ident(line, col))

            elif ch == '-':
                self.advance()
                if self.peek() == '>':
                    self.advance()
                    self.tokens.append(Token(TT.ARROW, '->', line, col))
                elif self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.MINUS_ASSIGN, '-=', line, col))
                else:
                    self.tokens.append(Token(TT.MINUS, '-', line, col))

            elif ch == '+':
                self.advance()
                if self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.PLUS_ASSIGN, '+=', line, col))
                else:
                    self.tokens.append(Token(TT.PLUS, '+', line, col))

            elif ch == '*':
                self.advance()
                if self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.STAR_ASSIGN, '*=', line, col))
                else:
                    self.tokens.append(Token(TT.STAR, '*', line, col))

            elif ch == '/':
                self.advance()
                if self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.SLASH_ASSIGN, '/=', line, col))
                else:
                    self.tokens.append(Token(TT.SLASH, '/', line, col))

            elif ch == '%':
                self.advance()
                self.tokens.append(Token(TT.PERCENT, '%', line, col))

            elif ch == '&':
                self.advance()
                if self.peek() == '&':
                    self.advance()
                    self.tokens.append(Token(TT.AND, '&&', line, col))
                elif self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.AND_ASSIGN, '&=', line, col))
                else:
                    self.tokens.append(Token(TT.AMP, '&', line, col))

            elif ch == '|':
                self.advance()
                if self.peek() == '|':
                    self.advance()
                    self.tokens.append(Token(TT.OR, '||', line, col))
                elif self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.OR_ASSIGN, '|=', line, col))
                else:
                    self.tokens.append(Token(TT.PIPE, '|', line, col))

            elif ch == '^':
                self.advance()
                self.tokens.append(Token(TT.CARET, '^', line, col))

            elif ch == '~':
                self.advance()
                self.tokens.append(Token(TT.TILDE, '~', line, col))

            elif ch == '<':
                self.advance()
                if self.peek() == '<':
                    self.advance()
                    self.tokens.append(Token(TT.LSHIFT, '<<', line, col))
                elif self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.LEQ, '<=', line, col))
                else:
                    self.tokens.append(Token(TT.LT, '<', line, col))

            elif ch == '>':
                self.advance()
                if self.peek() == '>':
                    self.advance()
                    self.tokens.append(Token(TT.RSHIFT, '>>', line, col))
                elif self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.GEQ, '>=', line, col))
                else:
                    self.tokens.append(Token(TT.GT, '>', line, col))

            elif ch == '=':
                self.advance()
                if self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.EQ, '==', line, col))
                else:
                    self.tokens.append(Token(TT.ASSIGN, '=', line, col))

            elif ch == '!':
                self.advance()
                if self.peek() == '=':
                    self.advance()
                    self.tokens.append(Token(TT.NEQ, '!=', line, col))
                else:
                    self.tokens.append(Token(TT.NOT, '!', line, col))

            elif ch == '(':
                self.advance()
                self.tokens.append(Token(TT.LPAREN, '(', line, col))
            elif ch == ')':
                self.advance()
                self.tokens.append(Token(TT.RPAREN, ')', line, col))
            elif ch == '{':
                self.advance()
                self.tokens.append(Token(TT.LBRACE, '{', line, col))
            elif ch == '}':
                self.advance()
                self.tokens.append(Token(TT.RBRACE, '}', line, col))
            elif ch == '[':
                self.advance()
                self.tokens.append(Token(TT.LBRACKET, '[', line, col))
            elif ch == ']':
                self.advance()
                self.tokens.append(Token(TT.RBRACKET, ']', line, col))
            elif ch == ',':
                self.advance()
                self.tokens.append(Token(TT.COMMA, ',', line, col))
            elif ch == ':':
                self.advance()
                self.tokens.append(Token(TT.COLON, ':', line, col))
            elif ch == ';':
                self.advance()
                self.tokens.append(Token(TT.SEMICOLON, ';', line, col))
            elif ch == '.':
                self.advance()
                self.tokens.append(Token(TT.DOT, '.', line, col))
            elif ch == '#':
                self.advance()
                self.tokens.append(Token(TT.HASH, '#', line, col))
            else:
                raise LexError(f"Unknown character '{ch}'", line, col)

        self.tokens.append(Token(TT.EOF, '', self.line, self.col))
        return self.tokens
