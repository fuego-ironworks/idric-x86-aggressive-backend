.text
// Test caller. The generated scalar leaves do all arithmetic. Each pass
// stores transposed results, recovering raster order after two passes.
.macro project function, offset
        ldp     w0, w1, [x19]
        ldp     w2, w3, [x19, #8]
        bl      \function
        str     w0, [x20, #\offset]
.endm

.macro pass source, destination
        adr     x19, \source
        adr     x20, \destination
        mov     w21, #4
1:
        project inverse_first, 0
        project inverse_second, 16
        project inverse_third, 32
        project inverse_fourth, 48
        add     x19, x19, #16
        add     x20, x20, #4
        subs    w21, w21, #1
        b.ne    1b
.endm

.global _start
.type _start, %function
_start:
        adr     x19, block
        mov     x20, #48
.Lread:
        mov     x0, #0
        mov     x1, x19
        mov     x2, x20
        mov     x8, #63
        svc     #0
        cmp     x0, #0
        b.lt    .Lerror
        b.eq    .Leof
        add     x19, x19, x0
        subs    x20, x20, x0
        b.ne    .Lread

        adr     x19, block
        adr     x20, coefficients
        mov     w21, #16
.Lwiden:
        ldrsh   w0, [x19], #2
        str     w0, [x20], #4
        subs    w21, w21, #1
        b.ne    .Lwiden

        pass coefficients, rows
        pass rows, output

        adr     x19, block+32
        adr     x20, output
        mov     x21, #0
.Lreconstruct:
        ldr     w0, [x20, x21, lsl #2]
        bl      normalize_residual
        str     w0, [x20, x21, lsl #2]
        mov     w1, w0
        ldrb    w0, [x19, x21]
        bl      reconstruct_luma
        add     x2, x20, #64
        strb    w0, [x2, x21]
        add     x21, x21, #1
        cmp     x21, #16
        b.ne    .Lreconstruct

        mov     x0, #1
        mov     x1, x20
        mov     x2, #80
        mov     x8, #64
        svc     #0
        cmp     x0, #80
        b.eq    _start
.Lerror:
        mov     x0, #1
        b       .Lexit
.Leof:
        cmp     x20, #48
        b.ne    .Lerror
        mov     x0, #0
.Lexit:
        mov     x8, #93
        svc     #0
.size _start, .-_start

.bss
.balign 4
block:        .space 48
coefficients: .space 64
rows:         .space 64
output:       .space 80
.section .note.GNU-stack,"",%progbits
