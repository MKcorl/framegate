# 原生视觉复核 · Vision diagnostics

这是基于 0.5.1 的独立分支功能。请从本分支源码构建。已发布的 0.5.1、Node 启动器和在线演示均没有这个入口。分支沿用基线包版本号，没有替换公开包。

## 检查第一批视频

需要 moonc ≥ 1.0.0-rc3、C 编译器、FFmpeg 和 ffprobe。Windows 请用带 Windows SDK 的 x64 MSVC 开发者终端，将命令中的 `./dist/framegate` 写作 `.\dist\framegate.exe`。

```sh
moon run tools/build/cli --target native --release --deny-warn
./dist/framegate --inspect-vision examples/browser/profile.json examples/browser/loop.mp4
./dist/framegate --inspect-vision examples/browser/profile.json examples/browser > vision.jsonl
```

第一条检查预期退出 0。目录批次依次为 cut 拒绝、loop 通过、still 拒绝，预期退出 2。每个文件一行 JSON。用支持 UTF-8 原样重定向的终端，如 Bash 或 PowerShell 7.4 以上。把最后一个参数换成本地文件或目录即可检查自己的视频。目录只扫一层。输入、结果都留在本机，文件名可能敏感。

| 先看这些字段 | 含义与复核方法 |
| --- | --- |
| `action`、`audit.findings` | `allow` 或 `reject` 沿用严格全帧合同结论。即便新诊断发现局部运动，也不会撤销原拒绝。不可评时为 `unassessed`，查看 `error`，不要当作通过。 |
| `review_reasons` | 合同结论与局部视觉信号有分歧时，列出下表的复核原因。不可评时为 `null`。空数组仅表示未检出这三类分歧。 |
| `vision.light` | `flicker_reversals` 为相邻反向曝光步数对，`cyclic_exposure_pulses` 还会检查首尾相连的短脉冲。任一非零时，复看有无闪光或硬切。对照原始首尾差和 `seam_residual`，后者扣除了全局亮度偏移。 |
| `vision.shape` | `suspect` 提示局部边缘结构跳变。`tile` 从 0 起，按行编号，16 列 × 9 行，每格 10 × 10 采样点。对照格内首尾 `seam` 和附近步进 `neighbor`，检查循环边界。 |
| `vision.motion` | `sustained_local_motion` 表示至少两个连续步进有方向一致的块平移。`longest_chain` 的单位为步，`cut_like_steps` 是被抑制的剧变步数。相机平移也可能触发。 |

### 收到复核提示后怎么做

| 原因 | 为什么出现 | 怎么复看 |
| --- | --- | --- |
| `possible_light_only` | 运动项达到阈值，但全局亮度偏移也达阈值，扣除偏移后次大差不足，存在受支持的照明变化且无持续平移证据。 | 即使 `action=allow`，也要确认主体真的移动，尤其留意只有两帧变亮的静图。 |
| `subthreshold_translation` | 运动不足或仅一次达到阈值，但可跟踪到持续平移。 | 放大查看小物体和镜头移动。原拒绝保留，不能凭此提示自动放行。 |
| `local_seam` | 全局首尾差在阈值内，局部结构有突变。 | 连续预拼两遍，查看 `vision.shape.tile` 对应区域。 |

复核提示仅针对启用的合同项，允许多项共存。它们不改变 `audit`、`passed`、`action` 或退出码。需要人工分拣时，先检查不可评及复核列表，再处理合同结论。

仅限 3–900 帧、有一条可解析画面轨的本地视频。复用严格扫描的 160 × 90 灰度帧，按展示顺序处理。FFmpeg 负责测量和解码，统计、判定和报告由 MoonBit 完成。超过范围、解码失败或已知帧数矛盾时不提供诊断。缺失原始帧数声明时，完整数据包边界截短的文件仍可能正常解码。无法单凭输出帧证明原件完整。退出 1 表示使用或配置错误，退出 2 表示存在拒绝或不可评。

该模式不会改变预设、证据或守门规则。结果标记为 `replayable: false`。需要留档回放时另用 [原生证据流程](../NATIVE.md)。低对比度、饱和、噪点、慢渐变、遮挡、极小物体、快速运动和故意往返都可能误导信号。只比较首尾结构无法捕捉像素相同但速度反向的接缝。亮度统计仅针对全局加性变化，时间按帧计，不能用作闪光安全判定。

## MoonBit library

In a project using this checkout, import `"MKcorl/framegate/vision"` in `moon.pkg`. The API accepts tightly packed gray8 planes with no headers, padding, timestamps or audio. It works without file access or FFmpeg once you have the planes.

```mbt
let raw = Bytes::make(3 * 160 * 90, b'\x40')
let evidence = @vision.inspect(raw).unwrap()
assert_false(evidence.motion.sustained_local_motion)
assert_false(evidence.shape.suspect)
```

Use `analyze_light`, `analyze_shape` or `analyze_motion` separately to avoid unrelated work. The aggregate and component functions return `None` for invalid sizes. Caller-supplied frames must already be in presentation order. Movement evidence does not distinguish the subject from a camera pan.

## Reproduction

Run from a clean checkout. Node 22.3+ is used by the independent fixtures and CLI differential tests. All three detectors and the comparison of signal definitions run in MoonBit. The separate historical workflow continues to use the pinned archives described in [EVIDENCE](../EVIDENCE.md).

```sh
moon test vision --target native --release --deny-warn
node scripts/vision-native.mjs ./dist/framegate
node scripts/vision-check.mjs > controls.json
node scripts/vision-check.mjs --holdout > second.json
```

The two commands run the same input bytes through four release targets, verifying the per-clip SHA-256, length, numerical output and frozen suite digest. Redirect output outside the source tree before packaging. For the texture controls supply the local directory of source WebMs and the [original pinned manifest](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/loops/manifest.json) as the two arguments to `scripts/vision-check.mjs`. No network request is made by the script. Keep the source credits with that manifest. No recording is redistributed here.

For CLI timing, build [v0.5.1](https://github.com/MKcorl/framegate/tree/v0.5.1) separately with the same toolchain. Run `node scripts/vision-bench.mjs OLD_EXE NEW_EXE --rounds 12 > times.json` then `node scripts/vision-bench.mjs --verify times.json`. The paired timings include launch, I/O, FFprobe and FFmpeg. The benchmark checks byte parity in the old mode and audit equality in the new mode. It cannot establish a language speedup.

See [results](vision-results.md), [physical controls](../scripts/vision-protocol.md), [second suite](../scripts/vision-holdout.md), [algorithm design](vision-design.md) and [rejected alternative](vision-extension.md).
