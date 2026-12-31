# 严格全帧扫描和双尺度接缝复核 · Strict decoding study

本实验从 [5bb68d0](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6) 分出，沿用其标量 MoonBit 内核和包依赖。复核逻辑、探针及逐像素回归来自[向量实验 1d32c7a](https://github.com/MKcorl/framegate/tree/1d32c7a372435aa2b31d5d6b12ba7e961b5244a9/bench/guard)。原实验中的 SIMD 仍有兼容性和端到端性能问题，未引入此分支。这里记录[最初研究分支](https://github.com/MKcorl/framegate/tree/a5213cd4222f265c46d5ad8a456d2ffc631ed4c9)及其[三平台实测](https://github.com/MKcorl/framegate/actions/runs/52915802570)。0.5.0 沿用普通严格扫描改动，另加[运动复核](../motion/CONFIRMATION.md)。网页仍使用抽样。

## 本地复现

使用 MoonBit、C 工具链、Python 3.12、FFmpeg 和 ffprobe。Windows 使用 MSVC x64 环境。以下从仓库根目录运行，Windows 可将程序名换为 `.\dist\framegate.exe`。

```sh
python scripts/build-native.py
dist/framegate --demo
dist/framegate --jsonl --strict-decode --scan-motion examples/browser/profile.json examples/browser
dist/framegate --guard-seam examples/browser/profile.json examples/browser
python -I -B -X utf8 bench/guard/controls.py
```

两次批处理预期均按文件名返回 cut 拒绝、loop 通过、still 拒绝，退出 2。只处理可信、读取期间不变的本地文件，保留每行结果并检查文件顺序和总数。没有文件锁，同名文件应分开处理。全部通过返回 0，至少一项未自动通过返回 2，启动或参数错误返回 1。

`--guard-seam` 要求正的接缝上限并强制严格全帧扫描。原报告保存在 `audit`。顶层 `allow` 要求原报告通过且 160×90 与 320×180 都未超限。原通过但第二档超限时 `review`，应连播复看。原拒绝保留 `reject`。无法可靠测量时可能没有完整报告，`unassessed` 不放行。新输出不支持 `--replay`，原有证据模式仍按 v1/v2 处理。32 MiB 管道最多容纳 2330 张 160×90 灰度帧。亮度差不能代替人眼判断颜色或运动。

## 测前方案

原生 CLI 的严格解码和全帧采样会重复读取同一视频。对具有唯一可验证视频轨、启用画面规则的普通严格全帧任务，尝试将两种输出交给一个 FFmpeg 进程。保留全部音视频轨的 null 输出与独立灰度输出，等待进程退出。单个进程的 180 秒上限不变，慢片可能更早超时。采样模式、无画面规则、多视频轨、仅元数据与复核模式仍走各自原路径。复核需要先确定实际帧数，再读取首尾像素。

1. 主要比较 A 与 B 的整批墙钟用时。A 为 5bb68d0，B 为本分支普通严格全帧扫描。G 为本分支可选复核，单列成本。三个入口都使用相同标量算法与合同。标准为三台 CI 主机各自 B 的 p50、p95 都低于 A，六个配对中至少五个更快，所有原报告逐字段一致。保留不满足的结果。只有六次重复，p95 等于最大值。
2. D29 使用[同一组 29 个 CC0 原件](../loops/manifest.json)。一次预热后交错执行 ABG 所有排列，含启动、FFprobe、FFmpeg 与输出。任一传入文件或二进制改变均停止。只在同一台主机同一轮内比较。归因仅为原生采集流程调度，不作为 MoonBit 跨语言优势。CLI 工作集峰值与 POSIX wait4 可能包含的后代峰值不可横向比较。
3. 先按 [D29 来源说明](../loops/README.md) 准备媒体目录。基线从精确提交单独检出，在其目录执行同一构建脚本。下例将基线放在相邻的 baseline 目录，实拍放在 media 目录，保持输出路径为空。CI 在各自新检出中构建，保留二进制哈希、FFmpeg 版本和原始记录。

```sh
python -I -B -X utf8 bench/guard/onepass.py ../baseline/dist/framegate dist/framegate
python -I -B -X utf8 bench/guard/batch.py ../baseline ../media batch.json
```

检查无声短片、双视频轨、音频在前的合法多轨、最后视频帧之后才损坏的第二音轨及临界接缝。对照旧版和候选的完整 JSONL 与退出码。补充原先的跨后端、证据回放与损坏输入测试。

4. [H10](holdout/PROTOCOL.md) 是前次研究按题材选择的 10 件外部 CC0 动图。这里只做固定回归，无新盲标。旧探针对照 640 档时，4 个负例中有 1 个原本漏报，第二档提示复核。6 个技术正例未受损。这是单个接缝组件结果。D29 的原 6–8 秒整份合同下均已经拒绝。详细口径及重建步骤见[原研究](https://github.com/MKcorl/framegate/tree/1d32c7a372435aa2b31d5d6b12ba7e961b5244a9/bench/guard)。

The scalar rule engine is identical to the baseline. The primary endpoint is wall time for a fully decoded 29-file batch with exact report parity. The optional guard still uses a second pass after establishing the frame count. The two checks cover engineering agreement only. Neither a human rating nor a customer acceptance is inferred.
