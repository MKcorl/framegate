# FrameGate 0.4.0 delivery-grid specialization

The preregistered admission gate failed. Keep the existing implementation.
A is the original. B specializes the 160×90 grid. The measurements cover post-decode analysis only.

Commit 2d3c4f3200f1cb77e1e2b222cd3269e4bfaea702 on Windows-11-10.0.29728-SP0, Intel(R) Core(TM) Ultra X7 358H. Microsoft (R) C/C++ Optimizing Compiler Version 19.44.35230 for x64, v1.0.0-rc3+59b6157b9 (2026-12-22), Node v26.8.1.

Preflight verified 8 short sequences on 10 builds. Both original fused suites passed. The 17 CC0 clips contained 5456 frames. All 1020 clip workers matched the full oracle. The run contains 1260 measured processes and 12240 retained calls. Measured schedule from 2026-12-31T03:14:12.441156+00:00 to 2026-12-31T03:29:57.933872+00:00 (945.5 s including harness validation).

## Paired effects

Times in the numerator are divided by times in the denominator. Ratios > 1 favor the denominator. Clip medians receive equal weight. Intervals are descriptive percentile resamples of the same 17 clips.

| A/B | p50 | 95% resample interval | p95 | AB p50 | BA p50 | Wins / 17 |
|---|---:|---:|---:|---:|---:|---:|
| native | 0.9852 | 0.9822–1.0093 | 0.9938 | 1.0006 | 0.9852 | 8 |
| js | 1.0092 | 1.0061–1.0110 | 1.0269 | 1.0053 | 1.0097 | 17 |
| wasm | 0.9410 | 0.9366–0.9452 | 0.9351 | 0.9413 | 0.9391 | 0 |
| wasm-gc | 1.0608 | 1.0556–1.0670 | 1.0595 | 1.0634 | 1.0642 | 17 |

Regressions by clip

- native — v01 (0.9707), v06 (0.9796), v07 (0.9852), v08 (0.9831), v10 (0.9822), v12 (0.9846), v13 (0.9632), v14 (0.9840), v17 (0.9667)
- js — none
- wasm — v01 (0.9362), v02 (0.9445), v03 (0.9483), v04 (0.9396), v05 (0.9488), v06 (0.9339), v07 (0.9457), v08 (0.9341), v09 (0.9429), v10 (0.9372), v11 (0.9356), v12 (0.9478), v13 (0.9382), v14 (0.9452), v15 (0.9420), v16 (0.9410), v17 (0.9366)
- wasm-gc — none

## Same-algorithm references

The Node and C references already use constant dimensions. Each reference ran once per clip per block. Comparisons are matched by source and block. Reference placement is shuffled independently of AB/BA pairs. Allocation, runtime and compiler choices still differ.

| Time ratio | p50 | 95% resample interval | p95 | Denominator wins / 17 |
|---|---:|---:|---:|---:|
| c/nativeA | 0.1516 | 0.1263–0.1670 | 0.1550 | 0 |
| c/nativeB | 0.1474 | 0.1240–0.1699 | 0.1522 | 0 |
| node/jsA | 0.2789 | 0.2352–0.3244 | 0.5118 | 0 |
| node/jsB | 0.2791 | 0.2386–0.3331 | 0.4938 | 0 |
| c/wasmA | 0.3367 | 0.3326–0.3386 | 0.3379 | 0 |
| c/wasmB | 0.3158 | 0.3121–0.3187 | 0.3177 | 0 |
| c/wasm-gcA | 0.1546 | 0.1293–0.1724 | 0.1565 | 0 |
| c/wasm-gcB | 0.1658 | 0.1389–0.1787 | 0.1628 | 0 |

## Throughput and resources

The hot time and MiB/s cells are medians across the 17 within-clip quantiles, each calculated from 72 post-warmup calls. Compute p95 throughput directly from the throughput distribution. Cold measures 24 separate launches per build with a 3-frame zero scan. Peak records the maximum whole-process high-water mark of a non-cold worker. JS and Wasm sizes exclude Node and moonrun. The final column sums process wall time, including warmups, file I/O, validation, serialization and launches.

| Build | Hot ms p50/p95 | MiB/s p50/p95 | Cold ms p50/p95 | Peak MiB | File bytes | Worker seconds |
|---|---:|---:|---:|---:|---:|---:|
| nativeA | 13.192/15.657 | 288.511/295.216 | 13.210/19.061 | 21.449 | 456192 | 37.24 |
| nativeB | 13.159/14.269 | 282.132/299.696 | 13.324/17.602 | 21.375 | 457216 | 37.18 |
| jsA | 15.687/21.731 | 236.218/257.850 | 51.593/57.725 | 67.992 | 84604 | 54.51 |
| jsB | 15.056/20.900 | 235.789/257.021 | 52.721/58.381 | 68.602 | 92616 | 53.70 |
| wasmA | 6.381/7.202 | 642.687/661.867 | 24.741/27.721 | 76.305 | 39548 | 175.41 |
| wasmB | 6.783/7.751 | 604.505/626.802 | 24.055/25.753 | 75.926 | 39598 | 175.69 |
| wasm-gcA | 12.081/14.560 | 296.862/303.768 | 22.979/24.786 | 134.777 | 29206 | 190.48 |
| wasm-gcB | 11.629/13.470 | 306.724/324.006 | 22.626/24.434 | 134.770 | 30414 | 188.90 |
| node | 4.766/13.863 | 859.872/896.337 | 49.526/57.062 | 58.145 | 4740 | 21.90 |
| c | 2.159/2.666 | 1911.553/1977.156 | 6.368/8.375 | 14.570 | 159744 | 5.90 |

The sample is workload-specific. The process wall times include runtime overhead, in particular moonrun byte transfer. Browser performance, arbitrary geometry speed, end-to-end video delivery and general language superiority are untested.
