section .data
  __str_1: db "================================", 10, 0
  __str_2: db "  Neon K-0 (Kernel Zero) v0.1", 10, 0
  __str_3: db 10, "[1] factorial(7) = hisoblandi", 10, 0
  __str_4: db "[2] max(42, 99)  = hisoblandi", 10, 0
  __str_5: db "[3] abs(-314)    = hisoblandi", 10, 0
  __str_6: db "[4] fib(10)      = hisoblandi", 10, 0
  __str_7: db "[5] square(13)   = hisoblandi", 10, 0
  __str_8: db "[6] fast_add/mul = hisoblandi", 10, 0
  __str_9: db "[7] loop 1..5    = hisoblandi", 10, 0
  __str_10: db "[8] pointer ops  = hisoblandi", 10, 0
  __str_11: db 10, 0
  __str_12: db "  Barcha hisob-kitoblar muvaffaqiyatli!", 10, 0
  __str_13: db "  exit(0) ", 8212, " dastur yakunlandi.", 10, 0

section .bss

section .text
global factorial
global max
global abs_val
global fib
global add
global square
global fast_add
global fast_mul
global raw_exit_ok
global _start
  ; ─── fn factorial ───
factorial:
  push rbp
  mov rbp, rsp
  mov qword [rbp-8], rdi
  sub rsp, 512
  mov rax, 1
  mov qword [rbp-16], rax
  mov rax, 2
  mov qword [rbp-24], rax
while_1:
  mov rax, qword [rbp-24]
  push rax
  mov rax, qword [rbp-8]
  pop rcx
  cmp rcx, rax
  setle al
  movzx rax, al
  test rax, rax
  jz endwhile_2
  mov rax, qword [rbp-16]
  push rax
  mov rax, qword [rbp-24]
  mov rbx, rax
  pop rax
  imul rax, rbx
  mov qword [rbp-16], rax
  mov rax, qword [rbp-24]
  push rax
  mov rax, 1
  mov rbx, rax
  pop rax
  add rax, rbx
  mov qword [rbp-24], rax
  jmp while_1
endwhile_2:
  mov rax, qword [rbp-16]
  jmp .factorial_ret
.factorial_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn max ───
max:
  push rbp
  mov rbp, rsp
  mov qword [rbp-8], rdi
  mov qword [rbp-16], rsi
  sub rsp, 512
  mov rax, qword [rbp-8]
  push rax
  mov rax, qword [rbp-16]
  pop rcx
  cmp rcx, rax
  setg al
  movzx rax, al
  test rax, rax
  jz else_3
  mov rax, qword [rbp-8]
  jmp .max_ret
  jmp endif_4
else_3:
endif_4:
  mov rax, qword [rbp-16]
  jmp .max_ret
.max_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn abs_val ───
abs_val:
  push rbp
  mov rbp, rsp
  mov qword [rbp-8], rdi
  sub rsp, 512
  mov rax, qword [rbp-8]
  push rax
  mov rax, 0
  pop rcx
  cmp rcx, rax
  setl al
  movzx rax, al
  test rax, rax
  jz else_5
  mov rax, qword [rbp-8]
  neg rax
  jmp .abs_val_ret
  jmp endif_6
else_5:
endif_6:
  mov rax, qword [rbp-8]
  jmp .abs_val_ret
.abs_val_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn fib ───
fib:
  push rbp
  mov rbp, rsp
  mov qword [rbp-8], rdi
  sub rsp, 512
  mov rax, qword [rbp-8]
  push rax
  mov rax, 1
  pop rcx
  cmp rcx, rax
  setle al
  movzx rax, al
  test rax, rax
  jz else_7
  mov rax, qword [rbp-8]
  jmp .fib_ret
  jmp endif_8
else_7:
endif_8:
  mov rax, qword [rbp-8]
  push rax
  mov rax, 1
  mov rbx, rax
  pop rax
  sub rax, rbx
  push rax
  pop rdi
  call fib
  mov qword [rbp-16], rax
  mov rax, qword [rbp-8]
  push rax
  mov rax, 2
  mov rbx, rax
  pop rax
  sub rax, rbx
  push rax
  pop rdi
  call fib
  mov qword [rbp-24], rax
  mov rax, qword [rbp-16]
  push rax
  mov rax, qword [rbp-24]
  mov rbx, rax
  pop rax
  add rax, rbx
  jmp .fib_ret
.fib_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn add ───
add:
  push rbp
  mov rbp, rsp
  mov qword [rbp-8], rdi
  mov qword [rbp-16], rsi
  sub rsp, 512
  mov rax, qword [rbp-8]
  push rax
  mov rax, qword [rbp-16]
  mov rbx, rax
  pop rax
  add rax, rbx
  jmp .add_ret
.add_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn square ───
square:
  push rbp
  mov rbp, rsp
  mov qword [rbp-8], rdi
  sub rsp, 512
  mov rax, qword [rbp-8]
  push rax
  mov rax, qword [rbp-8]
  mov rbx, rax
  pop rax
  imul rax, rbx
  jmp .square_ret
.square_ret:
  mov rsp, rbp
  pop rbp
  ret
  
  ; ─── fn fast_add ───
fast_add:
  mov rax, rdi
  push rax
  mov rax, rsi
  mov rbx, rax
  pop rax
  add rax, rbx
  ret
  
  ; ─── fn fast_mul ───
fast_mul:
  mov rax, rdi
  push rax
  mov rax, rsi
  mov rbx, rax
  pop rax
  imul rax, rbx
  ret
  
  ; ─── fn raw_exit_ok ───
raw_exit_ok:
  push rbp
  mov rbp, rsp
  sub rsp, 512
  ; inline asm
  mov rax, 60
  xor rdi, rdi
  syscall
.raw_exit_ok_ret:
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
  mov rax, 31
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
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-24]
  mov rsi, rax
  mov rax, 31
  mov rdx, rax
  syscall
  mov rax, 7
  push rax
  pop rdi
  call factorial
  mov qword [rbp-32], rax
  lea rax, [__str_4]
  mov qword [rbp-40], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-40]
  mov rsi, rax
  mov rax, 31
  mov rdx, rax
  syscall
  mov rax, 42
  push rax
  mov rax, 99
  push rax
  pop rsi
  pop rdi
  call max
  mov qword [rbp-48], rax
  lea rax, [__str_5]
  mov qword [rbp-56], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-56]
  mov rsi, rax
  mov rax, 31
  mov rdx, rax
  syscall
  mov rax, 314
  neg rax
  push rax
  pop rdi
  call abs_val
  mov qword [rbp-64], rax
  lea rax, [__str_6]
  mov qword [rbp-72], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-72]
  mov rsi, rax
  mov rax, 31
  mov rdx, rax
  syscall
  mov rax, 10
  push rax
  pop rdi
  call fib
  mov qword [rbp-80], rax
  lea rax, [__str_7]
  mov qword [rbp-88], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-88]
  mov rsi, rax
  mov rax, 31
  mov rdx, rax
  syscall
  mov rax, 13
  push rax
  pop rdi
  call square
  mov qword [rbp-96], rax
  lea rax, [__str_8]
  mov qword [rbp-104], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-104]
  mov rsi, rax
  mov rax, 31
  mov rdx, rax
  syscall
  lea rax, [__str_9]
  mov qword [rbp-112], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-112]
  mov rsi, rax
  mov rax, 31
  mov rdx, rax
  syscall
  mov rax, 0
  mov qword [rbp-120], rax
while_9:
  mov rax, qword [rbp-120]
  push rax
  mov rax, 5
  pop rcx
  cmp rcx, rax
  setl al
  movzx rax, al
  test rax, rax
  jz endwhile_10
  mov rax, qword [rbp-120]
  push rax
  mov rax, 1
  mov rbx, rax
  pop rax
  add rax, rbx
  mov qword [rbp-120], rax
  jmp while_9
endwhile_10:
  lea rax, [__str_10]
  mov qword [rbp-128], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-128]
  mov rsi, rax
  mov rax, 31
  mov rdx, rax
  syscall
  lea rax, [__str_11]
  mov qword [rbp-136], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-136]
  mov rsi, rax
  mov rax, 1
  mov rdx, rax
  syscall
  lea rax, [__str_12]
  mov qword [rbp-144], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-144]
  mov rsi, rax
  mov rax, 40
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
  lea rax, [__str_13]
  mov qword [rbp-152], rax
  mov rax, 1
  mov rax, 1
  mov rdi, rax
  mov rax, qword [rbp-152]
  mov rsi, rax
  mov rax, 31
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
  