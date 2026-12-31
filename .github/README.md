# FrameGate · 视频批量交付质检

**[在线体验（实验预览） · Experimental demo](https://mkcorl.github.io/framegate/)**　[中文上手](https://github.com/MKcorl/framegate/blob/v0.4.0/CREATORS.md)　[English guide & API](https://github.com/MKcorl/framegate/blob/v0.4.0/README.md)　[Mooncakes](https://mooncakes.io/docs/MKcorl/framegate)　[实验与原始数据](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6#readme)

交付一批 AI 动效或循环视频前，先找出画面时长不足、静帧、首尾跳变和格式不符的文件。FrameGate 按交付配置检查，输出可读报告、逐文件 JSONL 和可回放证据。最终观感仍需人工连播确认。

- **正式版 [v0.4.0](https://github.com/MKcorl/framegate/tree/v0.4.0)** 提供 MoonBit 库、[原生 CLI](https://github.com/MKcorl/framegate/blob/v0.4.0/NATIVE.md) 和 Node 入口。源码构建要求 **moonc ≥ 1.0.0-rc3**。在已有 MoonBit 项目中运行 `moon add MKcorl/framegate@0.4.0`，然后试用[最小导入示例](https://github.com/MKcorl/framegate/blob/v0.4.0/README.md#use-the-library)。
- **网页是独立实验**。选择「循环」「静止」「断缝」或拖入自己的短片。视频留在本机。浏览器只抽取 30 个画面样本，可能漏掉闪帧或真实末帧。时长、编码、音轨与全帧扫描请用 CLI。[网页源码](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6/web)和双尺度复看提示属于实验分支，未作为新版发布到 Mooncakes。

## 一条命令跑通示例

安装上述 MoonBit 工具链、Node.js 22.3+、带 libx264 的 FFmpeg 和 FFprobe。解压 [0.4.0 源码](https://github.com/MKcorl/framegate/archive/refs/tags/v0.4.0.zip)后，在项目根目录运行以下命令。Windows 也可双击 `FrameGate.cmd`。

```sh
node framegate.mjs --demo
```

命令会编译 MoonBit 核心，生成三条无声短片，执行检查并回放证据。预期循环通过，静止命中 `frame.motion`，断缝命中 `frame.seam`，整套演示退出码为 0。打开输出目录中的 `report.txt` 或 `results.jsonl` 查看原因。请勿公开含本地路径的 `inputs.local.jsonl`。

## 核心职责与可复现证据

| 层次 | 代码与复核方式 |
| --- | --- |
| MoonBit 核心 | [规则判定](https://github.com/MKcorl/framegate/blob/v0.4.0/framegate.mbt)、[取帧](https://github.com/MKcorl/framegate/blob/v0.4.0/scan.mbt)、[时序统计](https://github.com/MKcorl/framegate/blob/v0.4.0/temporal.mbt)、[证据回放](https://github.com/MKcorl/framegate/blob/v0.4.0/replay.mbt)及[原生批处理](https://github.com/MKcorl/framegate/tree/v0.4.0/cmd/native)由 MoonBit 实现。FFprobe 读取流信息，FFmpeg 解码和缩放。 |
| 运行依赖 | 编译好的原生 CLI 检查视频需要 FFmpeg 和 FFprobe，无需 Python 或 Node。Node 入口需要 Node，网页运行 MoonBit 编译出的 JavaScript。 |
| 全仓统计 | [GitHub 语言接口](https://api.github.com/repos/MKcorl/framegate/languages)在 2026-12-31 显示 Python 220,304 字节、MoonBit 96,710 字节，Python 排第一。这份统计包含工具和测试。 |
| 正式包实装 | [三平台安装记录](https://github.com/MKcorl/framegate/actions/runs/52896724059)中查看各系统的 `Independently install the public 0.4.0 release and exercise the README` 步骤。从空 MOON_HOME 安装 0.4.0，核对 152 个包文件，Native、JS、Wasm、Wasm GC 各通过 5 项 API 测试和 1 个 README 示例。[复验脚本](https://github.com/MKcorl/framegate/blob/5bb68d0c72c39c2ddc86f497a3f2344765175ed6/scripts/check-published.py)在实验分支，验证对象是公开正式包。 |

<details>
<summary>如何复核源码分工与安装结果</summary>

按 v0.4.0 的 Git 文件字节计数，23 个 `.mbt` 文件共 95,639 字节，其中排除 `_test.mbt` 和 `_wbtest.mbt` 后为 62,798 字节。38 个 `.py` 文件中，`bench/` 基准占 122,997 字节，`scripts/build-native.py`、`scripts/build-browser.py`、`scripts/portable.py` 共 6,331 字节，其他测试与验证工具占 90,976 字节。此处按扩展名和路径计数，GitHub 使用自己的语言分类。

在 v0.4.0 源码根目录运行 `python -I -B -X utf8 scripts/check-consumer.py`，可离线打包并在新项目里测试四个目标。需备好 Python 3.12、MoonBit、Node 和原生 C 工具链。跨平台请比较解压后 152 个文件的路径与内容摘要（`member_map_sha256`），各系统生成的 ZIP 文件本身可能不同。

要验证线上正式包，请在[固定的实验源码](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6)根目录运行 `python -I -B -X utf8 scripts/check-published.py`。需要相同的工具和网络。成功时输出 `FRAMEGATE_PUBLISHED`，包含版本、归档哈希、文件数和各目标测试结果。

复算 17 条实拍的历史配对实验时，请使用[原实验提交 78d5828](https://github.com/MKcorl/framegate/tree/78d58289475cc5a4ae2da446fa4d2cf7419cf7de)，在该版本根目录用 Python 3.12 和 NumPy 2.5.3 运行 `python -I -B -X utf8 bench/paired/check_results.py`。在 0.4.0 直接运行会因源码指纹不同而停止。历史耗时不代表当前版本的速度。

</details>

[正式版 CI](https://github.com/MKcorl/framegate/actions/runs/52886982144) · [验证范围与已知局限](https://github.com/MKcorl/framegate/blob/v0.4.0/VALIDATION.md) · [版本迁移](https://github.com/MKcorl/framegate/blob/v0.4.0/MIGRATION.md) · [同算法基准及负结果](https://github.com/MKcorl/framegate/blob/5bb68d0c72c39c2ddc86f497a3f2344765175ed6/bench/ALLOCATION.md) · [Apache-2.0](https://github.com/MKcorl/framegate/blob/v0.4.0/LICENSE)
