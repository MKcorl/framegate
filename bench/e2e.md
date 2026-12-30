# End-to-end preflight on Windows x64

[Raw trials](e2e-windows.json) · [Runner](e2e.py) · [Offline verifier](verify_e2e.py) · [Separate scanner benchmark](README.md)

On this machine the native CLI took **39.3% less median time on the public 1080p WebM**, 387 ms versus 638 ms for JS release. The reduction on one local 4K export was **22.8%**. These are end-to-end observations of different CLI architectures. FFmpeg still decodes and scales the videos. These timings cannot isolate the language effect.

This rerun covers the privacy and evidence fixes in [1a4fec8](https://github.com/MKcorl/framegate/commit/1a4fec8136260621d8f586484e9956eb7e036aed). [The first complete run](https://github.com/MKcorl/framegate/tree/7422035/bench) remains available, including its raw data. The first run measured a 38.6% saving on the public file and 22.5% on the local 4K export.

## Wall time per invocation

Milliseconds, median / nearest-rank p95 over 21 timed rounds per target. File counts are per invocation. Native throughput shows nearest-rank p5 (slow tail) and p50 in files/s. The raw JSON also reports throughput p95, which is the fast tail and must not be interpreted as a worst case.

| Workload | Files | Stable JS debug | Stable JS release | Native release | Median saving vs JS release | Native files/s p5 / p50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Metadata only | 1 | 210 / 231 | 214 / 224 | 66 / 72 | 69.0% | 13.85 / 15.08 |
| Mixed durations | 6 | 711 / 736 | 699 / 736 | 320 / 338 | 54.3% | 17.74 / 18.78 |
| Full scan, movement and still | 2 | 617 / 633 | 620 / 649 | 258 / 267 | 58.5% | 7.50 / 7.76 |
| Strict decode with sparse samples | 2 | 533 / 550 | 529 / 545 | 365 / 378 | 31.1% | 5.29 / 5.48 |
| CC0 VP9 1080p scan | 1 | 654 / 694 | 638 / 658 | 387 / 403 | 39.3% | 2.48 / 2.58 |
| Local 1080p H.264 pair | 2 | 1140 / 1177 | 1113 / 1145 | 691 / 701 | 37.9% | 2.85 / 2.89 |
| First local 4K H.264 export in filename order | 1 | 1266 / 1356 | 1251 / 1355 | 966 / 1041 | 22.8% | 0.96 / 1.03 |

The first seven versus last seven timed 4K rounds shifted from 1217 to 1259 ms for JS release and 937 to 980 ms for native. Native finished first against JS release in 21/21 paired 4K rounds and 21/21 public-file rounds. Rotating order reduces ordering bias but cannot remove thermal or cache drift.

## What was measured

- Stable [dcf84ef](https://github.com/MKcorl/framegate/commit/dcf84ef5e1640e76082928e7515c35a7ce22c50d) used its unmodified preflight.mjs. The runner staged its default debug JS bundle and a separate release build of that same revision. Native used [1a4fec8](https://github.com/MKcorl/framegate/commit/1a4fec8136260621d8f586484e9956eb7e036aed) with MSVC 19.44, release mode. Scanner and temporal algorithms were unchanged. The release binary was 987,648 bytes. The two JS bundles were 430,862 and 416,472 bytes, excluding the Node runtime and collector. All targets require external FFmpeg tools.
- Windows 11, Intel Core Ultra X7 358H, Python 3.12.9, moonc 1.0.0-rc3+59b6157b9, Node 26.8.1, FFmpeg and ffprobe 9.0.1. One machine, sequential runs, fixed seed 20261230. Each block of three timed rounds places each target once in each position. Each invocation starts a fresh process. First observations are recorded separately, with no attempt to flush caches. P95 is the 20th ordered observation and can be noisy.
- The timer starts before process creation and ends after exit and stdout/stderr capture. It includes all child processes, probes, relevant decodes, motion analysis, rule evaluation and JSONL output. It excludes building, fixture creation, result validation, optional report folders and evidence I/O. The original preflight starts additional Node processes for profile validation, scanning and decisions. Native calls the same MoonBit logic in-process. A persistent, single-process Node design could change the result.
- Every invocation checks exit status, file order, verdicts, finding details and scan fields against a common reference. Numbers allow absolute or relative tolerance of 1e-12 and equivalent numeric spelling in details. The four synthetic groups and CC0 use fixed expected verdicts. The final two groups only check agreement. All 462 invocations (990 file reports including first observations) passed these checks. The separate parity suite also compares evidence fields and replays both directions.
- The public WebM is hash-pinned in [VALIDATION.md](../VALIDATION.md). The private inputs are excluded. Their aggregate results are local observations and cannot be independently reproduced from this repository. In a separate compatibility check, 32 original exports matched the stable saved reports, evidence data and input order (21 passed, 11 rejected). This provides no ground truth for subjective quality or error rates.

## Process-tree memory on Windows

[Separate runner](e2e_memory.py) · [90 raw observations](e2e-memory-windows.json)

Median peak committed MiB over six balanced invocations per case and target, including decoder processes. This measures Windows Job Object PeakJobMemoryUsed. It differs from resident memory and excludes the Python harness. Each CLI joins its own job before execution. The harness checks membership, waits for the tree to finish and checks the same outputs again. Console helpers can also be counted. Latency was measured separately without this instrumentation.

| Workload | JS debug | JS release | Native release |
| --- | ---: | ---: | ---: |
| Metadata | 47.31 | 46.76 | 24.92 |
| Scan pair | 63.12 | 62.94 | 43.62 |
| CC0 | 127.20 | 126.90 | 115.73 |
| Local 1080p pair | 189.05 | 188.99 | 175.88 |
| Local 4K | 535.52 | 535.41 | 524.43 |

The 4K reduction against JS release was 2.05%. These measurements cannot attribute the job peak to a specific child or predict memory use outside Windows. To repeat, run 64-bit Windows CPython 3.12 with `python -B bench/e2e_memory.py memory.json --native dist/framegate.exe --baseline ../framegate-stable --rounds 6` and the same optional clips as the latency run.

## Reproduction

From this branch, build the [native CLI](../NATIVE.md) and stage the stable source separately. Use Python 3.10+, Node 22.3+ and FFmpeg with libx264. Use `dist/framegate.exe` on Windows. Use fresh output names.

```sh
git worktree add --detach ../framegate-stable dcf84ef
(cd ../framegate-stable && moon build --target js && moon build --target js --release)
python scripts/build-native.py
python bench/e2e.py timings.json --native dist/framegate --baseline ../framegate-stable --rounds 21
python bench/verify_e2e.py timings.json --rounds 21
python bench/verify_e2e.py bench/e2e-windows.json --only tiny batch scan strict cc kv stock --rounds 21 --kv-count 2 --stock-count 1 --memory bench/e2e-memory-windows.json
```

The default run uses four public synthetic groups. Add `--cc original.webm` for the pinned file, `--kv a.mp4 b.mp4` or `--stock clip.mp4` for your own inputs. If the baseline option is omitted the runner uses both JS builds from the current checkout. Only full reruns check output equivalence. Offline verification checks completeness, seeded order, exits, selected hashes and recomputed summaries. Compiler output and generated fixture hashes may change with tool versions.
