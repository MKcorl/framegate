# FrameGate · 视频批量交付质检

[在线体验 · Live demo](https://mkcorl.github.io/framegate/)　[原生 CLI](https://github.com/MKcorl/framegate/blob/main/NATIVE.md)　[中文指南](https://github.com/MKcorl/framegate/blob/main/CREATORS.md)　[English & API](https://github.com/MKcorl/framegate/blob/main/README.md)　[Mooncakes](https://mooncakes.io/docs/MKcorl/framegate)

交付一批 AI 动效、循环海报或短视频前，先找出画面时长不足、疑似静帧、首尾跳变和格式不符的文件。FrameGate 读取本地素材，按交付配置生成报告。原生 CLI 可以逐帧扫描，普通模式还能导出可回放的 JSONL 证据。

**先看三个样例。** 打开[免安装演示](https://mkcorl.github.io/framegate/)，依次选择循环、静止和断缝，也可以拖入自己的短片。视频留在设备上。网页只抽取 30 个时间点，可能漏掉闪帧或真实末帧。核对轨道、音频、时长与全片解码请使用 CLI。

## 从源码运行 0.5.0

在仓库根目录，使用 **moonc ≥ 1.0.0-rc3**、C 编译器、Python 3.12 和包含 libx264 的 FFmpeg、ffprobe。Windows 请使用 x64 MSVC 开发环境，把下列程序名换成 `.\dist\framegate.exe`。原生程序构建后无需 Python 或 Node。

```sh
python scripts/build-native.py
./dist/framegate --demo
./dist/framegate --guard-motion examples/browser/profile.json examples/browser/loop.mp4
```

第一条构建程序。第二条生成三个短片并验证证据，预期一条通过、两条拒绝。第三条检查一条合格样片，预期输出 `"action":"allow"` 并退出 0。将最后一个参数换成 `examples/browser` 便可批量检查，预期两条不合格，退出 2。

已有 Node.js 22.3+ 和 MoonBit 工具链的用户还可以运行 `node framegate.mjs --demo`。Windows 用户可双击 `FrameGate.cmd` 启动 Node 示例。

## 如何选择入口

| 目的 | 原生入口 | 如何看结果 |
|---|---|---|
| 保留交付证据 | `--strict-decode --out 新目录 --evidence 新目录/proof.jsonl` | 按原配置生成报告，用 `--replay` 复算 |
| 防止缩小画面掩盖跳缝 | `--guard-seam` | 原先通过、但高一档接缝超限时转人工复看 |
| 复查缩小画面后消失的运动 | `--guard-motion` | 只复查纯运动拒绝。320 和 640 两档必须在同一段连续三帧达标，三档接缝都须合格。窗口须跨至少一个标称帧间隔，且有一次共同相邻变化超过 0.1% |

两种复核入口均为严格 JSONL 模式，后接配置与输入路径。读顶层 `action` 和 `passed`，只有 `allow` 可以自动放行。复核可保留原拒绝报告并给出新的通过结论，此时 `audit.passed` 仍为 false。复核结果不用于证据回放。处理期间文件必须保持不变。灰度变化可能来自闪烁、噪声或光照变化；成片仍需连播确认。

## 在 MoonBit 项目中使用

运行 `moon add MKcorl/framegate@0.5.0`。参见[最小导入与两个测试](https://github.com/MKcorl/framegate/blob/main/README.md#use-the-library)和[复核接口](https://github.com/MKcorl/framegate/blob/main/review/README.md)。时序分析、阈值、证据复算与原生采集调度由 MoonBit 实现。FFmpeg 负责解码和缩放。Native、JS、Wasm 与 Wasm GC 共享规则库。

[跨语言计时](https://github.com/MKcorl/framegate/blob/main/bench/motion/README.md)　[运动消融](https://github.com/MKcorl/framegate/blob/main/bench/motion/CONFIRMATION.md)　[普通严格扫描整批对照](https://github.com/MKcorl/framegate/blob/main/bench/guard/README.md)　[实拍清单和独立测量](https://github.com/MKcorl/framegate/blob/main/bench/loops/README.md)　[版本迁移](https://github.com/MKcorl/framegate/blob/main/MIGRATION.md)

## 复验与边界

- 在解压源码根目录执行 `python -I -B -X utf8 scripts/check-consumer.py --output local.json`，验证离线打包、消费项目的 7 个 API 测试及 2 个文档示例。准备好 Node、MoonBit 与原生工具链。正式发布后用 `python -I -B -X utf8 scripts/check-published.py --expected local.json --output installed.json`，在空 MOON_HOME 核对线上成员。输出文件须尚不存在。
- [CI](https://github.com/MKcorl/framegate/actions/workflows/stable_check.yml)包含 check、build、test、原生跨平台和实际素材对照。0.4.0 的[三平台包安装回执](https://github.com/MKcorl/framegate/actions/runs/52896724059)和[旧版源码](https://github.com/MKcorl/framegate/tree/v0.4.0)可供对照。
- [语言统计](https://api.github.com/repos/MKcorl/framegate/languages)包含大量 Python 基准与验证脚本。全仓按字节统计时 Python 占比高，运行时职责见[模块说明](https://github.com/MKcorl/framegate/blob/main/README.md#architecture)。各语言对照应把采集调度、解码和规则核耗时分开。
- 复算 17 条实拍的历史配对实验请使用[固定的 78d5828](https://github.com/MKcorl/framegate/tree/78d58289475cc5a4ae2da446fa4d2cf7419cf7de)，避免混用新旧代码指纹。对于[HD30 容器子集](https://github.com/MKcorl/framegate/blob/main/examples/hd30/README.md)，还须单独确认封装格式。

[Apache-2.0](https://github.com/MKcorl/framegate/blob/main/LICENSE) · [验证范围与局限](https://github.com/MKcorl/framegate/blob/main/VALIDATION.md)
