# FrameGate 0.4.0 — specialize the delivery geometry

Frozen before timing. This local experiment targets commit
2d3c4f3200f1cb77e1e2b222cd3269e4bfaea702. A normalized SHA-256 manifest
pins the actual dependencies. The run uses temporary copies only.

The historical 17-clip log has longest_hold = 1 for 16 clips and 2 for v16.
An adjacent-duplicate shortcut was screened out on workload coverage alone.
No benchmark was run for that idea. No integer masks are involved here.

## Hypothesis

The public API accepts arbitrary valid grids. Specializing the usual 160×90
plane via a private generic trait lets the compiler see constant 20×18 tiles
and a constant stride. This may reduce integer index work or enable unrolling.
Code size may grow and runtimes may already optimize the original. We keep one
pixel loop, argument checks, tile order, accumulator types, tie rules, arrays,
thresholds and normalization intact. Other dimensions take the generic path.
The benchmark attributes a difference only to the complete dispatch change.

## Fixed comparisons

* A = original MoonBit, B = specialized. Native and JS are primary. The optional
  wasm and wasm-gc runs are exploratory, using moonrun with the same source.
  C and handwritten Node already have a constant size. Each runs once per
  clip and block, without a fabricated second variant. All use the one-pass
  fused API. All include the 3 Int32 witness planes and sorting in the timer.
* For 0.4.0, both handwritten references must divide second_delta once by
  pixels × 255, as in CurrentV2 and the independent NumPy oracle. Their old
  split division differs by one ulp on some inputs. This correction is shared
  throughout, is never timed as an improvement and changes no delivery rule.
* Mandatory correctness-only preflight uses short deterministic sequences and
  exercises every target with no timed loop. Every child must roundtrip all
  input bytes and match every witness value and every scalar in a separate
  vectorized oracle. Numeric comparison after JSON decoding is exact.
  A and B additionally run the existing fused API tests in temporary copies.
* Formal inputs are exactly the frozen 17 CC0 160×90 gray sequences, matched
  by their published frame counts and SHA-256 values. No FFmpeg work, private
  media, edited cases or synthetic cases enter the reported effects.
* Single host, one process at a time, one application thread per kernel,
  normal runtime background threads allowed. No GPU or affinity changes.
  MoonBit release, Node defaults, matching C compiler optimization. Each
  worker checks its first result against all 18 repeated calls. Save every
  duration in microseconds. Exclude the first six from warm estimates. Include
  the final twelve from every complete process, even outliers. Output checks
  are outside the kernel timer. Runtime, startup, JSON, I/O, and working-set
  costs are present in worker wall time and OS high-water memory, not isolated
  kernel resources. C reuses static result buffers. JS and MoonBit allocate.
* Six serial blocks, seeded shuffle 674821. Within each clip and backend,
  contiguous A/B launches have three AB and three BA orders, randomized.
  Independent C and Node placements are shuffled within blocks. Four fresh
  cold launches per target per block use three zero frames, one fused call,
  self-check and exit, with no input file. Cold means a new process. OS file
  caches are not flushed. Record disk artifact sizes excluding runtimes and
  external libraries, host versions, source and artifact hashes.

## Analysis fixed before measurement

Median = midpoint of two central observations when even. p95 = nearest rank.
For each clip, retain all process medians, p95 values, raw observations and
peak memory. Throughput uses input MiB per second for each observation before
quantiles. Equal-source speedup is the median across 17 sources of each
source's median of six matched process p50(A)/p50(B) ratios. Values above 1
favor B. Repeat for p95. Report AB and BA separately, per-clip losses, and
10,000 seeded percentile bootstrap draws of the 17 source effects. This is
descriptive sensitivity on one host, with no assumption of independent videos
or portable speedups. Language comparisons use the same block/clip and
reference-time / MoonBit-time. They include allocation and runtime choices.

Recommend further integration testing only if all checks pass, at least one
primary backend has p50 ratio ≥ 1.05 with bootstrap lower bound > 1 and at
least 12 of 17 clip wins, and both primary backends have median p50 and p95
ratios ≥ 0.98 and AB and BA median p50 ratios ≥ 0.98. Report all results,
including cold, size and memory tradeoffs, even if this gate fails. A pass
does not establish an end-to-end benefit, a general language advantage or
authorization to modify a release. An interrupted or invalid run is retained
as incomplete and cannot produce a summary.
