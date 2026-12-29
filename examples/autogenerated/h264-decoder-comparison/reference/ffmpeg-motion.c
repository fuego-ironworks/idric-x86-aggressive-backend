/* Optional independent check of the capture, using the public FFmpeg API.
   Input: pinned Annex B stream, uncompressed luma TSV, packet sizes on stdin.
   Each stream has one reference, no frame reordering and one packet per picture. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <libavcodec/avcodec.h>
#include <libavutil/motion_vector.h>

#define REQUIRE(test) do { if (!(test)) { \
    fprintf(stderr, "FFmpeg check failed at line %d: %s\n", __LINE__, #test); \
    exit(1); \
} } while (0)

static const AVMotionVector *tiles[1080 / 4][1920 / 4];

static unsigned index_vectors(AVFrame *picture, int width, int height) {
    AVFrameSideData *side = av_frame_get_side_data(picture, AV_FRAME_DATA_MOTION_VECTORS);
    if (!side) return 0;
    unsigned count = 0;
    REQUIRE(side->size % sizeof(AVMotionVector) == 0);
    for (size_t i = 0; i < side->size / sizeof(AVMotionVector); ++i) {
        const AVMotionVector *mv = (const AVMotionVector *)side->data + i;
        REQUIRE(mv->motion_scale == 4 && mv->source == -1);
        if (!(mv->motion_x % 4 || mv->motion_y % 4)) continue;
        int left = mv->dst_x - mv->w / 2, top = mv->dst_y - mv->h / 2;
        REQUIRE(left >= 0 && top >= 0 && left % 4 == 0 && top % 4 == 0);
        for (int y = top; y < top + mv->h && y < height; y += 4)
            for (int x = left; x < left + mv->w && x < width; x += 4) {
                REQUIRE(!tiles[y/4][x/4]);
                tiles[y/4][x/4] = mv;
                ++count;
            }
    }
    return count;
}

static void check_tile(FILE *trace, int number, AVFrame *previous) {
    int n, x, y, reference, sx, sy;
    REQUIRE(fscanf(trace, "%d%d%d%d%d%d", &n, &x, &y, &reference, &sx, &sy) == 6);
    REQUIRE(n == number && reference == n - 1 && reference >= 0);
    REQUIRE(x >= 0 && x < 1920 && x % 4 == 0 && y >= 0 && y < 1080 && y % 4 == 0);
    const AVMotionVector *mv = tiles[y/4][x/4];
    REQUIRE(mv && sx == 4*x + mv->motion_x && sy == 4*y + mv->motion_y);
    tiles[y/4][x/4] = NULL;
    /* All captured windows fit the coded picture, including the hidden rows. */
    REQUIRE(sx >= 8 && sy >= 8 && sx/4+6 < previous->width && sy/4+6 < previous->height);
    for (int i = 0; i < 81; ++i) {
        int value;
        REQUIRE(fscanf(trace, "%d", &value) == 1);
        REQUIRE(fgetc(trace) == (i == 80 ? '\t' : ','));
        int offset = (sy/4 - 2 + i/9) * previous->linesize[0] + (sx/4 - 2 + i%9);
        REQUIRE(previous->data[0][offset] == value);
    }
    /* Prediction bytes are tested against the generated kernel separately. */
    int c;
    do { c = fgetc(trace); REQUIRE(c != EOF); } while (c != '\n');
}

int main(int argc, char **argv) {
    REQUIRE(argc == 3);
    FILE *stream = fopen(argv[1], "rb"), *trace = fopen(argv[2], "r");
    const AVCodec *decoder = avcodec_find_decoder_by_name("h264");
    AVCodecContext *context = avcodec_alloc_context3(decoder);
    AVFrame *picture = av_frame_alloc(), *previous = av_frame_alloc();
    AVPacket *packet = av_packet_alloc();
    REQUIRE(stream && trace && decoder && context && picture && previous && packet);
    context->flags2 |= AV_CODEC_FLAG2_EXPORT_MVS;
    context->apply_cropping = 0;
    context->thread_count = 1;
    REQUIRE(avcodec_open2(context, decoder, NULL) == 0);
    unsigned total = 0;
    int length;
    for (int n = 0; n < 180; ++n) {
        REQUIRE(scanf("%d", &length) == 1 && length > 0 && length < 100000);
        REQUIRE(av_new_packet(packet, length) == 0);
        REQUIRE(fread(packet->data, 1, length, stream) == (size_t)length);
        REQUIRE(avcodec_send_packet(context, packet) == 0);
        av_packet_unref(packet);
        REQUIRE(avcodec_receive_frame(context, picture) == 0 && !picture->decode_error_flags);
        int width = picture->width, height = picture->height - (int)picture->crop_bottom;
        REQUIRE((width == 1280 && height == 720) || (width == 1920 && height == 1080));
        unsigned count = index_vectors(picture, width, height);
        for (unsigned j = 0; j < count; ++j) check_tile(trace, n, previous);
        total += count;
        av_frame_unref(previous);
        av_frame_move_ref(previous, picture);
    }
    REQUIRE(scanf("%d", &length) == EOF && fgetc(stream) == EOF && fgetc(trace) == EOF);
    REQUIRE(total == (previous->width == 1280 ? 576u : 3724u));
    printf("PASS %d coded rows, %u fractional vectors, %u previous-frame samples\n",
           previous->height, total, 81 * total);
    av_frame_free(&previous);
    av_frame_free(&picture);
    av_packet_free(&packet);
    avcodec_free_context(&context);
    fclose(trace);
    fclose(stream);
    return 0;
}
