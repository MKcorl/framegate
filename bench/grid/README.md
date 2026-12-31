# Delivery-grid experiment on FrameGate 0.4.0

**Keep the original implementation.** Specializing the common 160×90
grayscale input did not meet the [decision rule](PROTOCOL.md). The same
MoonBit source reproduced the full witness and temporal statistics on four
backends. The handwritten references were faster on this Windows host.

| MoonBit backend | Change in median paired time | Clips faster out of 17 |
|---|---:|---:|
| Native | +1.50% | 8 |
| JS | −0.91% | 17 |
| Wasm | +6.27% | 0 |
| Wasm GC | −5.74% | 17 |

The [full report](full01/FINDINGS.md) gives p50 and p95 latency, throughput,
startup, peak working set, artifact sizes and order effects. A is the original.
B specializes the tile dimensions using [a private trait](specialize.mbt.in)
and retains the same pixel loop. The time changes above use 100 × (1 / r − 1)
where r is the median paired A/B ratio. The native interval spans 1. Neither
primary backend reached the required 1.05 ratio. During the original run,
the JS emitter and the [generated C](full01-mechanism.json) both exposed
constant dimensions for B.

The original native kernel took about 6.59 times the C duration. MoonBit JS
took about 3.59 times the handwritten Node duration. The comparisons include
different allocation and runtime choices. This study covers already decoded
frames and one machine. It cannot establish FFmpeg, browser or end-to-end
delivery speed. The Wasm measurements use moonrun.

## Verify existing results

From the repository root with Python 3.12, run

```sh
python -I -B -X utf8 bench/grid/verify.py
```

This offline check uses the standard library and works with a shallow checkout.
It verifies [SHA256SUMS](SHA256SUMS) and the recorded protocol and driver
hashes, regenerates the exact schedule, checks every process and rebuilds the
[summary](full01/summary.json) and report. [A second calculation](crosscheck.py)
independently reconstructs paired medians and compares each recorded result
with the digest-pinned [historical oracle](../paired/results/kernel.jsonl).
Both studies used the same NumPy oracle implementation. Replaying stored
records needs no video, compiler or NumPy. It cannot repeat the original
pixel-by-pixel comparison without the source frames.

[Raw rows](full01/timing.jsonl) include every microsecond observation, worker
milliseconds, OS high-water bytes and digest-backed results. Each warm worker
contributes six warm-ups and twelve retained calls. See [inputs](full01/inputs.json)
for the gray-plane hashes of 17 public CC0 clips and [checks](full01/checks.json) for the
build environment, binary hashes and synthetic preflight. Keep these files in
UTF-8 with LF endings. SHA-256 detects accidental changes. The protocol was
frozen locally before timing and archived with the results.

## Optional new measurements

Use a separate copy of this directory outside the workspace. The trial
driver creates temporary builds and a fresh output subdirectory next to
itself. Supply an unpacked source archive of commit
`2d3c4f3200f1cb77e1e2b222cd3269e4bfaea702` or a local clone containing that
object. The driver disables lazy fetching. A shallow clone of a later
revision usually lacks the object. Use the recorded Windows x64 toolchain,
including MSVC, MoonBit and moonrun, Node, Python and NumPy. Other compiler
plans are unverified. The original experiment used the 17 cached originals
from [the source manifest](../../examples/holdout.json), prepared with
[holdout_prepare.py](../../scripts/holdout_prepare.py). The exact inputs.json
and raw/v01.gray through raw/v17.gray hashes must match.

```sh
python -I -B -X utf8 trial.py check SOURCE preflight --wasm
python -I -B -X utf8 trial.py timed SOURCE repeat --prepared PREPARED --wasm
python -I -B -X utf8 analysis.py repeat
```

Only the second command starts a new measurement. Both reference copies
use the one-division CurrentV2 denominator required by 0.4.0. The historical
reference files remain untouched. The timed run uses all ten builds in six
serial blocks. Do not pool measurements across hosts or different schedules.
