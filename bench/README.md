# scan_gray across MoonBit backends

**Version guide.** The full table below describes the original scanner at commit `48d3b60`. The current source uses cached pixels and a branch-free distance calculation. Read the [paired implementation comparison](comparison.md), [current raw observations](optimized.json) and [decoded video A/B](real.md). Run `python -B bench/verify.py bench/optimized.json --sources` on commit `1d0f9b1` for byte-exact matching. After the 0.3.0 manifest bump and capacity increase to 32 MiB, omit `--sources` to check the historical results. To check the original source hashes, extract commit `48d3b60` separately and use its copy of the verifier and windows-x64.json.

In the second run the current native scanner took 3.793, 3.646 and 2.785 ms median on still, local and noise, respectively. The corresponding Node reference took 4.358, 4.248 and 3.559 ms. This is 13.0%, 14.2% and 21.7% less time. The JS target is slower than handwritten JS in every synthetic case. The change improves the JS noise case and the three measured video inputs, at a small cost on still, local and native workloads. Keep both runs to show that cost.

## Original scanner

On this Windows laptop, **the synchronous native build took 14–24% less median scan time than the handwritten Node reference**. It won all 20 paired blocks on each workload. The JS backend used by the current CLI was slower in every case. On noise, MoonBit JS took 5.84× the Node time, and Wasm-GC took 4.62×. The linear Wasm build also lost on all three inputs. Wasm-GC won 19 of 20 blocks on still and local motion.

This comparison isolates concrete compiler, runtime and implementation choices for one algorithm. It cannot attribute the differences to language semantics alone, establish an advantage over C or Rust, or predict a batch speedup with video decoding. The demonstrated portability result is that **the same production scanner** yielded identical witnesses on all four backends with no per-backend algorithm code. Native required a toolchain workaround detailed below. Only this Windows machine was measured.

## Results

[Raw observations, build status, hashes and environment](windows-x64.json) · [Runner](run.py) · [Audit](verify.py)

Windows 11 x64, Intel Core Ultra X7 358H, 16 logical CPUs, Python 3.12.9, MoonBit CLI 0.1.20261218, moonc v1.0.0-rc3+59b6157b9, Node 26.8.1. JS runs in Node, both Wasm targets in moonrun 0.1.20261218, and native as a standalone executable. No manually set JIT flags. All MoonBit targets use `--release`.

| Implementation | Input | Scan p50 / p95 (ms) | Throughput p50 / p95 (MiB/s) | Peak (MiB) |
| --- | --- | ---: | ---: | ---: |
| Node reference | still | 4.298 / 4.900 | 958.1 / 1013.7 | 51.38 |
| Node reference | local | 4.202 / 4.780 | 980.0 / 1040.7 | 51.76 |
| Node reference | noise | 3.508 / 3.938 | 1173.3 / 1227.0 | 51.26 |
| MoonBit JS | still | 5.765 / 6.124 | 714.6 / 769.8 | 62.65 |
| MoonBit JS | local | 5.594 / 6.225 | 736.5 / 789.3 | 62.29 |
| MoonBit JS | noise | 20.480 / 21.560 | 201.0 / 206.0 | 62.57 |
| MoonBit Wasm | still | 7.233 / 7.638 | 569.5 / 600.9 | 25.84 |
| MoonBit Wasm | local | 6.928 / 7.531 | 594.6 / 625.3 | 25.86 |
| MoonBit Wasm | noise | 5.691 / 6.071 | 723.9 / 784.5 | 25.77 |
| MoonBit Wasm-GC | still | 3.886 / 4.561 | 1060.0 / 1090.5 | 36.13 |
| MoonBit Wasm-GC | local | 3.714 / 4.279 | 1109.2 / 1139.8 | 35.68 |
| MoonBit Wasm-GC | noise | 16.196 / 17.518 | 254.3 / 261.3 | 35.45 |
| MoonBit native¹ | still | 3.707 / 3.882 | 1111.0 / 1148.1 | 8.68 |
| MoonBit native¹ | local | 3.497 / 3.746 | 1177.7 / 1263.2 | 8.68 |
| MoonBit native¹ | noise | 2.658 / 2.937 | 1550.2 / 1608.1 | 8.68 |

| Implementation | Fresh process p50 / p95 (ms) | Runner bytes |
| --- | ---: | ---: |
| Node reference | 45.88 / 49.89 | 2915 |
| MoonBit JS | 49.97 / 62.69 | 58761 |
| MoonBit Wasm | 22.63 / 25.12 | 31764 |
| MoonBit Wasm-GC | 22.89 / 28.95 | 22387 |
| MoonBit native¹ | 6.35 / 8.02 | 668315 |

¹ Native uses the explicitly linked synchronous runtime described below. Memory and cold startup include the host. File sizes exclude the Node or moonrun host where applicable.

## Reproduce from the repository root

Use Python 3.10+ (standard library only), Node, the MoonBit CLI and moonrun on PATH, and a C compiler that supports the installed MoonBit native toolchain. No FFmpeg, media downloads, Python packages or network services are used.

```sh
python bench/run.py my-run.json
python bench/verify.py my-run.json --sources
python bench/verify.py bench/windows-x64.json
```

The output path must be new. The runner copies the four library and manifest files to an isolated temporary module, installs the benchmark entry point there, then builds all targets in release mode. The production JS CLI and its FFI are excluded. A smoke run can use `--blocks 1`. The recorded run used the default of 20. Verification regenerates the expected witnesses and their digests, rechecks the run order and coverage, and recomputes the summaries. Pass `--sources` to compare source SHA-256 values exactly, including line endings. A report is evidence of a run, not a signed attestation. Rerun to check actual equivalence.

### Windows native build caveat

The recorded invocation was `python -I -B -X utf8 bench/run.py windows-x64.json --mingw-sync` with TDM-GCC 9.2.0 on Windows x64. The stock release build failed. Old MinGW headers lacked some declarations and MoonBit's asynchronous event bus requires MSVC on Windows. The **explicit opt-in** fallback links the release object generated by MoonBit with only the four already compiled synchronous runtime objects (runtime, env, backtrace and utf), using GCC `-O2`. No changes were made to the scanner or runtime sources. The standard nonzero exit status and the exact second link command are recorded under `build.native`.

This option applies only when the specific MSVC error appears on Windows and all required release objects already exist. It depends on this toolchain's build layout. Prefer a supported native toolchain for ordinary use. These results do not establish a standard Windows native installation or a native build of the end-user CLI.

## What was compared

- One unmodified [scan_gray](../scan.mbt) function compiled to four targets, versus [handwritten Node JS](reference.mjs). Both versions sum the absolute difference from frame zero, choose the earliest maximal interior frame, track the longest identical consecutive run, and copy the three selected frames as integer arrays (MoonBit Array[Int32] and JS Int32Array). The JS reference uses Uint8Array, Math.abs and bulk Int32Array copies. Each sum is at most 3,672,000. Both integer and JS Number operations are exact over this range.
- Each input is 300 grayscale frames of 160 × 90 pixels, or 4,320,000 bytes. The still pattern repeats. The local case toggles an 8 × 8 patch every four frames. Noise uses the high byte of a deterministic 16-bit linear congruential sequence seeded at 20261. Its sequence repeats after 65,536 values. These synthetic workloads probe different branch behavior. They cannot establish error rates on real media.
- Before timing, a separate execution of every target exports all input bytes for a direct comparison with Python. Python independently groups equal frames and searches all interior frames for the maximum distance. Each measurement process checks its input signature and returns all three selected frames plus indices and run counts for exact Python comparison. Each call's entire result is checked against that process's first scan, outside its timed region. Any discrepancy aborts the benchmark.
- Each of 20 blocks shuffles all five implementations and all four modes with a fixed RNG seed. Processes run one at a time. The algorithm is single-threaded, with ordinary JIT and GC settings. CPU affinity, thermal state, background system activity and disk caches were uncontrolled. Each non-cold process does a reference scan, six warmups, then 12 timed calls. The JSON preserves all 18 timings in microseconds, including warmups. The 240 measured calls per cell are clustered within 20 processes, not independent trials.
- Timings cover only scan and witness allocation using monotonic clocks. Input synthesis, comparison, serialization, startup, FFmpeg and filesystem work are excluded. `MiB/s` uses total input size divided by each measured duration. Percentiles are nearest rank and computed separately, so p95 throughput describes fast runs. Use p95 **time** for the slow tail. A block win compares the two within-process medians.
- Cold time measures a fresh process through exit, including host startup, a three-byte scan and JSON output. OS caches can be warm. Peak memory is the process high-water mark, including runtime, input creation, validation and output, measured via GetProcessMemoryInfo on Windows or wait4 on Linux/macOS. The largest peak across runs is shown. File sizes include the verification harness. The JS and Wasm sizes exclude their required hosts. The Node reference size is its source. Native includes linked runtime code. These sizes are not total installation footprints.
