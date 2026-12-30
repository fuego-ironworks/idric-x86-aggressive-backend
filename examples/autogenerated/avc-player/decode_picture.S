.text
.p2align 2
.global decode_picture
.type decode_picture, %function
decode_picture:
    str x30, [sp, #-16]!
    sub sp, sp, #3856
    mov x13, sp
    mov x9, x0
    mov w10, w1
    mov x11, x2
    mov x12, x3
    cbz x9, .Lfailed
    cbz x12, .Lfailed
    bl .Lproc_header
    movz w0, #0
    str w0, [x13, #24]
    movz w0, #0
    str w0, [x13, #28]
    movz w0, #0
    str w0, [x13, #32]
    cmp x11, #0
    cset w0, ne
    cbz w0, .Lentry_4_else
.Lentry_4a_0:
    ldr w0, [x13, #24]
    movz w1, #300
    cmp w0, w1
    cset w0, lt
    cbz w0, .Lentry_4a_0_end
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    str w0, [x13, #20]
    ldr w0, [x13, #24]
    ldr w1, [x13, #20]
    add w0, w0, w1
    movz w1, #300
    cmp w0, w1
    cset w0, le
    cbz w0, .Lfailed
.Lentry_4a_0w_3:
    ldr w0, [x13, #20]
    cbz w0, .Lentry_4a_0w_3_end
    bl .Lproc_skip_motion
    bl .Lproc_predicted_block
    bl .Lproc_move_forward
    ldr w0, [x13, #20]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #20]
    b .Lentry_4a_0w_3
.Lentry_4a_0w_3_end:
    ldr w0, [x13, #24]
    movz w1, #300
    cmp w0, w1
    cset w0, lt
    cbz w0, .Lentry_4a_0w_4_else
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #30
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lentry_4a_0w_4a_1_else
    bl .Lproc_literal_block
    b .Lentry_4a_0w_4a_1_end
.Lentry_4a_0w_4a_1_else:
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_inter_block
.Lentry_4a_0w_4a_1_end:
    bl .Lproc_move_forward
    b .Lentry_4a_0w_4_end
.Lentry_4a_0w_4_else:
.Lentry_4a_0w_4_end:
    b .Lentry_4a_0
.Lentry_4a_0_end:
    b .Lentry_4_end
.Lentry_4_else:
.Lentry_4b_0:
    ldr w0, [x13, #24]
    movz w1, #300
    cmp w0, w1
    cset w0, lt
    cbz w0, .Lentry_4b_0_end
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #25
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_literal_block
    bl .Lproc_move_forward
    b .Lentry_4b_0
.Lentry_4b_0_end:
.Lentry_4_end:
    bl .Lproc_read_bit
    ldr w0, [x13, #4]
    movz w1, #1
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_align_zero
    ldr w0, [x13, #0]
    mov w1, w10
    movz w2, #8
    mul w1, w1, w2
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    mov w0, #0
    b .Lreturn
.Lfailed:
    mov w0, #1
.Lreturn:
    add sp, x13, #3856
    ldr x30, [sp], #16
    ret
.Lproc_header:
    str x30, [sp, #-16]!
    mov w0, w10
    movz w1, #2
    cmp w0, w1
    cset w0, gt
    cbz w0, .Lfailed
    mov w0, w10
    movz w1, #1
    movk w1, #2, lsl #16
    cmp w0, w1
    cset w0, lt
    cbz w0, .Lfailed
    movz w0, #0
    cmp w0, w10
    b.hs .Lfailed
    ldrb w0, [x9, w0, uxtw]
    movz w1, #101
    cmp x11, #0
    cset w2, ne
    movz w3, #36
    mul w2, w2, w3
    sub w1, w1, w2
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    movz w0, #8
    str w0, [x13, #0]
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #2
    cmp x11, #0
    cset w2, ne
    movz w3, #2
    mul w2, w2, w3
    sub w1, w1, w2
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    movz w0, #0
    str w0, [x13, #12]
    movz w0, #4
    str w0, [x13, #8]
    bl .Lproc_collect
    cmp x11, #0
    cset w0, ne
    cbz w0, .Lheader_13_else
    movz w0, #0
    str w0, [x13, #12]
    movz w0, #3
    str w0, [x13, #8]
    bl .Lproc_collect
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    b .Lheader_13_end
.Lheader_13_else:
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    movz w0, #0
    str w0, [x13, #12]
    movz w0, #2
    str w0, [x13, #8]
    bl .Lproc_collect
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
.Lheader_13_end:
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #1
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    ldr x30, [sp], #16
    ret
.Lproc_read_bit:
    str x30, [sp, #-16]!
    ldr w0, [x13, #0]
    mov w1, w10
    movz w2, #8
    mul w1, w1, w2
    cmp w0, w1
    cset w0, lt
    cbz w0, .Lfailed
    ldr w0, [x13, #0]
    movz w1, #3
    and w14, w1, #255
    cmp w14, #32
    lsr w1, w0, w14
    mov w14, wzr
    csel w0, w1, w14, lo
    cmp w0, w10
    b.hs .Lfailed
    ldrb w0, [x9, w0, uxtw]
    movz w1, #7
    ldr w2, [x13, #0]
    movz w3, #7
    and w2, w2, w3
    sub w1, w1, w2
    and w14, w1, #255
    cmp w14, #32
    lsr w1, w0, w14
    mov w14, wzr
    csel w0, w1, w14, lo
    movz w1, #1
    and w0, w0, w1
    str w0, [x13, #4]
    ldr w0, [x13, #0]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #0]
    ldr x30, [sp], #16
    ret
.Lproc_collect:
    str x30, [sp, #-16]!
.Lcollect_0:
    ldr w0, [x13, #8]
    movz w1, #0
    cmp w0, w1
    cset w0, gt
    cbz w0, .Lcollect_0_end
    bl .Lproc_read_bit
    ldr w0, [x13, #12]
    movz w1, #2
    mul w0, w0, w1
    ldr w1, [x13, #4]
    add w0, w0, w1
    str w0, [x13, #12]
    ldr w0, [x13, #8]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #8]
    b .Lcollect_0
.Lcollect_0_end:
    ldr x30, [sp], #16
    ret
.Lproc_unary:
    str x30, [sp, #-16]!
    movz w0, #0
    str w0, [x13, #16]
    bl .Lproc_read_bit
.Lunary_2:
    ldr w0, [x13, #4]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lunary_2_end
    ldr w0, [x13, #16]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #16]
    ldr w0, [x13, #16]
    movz w1, #16
    cmp w0, w1
    cset w0, lt
    cbz w0, .Lfailed
    bl .Lproc_read_bit
    b .Lunary_2
.Lunary_2_end:
    ldr x30, [sp], #16
    ret
.Lproc_unsigned_code:
    str x30, [sp, #-16]!
    bl .Lproc_unary
    movz w0, #1
    str w0, [x13, #12]
    ldr w0, [x13, #16]
    str w0, [x13, #8]
    bl .Lproc_collect
    ldr w0, [x13, #12]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #12]
    ldr x30, [sp], #16
    ret
.Lproc_signed_code:
    str x30, [sp, #-16]!
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #1
    and w0, w0, w1
    cbz w0, .Lsigned_code_1_else
    ldr w0, [x13, #12]
    movz w1, #1
    add w0, w0, w1
    movz w1, #1
    and w14, w1, #255
    cmp w14, #32
    lsr w1, w0, w14
    mov w14, wzr
    csel w0, w1, w14, lo
    str w0, [x13, #12]
    b .Lsigned_code_1_end
.Lsigned_code_1_else:
    movz w0, #0
    ldr w1, [x13, #12]
    movz w2, #1
    and w14, w2, #255
    cmp w14, #32
    lsr w2, w1, w14
    mov w14, wzr
    csel w1, w2, w14, lo
    sub w0, w0, w1
    str w0, [x13, #12]
.Lsigned_code_1_end:
    ldr x30, [sp], #16
    ret
.Lproc_align_zero:
    str x30, [sp, #-16]!
.Lalign_zero_0:
    ldr w0, [x13, #0]
    movz w1, #7
    and w0, w0, w1
    cbz w0, .Lalign_zero_0_end
    bl .Lproc_read_bit
    ldr w0, [x13, #4]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    b .Lalign_zero_0
.Lalign_zero_0_end:
    ldr x30, [sp], #16
    ret
.Lproc_predict_motion:
    str x30, [sp, #-16]!
    ldr w0, [x13, #24]
    movz w1, #19
    sub w0, w0, w1
    str w0, [x13, #96]
    ldr w0, [x13, #28]
    movz w1, #19
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lpredict_motion_1_else
    ldr w0, [x13, #24]
    movz w1, #21
    sub w0, w0, w1
    str w0, [x13, #96]
    b .Lpredict_motion_1_end
.Lpredict_motion_1_else:
.Lpredict_motion_1_end:
    ldr w0, [x13, #28]
    cbz w0, .Lpredict_motion_2_else
    ldr w0, [x13, #24]
    movz w1, #1
    sub w0, w0, w1
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #256
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #36]
    ldr w0, [x13, #24]
    movz w1, #1
    sub w0, w0, w1
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #1456
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #40]
    ldr w0, [x13, #24]
    movz w1, #1
    sub w0, w0, w1
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #2656
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #44]
    b .Lpredict_motion_2_end
.Lpredict_motion_2_else:
    movz w0, #0
    str w0, [x13, #36]
    movz w0, #0
    str w0, [x13, #40]
    movz w0, #0
    str w0, [x13, #44]
.Lpredict_motion_2_end:
    ldr w0, [x13, #32]
    cbz w0, .Lpredict_motion_3_else
    ldr w0, [x13, #24]
    movz w1, #20
    sub w0, w0, w1
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #256
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #48]
    ldr w0, [x13, #24]
    movz w1, #20
    sub w0, w0, w1
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #1456
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #52]
    ldr w0, [x13, #24]
    movz w1, #20
    sub w0, w0, w1
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #2656
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #56]
    b .Lpredict_motion_3_end
.Lpredict_motion_3_else:
    movz w0, #0
    str w0, [x13, #48]
    movz w0, #0
    str w0, [x13, #52]
    movz w0, #0
    str w0, [x13, #56]
.Lpredict_motion_3_end:
    ldr w0, [x13, #32]
    cbz w0, .Lpredict_motion_4_else
    ldr w0, [x13, #96]
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #256
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #60]
    ldr w0, [x13, #96]
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #1456
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #64]
    ldr w0, [x13, #96]
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #2656
    ldr w0, [x14, w0, uxtw #2]
    str w0, [x13, #68]
    b .Lpredict_motion_4_end
.Lpredict_motion_4_else:
    movz w0, #0
    str w0, [x13, #60]
    movz w0, #0
    str w0, [x13, #64]
    movz w0, #0
    str w0, [x13, #68]
.Lpredict_motion_4_end:
    ldr w0, [x13, #44]
    ldr w1, [x13, #56]
    add w0, w0, w1
    ldr w1, [x13, #68]
    add w0, w0, w1
    movz w1, #1
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lpredict_motion_5_else
    ldr w0, [x13, #36]
    ldr w1, [x13, #44]
    mul w0, w0, w1
    ldr w1, [x13, #48]
    ldr w2, [x13, #56]
    mul w1, w1, w2
    add w0, w0, w1
    ldr w1, [x13, #60]
    ldr w2, [x13, #68]
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #72]
    b .Lpredict_motion_5_end
.Lpredict_motion_5_else:
    ldr w0, [x13, #36]
    str w0, [x13, #80]
    ldr w0, [x13, #48]
    str w0, [x13, #84]
    ldr w0, [x13, #60]
    str w0, [x13, #88]
    ldr w0, [x13, #80]
    ldr w1, [x13, #84]
    cmp w0, w1
    cset w0, gt
    cbz w0, .Lpredict_motion_5b_3_else
    ldr w0, [x13, #80]
    str w0, [x13, #92]
    ldr w0, [x13, #84]
    str w0, [x13, #80]
    ldr w0, [x13, #92]
    str w0, [x13, #84]
    b .Lpredict_motion_5b_3_end
.Lpredict_motion_5b_3_else:
.Lpredict_motion_5b_3_end:
    ldr w0, [x13, #84]
    ldr w1, [x13, #88]
    cmp w0, w1
    cset w0, gt
    cbz w0, .Lpredict_motion_5b_4_else
    ldr w0, [x13, #84]
    str w0, [x13, #92]
    ldr w0, [x13, #88]
    str w0, [x13, #84]
    ldr w0, [x13, #92]
    str w0, [x13, #88]
    b .Lpredict_motion_5b_4_end
.Lpredict_motion_5b_4_else:
.Lpredict_motion_5b_4_end:
    ldr w0, [x13, #80]
    ldr w1, [x13, #84]
    cmp w0, w1
    cset w0, gt
    cbz w0, .Lpredict_motion_5b_5_else
    ldr w0, [x13, #80]
    str w0, [x13, #92]
    ldr w0, [x13, #84]
    str w0, [x13, #80]
    ldr w0, [x13, #92]
    str w0, [x13, #84]
    b .Lpredict_motion_5b_5_end
.Lpredict_motion_5b_5_else:
.Lpredict_motion_5b_5_end:
    ldr w0, [x13, #84]
    str w0, [x13, #72]
.Lpredict_motion_5_end:
    ldr w0, [x13, #44]
    ldr w1, [x13, #56]
    add w0, w0, w1
    ldr w1, [x13, #68]
    add w0, w0, w1
    movz w1, #1
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lpredict_motion_6_else
    ldr w0, [x13, #40]
    ldr w1, [x13, #44]
    mul w0, w0, w1
    ldr w1, [x13, #52]
    ldr w2, [x13, #56]
    mul w1, w1, w2
    add w0, w0, w1
    ldr w1, [x13, #64]
    ldr w2, [x13, #68]
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #76]
    b .Lpredict_motion_6_end
.Lpredict_motion_6_else:
    ldr w0, [x13, #40]
    str w0, [x13, #80]
    ldr w0, [x13, #52]
    str w0, [x13, #84]
    ldr w0, [x13, #64]
    str w0, [x13, #88]
    ldr w0, [x13, #80]
    ldr w1, [x13, #84]
    cmp w0, w1
    cset w0, gt
    cbz w0, .Lpredict_motion_6b_3_else
    ldr w0, [x13, #80]
    str w0, [x13, #92]
    ldr w0, [x13, #84]
    str w0, [x13, #80]
    ldr w0, [x13, #92]
    str w0, [x13, #84]
    b .Lpredict_motion_6b_3_end
.Lpredict_motion_6b_3_else:
.Lpredict_motion_6b_3_end:
    ldr w0, [x13, #84]
    ldr w1, [x13, #88]
    cmp w0, w1
    cset w0, gt
    cbz w0, .Lpredict_motion_6b_4_else
    ldr w0, [x13, #84]
    str w0, [x13, #92]
    ldr w0, [x13, #88]
    str w0, [x13, #84]
    ldr w0, [x13, #92]
    str w0, [x13, #88]
    b .Lpredict_motion_6b_4_end
.Lpredict_motion_6b_4_else:
.Lpredict_motion_6b_4_end:
    ldr w0, [x13, #80]
    ldr w1, [x13, #84]
    cmp w0, w1
    cset w0, gt
    cbz w0, .Lpredict_motion_6b_5_else
    ldr w0, [x13, #80]
    str w0, [x13, #92]
    ldr w0, [x13, #84]
    str w0, [x13, #80]
    ldr w0, [x13, #92]
    str w0, [x13, #84]
    b .Lpredict_motion_6b_5_end
.Lpredict_motion_6b_5_else:
.Lpredict_motion_6b_5_end:
    ldr w0, [x13, #84]
    str w0, [x13, #76]
.Lpredict_motion_6_end:
    ldr x30, [sp], #16
    ret
.Lproc_skip_motion:
    str x30, [sp, #-16]!
    bl .Lproc_predict_motion
    ldr w0, [x13, #28]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    ldr w1, [x13, #32]
    movz w2, #0
    cmp w1, w2
    cset w1, eq
    orr w0, w0, w1
    ldr w1, [x13, #44]
    ldr w2, [x13, #36]
    ldr w3, [x13, #40]
    orr w2, w2, w3
    movz w3, #0
    cmp w2, w3
    cset w2, eq
    and w1, w1, w2
    ldr w2, [x13, #56]
    ldr w3, [x13, #48]
    ldr w4, [x13, #52]
    orr w3, w3, w4
    movz w4, #0
    cmp w3, w4
    cset w3, eq
    and w2, w2, w3
    orr w1, w1, w2
    orr w0, w0, w1
    cbz w0, .Lskip_motion_1_else
    movz w0, #0
    str w0, [x13, #72]
    movz w0, #0
    str w0, [x13, #76]
    b .Lskip_motion_1_end
.Lskip_motion_1_else:
.Lskip_motion_1_end:
    ldr x30, [sp], #16
    ret
.Lproc_literal_plane:
    str x30, [sp, #-16]!
    ldr w0, [x13, #112]
    str w0, [x13, #120]
.Lliteral_plane_1:
    ldr w0, [x13, #120]
    cbz w0, .Lliteral_plane_1_end
    ldr w0, [x13, #112]
    str w0, [x13, #124]
.Lliteral_plane_1w_1:
    ldr w0, [x13, #124]
    cbz w0, .Lliteral_plane_1w_1_end
    ldr w0, [x13, #108]
    ldr w1, [x13, #104]
    cmp w1, w10
    b.hs .Lfailed
    ldrb w1, [x9, w1, uxtw]
    movz w14, #49664
    movk w14, #1, lsl #16
    cmp w0, w14
    b.hs .Lfailed
    strb w1, [x12, w0, uxtw]
    ldr w0, [x13, #104]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #104]
    ldr w0, [x13, #108]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #108]
    ldr w0, [x13, #124]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #124]
    b .Lliteral_plane_1w_1
.Lliteral_plane_1w_1_end:
    ldr w0, [x13, #108]
    ldr w1, [x13, #116]
    add w0, w0, w1
    ldr w1, [x13, #112]
    sub w0, w0, w1
    str w0, [x13, #108]
    ldr w0, [x13, #104]
    ldr w1, [x13, #112]
    add w0, w0, w1
    ldr w1, [x13, #112]
    sub w0, w0, w1
    str w0, [x13, #104]
    ldr w0, [x13, #120]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #120]
    b .Lliteral_plane_1
.Lliteral_plane_1_end:
    ldr x30, [sp], #16
    ret
.Lproc_predicted_plane:
    str x30, [sp, #-16]!
    ldr w0, [x13, #112]
    str w0, [x13, #120]
.Lpredicted_plane_1:
    ldr w0, [x13, #120]
    cbz w0, .Lpredicted_plane_1_end
    ldr w0, [x13, #112]
    str w0, [x13, #124]
.Lpredicted_plane_1w_1:
    ldr w0, [x13, #124]
    cbz w0, .Lpredicted_plane_1w_1_end
    ldr w0, [x13, #108]
    ldr w1, [x13, #104]
    movz w14, #49664
    movk w14, #1, lsl #16
    cbz x11, .Lfailed
    cmp w1, w14
    b.hs .Lfailed
    ldrb w1, [x11, w1, uxtw]
    movz w14, #49664
    movk w14, #1, lsl #16
    cmp w0, w14
    b.hs .Lfailed
    strb w1, [x12, w0, uxtw]
    ldr w0, [x13, #104]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #104]
    ldr w0, [x13, #108]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #108]
    ldr w0, [x13, #124]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #124]
    b .Lpredicted_plane_1w_1
.Lpredicted_plane_1w_1_end:
    ldr w0, [x13, #108]
    ldr w1, [x13, #116]
    add w0, w0, w1
    ldr w1, [x13, #112]
    sub w0, w0, w1
    str w0, [x13, #108]
    ldr w0, [x13, #104]
    ldr w1, [x13, #116]
    add w0, w0, w1
    ldr w1, [x13, #112]
    sub w0, w0, w1
    str w0, [x13, #104]
    ldr w0, [x13, #120]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #120]
    b .Lpredicted_plane_1
.Lpredicted_plane_1_end:
    ldr x30, [sp], #16
    ret
.Lproc_literal_block:
    str x30, [sp, #-16]!
    bl .Lproc_align_zero
    ldr w0, [x13, #0]
    movz w1, #3
    and w14, w1, #255
    cmp w14, #32
    lsr w1, w0, w14
    mov w14, wzr
    csel w0, w1, w14, lo
    str w0, [x13, #104]
    movz w0, #320
    str w0, [x13, #116]
    movz w0, #16
    str w0, [x13, #112]
    movz w0, #0
    ldr w1, [x13, #32]
    movz w2, #320
    mul w1, w1, w2
    ldr w2, [x13, #28]
    add w1, w1, w2
    movz w2, #16
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #108]
    bl .Lproc_literal_plane
    movz w0, #160
    str w0, [x13, #116]
    movz w0, #8
    str w0, [x13, #112]
    movz w0, #11264
    movk w0, #1, lsl #16
    ldr w1, [x13, #32]
    movz w2, #160
    mul w1, w1, w2
    ldr w2, [x13, #28]
    add w1, w1, w2
    movz w2, #8
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #108]
    bl .Lproc_literal_plane
    movz w0, #160
    str w0, [x13, #116]
    movz w0, #8
    str w0, [x13, #112]
    movz w0, #30464
    movk w0, #1, lsl #16
    ldr w1, [x13, #32]
    movz w2, #160
    mul w1, w1, w2
    ldr w2, [x13, #28]
    add w1, w1, w2
    movz w2, #8
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #108]
    bl .Lproc_literal_plane
    ldr w0, [x13, #104]
    movz w1, #8
    mul w0, w0, w1
    str w0, [x13, #0]
    ldr w0, [x13, #24]
    movz w1, #0
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #256
    str w1, [x14, w0, uxtw #2]
    ldr w0, [x13, #24]
    movz w1, #0
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #1456
    str w1, [x14, w0, uxtw #2]
    ldr w0, [x13, #24]
    movz w1, #0
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #2656
    str w1, [x14, w0, uxtw #2]
    ldr x30, [sp], #16
    ret
.Lproc_predicted_block:
    str x30, [sp, #-16]!
    ldr w0, [x13, #28]
    movz w1, #16
    mul w0, w0, w1
    ldr w1, [x13, #72]
    add w0, w0, w1
    movz w1, #0
    cmp w0, w1
    cset w0, ge
    cbz w0, .Lfailed
    ldr w0, [x13, #28]
    movz w1, #16
    mul w0, w0, w1
    ldr w1, [x13, #72]
    add w0, w0, w1
    movz w1, #304
    cmp w0, w1
    cset w0, le
    cbz w0, .Lfailed
    ldr w0, [x13, #32]
    movz w1, #16
    mul w0, w0, w1
    ldr w1, [x13, #76]
    add w0, w0, w1
    movz w1, #0
    cmp w0, w1
    cset w0, ge
    cbz w0, .Lfailed
    ldr w0, [x13, #32]
    movz w1, #16
    mul w0, w0, w1
    ldr w1, [x13, #76]
    add w0, w0, w1
    movz w1, #224
    cmp w0, w1
    cset w0, le
    cbz w0, .Lfailed
    ldr w0, [x13, #24]
    ldr w1, [x13, #72]
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #256
    str w1, [x14, w0, uxtw #2]
    ldr w0, [x13, #24]
    ldr w1, [x13, #76]
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #1456
    str w1, [x14, w0, uxtw #2]
    ldr w0, [x13, #24]
    movz w1, #1
    cmp w0, #300
    b.hs .Lfailed
    add x14, x13, #2656
    str w1, [x14, w0, uxtw #2]
    movz w0, #320
    str w0, [x13, #116]
    movz w0, #16
    str w0, [x13, #112]
    movz w0, #0
    ldr w1, [x13, #32]
    movz w2, #320
    mul w1, w1, w2
    ldr w2, [x13, #28]
    add w1, w1, w2
    movz w2, #16
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #108]
    ldr w0, [x13, #108]
    ldr w1, [x13, #72]
    movz w2, #0
    and w14, w2, #255
    cmp w14, #32
    asr w2, w1, w14
    asr w14, w1, #31
    csel w1, w2, w14, lo
    add w0, w0, w1
    ldr w1, [x13, #76]
    movz w2, #0
    and w14, w2, #255
    cmp w14, #32
    asr w2, w1, w14
    asr w14, w1, #31
    csel w1, w2, w14, lo
    movz w2, #320
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #104]
    bl .Lproc_predicted_plane
    movz w0, #160
    str w0, [x13, #116]
    movz w0, #8
    str w0, [x13, #112]
    movz w0, #11264
    movk w0, #1, lsl #16
    ldr w1, [x13, #32]
    movz w2, #160
    mul w1, w1, w2
    ldr w2, [x13, #28]
    add w1, w1, w2
    movz w2, #8
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #108]
    ldr w0, [x13, #108]
    ldr w1, [x13, #72]
    movz w2, #1
    and w14, w2, #255
    cmp w14, #32
    asr w2, w1, w14
    asr w14, w1, #31
    csel w1, w2, w14, lo
    add w0, w0, w1
    ldr w1, [x13, #76]
    movz w2, #1
    and w14, w2, #255
    cmp w14, #32
    asr w2, w1, w14
    asr w14, w1, #31
    csel w1, w2, w14, lo
    movz w2, #160
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #104]
    bl .Lproc_predicted_plane
    movz w0, #160
    str w0, [x13, #116]
    movz w0, #8
    str w0, [x13, #112]
    movz w0, #30464
    movk w0, #1, lsl #16
    ldr w1, [x13, #32]
    movz w2, #160
    mul w1, w1, w2
    ldr w2, [x13, #28]
    add w1, w1, w2
    movz w2, #8
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #108]
    ldr w0, [x13, #108]
    ldr w1, [x13, #72]
    movz w2, #1
    and w14, w2, #255
    cmp w14, #32
    asr w2, w1, w14
    asr w14, w1, #31
    csel w1, w2, w14, lo
    add w0, w0, w1
    ldr w1, [x13, #76]
    movz w2, #1
    and w14, w2, #255
    cmp w14, #32
    asr w2, w1, w14
    asr w14, w1, #31
    csel w1, w2, w14, lo
    movz w2, #160
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #104]
    bl .Lproc_predicted_plane
    ldr x30, [sp], #16
    ret
.Lproc_read_token:
    str x30, [sp, #-16]!
    ldr w0, [x13, #28]
    movz w1, #0
    cmp w0, w1
    cset w0, gt
    ldr w1, [x13, #132]
    movz w2, #0
    cmp w1, w2
    cset w1, eq
    ldr w2, [x13, #44]
    movz w3, #0
    cmp w2, w3
    cset w2, eq
    and w1, w1, w2
    and w0, w0, w1
    ldr w1, [x13, #32]
    movz w2, #0
    cmp w1, w2
    cset w1, gt
    ldr w2, [x13, #136]
    movz w3, #0
    cmp w2, w3
    cset w2, eq
    ldr w3, [x13, #56]
    movz w4, #0
    cmp w3, w4
    cset w3, eq
    and w2, w2, w3
    and w1, w1, w2
    orr w0, w0, w1
    cbz w0, .Lread_token_0_else
    movz w0, #0
    str w0, [x13, #12]
    movz w0, #6
    str w0, [x13, #8]
    bl .Lproc_collect
    ldr w0, [x13, #12]
    str w0, [x13, #140]
    b .Lread_token_0_end
.Lread_token_0_else:
    bl .Lproc_read_bit
    ldr w0, [x13, #4]
    cbz w0, .Lread_token_0b_1_else
    movz w0, #3
    str w0, [x13, #140]
    b .Lread_token_0b_1_end
.Lread_token_0b_1_else:
    bl .Lproc_read_bit
    ldr w0, [x13, #4]
    cbz w0, .Lread_token_0b_1b_1_else
    movz w0, #1
    str w0, [x13, #140]
    b .Lread_token_0b_1b_1_end
.Lread_token_0b_1b_1_else:
    movz w0, #0
    str w0, [x13, #12]
    movz w0, #4
    str w0, [x13, #8]
    bl .Lproc_collect
    ldr w0, [x13, #12]
    movz w1, #5
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    movz w0, #0
    str w0, [x13, #140]
.Lread_token_0b_1b_1_end:
.Lread_token_0b_1_end:
.Lread_token_0_end:
    ldr x30, [sp], #16
    ret
.Lproc_read_level:
    str x30, [sp, #-16]!
    ldr w0, [x13, #140]
    movz w1, #1
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lread_level_0_else
    bl .Lproc_read_bit
    movz w0, #1
    ldr w1, [x13, #4]
    movz w2, #2
    mul w1, w1, w2
    sub w0, w0, w1
    str w0, [x13, #144]
    b .Lread_level_0_end
.Lread_level_0_else:
    ldr w0, [x13, #140]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_unary
    ldr w0, [x13, #16]
    movz w1, #14
    cmp w0, w1
    cset w0, lt
    cbz w0, .Lfailed
    movz w0, #2
    ldr w1, [x13, #16]
    movz w2, #1
    and w14, w2, #255
    cmp w14, #32
    lsr w2, w1, w14
    mov w14, wzr
    csel w1, w2, w14, lo
    add w0, w0, w1
    str w0, [x13, #144]
    ldr w0, [x13, #16]
    movz w1, #1
    and w0, w0, w1
    cbz w0, .Lread_level_0b_4_else
    movz w0, #0
    ldr w1, [x13, #144]
    sub w0, w0, w1
    str w0, [x13, #144]
    b .Lread_level_0b_4_end
.Lread_level_0b_4_else:
.Lread_level_0b_4_end:
.Lread_level_0_end:
    bl .Lproc_read_bit
    ldr w0, [x13, #4]
    movz w1, #1
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    ldr x30, [sp], #16
    ret
.Lproc_add_dc:
    str x30, [sp, #-16]!
    ldr w0, [x13, #100]
    ldr w1, [x13, #136]
    movz w2, #1280
    mul w1, w1, w2
    add w0, w0, w1
    ldr w1, [x13, #132]
    movz w2, #4
    mul w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #152]
    movz w0, #4
    str w0, [x13, #120]
.Ladd_dc_2:
    ldr w0, [x13, #120]
    cbz w0, .Ladd_dc_2_end
    movz w0, #4
    str w0, [x13, #124]
.Ladd_dc_2w_1:
    ldr w0, [x13, #124]
    cbz w0, .Ladd_dc_2w_1_end
    ldr w0, [x13, #152]
    movz w14, #49664
    movk w14, #1, lsl #16
    cmp w0, w14
    b.hs .Lfailed
    ldrb w0, [x12, w0, uxtw]
    ldr w1, [x13, #144]
    add w0, w0, w1
    str w0, [x13, #148]
    ldr w0, [x13, #148]
    movz w1, #0
    cmp w0, w1
    cset w0, lt
    cbz w0, .Ladd_dc_2w_1w_1_else
    movz w0, #0
    str w0, [x13, #148]
    b .Ladd_dc_2w_1w_1_end
.Ladd_dc_2w_1w_1_else:
.Ladd_dc_2w_1w_1_end:
    ldr w0, [x13, #148]
    movz w1, #255
    cmp w0, w1
    cset w0, gt
    cbz w0, .Ladd_dc_2w_1w_2_else
    movz w0, #255
    str w0, [x13, #148]
    b .Ladd_dc_2w_1w_2_end
.Ladd_dc_2w_1w_2_else:
.Ladd_dc_2w_1w_2_end:
    ldr w0, [x13, #152]
    ldr w1, [x13, #148]
    movz w14, #49664
    movk w14, #1, lsl #16
    cmp w0, w14
    b.hs .Lfailed
    strb w1, [x12, w0, uxtw]
    ldr w0, [x13, #152]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #152]
    ldr w0, [x13, #124]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #124]
    b .Ladd_dc_2w_1
.Ladd_dc_2w_1_end:
    ldr w0, [x13, #152]
    movz w1, #316
    add w0, w0, w1
    str w0, [x13, #152]
    ldr w0, [x13, #120]
    movz w1, #1
    sub w0, w0, w1
    str w0, [x13, #120]
    b .Ladd_dc_2
.Ladd_dc_2_end:
    ldr x30, [sp], #16
    ret
.Lproc_residual:
    str x30, [sp, #-16]!
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    ldr w0, [x13, #32]
    movz w1, #320
    mul w0, w0, w1
    ldr w1, [x13, #28]
    add w0, w0, w1
    movz w1, #16
    mul w0, w0, w1
    str w0, [x13, #100]
    movz w0, #0
    str w0, [x13, #128]
.Lresidual_4:
    ldr w0, [x13, #128]
    movz w1, #16
    cmp w0, w1
    cset w0, lt
    cbz w0, .Lresidual_4_end
    ldr w0, [x13, #128]
    movz w1, #1
    and w14, w1, #255
    cmp w14, #32
    lsr w1, w0, w14
    mov w14, wzr
    csel w0, w1, w14, lo
    movz w1, #2
    and w0, w0, w1
    ldr w1, [x13, #128]
    movz w2, #1
    and w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #132]
    ldr w0, [x13, #128]
    movz w1, #2
    and w14, w1, #255
    cmp w14, #32
    lsr w1, w0, w14
    mov w14, wzr
    csel w0, w1, w14, lo
    movz w1, #2
    and w0, w0, w1
    ldr w1, [x13, #128]
    movz w2, #1
    and w14, w2, #255
    cmp w14, #32
    lsr w2, w1, w14
    mov w14, wzr
    csel w1, w2, w14, lo
    movz w2, #1
    and w1, w1, w2
    add w0, w0, w1
    str w0, [x13, #136]
    bl .Lproc_read_token
    ldr w0, [x13, #140]
    movz w1, #3
    cmp w0, w1
    cset w0, ne
    cbz w0, .Lresidual_4w_3_else
    bl .Lproc_read_level
    bl .Lproc_add_dc
    b .Lresidual_4w_3_end
.Lresidual_4w_3_else:
.Lresidual_4w_3_end:
    ldr w0, [x13, #128]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #128]
    b .Lresidual_4
.Lresidual_4_end:
    ldr x30, [sp], #16
    ret
.Lproc_inter_block:
    str x30, [sp, #-16]!
    bl .Lproc_predict_motion
    bl .Lproc_signed_code
    ldr w0, [x13, #12]
    movz w1, #7
    and w0, w0, w1
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    ldr w0, [x13, #72]
    ldr w1, [x13, #12]
    movz w2, #2
    and w14, w2, #255
    cmp w14, #32
    asr w2, w1, w14
    asr w14, w1, #31
    csel w1, w2, w14, lo
    add w0, w0, w1
    str w0, [x13, #72]
    bl .Lproc_signed_code
    ldr w0, [x13, #12]
    movz w1, #7
    and w0, w0, w1
    movz w1, #0
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    ldr w0, [x13, #76]
    ldr w1, [x13, #12]
    movz w2, #2
    and w14, w2, #255
    cmp w14, #32
    asr w2, w1, w14
    asr w14, w1, #31
    csel w1, w2, w14, lo
    add w0, w0, w1
    str w0, [x13, #76]
    bl .Lproc_predicted_block
    bl .Lproc_unsigned_code
    ldr w0, [x13, #12]
    cbz w0, .Linter_block_9_else
    ldr w0, [x13, #12]
    movz w1, #11
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lfailed
    bl .Lproc_residual
    b .Linter_block_9_end
.Linter_block_9_else:
.Linter_block_9_end:
    ldr x30, [sp], #16
    ret
.Lproc_move_forward:
    str x30, [sp, #-16]!
    ldr w0, [x13, #24]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #24]
    ldr w0, [x13, #28]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #28]
    ldr w0, [x13, #28]
    movz w1, #20
    cmp w0, w1
    cset w0, eq
    cbz w0, .Lmove_forward_2_else
    movz w0, #0
    str w0, [x13, #28]
    ldr w0, [x13, #32]
    movz w1, #1
    add w0, w0, w1
    str w0, [x13, #32]
    b .Lmove_forward_2_end
.Lmove_forward_2_else:
.Lmove_forward_2_end:
    ldr x30, [sp], #16
    ret
.size decode_picture, .-decode_picture
.section .note.GNU-stack,"",%progbits
