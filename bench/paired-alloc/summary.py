"""Standard-library replay of the allocation experiment."""
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import effect
from effect import need
import storage

PRIMARY = ('nativeA/heap','jsA/node','heap/static')


def q(xs,p):
    return sorted(xs)[math.ceil(len(xs)*p)-1]


def quantiles(xs):
    return dict(p05=q(xs,.05),p50=median(xs),p95=q(xs,.95))


def sign(values):
    plus = sum(v>1 for v in values)
    minus = sum(v<1 for v in values)
    n = plus+minus
    p = 2*sum(math.comb(n,k) for k in range(min(plus,minus)+1))/(2**n)
    return dict(longer=plus,shorter=minus,tied=len(values)-n,p=min(1,p))


def holm(records):
    last = 0.
    ranked = sorted(records, key=lambda name: records[name]['p'])
    for i,name in enumerate(ranked):
        item = records[name]
        last = min(1.,max(last,(len(ranked)-i)*item['p']))
        item['holm'] = last
        item['nominal_05'] = last <= .05


def contrast(groups, ratio):
    a,b = ratio.split('/')
    per_clip = {}
    for k in effect.CLIPS:
        parts = defaultdict(list)
        for block in range(6):
            left,right = groups[block,k,a],groups[block,k,b]
            d = left['order'] - right['order']
            value = left['time']['p50'] / right['time']['p50']
            parts['p50'].append(value)
            parts['p95'].append(left['time']['p95']/right['time']['p95'])
            parts['AB' if d<0 else 'BA'].append(value)
            if abs(d)==1:
                parts['adjacent'].append(value)
        need(len(parts['AB'])==len(parts['BA'])==3,'order')
        need(len(parts['adjacent'])==(6 if a=='jsA' else 4),'adjacency')
        per_clip[k] = {key:median(v) for key,v in parts.items()}
    xs = [d['p50'] for d in per_clip.values()]
    rng = random.Random(effect.SEED)
    boot = [median(rng.choices(xs,k=17)) for _ in range(10000)]
    return dict(median={key:median([x[key] for x in per_clip.values()]) for key in parts},
                resample_95=[q(boot,.025),q(boot,.975)],by_clip=per_clip)


def combine(rows,pre,exclude_release):
    groups = {}
    pooled = defaultdict(list)
    for i,row in enumerate(rows):
        b,k,t = row['block'],row['key'],row['target']
        raw = row['split']
        time = ([ticks*(1e6/raw['hz']) for ticks in raw['construct']]
                if exclude_release and raw else row['us'])
        hot = time[6:]
        groups[b,k,t] = dict(order=i,time=quantiles(hot))
        pooled[t,k].extend(hot)
    stats = {}
    for t in effect.TRIPLET+effect.PAIR:
        by_clip = {}
        for k in effect.CLIPS:
            xs = pooled[t,k]
            need(len(xs)==72,'incomplete clip')
            mib = pre['inputs'][k]['frames']*14400/1048576
            by_clip[k] = dict(us=quantiles(xs),MiB_per_s=quantiles([1e6*mib/x for x in xs]))
        center = {key:{p:median([v[key][p] for v in by_clip.values()])
                       for p in ('p05','p50','p95')} for key in ('us','MiB_per_s')}
        stats[t] = dict(median= center,by_clip=by_clip)
    comparisons = {r:contrast(groups,r) for r in (*PRIMARY,'nativeA/static')}
    return dict(arms=stats,comparisons=comparisons)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(dst):
    need(not (dst/'incomplete.json').exists(),'incomplete attempt')
    end = json.loads((dst/'complete.json').read_bytes())
    def load(name):
        data = (dst/name).read_bytes()
        need(digest(data)==end['hashes'][name],name+' hash')
        return data
    pre = json.loads(load('preflight.json'))
    need(pre['seed']==effect.SEED and end['processes']==510,'seed or count')
    need(pre['drivers']=={f:digest((HERE/f).read_bytes().replace(b'\r\n',b'\n'))
                          for f in effect.FILES},'changed design or driver')
    need(pre['revision']=='2d3c4f3200f1cb77e1e2b222cd3269e4bfaea702','baseline')
    need(digest((json.dumps(pre['inputs'],indent=2)+'\n').encode()) ==
         'fa33a080f07ab68f06d8127e120e7e09ef144f053705959a98cbc03c5bb7407e','CC0 roster')
    storage.verify(pre['assembly'])
    need(pre['builds']['heap']['sha256']==pre['builds']['static']['sha256'],'unequal C code')
    rows = list(map(json.loads,load('timing.jsonl').splitlines()))
    for row,task in zip(rows,effect.schedule(),strict=True):
        need((row['block'],row['key'],row['target'])==task,'order')
        need(row['result']==pre['verified'][row['key']],'output mismatch')
        effect.check_parts(row)
    resources = {}
    for t in effect.TRIPLET+effect.PAIR:
        arm = [r for r in rows if r['target']==t]
        resources[t] = dict(wall_ms=quantiles([r['wall_ms'] for r in arm]),
                            peak_bytes=max(r['peak_bytes'] for r in arm))
        if arm[0]['split']:
            release = [ticks*(1e6/r['split']['hz']) for r in arm
                       for ticks in r['split']['release'][6:]]
            resources[t].update(release_us=quantiles(release),zero_ticks=release.count(0),
                                release_samples=len(release))
    whole = combine(rows,pre,False)
    tests = {ratio:sign([entry['p50'] for entry in whole['comparisons'][ratio]['by_clip'].values()])
             for ratio in PRIMARY}
    holm(tests)
    heap_ratio = whole['comparisons']['heap/static']['median']['p50']
    return dict(workers=len(rows),retained=len(rows)*12,tests=tests,
                allocation_below_2pct=abs(heap_ratio-1)<.02,resources=resources,
                including_release=whole,construction_only=combine(rows,pre,True))


if __name__ == '__main__':
    d=Path(sys.argv[1])
    out=read(d)
    if len(sys.argv)==3 and sys.argv[2]=='--save':
        with (d/'summary.json').open('x',encoding='utf8',newline='\n') as fp:
            json.dump(out,fp,indent=2,allow_nan=False)
            fp.write('\n')
    need(out==json.loads((d/'summary.json').read_bytes()),'summary mismatch')
    print(out['workers'],'workers',out['retained'],'retained calls')
    for mode in ('including_release','construction_only'):
        for r,c in out[mode]['comparisons'].items():
            print(mode,r,c['median'],c['resample_95'])
    print(out['tests'])
