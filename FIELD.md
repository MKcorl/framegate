# Cross-platform field checks

In a disposable checkout [build the CLI and restore the independent test protocol](EVIDENCE.md#exercise-a-new-binary). Run the following from that checkout. Use Python 3.10+, MoonBit, Node 22.3+, ffprobe and FFmpeg with VP8, VP9, Vorbis, Opus, libx264 and AAC support. Use a fresh output path. On Windows replace `dist/framegate` with `dist/framegate.exe`.

```sh
moon build --target js
python -B -X utf8 scripts/real_contract_test.py
python -B -X utf8 scripts/real_batch.py dist/framegate dist/field-results --cache dist/cc0 --fetch
node scripts/replay-contract.mjs dist/framegate dist/field-results/originals
node scripts/native-links.mjs dist/framegate
```

The first batch command downloads missing originals from Wikimedia Commons, **2,582,916 bytes in total**. Reruns can omit `--fetch` to work offline with the same cache. Cached files must match both size and SHA-256. A changed, missing or inaccessible source fails the run. The clips are not stored in Git.

## Sources and labels

All four camera clips are [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The [manifest](examples/field-batch.json) fixes original URLs, byte counts, SHA-256, frame counts, the inspection contract and all expected error codes. The contract is an example chosen with knowledge of the clips. It tests specific rules, without labeling subjective quality or estimating population error rates.

| Cache name | Original and author | Expected for the 640 × 480 VP8 contract |
| --- | --- | --- |
| fish.webm | [Grey fish](https://commons.wikimedia.org/wiki/File:Grey_fish.webm), Ace of Spades | Long container and picture, wrong height and rate |
| insect.webm | [Horse flies mouvements](https://commons.wikimedia.org/wiki/File:Horse_flies_mouvements.webm), Lhoussine AIT TAYFST | Wrong dimensions and codec |
| leaves.webm | [Dead Leaves On Ground](https://commons.wikimedia.org/wiki/File:Dead_Leaves_On_Ground.webm), Jfcby | Short container, noncompliant or unknown video span, wrong dimensions and rate |
| mill.webm | [Verne-Schäfermeiers Mühle - Getriebe](https://commons.wikimedia.org/wiki/File:Verne-Sch%C3%A4fermeiers_M%C3%BChle_-_Getriebe.webm), Ath | Pass |

The originals are decoded untouched. The second directory uses the built-in `kv-loop-1080p` contract. [The encoder](https://github.com/MKcorl/framegate/blob/055219023d41943d99c0d796bb930be1c4bc6d61/scripts/real_media.py) makes five **derivatives**, not five new sources. Two mirrored timelines should pass. Holding one fish frame should miss the motion floor. A cut in the leaves clip should miss the seam limit. A five-second picture with ten seconds of silent audio must fail both video duration and the no-audio rule even though its container is ten seconds long.

## What a pass means

Both [replay readers](scripts/replay-contract.mjs) are exercised on records from both writers. For each pairing, the original, whitespace and a valid false flag must pass. Duplicate keys (including an escaped nested key) and missing, numeric, text or null `strictDecode` must fail with exit 2 and no verified row. The malformed flags have matching checksums, isolating the schema check. A v1 digest is not a signature.

- [The batch runner](https://github.com/MKcorl/framegate/blob/055219023d41943d99c0d796bb930be1c4bc6d61/scripts/real_batch.py) invokes the native directory entry with strict decode, full scan, reports, a private input map and v1 evidence. It compares index and ordering, stdout and report, every error code, full JSONL decisions and the JS collector. Both batches intentionally exit 2. A collector failure is a test failure.
- [The independent Python reference](https://github.com/MKcorl/framegate/blob/055219023d41943d99c0d796bb930be1c4bc6d61/scripts/real_reference.py) uses a separate ffprobe query and integer arithmetic over all decoded gray frames. It checks the video span, retained pixel arrays, earliest interior peak, second-largest change, hold runs, activity, p90, local peak and seam. The reference shares FFmpeg decoding and scaling. Its arithmetic is independent of the MoonBit core. Floating measurements use absolute tolerance 1e-12 on each host.
- The two replay readers each check both evidence files, including every index and decision. The expected total is 36 verified rows from nine inputs. Replaying an individual file alone cannot detect all deletions. [The field contract](https://github.com/MKcorl/framegate/blob/055219023d41943d99c0d796bb930be1c4bc6d61/scripts/real_contract.py) separately fixes the input roster, edit recipes, decision totals and replay counts. The negative tests cover missing files, substitutions, lost replays, duplicate JSON fields and booleans replaced with numbers.
- GitHub Actions runs these batches on Linux, Apple Silicon macOS and Windows. The log records the commit, OS, tool versions, original and derivative hashes, binary, outputs, evidence and receipt hashes. The public artifact includes reports and sampled gray frames. No local absolute-path manifests or source videos are included. Encoder builds and scaling can vary. Compare each host to its own measurements and compare labels across hosts. Single elapsed observations do not constitute a speed benchmark.
- [The link test](scripts/native-links.mjs) requires two real file symlinks, two real directory symlinks, a dangling link and a self-link. On Windows it checks reparse tag `0xA000000C` and the directory attribute. A junction is insufficient. It checks the targets, expects no videos in a links-only directory and checks that just the regular control reaches the report, manifest and replay in a mixed directory. It tests discovery within a directory, not explicitly supplied aliases or protection against concurrent path replacement. Lack of privileges fails this test.
