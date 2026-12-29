# AArch64 scalar H.264 transform experiment

## Purpose and type sketch

Reuse the checked ARM numerical leaves for a 4×4 inverse transform and
prediction addition. The first four functions each map four Int32 values
to one Int32 output. A fifth maps the second-pass value to a residual,
and the last maps a prediction and a residual to saturated luma. The
source, input bounds, row/column order and reference are shared with the
ARMv7 test. This checkout needs no second copy of any formula.

The A64 selector consumes the same in-memory checked IR before Thumb
emission. Accept only up to four Word32 inputs and one Word32 output.
Check every stack home and keep SP 16-byte aligned on AArch64. Reject
pointer, float, packed, unsupported arithmetic and dynamic shift cases.
Only the independent Linux test caller performs memory routing and I/O.

## Build and replay

The starting [A64 branch](https://github.com/fuego-ironworks/idric-x86-aggressive-backend/commit/7c734b8aeef28c5929a3299fbc37d8ddd3636780)
held only a README. The [new selector](../../../src/Main.idr) registers
`--cg a64` with the Idriç driver. Its input is the list of numerical
leaves returned by `checked_numerical_leaves` in the matching native ARM
patch. This experiment intentionally shares the `arm-thumb:` export tags,
source signature checks and four-word maximum. The resulting A64 program
has its own instruction selection, stack alignment and Linux syscall ABI.

Use both patched checkouts. The companion ARM commit is
`77c3667c4c9e74c845e3584a14a5ec67ba222db3`. Use the same PATH,
IDRIS2_PATH and IDRIS2_PREFIX as in its transform attempt. The make
target prepends the ARM checkout's `build/ttc` to IDRIS2_PATH when
building the A64 driver. Build the drivers sequentially on hosts with
limited memory. Supply absolute paths for `ARM_REPO`
(patched native ARM), `IDRIC` (Idriç 0e8cfdd1106ebdeffd01b6c519880ea3afc7dc35
with matching installed libraries and compiler API), `ARM_CLANG` (Clang
beside llvm-objcopy, llvm-objdump and LLD) and `QEMU_A64` (qemu-aarch64).
Run `make -C /absolute/a64 transform-test` with those make variables.
The shared test compiles the Idriç program twice and compares assembly,
assembles a relocatable Android object, then separately links a freestanding
Linux test caller. `transform-replay` also requires `TRANSFORM_CASES` pointing
to the reference directory described in the ARM attempt.

## Local observations

Clang 19.1.7 targeting aarch64-linux-android21 produced an ELF64 AArch64
object without undefined symbols. In `inverse_first`, the high coefficient
arrives in w3 and is spilled at SP+12. The selector reloads w0 and emits
`13017c00` (asr w0, w0, #1). Arithmetic uses 32-bit registers. The four
projections each allocate 48 bytes, normalization 32 and reconstruction 80.
SP remains 16-byte aligned throughout.

QEMU 10.0.13 with Cortex-A53 executed the Linux binary. The 12 small
records, 16,476 OpenH264 calls and 4,402 matrix cases matched byte for
byte. Replacing ASR by LSR yielded a different 960-byte result. The
driver refused an otherwise valid Bits32 product without emitting a file.

| File in build/exec | SHA-256 |
| --- | --- |
| h264-transform.a64.S | `031ebd3b56d79845809ea6d520a6c648f6b16a48493e2490d305dde1c4e533f5` |
| h264-transform.o | `35b6c6d59da509adfb0dc3a984a0b6e8a6e789ca0025db1f9972cf9fa937032c` |
| h264-transform-test | `5c76c0cbf480bc2a084ba754858e065a277c79f14456e1b373337509918802be` |

## First remaining capability

The test caller must still move coefficients and pixels in and out of the
leaves. A typed input buffer needs a 64-bit address kept distinct from its
16-bit elements. Test the first and last valid elements, a one-element-short
input and addresses above 4 GiB before accepting that extension. No Android
execution, physical device, playback rate or other codec path was measured.
