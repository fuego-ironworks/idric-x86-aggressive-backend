# H.264 fractional luma prediction on x86-64

**PASS** on x86-64 Linux. The directly emitted ELF produced the same 4,096
luma bytes as the 16 decoded P pictures.

## Purpose and intended behavior

Predict every luma position on the quarter-sample grid in an 8-bit reference
picture. Compare a whole 16×16 block, including all edges, with the P picture
of each of 16 two-picture H.264 streams. Each motion-vector component ranges
from zero through three in quarter-sample units. There is no residual.

The reference is [ITU-T H.264 (08/2024)](https://www.itu.int/rec/T-REC-H.264-202408-I/en),
§8.4.2.2.1, equations 8-239 through 8-261 and Table 8-12.

## One pixel in registers

At column 5, row 0, a rightward half-sample step asks for the brightness
between 4 and 248. The six surrounding samples enter `six_tap` in this order.

| Register | rdi | rsi | rdx | rcx | r8 | r9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sample | 4 | 255 | 4 | 248 | 235 | 9 |
| Weight | 1 | −5 | 20 | 20 | −5 | 1 |

The scalar backend spills these registers to stack slots. It reloads the pairs
into `rax` and `r11`, adds each pair, and uses two `imul` instructions.
The signed result is `13 − 5 × 490 + 20 × 252 = 2603`. The caller adds
16, then shifts 2619 right by five with `48 d3 f8` (`sar rax, cl`).
That gives 81. Rounding the adjacent averages upward gives 43 and 165.
The first four output bytes for this pixel are therefore 4, 43, 81, 165.

At column 6, row 4, the diagonal case catches a tempting mistake. The six
unrounded row sums are 2856, −935, −2382, 2603, −443 and 8083. A second
six-tap pass gives 22249. Adding 512 and shifting by ten gives **22**.
Normalizing and clipping each row first gives **61**.

## Type-system sketch

### Values and domains

Luma is an integer from 0 through 255. A horizontal window has six taps at
offsets −2 through +3, with nearest-edge extension before filtering. A signed
weighted sum can range from −2550 through 10710. A second pass over raw sums
fits inside −214200 through 475320. The current checked backend
supports Int and up to six scalar arguments. Use semantic aliases and maintain
the input bounds at the fixture boundary. Aliases alone cannot prove the bounds.

### Types and signatures

* The six-tap filter takes six signed values in spatial order. The signed
  result retains five additional fractional bits per pass.
* Axial and diagonal normalization take a one-pass or two-pass sum respectively
  and return a clipped luma sample.
* The quarter-sample operation averages two specified neighbors, rounding up.
* The fixture maps row and column to a luma sample in a known reference picture.

### Actions and effects

Only the fixture writes bytes. For each position in raster order, write its
4×4 grid in raster order. The target has a direct one-byte
output convention for checked putChar. These bytes are a test observation.

### Laws, invariants and errors

Constant windows preserve brightness. Reversing the taps preserves the
half-sample and swaps the axial quarter-samples. For a diagonal half-sample
both passes precede rounding and clipping. Signed shifts must retain the sign.
Require proof that each reachable count is in the range 0 through 63.

### Runtime and backend boundary

The compiler's checked one-step handoff exposes `%op shr Int`. The backend
checks the count because x86 silently masks it to six bits. Each function's
parsed body is shared across invocations. Its argument values, range checks
and machine execution remain specific to each call.

## Idriç attempt

Source [H264Luma.idric](H264Luma.idric) was checked with
[Idriç e9262d6](https://github.com/isomorphisms/Idric/commit/e9262d6d39fe7ffe3171781d8c34afd52e9a7817).
The [compiler archive](https://github.com/isomorphisms/Idric/actions/runs/52180319801/artifacts/18003204388)
from that revision passed its material check. The existing Python scalar
backend and test harness remain part of the host implementation.

From the backend checkout, `make h264-luma IDRIC_REPO=/absolute/path/to/Idric`
uses the normal bootstrapped compiler. It invokes `_/edric --emit-one-step`
twice, verifies the compiler revision and source digest, and compares the
handoffs, instruction listings and ELF images. Inspect `H264Luma.execution`
and `objdump.txt` under `build/checked-x86/H264Luma/`.

The optional `make h264-reference ITHON=/absolute/path/to/ithon` runs
[reference.pi](reference.pi) with [Ithon 74ab6d6](https://github.com/dilapidated-shed/ithon/commit/74ab6d6044b07b76a910978437a34a6b5ac6acda)
and FFmpeg (tested with 7.1.6). It constructs 16 Annex B streams with an
I_PCM reference picture followed by one P_L0_16x16 partition. It verifies
the reference luma, extracts the decoded prediction and compares it with
[expected.hex](expected.hex). Only this regeneration step needs a decoder.

Byte order is row, column, vertical offset, horizontal offset, fastest last.
Each line of hex covers four successive source pixels. The SHA-256 of the
decoded 4,096 bytes is
`9df09e724d6ae66fccb194d9c8708ca7c274506c6c0ad557166a183281728835`.

## Result or failure

The old scalar route rejected `shr Int`. A second boundary is reproducible by
removing the single `%inline` on `write_predictions` and leaving the rest of
the file unchanged. The compiler then captures eight values in a partially
applied IO action, rejected as `under_application`. Inlining that action
keeps the shared sums in local bindings. The general closure limitation remains.

The accepted build exited 0 with empty stderr. Two independent negative checks
ran on local copies. Premature row normalization changed 875 bytes, including
the diagonal example above. Changing the four arithmetic shifts in the ELF
to logical shifts changed 927 bytes. Both failed the reference comparison.

## Fallback

None.

## Idriç language work exposed

The [runtime program](runtime.md) exercises indexed reference-picture
storage and varies the plane and stride without recompiling. Its frame
action is specific to luma blocks. General arrays remain separate work.

## Evidence boundary

The target here is scalar prediction from known samples. The bitstream parser,
motion-vector decoding, residuals and deblocking are outside this program.
