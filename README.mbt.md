# FrameGate

A local, deterministic preflight gate for short commercial videos and motion key visuals, with a MoonBit-native policy engine. It answers **whether an exported file meets a delivery contract**, not merely whether a container can be opened.

## Why

Video exports can have correct nominal dimensions yet use the wrong frame rate, audio or pixel format. A ten-second MP4 may be almost static or may visibly jump when it loops. FrameGate combines a bounded FFprobe measurement with five decoded frame samples and records machine-readable findings. Nothing is uploaded. The collector restricts inputs to local regular files and common self-contained containers (MP4/MOV, Matroska/WebM, AVI, MPEG/TS, FLV); playlists and concatenation scripts are rejected.

- **Motion KV**: 1080p, 30 fps, 10 seconds, silent, measurable motion and a low first/last-frame difference.
- **Vertical advertisement**: 1080 × 1920, 30 fps, 15–60 seconds, audio required (known codec, channel count and sample rate), H.264/yuv420p.
- **4K stock loop**: 3840 × 2160, 30 fps, 10–30 seconds, silent, motion and seam constraints.
- Custom profiles can change the delivery contract; the included profiles are examples, not official marketplace rules.

## Install / Run

Requires the official MoonBit toolchain (tested with moon 0.1.20261218, moonc 1.0.0-rc3), Node.js >=22 (uses process.getBuiltinModule), FFmpeg and FFprobe in PATH.

```sh
moon check --target js --deny-warn
moon test --target js
moon build --target js
node scripts/preflight.mjs kv-loop-1080p ./video.mp4
node scripts/preflight.mjs examples/profile.json ./a.mp4 ./b.mp4
node scripts/smoke.mjs
node scripts/batch-test.mjs
node scripts/local-input-test.mjs
node scripts/audio-test.mjs
node scripts/duration-test.mjs
node scripts/metadata-bench.mjs
node scripts/preflight.mjs --jsonl kv-loop-1080p ./a.mp4 ./b.mp4
node scripts/preflight.mjs --evidence evidence.jsonl kv-loop-1080p ./video.mp4
node scripts/replay.mjs evidence.jsonl
node scripts/evidence-test.mjs
node scripts/aspect-test.mjs
node scripts/decode-test.mjs
node scripts/cover-test.mjs
node scripts/preflight.mjs --strict-decode vertical-ad-1080p ./video.mp4
```

Profiles are validated by the MoonBit core before opening any media; malformed custom JSON, duplicate keys, unknown presets and empty contract fields fail fast. Exit status: 0 all passed, 2 at least one rejected/collector failure, 1 invocation error. With `--jsonl`, every input produces exactly one compact JSON record on stdout, including collector failures; useful for batch pipelines. Each local file is evaluated independently; source files are read-only. The JSON report includes codes, measured peak motion, seam delta, and warnings. Attached cover artwork does not count as playable video; an artwork-only file is rejected. Non-square pixel metadata is rejected, and absent pixel aspect metadata is reported as a warning. Metadata-only profiles skip the frame-count decode pass; profiles requesting loop evidence retain decoded frame counting and sampling. A metadata-only pass is not a full decode integrity check. Optional `--strict-decode` decodes every video and audio stream and rejects FFmpeg decoding errors; it is slower, and does not guarantee subjective quality. Evidence records whether this collector check was requested; offline replay does not repeat decoding.

### Picture duration

Both the container and the single playable video track must meet the profile's inclusive duration range. A 15-second audio track can make a one-second picture look like a full-length advertisement. The CLI reports `video.duration` for the picture and `format.duration` for the container.

When FFprobe omits the video track duration, the collector reads that track's packet timestamps and durations in a separate pass (16 MiB output limit, 180 s timeout). It measures the span from the earliest presentation timestamp to the latest packet end. Missing timing data fails the check. This measures timeline length only. Gaps, frozen frames and audio synchronization need separate review.

For direct MoonBit callers, supply `streams[i].duration` in seconds on the playable video stream, or explicit `null` if unknown. Omitting the key preserves the container-only behavior of legacy evidence. Rerun the collector on the source media to apply the new check to old reports.

### Offline evidence replay

Optional evidence export saves only the profile, trimmed probe, bounded grayscale samples and core decision with SHA-256; it excludes file paths and never overwrites an existing file. The index identifies the original input position; collector failures do not produce replayable evidence. Replay verifies checksums and independently recalculates each saved decision; its exit status indicates replay integrity, not the original pass/reject decision. This is not a cryptographic proof of the source media or an authenticated signature, and sampled frames may reveal visual content, so review before sharing. Keep evidence private by default.

## Architecture

| Layer | Responsibility |
|---|---|
| `scripts/preflight.mjs` | Invokes ffprobe and ffmpeg by argv (no shell), trims metadata to essential fields, samples first/quarter/half/three-quarter/last decoded frames at 32×18 and passes a bounded JSON contract to the compiled MoonBit CLI. |
| `framegate.mbt` | Parses inputs, validates profile and stream metadata, performs the motion and seam computation, and returns a deterministic structured report. This is the substantive core, reusable without Node or FFmpeg. |
| `cmd/main/main.mbt` | Reads one JSON document from stdin and emits one report to stdout. |
| `framegate_test.mbt` | Positive and negative tests for missing evidence, duplicate keys, wrong metadata, subtle motion, seam errors, and presets. |
| `scripts/smoke.mjs` | Generates three fully synthetic, genuinely encoded MP4 fixtures and verifies passage, rejection of a static clip, and rejection of a broken loop. |

The luma delta is mean absolute pixel difference divided by 255. Peak delta is the maximum difference of sampled frames relative to the first; seam delta is first-to-last difference. These are not perceptual measures. They do **not** prove all intervening frames decode reliably, motion quality, color accuracy, audio quality, rights, or seamless playback. Review samples and play the real video. Thresholds are intentionally configurable.

## Comparison and contribution

FFprobe provides measurements, not a contract-specific acceptance report. Existing MoonBit packages such as `moonbitstack/moonmedia` parse/mux containers and `mbt-filetype` identify file types; FrameGate does not reimplement either. The new contribution is an offline acceptance decision engine that combines the metadata contract with actual decoded frame evidence and emits targeted, explainable machine-readable errors. Public fixtures are generated from simple geometric motion, with no client content or personal data. All checks are deterministic, and no AI service is required to run the tool.

See [project brief](PROJECT-BRIEF.md) for the motivating scenarios, acceptance plan and constraints.

## License

Apache-2.0. Use only videos you are entitled to inspect. AI-assisted development; test and evidence generation are local and reproducible.
