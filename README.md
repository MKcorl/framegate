# FrameGate online preview

[打开演示 · Try the demo](https://mkcorl.github.io/framegate/) · [Source and build instructions](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6) · [Stable release](https://github.com/MKcorl/framegate/tree/v0.4.0)

This static build checks sampled motion and seam only. Local video stays in the browser. The three original silent clips are part of the [sample set](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6/examples/browser). See [Apache-2.0](LICENSE.txt) for the source and sample license.

Source commit 5bb68d0c72c39c2ddc86f497a3f2344765175ed6

HTML SHA-256 ead04a84bff6205507a734abe7e026b05dca8c0d0dcb84e64899dd9bdcd9e1b5

## Rebuild and verify · 复现与核对

The hosted file was reproduced from the [tested source tree](https://github.com/MKcorl/framegate/tree/5bb68d0c72c39c2ddc86f497a3f2344765175ed6/web). The [CI run](https://github.com/MKcorl/framegate/actions/runs/52896724059) checks the branch on Windows, macOS and Linux. The browser preview is a separate experiment. Install [0.4.0](https://mooncakes.io/docs/MKcorl/framegate) for the released MoonBit library.

在检出的源码目录执行以下命令。需要 Python 3.12、MoonBit 和 Node。此构建使用 moonc v1.0.0-rc3+59b6157b9。其他版本可能生成不同字节。

~~~sh
python -I -B -X utf8 scripts/build-browser.py
node web/check.mjs
python -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('dist/framegate-demo.html').read_bytes()).hexdigest())"
~~~

网页使用浏览器解码的 30 个采样点。完整解码、格式、音轨、时长及可回放证据请使用 [CLI](https://github.com/MKcorl/framegate/blob/5bb68d0c72c39c2ddc86f497a3f2344765175ed6/NATIVE.md)。
