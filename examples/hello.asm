section .data
  __str_1: db "================================", 10, 0
  __str_2: db "  Salom, Neon K-0 Dunyosi!", 10, 0
  __str_3: db 10, 0
  __str_4: db "  [1] write() macro ", 8212, " fd=1 (stdout)", 10, 0
  __str_5: db "  [2] print() funksiya orqali", 10, 0
  __str_6: db "  [3] eprint() ", 8212, " fd=2 (stderr)", 10, 0
  __str_7: db "  Neon  ", 0
  __str_8: db "K-0  ", 0
  __str_9: db "system  ", 0
  __str_10: db "language", 10, 0
  __str_11: db "  [4] Inline ASM syscall:", 10, 0
  __str_12: db "  exit(0) ", 8212, " Dastur yakunlandi.", 10, 0

section .bss

section .text
global print
global eprint
global raw_hello
global _start
  ; ─── fn print ───
print:
  push rbp
  mov rbp, rsp
  mov qword [rbp-8], rdi
  mov qword [rbp-16], rsi
  sub rsp, 512
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-8]
  mov rsi, rax
  mov rax, qword [rbp-16]
  mov rdx, rax
  syscall
.print_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn eprint ───
eprint:
  push rbp
  mov rbp, rsp
  mov qword [rbp-8], rdi
  mov qword [rbp-16], rsi
  sub rsp, 512
  mov rax, 1
  mov rax, 2
  mov rdi, rax
  mov rax, qword [rbp-8]
  mov rsi, rax
  mov rax, qword [rbp-16]
  mov rdx, rax
  syscall
.eprint_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn raw_hello ───
raw_hello:
  push rbp
  mov rbp, rsp
  sub rsp, 512
  ; inline asm
  mov rax, 1
  mov rdi, 1
  lea rsi, [ rel __str_asm ]
  mov rdx, 22
  syscall
.raw_hello_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn _start ───
_start:
  push rbp
  mov rbp, rsp
  sub rsp, 512
  lea rax, [__str_1]
  mov qword [rbp-8], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-8]
  mov rsi, rax
  mov rax, 33
  mov rdx, rax
  syscall
  lea rax, [__str_2]
  mov qword [rbp-16], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-16]
  mov rsi, rax
  mov rax, 28
  mov rdx, rax
  syscall
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-8]
  mov rsi, rax
  mov rax, 33
  mov rdx, rax
  syscall
  lea rax, [__str_3]
  mov qword [rbp-24], rax
  mov rax, 1
  push rax
  mov rax, qword [rbp-24]
  push rax
  mov rax, 1
  push rax
  pop rdx
  pop rsi
  pop rdi
  call write
  lea rax, [__str_4]
  mov qword [rbp-32], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-32]
  mov rsi, rax
  mov rax, 37
  mov rdx, rax
  syscall
  lea rax, [__str_5]
  mov qword [rbp-40], rax
  mov rax, qword [rbp-40]
  push rax
  mov rax, 31
  push rax
  pop rsi
  pop rdi
  call print
  lea rax, [__str_6]
  mov qword [rbp-48], rax
  mov rax, qword [rbp-48]
  push rax
  mov rax, 32
  push rax
  pop rsi
  pop rdi
  call eprint
  lea rax, [__str_3]
  mov qword [rbp-56], rax
  mov rax, 1
  push rax
  mov rax, qword [rbp-56]
  push rax
  mov rax, 1
  push rax
  pop rdx
  pop rsi
  pop rdi
  call write
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  lea rax, [__str_7]
  mov rsi, rax
  mov rax, 8
  mov rdx, rax
  syscall
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  lea rax, [__str_8]
  mov rsi, rax
  mov rax, 5
  mov rdx, rax
  syscall
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  lea rax, [__str_9]
  mov rsi, rax
  mov rax, 8
  mov rdx, rax
  syscall
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  lea rax, [__str_10]
  mov rsi, rax
  mov rax, 9
  mov rdx, rax
  syscall
  lea rax, [__str_3]
  mov qword [rbp-64], rax
  mov rax, 1
  push rax
  mov rax, qword [rbp-64]
  push rax
  mov rax, 1
  push rax
  pop rdx
  pop rsi
  pop rdi
  call write
  lea rax, [__str_11]
  mov qword [rbp-72], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-72]
  mov rsi, rax
  mov rax, 26
  mov rdx, rax
  syscall
  ; inline asm
  mov rax, 1
  mov rdi, 1
  lea rsi, [ rel __str_1 ]
  mov rdx, 28
  syscall
  lea rax, [__str_3]
  mov qword [rbp-80], rax
  mov rax, 1
  push rax
  mov rax, qword [rbp-80]
  push rax
  mov rax, 1
  push rax
  pop rdx
  pop rsi
  pop rdi
  call write
  lea rax, [__str_12]
  mov qword [rbp-88], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-88]
  mov rsi, rax
  mov rax, 32
  mov rdx, rax
  syscall
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-8]
  mov rsi, rax
  mov rax, 33
  mov rdx, rax
  syscall
  mov rax, 60
  mov rax, 0
  mov rdi, rax
  syscall
._start_ret:
  mov rsp, rbp
  pop rbp
  ret
  