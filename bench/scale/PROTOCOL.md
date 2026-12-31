# Dual-scale seam review protocol

Fixed before evaluating the external GIFs on 2026-12-31. Base release [0.4.0](https://github.com/MKcorl/framegate/tree/v0.4.0). No retuning from either group.

## Question

Can an optional second measurement identify changes in a 1.5% seam decision due to downsampling? Do not change the 0.4.0 pass bit, evidence, peak/runner-up threshold, CLI defaults or playback. This study measures first-to-last luma only. It does not test motion, the full delivery contract, rights or perceived smoothness.

## Sets

- Development set D29 includes all 29 existing CC0 files in [the manifest](../loops/manifest.json). c144638471 is a known discrepancy, not a discovery. No re-encodes of earlier recordings enter the holdout.
- Holdout H uses externally authored silent GIF originals sampled by a separate person or process without inspecting scores. The selection protocol is pinned by SHA-256 09200adc0c11bd524d527c794d6723400288989259e56760c6f6422a352d35e0. Aim for four declared cycles and four one-way events with distinct creators, capped at 18 MiB in aggregate. Keep all eligible originals, missing cases and retrieval failures. Report shortfalls. No replacement based on QC results.
- X is the separately requested escalator GIF. It exceeds the sampling budget. Any original, repeated periods, remux or transcode are one lineage. Report its measurements separately.
- Do not mix originals, physical edits, creators' statements or missing human labels. External media and derivatives stay outside this repository and the Mooncakes module. Neither playback loop flags nor category membership supply labels.

## Locked methods

**Scope clarification before any H/X results.** The first D29 metadata check found an Opus track in c144638471. The no-sound inclusion requirement is for the new GIF sets. D29 is the entire original fixed roster, including containers with additional audio tracks. Only the video stream is selected in both FFprobe and FFmpeg. Nothing is remuxed or played. No selection or decision threshold changed.

Hash immutable inputs and record dimensions, track, frame count and integer endpoint timestamps with FFprobe. Allow one video stream, no sound, between 3 and 2,330 decoded frames, at most 4,096 pixels per side. For GIF inputs take one cycle. Record errors separately. Never silently switch frames, tracks or source versions.

1. Rerun FFmpeg on the original. Take first and last decoded frames, area scaling and gray8 at 640×360. Write and hash the full set of reference labels before running the methods on each group. Compute sum of absolute differences S with integers. Closed means 200 S ≤ 3 N × 255, N pixels. This is a fixed physical comparator sharing a decoder, not an independent human label. Separately count inputs smaller than 640×360, where upscaling cannot recover lost detail.
2. Independently decode the endpoints at 160×90 and 320×180. Compare MoonBit to exact Python arithmetic on the same bytes. Match source SHA, track, index, decoded count and timestamps across decodes. Unavailable values mean unassessed. On D29 also compare against the historical full scan. Never upscale a saved 160×90 witness to obtain a second observation.
3. Report 160 alone, 320 alone and 160 with a manual-review flag when the two disagree. Report false accepts per reference negative and false rejects per reference positive, raw counts of remaining unflagged errors, flagged cases and review burden. A flag does not correct a decision. A missing denominator stays undefined. Publish both regressions and gains. No generalization claim from D29 or small clustered strata.
   Cross-host D29 verification uses an independently recorded full scan on each runner and reports decoder drift from the historical Windows scan separately. The 0.4.0 validation already established platform-dependent FFmpeg pixel values.
4. Run time and memory experiments separately from correctness. Any optimization must retain exact decision and evidence parity. Preserve adverse results and avoid crediting decoder or orchestration speed to MoonBit.
