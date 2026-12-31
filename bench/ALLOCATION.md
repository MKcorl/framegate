# What accounts for the timing gap?

When the C runner allocated and freed a fresh 172,848-byte result inside each measurement, its time relative to a reused result was 0.99749. The [predeclared comparison](paired-alloc/PROTOCOL.md) treated less than 2% as practically small. The observed median change was −0.25%, with a descriptive 95% resampling interval for the ratio of 0.99183 to 1.00544. Allocating a C result per call did little to explain the original gap on this system.

## Same workload, different implementations

In this [follow-up](paired-alloc/first/FINDINGS.md), the original MoonBit native analysis took 6.778 times the fresh-allocation C time. MoonBit JS took 3.541 times the handwritten Node time. All 17 sources favored the two handwritten programs. Each source had six blocks. The native and two C launches cover all six orders once per source. Restricting native versus heap C to adjacent launches gives 6.673. All JS and Node comparisons were adjacent and balanced for order.

The standard library [cross-check](verify_grid_pair.py) compares every saved witness field, the three plane digests and all parsed statistics without rounding or a tolerance. All 1,530 warm processes across the two experiments agreed per source. The 240 cold jobs in the first experiment have no warm calls. CI also replays both full analyses from their archived rows.

### Timing drift

The table shows milliseconds per scan. Each cell is the median of the 17 worker medians for that block. Each worker retained 12 observations after six warm-ups. The early blocks were slower. Take the absolute latency and tail values as observations of this run. Machine state and related clips limit inference. We did not measure temperatures or clocks or discard early blocks.

| Implementation | 0 | 1 | 2 | 3 | 4 | 5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MoonBit native A | 15.117 | 14.470 | 14.045 | 14.028 | 13.685 | 13.536 |
| C fresh result | 2.515 | 2.578 | 2.324 | 2.271 | 2.192 | 2.225 |
| C reused result | 2.498 | 2.598 | 2.336 | 2.271 | 2.231 | 2.213 |
| MoonBit JS A | 17.741 | 18.784 | 17.937 | 15.659 | 15.560 | 15.596 |
| Node handwritten | 5.478 | 5.473 | 5.053 | 4.909 | 4.908 | 4.872 |

### Reproduction

Run from the repository root with Python 3.12. These commands inspect saved evidence without media or a compiler.

```sh
python -I -B -X utf8 bench/grid/verify.py
python -I -B -X utf8 bench/paired-alloc/verify.py
python -I -B -X utf8 bench/verify_grid_pair.py
```

For a new measurement, follow the [grid](grid/README.md) and [allocation](paired-alloc/README.md) instructions. The analysis uses the pinned [0.4.0 source](https://github.com/MKcorl/framegate/tree/2d3c4f3200f1cb77e1e2b222cd3269e4bfaea702). The [staging script](grid/trial.py) checks source digests and replaces two historical reference expressions with the same single division by pixels × 255 used by v2. It stages the [B change](grid/specialize.mbt.in) in a temporary tree. Directly running the historical reference files in `bench/paired` would test a different rounding rule. The [C output wrappers](paired-alloc/storage.c.in), [preflight](paired-alloc/first/preflight.json), and [timing rows](paired-alloc/first/timing.jsonl) are archived separately.

These measurements exclude FFmpeg. The C arm allocates one contiguous object. Array layout, lifetime, bounds checks, code generation and runtime behavior can still differ. Each comparison describes programs and toolchains on one Windows laptop. It cannot isolate an intrinsic cost of the language or forecast end-to-end delivery speed. The reproducible MoonBit benefit here is the same typed implementation producing matching evidence across native, JS, Wasm and Wasm GC.
