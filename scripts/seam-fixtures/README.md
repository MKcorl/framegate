# Historical evidence for the v2 reader

These two gzip files contain the unedited v1 JSONL output from the native and Node writers at [78d5828](https://github.com/MKcorl/framegate/tree/78d58289475cc5a4ae2da446fa4d2cf7419cf7de). The [0.3.0 Node writer](https://github.com/MKcorl/framegate/tree/dcf84ef5e1640e76082928e7515c35a7ce22c50d) produced byte-identical Node records in the capture environment. The inputs are synthetic controls generated from gray planes. No creator files or human ratings were used.

The [test](../seam-test.mjs) pins SHA-256 for the decompressed bytes. It builds nine 30-frame FFV1 clips and verifies the decoded gray bytes. Each group varies the indicated sum by −1, 0 and +1. The first frame is black and the normalizer is 160 × 90 × 255 = 3,672,000. The independent reference uses integer arithmetic to round each v2 ratio once to binary64, ties to even. It reproduces the two historical divisions for v1. Score and verdict checks use no tolerance.

| Lines | Changed sum | Old observations | New expectations |
|---|---|---|---|
| 1–3 | Last frame, 55,080 (1.5%) | pass, reject, reject | pass, pass, reject |
| 4–6 | Two equal peaks, 73,440 (2%) | reject, reject, pass | reject, pass, pass |
| 7–9 | Second peak, 73,440 (2%) | reject, reject, pass | reject, pass, pass |

A replay must reproduce the original verdict, including the three historical false rejections. Keep v1 records unchanged. To obtain a new decision, inspect the original media with a v2 writer. Upgrade readers before distributing v2 evidence. The digest covers individual records and provides no proof of who wrote them. A party able to replace both data and result can recompute it.

## Run the portable test

Use Node 22 or later, FFmpeg with FFV1, ffprobe, MoonBit and a native compiler. On Windows use an x64 MSVC developer environment. From the repository root run the following commands.

```sh
moon build --target js
moon run tools/build/cli --target native --release --deny-warn
node scripts/seam-test.mjs
```

The migration test works without Git history. It also tests limits tightened by one binary64 step, zero to disable a rule, ordered mixed-version input and invalid records. Expect 10 generated clips, 36 inspected records, 168 verified replay rows and 220 rejected invalid replay invocations across both readers. Both scripts use only built-in Node modules for orchestration and independent checks.

Lines 2, 5 and 8 test re-digested version changes in both directions. On line 8 the old runner-up value is 0.019999999999999997, while v2 records 0.02. Only three frames are stored, so the reader cannot remeasure the runner-up from video. It can check whether the value is possible for an integer gray sum under the declared rule version. Additional controls change either the probe or scan alone, move both copies off the valid grid without changing the verdict, remove the required v2 scan or runner-up, or change the scan count, geometry or retained frame sizes.

The suite also decodes a three-frame clip in full and quick modes. It checks whether the claimed runner-up can coexist with the retained frames, rejects impossible trace ranges and fractional grayscale bytes, and exercises U+2028/U+2029 inside strings and integer-like metadata keys. Re-digested test inputs are synthetic consistency checks. The optional historical build separately writes the extended profile with each original implementation, then replays those files with both new readers.

## Rebuild the historical writers

This optional command additionally needs local Git objects for both pinned commits and the same current builds as above. It reads the historical build inputs into temporary directories, compiles the original writers and readers, compares the JSONL to the frozen records and checks that all old readers reject new-version evidence. It does not fetch history or modify the checkout. Use `--repo LOCAL_CHECKOUT` when the objects are in a separate clone.

```sh
node scripts/seam-fixtures/check-origin.mjs --exact
```

Capture used Windows x64, FFmpeg and ffprobe 9.0.1-full_build-www.gyan.dev, Node v26.8.1 and moonc v1.0.0-rc3+59b6157b9. Container byte counts in the evidence can vary with FFmpeg. On a different setup omit `--exact` to report byte differences while still checking scores, decisions and replay behavior. The frozen v1 files remain the compatibility reference.

The independent Python [migration test](https://github.com/MKcorl/framegate/blob/055219023d41943d99c0d796bb930be1c4bc6d61/scripts/seam-test.py) and [history check](https://github.com/MKcorl/framegate/blob/055219023d41943d99c0d796bb930be1c4bc6d61/scripts/seam-fixtures/check-origin.py) remain available at commit `0552190` for comparison.
