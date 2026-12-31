# FrameGate · 视频批量交付质检

[在线体验 · Live demo](https://mkcorl.github.io/framegate/)　[0.5.1 发布说明](https://github.com/MKcorl/framegate/releases/tag/v0.5.1)　[Mooncakes](https://mooncakes.io/docs/MKcorl/framegate)　[原生 CLI](../NATIVE.md)　[中文指南](../CREATORS.md)　[English & API](../README.md)

交付一批 AI 动效、循环海报或短视频前，先找出画面时长不足、疑似静帧、首尾跳变和格式不符的文件。FrameGate 读取本地素材，按交付配置生成报告。原生 CLI 可以逐帧扫描，普通模式还能导出可回放的 JSONL 证据。

**当前分支试验**　[原生视觉复核与实测结果](../docs/vision.md) 包含全局亮度、局部结构接缝和持续运动分析。从本分支编译后使用 `--inspect-vision`。正式 0.5.1 和在线演示仍沿用原有功能。

**0.5.1 已正式发布。** 在 MoonBit 项目中运行 `moon add MKcorl/framegate@0.5.1` 安装库。只想试用时，打开[在线演示](https://mkcorl.github.io/framegate/)，依次选择循环、静止和断缝，也可以拖入本地短片。网页只抽取 30 个时间点，可能漏掉闪帧或真实末帧。核对轨道、音频、时长与全片解码请使用 CLI。

发布提交 `5a820c6` 的 [main 产品 CI](https://github.com/MKcorl/framegate/actions/runs/52966282417) 和[研究 CI](https://github.com/MKcorl/framegate/actions/runs/52966282508) 均已通过。Windows、Linux、macOS 测试了同一提交构建的本地包。发布后另在 Windows 上使用空的 `MOON_HOME` 从 Mooncakes 安装 0.5.1，核对全部 149 个文件，运行四后端 API 和文档示例，并从下载包编译原生 CLI。

## 从源码运行原生 CLI

获取 [v0.5.1 源码](https://github.com/MKcorl/framegate/tree/v0.5.1) 后进入仓库根目录。0.5.1 新增离线复核汇总，由 MoonBit 完成原生构建、包校验和[单文件网页](../web/README.md)生成。原有判定和回放规则保持不变。

使用 **moonc ≥ 1.0.0-rc3**、C 编译器和包含 libx264 的 FFmpeg、ffprobe。Windows 请使用 x64 MSVC 开发环境，把下列程序名换成 `.\dist\framegate.exe`。原生构建和运行都无需 Python 或 Node。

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

## 复验与历史记录

- 在当前源码根目录运行 `moon run tools/consume/cli --target native --release --deny-warn -- local`，用独立项目测试本地模块和两个文档示例。JS 目标需要 Node.js 22.3+。
- 要核对已发布的 ZIP，请按[正式包复验步骤](../README.md#verify-the-published-package)从 v0.5.1 标签生成预期回执。标签和已发布包里的 README 保留了发布前的措辞。主线已更正文档，文件摘要与标签不同。
- [0.5.0 三平台公网安装记录](https://github.com/MKcorl/framegate/actions/runs/52937510941)仅用于历史版本对照。独立研究复现使用固定归档、Python 和 NumPy。

[实拍、消融与跨语言基准复算](../EVIDENCE.md) · [四后端 CI 配置](workflows/stable_check.yml) · [验证局限](../VALIDATION.md) · [Apache-2.0](../LICENSE)
