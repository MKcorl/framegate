"""Render a verified report. No compilers, private paths or input media needed."""
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from summary import read, PRIMARY, need


def report(root):
    data=read(root)
    need(data==json.loads((root/'summary.json').read_bytes()),'summary mismatch')
    pre=json.loads((root/'preflight.json').read_bytes())
    end=json.loads((root/'complete.json').read_bytes())
    seconds=(datetime.fromisoformat(end['end'])-datetime.fromisoformat(pre['timing_start'])).total_seconds()
    hosts=pre['host']
    main=data['including_release']['comparisons']
    delta=(main['heap/static']['median']['p50']-1)*100
    decision='below' if data['allocation_below_2pct'] else 'at or above'
    print('# FrameGate 0.4.0 output allocation follow-up\n')
    print(f"Changing C from reusable output to one explicit allocation and free per call "
          f"changed median paired time by {delta:+.3f}%, {decision} the predeclared "
          "2% practical threshold in magnitude. "
          f"Original MoonBit native time / heap C time was {main['nativeA/heap']['median']['p50']:.3f}. "
          f"MoonBit JS time / handwritten Node time was {main['jsA/node']['median']['p50']:.3f}.\n")
    print(f"Observed on {hosts['cpu']}, {hosts['os']}, {hosts['compiler']}, "
          f"MoonBit {hosts['moonc']}, Node {hosts['node']}. The {seconds:.1f} s schedule "
          f"ran {data['workers']} serial workers on 17 CC0 sequences and retained "
          f"{data['retained']} scans after warmup. Each worker checked all fields, "
          "including three planes. Both C modes used the same executable.\n")
    print('## Matched implementation ratios\n')
    print('Each row divides the first implementation’s time by the second’s. '
          'Higher than one means the first took longer. AB launches the numerator '
          'first. BA reverses the order. Adjacent uses only directly consecutive '
          'workers. p50 and p95 are median source effects. Intervals resample '
          'whole-source p50 effects. Primary C timings include release. '
          'Construction-only C timings still include acquiring the output.\n')
    print('| C timer | Time ratio | p50 | 95% resample interval | p95 | AB | BA | Adjacent |')
    print('|---|---|---:|---:|---:|---:|---:|---:|')
    for mode,label in [('including_release','Full'),('construction_only','Construct')]:
        for key,row in data[mode]['comparisons'].items():
            if label=='Construct' and key=='jsA/node':
                continue
            lo,hi=row['resample_95']
            m=row['median']
            print(f"| {label if key!='jsA/node' else '—'} | {key} | {m['p50']:.5f} | "
                  f"{lo:.5f}–{hi:.5f} | {m['p95']:.5f} | {m['AB']:.5f} | "
                  f"{m['BA']:.5f} | {m['adjacent']:.5f} |")
    print('\n## Three prespecified source-level sign tests\n')
    print('| Ratio | Numerator longer / shorter / tied | Exact two-sided p | Holm p | Nominal at 0.05 |')
    print('|---|---:|---:|---:|---|')
    for key in PRIMARY:
        row=data['tests'][key]
        print(f"| {key} | {row['longer']} / {row['shorter']} / {row['tied']} "
              f"| {row['p']:.6g} | {row['holm']:.6g} | {'yes' if row['nominal_05'] else 'no'} |")
    print('\nThe tests assume independent source signs conditional on non-ties. '
          'Related subjects and host timing can violate that assumption. The '
          'bootstrap intervals describe sensitivity on this corpus.\n')
    print('## Per-source performance and whole-worker resources\n')
    print('Each throughput quantile uses MiB of input divided by the duration of '
          'an individual call. Entries are medians of 17 within-clip quantiles. '
          'The process maximum includes runtime and I/O. Wall time includes '
          'startup, checks, warmup and serialization. No extra cold probes ran.\n')
    print('| Arm | p50/p95 ms | p05/p50/p95 MiB/s | Max peak MiB | Worker p50/p95 ms |')
    print('|---|---:|---:|---:|---:|')
    for mode,allrows in [('including_release',True),('construction_only',False)]:
        for t,entry in data[mode]['arms'].items():
            if not allrows and t not in ('heap','static'):
                continue
            time=entry['median']['us']
            rate=entry['median']['MiB_per_s']
            worker=data['resources'][t]
            wall=worker['wall_ms']
            extras=(f"{worker['peak_bytes']/1048576:.2f} | {wall['p50']:.2f}/{wall['p95']:.2f}"
                    if allrows else '— | —')
            name=t if allrows else t+' construct'
            print(f"| {name} | {time['p50']/1000:.3f}/{time['p95']/1000:.3f} | "
                  f"{rate['p05']:.2f}/{rate['p50']:.2f}/{rate['p95']:.2f} | {extras} |")
    print('\n## Limits of the allocation control\n')
    for t in ('heap','static'):
        v=data['resources'][t]
        q=v['release_us']
        print(f"* {t} release p50/p95 was {q['p50']:.3f}/{q['p95']:.3f} µs. "
              f"Zero ticks occurred on {v['zero_ticks']}/{v['release_samples']} retained calls.")
    print('\nThe C heap arm obtains one 172,848-byte contiguous result. The static arm '
          'reuses one slot. Both keep stack scratch and a separate baseline. '
          'Generated MSVC assembly preserved malloc, free, the indirect kernel calls '
          'and the matching timing boundaries. The timer overhead remains in both C arms. '
          'Allocator reuse, managed arrays, reference counting, JIT behavior and deferred '
          'collection can all differ. This measures these particular programs on '
          'already decoded frames. It establishes no intrinsic language ranking or '
          'end-to-end video speedup.')


if __name__=='__main__':
    report(Path(sys.argv[1]))
