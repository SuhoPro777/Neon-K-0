# Neon K-0 (Kernel Zero)
> System Programming Language — Python'da yozilgan to'liq kompilyator

```
  ███╗   ██╗███████╗ ██████╗ ███╗   ██╗    ██╗  ██╗      ██████╗
  ████╗  ██║██╔════╝██╔═══██╗████╗  ██║    ██║ ██╔╝     ██╔═████╗
  ██╔██╗ ██║█████╗  ██║   ██║██╔██╗ ██║    █████╔╝      ██║██╔██║
  ██║╚██╗██║██╔══╝  ██║   ██║██║╚██╗██║    ██╔═██╗      ████╔╝██║
  ██║ ╚████║███████╗╚██████╔╝██║ ╚████║    ██║  ██╗     ╚██████╔╝
  ╚═╝  ╚═══╝╚══════╝ ╚═════╝ ╚═╝  ╚═══╝   ╚═╝  ╚═╝      ╚═════╝
```

---

## ⚡ Tezkor ishga tushirish

```bash
# 1. Testlar
python run_tests.py

# 2. Demo dasturni kompilyatsiya qilish
python compiler.py examples/demo.nk0 --emit-asm -v

# 3. To'liq binary (NASM + LD kerak)
python compiler.py examples/demo.nk0 -o demo -v
./demo

# 4. Yoki to'liq avtomatik
chmod +x run.sh
./run.sh
```

---

## 📦 Tuzilma

```
neon_k0/
├── lexer.py          — Tokenizer (60+ token turi)
├── ast_nodes.py      — 40+ AST node ta'riflari
├── parser.py         — Recursive descent parser
├── macro_expander.py — Compile-time AST transformatsiyasi
├── typechecker.py    — Statik tip tekshiruvi
├── codegen.py        — x86_64 NASM kod generatori
├── compiler.py       — Kompilyator driveri + CLI
├── run_tests.py      — 37 ta test
├── run.sh            — Ishga tushirish skripti
└── examples/
    ├── demo.nk0      — To'liq namuna dastur
    ├── demo.asm      — Yaratilgan assembly
    └── examples.nk0  — Barcha sintaksis namunalari
```

---

## 🔤 Sintaksis

### Entry point
```
fn _start() {
    // kod
}
```

### O'zgaruvchilar
```
x: i32 = 10
msg: ptr = "Hello"
p: ptr = &x
```

### Turlar
```
i8  i16  i32  i64
u8  u16  u32  u64
ptr  bool  void
```

### Funksiyalar
```
// High-level
fn add(a: i32, b: i32) -> i32 {
    return a + b
}

// Low-level (registrlar bilan)
fn fast_add {
    rax = rdi + rsi
    ret
}
```

### Control flow
```
if x == 0 { }
if x > 0 { } else { }
while x < 10 { }
loop { }
```

### Macro'lar (compile-time)
```
macro write(fd, buf, size) {
    rax = 1
    rdi = fd
    rsi = buf
    rdx = size
    syscall
}

macro inc(x) {
    x = x + 1
}
```

### Syscall'lar
```
// To'g'ridan
syscall write(1, msg, 5)
syscall exit(0)

// Raw
syscall

// Macro orqali
write(1, msg, 5)
```

### Inline Assembly
```
asm {
    mov rax, 60
    xor rdi, rdi
    syscall
}
```

### Struct
```
struct Process {
    pid:   i32
    state: i32
}
```

---

## 🔧 Kompilyator pipeline

```
Source (.nk0)
    ↓ Lexer         — token stream
    ↓ Parser         — AST
    ↓ MacroExpander  — AST transform (compile-time)
    ↓ TypeChecker    — statik analiz
    ↓ CodeGen        — x86_64 NASM assembly
    ↓ NASM           — object file (.o)
    ↓ LD             — ELF binary
```

---

## 💡 CLI

```bash
# Assembly chiqarish
python compiler.py hello.nk0 --emit-asm

# Binary yaratish
python compiler.py hello.nk0 -o hello

# Verbose
python compiler.py hello.nk0 -o hello -v

# Tip tekshiruvini o'tkazib yuborish
python compiler.py hello.nk0 --no-typecheck --emit-asm

# AST ko'rish
python compiler.py hello.nk0 --dump-ast

# Token stream ko'rish
python compiler.py hello.nk0 --dump-tokens
```

---

## 🧪 Test natijasi

```
[ Lexer ]        7/7  ✓
[ Parser ]      11/11  ✓
[ Macro ]        3/3  ✓
[ TypeChecker ]  4/4  ✓
[ CodeGen ]     10/10  ✓
[ Integration ]  2/2  ✓
─────────────────────
Total: 37/37 ✓ ALL PASSED
```

---

## 🧬 Falsafa

| ❌ Yo'q         | ✅ Bor              |
|----------------|---------------------|
| OOP            | Explicit hammasi    |
| GC             | Manual memory       |
| Runtime        | Zero runtime        |
| Hidden behavior| Compiler hamma biladi|
| let/var        | Static typing       |

---

## ⚙️ Talab

- Python 3.8+
- NASM 2.14+ (binary uchun)
- GNU ld (binary uchun)
- Linux x86_64

```bash
# Ubuntu/Debian
sudo apt install nasm binutils

# Arch
sudo pacman -S nasm binutils
```
