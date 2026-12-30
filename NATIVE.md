# FrameGate 原生命令行

[新增实拍验证和消融实验](bench/paired/README.md)分别记录了算法耗时、整批耗时和判定偏差。预览分支在全帧扫描时用 MoonBit 的 `analyze_gray` 同时提取证据和时序统计，沿用原来的阈值。首尾差超限时请实际连播复核，尤其是流水、浪花等持续变化的纹理。

[跨平台实拍批次与符号链接验证](FIELD.md) 使用四段可溯源的 CC0 实拍原片，和五条从原片制作的 1080p 交付对照。Windows 验证必须创建真实文件、目录符号链接。

`fix/versioned-seam` 是基于 `78d5828` 的 0.4.0 候选源码。新版 Native 和 [Node 版](CREATORS.md) 均写 v2，读取 v1 和 v2。请先阅读[历史证据迁移](MIGRATION.md)。Mooncakes 上的 0.3.0 仍使用旧公式。也可试用[免上传的本地网页](web/README.md)。

## 先跑一次

已拿到可执行文件的用户只需准备含 libx264 的 [FFmpeg](https://ffmpeg.org/download.html)，把 ffmpeg 和 ffprobe 所在的可信绝对目录加入 PATH。使用 `ffmpeg -version` 和 `ffprobe -version` 核对。Windows 在程序目录打开 PowerShell，执行以下命令。macOS 和 Linux 把 `.\framegate.exe` 换成 `./framegate`。

```powershell
.\framegate.exe --demo
```

演示在当前目录创建独立文件夹。程序本地生成循环、静止、硬切三段无声视频，核对第一段通过、后两段分别命中 `frame.motion` 和 `frame.seam`，回放三条证据，成功退出码为 0。演示目录里的 `demo.json` 是可修改的合同。

## 检查自己的成片

以 10 秒循环海报为例。将视频放进 exports，报告目录 review 必须尚不存在。原生版按顺序展开目录第一层的常用视频文件，单个目录内按 UTF-16 文件名字典序处理。多个目录同名文件靠序号区分。

```powershell
.\framegate.exe --out review --evidence review/proof.jsonl kv-loop-1080p .\exports
.\framegate.exe --replay review/proof.jsonl
.\framegate.exe --strict-decode stock-loop-4k ".\loop 4K.mp4"
.\framegate.exe --jsonl --scan-motion .\profile.json .\one.mp4 .\two.mp4
```

- 默认在终端显示中文摘要。加 `--out review` 生成 report.txt 和 results.jsonl。报告含文件名。需要区分多个目录的同名文件时再加 `--manifest`，会在报告目录旁单独写入 review.inputs.local.jsonl。该文件含绝对路径，请留在本机。输出目录与证据文件均须新建。
- 原生版用临时文件暂存证据，写完才发布到指定路径。导出发生写入故障时终止批次，退出码为 1。采集失败或证据超过每条 2,000,000 个 UTF-16 码元的回放输入限制时，该条报告为未完成，其他条目继续。直接检查不受回放长度限制。进程意外中止后请检查残留的 .partial 文件。
- 文本模式对有动效要求的合同逐帧检查，可加 `--quick` 使用五点抽样。自动化的 `--jsonl` 与原 preflight.mjs 相同，默认五点抽样，加 `--scan-motion` 开启逐帧检查。两者的默认值不同。全片视觉扫描只覆盖选定视频轨，`--strict-decode` 另做完整音视频解码。
- 退出码 0 表示全通过或回放成功，1 表示参数或准备失败，2 表示有拒绝、采集未完成或回放失败。自动化必须检查最终退出码。遇到单文件错误继续，JSONL 的每个输入都有一行。采集失败没有可回放证据，对照结果和索引检查序号缺口。
- `--evidence` 单独指定新文件。证据包含自定义合同、灰度样本和测量数据，请按素材隐私要求保存。回放可离线执行，校验 SHA-256、递增序号并重新运行规则。它不能验证素材来源、恢复完整时间线、证明严格解码曾发生或发现全部删行和恶意重算。保留原文件和可信的批次清单。
- [合同要求、阈值及盲区](CREATORS.md) 适用。逐帧上限是 32 MiB 灰度输出，即 2,330 帧。ffprobe 等其他单次输出上限 16 MiB，每个外部进程最长 180 秒。超过限制按未完成处理。不要把首尾接近当作观感无缝的保证。

## 从源码构建

构建需要带 core/async 的 [MoonBit 工具链](https://www.moonbitlang.com/download/)、C 编译器与 Python 3.10+。Windows 安装 Visual Studio C++ 生成工具和 Windows SDK，在 **x64 Native Tools Command Prompt** 运行。Linux 和 macOS 可用 `python3`。构建工具只用标准库，成功后把 release 产物放到 dist。运行时无需 MoonBit、Node 或 Python。

```sh
moon version --all
moon check --target native --deny-warn
moon test . --target native
python scripts/build-native.py
./dist/framegate --demo
python scripts/native-creator.py ./dist/framegate
moon test cmd/native --target native
```

Windows 在命令中使用 `dist\framegate.exe`。安装 Node.js 22.3+ 后，还能运行原版和原生版的逐项对照。

```sh
moon build --target js
python scripts/native-parity.py ./dist/framegate
```

[原生入口](cmd/native/main.mbt) 负责批次和报告，[进程适配器](cmd/native/process.mbt) 使用 MoonBit 标准库传递独立参数，关闭交互输入，限制输出并处理超时。[测量层](cmd/native/measure.mbt) 用 ffprobe 读取轨道和包时间戳，用 FFmpeg 解码和缩放。两种入口复用 [合同和规则](framegate.mbt)、[选帧](scan.mbt)、[时间统计](temporal.mbt) 与 [报告](summary.mbt)。[计时方法和原始数据](bench/e2e.md) 单列进程启动与解码的影响。外部工具不随程序分发。
