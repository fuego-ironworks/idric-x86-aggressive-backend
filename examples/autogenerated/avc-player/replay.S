// Freestanding Linux caller for the two fixed Annex B camera recordings.
// As in the Thumb tests, leave parameter-set validation to the player.
#ifdef INTRA
#define DECODE decode_intra
#else
#define DECODE decode_picture
#endif
#ifndef STREAM_FILE
#error "Define STREAM_FILE as the quoted path of the Annex B recording"
#endif

.equ picture_bytes, 320 * 240 * 3 / 2
.equ payload_bytes, 131072

// Every rejection, including from inside a nested bit reader, must
// unwind the whole call, preserve x18 and leave the frame guards intact.
.macro expect length, status
    mov x0, x23
    mov w1, \length
    mov x2, x21
    mov x3, x22
    bl DECODE
    cmp w0, #\status
    b.ne .Lfail
    cmp sp, x26
    b.ne .Lfail
    cmp x18, x28
    b.ne .Lfail
    ldur x4, [x22, #-8]
    cmp x4, x28
    b.ne .Lfail
    ldr x4, [x22, x27]
    cmp x4, x28
    b.ne .Lfail
.endm

.text
.global _start
.type _start, %function
_start:
    adrp x19, stream
    add x19, x19, :lo12:stream
    adrp x20, stream_end
    add x20, x20, :lo12:stream_end
    mov x21, xzr                          // No reference for IDR
    adrp x22, picture_a
    add x22, x22, :lo12:picture_a
    adrp x23, payload
    add x23, x23, :lo12:payload
    mov w25, wzr                          // Number of pictures posted
    mov x26, sp
    ldr x27, =picture_bytes
    mov x28, #0xaaaaaaaaaaaaaaaa
    mov x18, x28

.Lnext:
    cmp x19, x20
    b.eq .Ldone
    // Accept either a three- or a four-byte start code.
    mov x2, xzr
.Lstart:
    cmp x19, x20
    b.hs .Lfail
    ldrb w0, [x19], #1
    cbnz w0, .Lprefix
    add x2, x2, #1
    b .Lstart
.Lprefix:
    cmp w0, #1
    b.ne .Lfail
    cmp x2, #2
    b.lo .Lfail
    mov x24, xzr                          // Unescaped length, including header
    mov x2, xzr
.Lscan:
    cmp x19, x20
    b.eq .Lready
    ldrb w1, [x19], #1
    cmp x2, #2
    b.lo .Lkeep
    cmp w1, #1
    b.eq .Lboundary
    cmp w1, #3
    b.ne .Lkeep
    mov x2, xzr                           // Skip emulation prevention byte
    b .Lscan
.Lkeep:
    cmp x24, #payload_bytes
    b.hs .Lfail
    strb w1, [x23, x24]
    add x24, x24, #1
    cmp w1, #0
    csinc x2, xzr, x2, ne
    b .Lscan
.Lboundary:
    sub x24, x24, x2
    sub x19, x19, #1
    sub x19, x19, x2
.Lready:
    cbz x24, .Lfail
    ldrb w0, [x23]
    and w0, w0, #31
    cmp w0, #5                            // IDR
    b.eq .Lslice
#ifndef INTRA
    cmp w0, #1                            // P
    b.eq .Lslice
#endif
    sub w0, w0, #6                        // SEI, SPS, PPS or AUD
    cmp w0, #3
    b.ls .Lnext
    b .Lfail
.Lslice:
    cmp w25, #150
    b.hs .Lfail
    cmp x24, #4
    b.ls .Lfail
    stur x28, [x22, #-8]
    str x28, [x22, x27]
    // The omitted bytes remain readable in memory. First drop only
    // the tail, then force an early failure in a nested slice helper.
    sub w4, w24, #1
    expect w4, 1
    expect #4, 1
    mov x1, x22
    mov x2, x27
    ldr x3, =0xa5a5a5a5a5a5a5a5
.Lpoison:
    stp x3, x3, [x1], #16
    subs x2, x2, #16
    b.ne .Lpoison
    expect w24, 0
    mov x1, x22
    mov x2, x27
.Lwrite:
    mov x0, #1
    mov x8, #64
    svc #0
    cmp x0, #0
    b.le .Lfail
    add x1, x1, x0
    subs x2, x2, x0
    b.ne .Lwrite
#ifndef INTRA
    cbnz x21, .Lswap
    adrp x21, picture_b
    add x21, x21, :lo12:picture_b
.Lswap:
    mov x0, x21
    mov x21, x22
    mov x22, x0
#endif
    add w25, w25, #1
    b .Lnext
.Ldone:
    cmp w25, #150
    cset w0, ne
    b .Lexit
.Lfail:
    mov w0, #1
.Lexit:
    mov x8, #93
    svc #0
.size _start, .-_start
.ltorg

.section .rodata
stream: .incbin STREAM_FILE
stream_end:
.bss
.balign 16
payload: .space payload_bytes
.space 8
picture_a: .space picture_bytes
.space 8
#ifndef INTRA
.space 8
picture_b: .space picture_bytes
.space 8
#endif
.section .note.GNU-stack,"",%progbits
