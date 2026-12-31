# Vision diagnostics • experiment design

Base: [v0.5.1](https://github.com/MKcorl/framegate/tree/5a820c605b882c4b48108709ba41ee5ef5b4b6e5). The candidate adds an opt-in signal report. No changes to profile thresholds, old decisions, replay, presets or evidence versions. A positive signal is a reason to inspect the named phenomenon, never a contract decision.

## Comparisons fixed before evaluation

Use consecutive 160 × 90 luma planes in presentation order. Only 3–900 complete planes are valid. Compare on identical bytes, with no sample substitutions or fitted thresholds. Exclude unknown physical targets per axis, keep every case in the output. Report true positives, false positives, true negatives and false negatives, with no score for an empty denominator.

- Exposure reversal: at least one pair of consecutive global steps with opposite signed median changes of at least 8 luma levels, each supported within ±3 levels by at least 75% of pixels. Compare with a simple opposite signed mean-step detector at the same amplitude. The old product has no flicker class. Isolate the effect of global median correction by applying the old 1.5% and 5% tests to uncorrected and corrected first-relative differences.
- Structural discontinuity: per 10 × 10 cell use spatial Sobel L1 gradient differences with a 16-level floor, divided by total gradient magnitude plus a 16-level stabilizer per pixel. Require 12 changed samples and a score at least 0.30, above 1.5 times the same cell's local reference plus 0.08. Use the upper median over up to three steps at either end, counting a shared step once. Compare with strict endpoint difference > 0.015. A plain luminance change can still violate that original contract.
- Sustained translation: require a supported local match (10 × 9 blocks, 8 directions, one or two pixels) in adjacent blocks and consistent direction over at least two successive steps. Compare with second largest first-relative difference ≥ 0.05 and separately with matches in at least two steps without a continuity requirement. These are proxies for different physical hypotheses, not interchangeable definitions of subjective movement.

## Independent inputs

Use the generator and physical targets described in [the controls](../scripts/vision-protocol.md). No ratings or observer packages enter these comparisons. For an additional stress suite, use the preselected 21 files of the [D29 archive](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/loops/manifest.json) listed in the [allowlist](../scripts/vision-field.mjs). No selection by measured scores. Record a digest of every input and compare all applicable backend outputs. Use the first 9 decoded video frames in original order without labels. Use the first frame as texture for each of four 9-frame controls:

1. A static texture with alternating +24-level clipped illumination. Exposure reversal only.
2. A 24 × 24 constant-position patch with independent bounded ±4-level pixel noise. No intentional movement, reversal or structural seam.
3. A translated window on the same texture, shifting one pixel a step for four steps then retracing exactly. Sustained translation with a closed endpoint. The seam label checks position only. Reversing direction can be conspicuous in playback. The synthetic suite also tests velocity, so the scores are kept separate.
4. A hard local replacement of the central 32 × 24 area by the inverted texture after four frames. One discontinuity. No sustained translation.

All are stress tests of known operations. An operation can be nearly invisible on a flat or symmetric texture. The 84 variants share 21 parent frames. They are neither independent scenes nor human ratings. The originals belong to previously used engineering data. The two historical regression workflows keep their own unchanged, separate D29 checks. No acceptance or generalization estimate follows from any of these comparisons.

Record all signal regressions and unchanged failures. Do not train or adjust thresholds on the outcomes. In particular, the new CLI cannot use evidence of motion to rescue a failed contract. Any change to production acceptance needs separate validation.
