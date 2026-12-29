// Freestanding Linux test. Only this caller writes x18. The callee must
// preserve the full register on both the success and nested rejection paths.
.equ picture_bytes, 320 * 240 * 3 / 2
.macro expect slice, length, previous, status, failure
    adr x0, \slice
    mov w1, #\length
    mov x2, \previous
    mov x3, x21
    bl decode_picture
    mov w8, #\failure
    cmp w0, #\status
    b.ne .Lexit
    mov w8, #10
    cmp sp, x19
    b.ne .Lexit
    mov w8, #11
    mov x4, #0xaaaaaaaaaaaaaaaa
    cmp x18, x4
    b.ne .Lexit
    mov w8, #12
    ldur x4, [x21, #-8]
    cmp x4, x18
    b.ne .Lexit
    ldr x4, [x21, x22]
    cmp x4, x18
    b.ne .Lexit
.endm

.text
.global _start
.type _start, %function
_start:
    mov x19, sp
    adrp x20, reference
    add x20, x20, :lo12:reference
    // This valid, non-null reference has zero in its entire low word.
    mov w8, #1
    mov x4, #0x100000000
    cmp x20, x4
    b.ne .Lexit
    ldr x22, =picture_bytes
    add x21, x20, x22
    add x21, x21, #8
    mov x18, #0xaaaaaaaaaaaaaaaa
    stur x18, [x21, #-8]
    str x18, [x21, x22]
    expect skipped, 5, xzr, 1, 2
    expect overrun, 5, x20, 1, 3
    expect no_stop, 5, x20, 1, 4
    // The omitted fifth byte is still present in memory.
    expect skipped, 4, x20, 1, 5

    // The missing-stop case may already have written every output byte.
    // Poison the destination, then test a nonzero, varying Y/U/V pattern.
    mov x4, #0
.Lfill:
    eor w5, w4, w4, lsr #8
    orr w5, w5, #1
    strb w5, [x20, x4]
    strb wzr, [x21, x4]
    add x4, x4, #1
    cmp x4, x22
    b.lo .Lfill
    expect skipped, 5, x20, 0, 6
    mov x4, #0
    mov w8, #7
.Lverify:
    eor w5, w4, w4, lsr #8
    orr w5, w5, #1
    and w5, w5, #255
    ldrb w6, [x20, x4]
    cmp w6, w5
    b.ne .Lexit
    ldrb w6, [x21, x4]
    cmp w6, w5
    b.ne .Lexit
    add x4, x4, #1
    cmp x4, x22
    b.lo .Lverify
    mov w8, #0
.Lexit:
    mov w0, w8
    mov x8, #93
    svc #0
.size _start, .-_start
.ltorg

// One P slice, frame_num 1, mb_skip_run 300 or 301, then the RBSP stop bit.
skipped: .byte 0x41, 0xe2, 0x28, 0x02, 0x5b
overrun: .byte 0x41, 0xe2, 0x28, 0x02, 0x5d
no_stop: .byte 0x41, 0xe2, 0x28, 0x02, 0x5a

.bss
.balign 16
reference: .space picture_bytes
before:    .space 8
output:    .space picture_bytes
after:     .space 8
.section .note.GNU-stack,"",%progbits
