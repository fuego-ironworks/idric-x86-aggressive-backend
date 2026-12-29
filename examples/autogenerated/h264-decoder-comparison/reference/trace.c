// Test-only x86-64 ELF adapter for Cisco OpenH264 v2.6.0 and these two AVC clips.
// Supply upstream codec/api/wels headers on the include path. No codec math here.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "codec_api.h"

#define REQUIRE(test) do { if (!(test)) { fprintf(stderr, "trace line %d: %s\n", __LINE__, #test); exit(1); } } while (0)
enum { frames = 180, max_blocks = 65536, max_tiles = 4096 };
typedef struct { uintptr_t address; int stride; } surface;
typedef struct { surface dst; int16_t d[16]; uint8_t pred[16], out[16]; } block;
typedef struct { surface dst; int ref, xq, yq; uint8_t support[81], pred[16]; } tile;
static surface pictures[frames];
static block blocks[max_blocks];
static tile tiles[max_tiles];
static int frame, block_count, tile_count, cpu_checks, fractional_calls, total_blocks, total_tiles;

static void square(uint8_t *out, const uint8_t *src, int stride, int n) {
    for (int i = 0; i < n; ++i) memcpy(out + i*n, src + i*stride, n);
}

// Select the scalar decoder paths through its normal CPU capability check.
uint32_t WelsCPUFeatureDetect(int32_t *count) {
    ++cpu_checks;
    if (count) *count = 1;
    return 0;
}

// WelsDec::IdctResAddPred_c, codec/decoder/core/src/decode_mb_aux.cpp
void _ZN7WelsDec16IdctResAddPred_cEPhiPs(uint8_t *dst, int stride, int16_t *d) {
    static void (*apply)(uint8_t *, int, int16_t *);
    if (!apply) apply = dlsym(RTLD_NEXT, "_ZN7WelsDec16IdctResAddPred_cEPhiPs");
    REQUIRE(apply && block_count < max_blocks);
    block *b = &blocks[block_count++];
    b->dst = (surface){(uintptr_t)dst, stride};
    memcpy(b->d, d, sizeof b->d);
    square(b->pred, dst, stride, 4);
    apply(dst, stride, d);
    square(b->out, dst, stride, 4);
}

// The scalar MC function sees a source pointer already displaced by the
// integer part of the absolute source position. Match its backing frame
// against the newest previously returned surface at the same base and pitch.
typedef void (*predict_fn)(const uint8_t *, int, uint8_t *, int, int16_t, int16_t, int, int);
static predict_fn predict;
static void observe(const uint8_t *src, int pitch, uint8_t *dst, int stride,
                    int16_t xq, int16_t yq, int w, int h) {
    predict(src, pitch, dst, stride, xq, yq, w, h);
    if (!((xq | yq) & 3)) return;
    ++fractional_calls;
    uintptr_t base = (uintptr_t)src - (xq >> 2) - (yq >> 2)*pitch;
    int ref = frame - 1;
    while (ref >= 0 && (pictures[ref].address != base || pictures[ref].stride != pitch)) --ref;
    REQUIRE(ref >= 0 && !(w % 4) && !(h % 4));
    for (int y = 0; y < h; y += 4) for (int x = 0; x < w; x += 4) {
        REQUIRE(tile_count < max_tiles);
        tile *t = &tiles[tile_count++];
        t->dst = (surface){(uintptr_t)(dst + y*stride + x), stride};
        t->ref = ref;
        t->xq = xq + 4*x;
        t->yq = yq + 4*y;
        square(t->support, src + (y-2)*pitch + x-2, pitch, 9);
        square(t->pred, dst + y*stride + x, stride, 4);
    }
}

// WelsCommon::InitMcFunc, codec/common/inc/mc.h, six pointers, pMcLumaFunc fifth.
void _ZN10WelsCommon10InitMcFuncEP9TagMcFuncj(void **table, unsigned flags) {
    void (*init)(void **, unsigned) = dlsym(RTLD_NEXT, "_ZN10WelsCommon10InitMcFuncEP9TagMcFuncj");
    REQUIRE(init && !flags);
    init(table, flags);
    REQUIRE(table[4] && (!predict || predict == table[4]));
    predict = table[4];
    table[4] = observe;
}

static void bytes(FILE *out, const uint8_t *p, int n, char end) {
    for (int i = 0; i < n; ++i) fprintf(out, "%u%c", p[i], i+1 == n ? end : ',');
}

// Reject chroma by actual pitch and plane. Exclude bottom crop padding.
static int location(FILE *out, surface dst, SSysMEMBuffer size) {
    surface plane = pictures[frame];
    if (dst.stride != plane.stride || dst.address < plane.address) return 0;
    uintptr_t offset = dst.address - plane.address;
    size_t x = offset % plane.stride, y = offset / plane.stride;
    if (x+4 > (size_t)size.iWidth || y+4 > (size_t)size.iHeight) return 0;
    REQUIRE(!(x % 4) && !(y % 4));
    fprintf(out, "%d\t%zu\t%zu\t", frame, x, y);
    return 1;
}

int main(int argc, char **argv) {
    REQUIRE(argc == 3 || argc == 4);
    FILE *input = fopen(argv[1], "rb"), *motion = fopen(argv[2], "w");
    FILE *raw = argc == 4 ? fopen(argv[3], "wb") : NULL;
    REQUIRE(input && motion && (argc != 4 || raw));
    ISVCDecoder *decoder = NULL;
    SDecodingParam params = {0};
    params.sVideoProperty.eVideoBsType = VIDEO_BITSTREAM_AVC;
    REQUIRE(!WelsCreateDecoder(&decoder) && decoder && !(*decoder)->Initialize(decoder, &params));
    for (frame = 0; frame < frames; ++frame) {
        int n;
        uint8_t data[100000], *planes[3] = {0};
        REQUIRE(scanf("%d", &n) == 1 && n > 0 && n <= (int)sizeof data);
        REQUIRE(fread(data, 1, n, input) == (size_t)n);
        SBufferInfo info = {0};
        block_count = tile_count = 0;
        REQUIRE(!(*decoder)->DecodeFrameNoDelay(decoder, data, n, planes, &info));
        REQUIRE(info.iBufferStatus == 1 && planes[0]);
        SSysMEMBuffer size = info.UsrData.sSystemBuffer;
        pictures[frame] = (surface){(uintptr_t)planes[0], size.iStride[0]};
        if (raw) for (int y = 0; y < size.iHeight; ++y)
            REQUIRE(fwrite(planes[0] + y*size.iStride[0], size.iWidth, 1, raw) == 1);
        for (int k = 0; k < block_count; ++k) {
            block *b = &blocks[k];
            if (!location(stdout, b->dst, size)) continue;
            ++total_blocks;
            for (int i = 0; i < 16; ++i) printf("%d%c", b->d[i], i == 15 ? '\t' : ',');
            bytes(stdout, b->pred, 16, '\t');
            bytes(stdout, b->out, 16, '\n');
        }
        for (int k = 0; k < tile_count; ++k) {
            tile *t = &tiles[k];
            if (!location(motion, t->dst, size)) continue;
            ++total_tiles;
            fprintf(motion, "%d\t%d\t%d\t", t->ref, t->xq, t->yq);
            bytes(motion, t->support, 81, '\t');
            bytes(motion, t->pred, 16, '\n');
        }
    }
    REQUIRE(fgetc(input) == EOF && !ferror(input) && cpu_checks && total_blocks && total_tiles);
    REQUIRE(!(*decoder)->Uninitialize(decoder));
    WelsDestroyDecoder(decoder);
    REQUIRE(!fclose(input) && !fclose(motion) && !fclose(stdout) && (!raw || !fclose(raw)));
    fprintf(stderr, "%d frames, %d transform calls, %d fractional calls, %d visible tiles\n",
            frame, total_blocks, fractional_calls, total_tiles);
    return 0;
}
