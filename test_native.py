"""
Neon K-0 — Native Backend End-to-End Test
Tests: x86_encoder + elf64 builder + native_codegen
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from asm.x86_encoder    import Encoder
from asm.elf64          import ELF64Builder
from asm.native_codegen import NativeCodeGen
from lexer              import Lexer
from parser             import Parser
from macro_expander     import MacroExpander
from typechecker        import TypeChecker

PASS = "\033[92m✓\033[0m"
FAIL = "\033[91m✗\033[0m"
results = []

def test(name, fn):
    try:
        fn()
        print(f"  {PASS}  {name}")
        results.append((name, True))
    except Exception as e:
        print(f"  {FAIL}  {name}: {e}")
        results.append((name, False))


# ─── Encoder unit tests ───────────────────────────────────────────────────────
print("\n\033[1m[ x86_64 Encoder ]\033[0m")

def test_mov_imm():
    e = Encoder()
    e.mov_reg_imm64('rax', 60)
    b = bytes(e.buf)
    # MOV eax, 60 = B8 3C 00 00 00 (zero-extended, no REX needed)
    assert b == bytes([0xB8, 60, 0, 0, 0]), f"got {b.hex()}"

def test_mov_reg_reg():
    e = Encoder()
    e.mov_reg_reg('rbx', 'rax')
    b = bytes(e.buf)
    # 48 89 C3
    assert b[0] == 0x48, f"missing REX: {b.hex()}"
    assert b[1] == 0x89, f"wrong opcode: {b.hex()}"

def test_xor_rr():
    e = Encoder()
    e.xor_rr('rdi', 'rdi')
    b = bytes(e.buf)
    assert 0x31 in b or 0x33 in b, f"no XOR opcode: {b.hex()}"

def test_syscall():
    e = Encoder()
    e.syscall()
    assert bytes(e.buf) == bytes([0x0F, 0x05])

def test_ret():
    e = Encoder()
    e.ret()
    assert bytes(e.buf) == bytes([0xC3])

def test_push_pop():
    e = Encoder()
    e.push_reg('rbp')
    e.pop_reg('rbp')
    b = bytes(e.buf)
    assert b[0] == 0x55, f"PUSH RBP: {b.hex()}"
    assert b[1] == 0x5D, f"POP RBP: {b.hex()}"

def test_add_rr():
    e = Encoder()
    e.add_rr('rax', 'rbx')
    b = bytes(e.buf)
    assert len(b) == 3, f"wrong length {len(b)}: {b.hex()}"

def test_imul_rr():
    e = Encoder()
    e.imul_rr('rax', 'rbx')
    b = bytes(e.buf)
    assert b[1] == 0x0F and b[2] == 0xAF, f"IMUL: {b.hex()}"

def test_jmp_forward():
    e = Encoder()
    e.jmp('end')
    e.nop()
    e.define_label('end')
    e.resolve_fixups()
    b = bytes(e.buf)
    assert b[0] == 0xE9, f"JMP opcode: {b.hex()}"
    # displacement should be 1 (skip the NOP)
    import struct
    disp = struct.unpack_from('<i', b, 1)[0]
    assert disp == 1, f"JMP disp: {disp}"

def test_jmp_backward():
    e = Encoder()
    e.define_label('top')
    e.nop()
    e.jmp('top')
    e.resolve_fixups()
    b = bytes(e.buf)
    import struct
    disp = struct.unpack_from('<i', b, 2)[0]
    assert disp == -6, f"backward JMP disp: {disp}"

def test_call():
    e = Encoder()
    e.call('fn1')
    e.define_label('fn1')
    e.ret()
    e.resolve_fixups()
    b = bytes(e.buf)
    assert b[0] == 0xE8, f"CALL opcode: {b.hex()}"

def test_cmp_setcc():
    e = Encoder()
    e.cmp_rr('rax', 'rbx')
    e.sete('al')
    e.movzx_r64_r8('rax', 'al')
    b = bytes(e.buf)
    assert 0x0F in b, f"no 0x0F in: {b.hex()}"

def test_mov_mem():
    e = Encoder()
    e.mov_mem_reg('rbp', -8, 'rax')
    b = bytes(e.buf)
    assert len(b) > 2, f"too short: {b.hex()}"

def test_r8_to_r15():
    e = Encoder()
    e.mov_reg_imm64('r8', 42)
    b = bytes(e.buf)
    assert b[0] == 0x49, f"REX.W+REX.B for r8: {b.hex()}"  # 0x49 = REX.W|REX.B

test("MOV rax, imm64",      test_mov_imm)
test("MOV rbx, rax",        test_mov_reg_reg)
test("XOR rdi, rdi",        test_xor_rr)
test("SYSCALL bytes",       test_syscall)
test("RET byte",            test_ret)
test("PUSH/POP rbp",        test_push_pop)
test("ADD rax, rbx",        test_add_rr)
test("IMUL rax, rbx",       test_imul_rr)
test("JMP forward",         test_jmp_forward)
test("JMP backward",        test_jmp_backward)
test("CALL label",          test_call)
test("CMP + SETE + MOVZX",  test_cmp_setcc)
test("MOV [rbp-8], rax",    test_mov_mem)
test("Extended regs r8-r15",test_r8_to_r15)


# ─── ELF64 builder tests ──────────────────────────────────────────────────────
print("\n\033[1m[ ELF64 Builder ]\033[0m")

def test_elf_magic():
    elf = ELF64Builder()
    e = Encoder()
    e.mov_reg_imm64('rax', 60)
    e.xor_rr('rdi', 'rdi')
    e.syscall()
    elf.set_text(e.finalize())
    data = elf.build()
    assert data[:4] == b'\x7fELF', f"bad magic: {data[:4]}"

def test_elf_class():
    elf = ELF64Builder()
    e = Encoder()
    e.ret()
    elf.set_text(e.finalize())
    data = elf.build()
    assert data[4] == 2, "ELF class should be 64-bit (2)"

def test_elf_machine():
    elf = ELF64Builder()
    e = Encoder()
    e.ret()
    elf.set_text(e.finalize())
    data = elf.build()
    import struct
    machine = struct.unpack_from('<H', data, 18)[0]
    assert machine == 62, f"Expected EM_X86_64=62, got {machine}"

def test_elf_entry():
    elf = ELF64Builder()
    e = Encoder()
    e.ret()
    elf.set_text(e.finalize(), entry_offset=0)
    data = elf.build()
    import struct
    entry = struct.unpack_from('<Q', data, 24)[0]
    assert entry >= 0x400000, f"Entry too low: {hex(entry)}"

def test_elf_size():
    elf = ELF64Builder()
    e = Encoder()
    e.mov_reg_imm64('rax', 60)
    e.xor_rr('rdi', 'rdi')
    e.syscall()
    elf.set_text(e.finalize())
    data = elf.build()
    assert len(data) > 120, f"ELF too small: {len(data)}"

def test_elf_with_data():
    elf = ELF64Builder()
    e = Encoder()
    e.ret()
    elf.set_text(e.finalize())
    elf.add_data(b'Hello\x00', 'msg')
    data = elf.build()
    assert b'Hello' in data, "String not in binary"

test("ELF magic bytes",   test_elf_magic)
test("ELF class 64-bit",  test_elf_class)
test("ELF machine x86_64",test_elf_machine)
test("ELF entry address", test_elf_entry)
test("ELF minimum size",  test_elf_size)
test("ELF with .data",    test_elf_with_data)


# ─── Native code generator tests ─────────────────────────────────────────────
print("\n\033[1m[ Native Code Generator ]\033[0m")

def compile_native(src):
    prog = Parser(Lexer(src).tokenize()).parse_program()
    MacroExpander(prog).expand()
    gen = NativeCodeGen(prog)
    return gen.generate()  # returns raw bytes

def test_native_exit():
    src = """
    macro exit(code) { rax = 60  rdi = code  syscall }
    fn _start() { exit(0) }
    """
    data = compile_native(src)
    assert data[:4] == b'\x7fELF'
    assert b'\x0f\x05' in data  # syscall bytes

def test_native_arithmetic():
    src = """
    fn add(a: i64, b: i64) -> i64 { return a + b }
    fn _start() { x: i64 = add(3, 4)  rax = 60  rdi = 0  syscall }
    """
    data = compile_native(src)
    assert data[:4] == b'\x7fELF'

def test_native_loop():
    src = """
    fn _start() {
        i: i64 = 0
        while i < 5 { i = i + 1 }
        rax = 60  rdi = 0  syscall
    }
    """
    data = compile_native(src)
    assert data[:4] == b'\x7fELF'
    # Should contain conditional jump bytes
    assert b'\x0f\x84' in data or b'\x0f\x85' in data

def test_native_if():
    src = """
    fn max(a: i64, b: i64) -> i64 {
        if a > b { return a }
        return b
    }
    fn _start() { x: i64 = max(10, 20)  rax = 60  rdi = 0  syscall }
    """
    data = compile_native(src)
    assert data[:4] == b'\x7fELF'

def test_native_string():
    src = """
    fn _start() {
        msg: ptr = "Hello"
        rax = 1   rdi = 1   rsi = msg   rdx = 5
        syscall
        rax = 60  rdi = 0
        syscall
    }
    """
    data = compile_native(src)
    assert data[:4] == b'\x7fELF'
    assert b'Hello' in data

def test_native_lowlevel():
    src = """
    fn fast_add {
        rax = rdi + rsi
        ret
    }
    fn _start() { rax = 60  rdi = 0  syscall }
    """
    data = compile_native(src)
    assert data[:4] == b'\x7fELF'

def test_native_macro():
    src = """
    macro inc(x) { x = x + 1 }
    fn _start() {
        n: i64 = 0
        inc(n)
        inc(n)
        rax = 60  rdi = 0  syscall
    }
    """
    data = compile_native(src)
    assert data[:4] == b'\x7fELF'

def test_native_factorial():
    src = """
    fn factorial(n: i64) -> i64 {
        result: i64 = 1
        i: i64 = 2
        while i <= n {
            result = result * i
            i = i + 1
        }
        return result
    }
    fn _start() {
        x: i64 = factorial(5)
        rax = 60  rdi = 0  syscall
    }
    """
    data = compile_native(src)
    assert data[:4] == b'\x7fELF'
    assert b'\x0f\xaf' in data   # IMUL opcode

def test_native_executable_size():
    src = """
    fn _start() { rax = 60  rdi = 0  syscall }
    """
    data = compile_native(src)
    # Should be under 10KB for minimal program
    assert len(data) < 10240, f"Too large: {len(data)}"
    # Should be at least 4KB (page-aligned)
    assert len(data) >= 4096, f"Too small: {len(data)}"

def test_native_write():
    src = """
    fn _start() {
        msg: ptr = "Neon K-0"
        rax = 1
        rdi = 1
        rsi = msg
        rdx = 8
        syscall
        rax = 60
        rdi = 0
        syscall
    }
    """
    data = compile_native(src)
    assert b'Neon K-0' in data
    assert b'\x0f\x05' in data  # syscall

test("exit(0) via macro",     test_native_exit)
test("Arithmetic + call",     test_native_arithmetic)
test("While loop",            test_native_loop)
test("If/else branch",        test_native_if)
test("String in binary",      test_native_string)
test("Low-level function",    test_native_lowlevel)
test("Macro expansion",       test_native_macro)
test("Factorial with IMUL",   test_native_factorial)
test("Executable size check", test_native_executable_size)
test("Write syscall",         test_native_write)


# ─── Summary ──────────────────────────────────────────────────────────────────
total  = len(results)
passed = sum(1 for _, ok in results if ok)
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
