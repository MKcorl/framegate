"""Independent stdlib check of recorded AB effects and the frozen 17-clip oracle."""
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

BASE = '2d3c4f3200f1cb77e1e2b222cd3269e4bfaea702'
LOG = 'bench/paired/results/kernel.jsonl'


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def middle(values):
    a = sorted(values)
    n = len(a)
    return (a[(n - 1) // 2] + a[n // 2]) / 2


def audit(root, result):
    def read(name):
        return json.loads((result / name).read_bytes())
    # The history CI job uses a shallow checkout. Verify its already-present
    # benchmark archive by content, requiring no old Git objects or network.
    old = (root / LOG).read_bytes().replace(b'\r\n', b'\n')
    require(hashlib.sha256(old).hexdigest() ==
            '6fc94942a6f2fa9ae003a64d93b8f07491ff18d1a62c3ab8cce3af4cfce3ffb8',
            'historical benchmark file differs from pinned 0.4.0 bytes')
    frozen = json.loads(old.splitlines()[0])
    done, checked = read('complete.json'), read('checks.json')
    require(checked['revision'] == BASE, 'wrong revision')
    for name, sha in done['hashes'].items():
        require(hashlib.sha256((result / name).read_bytes()).hexdigest() == sha, name)
    meta, summary = read('inputs.json'), read('summary.json')
    require(meta['roster'] == frozen['inputs'], 'input roster differs')
    oracle = {}
    for key, data in frozen['verified'].items():
        w = dict(data['witness'])
        oracle[key] = dict(planes=w.pop('planes'), witness=w, stats=data['stats'])
    require(meta['verified'] == oracle, 'historical oracle mismatch')
    rows = list(map(json.loads, (result / 'timing.jsonl').read_bytes().splitlines()))
    names = checked['targets']
    arms = {t + s for t in names for s in 'AB'} | {'node','c'}
    require(len(rows) == len(arms) * 6 * 21 == done['processes'], 'run count')
    require(len({(r['block'],r['key'],r['target']) for r in rows}) == len(rows), 'duplicate')
    require({r['target'] for r in rows} == arms, 'missing arm')
    groups, cold = defaultdict(dict), Counter()
    for i, row in enumerate(rows):
        t, k = row['target'], row['key']
        if k.startswith('cold'):
            require(not row['us'] and row['result'] is None, 'invalid startup')
            cold[t] += 1
            continue
        require(row['result'] == oracle[k], 'frozen oracle mismatch')
        require(len(row['us']) == 18, 'repetition count')
        hot = sorted(row['us'][-12:])
        groups[k,row['block']][t] = (i, (hot[5] + hot[6]) * .5, hot[-1])
    require(cold == Counter({t:24 for t in arms}), 'wrong cold counts')
    require(len(groups) == 102 and all(set(block) == arms for block in groups.values()),
            'clip/block counts')
    ratios = {}
    for t in names:
        values = defaultdict(list)
        for k in sorted(oracle):
            cells = defaultdict(list)
            for b in range(6):
                pair = groups[k,b]
                first, second = pair[t+'A'], pair[t+'B']
                require(abs(first[0] - second[0]) == 1, 'unpaired order')
                cells['p50'].append(first[1] / second[1])
                cells['p95'].append(first[2] / second[2])
                cells['AB' if first[0] < second[0] else 'BA'].append(first[1] / second[1])
            require(len(cells['AB']) == len(cells['BA']) == 3, 'order imbalance')
            for metric in ('p50','p95','AB','BA'):
                values[metric].append(middle(cells[metric]))
        ratios[t] = {key:middle(vals) for key,vals in values.items()}
        require(ratios[t] == summary['variants'][t]['median'], t + ' aggregate')
        require(sum(x > 1 for x in values['p50']) == summary['variants'][t]['wins'], t + ' wins')
    start = datetime.fromisoformat(meta['start'])
    end = datetime.fromisoformat(done['end'])
    return dict(frozen_oracle_agrees=True, note='Historical and live NumPy oracle records '
                'share an implementation. The paired median calculations are independent.',
                historical_lf_sha256=hashlib.sha256(old.replace(b'\r\n', b'\n')).hexdigest(),
                processes=len(rows), cold=sum(cold.values()), hot_groups=len(groups),
                retained=len(groups)*len(arms)*12, seconds=(end-start).total_seconds(),
                verified_medians=ratios)


if __name__ == '__main__':
    print(json.dumps(audit(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
