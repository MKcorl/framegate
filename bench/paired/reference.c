/* Single-threaded C baseline for scan_gray + temporal_stats, or their fusion.
 * Build with cl /std:c11 /O2 reference.c or cc -std=c11 -O3 reference.c.
 * Timed code includes sorting and writing all three caller-owned Int32 planes.
 */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#else
#include <time.h>
#endif

enum { W = 160, H = 90, PIXELS = W * H, TW = W / 8, TH = H / 5,
       LIMIT = 32 * 1024 * 1024, TRIALS = 6 + 12 };

typedef struct {
    int count, interior_index, longest_hold, hold_start;
    int32_t frames[3][PIXELS];
} Witness;

typedef struct {
    int steps, active_steps;
    double step_p90, peak_tile, second_delta;
} Stats;

typedef struct { Witness w; Stats s; } Result;

static void track(Witness *w, int i, int distance, int same, int *best, int *run) {
    *run = same ? *run + 1 : 1;
    if (*run > w->longest_hold) {
        w->longest_hold = *run;
        w->hold_start = i + 1 - *run;
    }
    if (i < w->count - 1 && distance > *best) {
        *best = distance;
        w->interior_index = i;
    }
}

static void copy_frames(const uint8_t *raw, Witness *w) {
    const int index[] = {0, w->interior_index, w->count - 1};
    for (int j = 0; j < 3; ++j) {
        const uint8_t *src = raw + index[j] * PIXELS;
        for (int p = 0; p < PIXELS; ++p) w->frames[j][p] = src[p];
    }
}

/* Both sums lie in [0, 14400 * 255], so their difference fits in int. */
static int compare(const void *a, const void *b) {
    return *(const int *)a - *(const int *)b;
}

static void analyze(const uint8_t *raw, int n, int fused, Result *out) {
    Witness *w = &out->w;
    Stats *s = &out->s;
    int best = -1, run = 1;
    w->count = n;
    w->longest_hold = w->interior_index = 1;
    w->hold_start = 0;
    if (!fused) {
        for (int i = 1; i < n; ++i) {
            const uint8_t *cur = raw + i * PIXELS, *prev = cur - PIXELS;
            int distance = 0, different = 0;
            for (int p = 0; p < PIXELS; ++p) {
                distance += abs(cur[p] - raw[p]);
                different |= cur[p] ^ prev[p];
            }
            track(w, i, distance, !different, &best, &run);
        }
        copy_frames(raw, w);
    }

    const double denominator = PIXELS * 255.0;
    int sums[LIMIT / PIXELS], largest = 0, first = 0, second = 0, active = 0;
    for (int i = 1; i < n; ++i) {
        const uint8_t *cur = raw + i * PIXELS, *prev = cur - PIXELS;
        int total = 0, distance = 0;
        for (int y = 0; y < H; y += TH) {
            for (int x = 0; x < W; x += TW) {
                int tile = 0;
                for (int dy = 0; dy < TH; ++dy) {
                    int base = (y + dy) * W + x;
                    for (int dx = 0; dx < TW; ++dx) {
                        int p = base + dx;
                        total += abs(cur[p] - prev[p]);
                        tile += abs(cur[p] - raw[p]);
                    }
                }
                distance += tile;
                if (tile > largest) largest = tile;
            }
        }
        if (fused) track(w, i, distance, total == 0, &best, &run);
        if (distance >= first) {
            second = first;
            first = distance;
        } else if (distance > second) {
            second = distance;
        }
        active += total > 0.001 * denominator;
        sums[i - 1] = total;
    }
    s->steps = n - 1;
    s->active_steps = active;
    qsort(sums, (size_t)s->steps, sizeof *sums, compare);
    s->step_p90 = sums[(9 * s->steps - 1) / 10] / denominator;
    s->peak_tile = largest / (denominator / 40.0);
    s->second_delta = (double)second / PIXELS / 255.0;
    if (fused) copy_frames(raw, w);
}

/* Keep every invocation observable without volatile loads inside the algorithm. */
static void (*volatile invoke)(const uint8_t *, int, int, Result *) = analyze;

static int equal(const Result *a, const Result *b) {
    return a->w.count == b->w.count && a->w.interior_index == b->w.interior_index &&
           a->w.longest_hold == b->w.longest_hold && a->w.hold_start == b->w.hold_start &&
           a->s.steps == b->s.steps && a->s.active_steps == b->s.active_steps &&
           a->s.step_p90 == b->s.step_p90 && a->s.peak_tile == b->s.peak_tile &&
           a->s.second_delta == b->s.second_delta &&
           !memcmp(a->w.frames, b->w.frames, sizeof a->w.frames);
}

static void emit(const Result *r, const double *us) {
    const Witness *w = &r->w;
    const Stats *s = &r->s;
    printf("{\"count\":%d,\"interior_index\":%d,\"longest_hold\":%d,"
           "\"hold_start\":%d,\"frames\":[", w->count, w->interior_index,
           w->longest_hold, w->hold_start);
    for (int j = 0; j < 3; ++j) {
        fputs(j ? ",[" : "[", stdout);
        for (int p = 0; p < PIXELS; ++p)
            printf("%s%d", p ? "," : "", (int)w->frames[j][p]);
        putchar(']');
    }
    puts("]}");
    printf("{\"steps\":%d,\"active_steps\":%d,\"step_p90\":%.17g,"
           "\"peak_tile\":%.17g,\"second_delta\":%.17g}\n", s->steps, s->active_steps,
           s->step_p90, s->peak_tile, s->second_delta);
    putchar('[');
    for (int i = 0; i < TRIALS; ++i) printf("%s%.17g", i ? "," : "", us[i]);
    puts("]");
}

static void verify(const uint8_t *raw, int n) {
    static const char alphabet[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    char line[PIXELS / 3 * 4 + 1]; /* 14400 is divisible by three. */
    for (int i = 0; i < n; ++i, raw += PIXELS) {
        char *dst = line;
        for (int p = 0; p < PIXELS; p += 3) {
            unsigned v = (raw[p] << 16) | (raw[p + 1] << 8) | raw[p + 2];
            *dst++ = alphabet[v >> 18];
            *dst++ = alphabet[(v >> 12) & 63];
            *dst++ = alphabet[(v >> 6) & 63];
            *dst++ = alphabet[v & 63];
        }
        *dst = 0;
        puts(line);
    }
}

static void fail(const char *message) {
    fprintf(stderr, "%s\n", message);
    exit(EXIT_FAILURE);
}

static int64_t ticks(void) {
#ifdef _WIN32
    LARGE_INTEGER now;
    if (!QueryPerformanceCounter(&now)) fail("QPC unavailable");
    return now.QuadPart;
#else
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now)) fail("clock unavailable");
    return (int64_t)now.tv_sec * 1000000000 + now.tv_nsec;
#endif
}

static void benchmark(const uint8_t *raw, int n, int fused) {
    static Result baseline, sample;
    double us[TRIALS];
#ifdef _WIN32
    LARGE_INTEGER hz;
    if (!QueryPerformanceFrequency(&hz) || hz.QuadPart <= 0) fail("bad QPC frequency");
    const double scale = 1e6 / (double)hz.QuadPart;
#else
    const double scale = 1e-3;
#endif
    invoke(raw, n, fused, &baseline);
    for (int i = 0; i < TRIALS; ++i) {
        int64_t start = ticks();
        invoke(raw, n, fused, &sample);
        int64_t elapsed = ticks() - start;
        if (elapsed <= 0 || !equal(&sample, &baseline)) fail("invalid or unstable trial");
        us[i] = (double)elapsed * scale;
    }
    emit(&baseline, us);
}

#if defined(_MSC_VER) || (defined(_WIN32) && defined(UNICODE))
#define MODE(name) (wcscmp(argv[argc - 2], L##name) == 0)
int wmain(int argc, wchar_t **argv) {
#else
#define MODE(name) (strcmp(argv[argc - 2], name) == 0)
int main(int argc, char **argv) {
#endif
    if (argc < 3) fail("expected <split|fused|verify|cold> <path>");
#ifdef _WIN32
    if (_setmode(_fileno(stdout), _O_BINARY) < 0) fail("stdout unavailable");
#endif
    if (MODE("cold")) {
        uint8_t zero[3 * PIXELS] = {0};
        static Result r;
        invoke(zero, 3, 1, &r);
        if (r.w.count != 3 || r.w.longest_hold != 3 || r.s.active_steps) fail("cold check");
        printf("%d\n", r.w.count);
    } else {
        if (!MODE("verify") && !MODE("split") && !MODE("fused")) fail("unknown mode");
        FILE *file = NULL;
#ifdef _MSC_VER
        if (_wfopen_s(&file, argv[argc - 1], L"rb")) fail("open failed");
#elif defined(_WIN32) && defined(UNICODE)
        file = _wfopen(argv[argc - 1], L"rb");
#else
        file = fopen(argv[argc - 1], "rb");
#endif
        if (!file || fseek(file, 0, SEEK_END)) fail("cannot size input");
        long size = ftell(file);
        if (size < 3 * PIXELS || size > LIMIT || size % PIXELS) fail("invalid frame count");
        if (fseek(file, 0, SEEK_SET)) fail("cannot seek input");
        uint8_t *raw = malloc((size_t)size);
        if (!raw || fread(raw, 1, (size_t)size, file) != (size_t)size ||
            fgetc(file) != EOF || ferror(file) || fclose(file)) fail("read failed");
        int n = (int)(size / PIXELS);
        if (MODE("verify")) verify(raw, n);
        else benchmark(raw, n, MODE("fused"));
        free(raw);
    }
    return fflush(stdout) || ferror(stdout) ? EXIT_FAILURE : EXIT_SUCCESS;
}
