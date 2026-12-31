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

需要 Node.js 22、FFmpeg 与 FFprobe。[独立校验脚本](verify.mjs)比对三条原片的固定 SHA-256 和本地清单，检查单视频轨、编码参数与解码后的每一帧。脚本以整数比较灰度差，分别检查全部 120 帧和按恒定帧率推算的 30 个样本。它不调用 FrameGate 规则引擎，也不能代替真实浏览器解码。

```sh
node examples/browser/verify.mjs
```

按[原生 CLI 说明](../../NATIVE.md)准备好可执行文件。在 Windows 将下列路径的程序名换为 `framegate.exe`。

```sh
./dist/framegate --jsonl --strict-decode --scan-motion examples/browser/profile.json examples/browser/loop.mp4 examples/browser/still.mp4 examples/browser/cut.mp4
```

三份 JSONL 依次为通过、拒绝、拒绝。整个批次预期退出 2。使用网页时可按[浏览器测试说明](../../web/README.md)直接打开样片核对判定。

## 从源代码重建

重建还需要 MoonBit 原生工具链和带 libx264、fillborders 的 FFmpeg。目标目录须尚不存在。[MoonBit 绘制程序](../../tools/samples/scene.mbt)使用固定种子生成 120 帧 RGB24 画面。[编码脚本](generate.mjs)先核对整条帧流的 SHA-256，再用 FFmpeg 编码。静态样片保留 H.264 首帧的全部 368 行作为预测参考，只显示前 360 行。先裁切再填充可能改变最后一行的像素，导致静帧出现细微漂移。

```sh
node examples/browser/generate.mjs dist/rebuilt
node examples/browser/verify.mjs dist/rebuilt
```

Windows x64、MoonBit 1.0.0-rc3、Node.js 26.8.1 与 FFmpeg 9.0.1-full_build-www.gyan.dev 下重建的静态样片比内置原件多 2 字节，解码后仍为 120 帧完全一致的同一画面。FFmpeg、libx264 或 CPU 变化可能改变码流。验证新目录时，文件必须匹配新目录的 `SHA256SUMS`，且解码后的各项检查必须通过。脚本会另行报告编码字节是否与发布文件一致。内置原件继续按发布摘要逐一核对。

运行 `moon test tools/samples --target native --release` 可单独复核生成器。将目标改为 `js`、`wasm` 或 `wasm-gc` 可验证同一组断言。整条 RGB24 帧流共 82,944,000 字节，SHA-256 为 `963b434153aae54f6281a4b07b59bc5698c53f1834a4d17ec3f2b7401dea320b`，与迁移前 `0552190` 的帧流一致。
