"""Replay the serial schedule, verify completeness, recompute all aggregate effects."""
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
from statistics import median
import sys

SEED = 674821
BLOCKS = 6
KEYS = [f'v{k:02}' for k in range(1, 18)]
ROSTER = 'fa33a080f07ab68f06d8127e120e7e09ef144f053705959a98cbc03c5bb7407e'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def schedule(targets):
    rng = random.Random(SEED)
    clips = KEYS + [f'cold{i}' for i in range(4)]
    ab = {(key, target): rng.sample(range(BLOCKS), 3)
          for key in clips for target in targets}
    for block in range(BLOCKS):
        jobs = [(key, t) for key in clips for t in [*targets, 'c', 'node']]
        rng.shuffle(jobs)
        for key, t in jobs:
            if t in ('c', 'node'):
                yield block, key, t
            else:
                for side in ('AB' if block in ab[key, t] else 'BA'):
                    yield block, key, t + side


def quant(x, q):
    return sorted(x)[math.ceil(len(x) * q) - 1]


def distribution(x):
    return dict(p50=median(x), p95=quant(x, .95), n=len(x))


def describe(rows, frames=None):
    rss = [r['peak_bytes'] for r in rows]
    out = dict(worker_ms=distribution([r['wall_ms'] for r in rows]),
               peak_bytes=distribution(rss), max_peak_bytes=max(rss))
    if frames is not None:
        us = [x for r in rows for x in r['us'][6:]]
        size = frames * 14400 / (2 ** 20)
        out.update(kernel_us=distribution(us),
                   MiB_per_s=distribution([1e6 * size / x for x in us]),
                   input_frames_per_s=distribution([1e6 * frames / x for x in us]))
    return out


def compare(rows, left, right, ordered):
    details = {}
    for key in KEYS:
        sets = defaultdict(list)
        for b in range(BLOCKS):
            x, y = rows[b, key, left], rows[b, key, right]
            a = distribution(x['us'][6:])
            d = distribution(y['us'][6:])
            sets['p50'].append(a['p50'] / d['p50'])
            sets['p95'].append(a['p95'] / d['p95'])
            if ordered:
                need(abs(x['order'] - y['order']) == 1, 'noncontiguous pair')
                sets['AB' if x['order'] < y['order'] else 'BA'].append(a['p50'] / d['p50'])
        if ordered:
            need(len(sets['AB']) == len(sets['BA']) == 3, 'unbalanced order')
        details[key] = {f: median(v) for f, v in sets.items()}
    vals = [details[k]['p50'] for k in KEYS]
    rng = random.Random(SEED)
    boot = [median(rng.choices(vals, k=len(vals))) for _ in range(10000)]
    return dict(ratio=f'{left}/{right}', by_clip=details,
                median={f: median([details[k][f] for k in KEYS]) for f in details[KEYS[0]]},
                wins=sum(x > 1 for x in vals), ties=sum(x == 1 for x in vals),
                losses=[k for k in KEYS if details[k]['p50'] < 1],
                bootstrap_p50_95pct=[quant(boot, .025), quant(boot, .975)])


def decision(effects):
    primary = [effects[k] for k in ('native', 'js')]
    enough = any(v['median']['p50'] >= 1.05 and v['bootstrap_p50_95pct'][0] > 1
                 and v['wins'] >= 12 for v in primary)
    safe = all(min(v['median'][k] for k in ('p50', 'p95', 'AB', 'BA')) >= .98
               for v in primary)
    return enough and safe


def read(dst):
    need(not (dst / 'incomplete.json').exists(), 'run marked incomplete')
    end = json.loads((dst / 'complete.json').read_bytes())
    def load(f):
        data = (dst / f).read_bytes()
        need(hashlib.sha256(data).hexdigest() == end['hashes'][f], f + ' hash mismatch')
        return data
    pre = json.loads(load('checks.json'))
    meta = json.loads(load('inputs.json'))
    need(meta['checks_sha256'] == end['hashes']['checks.json'], 'header mismatch')
    need(meta['seed'] == pre['seed'] == SEED and meta['blocks'] == BLOCKS, 'wrong design')
    targets = meta['targets']
    need(targets == pre['targets'] and targets in
         (['native', 'js'], ['native', 'js', 'wasm', 'wasm-gc']), 'wrong targets')
    need(sorted(meta['roster']) == sorted(meta['verified']) == KEYS, 'incomplete source roster')
    need(pre['source_lf']['bench/paired/results/inputs.json'] == ROSTER, 'roster version')
    need(hashlib.sha256((json.dumps(meta['roster'], indent=2) + '\n').encode()).hexdigest()
         == ROSTER, 'roster changed')
    need(sorted(pre['checks']) == sorted(('still', 'return', 'late', 'held_peak',
         'near_threshold', 'local', 'noise', 'endpoint')), 'missing mandatory checks')
    need(set(pre['tests']) == {'A','B'}, 'missing fused suite')
    rows = {}
    raw_rows = load('timing.jsonl').splitlines()
    need(end['processes'] == len(raw_rows), 'record count')
    for order, (job, raw) in enumerate(zip(schedule(targets), raw_rows, strict=True)):
        row = json.loads(raw)
        block, key, target = job
        need(job == (row['block'], row['key'], row['target']) and job not in rows,
             f'job {order} differs from planned schedule')
        need(type(row['peak_bytes']) is int and row['peak_bytes'] > 0
             and math.isfinite(row['wall_ms']) and row['wall_ms'] > 0, 'invalid process data')
        if key in KEYS:
            need(row['result'] == meta['verified'][key], 'output failed oracle')
            need(len(row['us']) == 18 and all(math.isfinite(t) and t > 0 for t in row['us']),
                 'invalid timings')
            need(sum(row['us']) < row['wall_ms'] * 1000, 'clock units inconsistent')
        else:
            need(row['result'] is None and row['us'] == [], 'invalid cold observations')
        rows[job] = dict(row, order=order)
    out = {}
    for t in [t + side for t in targets for side in 'AB'] + ['node','c']:
        cold = [row for row in rows.values() if row['target'] == t and row['key'].startswith('cold')]
        by_clip = {k: describe([rows[b,k,t] for b in range(BLOCKS)],
                                meta['roster'][k]['frames']) for k in KEYS}
        out[t] = dict(cold=describe(cold), clips=by_clip, bytes=pre['builds'][t]['bytes'],
                      median_source_MiB_per_s={p: median([r['MiB_per_s'][p] for r in by_clip.values()])
                                               for p in ('p50','p95')},
                      max_worker_peak_bytes=max(r['max_peak_bytes'] for r in by_clip.values()))
    effects = {k: compare(rows, k+'A', k+'B', True) for k in targets}
    comparisons = {t: compare(rows, ref, t, False)
                   for k in targets for t in (k+'A', k+'B')
                   for ref in (['node'] if k == 'js' else ['c'])}
    return dict(processes=len(rows), warm_calls=12*len(KEYS)*BLOCKS*len(out),
                gate=decision(effects), variants=effects, references=comparisons, targets=out)


if __name__ == '__main__':
    dst = Path(sys.argv[1])
    result = read(dst)
    need(result == json.loads((dst / 'summary.json').read_bytes()), 'summary mismatch')
    print('Verified', result['processes'], 'processes,', result['warm_calls'],
          'warm calls. Gate:', result['gate'])
    for family in ('variants', 'references'):
        for row in result[family].values():
            print(row['ratio'], row['median'], row['bootstrap_p50_95pct'][0:2],
                  row['wins'], 'wins')
