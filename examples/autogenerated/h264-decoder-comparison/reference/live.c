// Test-only OpenH264 v2.6.0 ELF adapter for the two 8-bit AVC clips.
// argv: native transform ELF, Annex B stream, optional motion ELF. stdin: packet sizes.
// stdout: decoded visible YUV420p. The scalar transform is fully replaced.
// TRANSFORM_QEMU may name an absolute qemu-user path in transform-only mode.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include "codec_api.h"

#define REQUIRE(test) do { if (!(test)) { fprintf(stderr, "live line %d: %s\n", __LINE__, #test); exit(1); } } while (0)
enum { frames = 180, max_blocks = 65536 };
typedef struct { pid_t pid; int request, response; } worker;
static worker transform;
static const char *motion_path;
static int cpu_checks, calls, horizontal, vertical, diagonal, motion_pixels;
static struct { uintptr_t address; int stride; } destinations[max_blocks];

static worker launch(const char *path, const char *qemu) {
    int input[2], output[2];
    REQUIRE(!pipe2(input, O_CLOEXEC) && !pipe2(output, O_CLOEXEC));
    pid_t pid = fork();
    REQUIRE(pid >= 0);
    if (!pid) {
        if (dup2(input[0], STDIN_FILENO) < 0 || dup2(output[1], STDOUT_FILENO) < 0) _exit(126);
        close(input[0]); close(input[1]); close(output[0]); close(output[1]);
        if (qemu) execl(qemu, qemu, path, (char *)NULL);
        else execl(path, path, (char *)NULL);
        _exit(127);
    }
    REQUIRE(!close(input[0]) && !close(output[1]));
    return (worker){pid, input[1], output[0]};
}

static void transfer(int fd, uint8_t *buf, size_t size, int sending) {
    while (size) {
        ssize_t n = sending ? write(fd, buf, size) : read(fd, buf, size);
        if (n < 0 && errno == EINTR) continue;
        REQUIRE(n > 0);
        buf += n;
        size -= n;
    }
}

static void finish(worker w) {
    int status;
    char extra;
    REQUIRE(!close(w.request) && read(w.response, &extra, 1) == 0 && !close(w.response));
    REQUIRE(waitpid(w.pid, &status, 0) == w.pid && WIFEXITED(status) && !WEXITSTATUS(status));
}

uint32_t WelsCPUFeatureDetect(int32_t *count) {
    ++cpu_checks;
    if (count) *count = 1;
    return 0;
}

// codec/decoder/core/src/decode_mb_aux.cpp, WelsDec::IdctResAddPred_c.
// Its only write is a 4x4 patch in dst. Never call the original function.
void _ZN7WelsDec16IdctResAddPred_cEPhiPs(uint8_t *dst, int stride, int16_t *d) {
    uint8_t in[48], out[80];
    REQUIRE(calls < max_blocks);
    destinations[calls].address = (uintptr_t)dst;
    destinations[calls++].stride = stride;
    memcpy(in, d, 32); // x86-64 little-endian signed 16-bit coefficients
    for (int y = 0; y < 4; ++y) memcpy(in + 32 + 4*y, dst + stride*y, 4);
    transfer(transform.request, in, sizeof in, 1);
    transfer(transform.response, out, sizeof out, 0);
    // Consume the complete 16 x i32 residual prefix, forward the 16 pixel bytes.
    for (int y = 0; y < 4; ++y) memcpy(dst + stride*y, out + 64 + 4*y, 4);
}

typedef void (*predict_fn)(const uint8_t *, int, uint8_t *, int, int16_t, int16_t, int, int);
static predict_fn original;
static void predict(const uint8_t *src, int pitch, uint8_t *dst, int stride,
                    int16_t xq, int16_t yq, int width, int height) {
    int dx = xq & 3, dy = yq & 3;
    if (!dx && !dy) {
        original(src, pitch, dst, stride, xq, yq, width, height);
        return;
    }
    REQUIRE(width > 0 && width <= 16 && height > 0 && height <= 16);
    REQUIRE(width % 4 == 0 && height % 4 == 0 && pitch >= width+5 && stride >= width);
    // BaseMC already applied the integer displacement. Retain the 2+3
    // tap halo, then use only the returned top-left width x height area.
    uint8_t in[12 + 441 + 20] = {0}, out[12 + 256];
    int32_t frame[3] = {21, 21, 21}, query[5] = {2, 2, dx, dy, -1};
    memcpy(in, frame, sizeof frame);
    for (int y = 0; y < height+5; ++y)
        memcpy(in + 12 + 21*y, src + (y-2)*pitch - 2, width+5);
    memcpy(in + 12 + 441, query, sizeof query);
    worker motion = launch(motion_path, NULL);
    transfer(motion.request, in, sizeof in, 1);
    transfer(motion.response, out, sizeof out, 0);
    finish(motion);
    REQUIRE(!memcmp(out, query + 2, 12));
    for (int y = 0; y < height; ++y) memcpy(dst + stride*y, out + 12 + 16*y, width);
    if (dx && dy) ++diagonal;
    else if (dx) ++horizontal;
    else ++vertical;
    motion_pixels += width*height;
}

// OpenH264 v2.6.0 codec/common/inc/mc.h, fifth entry is pMcLumaFunc.
void _ZN10WelsCommon10InitMcFuncEP9TagMcFuncj(void **table, unsigned flags) {
    void (*init)(void **, unsigned) = dlsym(RTLD_NEXT, "_ZN10WelsCommon10InitMcFuncEP9TagMcFuncj");
    REQUIRE(init && !flags);
    init(table, flags);
    if (motion_path) {
        REQUIRE(table[4] && (!original || original == table[4]));
        original = table[4];
        table[4] = predict;
    }
}

int main(int argc, char **argv) {
    REQUIRE(argc == 3 || argc == 4);
    if (argc == 4) motion_path = argv[3];
    const char *qemu = getenv("TRANSFORM_QEMU");
    if (qemu) REQUIRE(argc == 3 && qemu[0] == '/');
    transform = launch(argv[1], qemu);
    FILE *input = fopen(argv[2], "rbe");
    REQUIRE(input);
    ISVCDecoder *decoder = NULL;
    SDecodingParam params = {0};
    params.sVideoProperty.eVideoBsType = VIDEO_BITSTREAM_AVC;
    REQUIRE(!WelsCreateDecoder(&decoder) && decoder && !(*decoder)->Initialize(decoder, &params));
    int totals[4] = {0}; // visible Y, U, V and non-visible calls
    for (int frame = 0; frame < frames; ++frame) {
        int n;
        uint8_t data[100000], *planes[3] = {0};
        REQUIRE(scanf("%d", &n) == 1 && n > 0 && n <= (int)sizeof data);
        REQUIRE(fread(data, 1, n, input) == (size_t)n);
        SBufferInfo info = {0};
        calls = 0;
        REQUIRE(!(*decoder)->DecodeFrameNoDelay(decoder, data, n, planes, &info));
        REQUIRE(info.iBufferStatus == 1 && planes[0] && planes[1] && planes[2]);
        SSysMEMBuffer b = info.UsrData.sSystemBuffer;
        REQUIRE((b.iWidth == 1280 && b.iHeight == 720) || (b.iWidth == 1920 && b.iHeight == 1080));
        for (int k = 0; k < calls; ++k) {
            int p = 0;
            for (; p < 3; ++p) {
                unsigned stride = b.iStride[p != 0], scale = p ? 2 : 1;
                if ((unsigned)destinations[k].stride != stride || destinations[k].address < (uintptr_t)planes[p]) continue;
                uintptr_t offset = destinations[k].address - (uintptr_t)planes[p];
                if (offset % stride + 4 <= b.iWidth/scale && offset / stride + 4 <= b.iHeight/scale) break;
            }
            ++totals[p];
        }
        for (int p = 0; p < 3; ++p) {
            int scale = p ? 2 : 1;
            for (int y = 0; y < b.iHeight/scale; ++y)
                REQUIRE(fwrite(planes[p] + y*b.iStride[p != 0], b.iWidth/scale, 1, stdout) == 1);
        }
    }
    char extra;
    REQUIRE(scanf(" %c", &extra) == EOF && !ferror(stdin));
    REQUIRE(fgetc(input) == EOF && !ferror(input) && !fclose(input));
    REQUIRE(!(*decoder)->Uninitialize(decoder));
    WelsDestroyDecoder(decoder);
    finish(transform);
    REQUIRE(!fclose(stdout) && cpu_checks && totals[0] > 0);
    fprintf(stderr, "%d frames, replaced 4x4 calls: Y=%d U=%d V=%d outside=%d\n",
            frames, totals[0], totals[1], totals[2], totals[3]);
    if (motion_path) {
        REQUIRE(motion_pixels > 0);
        fprintf(stderr, "fractional luma calls: horizontal=%d vertical=%d diagonal=%d pixels=%d\n",
                horizontal, vertical, diagonal, motion_pixels);
    }
    return 0;
}
