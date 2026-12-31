# 横屏 HD30 无音轨交付预检

用于批量检查已准备好的横屏 MP4 素材。技术字段取自 [Shutterstock Contributor 视频技术说明](https://submit.shutterstock.com/help/en/articles/10594637-what-are-the-technical-requirements-for-video) 中的一组选项，页面标注 2025 年 12 月 17 日。这个示例没有平台授权或客户背书。通过预检仍需核查容器、画面、权利和投稿资格。

## 选择范围

| 字段 | 页面列举或建议 | 本次操作定义 |
| --- | --- | --- |
| 容器 | QuickTime MOV、MP4 | 只接收 MP4，**须额外检查** |
| 时间与大小 | 5 至 60 秒，最高 10 GB | 两端包含在内，10 GB 按十进制换算 |
| 画幅 | 支持多种横竖尺寸 | 只选横屏 1920×1080 |
| 帧率 | 30 为多个选项之一 | 平均帧率 30 fps，容差 ±0.001 为项目取值 |
| 编码 | 包含 H.264 并建议最高质量 | 只检查 H.264 标识，不能据此判断画面质量 |
| 声音 | 原则上无音频，增强内容和编辑类有例外 | 不允许任何音轨，包括静音音轨 |

项目另外限定 yuv420p、单可播放视频轨、无有效旋转、已声明像素比为 1:1，并检查解码及显式帧数。Rec.709 是页面偏好，未设硬门槛。示例关闭运动与接缝检测，适用于非循环视频。本示例排除 25 fps、29.97 fps、MOV 和其他尺寸，这些选项中的多种也在官方清单中。

## 在 FrameGate 0.4.0 下运行

从已构建的项目根目录执行。示例文件位于 examples/hd30/。换成自己的两个输入文件，每次选择未使用过的证据文件名。

~~~sh
dist/framegate --strict-decode --jsonl --evidence native.jsonl examples/hd30/profile.json first.mp4 second.mp4
node scripts/replay.mjs native.jsonl
~~~

也可以使用 Node 采集，并在 Native 回放。

~~~sh
node scripts/preflight.mjs --strict-decode --jsonl --evidence node.jsonl examples/hd30/profile.json first.mp4 second.mp4
dist/framegate --replay node.jsonl
~~~

Windows 请使用 dist/framegate.exe。出现拒绝项时批次返回 2，检查 JSONL 中每个输入的 findings。证据回放复算原判定，无须媒体。回放成功只代表记录可验证，即使源文件不符合所选规格也可以成功回放。

## MP4 需单独核实

0.5.1 候选提供单独的 MoonBit 容器检查工具。它按输入顺序逐行返回匿名 JSON。全部通过返回 0，存在不符项返回 2，调用错误或测量失败返回 1。仅当容器预检和 FrameGate 分别通过，才算满足这个选定的技术子集。

~~~sh
moon run tools/mp4/cli --target native --release --deny-warn -- first.mp4 second.mp4
~~~

FrameGate 0.4.0 的 profile 不含容器字段。改扩展名无法改变容器，单独查看 FFprobe 的 format_name 也可能将 MOV 与 MP4 归入同一族。独立复核可先运行下列命令查看格式族和主品牌。

~~~sh
ffprobe -v error -show_entries format=format_name:format_tags=major_brand -of json first.mp4
~~~

本地实验进一步要求 .mp4 后缀、MP4 格式族、文件头 ftyp 主品牌与 FFprobe 一致，并把主品牌限定为 isom、iso2 至 iso9、mp41、mp42 或 avc1。这是保守的项目筛选范围，可能排除其他合规 MP4，也无法证明文件整体合法。独立容器核查不包含在 0.4.0 的证据回放内。

请对同一份只读副本执行两步检查，交付前复核文件摘要。两次读取之间更换文件会使结论失效。若 FFprobe 无法确认格式，程序报告 measurement_failed，此时损坏文件和工具故障都可能导致退出码 1。不能把未测出结果的输入算作通过。

## 离线复现 11 个受控案例

在临时副本按[归档说明](../../EVIDENCE.md#exercise-a-new-binary)还原独立 Python 对照程序，准备带 libx264 的 FFmpeg、FFprobe、Node 和当前两个 CLI。以下实验用归档的容器判定和当前两个 CLI 交叉核对。运行 `node scripts/mp4-test.mjs` 可另测新版 MoonBit 容器工具。保持 examples/hd30/ 可写。从项目根目录执行下列命令，参数指向已缓存的 [CC0 画面来源](https://commons.wikimedia.org/wiki/File:Verne-Sch%C3%A4fermeiers_M%C3%BChle.webm)。运行器会按 bench/loops/manifest.json 所列固定 SHA-256 核对来源，不联网取新文件。

~~~sh
python -I -B -X utf8 examples/hd30/public_controls.py c43188451.webm
~~~

脚本只使用原片画面，重新定时、放大、补边、编码。两条音轨控制只用本地数字静音。检查 149、150、1800、1801 帧，25 和 30000/1001 fps，MOV、伪装为 .mp4 的 QuickTime、MKV、静音音轨，以及静音尾部令容器长于画面。先用 FFprobe 核对实解帧数和流属性，再对比实际双端报告及四种回放组合。程序将临时素材和证据保存在脚本同级临时目录，结束时清理。结果中的 cli_pass 只表示未改的 0.4.0 工具通过，with_external_mp4 额外要求独立筛查通过。此运行器检查 0.4.0 的实际覆盖边界。将来若 CLI 新增了容器规则，需核对并更新这一版本化对照。

这些衍生共享一条 CC0 原片，适合验证技术边界，不能证明原片质量、真实业务准确率或投稿成功概率。

## 对照结果

固定的[逐项结果](controls-run.json)可用上述命令复算。两条合格输入是恰好 150 帧和 1800 帧的 30 fps 无音轨 MP4。9 条不满足完整子集的输入中，原有 profile 独自运行放过 3 条，分别为 MOV、改成 .mp4 后缀的 MOV 和 MKV。对照脚本执行额外容器筛查后这 3 条都被拦下。实际画面 149 帧、静音轨延至 6 秒的样例同时报 video.duration 与 audio.forbidden。每个入口各检查 11 条，两份证据各在两个入口回放，共 44 条。
