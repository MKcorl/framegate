# Output allocation follow-up

Read the [observed results](first/FINDINGS.md) and [prespecified comparisons](PROTOCOL.md).
This is a separate experiment using the original MoonBit implementation from
[the delivery-grid study](../grid/README.md). All 17 clips, all implementations
and all launch orders were retained. The original four-backend data remains
unchanged. The file first/preflight.json records compiler flags, assembly
observations, the 17 oracle records and eight short correctness checks.
The two JS file hashes match the earlier study. Native A was rebuilt from
the same pinned sources with the same compiler options and size (456,192
bytes). Its executable hash differs. The experiment does not establish
binary reproducibility. All comparisons use the new paired measurements.

## Offline replay

From the repository root with Python 3.12, run

```sh
python -I -B -X utf8 bench/paired-alloc/verify.py
```

Pass the path of the grid study as the sole argument if it is elsewhere.
Verification needs only the standard library, these files and the archived
grid records. It checks the full schedule, both C timer segments, complete
worker digests, primary statistics, sign tests and report. Preserve UTF-8
and LF. The file hashes can detect accidental edits. Keep the raw rows
with their original checksums and treat the derived summaries separately.

## Optional fresh measurement

Use copies of this folder and its grid sibling outside the active checkout.
Prepare the identical files and Windows toolchain as in the grid README.
SOURCE is the local pinned checkout or archive. PREPARED contains the exact
17 gray sequences. From this folder run

```sh
python -I -B -X utf8 allocate.py SOURCE PREPARED repeat --grid ../grid
python -I -B -X utf8 summary.py repeat --save
python -I -B -X utf8 report.py repeat
```

The first step creates a new subdirectory and stops on unrecognized MSVC
assembly. Generated code can change with another compiler. The check is
specific to this x64 compiler family and the measured result layout. No
Git history, compiler, assets or NumPy are needed to replay the archived
measurements. Fresh measurement needs all the original inputs. Allocation
is one implementation detail among many, including data layout, scratch
space, runtime lifetimes and compiler choices.
