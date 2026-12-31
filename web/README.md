# 循环视频预检 · Offline loop preview

Open the built `dist/framegate-demo.html` and select **English**. Drop a single local video onto the page or choose **Loop**, **Still** or **Hard cut**. Select **Loop playback** to review the muted original and any thumbnail to return to the measured samples. Reports contain seek targets and measured values, with no local filename or images. Use the CLI for full-stream and delivery checks.

在仓库根目录运行以下命令，使用当前 MoonBit 工具链和 C 编译器。Windows 使用带 SDK 的 x64 MSVC 开发环境。也可用 Python 3.10+ 执行兼容入口 `python scripts/build-browser.py`，两种方式均需编译器。双击生成的 `dist/framegate-demo.html` 即可使用。可以只复制这个文件到另一台电脑。无需本地服务器、网络、Node 或 FFmpeg。

```sh
moon run tools/browser/cli --target native --release --deny-warn
```

首轮验证环境使用 moon 0.1.20261218、moonc v1.0.0-rc3+59b6157b9。换用其他工具链可能改变内联脚本的字节和校验值。托管时原样提供生成的 HTML，避免改写换行、自动压缩源码或插入脚本导致内容安全策略阻止运行。浏览器若拒绝原片连播，采样结果和报告仍可使用。

## 试用

- **内置短片**。点选[日晷湾](../examples/browser/README.md)的三条原创无声 MP4。预期“循环”通过，“静止”因变化不足被拒绝，“断缝”因首尾差过大被拒绝。三段都经过浏览器解码、取样及 MoonBit 判定。短片只演示画面规则，不计入实拍或人工标注。
- **本机视频**。拖入一个文件或点“选择视频”，等待 30 个定位点读取完毕。点选下方三张缩略图，放大查看开头、相对开头变化最大的中间样本和结尾。时间是定位目标，单位为秒。点“灰度”查看用于计算的亮度平面。更换视频会中断未完成的读取。
- **人工复看**。点主图的“静音连播”播放原片，点同一按钮暂停或继续。选择任一缩略图会停止原片播放，回到已测量的画面。播放不会改变报告。浏览器自身的循环延迟也可能造成停顿。
- **临界值**。首次打开时显示程序生成的测试图，以样本编号代替视频时间。点选下方三个数字观察判定变化。相邻案例只改变末帧一个像素的一级灰度。分母为 160 × 90 × 255，接缝上限为 1.5%，包含等号。

| 首尾差总和 | 预期画面判定 |
| ---: | --- |
| 55,079 | 通过 |
| 55,080 | 通过 |
| 55,081 | 未通过 |

构建时以 [SHA256SUMS](../examples/browser/SHA256SUMS) 核实三片原始字节，再嵌入单文件。没有任何样片时仍可构建，页面隐藏短片按钮。缺少部分样片、摘要不符、单片超过 180,000 字节或 HTML 超过 1 MiB 时构建中止。

## 报告与隐私

“复制报告”和“下载 JSON”导出相同的 `framegate.browser-preview.v1` 结构。浏览器拒绝写剪贴板时，页面展开并选中 JSON，供手动复制。

| 字段 | 含义 |
|---|---|
| `source.kind` | `synthetic` 为边界图，`bundled-video` 为内置短片，`local-video` 为本机视频 |
| `sampling.frame_indices` | 三张缩略图在 30 个样本中的序号，从 0 开始 |
| `sampling.seek_targets_seconds` | 视频的 30 个定位目标时间，合成测试图省略该字段 |
| `result` | 原始 MoonBit 输出，包含 `report.passed`、`report.findings`、阈值和统计量 |
| `cli_replay` | 固定为 `false`，不含 CLI 回放所需证据 |

网页不上传文件或保存检查历史。内容安全策略按哈希限制内嵌代码并禁止页面脚本联网。只有主动点页尾的源码链接才会另开 GitHub。取样的临时 Blob URL 在完成、取消或解码失败后释放。当前视频保留在页面会话中，主动连播时创建独立的播放 URL，切回缩略图时释放。点“清空”、更换文件、读取失败或离开页面时，停止播放、释放播放 URL、清除旧文件名、画布和报告。已经复制到系统剪贴板或下载的内容仍由你管理。报告不含本地文件名和图像，但包含时长及画面测量值。

## 哪些结论可以使用

- [MoonBit 入口](../cmd/browser/main.mbt)调用与命令行共享的 [analyze_gray](../temporal.mbt) 和 [audit_motion](../framegate.mbt)。运动峰值与次峰都需达到循环合同规定的 5%。画面规则只使用抽样帧，没有填充虚构的媒体元数据。
- 网页接受带有 ftyp 文件头的 MP4、MOV，以及 WebM 的 EBML 文件头。还需要浏览器支持实际编码。文件最大 100 MiB，已知时长 0.5–60 秒，图像最多 33,554,432 像素。文件头检查不验证容器完整性。
- 从 0 秒至结束前 1 毫秒等距定位 30 次，按浏览器 Canvas 缩放至 160 × 90。灰度近似为 `(54R + 183G + 19B + 128) >> 8`。重复定位可能取到同一帧，抽样可能错过真正的末帧或瞬时闪烁。浏览器色彩转换和定位与 FFmpeg 有差异。
- “画面规则通过”只表示 30 个样本满足以上两条规则。网页不验收编码、分辨率、时长、音轨、解码完整性或主观观感。展开查看的原始 JSON 用于核对计算，不能作为 CLI 回放证据。正式交付请在 [原生 CLI](../NATIVE.md) 运行 `--strict-decode --scan-motion` 并人工复看。

## 复核

构建后，在仓库根目录用 Node 22.3+ 执行第一条。它从实际 HTML 中读取内嵌 MoonBit 代码，检查内容安全策略、非法长度、静止、闪烁，以及三个与无损临界探针相同的灰度字节序列。后者和首屏图案不同，首尾差总和相同。

```sh
node web/check.mjs
```

第二项可选检查需要本机 Edge 或 Chromium，以及至少一个浏览器支持的短视频。内置短片需要 H.264 支持。

```powershell
node web/browser-smoke.mjs "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" "examples/browser/loop.mp4"
```

脚本使用独立的临时配置和本机进程管道直接打开已生成的文件，检查中英文界面、三组临界值、内置短片、取消读取、文件选择、静音播放与暂停、返回采样图、报告字段、帧时间、无效拖放恢复、清空及页面网络请求。四个宽度由桌面浏览器模拟，手机触控、相册选片和移动浏览器解码仍需真机复核。脚本的标准输出包含浏览器版本、网页与成功输入的 SHA-256、文件名及实测结果。公开回执前请确认文件名与摘要可披露。
