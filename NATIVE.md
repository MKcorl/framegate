# FrameGate 原生命令行

[实拍验证和消融实验](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/paired/README.md)分别记录了算法耗时、整批耗时和判定偏差。0.4.0 在全帧扫描时用 MoonBit 的 `analyze_gray` 同时提取证据和时序统计，沿用原来的阈值。首尾差超限时请实际连播复核，尤其是流水、浪花等持续变化的纹理。

[跨平台实拍批次与符号链接验证](FIELD.md) 使用四段可溯源的 CC0 实拍原片，和五条从原片制作的 1080p 交付对照。Windows 验证必须创建真实文件、目录符号链接。

0.5.0 在原生版增加两种可选复核模式。普通检查沿用 0.4.0 规则，严格全帧扫描在满足条件时共用解码，慢片可能更早触及单次超时，原生版和 [Node 版](CREATORS.md) 均写 v2，读取 v1 和 v2。回放 0.3.0 的证据时沿用旧公式。参阅[历史证据迁移](MIGRATION.md)，或试用[免上传的本地网页](web/README.md)。

## 先跑一次

已拿到可执行文件的用户只需准备含 libx264 的 [FFmpeg](https://ffmpeg.org/download.html)，把 ffmpeg 和 ffprobe 所在的可信绝对目录加入 PATH。使用 `ffmpeg -version` 和 `ffprobe -version` 核对。Windows 在程序目录打开 PowerShell，执行以下命令。macOS 和 Linux 把 `.\framegate.exe` 换成 `./framegate`。

```powershell
.\framegate.exe --demo
```

演示在当前目录创建独立文件夹。程序本地生成循环、静止、硬切三段无声视频，核对第一段通过、后两段分别命中 `frame.motion` 和 `frame.seam`，回放三条证据，成功退出码为 0。演示目录里的 `demo.json` 是可修改的合同。

## 检查自己的成片

以 10 秒循环海报为例。将视频放进 exports，报告目录 pending-qc 必须尚不存在。原生版按顺序展开目录第一层的常用视频文件，单个目录内按 UTF-16 文件名字典序处理。普通报告中多个目录的同名文件靠序号区分。

```powershell
.\framegate.exe --out pending-qc --evidence pending-qc/proof.jsonl kv-loop-1080p .\exports
.\framegate.exe --replay pending-qc/proof.jsonl
.\framegate.exe --strict-decode stock-loop-4k ".\loop 4K.mp4"
.\framegate.exe --jsonl --scan-motion .\profile.json .\one.mp4 .\two.mp4
```

- 默认在终端显示中文摘要。加 `--out pending-qc` 生成 report.txt 和 results.jsonl。报告含文件名。需要区分多个目录的同名文件时再加 `--manifest`，会在报告目录旁单独写入 pending-qc.inputs.local.jsonl。该文件含绝对路径，请留在本机。输出目录与证据文件均须新建。
- 原生版用临时文件暂存证据，写完才发布到指定路径。导出发生写入故障时终止批次，退出码为 1。采集失败或证据超过每条 2,000,000 个 UTF-16 码元的回放输入限制时，该条报告为未完成，其他条目继续。直接检查不受回放长度限制。进程意外中止后请检查残留的 .partial 文件。
- 文本模式对有动效要求的合同逐帧检查，可加 `--quick` 使用五点抽样。自动化的 `--jsonl` 与原 preflight.mjs 相同，默认五点抽样，加 `--scan-motion` 开启逐帧检查。两者的默认值不同。全片视觉扫描只覆盖选定视频轨，`--strict-decode` 另做完整音视频解码。
- 退出码 0 表示全通过或回放成功，1 表示参数或准备失败，2 表示有拒绝、采集未完成或回放失败。自动化必须检查最终退出码。遇到单文件错误继续，JSONL 的每个输入都有一行。采集失败没有可回放证据，对照结果和索引检查序号缺口。
- `--evidence` 单独指定新文件。证据包含自定义合同、灰度样本和测量数据，请按素材隐私要求保存。回放可离线执行，校验 SHA-256、递增序号并重新运行规则。它不能验证素材来源、恢复完整时间线、证明严格解码曾发生或发现全部删行和恶意重算。保留原文件和可信的批次清单。
- [合同要求、阈值及盲区](CREATORS.md) 适用。普通检查的 160×90 逐帧扫描最多输出 32 MiB 灰度数据，即 2,330 帧。ffprobe 等其他单次输出上限 16 MiB，每个外部进程最长 180 秒。超过限制按未完成处理。

## 对循环片追加复核

从 0.5.0 或当前候选源码构建后，在仓库根目录任选一条运行。两种模式自带逐帧扫描和严格音视频解码，直接向标准输出写 JSONL。开关必须放在首位，后接合同和文件或目录，不能与任何其他选项组合。Node 和 0.4.0 原生版均不提供这两个开关。

```powershell
.\dist\framegate.exe --guard-seam examples/browser/profile.json examples/browser
.\dist\framegate.exe --guard-motion examples/browser/profile.json examples/browser
```

这组[四秒样片](examples/browser/README.md)中，loop.mp4 放行，cut.mp4 接缝超限，still.mp4 运动不足。两条命令各输出三行，预期退出码均为 2。换成自己的素材时，合同和路径一起替换。

- `--guard-seam` 要求 `seam_max > 0`。在原检查通过时，再看 320×180 首尾差。仅这一档超限则转人工复看。原有拒绝仍然有效。
- `--guard-motion` 包含上述检查，另要求 `motion_min > 0`。只有原错误全部为 `frame.motion` 或 `frame.isolated`，且 160×90 和 320×180 接缝均合格，才追加两次逐帧解码。320×180 与 640×360 必须在**同一段至少连续三帧**中相对首帧同时达到原运动下限，且 640×360 接缝也合格。此时再用 ffprobe 读取全片逐帧 PTS。必须存在一组三帧跨越至少一个标称帧间隔，且其中同一步的相邻灰度变化在两档都严格大于 0.1%，才能恢复放行。顶层 `activity` 给出窗口和活动步证据，见[接口说明](review/README.md)。测量缺失或不一致不能恢复通过。

自动化读取顶层 `action`。仅 `allow` 对应 `passed: true`，其余为 `review`（请人工复看）、`reject`（拒绝）或 `unassessed`（无法判定）。只要有一条未放行，批次退出 2。参数或准备失败退出 1。原判保留在 `audit.passed`，因此可能和顶层不同。采集失败时检查 `error`，可能没有 `audit`。

复核沿用 3 至 2,330 帧的范围，追加解码按实际帧数限量流式读取。处理过程中请保持原片不变。相对首帧连续达标也可能来自画面突变后停住，请结合连播判断。复核行只列文件名，跨目录有同名文件时请分批。

两种输出的 `schema` 分别是 `framegate.guard.v1` 和 `framegate.motion.v1`，均标记 `replayable: false`。需要可回放的原判时，另跑上面的普通文本检查，加上 `--strict-decode` 并指定新的证据文件。参阅[复核字段和算法](review/README.md)。

## 从源码构建

构建需要带 core/async 的 [MoonBit 工具链](https://www.moonbitlang.com/download/)、C 编译器与 Python 3.10+。Windows 安装 Visual Studio C++ 生成工具和 Windows SDK，在 **x64 Native Tools Command Prompt** 运行。Linux 和 macOS 可用 `python3`。构建工具只用标准库，成功后把 release 产物放到 dist。运行时无需 MoonBit、Node 或 Python。

```sh
moon version --all
moon check --target native --deny-warn
moon test . --target native
moon test review --target native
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

[原生入口](cmd/native/main.mbt) 负责批次和报告，[进程适配器](cmd/native/process.mbt) 使用 MoonBit 标准库传递独立参数，关闭交互输入，限制输出并处理超时。[测量层](cmd/native/measure.mbt) 用 ffprobe 读取轨道和包时间戳，用 FFmpeg 解码和缩放。两种入口复用 [合同和规则](framegate.mbt)、[选帧](scan.mbt)、[时间统计](temporal.mbt) 与 [报告](summary.mbt)。[计时方法和原始数据](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/e2e.md) 单列进程启动与解码的影响。外部工具不随程序分发。


## 离线汇总复核结果（0.5.1 候选）

在 Bash、cmd 或 PowerShell 7.4 及以上版本执行。Windows 把程序名换成 `.\dist\framegate.exe`。使用新文件名，重定向会覆盖同名文件。

```sh
./dist/framegate --guard-motion examples/browser/profile.json examples/browser > batch.jsonl
./dist/framegate --summarize-guard batch.jsonl
```

两条命令预期均退出 2。三条记录中 `allow` 为 1、`reject` 为 2。单独运行第二条不需要视频或 FFmpeg。全放行退出 0。遇到空文件、非法 UTF-8、重复键、超限行或矛盾的交接字段时退出 1，错误写入 stderr，不输出部分汇总。每行最多 1200 万字节、400 万个 UTF-16 代码单元，末尾换行可省。

`review` 是待复看，`unassessed` 是未能完成检查。`restored` 已包含在放行数内，`errors` 与拒绝或未完成有重叠。工具对每行计一次，不去重，不检查报告是否完整，无法验证原片或重做判定。请按同一配置和模式分别保存文件，对照输入文件数和清单，单独复看 restored 项。仅看退出码不能判断素材是否齐全。普通证据仍使用 `--replay`。
