# FrameGate · 视频批量交付质检

[在线体验 · Live demo](https://mkcorl.github.io/framegate/)　[原生 CLI](../NATIVE.md)　[中文指南](../CREATORS.md)　[English & API](../README.md)　[Mooncakes](https://mooncakes.io/docs/MKcorl/framegate)

交付一批 AI 动效、循环海报或短视频前，先找出画面时长不足、疑似静帧、首尾跳变和格式不符的文件。FrameGate 读取本地素材，按交付配置生成报告。原生 CLI 可以逐帧扫描，普通模式还能导出可回放的 JSONL 证据。

**先看三个样例。** 打开[免安装演示](https://mkcorl.github.io/framegate/)，依次选择循环、静止和断缝，也可以拖入自己的短片。视频留在设备上。网页只抽取 30 个时间点，可能漏掉闪帧或真实末帧。核对轨道、音频、时长与全片解码请使用 CLI。

## 从源码运行 0.5.1 候选

正式版仍是 [0.5.0](https://github.com/MKcorl/framegate/tree/v0.5.0)。本分支新增离线复核汇总，由 MoonBit 完成原生构建、包校验和[单文件网页](../web/README.md)生成。原有判定和回放规则保持不变。

在仓库根目录，使用 **moonc ≥ 1.0.0-rc3**、C 编译器和包含 libx264 的 FFmpeg、ffprobe。Windows 请使用 x64 MSVC 开发环境，把下列程序名换成 `.\dist\framegate.exe`。原生构建和运行都无需 Python 或 Node。

```sh
moon run tools/build/cli --target native --release --deny-warn
./dist/framegate --demo
./dist/framegate --guard-motion examples/browser/profile.json examples/browser/loop.mp4 > guard.jsonl
./dist/framegate --summarize-guard guard.jsonl
```

第一条构建程序。第二条生成三个短片并验证证据，预期一条通过、两条拒绝。第三条检查一条合格样片，将结果写入 UTF-8 文件，第四条离线汇总，预期放行一条。重定向请使用 Bash、cmd 或 PowerShell 7.4 以上。将第三条的样片路径换成 `examples/browser` 便可批量检查，预期两条不合格，退出 2。

已有 Node.js 22.3+ 和 MoonBit 工具链的用户还可以运行 `node framegate.mjs --demo`。Windows 用户可双击 `FrameGate.cmd` 启动 Node 示例。

## 交付与复核

- 要保存可回放证据，请用[普通批处理](../NATIVE.md)的 `--evidence` 和 `--replay`。
- `--guard-seam` 和 `--guard-motion` 分别复核接缝和运动。只按顶层 `action` 交接。只有 `allow` 可自动放行。汇总不重新解码，也无法识别遗漏的行。
- 用 `moon add MKcorl/framegate@0.5.0` 安装正式库。候选版在源码根目录运行 `moon run tools/consume/cli --target native --release --deny-warn -- local`，测试独立消费项目和两个文档示例。JS 目标的测试需要 Node 22.3+。固定归档的研究对照单独使用 Python 和 NumPy。

[实拍、消融与跨语言基准复算](../EVIDENCE.md) · [正式包三平台安装记录](https://github.com/MKcorl/framegate/actions/runs/52937510941) · [四后端 CI](workflows/stable_check.yml) · [验证局限](../VALIDATION.md) · [Apache-2.0](../LICENSE)
