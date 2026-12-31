# 原生扫描与交付复核 · Native handoff study

实验源码，基线为 [5bb68d0](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6)。0.4.0 正式包、网页及原有命令没有这个新入口。研究问题及判据见[测前方案](PROTOCOL.md)。未使用真人标注、客户验收或竞赛评分作为证据。

## 本地试用

在仓库根目录，使用 MoonBit 与 C 工具链、Python 3.12、FFmpeg 和 ffprobe。Windows 需要 MSVC x64 构建环境，可将下方命令改用 `.\dist\framegate.exe`。实测版本为 moonc v1.0.0-rc3+59b6157b9。原生 SIMD 依赖实验接口，后续工具链需要复测。

```sh
python scripts/build-native.py
dist/framegate --demo
python -I -B -X utf8 bench/guard/controls.py
dist/framegate --guard-seam kv-loop-1080p ./videos
```

最后一行换成自己的本地目录。只接受一个启用首尾差上限的合同和一个或多个文件或目录。按行输出 JSON。无须安装 Python 才能运行已构建的程序。目录发现规则同原 CLI。输入应保持不变，使用独立目录避免同名混淆。原生分析会把字节交给本机 FFmpeg 和 ffprobe，无网络上传。两遍读取之间没有文件锁或防篡改保证。

| `action` | 自动放行 | 操作 |
|---|---|---|
| `allow` | 是 | 原报告通过，两个尺度均未超限 |
| `review` | 否 | 原报告通过，320 档超限。连播检查接缝 |
| `reject` | 否 | 原报告已失败。按 `audit.findings` 修改 |
| `unassessed` | 否 | 检查输入、视频流、帧数、管道与测量一致性，再重测 |

退出码 0 代表全部可自动放行，2 代表至少一个文件需要处理，1 代表参数或启动错误。`framegate.guard.v1` 顶层 `passed` 表示自动放行。`audit` 保存原有严格全帧报告，`review` 包括两个整数 SAD、分母、比例、方向和上限。采集失败时输出错误，可能没有这两项。只有完整读取全部行并检查退出码后才能交接。这里只收严格全帧模式，输出不能传给 `--replay`。需要可回放记录时另用原有 `--jsonl --strict-decode --scan-motion --evidence NEW.jsonl`，它仅验证原合同。

FFmpeg 负责解码和缩放。原生 MoonBit 核心负责全帧统计、三帧见证、阈值判断、SAD 和交付分流。严格解码仍覆盖全部视频和可选音频。选定流从源图独立缩为 160×90 与 320×180，第二个输出只发送首尾两组灰度平面。通过首帧标记、172800 字节定长限制、帧索引与两张 160 平面逐字节比对检查一致性。上限为 2330 帧，短于 3 帧无法测量。两档都可能漏掉局部变化、颜色、速度与轨迹断点。只比较首尾并不能保证连播顺畅。容器规则和原先的运动误拒没有在此解决。

## What changed on real inputs

- [D29](../loops/manifest.json) uses 29 previously observed CC0 recordings. With the same 1.5% ceiling at both scales, 3 of 25 negatives against a separate 640-wide SAD passed the 160-wide seam test. All three changed side at 320. No good automatic seam passes were lost among four positives. Adding the existing motion and runner-up tests and using the 320 full-scan comparator leaves one disagreement among 25 negatives. All 29 already failed the full delivery profile. There is no full-profile improvement on D29.
- [H10 selection](holdout/PROTOCOL.md) was locked [before scoring](holdout/selection.json) by a separate automated selector. Ten distinct creators, ten original silent CC0 GIFs, one cycle each, 549 frames. No replacements. One image needed upscaling for the 640 comparison. This group is distinct from the earlier H8 study. The same scale harness uses group key H for GIFs. The selection, limits and membership for this run are pinned here. The earlier study's selection rule does not apply.
- [Gears.gif](https://commons.wikimedia.org/wiki/File:Gears.gif) measured 1.4562%, 1.7535%, 1.8945% at 160, 320 and 640 respectively. One of four comparator negatives passed at 160. The paired test holds it. Zero of six comparator positives changed to a hold. These are seam components only. The native probe receives pixels from a separate decoder, outside the delivery CLI. The GIFs were not submitted as compliant deliveries.
- These are matched measurements with a shared decoder, not independent human opinions. Report holds separately. A zero remaining count on four negatives cannot establish a population error rate. The higher resolution is a physical comparison with its own sampling biases.

### Reproduce the field tests

Use clean output paths. Obtain the ten unchanged originals using the licensed [source list](holdout/sources.json). Verify sha256 and name each file after its id with a .gif extension in H10. No external originals are in the package. Generate D29 from the pinned [recording instructions](../loops/README.md). Repeated decoding may vary with FFmpeg or the host, so freeze the 640 reference locally before running other scales.

```sh
moon build review/probe --target js --release --deny-warn
moon build review/probe --target native --release --deny-warn
python -I -B -X utf8 bench/scale/measure.py H10 ref.json --group H
python -I -B -X utf8 bench/scale/measure.py H10 ref.json --program _build/js/release/build/review/probe/probe.js --output js.json
python -I -B -X utf8 bench/guard/field.py H10 ref.json js.json _build/native/release/build/review/probe/probe native.json
```

On Windows append .exe to the native probe. Frozen [640 reference](holdout/h10-ref640.json), [original JS measurements](holdout/h10-measured.json) and [native probe](holdout/h10-native.json) include executable fingerprints. The JS run preceded the shared probe refactor. Compare the measurements, not build IDs. D29 runs via the [three-platform CI](../../.github/workflows/stable_check.yml) which also validates the real native entry against each host's full oracle and unchanged audits.

## Post-decode timing

Use a full Git checkout and pinned [raw inputs](../paired/REPRODUCE.md) plus NumPy, Node and a C compiler. From the repository root, replay archived timings first. New trials write to fresh paths.

```sh
python -I -B -S -X utf8 bench/guard/analyze.py bench/guard/windows01 --save summary.json
python -I -B -X utf8 bench/guard/run.py prepared/raw NEW --time
python -I -B -S -X utf8 bench/guard/analyze.py NEW
python -I -B -X utf8 bench/guard/replicate.py prepared/raw repeat.json --raw17
```

The registered Windows x64 run used MSVC /O2 /MT. The MoonBit change only replaces the 160×90 byte reduction on Native. It processes five 16-byte groups per 80-pixel half-row, carries 4-column sums over the 20-column tile boundaries and retains the scalar order statistics. Each 16-bit unsigned lane is at most 45,900. Every load lies within a validated frame. Other geometries keep the scalar path. The [differential tests](../../focus_oracle_test.mbt) compare actual planes, temporal statistics and evidence, including the full ordered byte-pair domain.

Across 17 sources the median paired old/new time ratio was 38.83 for the scan alone (source bootstrap 95% interval 33.30–43.78), with no per-source median regression. Block p95 ratio 37.67. These ratios compare this scalar implementation to this vector specialization. JS ratio 1.004 (0.997–1.007), six slower medians. Wasm and Wasm GC produced identical binaries for A and B and were checked for equality without additional timings. Each of ten programs matched NumPy on every real input and eight synthetic probes.

| Program | p50 / p95 µs | p50 MiB/s | cold p50 / p95 ms | peak bytes | artifact bytes |
|---|---:|---:|---:|---:|---:|
| Native A | 18351 / 18717 | 208 | 22.36 / 27.23 | 22368256 | 456192 |
| Native B | 511 / 589 | 8182 | 22.30 / 26.44 | 22355968 | 457728 |
| JS A | 22638 / 31172 | 167 | 88.93 / 102.76 | 71008256 | 84604 |
| JS B | 22332 / 29283 | 168 | 87.80 / 95.53 | 71053312 | 84604 |
| Hand C, scalar source | 4306 / 6120 | 1063 | 10.84 / 13.58 | 15286272 | 159744 |
| Hand Node | 7061 / 18711 | 586 | 84.57 / 96.79 | 60608512 | 4740 |

Table entries use medians of per-source quantiles over 72 retained calls per source. Paired ratios instead use medians within blocks, then across blocks and sources. p95 within a 12-call block is the maximum. Cold runs start a new process and handle three tiny frames. Memory is peak working set for the warm process, not allocation volume. JS sizes exclude the runtime. Node and C have different allocation policies. This comparison cannot rank languages or beat a tuned C library by implication.

Follow-up runs include a handwritten SSE2 implementation on x86-64 with the same flags as scalar C. The cross-host workflow runs six blocks per clip on D29, outside decoding. `batch.py BASELINE D29 OUT.json` then times fresh strict processes on all 29 files with FFmpeg and output collection included. Build both clean trees using `scripts/build-native.py` immediately before the run. Executable hashes alone cannot prove build provenance. A is the clean baseline checkout, B this CLI with default rules, G this CLI with the guard. Discard one warm-up per arm, run all six orders and report the median and maximum (nearest-rank p95). Windows memory is the CLI working set only. POSIX wait4 may include a descendant high-water mark. Neither is a sum of the process tree. Keep results separate by host. Small timing differences on shared runners are noisy.

Native builds require SIMD support from the installed MoonBit runtime. Test x86-64 SSE2 and Apple Silicon separately. Unsupported machines cannot rely on automatic CPU dispatch. Select the baseline checkout or the JS entry if this experimental native build is unavailable. The scalar geometry fallback applies only inside a supported build.

In the [separate Windows repeat](windows01/rep17.json), scalar MoonBit / vector MoonBit was 40.31, scalar C / vector MoonBit was 7.97 and SSE2 C / vector MoonBit was 0.813. The specialized C control had lower median times on 15 of 17 sources. Generated JS differed on 12 lines and agreed after identifier renumbering. No general language speed claim follows.

The [initial D29 Windows batch](windows01/local-batch.json) used the CLI code at 6f3a2eb before the fallback for unmeasurable files. All 29 reports matched. Median A/B/G times were 14.755 / 14.566 / 15.156 s. Nearest-rank p95 was 14.795 / 15.014 / 15.170 s. The default path had a slightly lower median and a worse tail. G adds overhead. Consult CI at the exact candidate revision for its own repetitions.

If the second view is unavailable, the command attempts the standard strict decode to preserve an existing refusal. A base pass with no trustworthy second measurement remains unassessed. A file that cannot complete either audit has no fabricated report.
