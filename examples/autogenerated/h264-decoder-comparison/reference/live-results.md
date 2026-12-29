# Testing Idriç during decoding

This experiment uses the two MP4s in the ARMv7 demonstration APK. Its SHA-256 is `6ace7fce51d3bf6b87ebb1b45dc59bc05bf442786943dc52665fbfb7239bd4cc`. The adapter is specific to these two Constrained Baseline clips, Linux x86-64 ELF symbol interposition and OpenH264 2.6.0. It makes no timing or device claim.

## Method

OpenH264 owns the stream, coefficient extraction, inverse scaling, prediction and deblocking. Its scalar [4×4 callback](https://github.com/cisco/openh264/blob/v2.6.0/codec/decoder/core/src/decode_mb_aux.cpp#L42-L77) writes only the reconstructed block. The live adapter replaces it completely. Every call writes sixteen signed little-endian i16 scaled coefficients and sixteen predicted bytes to a persistent transform child. It reads exactly 16 signed i32 residuals followed by 16 reconstructed bytes, forwarding those final bytes to their original addresses before decoding continues. The offline trace checks the signed residuals separately.

With the optional second executable the driver also replaces fractional [luma interpolation](https://github.com/cisco/openh264/blob/v2.6.0/codec/common/src/mc.cpp#L335-L348). OpenH264's [BaseMC](https://github.com/cisco/openh264/blob/v2.6.0/codec/decoder/core/src/rec_mb.cpp#L244-L290) has already displaced the reference by the whole-pixel part of the motion vector. For each fractional partition a new child receives the required support rectangle inside a 21×21 plane and computes a 16×16 query at (2,2). Only the requested rectangle is copied to the decoder. Integer luma, chroma prediction and edge padding remain in OpenH264. The driver checks the returned phase and sentinel, every response length, clean EOF and child exit. These pipe and process costs make runtime comparisons uninformative.

## Reproduction

The following commands name the inputs and outputs for 720p. Substitute 1080 for 720 for the second clip. Put [codec_api.h](https://github.com/cisco/openh264/blob/v2.6.0/codec/api/wels/codec_api.h), [codec_app_def.h](https://github.com/cisco/openh264/blob/v2.6.0/codec/api/wels/codec_app_def.h) and [codec_def.h](https://github.com/cisco/openh264/blob/v2.6.0/codec/api/wels/codec_def.h) in the include directory of the build. Use a fresh directory for output and check every exit status.

1. Extract Annex B with `ffmpeg -v error -i 720.mp4 -map 0:v:0 -c:v copy -bsf:v h264_mp4toannexb -f h264 720.264`.
2. Save stdout from `ffprobe -v error -show_entries packet=size -of csv=p=0 720.264` as `720.sizes`. Expect 180 lines.
3. Compile with `gcc -std=gnu11 -O2 -Wall -Wextra -Werror -rdynamic live.c -l:libopenh264.so.8 -ldl -o live`. The shared library must expose the pinned OpenH264 internal symbols.
4. Run `./live ../x86_64/H264Transform.elf 720.264 ../x86_64/H264Motion.elf` with stdin from 720.sizes and stdout saved as a new file 720.live.raw. Omit the final argument to replace just transform and reconstruction. The optional TRANSFORM_QEMU variable names an absolute qemu-user path in transform-only mode. This note covers native execution only.
5. Run `ffmpeg -v error -xerror -i 720.mp4 -pix_fmt yuv420p -f rawvideo 720.ffmpeg.raw`. Run `cmp 720.live.raw 720.ffmpeg.raw` and compare byte counts and SHA-256.
6. Compile the optional negative controls with `gcc -O2 control.c -o control` and `gcc -O2 integer-only.c -o integer-only`. Substitute the first for H264Transform.elf to forward prediction unchanged or the second for H264Motion.elf to truncate fractions.

## Native results

| Clip | Visible Y / U / V calls | Fractional horizontal / vertical / diagonal partitions | Fractional pixels | YUV420p bytes |
|---|---|---|---:|---:|
|720p|5282 / 4244 / 413|46 / 1 / 0|9216|248832000|
|1080p|11194 / 8941 / 1247|255 / 46 / 0|59840|559872000|

Both native modes matched all FFmpeg output bytes and EOF, with no unclassified 4×4 calls. The 720p prediction-only control first differed at byte 1. The integer motion control first differed at byte 120884289 (one-based), corresponding to frame 87, x=1088, y=480, zero-based, where 112 replaced 113. Empty response, trailing response data, a missing packet size and a relative QEMU path each caused failure.

| Object | SHA-256 |
|---|---|
|live.c|6fb47adf75fb3c3a59fedf92f2d9d3a914c76dbdcd04f339ff0c05a7fcc446e1|
|H264Transform.elf|5c11179f079c5d2b22ffe54121dc0d0751de5e0b0d53c0a5b5872b8f4ec70a0b|
|H264Motion.elf|a48a29003cc05dc4985909b742808bf390f66c68e52f9ffc9aac1a6c882d9966|
|libopenh264.so.8|2b8a86d5facc5318353ac7a75d578f45b139e293e22ec32562b8829bde82e508|
|/usr/bin/ffmpeg 7.1.6|51ed6e2755d9e0a99607670e0783784be02bde417c933e7fc41ec5693b450983|
|libavcodec.so.61|803ea982000b1a105ff853d2718a82e154e7b8624fe647da743fd2b922b8f7c7|
|720.mp4|06e3dd90b2042015410c856b41d7c3784424c6896a00304da50f7b88e1fb6ca3|
|1080.mp4|8bff9e232e3e9ca19a97a252f4e5d9afbe6983281ddf736ae259321cceadd6de|
|720p YUV420p|4281d44ab44151e58602f22307995f2c87021986f38872f73526ce078560ac0f|
|1080p YUV420p|f41b98ec9d4f6b3e25000924cabf41fd9f2ec2923741e1bff7c46d11ebecdbfd|
