# End-to-end preflight on Windows x64

[Raw trials](e2e-windows.json) · [Runner](e2e.py) · [Offline verifier](verify_e2e.py) · [Separate scanner benchmark](README.md)

On this machine, the native CLI reduced median elapsed time by **38.6% on the public 1080p WebM**, from 646 to 397 ms against the release JS baseline. On one private 4K export the reduction was **22.5%**. Both measure a change to the CLI architecture. FFmpeg still decodes and scales the same videos. The timings cannot isolate a language effect.

## Wall time per invocation

Milliseconds, median / nearest-rank p95 over 21 timed rounds per target. File counts are per invocation. Native throughput is the median of individual files-per-second observations.

| Workload | Files | Stable JS debug | Stable JS release | Native release | Median saving vs JS release | Native files/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Metadata only | 1 | 213 / 238 | 214 / 231 | 68 / 74 | 68.2% | 14.72 |
| Mixed durations | 6 | 709 / 771 | 721 / 744 | 324 / 357 | 55.1% | 18.54 |
| Full scan, movement and still | 2 | 628 / 661 | 618 / 656 | 261 / 277 | 57.8% | 7.67 |
| Strict decode with sparse samples | 2 | 530 / 562 | 543 / 617 | 373 / 402 | 31.3% | 5.36 |
| CC0 VP9 1080p scan | 1 | 658 / 677 | 646 / 668 | 397 / 410 | 38.6% | 2.52 |
| Local 1080p H.264 pair | 2 | 1174 / 1252 | 1150 / 1187 | 710 / 763 | 38.2% | 2.82 |
| First local 4K H.264 export in filename order | 1 | 1259 / 1339 | 1237 / 1380 | 959 / 1049 | 22.5% | 1.04 |

## What was measured

- Stable [dcf84ef](https://github.com/MKcorl/framegate/commit/dcf84ef5e1640e76082928e7515c35a7ce22c50d) used its unmodified preflight.mjs. The runner staged its default debug JS bundle and a separate release build of that same revision. Native used [b00cdbc](https://github.com/MKcorl/framegate/commit/b00cdbc8fe1a7340bd2afd60283e427adedde9f5) with MSVC 19.44, release mode. Scanner and temporal algorithms were unchanged. The release binary was 946,176 bytes. The two JS bundles were 430,862 and 416,472 bytes, excluding the Node runtime and collector. All targets require external FFmpeg tools.
- Windows 11, Intel Core Ultra X7 358H, Python 3.12.9, moonc 1.0.0-rc3+59b6157b9, Node 26.8.1, FFmpeg and ffprobe 9.0.1. One machine, sequential runs, fixed seed 20261230. Each block of three timed rounds places each target once in each position. Each invocation starts a fresh process. First observations are recorded separately, with no attempt to flush caches. P95 is the 20th ordered observation and can be noisy.
- The timer starts before process creation and ends after exit and stdout/stderr capture. It includes all child processes, probes, relevant decodes, motion analysis, rule evaluation and JSONL output. It excludes building, fixture creation, result validation, optional report folders and evidence I/O. The original preflight starts additional Node processes for profile validation, scanning and decisions. Native calls the same MoonBit logic in-process. A persistent, single-process Node design could change the result.
- Every invocation checks exit status, file order, verdicts, finding details and scan fields against a common reference. Numbers allow absolute or relative tolerance of 1e-12 and equivalent numeric spelling in details. The four synthetic groups and CC0 use fixed expected verdicts. The final two groups only check agreement. All 462 invocations (990 file reports including first observations) passed these checks. The separate parity suite also compares evidence fields and replays both directions.
- The public WebM is hash-pinned in [VALIDATION.md](../VALIDATION.md). The private inputs are excluded. Their aggregate results are local observations and cannot be independently reproduced from this repository. In a separate untimed comparison, 32 original exports matched the stable saved reports, evidence data and input order (21 passed, 11 rejected). This is compatibility evidence. It provides no ground truth for subjective quality or error rates.

## Process-tree memory on Windows

[Separate runner](e2e_memory.py) · [90 raw observations](e2e-memory-windows.json)

Median peak committed MiB over six balanced invocations per case and target, including decoder processes. This measures Windows Job Object PeakJobMemoryUsed. It differs from resident memory and excludes the Python harness. Each CLI joins its own job before execution. The harness checks membership, waits for the tree to finish and checks the same outputs again. Console helpers can also be counted. Latency was measured separately without this instrumentation.

| Workload | JS debug | JS release | Native release |
| --- | ---: | ---: | ---: |
| Metadata | 47.83 | 47.21 | 24.91 |
| Scan pair | 63.27 | 62.98 | 43.78 |
| CC0 | 126.98 | 126.99 | 115.77 |
| Local 1080p pair | 188.89 | 188.73 | 175.47 |
| Local 4K | 535.53 | 535.82 | 524.26 |

The 4K reduction against JS release was only 2.16%. These measurements cannot attribute the job peak to a specific child or predict memory use outside Windows. To repeat, run 64-bit Windows CPython 3.12 with `python -B bench/e2e_memory.py memory.json --native dist/framegate.exe --baseline ../framegate-stable --rounds 6` and the same optional clips as the latency run.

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
