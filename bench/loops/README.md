# 完整实拍的首尾与运动对照

这 29 条新增原片共 2,690 帧、29,645,461 字节。按 320×180 逐帧灰度参照，**4 条同时满足运动与首尾差要求**。另外 25 条至少违反一项画面要求。按原有 [field-4x3 合同](../paired/results/profile.json)核对全部交付条件，**合格 0 条**。四条画面正例的时长、帧率等仍有问题。这里无法估计符合整份交付合同的真实视频的误拒率。也没有对无缝观感作人工判定。

[原片与许可来源](manifest.json) · [逐帧记录](results/oracle.json) · [逐条分子与错误码](results/summary.json) · [环境及摘要](results/environment.json)

## 观察结果

[独立参照](results/oracle.json)先固定在 [498ea6b](https://github.com/MKcorl/framegate/commit/498ea6b7be572d5b5197328449dd39ddc7251691)，再测两个入口。Windows 的[原生报告](observed/native.jsonl)与 Node 一致，[回执](observed/receipt.json)包含 87 个逐值核对和四种读写组合各 29 次回放。可以用 `python -I -B -X utf8 bench/loops/verify.py` 离线复算报告与浏览器对照。

[本机 Edge 160 的 30 点抽样](observed/edge.json)与全帧 CLI 在本组均有 5 条通过画面规则。相对 320×180 参照，[浏览器联合误放 1/25、误拒 0/4](observed/edge-comparison.json)。仅看运动，浏览器另有一次误放。编号 c144638471 的首尾差在 Edge 为 1.462%，在 160×90 全帧下为 1.483%，在 320×180 下为 1.576%。应复看原件，不能用首尾阈值保证视觉无缝。构建及运行方式见[浏览器说明](../../web/README.md)。

首尾差取最后一帧与第一帧的全画面平均绝对灰度差。运动量取各帧与第一帧的同类差值。每项都除以 255。表中的正例符合相应条件。以 320×180 为物理参照，按 160×90 重新测量。误放指低分辨率判定合格而参照不合格，误拒反之。

| 画面条件 | 正例 | 负例 | 160×90 误放 / 负例 | 160×90 误拒 / 正例 |
|---|---:|---:|---:|---:|
| 运动峰值 ≥ 5% | 24 | 5 | 0 / 5 | 0 / 24 |
| 峰值、次峰均 ≥ 5% | 24 | 5 | 0 / 5 | 0 / 24 |
| 首尾差 ≤ 1.5% | 4 | 25 | 3 / 25 | 0 / 4 |
| 运动峰值及首尾均合格 | 4 | 25 | 1 / 25 | 0 / 4 |
| 再要求次峰达标 | 4 | 25 | 1 / 25 | 0 / 4 |

这些是两种空间分辨率间的差异。确定的四个联合正例及一个影响联合判定的分歧如下。链接指向各原片的文件页。百分数显示到小数点后四位，判断用未舍入的整数。

| 原片页号 | 320 峰值 | 320 次峰 | 320 首尾 | 160 首尾 | 联合画面 |
|---|---:|---:|---:|---:|---|
| [132901915](https://commons.wikimedia.org/wiki/File:LL-Q33302_%28fsl%29-Taliba31-achat.webm) | 6.1399% | 6.1086% | 1.1973% | 0.9718% | 两尺度均合格 |
| [132901916](https://commons.wikimedia.org/wiki/File:LL-Q33302_%28fsl%29-Taliba31-accueillir.webm) | 8.1890% | 8.1709% | 1.0378% | 0.8234% | 两尺度均合格 |
| [132901918](https://commons.wikimedia.org/wiki/File:LL-Q33302_%28fsl%29-Taliba31-acheter.webm) | 5.8372% | 5.8318% | 0.9879% | 0.7718% | 两尺度均合格 |
| [144646776](https://commons.wikimedia.org/wiki/File:LL-Q33302_%28fsl%29-Yug-MRV,_R137-cam_720px-light_2x_spots_%2B_sunny.webm) | 5.9815% | 5.9263% | 1.1707% | 1.1138% | 两尺度均合格 |
| [144638471](https://commons.wikimedia.org/wiki/File:LL-Q33302_%28fsl%29-Yug-MRV,_AR033-cam_720px-light_2x_spots_%2B_no_sun.webm) | 6.9737% | 6.9688% | 1.5762% | 1.4826% | 仅 160 合格 |

另两条仅首尾判定不同的原片为 `c142119384.webm` 和 `c142119385.webm`。两者在两个尺度均未达到运动要求。上述三个尺度分歧均可由独立量测观察到。纠正精确等于 1.5% 的浮点误拒不会消除缩放带来的差异。创作者应复看接近阈值的素材。

## 原片来源与筛选

只取 Wikimedia Commons 上的完整原件，按 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 公开。逐项核对 Commons 返回的文件大小、SHA-1、文件页许可模板、作者及发布来源，另计算 SHA-256。[清单](manifest.json)记录文件页、固定修订版本、原始文件地址、上传日期与校验值。若文件被替换，复跑应中止。数字文件名是 Commons 页号，已与前两批 4 条和 17 条原片的 SHA-256 去重。

采样有明确的目的偏差。优先寻找固定机位动作、短暂事件和可能回到初始位置的周期运动。设定 48 MiB 原件预算，按描述和大小分批选择，包含每次取回的完整原片，未剪裁、反放、重新编码或补帧。保留未通过的原片，无取回后剔除。检索阶段跳过了动画、模拟、许可不清、重版、体积过大或不适合本测量方式的候选。

1. 先取得两条列车原片。随后加入旋转灯与风筝各一条，以及文件名含 light 的六条 Lingua Libre 机位与灯光记录。
2. 看到首批机位测试有画面正例后，扩充同类短视频。取检索结果中 Yug、Taliba31 各自按 Commons 页号升序排列的前八个非机位测试的 640×480 法国手语记录。另加入同作者 Ath 的三条未使用磨坊实拍。
3. 共八个公开署名。22 条 Lingua Libre 原片来自三位发布者。逐条检查对应修订中的讲者与录制者署名相同，文件页含 CC0 许可。个别文件名未随页面更新，作者取固定修订的署名。四条画面正例中三条来自 Taliba31 的同一批录制，另一条来自 Yug。不能把这些样本当作 29 个独立场景，也不能据此推断商单合格率。录像仅用于测量画面，不识别人脸或评价手语内容。

## 独立测量

合同使用 640×480、VP8、30 fps、6 至 8 秒、最多 2,000,000 字节、yuv420p、需音轨、运动 5%、首尾 1.5%。[早期配置](../../examples/field-batch.json)中的 3% 运动阈值及关闭首尾检查的设置只用于识别早期数据。后续也没有按单片重设合同。

[测量程序](../../scripts/holdout_oracle.py)通过 FFprobe 读取轨道、包时间戳和包持续时间。使用 FFmpeg 在两个尺寸分别按 area 缩放并解码全部灰度帧。NumPy 用 16 位有符号差值及 64 位累加独立计算，测量阶段不读取产品输出。解码器与产品同源，共同偏差仍可能存在。

[复算程序](review.py)按每帧记录还原灰度差整数和并检查浮点往返。令分母为像素数乘以 255，运动比较采用分子乘 20 大于等于分母，首尾比较采用分子乘 200 小于等于分母乘 3。次峰要求用于至少四帧的完整扫描。元数据规则由[独立合同对照](../../scripts/holdout_cli.py)复算。

## 复跑

在仓库根目录运行。离线复算与七项自检只需 Python 3.12 标准库，无需视频、网络或已编译的 FrameGate。

```sh
python -I -B -X utf8 bench/loops/review.py
python -I -B -X utf8 bench/loops/test_review.py
```

重新测量需 NumPy、FFmpeg、FFprobe。已有清单对应原件时去掉 `--fetch`。下载使用专用目录，观测与 CLI 输出使用新目录。使用自己的系统生成新观测后，与同机 CLI 按文件比较。要执行双入口对照，先安装 Node、按[原生构建说明](../../NATIVE.md)构建 Native CLI 并执行 `moon build --target js`。

```sh
python -I -B -X utf8 bench/loops/prepare.py loop-media loop-local --fetch
python -I -B -X utf8 bench/loops/cli.py loop-media loop-local loop-cli
python -I -B -X utf8 bench/loops/review.py loop-local --results loop-cli/results.jsonl
python -I -B -X utf8 bench/loops/review.py loop-local --compare-to bench/loops/results
```

上面第二条命令执行严格解码与全帧扫描，并检查原生与 Node 两种写入器和两种读取器之间的四组证据回放。批次存在拒绝是预期行为。通用合同对照使用 1e-12 作为分数比较容差，双入口脚本另要求三个 v2 画面分数与同机 160×90 计算完全一致。错误码和通过判定也要完全一致。

最后一条同时复核两份观测，显示 FFprobe 字段的前后值、数值曲线、标签和合同错误码变化。标签或错误码变化退出 2，应独立报告。仅版本、元数据或曲线变化仍会列出，不能用旧运行结果替代当前机器的实际解码。离线检查不能证明素材天然适合无缝播放。
