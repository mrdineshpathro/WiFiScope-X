.text
.globl wifiscope_counter_delta
.type wifiscope_counter_delta,@function
wifiscope_counter_delta:
    # SysV x86-64: rdi=previous, rsi=current; return max(current-previous, current)
    cmpq %rdi, %rsi
    jb .Lreset
    movq %rsi, %rax
    subq %rdi, %rax
    ret
.Lreset:
    movq %rsi, %rax
    ret
.size wifiscope_counter_delta, .-wifiscope_counter_delta
.section .note.GNU-stack,"",@progbits
