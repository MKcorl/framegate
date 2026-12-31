# Sundial Bay · 日晷湾

[循环](loop.mp4) · [静止](still.mp4) · [断缝](cut.mp4) · [三文件 SHA-256](SHA256SUMS)

FrameGate 项目原创的三条合成对照片。程序绘制天幕、日轮、山脊、树影与水面倒影。图形、生成代码和这三条视频随 FrameGate 以 [Apache-2.0](../../LICENSE) 许可提供。没有引用外部图像、字体、音乐或影片。FFmpeg 另行安装。它们仅用于示范视觉规则，不计入实拍或人工判断样本。

三片都为 640 × 360、4 秒、30 fps、H.264、8 位 yuv420p、正方形像素、无音轨。首帧解码所得的 YUV 数据相同。共 296,896 字节。打开[离线演示](../../web/README.md)选择相应片段即可体验。

| 片段 | 制作方式 | 预期 CLI 判定 | 峰值 | 次峰 | 首尾差 |
| --- | --- | --- | ---: | ---: | ---: |
| loop.mp4 | 日轮与反光沿周期轨迹回到起点，120 帧中有 119 个不同画面 | 通过 | 8.989% | 8.980% | 0% |
| still.mp4 | 只保留第一帧，解码后 120 帧完全相同 | 拒绝，`frame.motion` | 0% | 0% | 0% |
| cut.mp4 | 从第 84 帧跳回第 24 帧，片尾停在周期另一侧，帧号从 0 开始 | 拒绝，`frame.seam` | 8.989% | 8.980% | 8.529% |

表中数字为 Windows 上正式 0.4.0 原生程序逐帧实测的灰度统计。测试使用[本目录的短片合同](profile.json)，时长区间为 3.999 至 4.001 秒，每片最多 180,000 字节。运动峰值及次峰均须达到 5%，首尾差至多 1.5%。真实浏览器定位 30 个时间点时可能得到不同分数。内容流畅度仍需连播判断。

## 在仓库根验证

需要 Python 3.10+、FFmpeg 与 FFprobe。下列命令读取已提交的文件，校验 SHA-256、码流参数、全部帧和按时间选取的 30 个样本。脚本以整数比较灰度差，独立于 MoonBit。它按恒定帧率推算索引，不能代替真实浏览器解码。

```sh
python -I -B -X utf8 examples/browser/verify.py
```

按[原生 CLI 说明](../../NATIVE.md)准备好可执行文件。在 Windows 将下列路径的程序名换为 `framegate.exe`。

```sh
./dist/framegate --jsonl --strict-decode --scan-motion examples/browser/profile.json examples/browser/loop.mp4 examples/browser/still.mp4 examples/browser/cut.mp4
```

三份 JSONL 依次为通过、拒绝、拒绝。整个批次预期退出 2。使用网页时可按[浏览器测试说明](../../web/README.md)直接打开样片核对判定。

## 从源代码重建

仅需 Python 标准库与带 libx264 的 FFmpeg。目标目录须尚不存在。原始 RGB 帧在内存中生成，静态样片借用实际量化过的参考帧，避免压缩引入逐帧细微漂移。

```sh
python -I -B -X utf8 examples/browser/generate.py dist/sundial-new
python -I -B -X utf8 examples/browser/verify.py dist/sundial-new
```

本次使用 Windows x64、Python 3.12.9 和 FFmpeg 9.0.1-full_build-www.gyan.dev，固定随机种子与编码参数，同机两次构建的三项摘要逐一相同。FFmpeg、libx264 或 CPU 变化可能改变码流。复核原片身份时请将新目录的 `SHA256SUMS` 与本目录的清单逐行比较。
