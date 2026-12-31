/* Two optimized C controls. SIMD=1 selects an SSE2 SAD implementation.
   Default C source allows compiler auto-vectorization. No fast-math flags. */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif
#if SIMD
#include <emmintrin.h>
#endif
enum { P = 320 * 180, MAX_N = 2330, TRIALS = 18 };
typedef struct { int peak, second, seam, longest, start; } Result;

static int sad(const uint8_t *a, const uint8_t *b) {
#if SIMD
    /* Four independent accumulators. Each low or high partial is bounded by
       the full-frame SAD, 14,688,000. Unaligned input accepted. */
    _Static_assert(P % 64 == 0, "unexpected plane size");
    __m128i x = _mm_setzero_si128(), y = x, z = x, w = x;
#define PART(i) _mm_sad_epu8(_mm_loadu_si128((const __m128i *)(a + p + (i))), \
                             _mm_loadu_si128((const __m128i *)(b + p + (i))))
    for (int p = 0; p < P; p += 64) {
        x = _mm_add_epi32(x, PART(0));
        y = _mm_add_epi32(y, PART(16));
        z = _mm_add_epi32(z, PART(32));
        w = _mm_add_epi32(w, PART(48));
    }
#undef PART
    x = _mm_add_epi32(_mm_add_epi32(x, y), _mm_add_epi32(z, w));
    return _mm_cvtsi128_si32(_mm_add_epi32(x, _mm_srli_si128(x, 8)));
#else
    int sum = 0;
    for (int p = 0; p < P; ++p) sum += abs((int)a[p] - (int)b[p]);
    return sum;
#endif
}

static Result analyze(const uint8_t *raw, int n) {
    Result r = {0};
    int streak = 0;
#if TRACE
    int *scores = malloc(sizeof(int) * (size_t)(n - 1));
    if (!scores) abort();
    for (int i = 1; i < n; ++i) scores[i-1] = sad(raw, raw + P*i);
#endif
    for (int i = 1; i < n; ++i) {
#if TRACE
        int s = scores[i-1];
#else
        int s = sad(raw, raw + P*i);
#endif
        if (s >= r.peak) { r.second = r.peak; r.peak = s; }
        else if (s > r.second) r.second = s;
        r.seam = s;
#if TRACE
        streak = ((double)s / 14688000.0 >= 0.025) ? streak + 1 : 0;
#else
        streak = (s * 40 >= 14688000) ? streak + 1 : 0;
#endif
        if (streak > r.longest) { r.longest = streak; r.start = i + 1 - streak; }
    }
#if TRACE
    free(scores);
#endif
    return r;
}

/* Volatile dispatch keeps the scan observable without volatile pixel loads. */
static Result (*volatile invoke)(const uint8_t *, int) = analyze;

static int equal(Result a, Result b) {
    return a.peak == b.peak && a.second == b.second && a.seam == b.seam
        && a.longest == b.longest && a.start == b.start;
}

static void emit(Result r) {
    printf("[%d,%d,%d,%d,%d]\n", r.peak, r.second, r.seam, r.longest, r.start);
}

static int64_t clock_ticks(void) {
#ifdef _WIN32
    LARGE_INTEGER t;
    if (!QueryPerformanceCounter(&t)) abort();
    return t.QuadPart;
#else
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) abort();
    return (int64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
#endif
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    if (!strcmp(argv[1],"cold")) {
        static uint8_t zero[3*P];
        emit(invoke(zero,3));
        return 0;
    }
    FILE *f = fopen(argv[2],"rb");
    if (!f || fseek(f,0,SEEK_END)) return 2;
    long size = ftell(f);
    if (size < 3*P || size > MAX_N*P || size % P || fseek(f,0,SEEK_SET)) return 2;
    uint8_t *raw = malloc((size_t)size);
    if (!raw || fread(raw,1,(size_t)size,f)!=(size_t)size ||
        fgetc(f)!=EOF || ferror(f) || fclose(f)) return 2;
    int n = (int)size / P;
    Result expected = invoke(raw,n);
    if (!strcmp(argv[1],"check")) { emit(expected); free(raw); return 0; }
    if (strcmp(argv[1],"hot")) return 2;
#ifdef _WIN32
    LARGE_INTEGER hz;
    if (!QueryPerformanceFrequency(&hz) || hz.QuadPart <= 0) return 2;
    double scale = 1e6 / (double)hz.QuadPart;
#else
    double scale = 1e-3;
#endif
    double times[TRIALS];
    for (int j = 0; j < TRIALS; ++j) {
        int64_t start = clock_ticks();
        Result sample = invoke(raw,n);
        int64_t delta = clock_ticks() - start;
        if (delta <= 0 || !equal(expected,sample)) return 3;
        times[j] = delta * scale;
    }
    emit(expected);
    putchar('[');
    for (int j = 0; j < TRIALS; ++j) printf("%s%.17g",j?",":"",times[j]);
    puts("]");
    free(raw);
    return 0;
}
