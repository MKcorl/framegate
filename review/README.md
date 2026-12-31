# 双尺度接缝复核（实验）

本分支新增[原生批处理入口和实测](../bench/guard/README.md)。`SeamReview::handoff` 将原判定、原首尾差及合同上限与本次复核关联。调用方仍须独立验证流、帧序和像素一致性。原本已拒绝的文件不能通过复核自动放行。

当循环片的首尾差随缩放尺寸改变而跨过同一条合同上限时，`review_seam` 提醒创作者连播复看。它只测首尾两帧。运动、次峰、时序、轨道、时长和音频仍由原有流程检查。两档结果相同也不能证明肉眼无缝。

这是实验工作树中的独立 MoonBit 子包。已发布的 0.4.0 不提供这个导入路径。原始报告的 `passed`、退出码和 v1/v2 证据都不受影响。需要留存时另存复核结果，不给原记录增加字段。

## 调用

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

## 读结果

`Some(SeamReview)` 含 `seam_max`、`at160`、`at320`、`direction` 和 `disagree`。逐像素绝对差之和 `sad` 与分母 `denominator` 均为 Int32。两档分母分别为 3,672,000 和 14,688,000，恰为对应的最大可能和。两个整数先转 Double，再相除一次得到 `delta`。直接比较未舍入到显示精度的 `delta`，恰好等于上限时计入限内。

| JSON 方向 | 含义 | disagree |
|---|---|---|
| `disabled` | 上限为零 | false |
| `both_within` | 两档均在限内 | false |
| `both_above` | 两档均超限 | false |
| `above160_only` | 仅 160×90 超限 | true |
| `above320_only` | 仅 320×180 超限 | true |

例如[已有实拍记录](../bench/loops/results/summary.json)中的 `c144638471.webm`，首尾差分别为 54,442 / 3,672,000 和 231,509 / 14,688,000。上限为 1.5% 时只有 320×180 超限。这条已知分歧用于回归验证。两个尺寸都没有独立的感知真值，不能据此估算新素材的误放率或替代真人盲评。

## 本地核对

在仓库根目录运行。把测试目标换成 `native`、`wasm`、`wasm-gc` 可检查同一套核心用例。Native 需要原生编译工具链。差分入口仅需 JS 构建及 Node 22.3+，它不读取视频。

```sh
moon test review --target js --release --deny-warn
moon build review/probe --target js --release --deny-warn
```

探针接受一个 JSON 数字参数，标准输入为顺序拼接的 144,000 字节，读完后关闭输入。有效时输出一行 JSON，退出 0。长度或限值无效时输出 `null`，退出 2。用 Python 3 在内存中生成四张测试平面可验证入口。

```python
import json
import subprocess

probe = "_build/js/release/build/review/probe/probe.js"
data = bytes(86400) + bytes([255]) * 57600
row = json.loads(subprocess.check_output(["node", probe, "0.015"], input=data))
assert row["at160"]["sad"] == 0
assert row["at320"]["sad"] == 14688000
assert row["direction"] == "above320_only" and row["disagree"]
```

这组极端值只校验接口和整数边界，未模拟同一原片的实际缩放关系。
