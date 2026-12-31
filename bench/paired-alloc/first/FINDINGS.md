# FrameGate 0.4.0 output allocation follow-up

Changing C from reusable output to one explicit allocation and free per call changed median paired time by -0.251%, below the predeclared 2% practical threshold in magnitude. Original MoonBit native time / heap C time was 6.778. MoonBit JS time / handwritten Node time was 3.541.

Observed on Intel(R) Core(TM) Ultra X7 358H, Windows-11-10.0.29728-SP0, Microsoft (R) C/C++ Optimizing Compiler Version 19.44.35230 for x64, MoonBit v1.0.0-rc3+59b6157b9 (2026-12-22), Node v26.8.1. The 130.5 s schedule ran 510 serial workers on 17 CC0 sequences and retained 6120 scans after warmup. Each worker checked all fields, including three planes. Both C modes used the same executable.

## Matched implementation ratios

Each row divides the first implementation’s time by the second’s. Higher than one means the first took longer. AB launches the numerator first. BA reverses the order. Adjacent uses only directly consecutive workers. p50 and p95 are median source effects. Intervals resample whole-source p50 effects. Primary C timings include release. Construction-only C timings still include acquiring the output.

| C timer | Time ratio | p50 | 95% resample interval | p95 | AB | BA | Adjacent |
|---|---|---:|---:|---:|---:|---:|---:|
| Full | nativeA/heap | 6.77814 | 6.13424–7.92766 | 6.34190 | 6.83139 | 6.73237 | 6.67251 |
| — | jsA/node | 3.54097 | 2.98042–4.07595 | 2.77149 | 3.55523 | 3.52671 | 3.54097 |
| Full | heap/static | 0.99749 | 0.99183–1.00544 | 1.01530 | 0.99292 | 1.00013 | 0.99732 |
| Full | nativeA/static | 6.56277 | 5.99079–8.10009 | 6.59273 | 6.59354 | 6.53314 | 6.56277 |
| Construct | nativeA/heap | 6.77876 | 6.13857–7.92893 | 6.34363 | 6.83178 | 6.73299 | 6.67314 |
| Construct | heap/static | 0.99740 | 0.99171–1.00535 | 1.01489 | 0.99287 | 0.99999 | 0.99725 |
| Construct | nativeA/static | 6.56288 | 5.99079–8.10022 | 6.59281 | 6.59354 | 6.53326 | 6.56288 |

## Three prespecified source-level sign tests

| Ratio | Numerator longer / shorter / tied | Exact two-sided p | Holm p | Nominal at 0.05 |
|---|---:|---:|---:|---|
| nativeA/heap | 17 / 0 / 0 | 1.52588e-05 | 4.57764e-05 | yes |
| jsA/node | 17 / 0 / 0 | 1.52588e-05 | 4.57764e-05 | yes |
| heap/static | 7 / 10 / 0 | 0.629059 | 0.629059 | no |

The tests assume independent source signs conditional on non-ties. Related subjects and host timing can violate that assumption. The bootstrap intervals describe sensitivity on this corpus.

## Per-source performance and whole-worker resources

Each throughput quantile uses MiB of input divided by the duration of an individual call. Entries are medians of 17 within-clip quantiles. The process maximum includes runtime and I/O. Wall time includes startup, checks, warmup and serialization. No extra cold probes ran.

| Arm | p50/p95 ms | p05/p50/p95 MiB/s | Max peak MiB | Worker p50/p95 ms |
|---|---:|---:|---:|---:|
| nativeA | 14.105/15.243 | 248.97/271.46/283.29 | 21.32 | 289.90/1338.36 |
| heap | 2.280/2.633 | 1567.15/1807.58/1923.52 | 14.60 | 56.45/117.22 |
| static | 2.294/2.895 | 1580.51/1804.58/1918.37 | 14.59 | 55.56/120.84 |
| jsA | 15.944/21.651 | 172.13/218.55/243.80 | 68.53 | 451.95/1632.25 |
| node | 5.063/14.248 | 259.31/804.30/866.80 | 57.61 | 198.51/366.19 |
| heap construct | 2.280/2.632 | 1567.53/1807.77/1923.52 | — | — |
| static construct | 2.294/2.895 | 1580.51/1804.61/1918.37 | — | — |

## Limits of the allocation control

* heap release p50/p95 was 0.300/1.600 µs. Zero ticks occurred on 37/1224 retained calls.
* static release p50/p95 was 0.000/0.100 µs. Zero ticks occurred on 843/1224 retained calls.

The C heap arm obtains one 172,848-byte contiguous result. The static arm reuses one slot. Both keep stack scratch and a separate baseline. Generated MSVC assembly preserved malloc, free, the indirect kernel calls and the matching timing boundaries. The timer overhead remains in both C arms. Allocator reuse, managed arrays, reference counting, JIT behavior and deferred collection can all differ. This measures these particular programs on already decoded frames. It establishes no intrinsic language ranking or end-to-end video speedup.
