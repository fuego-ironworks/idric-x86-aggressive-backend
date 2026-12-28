# Runtime luma blocks and integer motion search

## Type-system sketch

One immutable 8-bit luma plane has visible width and height, a byte stride
and exactly height × stride bytes. A request names a full 16×16 destination
in that picture. A known signed quarter-sample displacement requests prediction.
A search radius and current 16×16 block request motion estimation.

* Read a reference sample at signed row and column, extending the nearest
  visible edge. Padding must never affect the answer.
* Predict a fractional sample from row, column and a phase in 1…15.
  Integer prediction copies bytes. The signed six-tap and normalization
  functions are shared with H264Luma.
* Rank each candidate by its sum of absolute differences (0…65,280),
  then prefer zero motion. Retain the first candidate in raster order on ties.
* The IO action owns storage, exact transfers, bounds checks, traversal,
  whole-pixel copies and the packed byte reduction. Invalid input fails.
  The callbacks consume immutable data and return integers. They perform no IO.

The existing closed scalar proof has no runtime inputs or indexed loads.
Use a restricted frame operation with static Idriç callbacks, direct Linux
x86-64 encoding and checked runtime bounds. Test the same ELF with different
planes, pitches, fractional displacements and target blocks.

## Control program

[FrameControl.idric](FrameControl.idric) deliberately replaces both callbacks.
Its first phase adds one to a reference byte and its tie policy takes the first
candidate. It also requests an invalid shift, a signed overflow and an
out-of-byte result in separate phases. Each must stop before writing a block.
These controls distinguish executing the supplied callbacks from a fixed
implementation of the example.

## Running the example

From the backend root with the [compiler and Ithon](../../../README.md#run-the-checked-examples)
available, run `make h264-motion`. The executable is
`build/checked-x86/H264Motion/H264Motion.elf`. It reads a binary stream on
stdin and emits one result per request on stdout. All numbers use signed
32-bit little-endian words. The plane and blocks contain unsigned bytes.

| Record | Fields, in order |
| --- | --- |
| Frame, once | width, height, stride, then height × stride bytes of luma |
| Predict | x, y, dx, dy, −1 |
| Estimate | x, y, 0, 0, radius, then 256 current luma bytes |
| Response | dx, dy, SAD, then 256 predicted luma bytes |

Width and height are 16…4096. Stride is width…8192 bytes. Positions are
zero-based pixel coordinates. Both the input and output blocks use raster
order with no padding. Displacements are signed quarter-pixels in
−32768…32767, pointing from the destination to its source in the reference.
A prediction returns SAD −1. A search compares only complete visible blocks
in the inclusive square of radius 0…32 **whole pixels** around (x, y).
The raw SAD is returned separately from the tie-breaking rank.

For example, request (5, 4, 0, 0, 4) with a block cut from (1, 7).
The test gets (−16, 12, 0) and the original block. Requesting
(5, 4, −16, 12, −1) reproduces those bytes with no search. A displacement
of −1 quarter-pixel instead uses the previous pixel and phase 3.
Close stdin between queries to finish. A partial record or invalid range
exits 1 without supplying an answer for that record.

## From source to registers

[H264Motion.idric](H264Motion.idric) passes two functions to a frame action.
The closed baseline stops at `under_application` on the first callback.
[frame_callbacks.pi](../../../backend/frame_callbacks.pi) accepts a pair of
noncapturing three-argument functions from the checked one-step form.
It validates the foreign signatures, bindings and reachable calls before
writing the ELF. The original scalar lowerer emits the callback bodies.
Runtime guards reject signed overflow, excessive shift counts and nonbyte
outputs. The original closed-program proof is unchanged.

[luma_blocks.pi](../../../backend/luma_blocks.pi) emits Linux x86-64
instructions directly. The program allocates one frame with `mmap` and
reuses it for all requests. Integer copies use `movdqu` when all 16 bytes
are visible. At edges, samples clamp before indexing. Fractional filtering
uses the checked scalar functions from [H264Luma.idric](H264Luma.idric).

For each search candidate, `xmm0` holds 16 reference bytes and `xmm1`
holds one row from the current block. `66 0f f6 c1` (`psadbw xmm0,xmm1`)
produces the two sums for columns 0…7 and 8…15. `paddq` adds them into
`xmm2` for 16 rows. Shifting a copy right by eight bytes and adding reduces
both lanes. The cost goes to `edi`, signed row and column offsets to `rsi`
and `rdx`, and the Idriç ranking function returns its key in `rax`.
An all-white block compared with black must yield 65,280.

## Evidence and limits

Local Linux x86-64, [Idriç e9262d6](https://github.com/isomorphisms/Idric/commit/e9262d6d39fe7ffe3171781d8c34afd52e9a7817),
[Ithon 74ab6d6](https://github.com/dilapidated-shed/ithon/commit/74ab6d6044b07b76a910978437a34a6b5ac6acda).
The handoffs, listings and ELF images reproduced byte for byte.
[Native tests](runtime_test.pi) checked 4,096 bytes against the
[decoder reference](attempt.md) and another 4,096 after rotating the
picture 180° and negating the vectors. A 1280×720 plane with 1,344-byte
stride recovered (+32, −32) pixels with zero error. Smaller searches
also matched independent exhaustive comparisons. In separate local negative
controls, dropping the second SIMD lane and changing the horizontal signed
shift to a logical shift both caused byte mismatches.

The action is specialized to one reference plane and 16×16 blocks.
A general read-only plane type with explicit stride and indexed reads would
let other Idriç programs use the same storage independently of this action.
The acceptance test for that extension should reproduce the edge behavior
with two distinct strides without using the luma-specific foreign read.

This is motion compensation for known vectors and an integer-pixel estimator.
No fractional search, bitstream parsing, chroma, reconstruction, display,
ARM execution or playback rate is claimed.
