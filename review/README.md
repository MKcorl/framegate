# 循环片的接缝与运动复核

0.5.0 提供独立的 MoonBit 子包，0.4.0 没有这个导入路径。只想检查视频可直接运行[原生命令](../NATIVE.md)。库接收灰度平面或差值序列，不负责解码。原生版另用 FFmpeg 和 ffprobe 采集。

[双尺度接缝实验](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/guard/README.md)只对照首尾帧。`--guard-seam` 保留原有拒绝，`--guard-motion` 在此基础上允许重新核实运动不足的片段。两种复核都保留原判，另给本次结果，不改写普通检查的 v1/v2 证据。

## 接缝比较

在同一源码工作区的调用包 `moon.pkg` 中导入两个包。

```moonbit nocheck
import {
  "MKcorl/framegate" @fg,
  "MKcorl/framegate/review" @review,
}
```

```moonbit nocheck
let profile = @fg.loop_profile()
let result = @review.review_seam(
  first160, last160, first320, last320, profile.seam_max,
)
```

四个参数均为无行填充的 8 位灰度 `Bytes`。按顺序传入 160×90 首帧、160×90 末帧、320×180 首帧、320×180 末帧，长度分别为 14,400、14,400、57,600、57,600 字节。

- 从同一原片的同一视频轨选定同一对解码帧，分别从原始图像缩放到两个尺寸。保持旋转、灰度范围、缩放算法与帧顺序一致。不要放大旧证据中的低分辨率样本来补齐另一档。
- 调用者核对原片摘要、轨号、首末帧序号或时间戳、总帧数及解码参数。库只能检查长度，等字节数的错误形状、错轨和错帧都无法从裸字节识别。缺原片或未对齐时应记录为无法复核。
- `seam_max` 使用合同原值，1.5% 传 `0.015`。任一长度错误、非有限值或界外限值返回 `None`。零表示关闭比较，仍可读到两组测量。

## 从接缝读数到复核决定

`Some(SeamReview)` 含 `seam_max`、`at160`、`at320`、`direction` 和 `disagree`。逐像素绝对差之和 `sad` 与分母 `denominator` 均为 Int32。两档分母分别为 3,672,000 和 14,688,000，恰为对应的最大可能和。两个整数先转 Double，再相除一次得到 `delta`。直接比较未舍入到显示精度的 `delta`，恰好等于上限时计入限内。

| JSON 方向 | 含义 | disagree |
|---|---|---|
| `disabled` | 上限为零 | false |
| `both_within` | 两档均在限内 | false |
| `both_above` | 两档均超限 | false |
| `above160_only` | 仅 160×90 超限 | true |
| `above320_only` | 仅 320×180 超限 | true |

例如[已有实拍记录](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/loops/results/summary.json)中的 `c144638471.webm`，首尾差分别为 54,442 / 3,672,000 和 231,509 / 14,688,000。上限为 1.5% 时只有 320×180 超限。这条已知分歧用于回归验证。两个尺寸都没有独立的感知真值，不能据此估算新素材的误放率或替代真人盲评。

调用 `pair.handoff(audit.passed, audit.seam_delta, profile.seam_max)` 时，`pair` 是上一步返回的 `SeamReview`。合同上限必须启用且相同，原首尾差须与 160×90 读数完全一致，否则返回 `Unassessed`。一致时，原拒绝仍为 `Reject`。原通过且两档均合格时返回 `Allow`，仅高分辨率超限时返回 `Review`，其余矛盾情况返回 `Unassessed`。

## 仅复核运动不足

原生 `--guard-motion` 在 `Reject` 时检查原报告。首尾差两档均合格、原运动和接缝读数齐全、至少一条错误且所有错误均为 `frame.motion` 或 `frame.isolated`，才进入下列流程。警告可保留。其他调用方也须自行检查这些前提，库函数不能从像素推断时长、音轨等合同条件。

1. 对 3 至 2,330 帧的同一视频轨，分别按 320×180 和 640×360 解码为紧密排列的 8 位灰度平面。从第 2 帧起，对每帧调用 `@review.motion_sad(first, plane)`，按显示顺序各存一组整数。首帧本身不入列。长度不符时返回 `None`。
2. 调用 `pair.confirm_motion(scores320, scores640, profile.motion_min)`。要求两组等长、数值合法、320 档末项与接缝测量相同、运动下限在 (0, 1] 内。原生入口还核对帧数及 320 档首尾像素。无效输入返回 `None`，不得据此放行。
3. 返回的 `MotionConfirmation` 在两档**同一段连续至少三帧**都达到原运动下限，且 640 档接缝不高于原上限时，才有 `confirmed = true`。这只验证相对首帧的变化。冻结在同一张纹理图上也可能满足。
4. 再计算各档相邻帧的 `motion_sad(previous, plane)`。每档用 `MotionTrace` 保存相对首帧的 `from_first` 和相对前帧的 `adjacent` 两组等长整数。调用 `@review.check_activity(small, large, clock, profile.fps, profile.motion_min)`，传入 `PresentationClock`。字段 `pts` 是含首帧的严格递增原始 PTS，`num`、`den` 是时间基的正分子、正分母。三者以 Double 存储安全整数。时间差先按整数刻度相减，再换算，拒绝缺失、非整数或超出精确范围的输入。首尾相隔至少一个标称帧间隔的达标三帧中，至少一次相邻变化须在两档同时严格大于 0.1%。缺失时间戳或无效证据不能放行。
5. 取同一段视频返回的 `Some(activity)`，用 `proof.with_activity(activity)` 更新确认结果。原生入口仅在最终 `confirmed` 为真时恢复放行，仍保留 `audit.passed = false`。顶层 `activity.start` 是最早合格窗口的首帧号，`step_end` 是其中首次共同活跃步的后一帧号，`span_seconds` 为窗口首末 PTS 之差。`supported = false` 时这些字段为零。普通拒绝和原来就通过的记录无需产生这项证据。

`at320` 和 `at640` 中的 `peak`、`second`、`seam` 是原始整数和，归一化时分母分别为 14,688,000 和 58,752,000。`longest` 和 `start` 是单档最长达标段的长度及起点，`joint_longest` 和 `joint_start` 对应两档同时达标的区间。帧号从 0 开始，并列取最早，没有达标帧时长度和起点均为 0。单档 `@review.motion320(raw, motion_min)` 可直接从连续的 320×180 灰度帧计算统计。

这些量比较的是各帧与首帧的差。一次跳变后保持静止也可能连续达标。交付前仍请连播检查。参阅[运动复核验证方案](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/motion/PROTOCOL.md)。

## 本地核对

在仓库根目录运行。把测试目标换成 `native`、`wasm`、`wasm-gc` 可检查同一套核心用例。Native 需要原生编译工具链。差分入口仅需 JS 构建及 Node 22.3+，它不读取视频。

```sh
moon test review --target js --release --deny-warn
moon build review/probe --target js --release --deny-warn
```

探针接受一个 JSON 数字参数，标准输入为顺序拼接的 144,000 字节，读完后关闭输入。有效时输出一行 JSON，退出 0。长度或限值无效时输出 `null`，退出 2。用 Node 在内存中生成四张测试平面可验证入口。将以下内容保存为本地 .mjs 脚本，在仓库根目录运行。

```js
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
const probe = '_build/js/release/build/review/probe/probe.js'
const input = Buffer.alloc(144000).fill(255, 86400)
const row = JSON.parse(execFileSync(process.execPath, [probe, '0.015'], { input }))
assert.equal(row.at160.sad, 0)
assert.equal(row.at320.sad, 14688000)
assert.equal(row.direction, 'above320_only')
assert.equal(row.disagree, true)
```

这组极端值只校验接口和整数边界，未模拟同一原片的实际缩放关系。要检查运动复核分支，按[原生构建步骤](../NATIVE.md)准备好可执行文件、Python 3.10+ 和支持 FFV1 的 FFmpeg、ffprobe，先按[说明](../EVIDENCE.md)在临时副本恢复验证材料，再运行以下命令。脚本临时生成受控短片，比较普通严格扫描、接缝复核及运动复核的输出和退出码。

```sh
python -I -B -X utf8 bench/motion/controls.py
```
