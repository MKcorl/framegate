# Cached-pixel and branch-free absolute distance experiment

Two separate 20-block runs on the same host, in baseline then candidate order.
Node is unchanged. Its drift helps contextualize the differences.
Negative change means lower median time. This measures both code edits together.
No claim of statistical independence or end-to-end acceleration is intended.

| Target | Input | Before p50 / p95 (ms) | After p50 / p95 (ms) | p50 change |
| --- | --- | ---: | ---: | ---: |
| node | still | 4.298 / 4.900 | 4.358 / 4.909 | +1.4% |
| node | local | 4.202 / 4.780 | 4.248 / 4.871 | +1.1% |
| node | noise | 3.508 / 3.938 | 3.559 / 4.134 | +1.4% |
| js | still | 5.765 / 6.124 | 5.944 / 6.492 | +3.1% |
| js | local | 5.594 / 6.225 | 5.787 / 6.230 | +3.5% |
| js | noise | 20.480 / 21.560 | 5.083 / 5.557 | -75.2% |
| wasm | still | 7.233 / 7.638 | 6.568 / 7.218 | -9.2% |
| wasm | local | 6.928 / 7.531 | 6.343 / 6.913 | -8.4% |
| wasm | noise | 5.691 / 6.071 | 5.449 / 6.345 | -4.2% |
| wasm-gc | still | 3.886 / 4.561 | 4.238 / 4.896 | +9.0% |
| wasm-gc | local | 3.714 / 4.279 | 4.067 / 4.463 | +9.5% |
| wasm-gc | noise | 16.196 / 17.518 | 3.001 / 3.502 | -81.5% |
| native | still | 3.707 / 3.882 | 3.793 / 4.238 | +2.3% |
| native | local | 3.497 / 3.746 | 3.646 / 3.988 | +4.3% |
| native | noise | 2.658 / 2.937 | 2.785 / 2.987 | +4.8% |
