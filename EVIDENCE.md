# Replaying FrameGate experiments · 验证归档

The product builds without the research tree. The **public archive** is the
[complete v0.5.0 source](https://github.com/MKcorl/framegate/tree/6517a5feee1d19ae74f0c0eced2df6831df0f4b3)
at `6517a5feee1d19ae74f0c0eced2df6831df0f4b3`. Keep this commit when mirroring.
The Git tree ID for [bench](https://github.com/MKcorl/framegate/tree/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench)
is `c88aec3eca44d3ac4a692183666c7cb9b728255d`. The same commit supplies
`scripts/holdout_cli.py`, `scripts/holdout_prepare.py` and
`scripts/holdout_oracle.py`. Together these 149 files preserve the independent
Python, Node and C comparisons, pinned inputs, rejected optimizations, and logs.
The archive also preserves the original product sources and reference profiles.

The [frozen 0.5.1 test protocol](https://github.com/MKcorl/framegate/tree/055219023d41943d99c0d796bb930be1c4bc6d61)
at `055219023d41943d99c0d796bb930be1c4bc6d61` preserves all 22 former Python files.
The restoration script selects 15 independent checks and their helpers from
that commit. It never restores the old package builder or installer.
The [product workflow](.github/workflows/stable_check.yml) builds, tests and
checks packages without these archives or a Python interpreter. The separate
[research workflow](.github/workflows/validation.yml) uses Python to repeat
the pre-migration measurements on a freshly built candidate. This checkout
contains the retrieval instructions so the reference checks remain visible.

## Recalculate existing observations

Use a full Git clone with tags, Python 3.12 and a fresh sibling path. A shallow
clone may need `git fetch origin tag v0.5.0`. The following commands use local
files and do not download footage or perform new timings.

```sh
git worktree add --detach ../framegate-050 6517a5feee1d19ae74f0c0eced2df6831df0f4b3
python -I -B -X utf8 ../framegate-050/bench/loops/verify.py
python -I -B -X utf8 ../framegate-050/bench/motion/verify.py --strict-source
```

The first verifier compares recorded decisions on 29 CC0 originals with an
independent measurement pipeline and browser results. The second verifies
both timing runs, their programs and the retained observations. For the
earlier paired study, use its own [baseline and instructions](https://github.com/MKcorl/framegate/blob/78d58289475cc5a4ae2da446fa4d2cf7419cf7de/bench/paired/REPRODUCE.md).
The strict full-scan comparison uses [5bb68d0](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6).
Historical timing results describe those builds and machines only.

## Exercise a new binary

Use a **disposable, clean** product checkout, the sibling above and Bash
(Git Bash on Windows). Build and test the product archive **before** restoring
the research files. The restore command refuses existing destinations. It
extracts 149 archive files and 15 protocol files from the two pinned objects.
Do not package the temporary combined directory.

```sh
moon run tools/build/cli --target native --release --deny-warn
moon run tools/consume/cli --target native --release --deny-warn -- local
moon build --target js --deny-warn
git worktree add --detach ../framegate-protocol 055219023d41943d99c0d796bb930be1c4bc6d61
bash scripts/restore-validation.sh ../framegate-050 ../framegate-protocol
python -I -B -X utf8 bench/motion/controls.py
```

The last command runs **this checkout's** CLI against controlled short videos.
For the public-recording comparison, install NumPy 2.5.3, FFmpeg and ffprobe,
then run the following with an empty output directory. The first command may
download [29 CC0 originals](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/loops/manifest.json).
Use a verified local cache and omit `--fetch` if available.

```sh
python -I -B -X utf8 bench/loops/prepare.py ../loop-media ../measurements --fetch
python ../framegate-050/scripts/build-native.py
python -I -B -X utf8 scripts/compare-release.py ../framegate-050/dist/framegate dist/framegate ../loop-media > ../pair.json
python -I -B -X utf8 scripts/compare-release.py --verify ../pair.json
```

Three fixed rejection cases test wall time, output identity and peak memory
for a short batch. A is 0.5.0 and B is this checkout. After warm-up each gets
six runs in alternating order. The nearest-rank p95 is the maximum. Windows
reports CLI peak working set. Unix wait4 may also reflect child processes.
Compare within a host. CI matches the two checkout commits and cross-checks
the new binary's digest in the separate field tests. Outside CI a source
archive has no Git identity. Rebuild both tools before running the test.
Offline verification checks the receipt's arithmetic and cannot attest to
the binaries or the machine that ran them. These measurements include decoding and cannot establish
a language speedup. [Research CI](.github/workflows/validation.yml) also runs the
full 29-clip checks, activity and clock challenges, both writers, replay and
the historical comparisons. Check the commit on each run before citing it.

For the historical 29-clip batch, the frozen script prints a fixed
`build_recipe` from 0.5.0. That text applies only to the old baseline.
The candidate is built by `moon run tools/build/cli --target native --release --deny-warn`.
Match the CI `FRAMEGATE_BUILD` digest to the candidate binary in the field
and timing receipts. The archive and its original measurements are unchanged.

## Evidence limits · 证据边界

- 同一算法的[跨语言测量](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/motion/README.md)与[运动规则消融](https://github.com/MKcorl/framegate/blob/6517a5feee1d19ae74f0c0eced2df6831df0f4b3/bench/motion/CONFIRMATION.md)分开。手写优化 C 更快，减少 FFmpeg 重复解码的收益只适用于对应的整批流程。
- 公开实拍、受控衍生样片和工程参照各有适用范围。私人素材和部分旧研究只保留汇总，无法从公开仓库还原原件。技术标签不代表独立真人盲评、客户合同或平台验收。
- 素材许可和归属见各实验清单及[内置样片说明](examples/browser/README.md)。外部工具需自行安装，公开样本与本机素材均不随本次实验归档操作重新发布。
