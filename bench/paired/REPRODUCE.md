# Reproduce the field experiments

Run from the repository root. The CLI builds use the [native prerequisites](../../NATIVE.md). The research scripts additionally use Python 3.12 and NumPy. The recorded installation used NumPy 2.5.3. The normal FrameGate CLI does not require NumPy. On Windows use a PowerShell prompt with the x64 MSVC build environment loaded. Keep output names new. Fixing a failed test by overwriting an earlier run would lose evidence.

## Check the archived records

```sh
python -I -B -X utf8 bench/paired/check_results.py
```

This checks source hashes, all 1,140 timing rows, pairing, the CLI records, output identities, classification tables and edit expectations. It recomputes the summaries without accessing the network. The optional `--folder prepared` additionally recomputes the reference witness and stats from the decoded pixels. Use the recorded FFmpeg build for that check. A stored hash checks consistency, not authenticity.

## Prepare new inputs

```sh
python -B -X utf8 scripts/holdout_prepare.py media prepared --fetch --sheets
```

With an empty dedicated cache, this fetches the [17 Wikimedia originals](../../examples/holdout.json), 40,944,146 bytes total. Their published license is [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). File pages and authors are listed individually. Omit `--fetch` for an existing verified cache. The repository contains measurements and links, not the media files. The optional sheets show frames floor(k × (n − 1) / 8) for k = 0…8 in order, left to right. Only give anonymous sheets and the [questions](PROTOCOL.md) to a fresh reviewer. Repeating inference cannot guarantee the same ratings. Keep the original votes unchanged.

The NumPy pass promotes intensities before subtraction. Integer sums determine labels. All public clips are single-video, unrotated WebM sources. Incomplete timing stays unknown. The independent reference and the product share FFmpeg, including its decoding and scaling limitations. Different builds can produce different gray bytes. Preserve the input digest when citing results. Do not replace the frozen observations with a rerun on a different host.

## Re-run the actual CLI and known edits

```sh
moon build --target js
python scripts/build-native.py
python -B -X utf8 scripts/holdout_cli.py dist/framegate.exe media prepared/oracle.json inspection
python -I -B -X utf8 bench/paired/ablate.py inspection/check.json new-ablation.json
python -I -B -X utf8 bench/paired/edits.py dist/framegate.exe prepared new-edits.json
```

On Unix use `dist/framegate`. The comparison script expects the directory CLI itself to exit 2 for a completed batch with rejections. It also verifies evidence via the native replay reader. A **script** exit of 2 means disagreement. Review its check.json instead of assuming success. The ablation checker intentionally binds results to frozen inputs. Recalculate a new study separately if the underlying FFmpeg bytes changed.

Each known edit encodes 60 frames in FFV1. Each of 17 camera first frames serves as a fixed background. In the marked frames the left 40 columns change by 80 gray levels without clipping, except the local edit which uses eight columns. The script confirms the complete FFmpeg round trip is lossless before invoking the release CLI. These tests target brief changes and policy boundaries. None is an independent recording or a simulated customer rating.

## Time both implementations of the scan

```sh
python -I -B -X utf8 bench/paired/run_pair.py prepared new-kernel.jsonl
python -I -B -X utf8 bench/paired/verify_pair.py new-kernel.jsonl --folder prepared --sources --write new-summary.json
```

The first command can take tens of minutes. Run it alone on an otherwise quiet machine. The source tree must stay unchanged during the run. The time series contains microseconds per call, first six warmups included. Use `--smoke` only for a wiring check. The statistical verifier rejects smoke runs and incomplete data. It binds remeasurement to the frozen input identities. With a different decoder, a successful run still checks every implementation against a locally recomputed NumPy reference, but it is a different experiment.

MoonBit runners build the same library in an isolated module for each release backend. The Wasm and Wasm-GC adapters require the recorded moonrun filesystem imports, which are unstable. Their byte-by-byte loader and the JS input copy happen outside the timer. Collecting a peak working set includes those allocations. The C reference uses MSVC /O2 on this machine and an optimized C compiler on other systems. C reuses output memory. Node uses typed arrays. MoonBit allocates ordinary result objects and supports variable dimensions. Integer accumulation is exact for the supported plane sizes. All runners emit complete witness planes and numeric diagnostics. A separate execution per clip and implementation also exports every input byte for comparison. All three retained planes and discrete statistics must match exactly. A tolerance of 1e-12 applies to normalized temporal statistics.

## Time the whole Windows delivery command

```sh
python -I -B -X utf8 bench/paired/cli_pair.py run media inspection/profile.json inspection/results.jsonl new-cli.json
python -I -B -X utf8 bench/paired/cli_pair.py verify new-cli.json --sources --inputs media inspection/profile.json inspection/results.jsonl
```

This is a separate, serial Windows x64 MSVC experiment. The two copies differ only in the native scan call. Both include program launch, directory enumeration, probing, strict decoding, scaling, scan, auditing and JSONL capture. The original pre-fusion JSONL and the candidate output matched exactly on this machine. The script also requires agreement with the supplied reference JSONL for all 22 launches. No conclusions about other platforms' end-to-end speed follow from it.

## Isolate a source-level change after the main experiment

The secondary experiment substitutes a sign mask for the two integer absolute differences in a temporary copy of the tile loop. Differences are in [−255, 255]. The benchmark leaves the library, original observations and primary timings unchanged. This is a post-hoc comparison of Native and JS release code generation. It is not a retiming of Wasm, Wasm-GC or the directory workflow.

```sh
python -I -B -X utf8 bench/paired/sign_probe.py new-sign.json --run prepared
python -I -B -X utf8 bench/paired/sign_probe.py new-sign.json
```

It repeats the original and modified MoonBit Native and JS builds alongside unmodified C and Node. The fixed five blocks, seed 135710, include all 17 clips. The 510 processes have 6,120 measured calls after warmup. As in the main study each process checks the results outside the timed region. Inspect the raw paired samples and do not pool them with the primary experiment.
