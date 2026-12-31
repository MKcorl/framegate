# FrameGate

[中文使用指南](CREATORS.md) · [Validation and limits](VALIDATION.md) · [Backend benchmarks](bench/README.md) · [Mooncakes](https://mooncakes.io/docs/MKcorl/framegate)

**Batch delivery checks for motion graphics, AI video and short loops.** 交付前批量检查视频时长、静帧、跳缝和轨道属性，保留原报告与复核证据。

[**在线体验 · Live demo**](https://mkcorl.github.io/framegate/) · [中文原生用法](NATIVE.md) · [Review API](review/README.md) · [Controlled motion checks](bench/motion/CONFIRMATION.md) · [Same-kernel benchmark](bench/motion/README.md)

选择循环、静止或断缝样片，或拖入自己的视频。网页只在本地抽样 30 帧，可能遗漏短暂跳变。完整的音视频解码与交付核对请使用 CLI。

Try a silent sample or drop a local clip. The page uses MoonBit on 30 browser samples. Files stay on the device. Use the CLI for full scans, metadata, strict decoding and replayable evidence. Build the offline demo with `python scripts/build-browser.py`, then open `dist/framegate-demo.html`. See [sample sources](examples/browser/README.md).

## What changed in 0.5.0

The native strict full scan can share a single FFmpeg decode across all mapped video and audio checks and grayscale output. It waits for the process to complete, including audio after the last picture. The [paired comparison](bench/guard/README.md) measures this CLI change with the same scalar MoonBit kernel. No experimental SIMD dependency is needed.

Two optional native JSONL modes retain the original verdict in `audit`. Read the **top-level** `passed` and `action`. Only `allow` permits automatic handoff. `review` requests human inspection. `reject` and `unassessed` also block automatic delivery. These additional reports cannot be replayed as ordinary v1/v2 evidence.

- `--guard-seam` adds a 320×180 endpoint check to the original 160×90 strict full scan. A formerly passing file that fails the second ceiling goes to review.
- `--guard-motion` also rechecks a motion-only refusal. Both finer scales (320×180 and 640×360) must meet the unchanged motion floor on the same three consecutive frames relative to frame zero. All seam checks must pass. The triple must span at least one nominal frame interval by decoded PTS and contain a common adjacent change strictly above 0.1% at both scales. A recovered pass includes `motion.confirmed` and retains `audit.passed: false`. The input must remain unchanged through all passes. Noise, flicker or brightness shifts can mimic motion. Review playback for final acceptance.

### Reproduce the experiments · 复算实验

- [HD30 MP4](examples/hd30/README.md) exercises 11 controls from one CC0 recording. Check the container separately. Version 0.4.0 accepts three non-MP4 cases under this profile alone.
- [Earlier seam study](bench/scale/README.md) compares two resolutions against a fixed 640×360 measurement. Only the development set had disagreements in that study. The [new H10 group](bench/guard/README.md) adds a held-out disagreement. No human accuracy claim.
- [Kernel timings and raw logs](bench/grid/README.md) include the failed grid specialization. Run `python -I -B -X utf8 bench/grid/verify.py` to replay 1,260 processes from saved measurements without timing them again. Four MoonBit targets agreed. The handwritten C and Node programs were faster on this workload.

- [Matched process order and C allocation](bench/paired-alloc/README.md) covers another 510 processes. See [what the comparison measures](bench/ALLOCATION.md), including timing drift.

## FrameGate 0.5.0

FrameGate checks batches of short video deliveries against a profile. Version 0.4.0 corrects false rejections at the inclusive seam, motion and runner-up limits. It writes v2 evidence and replays existing v1 records with their original rules. Upgrade readers first and retain the original media and reports. See the [migration guide](MIGRATION.md) and [reproducible historical fixtures](scripts/seam-fixtures/README.md). Version 0.3.0 readers cannot replay v2.

For an offline visual preview, run `python scripts/build-browser.py` and open `dist/framegate-demo.html`. The [single-file demo](web/README.md) uses the same MoonBit rules on 30 browser samples without uploading media. It omits metadata and full-stream checks. The [29-record field study](bench/loops/README.md) documents both passing visual examples and an observed resolution-dependent false acceptance.

## Native CLI

The [paired field study](bench/paired/README.md) separates implementation comparisons from the effect of loop fusion. It includes 17 additional camera recordings, independent reference measurements, two blinded AI reviews, known temporal edits and all timing rows. See the [reproduction guide](bench/paired/REPRODUCE.md).

The [MoonBit CLI](NATIVE.md) runs without Node or Python after compilation. FFmpeg and ffprobe must be on PATH. Use a current MoonBit toolchain with core/async, Python 3.10+ for the build helper and a C compiler (Windows requires an x64 MSVC developer prompt with Windows SDK).

```sh
python scripts/build-native.py
./dist/framegate --demo
./dist/framegate --guard-motion examples/browser/profile.json examples/browser/loop.mp4
./dist/framegate --out pending-qc --evidence pending-qc/proof.jsonl kv-loop-1080p "./exports"
./dist/framegate --replay pending-qc/proof.jsonl
```

Use `dist\framegate.exe` on Windows. The demo generates three videos. The other commands expect your own input directory and a fresh output directory. See [end-to-end results and reproduction](bench/e2e.md). Build the native CLI from the 0.5.0 sources. The Mooncakes package does not include a precompiled executable.

## Quick start for creators (Node)

Use Node.js 22.3+, FFmpeg with libx264, FFprobe, and the MoonBit toolchain (moonc 1.0.0-rc3 or later). Run from the repository root. No npm install or cloud account is required.

```sh
node framegate.mjs --demo
node framegate.mjs kv-loop-1080p "./exports"
node framegate.mjs --strict-decode --evidence stock-loop-4k "./loop.mp4"
```

The first command builds the core, encodes three clips, checks one pass and two expected rejections, then verifies evidence offline. The next commands expect your own local paths. Open report.txt inside the printed output folder for a Chinese summary or results.jsonl for automation. Keep inputs.local.jsonl private. It maps ordinal numbers to absolute paths. Windows users can double-click FrameGate.cmd for the demo or drag files onto it to run the 1080p loop preset.

## Use the library

Version 0.4.0 adds `analyze_gray(raw, width, height)`. It returns the same witness and temporal statistics as the two separate calls in one traversal. See [differential tests](fused_test.mbt) for tie handling, invalid buffers and supported tile geometry.

To test the library offline, run `python -I -B -X utf8 scripts/check-consumer.py` from this checkout. It tests an extracted package in an independent workspace. See the [consumer tests](scripts/consumer/api_test.mbt.in) for `audit_motion`, `analyze_gray` and version-aware replay.

In your MoonBit project, run `moon add MKcorl/framegate@0.5.0`. Add `"MKcorl/framegate" @fg,` and `"MKcorl/framegate/review" @review,` inside the import block of moon.pkg. Put these tests in a file ending in `_test.mbt` and run `moon test`. Neither example needs FFmpeg.

```moonbit nocheck
///|
test "motion witness" {
  let samples = @fg.scan_gray(b"ABA", 1).unwrap()
  assert_eq(samples.count, 3)
  assert_eq(samples.interior_index, 1)
  assert_eq(samples.frames, [[65], [66], [65]])
}
```

The motion example scans five gray planes with a bright middle section. Frame zero is the reference. The longest run starts at frame one, and the last plane returns to the initial brightness. The full guard also requires matching 640-wide confirmation and the rest of the contract.

```moonbit nocheck
///|
test "motion confirmation" {
  let raw = Bytes::makei(5 * 57600, i => {
    if i >= 57600 && i < 4 * 57600 {
      b'\xff'
    } else {
      b'\x00'
    }
  })
  let run = @review.motion320(raw, 0.05).unwrap()
  assert_eq(run.longest, 3)
  assert_eq(run.start, 1)
  assert_eq(run.seam, 0)
}
```

Use `audit(probe, frames, profile)` for typed contracts or `audit_json(text)` for a bounded JSON request. Copy a preset with record update syntax to customize it. `scan_gray` selects the first, highest-change interior and last frames. `temporal_stats` measures adjacent activity and regional contrast. `summarize_jsonl` counts passed, rejected and unavailable inputs separately. See [the exported interface](pkg.generated.mbti) and [black-box cases](framegate_test.mbt).

The library runs on Native, JS, Wasm and Wasm-GC. The Node collector uses the JS target. The scanner benchmarks and full CLI timings measure different workloads. To create a local JS runtime ZIP from source, set MOON_HOME to the toolchain root containing lib/core, then run `python scripts/portable.py FrameGate.zip` with a fresh filename.

## Scope

The creator entry point uses a 160×90 all-frame scan for motion profiles. It supports up to 2,330 decoded frames per file (32 MiB). The low-level preflight script defaults to five 32×18 samples and accepts `--scan-motion` to opt in. Full scanning rejects decoder errors on the selected picture. Use `--strict-decode` for additional audio/video integrity checks. Explicit declared and decoded frame counts are compared when collected, with verified discard-only pre-roll excluded. Missing counts limit truncation detection. For scans of at least four frames, two frames must reach the motion floor. A single isolated flash triggers `frame.isolated`. The three retained frames and second-largest delta enter decision replay, which cannot recheck the full timeline. When no count is declared, scan and strict modes check the packet timestamp span against the duration limits. Gaps inside that span may remain undetected.

A local, deterministic preflight gate for short commercial videos and motion key visuals, with a MoonBit-native policy engine. It answers **whether an exported file meets a delivery contract**, not merely whether a container can be opened.

## Why

Video exports can have correct nominal dimensions yet use the wrong frame rate, audio or pixel format. A ten-second MP4 may be almost static or may visibly jump when it loops. FrameGate combines a bounded FFprobe measurement with decoded frame measurements and records machine-readable findings. Nothing is uploaded. The collector restricts inputs to local regular files and common self-contained containers (MP4/MOV, Matroska/WebM, AVI, MPEG/TS, FLV); playlists and concatenation scripts are rejected.

- **Motion KV**: 1080p, 30 fps, 10 seconds, silent, measurable motion and a low first/last-frame difference.
- **Vertical advertisement**: 1080 × 1920, 30 fps, 15–60 seconds, audio required (known codec, channel count and sample rate), H.264/yuv420p.
- **4K stock loop**: 3840 × 2160, 30 fps, 10–30 seconds, silent, motion and seam constraints.
- Custom profiles can change the delivery contract; the included profiles are examples, not official marketplace rules.

## Install / Run

Requires the official MoonBit toolchain (tested with moon 0.1.20261218, moonc 1.0.0-rc3), Node.js >=22.3 (uses process.getBuiltinModule), FFmpeg and FFprobe in PATH.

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
node scripts/scan-test.mjs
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
| `cmd/native/` | Runs the batch workflow, invokes FFprobe and FFmpeg, passes measurements directly to the MoonBit library, and replays evidence. |
| `scripts/preflight.mjs` | Invokes FFprobe and FFmpeg by argv, collects metadata and optional samples or a full motion scan, and passes a bounded JSON contract to the compiled MoonBit CLI. |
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
