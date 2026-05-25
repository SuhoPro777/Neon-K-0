"""
Neon K-0 (Kernel Zero) — Compiler Driver
Usage:
    python compiler.py <source.nk0> [options]

Options:
    -o <output>     Output binary name (default: out)
    --emit-asm      Emit assembly only (.asm file)
    --no-link       Compile to object only (.o file)
    --no-typecheck  Skip type checking
    --dump-ast      Print AST to stdout
    --dump-tokens   Print token stream to stdout
    -v              Verbose output
"""

import sys
import os
import subprocess
import argparse
import textwrap
from pathlib import Path

from lexer              import Lexer
from parser             import Parser
from macro_expander     import MacroExpander
from typechecker        import TypeChecker
from codegen            import CodeGen
from asm.native_codegen import NativeCodeGen


BANNER = r"""
  ███╗   ██╗███████╗ ██████╗ ███╗   ██╗    ██╗  ██╗      ██████╗
  ████╗  ██║██╔════╝██╔═══██╗████╗  ██║    ██║ ██╔╝     ██╔═████╗
  ██╔██╗ ██║█████╗  ██║   ██║██╔██╗ ██║    █████╔╝      ██║██╔██║
  ██║╚██╗██║██╔══╝  ██║   ██║██║╚██╗██║    ██╔═██╗      ████╔╝██║
  ██║ ╚████║███████╗╚██████╔╝██║ ╚████║    ██║  ██╗     ╚██████╔╝
  ╚═╝  ╚═══╝╚══════╝ ╚═════╝ ╚═╝  ╚═══╝   ╚═╝  ╚═╝      ╚═════╝
  Kernel Zero — System Programming Language  v0.1.0
"""


def compile_source(source: str, args) -> str:
    """Run the full compilation pipeline, return NASM assembly."""

    if args.verbose:
        print("[1/5] Lexing...")
    lexer  = Lexer(source)
    tokens = lexer.tokenize()

    if args.dump_tokens:
        for t in tokens:
            print(t)
        sys.exit(0)

    if args.verbose:
        print(f"      {len(tokens)} tokens")
        print("[2/5] Parsing...")
    parser  = Parser(tokens)
    program = parser.parse_program()

    if args.dump_ast:
        import pprint
        pprint.pprint(program)
        sys.exit(0)

    if args.verbose:
        print(f"      {len(program.fns)} functions, "
              f"{len(program.structs)} structs, "
              f"{len(program.macros)} macros")
        print("[3/5] Expanding macros...")
    expander = MacroExpander(program)
    program  = expander.expand()

    if not args.no_typecheck:
        if args.verbose:
            print("[4/5] Type checking...")
        checker = TypeChecker(program)
        checker.check()
        if args.verbose:
            print("      OK")
    else:
        if args.verbose:
            print("[4/5] Type checking... SKIPPED")

    if args.verbose:
        print("[5/5] Generating x86_64 assembly...")
    gen = CodeGen(program)
    asm = gen.generate()
    return asm


def assemble(asm_path: str, obj_path: str, verbose: bool):
    cmd = ['nasm', '-f', 'elf64', '-o', obj_path, asm_path]
    if verbose:
        print(f"  $ {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("[NASM Error]")
        print(result.stderr)
        sys.exit(result.returncode)


def link(obj_path: str, out_path: str, verbose: bool):
    cmd = ['ld', '-o', out_path, obj_path]
    if verbose:
        print(f"  $ {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("[Linker Error]")
        print(result.stderr)
        sys.exit(result.returncode)


def main():
    p = argparse.ArgumentParser(
        prog='neon',
        description='Neon K-0 (Kernel Zero) Compiler',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              neon hello.nk0 -o hello
              neon kernel.nk0 --emit-asm
              neon test.nk0 --dump-ast --no-typecheck
        """)
    )
    p.add_argument('source',           help='Source file (.nk0)')
    p.add_argument('-o',               default='out',        help='Output file')
    p.add_argument('--emit-asm',       action='store_true',  help='Emit assembly only')
    p.add_argument('--no-link',        action='store_true',  help='Stop after object file')
    p.add_argument('--no-typecheck',   action='store_true',  help='Skip type checking')
    p.add_argument('--dump-ast',       action='store_true',  help='Print AST')
    p.add_argument('--dump-tokens',    action='store_true',  help='Print tokens')
    p.add_argument('-v', '--verbose',  action='store_true',  help='Verbose output')
    p.add_argument('--no-banner',      action='store_true',  help='Suppress banner')
    p.add_argument('--native',         action='store_true',  help='Emit ELF binary directly (no NASM needed)')

    args = p.parse_args()

    if not args.no_banner and not args.dump_tokens and not args.dump_ast:
        print(BANNER)

    src_path = Path(args.source)
    if not src_path.exists():
        print(f"[Error] File not found: {args.source}")
        sys.exit(1)

    if src_path.suffix != '.nk0':
        print(f"  [Warning] Neon K-0 fayllari '.nk0' kengaytmasida bo'lishi kerak")
        print(f"            ('{src_path.suffix}' topildi — davom etilmoqda...)\n")

    source = src_path.read_text()

    # ── Native backend (ELF64 directly) ──────────────────────────────────────
    if getattr(args, 'native', False):
        try:
            program = _compile_to_ast(source, args)
        except Exception as e:
            print(f"\n{e}")
            sys.exit(1)
        gen = NativeCodeGen(program)
        bin_file = args.o
        size = gen.write(bin_file)
        if args.verbose:
            print(f"\n  [NATIVE] ELF64 → {bin_file}  ({size} bytes, no NASM needed)")
        else:
            print(f"\n  ✓  Binary: {bin_file}  ({size} bytes)")
        sys.exit(0)

    # ── NASM backend ──────────────────────────────────────────────────────────
    try:
        asm = compile_source(source, args)
    except Exception as e:
        print(f"\n{e}")
        sys.exit(1)

    stem     = Path(args.o).stem
    out_dir  = Path(args.o).parent
    asm_file = str(out_dir / f"{stem}.asm")
    obj_file = str(out_dir / f"{stem}.o")
    bin_file = args.o

    # Write assembly
    with open(asm_file, 'w') as f:
        f.write(asm)
    if args.verbose or args.emit_asm:
        print(f"\n  [ASM] → {asm_file}")

    if args.emit_asm:
        print("\n  Done.")
        sys.exit(0)

    # Assemble
    assemble(asm_file, obj_file, args.verbose)
    if args.verbose:
        print(f"  [OBJ] → {obj_file}")

    if args.no_link:
        print("\n  Done.")
        sys.exit(0)

    # Link
    link(obj_file, bin_file, args.verbose)

    size = os.path.getsize(bin_file)
    print(f"\n  ✓  Binary: {bin_file}  ({size} bytes)")


# ─── Programmatic API ──────────────────────────────────────────────────────────

def compile_to_asm(source: str,
                   no_typecheck: bool = False,
                   verbose: bool = False) -> str:
    """Compile Neon K-0 source → NASM assembly string."""
    import types
    args = types.SimpleNamespace(
        verbose      = verbose,
        dump_tokens  = False,
        dump_ast     = False,
        no_typecheck = no_typecheck,
    )
    return compile_source(source, args)


def compile_and_run(source_path: str,
                    output: str = '/tmp/neon_out',
                    verbose: bool = False) -> int:
    """Compile + assemble + link + run. Returns process exit code."""
    import types
    args = types.SimpleNamespace(
        source       = source_path,
        o            = output,
        emit_asm     = False,
        no_link      = False,
        no_typecheck = False,
        dump_ast     = False,
        dump_tokens  = False,
        verbose      = verbose,
        no_banner    = True,
    )
    src = Path(source_path).read_text()
    try:
        asm = compile_source(src, args)
    except Exception as e:
        print(e)
        return 1

    stem     = Path(output).stem
    out_dir  = Path(output).parent
    asm_file = str(out_dir / f"{stem}.asm")
    obj_file = str(out_dir / f"{stem}.o")

    with open(asm_file, 'w') as f:
        f.write(asm)

    assemble(asm_file, obj_file, verbose)
    link(obj_file, output, verbose)

    result = subprocess.run([output])
    return result.returncode


if __name__ == '__main__':
    main()


def _compile_to_ast(source: str, args):
    """Run frontend pipeline: source → expanded+typechecked Program."""
    import types as _types
    a = _types.SimpleNamespace(
        verbose=getattr(args,'verbose',False),
        dump_tokens=False, dump_ast=False,
        no_typecheck=getattr(args,'no_typecheck',False)
    )
    lexer   = Lexer(source)
    tokens  = lexer.tokenize()
    parser  = Parser(tokens)
    program = parser.parse_program()
    expander = MacroExpander(program)
    program  = expander.expand()
    if not a.no_typecheck:
        TypeChecker(program).check()
    return program
