# Tracing a decoded block back to the playback clips

These are 8-bit Y samples. Frames, byte offsets and pixel coordinates start at
zero. The [clip recipe](https://github.com/isomorphisms/android-NDK/blob/31b7a97abb097d291c7ca23c6f985f0cc35acdcc/native/video/Makefile)
can produce different compressed bytes with other encoder builds. The offsets
below are specific to these SHA-256 digests.

| Input | SHA-256 |
| --- | --- |
| H264-armeabi-v7a.apk | `6ace7fce51d3bf6b87ebb1b45dc59bc05bf442786943dc52665fbfb7239bd4cc` |
| assets/720.mp4 | `06e3dd90b2042015410c856b41d7c3784424c6896a00304da50f7b88e1fb6ca3` |
| assets/1080.mp4 | `8bff9e232e3e9ca19a97a252f4e5d9afbe6983281ddf736ae259321cceadd6de` |

## First IDR block, both resolutions

Read 19 bytes from offset 2223 (720) or 2225 (1080). Both give
`65 88 84 fc 42 23 84 3f 0d 40 0e 85 9d c1 c4 30 26 1b 6a`.
This is a single distinct test input. The following manual CAVLC trace uses
MSB-first bit numbers including the NAL header. No emulation-prevention byte
falls in this interval. Compare the [CAVLC tables](https://ffmpeg.org/doxygen/7.1/h264__cavlc_8c_source.html)
and [coded block pattern mappings](https://ffmpeg.org/doxygen/7.1/h264data_8c_source.html).

| Inclusive bits | Reading |
| --- | --- |
| 0–27 | IDR header, initial luma QP = 26 − 8 + 0 = 18 |
| 28 | `1` selects I_NxN, 4×4 here |
| 29–62 | 16 intra mode flags and optional mode fields. The first flag is 1. Neither neighbour is available, so the first 4×4 predictor is DC 128. |
| 63–73 | chroma mode 0, pattern code 25 maps to 35, QP change 0 |
| 74–87 | `00000000001110` at nC = 0 gives nine nonzero coefficients with one trailing one |
| 88–134 | `1 00001 0110 0111 0111 00000111 0001000 011000 00010011` gives −1, 4, 4, −4, −4, −12, 13, 13, −26 in reverse scan order |
| 135–151 | `00001` gives seven zeros, then `101 10 11 01 01 0` gives runs 2, 1, 0, 2, 1, 1. The remaining runs are zero. |

The nonzero scan indices in that order are 15, 12, 10, 9, 6, 4, 2, 1, 0.
At QP 18 multiply each level by 8 times 10, 13 or 16 according as zero,
one or two of its row and column indices are odd.

| Quantized row | Inverse-scaled row for the kernel | FFmpeg before deblocking |
| --- | --- | --- |
| −26, 13, 0, −4 | −2080, 1352, 0, −416 | 115, 113, 113, 112 |
| 13, −12, 0, 4 | 1352, −1536, 0, 512 | 113, 114, 112, 112 |
| 0, 0, 0, 0 | 0, 0, 0, 0 | 113, 112, 45, 44 |
| −4, 4, 0, −1 | −416, 512, 0, −128 | 112, 112, 44, 43 |

## Two asymmetric inter blocks

Both P slices start with a skip run, then a P_L0_16x16 macroblock with zero
motion difference and a zero predictor vector. In both, the first coded
4×4 luma block starts with `000000111` (three levels, no trailing ones).
Bits 100–106 are `0100 000` (four zeros, all four before the last level in
scan order). The occupied scan indices are 0, 1, 6. Only the first row of
each 4×4 coefficient block is nonzero.

| Field | 720p frame 3 at (0,240) | 1080p frame 2 at (0,360) |
| --- | --- | --- |
| NAL byte offset in MP4 | 10011 | 19008 |
| Skip run from bit 26 | 1200 | 2640 |
| Pattern code → pattern | 21 → 37 | 26 → 36 |
| QP | 18 + 8 = 26 | 18 + 11 = 29 |
| First coeff_token bit | 68 | 70 |
| Level fields through bit 99 | `0000001 000000111 0001011` | `001 00000000011 0000111` |
| Reverse levels | 5, −14, −14 | 3, −10, −10 |
| Inverse-scaled first row | −2912, −3584, 0, 1280 | −2880, −3680, 0, 1104 |
| Previous Y throughout block | 207 | 206 |
| Reconstructed Y, each row before filtering | 116, 114, 210, 208 | 112, 115, 207, 210 |

For these three cases FFmpeg 7.1.6 decoded the input with `-skip_loop_filter all`
before `-i`, selecting the desired frame with
`-vf "select=eq(n\,N),extractplanes=y,crop=4:4:X:Y" -frames:v 1 -f rawvideo -`.
The two inter predictors are identical with and without deblocking the previous
frame. In general, disabling the filter changes subsequent predictors.

## Fractional motion and a nonzero residual on the same 4×4

Use normal deblocking to recover the reference pictures. FFmpeg's
`trace_headers` showed six IDRs and 174 P slices per stream. The SPS allows
one reference, all P slices have nal_ref_idc = 2 and none override the active
count, modify list 0 or use adaptive reference marking. The preceding picture
is thus the reference. The sign of AVMotionVector.source alone would establish
only the direction.

FFmpeg's H.264 decoder with `flags2=+export_mvs` supplies
[AVMotionVector](https://ffmpeg.org/doxygen/7.1/motion__vector_8h_source.html)
entries. Subtract half the partition size from the destination centre to find
its top left. Split the partition into visible 4×4 tiles. Use motion_x and
motion_y at motion_scale = 4, retaining their fractional parts. Match by
frame, x and y to the OpenH264 transform observations.

| Field | 1080p frame 20 | 1080p frame 100 |
| --- | --- | --- |
| Top left of partition and tile | (576,720) | (1872,384) |
| Partition | 16×16 | 16×16 |
| Vector in quarter samples | (0,1) | (39,0) |
| Previous frame and source location | 19 at (576,720.25) | 99 at (1881.75,384) |
| Six-tap input rectangle (x,y,w,h) | (576,718,4,9) | (1879,384,9,4) |
| Nonzero coefficients by row-major index | 1 → −46, 2 → 36 | 0 → −20, 4 → 52, 8 → 20, 12 → 26 |
| Pixel where nearest copy fails | (578,720) | (1873,386) |
| Nearest / interpolated / reconstructed Y at this pixel | 44 / 45 / 45 | 45 / 46 / 45 |

In frame 100 the residual cancels the interpolation difference at the indicated
pixel. Check the predictor separately. In both selected blocks the final Y
samples from FFmpeg also agree with OpenH264's prefilter reconstruction.
For support comparisons over the entire corpus, decode the previous frame
with `-apply_cropping 0` before `-i` and `-vf extractplanes=y -f rawvideo -`.
The 1080p coded picture is 1088 rows high, and some taps use rows through
1082. Crop only the destination coordinates to the visible frame.

## Optional independent capture check

[ffmpeg-motion.c](ffmpeg-motion.c) uses the FFmpeg C API only to check
motion-vector coordinates and reference bytes. It never supplies a predictor
to the kernel. Compile as C11 with libavcodec and libavutil development
headers and link those libraries. The check here used upstream n7.1.6
headers for little-endian x86-64 and Debian libavcodec.so.61 / libavutil.so.59.

For each original MP4, remux with FFmpeg arguments
`-i INPUT.mp4 -c:v copy -bsf:v h264_mp4toannexb -f h264 STREAM.264`.
Decompress the matching `.luma.tsv.xz`. Run the checker with
`STREAM.264 TRACE.luma.tsv` as its two arguments, supplying the output of
`ffprobe -v error -show_entries packet=size -of csv=p=0 STREAM.264` on standard
input. The checker assumes the two known captures and validates their geometry
and tile counts. It reads packet lengths from the Annex B stream, since MP4
packet sizes differ.

| Coded height | Visible 4×4 tiles with fractional motion | Previous-picture bytes compared |
| --- | ---: | ---: |
| 720 | 576 | 46,656 |
| 1088 | 3,724 | 301,644 |

All 348,300 sample comparisons passed. In the first 720p record, changing
source quarter-coordinate 1706 to 1707 or the first support byte 207 to 206
independently made the checker exit 1 at the corresponding comparison.
