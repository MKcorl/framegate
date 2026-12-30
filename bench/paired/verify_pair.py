"""Check coverage/order, reproduce all statistics and optionally recheck raw inputs."""
import argparse
import json
import math
from pathlib import Path
import random
import statistics as stats
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_pair import HERE, PATHS, TARGETS, SEED, need, sha, schedule, sources, oracle


def pct(xs, q):
    return sorted(xs)[max(0, math.ceil(q*len(xs))-1)]


def pair(xs):
    return [round(pct(xs, q), 5) for q in (.5, .95)]


def interval(ratios):
    rng = random.Random(91471)
    boot = [stats.median(rng.choices(ratios, k=len(ratios))) for _ in range(10000)]
    return [round(pct(boot, q), 5) for q in (.025, .975)]


def check(file, folder=None, source=False):
    header, *rows = [json.loads(l) for l in file.read_bytes().splitlines()]
    need(header['seed'] == SEED and header['blocks'] == 5 and
         tuple(header['targets']) == TARGETS, 'protocol')
    index = header['inputs']
    need(index == json.loads((HERE / 'results/inputs.json').read_bytes()), 'input identities')
    need(len(index) == 17 and len(rows) == 1140 and set(header['builds']) == set(TARGETS), 'coverage')
    need(header['cc'] in (['cl', '/nologo', '/std:c11', '/O2', '/Fe:reference.exe', 'reference.c'],
                           ['cc', '-std=c11', '-O3', '-o', 'reference', 'reference.c']), 'C flags')
    need(set(header['verified']) == set(index), 'missing verified output')
    if source:
        need(header['sources'] == sources(), 'source bytes changed')
    obs = json.loads((HERE / 'results/oracle.json').read_bytes())
    for key, spec in index.items():
        entry = header['verified'][key]
        w, s = entry['witness'], entry['stats']
        ref = obs[spec['file']]['control160']
        need(w['count'] == spec['frames'] == len(ref['mad']) and s['steps']+1 == w['count'], key)
        need(math.isclose(s['second_delta'], ref['second_delta'], abs_tol=1e-12, rel_tol=0), key)
        need(w['interior_index'] == max(range(1,w['count']-1),key=ref['mad'].__getitem__), key)
        if folder:
            data = (folder / 'raw' / (key+'.gray')).read_bytes()
            need(sha(data) == spec['sha256'], key)
            witness, expected = oracle(data)
            witness['planes'] = [sha(bytes(a)) for a in witness.pop('frames')]
            need(w == witness and s == expected, key)
    cells = {}
    for line, task in zip(rows, schedule(index, 5), strict=True):
        ident = tuple(line[k] for k in ('block','key','mode','target'))
        need(task == ident and ident not in cells, 'skipped, duplicated or reordered run')
        need(len(line['us']) == (0 if task[2] == 'cold' else 18), 'calls')
        need(all(type(x) in (float,int) and math.isfinite(x) and x>0
                 for x in [line['wall_ms'], line['peak_bytes'], *line['us']]), 'measurement')
        cells[task] = line
    return header, cells


def summarize(h, cells):
    info, pairs = {}, {}
    keys = sorted(h['inputs'])
    for target in TARGETS:
        cold = [c['wall_ms'] for c in cells.values() if c['target']==target and c['mode']=='cold']
        need(len(cold)==20, 'starts')
        entry = info[target] = dict(cold_ms=pair(cold), bytes=h['builds'][target]['bytes'])
        for mode in PATHS:
            # Every clip contributes the same number of processes and timed calls.
            us, rate, rss = [], [], []
            for key in keys:
                mib = h['inputs'][key]['frames']*14400/2**20
                for b in range(5):
                    row = cells[b,key,mode,target]
                    samples = row['us'][6:]
                    us.extend(samples)
                    rate.extend(mib*1e6/x for x in samples)
                    rss.append(row['peak_bytes']/2**20)
            entry[mode] = dict(latency_ms=pair([x/1000 for x in us]), MiB_s=pair(rate),
                               ms_Mpixel=pair([1e9/2**20/x for x in rate]),
                               process_peak_MiB=pair(rss), max_peak_MiB=round(max(rss),5))

    def contrast(name, x, y):
        # Time numerator/denominator. Above one favors the denominator.
        def med(b,k,p):
            return stats.median(cells[(b,k)+p]['us'][6:])
        rat = {k:stats.median([med(b,k,x)/med(b,k,y) for b in range(5)]) for k in keys}
        vals = list(rat.values())
        pairs[name] = dict(median=round(stats.median(vals),5), ci95=interval(vals),
                           wins=sum(v>1 for v in vals), ties=sum(v==1 for v in vals),
                           by_source={k:round(v,6) for k,v in rat.items()})

    for target in TARGETS:
        contrast('split/fused:'+target, ('split',target), ('fused',target))
    for mode in PATHS:
        for base in ('node','c'):
            for t in TARGETS[:4]:
                contrast(base+'/'+t+':'+mode, (mode,base), (mode,t))
    return dict(stats=info, ratios=pairs)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw',type=Path)
    ap.add_argument('--folder',type=Path)
    ap.add_argument('--sources',action='store_true')
    dest = ap.add_mutually_exclusive_group(required=True)
    dest.add_argument('--write',type=Path)
    dest.add_argument('--check',type=Path)
    args = ap.parse_args()
    summary = summarize(*check(args.raw, args.folder, args.sources))
    if args.write:
        with args.write.open('x',encoding='utf8',newline='\n') as out:
            json.dump(summary,out,indent=2,allow_nan=False)
            out.write('\n')
    else:
        need(summary == json.loads(args.check.read_bytes()),'summary mismatch')
    print('1140 processes, 12240 measured calls, 120 starts, 22 paired contrasts checked')


if __name__ == '__main__':
    main()
