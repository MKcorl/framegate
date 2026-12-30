# Real input A/B check

Run from a clean temporary directory with no existing real.json. Arguments are the two package roots and one or more locally available video files. Use trusted, bounded short videos only. Each package supplies scan.mbt, framegate.mbt, moon.mod and moon.pkg.

```sh
python real.py BASELINE_DIR CANDIDATE_DIR public.webm [other-local-files...]
```

The script compiles each scanner to JS with the same release mode, decodes each input once with FFmpeg to 160 × 90 grayscale using area scaling and passthrough timing, then sends the same bytes to each implementation. Predecode, process startup, I/O and witness comparison are outside the scan timer. Each video gets four serial blocks in AB, BA, AB, BA order. Each fresh process computes an initial reference, then records 18 calls and checks every field and frame after every call. Witnesses are compared byte-for-byte as JSON between all processes on that video. The first six recorded calls are warmups. Each median uses 48 post-warmup calls.

| Case | Input availability | Frames | Baseline p50 ms | Candidate p50 ms | Change |
| --- | --- | ---: | ---: | ---: | ---: |
| 0 | Public CC0 example | 301 | 8.520 | 5.278 | -38.1% |
| 1 | Private clip A | 300 | 8.827 | 5.383 | -39.0% |
| 2 | Private clip B | 300 | 9.765 | 5.177 | -47.0% |

Only case 0 is reproducible with public media. Exact inputs depend on the decoder version, scaling and source file. Compare the decoded input hash in real.json. The two private clips provide local checks only. Neither their contents nor their paths are included. This is a comparison of two versions of the same MoonBit JS scanner. It does not isolate which of the two source edits helped, estimate end-to-end savings or compare different languages.
