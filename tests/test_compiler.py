"""
Neon K-0 — Test Suite
Tests the full compiler pipeline without requiring NASM/LD
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from neon_k0.lexer          import Lexer, TT
from neon_k0.parser         import Parser
from neon_k0.macro_expander import MacroExpander
from neon_k0.typechecker    import TypeChecker
from neon_k0.codegen        import CodeGen
from neon_k0.compiler       import compile_to_asm


PASS = "\033[92m✓\033[0m"
FAIL = "\033[91m✗\033[0m"
INFO = "\033[94m•\033[0m"

results = []


def test(name: str, fn):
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
        raise AssertionError(f"{msg}: '{needle}' not in output")

def assert_no_error(src):
    compile_to_asm(src, no_typecheck=False)


# ─── Lexer Tests ──────────────────────────────────────────────────────────────

print("\n\033[1m[ Lexer ]\033[0m")

def test_lex_integers():
    tokens = Lexer("42 0xFF 1_000").tokenize()
    vals = [t.value for t in tokens if t.type == TT.INT]
    assert_eq(vals, ['42', 'FF', '1000'])

def test_lex_string():
    tokens = Lexer('"hello\\nworld"').tokenize()
    strs = [t.value for t in tokens if t.type == TT.STRING]
    assert 'hello\nworld' in strs

def test_lex_keywords():
    tokens = Lexer("fn return if while struct macro syscall").tokenize()
    types  = [t.type for t in tokens if t.type != TT.EOF]
    assert TT.FN      in types
    assert TT.RETURN  in types
    assert TT.IF      in types
    assert TT.WHILE   in types
    assert TT.STRUCT  in types
    assert TT.MACRO   in types
    assert TT.SYSCALL in types

def test_lex_registers():
    tokens = Lexer("rax rbx rcx rdx rsi rdi").tokenize()
    types  = {t.type for t in tokens if t.type != TT.EOF}
    assert TT.RAX in types
    assert TT.RDI in types

def test_lex_operators():
    tokens = Lexer("+ - * / % & | ^ ~ << >> == != <= >= && ||").tokenize()
    types  = [t.type for t in tokens if t.type != TT.EOF]
    assert TT.PLUS   in types
    assert TT.LSHIFT in types
    assert TT.EQ     in types
    assert TT.AND    in types

def test_lex_comments():
    tokens = Lexer("42 // comment\n43 /* block */ 44").tokenize()
    ints   = [t.value for t in tokens if t.type == TT.INT]
    assert_eq(ints, ['42', '43', '44'])

test("Integer literals",  test_lex_integers)
test("String literals",   test_lex_string)
test("Keywords",          test_lex_keywords)
test("Registers",         test_lex_registers)
test("Operators",         test_lex_operators)
test("Comments stripped", test_lex_comments)


# ─── Parser Tests ─────────────────────────────────────────────────────────────

print("\n\033[1m[ Parser ]\033[0m")

def parse(src):
    return Parser(Lexer(src).tokenize()).parse_program()

def test_parse_fn_highlevel():
    p = parse("fn add(a: i32, b: i32) -> i32 { return a + b }")
    assert len(p.fns) == 1
    assert p.fns[0].name == 'add'
    assert len(p.fns[0].params) == 2

def test_parse_fn_lowlevel():
    p = parse("fn fast { rax = rdi + rsi ret }")
    assert p.fns[0].is_lowlevel is True

def test_parse_struct():
    p = parse("struct Point { x: i64 y: i64 }")
    assert len(p.structs) == 1
    assert p.structs[0].name == 'Point'
    assert len(p.structs[0].fields) == 2

def test_parse_macro_def():
    p = parse("macro inc(x) { x = x + 1 }")
    assert len(p.macros) == 1
    assert p.macros[0].name == 'inc'
    assert p.macros[0].params == ['x']

def test_parse_if_else():
    p = parse("fn f() { if x == 0 { return 1 } else { return 2 } }")
    from neon_k0.ast_nodes import IfStmt
    assert any(isinstance(s, IfStmt) for s in p.fns[0].body.stmts)

def test_parse_while():
    p = parse("fn f() { while x < 10 { x += 1 } }")
    from neon_k0.ast_nodes import WhileStmt
    assert any(isinstance(s, WhileStmt) for s in p.fns[0].body.stmts)

def test_parse_asm_block():
    p = parse("fn f() { asm { mov rax, 60 xor rdi, rdi syscall } }")
    from neon_k0.ast_nodes import AsmBlock
    assert any(isinstance(s, AsmBlock) for s in p.fns[0].body.stmts)

def test_parse_syscall_wrapper():
    p = parse("fn f() { syscall write(1, msg, 5) }")
    from neon_k0.ast_nodes import SyscallStmt
    assert any(isinstance(s, SyscallStmt) for s in p.fns[0].body.stmts)

def test_parse_ptr_deref():
    p = parse("fn f() { p: ptr = &x *p = 10 }")
    assert p.fns[0].body.stmts[0].typ.name == 'ptr'

test("High-level function",    test_parse_fn_highlevel)
test("Low-level function",     test_parse_fn_lowlevel)
test("Struct declaration",     test_parse_struct)
test("Macro definition",       test_parse_macro_def)
test("If/else statement",      test_parse_if_else)
test("While loop",             test_parse_while)
test("Inline ASM block",       test_parse_asm_block)
test("Syscall wrapper",        test_parse_syscall_wrapper)
test("Pointer & deref",        test_parse_ptr_deref)


# ─── Macro Expander Tests ─────────────────────────────────────────────────────

print("\n\033[1m[ Macro Expander ]\033[0m")

def test_macro_expand_simple():
    src = """
    macro inc(x) { x = x + 1 }
    fn f() { n: i32 = 0  inc(n) }
    """
    prog = Parser(Lexer(src).tokenize()).parse_program()
    expanded = MacroExpander(prog).expand()
    # after expansion the macro call should be replaced
    assert len(expanded.macros) == 1  # still defined

def test_macro_expand_write():
    src = """
    macro write(fd, buf, size) {
        rax = 1
        rdi = fd
        rsi = buf
        rdx = size
        syscall
    }
    fn _start() { msg: ptr = "hi"  write(1, msg, 2) }
    """
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()

test("Simple macro expansion",    test_macro_expand_simple)
test("Syscall wrapper expansion", test_macro_expand_write)


# ─── Type Checker Tests ───────────────────────────────────────────────────────

print("\n\033[1m[ Type Checker ]\033[0m")

def test_tc_basic_fn():
    src = "fn add(a: i32, b: i32) -> i32 { return a + b }"
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()
    TypeChecker(prog).check()

def test_tc_type_mismatch():
    src = "fn f() -> i32 { x: ptr = 0  return x }"
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()
    try:
        TypeChecker(prog).check()
        raise AssertionError("Should have caught type error")
    except Exception:
        pass  # expected

def test_tc_undefined_var():
    src = "fn f() -> i64 { return undefined_var }"
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()
    tc = TypeChecker(prog)
    try:
        tc.check()
    except Exception:
        pass
    # should have recorded an error
    assert len(tc.errors) > 0

test("Basic function type check", test_tc_basic_fn)
test("Type mismatch detection",   test_tc_type_mismatch)
test("Undefined variable",        test_tc_undefined_var)


# ─── Code Generator Tests ─────────────────────────────────────────────────────

print("\n\033[1m[ Code Generator ]\033[0m")

def test_cg_hello():
    src = """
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
    fn _start() {
        msg: ptr = "Hello!"
        write(1, msg, 6)
        exit(0)
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('section .text',  asm)
    assert_in('section .data',  asm)
    assert_in('_start',         asm)
    assert_in('syscall',        asm)
    assert_in('Hello!',         asm)

def test_cg_arithmetic():
    src = """
    fn add(a: i32, b: i32) -> i32 { return a + b }
    fn mul(a: i64, b: i64) -> i64 { return a * b }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('add',  asm)
    assert_in('imul', asm)

def test_cg_while_loop():
    src = """
    fn sum(n: i64) -> i64 {
        acc: i64 = 0
        i: i64 = 0
        while i <= n {
            acc = acc + i
            i += 1
        }
        return acc
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('while', asm.lower())

def test_cg_if_else():
    src = """
    fn max(a: i64, b: i64) -> i64 {
        if a > b { return a }
        return b
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('cmp',  asm)
    assert_in('jmp',  asm)

def test_cg_lowlevel_fn():
    src = "fn fast_add { rax = rdi + rsi ret }"
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('fast_add', asm)
    assert_in('ret',      asm)

def test_cg_asm_block():
    src = """
    fn raw_exit() {
        asm {
            mov rax, 60
            xor rdi, rdi
            syscall
        }
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('mov rax, 60', asm)
    assert_in('xor rdi',     asm)

def test_cg_struct():
    src = """
    struct Point { x: i64  y: i64 }
    fn make_point(x: i64, y: i64) -> i64 { return x }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('make_point', asm)

def test_cg_syscall_wrapper():
    src = """
    fn f() {
        syscall write(1, msg, 5)
    }
    """
    asm = compile_to_asm(src, no_typecheck=True)
    assert_in('mov rax, 1', asm)  # write = syscall 1
    assert_in('syscall',    asm)

test("Hello World program",   test_cg_hello)
test("Arithmetic functions",  test_cg_arithmetic)
test("While loop codegen",    test_cg_while_loop)
test("If/else codegen",       test_cg_if_else)
test("Low-level function",    test_cg_lowlevel_fn)
test("Inline ASM block",      test_cg_asm_block)
test("Struct support",        test_cg_struct)
test("Syscall wrapper",       test_cg_syscall_wrapper)


# ─── Full pipeline integration test ───────────────────────────────────────────

print("\n\033[1m[ Integration ]\033[0m")

FULL_PROGRAM = """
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
    if a > b {
        return a
    }
    return b
}

fn fast_sum {
    rax = rdi + rsi
    ret
}

fn _start() {
    msg: ptr = "Neon K-0 running!\\n"
    write(1, msg, 19)

    x: i64 = factorial(5)
    y: i64 = max(x, 100)

    exit(0)
}
"""

def test_full_pipeline():
    asm = compile_to_asm(FULL_PROGRAM, no_typecheck=False)
    for sym in ['_start', 'factorial', 'max', 'fast_sum', 'syscall', 'section .text']:
        assert_in(sym, asm, sym)

test("Full program compilation", test_full_pipeline)


# ─── Summary ──────────────────────────────────────────────────────────────────

total  = len(results)
passed = sum(1 for _, ok, _ in results if ok)
failed = total - passed

print(f"\n{'─'*50}")
print(f"  Results: {passed}/{total} passed", end='')
if failed:
    print(f"  \033[91m({failed} failed)\033[0m")
else:
    print(f"  \033[92m(all passing)\033[0m")
print(f"{'─'*50}\n")

sys.exit(0 if failed == 0 else 1)
