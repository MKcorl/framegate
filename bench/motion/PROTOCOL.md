# D29 motion reduction

Frozen locally before collecting performance observations. This is a new
experiment on the same 29 public sources used in the earlier scale study.
It measures post-decode analysis only. No visual quality or CLI performance
claim follows from these numbers.

## Work and controls

Use all 29 CC0 sources from bench/loops/manifest.json. Decode originals once
using a single FFmpeg worker and area scaling to 320×180 gray8. Use every
complete frame in order. Record input SHA-256, byte counts by frame and the
decoder command and version. The time base is not an input to this kernel.
The separate NumPy reference widens unsigned samples before subtraction,
sums in int64, sorts to obtain both peaks, and groups boolean transitions.
Also compare the five output values against independently reconstructed
historical full-plane labels. Stop on changed data, malformed duration
observations, failed calls or any mismatch. Keep partial runs as incomplete.

All arms compare frames 1 through n−1 to frame zero. Return integer peak,
runner-up (ties allowed), final SAD, longest run meeting the inclusive 2.5%
floor, and its earliest zero-based start, using zero for both if absent.
A complete plane has 57,600 samples and a maximum SAD of 14,688,000. The
exact threshold is 367,200. The greatest SAD times 40 fits signed Int32.
Double division by 14,688,000 compared to binary64 0.025 agrees with the
integer threshold because the exact boundary rounds to that same constant
and neighboring values differ by much more than a binary64 ulp.

* Primary comparison uses the imported MoonBit review.motion320 API in
  release mode on native, JS, Wasm and Wasm GC, plus two-stage C, explicit
  SSE2 C and handwritten Node. All construct an ordered score array and use
  the same binary64 division and comparison. Native and C use MSVC /O2 /MT.
  Scalar-source C allows auto-vectorization. Record emitted PSADBW counts.
  The SSE2 variant uses four independent accumulators. Node uses typed arrays.
* Secondary references compute those same five outputs online with an
  integer threshold. They avoid the score array. Separate this change from
  implementation comparisons. No standalone allocation or language claim.
* All binary and primary source hashes are recorded. Before timing, every
  arm must match the five fields on each clip and seven synthetic edge
  cases. All 18 timed outputs must also equal each worker's untimed result.
  C uses a volatile function pointer, MoonBit a non-inline call, and every
  arm compares the full result outside the timer. No timer subtraction.

## Schedule and analysis

Seed 2932018. Run two serial blocks of 29 clips and six process-cold probes
per block. For each job randomly permute all ten arms, then invert that order
in the second block. Randomize the sequence of jobs separately. Each hot
process reads one verified input before timing, evaluates it once, records
18 microsecond observations and discards the first six only from estimates.
Keep every observation, including outliers. Fresh-process probes perform one
reduction of three zero frames. OS caches are not flushed. Report cold and
worker wall time separately, child OS memory high-water mark and file size.
Wasm input transfer and process startup are outside kernel time. Host engines
and installed libraries are excluded from the entry artifact size.

Use midpoint medians and nearest-rank p05/p95. Each source has two process
medians and p95 values. Pair by source/block, divide the times, take the
median of the two ratios, then the median over 29 sources. Report both launch
orders, source losses and 10,000 seeded source-level percentile resamples.
Compute input MiB/s from bytes of the entire clip per observation before
quantiles. Display medians of within-clip quantiles. Use a single application
thread with default OS scheduling and runtime helper threads. Shared sources,
clock drift, the two-block design and finite warmup limit interpretation.
Retain negative results. No cross-platform speed claims.
