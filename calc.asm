; calc.asm - Windows x86-64 console calculator (NASM syntax)
;
; Build:
;   nasm -f win64 calc.asm -o calc.obj
;   GoLink /console /entry main calc.obj kernel32.dll
;
; Supports: + - * / , unary +/-, parentheses, 64-bit signed integers.
; Reads expressions from stdin, one per line. An empty line or EOF exits.

default rel
bits 64

global main

extern GetStdHandle
extern ReadFile
extern WriteFile
extern ExitProcess

section .data
prompt:        db "> "
prompt_len     equ $ - prompt

msg_syntax:    db "Error: syntax", 10
msg_syntax_len equ $ - msg_syntax

msg_div:       db "Error: division by zero", 10
msg_div_len    equ $ - msg_div

msg_ovf:       db "Error: overflow", 10
msg_ovf_len    equ $ - msg_ovf

min_literal:   db "9223372036854775808"

section .bss
hIn:      resq 1
hOut:     resq 1
in_buf:   resb 4096
in_len:   resq 1
in_pos:   resq 1
line_buf: resb 1024
out_buf:  resb 64
written:  resq 1
pp:       resq 1        ; parser cursor into line_buf
err:      resd 1        ; 0 ok, 1 syntax, 2 div-by-zero, 3 overflow, -1 empty line

section .text

; ---------------------------------------------------------------------------
; fill: read a chunk from stdin into in_buf. Returns eax = 1 if bytes read.
; ---------------------------------------------------------------------------
fill:
    sub rsp, 40
    mov rcx, [hIn]
    lea rdx, [in_buf]
    mov r8d, 4096
    lea r9, [written]
    mov qword [rsp+32], 0
    call ReadFile
    mov rax, [written]
    mov [in_len], rax
    mov qword [in_pos], 0
    test rax, rax
    setnz al
    movzx eax, al
    add rsp, 40
    ret

; ---------------------------------------------------------------------------
; getc: return next byte in eax, or -1 on EOF.
; ---------------------------------------------------------------------------
getc:
    mov rax, [in_pos]
    cmp rax, [in_len]
    jb .have
    sub rsp, 8
    call fill
    add rsp, 8
    test eax, eax
    jz .eof
    xor eax, eax
.have:
    mov rcx, [in_pos]
    movzx eax, byte [in_buf+rcx]
    inc qword [in_pos]
    ret
.eof:
    mov eax, -1
    ret

; ---------------------------------------------------------------------------
; read_line: read one line into line_buf, NUL-terminated, CR/LF stripped.
; Returns eax = 1 if a line was read, 0 on EOF with no data.
; ---------------------------------------------------------------------------
read_line:
    push rbx
    push r12
    sub rsp, 8
    lea rbx, [line_buf]
    xor r12d, r12d
.loop:
    call getc
    cmp eax, -1
    je .eof
    cmp al, 10
    je .done
    cmp al, 13
    je .loop
    cmp r12d, 1022
    jae .loop
    mov [rbx+r12], al
    inc r12
    jmp .loop
.eof:
    test r12d, r12d
    jz .eof_empty
.done:
    mov byte [rbx+r12], 0
    mov eax, 1
    add rsp, 8
    pop r12
    pop rbx
    ret
.eof_empty:
    xor eax, eax
    add rsp, 8
    pop r12
    pop rbx
    ret

; ---------------------------------------------------------------------------
; write_str: rcx = ptr, rdx = len
; ---------------------------------------------------------------------------
write_str:
    sub rsp, 40
    mov r8, rdx
    mov rdx, rcx
    mov rcx, [hOut]
    lea r9, [written]
    mov qword [rsp+32], 0
    call WriteFile
    add rsp, 40
    ret

; ---------------------------------------------------------------------------
; skip_ws: advance pp past spaces and tabs.
; ---------------------------------------------------------------------------
skip_ws:
    mov rsi, [pp]
.loop:
    movzx eax, byte [rsi]
    cmp al, ' '
    je .adv
    cmp al, 9
    je .adv
    mov [pp], rsi
    ret
.adv:
    inc rsi
    jmp .loop

; ---------------------------------------------------------------------------
; parse_expr: expr := term (('+' | '-') term)*      result in rax
; ---------------------------------------------------------------------------
parse_expr:
    push rbx
    push r12
    sub rsp, 8
    call parse_term
    mov rbx, rax
    cmp dword [err], 0
    jne .done
.loop:
    call skip_ws
    mov rsi, [pp]
    movzx eax, byte [rsi]
    cmp al, '+'
    je .plus
    cmp al, '-'
    je .minus
    jmp .done
.plus:
    inc qword [pp]
    mov r12d, 1
    jmp .apply
.minus:
    inc qword [pp]
    mov r12d, -1
.apply:
    call parse_term
    cmp dword [err], 0
    jne .done
    test r12d, r12d
    js .sub
    add rbx, rax
    jo .ovf
    jmp .loop
.sub:
    sub rbx, rax
    jo .ovf
    jmp .loop
.ovf:
    mov dword [err], 3
.done:
    mov rax, rbx
    add rsp, 8
    pop r12
    pop rbx
    ret

; ---------------------------------------------------------------------------
; parse_term: term := factor (('*' | '/') factor)*   result in rax
; ---------------------------------------------------------------------------
parse_term:
    push rbx
    push r12
    sub rsp, 8
    call parse_factor
    mov rbx, rax
    cmp dword [err], 0
    jne .done
.loop:
    call skip_ws
    mov rsi, [pp]
    movzx eax, byte [rsi]
    cmp al, '*'
    je .mul
    cmp al, '/'
    je .div
    jmp .done
.mul:
    inc qword [pp]
    call parse_factor
    cmp dword [err], 0
    jne .done
    imul rbx, rax
    jo .ovf
    jmp .loop
.div:
    inc qword [pp]
    mov r12, rbx
    call parse_factor
    cmp dword [err], 0
    jne .done
    test rax, rax
    jz .divzero
    mov rcx, 0x8000000000000000
    cmp r12, rcx
    jne .do_div
    cmp rax, -1
    je .ovf
.do_div:
    mov rcx, rax
    mov rax, r12
    cqo
    idiv rcx
    mov rbx, rax
    jmp .loop
.divzero:
    mov dword [err], 2
    jmp .done
.ovf:
    mov dword [err], 3
.done:
    mov rax, rbx
    add rsp, 8
    pop r12
    pop rbx
    ret

; ---------------------------------------------------------------------------
; parse_factor: factor := ('-' | '+') factor | number | '(' expr ')'
; ---------------------------------------------------------------------------
parse_factor:
    push rbx
    call skip_ws
    mov rsi, [pp]
    movzx eax, byte [rsi]
    cmp al, '-'
    je .neg
    cmp al, '+'
    je .pos
    cmp al, '('
    je .paren
    cmp al, '0'
    jb .syntax
    cmp al, '9'
    ja .syntax
    xor ebx, ebx
.numloop:
    movzx eax, byte [rsi]
    sub eax, '0'
    cmp eax, 9
    ja .numdone
    mov rcx, 922337203685477580
    cmp rbx, rcx
    ja .ovf
    jb .ok
    cmp eax, 7
    ja .ovf
.ok:
    imul rbx, rbx, 10
    add rbx, rax
    inc rsi
    mov [pp], rsi
    jmp .numloop
.numdone:
    mov rax, rbx
    pop rbx
    ret
.neg:
    inc qword [pp]
    call skip_ws
    ; Special case: "-9223372036854775808" is INT64_MIN and is representable.
    mov rsi, [pp]
    lea rdi, [min_literal]
    mov rcx, 19
.cmp_loop:
    mov al, [rsi]
    cmp al, [rdi]
    jne .normal
    inc rsi
    inc rdi
    dec rcx
    jnz .cmp_loop
    movzx eax, byte [rsi]
    sub eax, '0'
    cmp eax, 9
    jbe .normal
    mov [pp], rsi
    mov rax, 0x8000000000000000
    pop rbx
    ret
.normal:
    call parse_factor
    cmp dword [err], 0
    jne .ret
    mov rcx, 0x8000000000000000
    cmp rax, rcx
    je .ovf
    neg rax
    pop rbx
    ret
.pos:
    inc qword [pp]
    call parse_factor
    pop rbx
    ret
.paren:
    inc qword [pp]
    call parse_expr
    cmp dword [err], 0
    jne .ret
    mov rbx, rax
    call skip_ws
    mov rsi, [pp]
    cmp byte [rsi], ')'
    jne .syntax
    inc qword [pp]
    mov rax, rbx
    pop rbx
    ret
.syntax:
    mov dword [err], 1
    xor eax, eax
    pop rbx
    ret
.ovf:
    mov dword [err], 3
.ret:
    xor eax, eax
    pop rbx
    ret

; ---------------------------------------------------------------------------
; evaluate_line: parse line_buf. Result in rax, status in err.
; ---------------------------------------------------------------------------
evaluate_line:
    push rbx
    lea rax, [line_buf]
    mov [pp], rax
    mov dword [err], 0
    call skip_ws
    mov rsi, [pp]
    cmp byte [rsi], 0
    jne .go
    mov dword [err], -1
    xor eax, eax
    pop rbx
    ret
.go:
    call parse_expr
    mov rbx, rax
    cmp dword [err], 0
    jne .done
    call skip_ws
    mov rsi, [pp]
    cmp byte [rsi], 0
    je .done
    mov dword [err], 1
.done:
    mov rax, rbx
    pop rbx
    ret

; ---------------------------------------------------------------------------
; print_int: print signed rax in decimal followed by newline.
; ---------------------------------------------------------------------------
print_int:
    push rbx
    sub rsp, 32
    lea rbx, [out_buf+63]
    mov byte [rbx], 10
    xor r8d, r8d
    test rax, rax
    jns .pos
    mov r8d, 1
    neg rax
.pos:
    mov r9, 10
.conv:
    xor edx, edx
    div r9
    add dl, '0'
    dec rbx
    mov [rbx], dl
    test rax, rax
    jnz .conv
    test r8d, r8d
    jz .nosign
    dec rbx
    mov byte [rbx], '-'
.nosign:
    mov rcx, rbx
    lea rdx, [out_buf+64]
    sub rdx, rcx
    call write_str
    add rsp, 32
    pop rbx
    ret

; ---------------------------------------------------------------------------
; main
; ---------------------------------------------------------------------------
main:
    sub rsp, 40
    mov ecx, -10
    call GetStdHandle
    mov [hIn], rax
    mov ecx, -11
    call GetStdHandle
    mov [hOut], rax
.loop:
    lea rcx, [prompt]
    mov edx, prompt_len
    call write_str
    call read_line
    test eax, eax
    jz .exit
    call evaluate_line
    cmp dword [err], -1
    je .exit
    cmp dword [err], 0
    jne .err
    call print_int
    jmp .loop
.err:
    mov eax, [err]
    cmp eax, 2
    je .e_div
    cmp eax, 3
    je .e_ovf
    lea rcx, [msg_syntax]
    mov edx, msg_syntax_len
    jmp .eprint
.e_div:
    lea rcx, [msg_div]
    mov edx, msg_div_len
    jmp .eprint
.e_ovf:
    lea rcx, [msg_ovf]
    mov edx, msg_ovf_len
.eprint:
    call write_str
    jmp .loop
.exit:
    xor ecx, ecx
    call ExitProcess
