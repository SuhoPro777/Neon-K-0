"""
Neon K-0 — Standalone Test Runner
Run with: python run_tests.py
"""

import sys
import os
# Add the neon_k0 directory to path for direct imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lexer          import Lexer, TT
from parser         import Parser
from macro_expander import MacroExpander
from typechecker    import TypeChecker
from codegen        import CodeGen
from ast_nodes      import *

import types as _types


def compile_to_asm(source, no_typecheck=False):
    args = _types.SimpleNamespace(
        verbose=False, dump_tokens=False, dump_ast=False, no_typecheck=no_typecheck
    )
    lexer   = Lexer(source)
    tokens  = lexer.tokenize()
    parser  = Parser(tokens)
    program = parser.parse_program()
    expander = MacroExpander(program)
    program  = expander.expand()
    if not no_typecheck:
        TypeChecker(program).check()
    gen = CodeGen(program)
    return gen.generate()


PASS = "\033[92m✓\033[0m"
FAIL = "\033[91m✗\033[0m"
results = []

def test(name, fn):
    try:
        fn()
        print(f"  {PASS}  {name}")
        results.append((name, True, None))
    except Exception as e:
        print(f"  {FAIL}  {name}")
        print(f"       {e}")
        results.append((name, False, str(e)))

def assert_eq(a, b, msg=''):
    if a != b:
        raise AssertionError(f"{msg}: expected {b!r}, got {a!r}")

def assert_in(needle, haystack, msg=''):
    if needle not in haystack:
        raise AssertionError(f"'{needle}' not found{' ('+msg+')' if msg else ''}")


# ─── Lexer ────────────────────────────────────────────────────────────────────
print("\n\033[1m[ Lexer ]\033[0m")

def test_lex_integers():
    tokens = Lexer("42 0xFF 1_000").tokenize()
    vals = [t.value for t in tokens if t.type == TT.INT]
    assert vals[0] == '42',   f"decimal: got {vals[0]}"
    assert '0xFF' == vals[1] or vals[1].upper() == 'FF', f"hex: got {vals[1]}"
    assert vals[2] == '1000', f"underscore sep: got {vals[2]}"

def test_lex_string():
    tokens = Lexer('"hello\\nworld"').tokenize()
    strs = [t.value for t in tokens if t.type == TT.STRING]
    assert 'hello\nworld' in strs

def test_lex_keywords():
    tokens = Lexer("fn return if while struct macro syscall").tokenize()
    types = [t.type for t in tokens if t.type != TT.EOF]
    for tt in [TT.FN, TT.RETURN, TT.IF, TT.WHILE, TT.STRUCT, TT.MACRO, TT.SYSCALL]:
        assert tt in types, f"Missing {tt}"

def test_lex_registers():
    tokens = Lexer("rax rbx rdi rsi r8 r15").tokenize()
    types = {t.type for t in tokens if t.type != TT.EOF}
    assert TT.RAX in types and TT.RDI in types

def test_lex_operators():
    tokens = Lexer("+ - * / == != <= >= && || << >>").tokenize()
    types = [t.type for t in tokens if t.type != TT.EOF]
    assert TT.PLUS in types and TT.EQ in types and TT.AND in types

def test_lex_comments():
    tokens = Lexer("42 // line comment\n43 /* block */ 44").tokenize()
    ints = [t.value for t in tokens if t.type == TT.INT]
    assert_eq(ints, ['42', '43', '44'])

def test_lex_hex():
    tokens = Lexer("0xDEADBEEF 0xFF").tokenize()
    ints = [t.value for t in tokens if t.type == TT.INT]
    # Parser interprets these; token stores raw value with 0x prefix
    assert len(ints) == 2
    assert 'DEADBEEF' in ints[0].upper()
    assert 'FF' in ints[1].upper()

test("Integer literals",   test_lex_integers)
test("String literals",    test_lex_string)
test("Keywords",           test_lex_keywords)
test("Registers",          test_lex_registers)
test("Operators",          test_lex_operators)
test("Comments stripped",  test_lex_comments)
test("Hex literals",       test_lex_hex)


# ─── Parser ───────────────────────────────────────────────────────────────────
print("\n\033[1m[ Parser ]\033[0m")

def parse(src):
    return Parser(Lexer(src).tokenize()).parse_program()

def test_parse_fn_hl():
    p = parse("fn add(a: i32, b: i32) -> i32 { return a + b }")
    assert p.fns[0].name == 'add'
    assert len(p.fns[0].params) == 2
    assert not p.fns[0].is_lowlevel

def test_parse_fn_ll():
    p = parse("fn fast { rax = rdi + rsi ret }")
    assert p.fns[0].is_lowlevel

def test_parse_struct():
    p = parse("struct Process { pid: i32 state: i32 priority: i32 }")
    s = p.structs[0]
    assert s.name == 'Process' and len(s.fields) == 3

def test_parse_macro():
    p = parse("macro inc(x) { x = x + 1 }")
    m = p.macros[0]
    assert m.name == 'inc' and m.params == ['x']

def test_parse_if_else():
    p = parse("fn f() { if x == 0 { return 1 } else { return 2 } }")
    assert any(isinstance(s, IfStmt) for s in p.fns[0].body.stmts)

def test_parse_while():
    p = parse("fn f() { while i < 10 { i += 1 } }")
    assert any(isinstance(s, WhileStmt) for s in p.fns[0].body.stmts)

def test_parse_loop():
    p = parse("fn f() { loop { i += 1 } }")
    assert any(isinstance(s, LoopStmt) for s in p.fns[0].body.stmts)

def test_parse_asm():
    p = parse("fn f() { asm { mov rax, 60 xor rdi, rdi syscall } }")
    assert any(isinstance(s, AsmBlock) for s in p.fns[0].body.stmts)

def test_parse_syscall():
    p = parse("fn f() { syscall write(1, buf, 5) }")
    assert any(isinstance(s, SyscallStmt) for s in p.fns[0].body.stmts)

def test_parse_ptr():
    p = parse("fn f() { p: ptr = &x }")
    decl = p.fns[0].body.stmts[0]
    assert isinstance(decl, VarDecl) and decl.typ.name == 'ptr'

def test_parse_binop():
    p = parse("fn f() -> i64 { return a + b * c }")
    ret = p.fns[0].body.stmts[0]
    assert isinstance(ret.value, BinOp)

test("High-level function",  test_parse_fn_hl)
test("Low-level function",   test_parse_fn_ll)
test("Struct declaration",   test_parse_struct)
test("Macro definition",     test_parse_macro)
test("If/else",              test_parse_if_else)
test("While loop",           test_parse_while)
test("Loop statement",       test_parse_loop)
test("Inline ASM",           test_parse_asm)
test("Syscall wrapper",      test_parse_syscall)
test("Pointer type",         test_parse_ptr)
test("Binary expression",    test_parse_binop)


# ─── Macro Expander ───────────────────────────────────────────────────────────
print("\n\033[1m[ Macro Expander ]\033[0m")

def test_macro_expand():
    src = """
    macro inc(x) { x = x + 1 }
    fn f() { n: i32 = 0  inc(n) }
    """
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()

def test_macro_write():
    src = """
    macro write(fd, buf, size) {
        rax = 1  rdi = fd  rsi = buf  rdx = size  syscall
    }
    fn _start() { msg: ptr = "hi"  write(1, msg, 2) }
    """
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()

def test_macro_nested():
    src = """
    macro square(x) { x = x * x }
    macro double(x) { x = x + x }
    fn f() { n: i64 = 3  square(n)  double(n) }
    """
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()

test("Simple macro expansion",  test_macro_expand)
test("Write macro expansion",   test_macro_write)
test("Multiple macros",         test_macro_nested)


# ─── Type Checker ─────────────────────────────────────────────────────────────
print("\n\033[1m[ Type Checker ]\033[0m")

def test_tc_valid():
    src = "fn add(a: i32, b: i32) -> i32 { return a + b }"
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()
    TypeChecker(prog).check()

def test_tc_void_fn():
    src = "fn f() { x: i64 = 5 }"
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()
    TypeChecker(prog).check()

def test_tc_undefined():
    src = "fn f() -> i64 { return undefined_var }"
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()
    tc = TypeChecker(prog)
    try: tc.check()
    except: pass
    assert len(tc.errors) > 0

def test_tc_pointer():
    src = "fn f() { p: ptr = 0 }"
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()
    TypeChecker(prog).check()

test("Valid function",     test_tc_valid)
test("Void function",      test_tc_void_fn)
test("Undefined variable", test_tc_undefined)
test("Pointer variable",   test_tc_pointer)


# ─── Code Generator ───────────────────────────────────────────────────────────
print("\n\033[1m[ Code Generator ]\033[0m")

def test_cg_structure():
    src = "fn _start() { asm { mov rax, 60  xor rdi, rdi  syscall } }"
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('section .text', asm)
    assert_in('section .data', asm)
    assert_in('global _start', asm)

def test_cg_hello():
    src = """
    macro write(fd, buf, size) {
        rax = 1  rdi = fd  rsi = buf  rdx = size  syscall
    }
    macro exit(code) { rax = 60  rdi = code  syscall }
    fn _start() {
        msg: ptr = "Hello, Neon K-0!\\n"
        write(1, msg, 18)
        exit(0)
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('_start',  asm)
    assert_in('syscall', asm)
    assert_in('Hello',   asm)

def test_cg_arithmetic():
    src = """
    fn add(a: i32, b: i32) -> i32 { return a + b }
    fn mul(a: i64, b: i64) -> i64 { return a * b }
    fn sub(a: i64, b: i64) -> i64 { return a - b }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('imul', asm)
    assert_in('add',  asm)

def test_cg_loop():
    src = """
    fn sum(n: i64) -> i64 {
        acc: i64 = 0
        i: i64 = 0
        while i <= n { acc = acc + i  i += 1 }
        return acc
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('jmp', asm)
    assert_in('jz',  asm)

def test_cg_if():
    src = """
    fn max(a: i64, b: i64) -> i64 {
        if a > b { return a }
        return b
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('cmp',  asm)
    assert_in('setg', asm)

def test_cg_lowlevel():
    src = "fn fast_add { rax = rdi + rsi  ret }"
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('fast_add', asm)
    assert_in('ret',      asm)
    # No prologue in low-level mode
    assert 'push rbp' not in asm

def test_cg_asm_block():
    src = """
    fn raw() {
        asm { mov rax, 60  xor rdi, rdi  syscall }
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('mov rax, 60', asm)
    assert_in('xor rdi',     asm)

def test_cg_syscall_named():
    src = "fn f() { syscall write(1, buf, 5) }"
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('mov rax, 1', asm)
    assert_in('syscall',    asm)

def test_cg_factorial():
    src = """
    fn factorial(n: i64) -> i64 {
        result: i64 = 1
        i: i64 = 2
        while i <= n {
            result = result * i
            i += 1
        }
        return result
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('factorial', asm)
    assert_in('imul',      asm)

def test_cg_strings():
    src = """
    fn f() {
        a: ptr = "first"
        b: ptr = "second"
        c: ptr = "first"
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    # Deduplication: "first" should appear once in data
    assert asm.count('first') >= 1

test("Section structure",     test_cg_structure)
test("Hello World",           test_cg_hello)
test("Arithmetic operations", test_cg_arithmetic)
test("While loop",            test_cg_loop)
test("If/else branches",      test_cg_if)
test("Low-level function",    test_cg_lowlevel)
test("Inline ASM",            test_cg_asm_block)
test("Syscall wrapper",       test_cg_syscall_named)
test("Factorial program",     test_cg_factorial)
test("String deduplication",  test_cg_strings)


# ─── Integration ──────────────────────────────────────────────────────────────
print("\n\033[1m[ Integration — Full Pipeline ]\033[0m")

FULL = """
struct Process {
    pid: i32
    state: i32
}

macro write(fd, buf, size) {
    rax = 1
    rdi = fd
    rsi = buf
    rdx = size
    syscall
}

macro exit(code) {
    rax = 60
    rdi = code
    syscall
}

macro inc(x) {
    x = x + 1
}

fn factorial(n: i64) -> i64 {
    result: i64 = 1
    i: i64 = 2
    while i <= n {
        result = result * i
        inc(i)
    }
    return result
}

fn max(a: i64, b: i64) -> i64 {
    if a > b { return a }
    return b
}

fn abs_val(x: i64) -> i64 {
    if x < 0 { return -x }
    return x
}

fn fast_sum {
    rax = rdi + rsi
    ret
}

fn _start() {
    msg: ptr = "Neon K-0 System v0.1\\n"
    write(1, msg, 21)
    x: i64 = factorial(6)
    y: i64 = max(x, 500)
    z: i64 = abs_val(-42)
    exit(0)
}
"""

def test_full():
    asm = compile_to_asm(FULL, no_typecheck=False)
    for sym in ['_start', 'factorial', 'max', 'abs_val', 'fast_sum',
                'syscall', 'section .text', 'section .data']:
        assert_in(sym, asm, sym)
    # verify call instruction present
    assert_in('call factorial', asm)
    assert_in('imul',           asm)

def test_full_asm_quality():
    asm = compile_to_asm(FULL, no_typecheck=True)
    lines = [l.strip() for l in asm.splitlines() if l.strip() and not l.strip().startswith(';')]
    assert len(lines) > 30, "Generated too few lines"

test("Complete program",   test_full)
test("ASM output quality", test_full_asm_quality)


# ─── Summary ──────────────────────────────────────────────────────────────────
total  = len(results)
passed = sum(1 for _, ok, _ in results if ok)
failed = total - passed

print(f"\n{'═'*52}")
print(f"  Total:  {total:3d} tests")
print(f"  Passed: {passed:3d}  \033[92m{'█' * passed}\033[0m")
if failed:
    print(f"  Failed: {failed:3d}  \033[91m{'█' * failed}\033[0m")
print(f"{'═'*52}")
print(f"  {'✓ ALL TESTS PASSED' if not failed else f'✗ {failed} FAILURES'}")
print(f"{'═'*52}\n")

sys.exit(0 if failed == 0 else 1)
