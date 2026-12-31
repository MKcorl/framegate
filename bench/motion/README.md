# 320×180 运动复核基准

[实验结论与限制](FINDINGS.md) · [计时前固定的协议](PROTOCOL.md) · [原片清单](../loops/manifest.json) · [历史逐帧参照](../loops/results/oracle.json)

测试对象为 [review.motion320](../../review/motion.mbt)，在已解码的 320×180 灰度帧上运行。首帧编号为 0。每个后续帧与第 0 帧比较，取 57,600 个像素的绝对差之和。输出按顺序为峰值、允许并列的次峰、末帧差值、连续达到 2.5% 的最长帧数，以及第一次达到此长度的起始帧号。首次可达标的帧是 1，未达标时后两项均为 0。

四个 MoonBit 后端直接导入同一个库函数。手写 C、显式 SSE2 C、手写 Node 各有两种实现。主对照 `trace` 和 MoonBit 一样先存每帧的 Int32 差值，再按 Double 逐帧比较。补充对照 `online` 单遍归约并使用等价的整数阈值。记录 C 编译器自动向量化，不人为限制优化。每个热进程先独立执行一次，再记录 6 次热身和 12 次正式调用。每次返回后均核对全部字段。

## 离线复算

从仓库根目录执行。首个命令只需 Python 3.12 标准库。它按 [SHA256SUMS](SHA256SUMS) 检查文件，重新生成每轮 700 个进程的启动次序，核对原片和历史标签、进程输出、单位及采样范围，并对两轮各 45 组配对重新统计。后两个命令展示完整摘要。

```sh
python -I -B -X utf8 bench/motion/verify.py
python -I -B -X utf8 bench/motion/report.py bench/motion/result01
python -I -B -X utf8 bench/motion/report.py bench/motion/result02
```

默认允许库在记录后演进，会列出发生变化的库文件。验证构建时源码可加 `--strict-source`。脚本、模板、历史标签和原始记录哈希均须匹配。仓库采用 UTF-8 和 LF 换行。摘要能验证归档记录内部一致，重新验证像素与可执行文件需要原片和工具链。

## 用原片重跑

使用 Windows x64、MSVC x64 开发环境、Python 3.12、NumPy、FFmpeg、MoonBit、moonrun 和 Node。实际版本及构建参数见 [checks.json](result02/checks.json)。仅此 Windows 构建方案经过实测，Wasm 的文件读取依赖记录版本 moonrun 的内部接口。原片按 [D29 说明](../loops/README.md) 存放为 `loop-media/*.webm`。以下命令不下载文件，所有输出目录应事先不存在。先确保项目父目录可写。

```sh
python -I -B -X utf8 bench/motion/prepare.py loop-media ../motion-gray
python -I -B -X utf8 bench/motion/build.py . ../motion-build
python -I -B -X utf8 bench/motion/check.py . ../motion-build ../motion-gray
python -I -B -X utf8 bench/motion/planes.py . ../motion-gray bench/motion/result02
```

前三步检查原件、单独解码、在独立目录构建后测试五字段结果。第四步只用于复核原实验的解码器与 NumPy 版本、原始灰度哈希和逐帧 SAD。换解码器后应保留新实验自己的输入记录。原 MSVC 版本还可执行 `python -I -B -X utf8 bench/motion/assembly.py ../motion-build` 对照[记录的代码生成情况](assembly.json)。准备完成后，逐轮运行下列命令。为了独立复跑第二轮，把两处 `../motion-trial` 都替换为新的目录。

```sh
python -I -B -X utf8 bench/motion/time_motion.py . ../motion-build ../motion-gray ../motion-trial --time
python -I -B -X utf8 bench/motion/report.py ../motion-trial --write --strict-source
```

只有 `--time` 启动正式性能采集。计时程序复用 [进程测量](../run.py) 与 [环境记录](../grid/trial.py)。每完成一组 10 个进程，标准输出打印 UTC 时间、累计进程数与片号。原实验的两份 progress.txt 保存了这些行。脚本不会覆盖已有记录。每轮独立分析，两个重复实验使用相同素材和随机种子。

## 结果字段

- `timing.jsonl` 每行对应一个进程。`wall_ms` 包括启动、加载和全部调用，`peak_bytes` 为 OS 进程工作集峰值，`us` 是所有调用的核内计时数组。冷启动的 `us` 为空，仅运行三帧零输入。
- `summary.json` 的 `arms` 为各目标的入口产物字节数、冷启动、热进程墙钟、内存和按片的耗时与吞吐。每片的描述统计合并两个进程的 24 个正式调用，再取各片分位值的中位数。MiB/s 使用整段输入的字节数，表示应用处理率。
- `pairs` 的 A/B 是 A 耗时除以 B 耗时，大于 1 表示 A 较慢。按片和块先计算 12 次正式调用的中位数或 p95，再取配对比值。每片取两块之比值的中位数，随后在 29 条上取中位数。p95 在每块取最大值，易受调度影响。`interval` 是按片重采样 10,000 次的 95% 百分位区间。`AB` 和 `BA` 按进程先后分层，`slower` 完整列出 A 较慢的片号。
- `complete.json` 给出计时结束时间和原始文件校验值。归档无媒体、可执行文件、私有绝对路径。重复构建的二进制可能受构建路径和时间戳影响。
