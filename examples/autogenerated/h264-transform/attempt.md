# H.264 inverse transform and reconstruction

## Purpose and intended behavior

Turn an already scaled 4×4 transform block and an 8-bit prediction into both
signed residual samples and reconstructed pixels before deblocking. Compare the
residual separately, since clipping can hide an incorrect answer.

## Type-system sketch

### Values and signatures

* A block contains 16 signed 16-bit scaled coefficients in raster order.
  A position has a row and column in 0…3. A prediction contains 16 luma bytes.
* A line maps four signed inputs and an output position to one wide signed
  sample. Apply it to the rows, then to the columns. Keep signed intermediate
  values. Round only after the second pass.
* Residual at (row, column) returns a signed value. Reconstruction takes a
  prediction and a residual and returns a clipped luma sample.

### Actions, laws and errors

Only the stream action reads and writes. The input is immutable within a
block. Zero coefficients preserve prediction. An isolated DC coefficient
produces a uniform residual. Negative odd values must round toward minus
infinity during halving. Changing the pass order can change a pixel.
Reject a partial record, an invalid index or a result outside its wire type.

### Runtime and backend boundary

The existing frame action accepts two three-argument callbacks and reads
unsigned edge-extended samples. Here we need exact signed indexed loads and
two two-argument callbacks. Reuse the checked scalar lowerer, runtime guards,
direct instruction encoder and ELF writer. Keep the mathematics in Idriç.
The external decoder is only an independent source of expected values.

## Idriç attempt and result

**PASS on Linux x86-64.** [H264Transform.idric](H264Transform.idric) typechecked
with [Idriç e9262d6](https://github.com/isomorphisms/Idric/commit/e9262d6d39fe7ffe3171781d8c34afd52e9a7817).
The original [frame backend](https://github.com/fuego-ironworks/idric-x86-aggressive-backend/commit/aa5d641f5fa6b5848a855d80b88f1a393dfc0692)
rejected the checked artifact at `frame_foreign_contract` because its only
indexed read was `idric:luma_at_edge`. A coefficient is signed and an invalid
index must be rejected. Clamping to a picture edge would hide a bad index.

The new `idric:read_i16_4x4` loads an indexed signed halfword. The generic
`idric:map_i16_u8_4x4` action traverses 16 positions, invokes a checked
map callback on each row and column and invokes a second callback on a
prediction byte and the mapped result. This reuses the two static callbacks,
checked scalar operations, overflow guards, transfer loop and direct ELF
writer. There is no codec arithmetic in the runtime. [BlockControl.idric](BlockControl.idric)
uses that same action to transpose a matrix and subtract, and checks invalid
indices and output ranges. No C generation or fallback.

The algorithm follows H.264 (02/2016) §8.5.12.2 for an ordinary 4×4 block
with bypass disabled. Each signed right shift implements floor division.
For a sole input of 63 at (1,1), the residual is +1 at (2,3) and 0 at (3,2).
Reversing the passes exchanges those samples. A DC of −33 gives −1 everywhere,
while −32 gives zero. These distinguish order, sign and half-step rounding.

### Wire format

A single ELF accepts any number of records on stdin. All arrays are raster
order, little-endian with no padding. EOF is valid between records. A failed
record exits 1 without emitting it. Earlier complete responses remain valid.

| Record | Offsets | Meaning |
| --- | --- | --- |
| Input | 0…31 then 32…47 | 16 signed i16 scaled coefficients, 16 unsigned prediction bytes |
| Output | 0…63 then 64…79 | 16 signed i32 residuals, 16 unsigned reconstructed bytes |

### A pixel in the generated instructions

The first 720p luma block starts with (−2080, 1352, 0, −416). The four
rows produce −936, 72, 0 and 32 in column zero. The vertical result at
row zero is −936 + 72 + 16 = −848. The rounded signed result is
(−848 + 32) >> 6 = −13. Add the DC prediction of 128 to get **115**.

Addresses below are hexadecimal offsets from 0x401000. The values come
from a separate QEMU single-instruction trace of the same x86-64 ELF.

| Offset | Instruction | Meaning |
| --- | --- | --- |
| 008f | `movsx rax,word [rbp+2*rax]` | Check both indices against 3, use 4×row + column, sign-extend 16 bits to 64. |
| 0511 | `sub rsp,120` | Position in rdi, four signed inputs in rsi, rdx, rcx, r8. Stack homes start at rsp+0, +8, +16, +24 and +32. |
| 0550, 0571 | `add`, `sub` on rax and r11 | Signed 64-bit sums and differences, each guarded by jo. |
| 05ab, 0600 | `sar rax,cl` | Halve both odd-frequency inputs with sign extension. |
| 02ba | `sar rax,cl` | rax = 0xfffffffffffffcd0 (−816), cl = 6, result = 0xfffffffffffffff3 (−13). |
| 0037, 003c | `mov [rbp+4*r12+48],eax`, `movzx edi,byte [rbp+r12+32]` | Store checked residual and widen the predictor. |
| 02ec, 0053 | `add rax,r11`, then after clipping `mov [rbp+r12+112],al` | The first output byte is 0x73. |

rbp anchors a 128-byte allocation. The first 48 bytes are the immutable input,
then 64 residual bytes and 16 output pixels. A signed 16-bit input has
magnitude at most 32,768. Each line has absolute row sum 3½ before integer
rounding. Bounding each half by the ceiling of half the maximum gives
114,688 after pass one and 401,408 after pass two. Even after adding 32
these fit in a signed 32-bit word. The scalar x86-64 path actually uses Int
in 64-bit registers. The wide stress tests include out-of-profile inputs.
They check this widened implementation only.

### Replay

Use the [Ithon checkout](https://github.com/dilapidated-shed/ithon/commit/74ab6d6044b07b76a910978437a34a6b5ac6acda)
and bootstrapped Idriç above. Run `make -C /absolute/backend h264-transform`
with `IDRIC_REPO` and `ITHON` set to the absolute compiler checkout and
Ithon launcher respectively. The Ithon host needs lzma. The target reads
the source twice via `_/edric --emit-one-step`, compares handoffs, listings
and ELF bytes, checks objdump and runs both native programs. Under
`build/checked-x86/H264Transform`, `corpus.in` and `corpus.out` are the
clip records. The two `stress` files have the same format. The compiler
handoff SHA-256 was `9571ebcf01942fc67e33d952d8c2fab5696f69f7dcb4f7c1536f3faed5752c4d`.
The directly emitted 5,973-byte ELF had SHA-256
`5c11179f079c5d2b22ffe54121dc0d0751de5e0b0d53c0a5b5872b8f4ec70a0b`.

* [replay.pi](replay.pi) verifies the four uncompressed TSV digests before
  comparing bytes. The two MP4 assets came from the
  [native playback experiment](https://github.com/isomorphisms/android-NDK/commit/31b7a97abb097d291c7ca23c6f985f0cc35acdcc).
  Their SHA-256 values in 720p, 1080p order are
  `06e3dd90b2042015410c856b41d7c3784424c6896a00304da50f7b88e1fb6ca3`
  and `8bff9e232e3e9ca19a97a252f4e5d9afbe6983281ddf736ae259321cceadd6de`.
* The transform rows record frame, x, y, 16 scaled coefficients, prediction
  and reconstruction from [OpenH264 2.6.0](https://github.com/cisco/openh264/blob/v2.6.0/codec/decoder/core/src/decode_mb_aux.cpp#L42-L77).
  Only visible luma calls are included. All returned pixels were strictly
  inside (0,255), so subtraction recovers their exact signed residuals.
  All 5,282 + 11,194 calls matched, including 1,229 distinct input pairs.
* The luma rows record frame, x, y, reference frame, two absolute source
  coordinates in quarter units, a 9×9 reference window and 16 predictor
  bytes. The window starts two pixels above and left of the integer source.
  The test repositions each window and destination together, preserving the
  signed displacement. It checks the first 4×4 of each generated 16×16
  prediction. All 4,300 visible fractional tiles matched. For 20 positions
  with transform calls the actual generated bytes become the predictor.
  Eighteen had nonzero residuals. The clips contain only axial fractions.
  The [separate FFmpeg test](../h264-luma/attempt.md) includes diagonal phases.
* [stress.pi](stress.pi) uses an independent matrix expansion for 4,402
  blocks. The optional `h264-inspect` target checks the 2,303 blocks bounded
  by ±640 against the pinned scalar OpenH264 routine, using both a neutral
  prediction to recover residuals and the actual predictors to test clipping.
  It also runs [trace_block.pi](trace_block.pi) with QEMU 10.0.13.
  Override `OPENH264` and `QEMU_X86` with absolute filenames as needed.
* In a separate source mutation changing the final bias from 32 to 31,
  29,834 pixels in 3,309 captured luma blocks failed. All 47 lengths of
  truncated trailing records were rejected in the normal run.

## Idriç language work exposed

One first-block run under QEMU counted 11,222 guest instructions including
the stream loop and EOF. The 16 coefficients were read **256 times**.
The generated code also made 2,640 explicit stack loads, 2,208 explicit
stack stores and 176 arithmetic right shifts. These are dynamic instruction
counts for this block. They give no playback rate.

A position callback returns only one scalar. Each output consequently
recomputes four horizontal results. Add a checked four-result line operation
and a shared 4×4 signed temporary. Require exactly 16 signed input loads
and eight line evaluations per block while preserving both output arrays on
the full corpus. The present implementation still relies on the caller for
inverse scaling, prediction selection, bitstream syntax and deblocking.
