# Visual diagnostics • engineering results

Use the [reproduction guide](vision.md). Each entry below is **false alarms / negatives** followed by **misses / positives**. All values count clips per property. A false alarm here is a signal mismatch, independent of the delivery decision. The released baseline uses 160 × 90 endpoint difference > 1.5% and second-largest first-relative difference ≥ 5%. Its code is unchanged. It has no flicker class. The separate mean-step comparator tests the same 8-level reversal amplitude without spatial support.

| Signal or comparison | 38 physical controls | 24 additional controls | 84 recorded-texture variants |
| --- | --- | --- | --- |
| Flicker · adjacent mean reversal | 0/26 · 5/11 | 0/15 · 6/8 | 0/63 · 0/21 |
| Flicker · supported median reversal | 0/26 · 5/11 | 0/15 · 7/8 | 0/63 · 0/21 |
| Flicker · reversal or cyclic pulse | 0/26 · 3/11 | 0/15 · 6/8 | 0/63 · 0/21 |
| Structural seam · 0.5.1 difference | 9/26 · 4/12 | 8/17 · 0/7 | 0/63 · 3/21 |
| Structural seam · subtract median offset | 4/26 · 4/12 | 4/17 · 0/7 | 0/63 · 3/21 |
| Structural seam · local gradients | 6/26 · 2/12 | 3/17 · 0/7 | 0/63 · 0/21 |
| Motion · 0.5.1 difference | 11/22 · 13/15 | 8/13 · 6/11 | 21/63 · 18/21 |
| Motion · subtract median offset | 5/22 · 15/15 | 3/13 · 8/11 | 0/63 · 18/21 |
| Motion · two matched steps | 2/22 · 4/15 | 0/13 · 0/11 | 4/63 · 0/21 |
| Motion · directional chain | 0/22 · 6/15 | 0/13 · 0/11 | 0/63 · 0/21 |

**Limits.** The 38 controls omit one ambiguous flicker label and one motion label. The second suite omits one flicker label. That suite was used to [reject an extension](vision-extension.md), so it is no longer an untouched benchmark. The 84 variants derive from 21 CC0 still frames and only test known transformations. The 21 original nine-frame sequences were processed separately without labels. The texture test defines seam closure by position. The synthetic suites also include changes in velocity. No scores are pooled. No observer responses, customer approvals or test-driven threshold changes enter this comparison.

**What failed.** Cyclic pulses helped on the first suite but the resulting detector missed six of eight flicker events on the second, tying the simple mean comparator in total errors. Fast or weak motion can be missed. Requiring a chain eliminated two false alarms on the first suite at the cost of two more misses than the two-match comparator. Local gradients missed M07 and M09 and flagged six continuous examples. Subtracting a median offset alone lost motion sensitivity. Exact error IDs are in each output's `scores`. These trade-offs are why the signals are advisory.

**Portability.** On Windows, native, JS, Wasm and Wasm GC release builds matched on every input hash and output value (38 + 24 + 105 rows). The product workflow checks the two synthetic suites against pinned result digests. The research workflow records host-specific FFmpeg hashes because different decoders or scalers may produce different samples. Neither experiment measures a language advantage.

## Encoded conflicts

The native integration test encodes three additional cases. A uniform two-frame brightening passes the old motion check and gets `possible_light_only`. A small translating square still fails and gets `subthreshold_translation`. A small local cut below the global seam threshold gets `local_seam`. The tests compare every audit with strict scan output and check that disabled rules raise no flags. This identifies reasons for human inspection. It does not repair automatic false passes or false rejections.

## End-to-end cost

Local measurements below refer to [8000d78](https://github.com/MKcorl/framegate/commit/8000d788613feef8c4ad199bf182d96538f001b4), before adding the CLI review list. For the current revision use the per-host `vision-*` workflow artifacts. Windows x64, moonc 1.0.0-rc3, MSVC release. One excluded warm-up per arm and workload. Twelve timed repetitions on the bundled samples use balanced order. Values in milliseconds are p50 / nearest-rank p95, including CLI launch, file I/O and external processes. The help command excludes FFmpeg.

| Task | Released 0.5.1 | Candidate, unchanged entry | Candidate, added diagnostics |
| --- | ---: | ---: | ---: |
| Help | 26.8 / 30.9 | 27.5 / 29.6 | same executable |
| Loop | 174.5 / 187.5 | 169.4 / 201.3 | 174.4 / 183.1 |
| Three clips | 467.0 / 515.9 | 455.3 / 469.0 | 467.7 / 490.1 |

The median paired cost of adding diagnostics to the same build was +3.3% on three clips. Executable sizes were 1,088,000 and 1,128,960 bytes. The strict reports matched byte for byte and the diagnostic audits matched their strict counterparts.

A separate set of 12 Windows repetitions used the process peak working set from GetProcessMemoryInfo. Three-clip p50 / p95 MiB were 15.223 / 15.273, 15.229 / 15.316 and 15.275 / 15.340 in the same order. Shared resident pages are included, FFmpeg and ffprobe subprocesses are excluded. The small differences do not establish a memory improvement.

An additional local run used the same 21 sources as full silent video-stream copies, 1,576 frames altogether. With six balanced repetitions, p50 / p95 seconds were 4.018 / 4.042, 4.058 / 4.109 and 4.110 / 4.237 respectively. The paired diagnostic overhead was +2.1%, slower in all six pairs. All 21 audits matched, all failed the chosen 1080p contract, and none were unassessed. This checks compatibility on real inputs, not human quality or acceptance rates. These local timings are observations on one host. The public timing script covers the bundled clips. No performance win over other languages is claimed.
