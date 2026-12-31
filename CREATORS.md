# FrameGate 使用指南

下文介绍 Node 入口。也可使用 [0.4.0 的 MoonBit 原生版](https://github.com/MKcorl/framegate/blob/v0.4.0/NATIVE.md)，两种入口都需要另装 FFmpeg 和 ffprobe。自 0.4.0 起，普通检查写入 v2 证据，仍可读取 v1。升级前请[保留历史记录](https://github.com/MKcorl/framegate/blob/v0.4.0/MIGRATION.md)。

0.5.0 的 `--guard-seam` 和 `--guard-motion` 仅供原生版单独运行，见对应源码中的 `NATIVE.md`。Node 的参数和判定保持不变。

先把待检查的文件复制到一个工作目录，或直接选择原文件所在目录。程序只读视频，报告写入启动时的工作目录。目录模式只读取第一层的常见视频扩展名。子目录、链接和其他后缀不自动加入。单独指定文件时仍会尝试检查。

## 第一次运行

准备 [Node.js](https://nodejs.org/) 22.3 或更新版本，以及包含 ffmpeg、ffprobe 和 libx264 的 [FFmpeg](https://ffmpeg.org/download.html)。在终端用 `node -v`、`ffmpeg -version`、`ffprobe -version` 检查是否可用。源码版另需 [MoonBit 工具链](https://www.moonbitlang.com/download/)，程序会自动构建。便携版包含已编译的 MoonBit 核心。

在解压后的目录打开终端。先运行下面的演示，程序会自己生成三段无声视频，检查后再回放证据。正常循环应通过，静止和片尾跳变应拒绝。

```sh
node framegate.mjs --demo
```

Windows 也可以双击 FrameGate.cmd 运行演示。拖动文件或目录到该脚本会按 1080p 循环海报规格检查。报告存于脚本旁。其他规格请用终端指定。

## 选定合同

| 输入参数 | 画面与时间 | 声音 | 运动下限 | 首尾差上限 |
| --- | --- | --- | --- | --- |
| kv-loop-1080p | 1920×1080，9.95–10.05 秒 | 无音轨 | 5% | 1.5% |
| stock-loop-4k | 3840×2160，9.95–30.05 秒 | 无音轨 | 3% | 2.5% |
| vertical-ad-1080p | 1080×1920，15–60.05 秒 | 需音轨 | 关闭 | 关闭 |

三种示例均要求 H.264、yuv420p、30 fps，体积分别不超过 100、500、200 MB。它们是可编辑的交付约定，不代表平台官方标准。客户有不同要求时复制 examples/profile.json 修改，比例按 0–1 填写，两个运动阈值填 0 表示仅检查技术规格。

```sh
node framegate.mjs kv-loop-1080p "./exports"
node framegate.mjs --strict-decode --evidence stock-loop-4k "./a.mp4" "./b.mp4"
node framegate.mjs vertical-ad-1080p "./portrait"
node framegate.mjs --quick examples/profile.json "./drafts"
```

循环类默认扫描每帧，保留首帧、内部差值最大的帧和尾帧参与判定。最多 2330 帧，超限将报告采集失败。长片可用 `--quick` 恢复五帧抽查。抽查可能漏掉短时变化，也可能因为先数帧再抽帧而更慢。竖屏预设默认只看规格，额外使用 `--strict-decode` 检查音视频解码错误。静音音轨仍是音轨。

## 怎样读结果

- report.txt 逐项列出通过、拒绝和无法完成检查的文件。results.jsonl 每行对应一个输入。顺序与 inputs.local.jsonl 中的编号一致，同名文件用编号区分。后者有本地绝对路径，请勿外发。
- `frame.motion` 提示全画面变化低。若画面只有一个小图标在动，请看局部变化提示。扫描至少四帧时，至少两帧要达到运动下限。只有一帧达标会触发 `frame.isolated`。五帧抽查和没有次高差值的旧证据仍沿用原规则。请回看连续画面。
- `frame.seam` 提示首尾差过大。匀速循环时首尾可能相差一个正常步长，请结合普通邻帧差和实际回放判断。Node 的提示不会自动改写合同结果。
- `video.frame_count` 提示声明与实际帧数不一致。请先在源工程重新导出，再运行严格解码。未声明总帧数时，严格模式与逐帧扫描改用视频包时间跨度核对时长，无法排除中途缺帧。
- `--evidence` 额外保存 evidence.jsonl，内有可能识别画面内容的灰度图。只在需要时开启。用 `node scripts/replay.mjs "报告目录/evidence.jsonl"` 校验决策。回放只重算已保存的帧与元数据，无法重做采集、还原整片或证明来源。采集失败的文件没有回放记录。

命令退出码为 0 表示全部通过，2 表示至少一个拒绝或未完成，1 表示参数、环境或报告错误。演示成功复现三个预期结果时返回 0。只处理有权检查的素材，分享前检查文件名、自定义合同、路径和错误详情。
