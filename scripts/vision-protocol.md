# Physical fixture protocol v1

This is a small, fixed synthetic test of three distinct physical properties. Labels were assigned from the scene operations before inspecting detector code, thresholds or predictions. They describe what the generator did. They do not estimate human preferences, safety, real-world error rates or a delivery pass rate.

## Reproduce

From the repository root run `node scripts/vision-cases.mjs` for a JSON manifest with labels and per-clip raw SHA-256 hashes. The command uses Node built-ins, writes to stdout and reads no media. To obtain pixels in memory:

```js
import { cases } from './scripts/vision-cases.mjs'
for (const { id, raw, flicker, seam, motion } of cases()) {
  const frames = raw.length / (160 * 90)
  console.log(id, frames, flicker, seam, motion)
}
```

- Each raw Buffer contains 160 × 90 unsigned 8-bit gray pixels per frame in display order, row-major, tightly packed, without headers or timestamps. Timing below uses zero-based frame indices. No frame rate is assumed.
- There are 38 clips, 2,043 frames and 29,419,200 raw bytes in total. The range is 3 to 900 frames. The noise and background use xorshift32 with base seed `0x56d34b91`. Noise streams restart from a deterministic frame-specific seed. Paired cases share these fields.
- Ordered SHA-256 is `1d49871dcfef76734c94265ff6e0a1b7faf3f49ae054f4accbb4cec7d9596ba8`. For each case append UTF-8 `JSON.stringify([id, frames, flicker, seam, motion]) + "\n"` and then the raw bytes to one hash. The generator checks the digest on every call. Changes to pixels, labels, order or IDs require a new version for comparison.

## Primary reference and scoring

The primary comparison for each detector is its binary output against **all** non-null generator labels for that property. One clip gets one vote regardless of length. Record every prediction by ID, including null-labelled rows. Report TP, TN, FP, FN, FP / actual negatives and FN / actual positives separately for each property. A missing prediction or processing error on a labelled case must be reported as an incomplete run. Never silently drop it or convert it to a negative. Do not pool the three properties into one accuracy or infer a final product decision.

| Property | True | False | Unscored | Scored |
| --- | ---: | ---: | --- | ---: |
| flicker | 11 | 26 | F11 | 37 |
| seam | 12 | 26 | none | 38 |
| motion | 15 | 22 | C05 | 37 |

- **Flicker** means a brief global exposure excursion returning to baseline or repeated alternating global exposure. A pulse at the first frame counts in cyclic playback. Smooth changes, a one-way exposure step and scene edits with constant illumination are negative. The one-code alternation is physically present even if imperceptible. F11 only illuminates a small stationary region, so the global interpretation is left open.
- **Seam** means a structural discontinuity from the end back to the start, including an abrupt trajectory reversal at the join. Normal motion across a smooth periodic wrap is negative even if the two endpoint images differ. Pure light changes and resampled noise are negative. M08 and M09 use a deliberately spliced trajectory with opposing one-sided velocities and no intended bounce.
- **Motion** means a spatially coherent foreground object translating over successive frames in at least one sustained interval. It can coexist with holds, cuts in the loop or changing exposure. A single relocation, brief inserted still, random grain or exposure changes alone are negative. C05 moves the entire field, so the local-motion interpretation is left open. A true motion label indicates the presence of movement. Unlike a true defect flag it can be desirable.

Thresholds and detector policy should be frozen before evaluation. Publish any subsequent tuning as development on this set and use fresh data for further blind claims. Related variants share backgrounds and trajectories. Clip counts are descriptive and the rows are correlated.

## Fixed cases

The three label columns use 1 for true, 0 for false, and ? for null. Each clip has 32 frames unless specified. The normal marked foreground is 39 × 25 pixels, the tiny one 5 × 5, and the weak one differs by three gray levels from a flat field. The orbit uses periodic cubic quarter-waves, with the endpoint excluded. All exposure shifts are additive in gray codes.

| ID | Flicker | Seam | Motion | Operation |
| --- | ---: | ---: | ---: | --- |
| S01 | 0 | 0 | 0 | Flat field, 3 frames |
| S02 | 0 | 0 | 0 | Static textured scene with the orbit object held at phase zero |
| S03 | 0 | 0 | 0 | S02 with fresh noise up to ±5 per pixel |
| S04 | 0 | 0 | 0 | S02 with fresh noise up to ±29 per pixel |
| S05 | 0 | 0 | 0 | S02 with sparse noise up to ±57, about one pixel in 61 |
| F01 | 1 | 0 | 0 | S01 with +40 on the middle frame |
| F02 | 1 | 0 | 0 | S02 with +40 at frame 13 |
| F03 | 1 | 0 | 0 | S02 with −40 at frames 13 and 14 |
| F04 | 1 | 0 | 0 | S02 with −40 at frame 0 |
| F05 | 1 | 0 | 0 | S02 alternating −18 and +18 every frame |
| F06 | 1 | 0 | 0 | S02 alternating 0 and +1 every frame |
| F07 | 1 | 0 | 0 | S04 with alternating four-frame blocks of +9 and −9 |
| F08 | 0 | 0 | 0 | Linear exposure ramp from −31 to +31 |
| F09 | 0 | 0 | 0 | One smooth exposure cycle of amplitude 32 over 48 frames |
| F10 | 0 | 0 | 0 | Exposure increases by 40 once at frame 16 and stays there |
| F11 | ? | 0 | 0 | +40 in a stationary 24 × 16 region for frame 13 only |
| C01 | 0 | 1 | 0 | Cut to a horizontal reflection at frame 16, histogram preserved |
| C02 | 0 | 0 | 0 | Same reflection inserted at frames 8 through 23 |
| C03 | 0 | 1 | 0 | A tiny stationary object appears at frame 16 near the right edge |
| C04 | 0 | 0 | 0 | A single reflected frame inserted at index 13 |
| C05 | 0 | 1 | ? | Global one-pixel-per-frame cyclic spatial scroll, abruptly reset on playback |
| C06 | 0 | 1 | 0 | Foreground teleports once between the two endpoints of M05 |
| M01 | 0 | 0 | 1 | One complete foreground orbit |
| M02 | 0 | 0 | 1 | M01 advanced by eight frames modulo the period |
| M03 | 0 | 0 | 1 | Tiny orbiting foreground |
| M04 | 0 | 0 | 1 | Weak orbiting foreground |
| M05 | 0 | 1 | 1 | Linear traverse from x = 24 to x = 134, then wrap |
| M06 | 0 | 1 | 1 | Same traverse with the tiny foreground |
| M07 | 0 | 1 | 1 | Same traverse with the weak foreground |
| M08 | 0 | 1 | 1 | Parabolic out-and-back path, velocity reverses abruptly at the join |
| M09 | 0 | 1 | 1 | M08 with the starting pose repeated at the end, 33 frames |
| M10 | 0 | 0 | 1 | 900 frames, one 64-step orbit from index 776 to 840 with long holds |
| M11 | 0 | 0 | 1 | A 24-step orbit with eight extra held frames halfway through |
| X01 | 1 | 0 | 1 | M01 plus the F05 alternation |
| X02 | 1 | 1 | 1 | M05 plus the F02 pulse |
| X03 | 1 | 1 | 0 | C01 plus the F05 alternation |
| X04 | 1 | 1 | 1 | M06 plus noise up to ±12 and the F03 dip |
| X05 | 0 | 0 | 1 | M01 behind a static 32-pixel-wide central occluder |

## Paired diagnostics

Use these fixed comparisons to explain errors alongside the complete counts. They add no extra votes.

- S01/F01 and S02/F02 test pulse presence. S04/F07 keeps the noise field fixed while changing exposure. F08–F10 separate changes in brightness from flicker.
- C01/C02/C04 separate a broken join from an interior edit. C06 and M05 share identical first and last frames, while only M05 has sustained translation.
- M01/M02 shift the same motion relative to the join. M01/M05, M03/M06 and M04/M07 contrast periodic and discontinuous tracks at three signal strengths. M08/M09 isolate the risk of relying on endpoint equality alone.
- M01/X01, M05/X02 and C01/X03 add exposure changes without changing the structural or motion labels. M10 tests sensitivity to temporal sampling. X05 tests partial occlusion.

Synthetic objects do not model authentic footage, compression, variable frame timing or observer judgement. The tiny, weak, late and direction-only cases deliberately test physical presence below or outside potentially useful operating ranges. Keep them visible even when a detector intentionally ignores those signals.
