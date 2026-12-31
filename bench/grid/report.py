"""Print independently replayed tables for a completed run. No media or addresses."""
from datetime import datetime
from pathlib import Path
from statistics import median
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analysis


def report(dst):
    summary = analysis.read(dst)
    analysis.need(summary == json.loads((dst / 'summary.json').read_bytes()), 'summary mismatch')
    meta = json.loads((dst / 'inputs.json').read_bytes())
    end = json.loads((dst / 'complete.json').read_bytes())
    pre = json.loads((dst / 'checks.json').read_bytes())
    rows = [json.loads(line) for line in (dst / 'timing.jsonl').read_bytes().splitlines()]
    clipped = summary['targets']
    elapsed = datetime.fromisoformat(end['end']) - datetime.fromisoformat(meta['start'])
    host = pre['host']
    print('# FrameGate 0.4.0 delivery-grid specialization\n')
    print('The preregistered admission gate ' +
          ('passed. Further integration tests are warranted.' if summary['gate'] else
           'failed. Keep the existing implementation.'))
    print('A is the original. B specializes the 160×90 grid. '
          'The measurements cover post-decode analysis only.\n')
    print(f"Commit {pre['revision']} on {host['os']}, {host['cpu']}. "
          f"{host['compiler']}, {host['moonc']}, Node {host['node']}.")
    print(f"\nPreflight verified {len(pre['checks'])} short sequences on {len(clipped)} builds. "
          'Both original fused suites passed. '
          f"The 17 CC0 clips contained {sum(d['frames'] for d in meta['roster'].values())} frames. "
          f"All {sum(bool(r['us']) for r in rows)} clip workers matched the full oracle. "
          f"The run contains {summary['processes']} measured processes "
          f"and {summary['warm_calls']} retained calls. "
          f"Measured schedule from {meta['start']} to {end['end']} "
          f"({elapsed.total_seconds():.1f} s including harness validation).")
    print('\n## Paired effects\n')
    print('Times in the numerator are divided by times in the denominator. Ratios > 1 '
          'favor the denominator. Clip medians receive equal weight. Intervals are '
          'descriptive percentile resamples of the same 17 clips.\n')
    print('| A/B | p50 | 95% resample interval | p95 | AB p50 | BA p50 | Wins / 17 |')
    print('|---|---:|---:|---:|---:|---:|---:|')
    for t, v in summary['variants'].items():
        m = v['median']
        lo, hi = v['bootstrap_p50_95pct']
        print(f"| {t} | {m['p50']:.4f} | {lo:.4f}–{hi:.4f} | {m['p95']:.4f} "
              f"| {m['AB']:.4f} | {m['BA']:.4f} | {v['wins']} |")
    print('\nRegressions by clip\n')
    for t, v in summary['variants'].items():
        cases = ', '.join(k + ' (' + format(v['by_clip'][k]['p50'], '.4f') + ')'
                          for k in v['losses']) or 'none'
        print(f'- {t} — {cases}')
    print('\n## Same-algorithm references\n')
    print('The Node and C references already use constant dimensions. Each reference '
          'ran once per clip per block. Comparisons are matched by source and block. '
          'Reference placement is shuffled independently of AB/BA pairs. '
          'Allocation, runtime and compiler choices still differ.\n')
    print('| Time ratio | p50 | 95% resample interval | p95 | Denominator wins / 17 |')
    print('|---|---:|---:|---:|---:|')
    for v in summary['references'].values():
        lo, hi = v['bootstrap_p50_95pct']
        print(f"| {v['ratio']} | {v['median']['p50']:.4f} | {lo:.4f}–{hi:.4f} "
              f"| {v['median']['p95']:.4f} | {v['wins']} |")
    print('\n## Throughput and resources\n')
    print('The hot time and MiB/s cells are medians across the 17 within-clip quantiles, '
          'each calculated from 72 post-warmup calls. Compute p95 throughput directly '
          'from the throughput distribution. Cold measures 24 separate '
          'launches per build with a 3-frame zero scan. Peak records the maximum '
          'whole-process high-water mark of a non-cold worker. JS and Wasm sizes '
          'exclude Node and moonrun. The final column sums process wall time, '
          'including warmups, file I/O, validation, serialization and launches.\n')
    print('| Build | Hot ms p50/p95 | MiB/s p50/p95 | Cold ms p50/p95 '
          '| Peak MiB | File bytes | Worker seconds |')
    print('|---|---:|---:|---:|---:|---:|---:|')
    for t, d in clipped.items():
        def fmt_pair(a, b):
            return f'{a:.3f}/{b:.3f}'
        warm = [median([v['kernel_us'][p] for v in d['clips'].values()]) / 1000
                for p in ('p50','p95')]
        tp = d['median_source_MiB_per_s']
        cold = d['cold']['worker_ms']
        wall = sum(r['wall_ms'] for r in rows if r['target'] == t) / 1000
        print(f"| {t} | {fmt_pair(*warm)} | {fmt_pair(tp['p50'],tp['p95'])} "
              f"| {fmt_pair(cold['p50'],cold['p95'])} "
              f"| {d['max_worker_peak_bytes']/1048576:.3f} | {d['bytes']} | {wall:.2f} |")
    print('\nThe sample is workload-specific. The process wall times include runtime overhead, '
          'in particular moonrun byte transfer. Browser performance, arbitrary geometry '
          'speed, end-to-end video delivery and general language superiority are untested.')


if __name__ == '__main__':
    report(Path(sys.argv[1]))
