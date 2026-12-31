# Output allocation and matched process order

This is a separate follow-up to the 0.4.0 delivery-grid run. That run showed
large losses against C and Node. The question here is whether putting one
explicit result allocation in the C timer changes the observed gap. The
earlier results remain archived. This protocol is fixed locally before new
measurements. No claim of external registration is made.

## Inputs, builds and work

Reuse the parent grid experiment's pinned revision, 17 source hashes, NumPy
oracle, readback checks, one-division CurrentV2 normalization, and original
MoonBit A release runners for native and JS. Use the same handwritten Node
reference. The specialized B builds produced by the shared build function
are unused. Run the measurement on Windows x64 with MSVC /O2 /MT and Node
defaults. Use a single application thread per scan. Allow runtime helpers
and normal OS scheduling. No decoding, private clips, GPU or changed rules.

Build both C arms into the same executable, with the original one-pass
integer kernel. Select storage at startup through volatile function pointers
and non-inlined wrappers. For every invocation use either one fresh malloc
for the full result, including three Int32 witness planes, or a reusable
static result of identical size. Both variants use the existing stack
scratch array and distinct untimed baseline. Verify generated assembly for
the allocation, deallocation, timer and opaque scanner calls. Requiring C
to allocate one result does not reproduce the managed object graph or GC.

Record two timed C segments per trial. Construction includes acquisition,
the scan and all writes. Then check every scalar and all three complete
planes outside both timers. Finally measure free or the corresponding
static no-op. Record QPC frequency and raw ticks, including zero-length
release observations. Primary C time sums these two intervals. Also report
construction alone for each C comparison since managed lifetimes and
reclamation need not coincide with a timed function call. No overhead is
subtracted. Both C arms pay matching timer and dispatch overhead. Per-clip
C output must also match the independent oracle. Keep the original JS and
native clocks and repeat checks. Report worker wall time and OS peak working
set as process quantities. No extra cold launches in this follow-up.

## Schedule

Seed 729041. Six blocks. Each clip has one contiguous native/C-heap/C-static
triplet per block, covering all six permutations once. For any two members
there are three orders each way, including two each way when only immediately
adjacent. JS and Node run as one contiguous pair with three AB and three BA
orders per clip. Shuffle these 34 groups within each block. Run all 510
processes serially. Each has one untimed result, six warmups and twelve
retained calls. Keep outliers. Require byte roundtrip on all inputs and
preflight checks on eight short cases for each implementation. A failed or
incomplete attempt cannot supply a summary.

## Estimands

For each source/block compute the ratio of worker medians in the named
direction. Values above 1 mean that the numerator takes longer. Use the
median of six ratios for each source, then the median across 17 sources.
Report p95 ratios the same way, each order separately and the four directly
adjacent pairs for each triplet contrast. Report pooled per-clip p50/p95
time, p05/p50/p95 input MiB/s computed observation by observation, and the
median of each per-clip quantile. Median averages central values when even.
Other quantiles use nearest ranks. Bootstrap 10,000 draws of 17 whole
source effects with replacement at the same seed for a descriptive 95%
percentile interval. Calls within a clip are never independent replicates.

Three primary p50 comparisons use times including C release where applicable:
native / C heap, JS / Node, C heap / C static. Apply a two-sided exact sign
test to source ratios above or below 1, excluding exact ties. Holm-adjust
these three p-values at 0.05. Report nominal significance only under the
independent source-sign assumption, which may fail for related clips or
shared machine state. Treat a C allocation effect smaller than 2% in median
time as practically small for this run. Native / static, release-excluded
times and subgroup analyses are descriptive. No general inference about
programming languages, browser performance or full video delivery.
