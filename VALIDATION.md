# FrameGate validation notes

## Three separate questions

1. Does the contract implementation match explicitly labeled inputs? Run `moon test --target js`. The [rule corpus](rules_test.mbt) varies one input at a time and checks the exact error set. Its 46 labeled cases cover video metadata (14 pairs), audio metadata (3 pairs) and 12 frame, size, duration and audio policy cases. The positive and negative examples are engineered checks, so passing them cannot establish a population error rate.
2. Can the collector handle real containers? Run the encoded tests in [CI](.github/workflows/stable_check.yml). A one-second picture with a 15-second soundtrack used to pass a 15-second minimum. A clean early EOF can survive full decoding even with only 11 of 30 frames. A stream-copy edit can decode 30 valid frames from a 45-packet table containing 15 discarded pre-roll packets. The latter is accepted only when the complete packet table and discard flags explain the discrepancy.
3. Do the measurements capture what a creator cares about? The comparisons below quantify agreement with independent measurements, not aesthetic quality. No customer approvals or paid orders are inferred.

## Public reproducible clip

First [restore the independent research tools](EVIDENCE.md#exercise-a-new-binary) in a disposable copy. Use [CC Logo Loop animation.webm](https://commons.wikimedia.org/wiki/File:CC_Logo_Loop_animation.webm), Ryan Junell and Creative Commons, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Download the original 5,602,067-byte WebM from that page. The video is not redistributed in this repository. The script pins SHA-256, checks VP9 and 30 fps, and independently computes first-frame luma distances over 301 frames with NumPy. Both methods share the FFmpeg decoder. Use Python 3.10+ and NumPy 1.22+ for this optional test.

```sh
moon build --target js
python scripts/public-check.py "CC_Logo_Loop_animation.webm"
node framegate.mjs examples/cc-loop.json "CC_Logo_Loop_animation.webm"
```

The second command verifies the result. The last command intentionally exits 2. Measured peak and seam are 13.21% and 7.86% at 160×90, and 13.30% and 7.99% at 256×144. Only the seam exceeds the example delivery limit of 1.5%. This does not imply the source has a defect.

The [measured batch](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/public.json) repeats this one file twice per invocation of scripts/preflight.mjs. The test alternates order, discards one warm-up pair, and retains ten runs per path. Milliseconds include Node, probing, decoding and reporting on Windows, with the JS build of the MoonBit core. Quick p50/p95 was 2487/2570 ms, scan p50/p95 was 1975/2944 ms. The scan path skips a separate frame-count pass. Its median was lower here, while the worst observed batch was slower. Ten samples give a coarse tail estimate. This comparison cannot establish a language speed advantage. The [same-algorithm backend comparison](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/README.md) excludes decoding.

The [optimized rerun](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/public-optimized.json) retains the same protocol. Quick p50/p95 was 2486/2759 ms and scan p50/p95 was 2388/2509 ms. The smaller median gap and variation in the slow tail make a general end-to-end claim unwarranted. For timing inside the scanner alone, see the [decoded video check](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/real.md).

## Private creator sample and ablation

Two revisions of one 1080p motion graphic and 30 original 4K procedural exports were tested locally. Each has 300 frames. The 30 files were matched to previous render hashes. Source media, file identifiers and evidence remain private. All 32 met the metadata requirements. A separate FFprobe and NumPy workflow measured every frame before comparing the outputs. It used the same motion and seam formulas, area resizing and preset limits. This is a development set, with no independent human panel or held-out estimate.

| Method | False accepts / 10 negatives at 160×90 | False rejects / 22 positives at 160×90 | False accepts / 8 negatives at 256×144 | False rejects / 24 positives at 256×144 |
| --- | ---: | ---: | ---: | ---: |
| Metadata alone | 10 | 0 | 8 | 0 |
| Five samples at 32×18 | 0 | 4 | 0 | 6 |
| All frames at 128×72, experimental | 1 | 1 | 1 | 3 |
| All frames at 160×90 | 0 | 0 | 0 | 2 |

At 256×144, checking five positions instead of all frames at that **same resolution** caused one extra rejection. Thus resolution and sampling both matter. Against that reference, the five-frame motion rule missed no negatives out of 7 and rejected 7 of 25 positives. Its seam rule missed the single negative and rejected none of 31 positives. The all-frame 160×90 motion rule missed 0/7 and rejected 2/25. The seam rule missed 0/1 and rejected 0/31. A motion rejection masked the five-frame seam miss in the overall result. Other metadata rules have no negative examples in this private set.

The 160×90 match checks arithmetic under the same measurement definition. The scale was selected during development. Two clips cross the threshold when resolution changes. In particular the first 1080p revision measures 4.79% at 160×90 and 5.03% at 256×144. The second measures 9.54% and 9.71%. Do not use these counts to predict marketplace approval.

## Why the scanner keeps three frames

For equally sized frames the maximum of the sum of absolute differences also maximizes its normalized mean. The earliest maximum among interior frames plus the two endpoints preserves both peak and seam exactly. The per-frame sum is bounded by 14,400 × 255. Tests exhaustively compare full and reduced reports on 168 deterministic sequences. The additional time-series diagnostics cannot be reconstructed from three frames.

The scanner records exact repeated-frame runs. A separate MoonBit pass counts consecutive changes above 0.1%, computes their nearest-rank p90 and tracks the largest local change from the first frame on an 8×5 grid. Diagnostic hints flag activity on at most 10% of transitions and local changes of at least 10% and four times the global peak. These heuristics do not change a profile. A single flash can pass the legacy peak-only contract, uniformly panning stripes can fail an absolute seam threshold, and localized motion can be diluted by averaging. Grayscale also misses equal-luminance color changes.

## Follow-up regressions

The measurements above predate the final boundary fixes. A full scan of at least four frames now supplies the second-largest delta in the probe. If just one frame reaches the motion floor, the report includes `frame.isolated`. A short burst of two frames can still pass. A 40-second 30 fps test exceeded the earlier 16 MiB raw buffer. The limit is now 32 MiB and the 1,200-frame regression passes. Rotation fields accept numbers and numeric strings, normalized modulo 360. When a track has no explicit frame count, strict decoding and full scans also require a measurable video packet span within the time limits. None of these heuristics establishes perceptual quality.

## Reuse and scope

MoonBit owns the profile checks, frame witnesses, motion, seam, activity, temporal statistics and batch summary. Node handles local paths, output and process orchestration. FFmpeg and FFprobe perform decoding and container inspection. Both are external dependencies under their respective build licenses. No media parser, third-party video or competitor implementation is vendored. This original Apache-2.0 project uses AI assistance for code, test design and documentation. Review the exact profile and limitations before adopting the results.
