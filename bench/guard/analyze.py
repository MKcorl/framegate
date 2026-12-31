"""Read-only Python 3.12 replay of the guard experiment. No builds or measurements."""
import argparse
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from random import Random
from statistics import median

BASE = '5bb68d0c72c39c2ddc86f497a3f2344765175ed6'
SEED = 261231
TARGETS = ('native', 'js', 'wasm', 'wasm-gc')
CLIPS = tuple(f'v{i:02}' for i in range(1, 18))
GRID = {'checks.json': 'c54b77a2c145eff5207c438a233c27a897fe0a1c1210dee8ddc2e26566f39799',
        'inputs.json': 'cba91e24e01bc6789ac8cf21ca245e4d0fdd38ec930880a21345281055996b2c'}


def need(ok, what):
    if not ok:
        raise ValueError(what)


def unique(items):
    need(len(dict(items)) == len(items), 'duplicate JSON key')
    return dict(items)


def parse(data):
    return json.loads(data, object_pairs_hook=unique,
                      parse_constant=lambda x: need(False, 'non-finite JSON number'))


def digest(data):
    return sha256(data).hexdigest()


def lf(file):
    return file.read_bytes().replace(b'\r\n', b'\n')


def proof(obj):
    return digest(json.dumps(obj, sort_keys=True, allow_nan=False).encode())


def recorded(path, expected):
    raw = path.read_bytes()
    need(digest(raw) == expected, path.name + ' SHA-256 mismatch')
    return raw


def verify_setup(root, pre):
    guard = root / 'bench/guard'
    need(pre['baseline'] == BASE and pre['seed'] == SEED, 'wrong revision or seed')
    need(pre['protocol'] == digest(lf(guard/'PROTOCOL.md')) and
         pre['harness'] == digest(lf(guard/'run.py')), 'protocol or harness changed')
    old, inputs = [parse(recorded(root/'bench/grid/full01'/k, h)) for k,h in GRID.items()]
    need(tuple(sorted(pre['inputs'])) == CLIPS and pre['inputs'] == inputs['roster'],
         'gray roster differs')
    probes = {k:{f:v for f,v in row.items() if f != 'input_sha256'}
              for k,row in old['checks'].items()}
    need(proof(pre['probes']) == proof(probes) and proof(pre['measured']) == proof(inputs['verified']),
         'synthetic or measured oracle changed')
    expected = {k:h for k,h in old['generated'].items() if k != 'B/temporal.mbt'}
    for f in ('framegate.mbt','scan.mbt','replay.mbt','summary.mbt','temporal.mbt',
              'fused_test.mbt','moon.mod','moon.pkg'):
        expected['A/'+f] = digest(lf(root/f)) if f == 'moon.mod' else old['source_lf'][f]
        expected['B/'+f] = digest(lf(root/f))
    expected['B/sad160.mbt'] = digest(lf(root/'sad160.mbt'))
    need(pre['sources'] == expected, 'staged source fingerprints differ')
    builds = pre['builds']
    need(set(builds) == {'c','node'} | {t+s for t in TARGETS for s in 'AB'}, 'build roster')
    for name,b in builds.items():
        need(len(b['sha256']) == 64 and all(c in '0123456789abcdef' for c in b['sha256'])
             and type(b['size']) is int and b['size'] > 0, name+' artifact metadata')
    win = pre['host']['os'].startswith('Windows')
    cc = (['cl','/nologo','/std:c11','/O2','/MT','/Fe:reference.exe','reference.c']
          if win else ['cc','-std=c11','-O2','-o','reference','reference.c'])
    need(builds['c']['command'] == cc and builds['node']['command'] == ['node','reference.mjs'],
         'reference build command')
    same = {}
    for t in TARGETS:
        a,b = builds[t+'A'],builds[t+'B']
        need(a['command'] == b['command'] == ['moon','build','cmd/runner','--target',t,
             '--release','--deny-warn','--output-json','-j','1'], t+' build settings')
        flags = a['flags']
        need(flags == b['flags'], t+' flag mismatch')
        if t == 'native':
            need(('/O2' in flags and '/MT' in flags) if win else '-O2' in flags,
                 'unmatched C optimization')
        else:
            same[t] = a['sha256'] == b['sha256']
            need(not flags and (not same[t] or a['size'] == b['size']), t+' build mismatch')
    need(proof(pre['identical_artifacts']) == proof(same), 'artifact equality mismatch')
    return ['native'] + [t for t in same if not same[t]], inputs['verified']


def schedule(paired):
    rng = Random(SEED)
    clips = [*CLIPS, 'cold0','cold1','cold2','cold3']
    first = {(t,k):set(rng.sample(range(6),3)) for t in paired for k in clips}
    for block in range(6):
        jobs = [(k,t) for k in clips for t in ['native','c','node',*paired[1:]]]
        rng.shuffle(jobs)
        for k,t in jobs:
            for side in (('AB' if block in first[t,k] else 'BA') if t in paired else ['']):
                yield block,k,t+side


def positive(x):
    return type(x) in (float,int) and math.isfinite(x) and x > 0


def rows_for(raw, paired, refs):
    by_key = {}
    hashes = {k:proof(v) for k,v in refs.items()}
    for i,(job,line) in enumerate(zip(schedule(paired),raw.splitlines(),strict=True)):
        r = parse(line)
        need(set(r) == {'block','key','target','wall_ms','peak_bytes','us','output'} and
             type(r['block']) is int and (r['block'],r['key'],r['target']) == job
             and job not in by_key, f'order or fields at worker {i+1}')
        need(positive(r['wall_ms']) and type(r['peak_bytes']) is int and r['peak_bytes']>0,
             'worker resource data')
        us = r['us']
        if r['key'] in hashes:
            need(r['output'] == hashes[r['key']], 'output digest differs from reference')
            need(type(us) is list and len(us) == 18 and all(map(positive,us))
                 and sum(us) < 1000*r['wall_ms'], 'invalid call durations')
            r['p50'],r['p95'] = median(us[6:]),max(us[6:])  # nearest-rank p95 of 12
        else:
            need(us == [] and r['output'] is None, 'invalid cold trial')
        by_key[job] = dict(r,position=i)
    return by_key


def quant(xs,p):
    return sorted(xs)[math.ceil(len(xs)*p)-1]


def stats(xs):
    return dict(n=len(xs),p05=quant(xs,.05),p50=median(xs),p95=quant(xs,.95))


def resources(rows):
    peak = [r['peak_bytes'] for r in rows]
    return dict(wall_ms=stats([r['wall_ms'] for r in rows]),peak_bytes=stats(peak),maximum=max(peak))


def arm(rows, name, inputs):
    cold = [r for r in rows.values() if r['target']==name and r['key'].startswith('cold')]
    need(len(cold)==24,'cold count')
    per_clip = {}
    for k in CLIPS:
        group = [rows[b,k,name] for b in range(6)]
        hot = [t for r in group for t in r['us'][6:]]
        size = inputs[k]['frames']*14400/1048576
        per_clip[k] = dict(us=stats(hot),MiB_s=stats([size*1e6/t for t in hot]),**resources(group))
    center = {m:{p:median([v[m][p] for v in per_clip.values()]) for p in ('p05','p50','p95')}
              for m in ('us','MiB_s','wall_ms','peak_bytes')}
    return dict(cold=resources(cold),source_medians=center,by_clip=per_clip,
                max_warm_peak_bytes=max(v['maximum'] for v in per_clip.values()))


def compare(rows, left, right, paired):
    per_clip = {}
    for k in CLIPS:
        group = defaultdict(list)
        for b in range(6):
            x,y = rows[b,k,left],rows[b,k,right]
            for q in ('p50','p95'):
                group[q].append(x[q]/y[q])
            if paired:
                d = x['position'] - y['position']
                need(abs(d)==1,'nonadjacent A/B trials')
                group['AB' if d<0 else 'BA'].append(x['p50']/y['p50'])
        if paired:
            need(len(group['AB'])==len(group['BA'])==3,'unbalanced A/B order')
        per_clip[k] = {q:median(values) for q,values in group.items()}
    effects = {q:[v[q] for v in per_clip.values()] for q in per_clip[CLIPS[0]]}
    rng = Random(SEED)
    boot = {'p50':[],'p95':[]}
    for _ in range(10000):
        sample = rng.choices(range(17), k=17)
        for q in boot:
            boot[q].append(median([effects[q][i] for i in sample]))
    return dict(median={q:median(v) for q,v in effects.items()},
                ci95={q:[quant(v,.025),quant(v,.975)] for q,v in boot.items()},
                right_faster=sum(x>1 for x in effects['p50']),
                right_slower={q:[k for k,v in per_clip.items() if v[q]<1] for q in boot},
                by_clip=per_clip)


def analyze(dst,root):
    receipt = (dst/'complete.json').read_bytes()
    done = parse(receipt)
    need(set(done['hashes']) == {'checks.json','timing.jsonl'}, 'receipt file list')
    pre = parse(recorded(dst/'checks.json',done['hashes']['checks.json']))
    if (dst/'build.json').exists():
        initial = dict(pre, probes={}, measured={})
        initial.pop('ready')
        need(proof(parse((dst/'build.json').read_bytes())) == proof(initial),'build receipt')
    start,ready,end = map(datetime.fromisoformat,(pre['start'],pre['ready'],done['end']))
    need(start<=ready<=end,'timestamp order')
    paired,refs = verify_setup(root,pre)
    rows = rows_for(recorded(dst/'timing.jsonl',done['hashes']['timing.jsonl']),paired,refs)
    need(len(rows)==done['processes']==126*(2*len(paired)+2),'process count')
    sizes = {k:v['size'] for k,v in pre['builds'].items()}
    arms = {t:arm(rows,t,pre['inputs']) for t in sorted({k[2] for k in rows})}
    ratios = {t+'A/'+t+'B':compare(rows,t+'A',t+'B',True) for t in paired}
    for left in arms:
        for right in ('c','node'):
            if left not in ('c','node'):
                ratios[left+'/'+right] = compare(rows,left,right,False)
    native = ratios['nativeA/nativeB']
    m = native['median']
    gates = dict(p50_gt_1_05=m['p50']>1.05,lower_gt_1=native['ci95']['p50'][0]>1,
                 both_orders_gt_1=min(m['AB'],m['BA'])>1,p95_ge_1=m['p95']>=1)
    return dict(processes=len(rows),retained=len(arms)*17*6*12,seconds=(end-ready).total_seconds(),
                complete_sha256=digest(receipt),seed=SEED,source_count=len(CLIPS),source_bootstrap_draws=10000,
                ratio_direction='left time / right time; >1 favors right',
                untimed_backends=[t for t in TARGETS if t not in paired],
                identical_artifacts=pre['identical_artifacts'],artifact_bytes=sizes,
                oracle_records_match=True,timing_criteria=gates,timing_pass=all(gates.values()),
                safety='external evidence required',arms=arms,ratios=ratios)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--save',type=Path)
    action.add_argument('--verify',type=Path)
    args = parser.parse_args()
    result = analyze(args.directory,args.root)
    if args.save:
        with args.save.open('x',encoding='utf8',newline='\n') as fp:
            json.dump(result,fp,indent=2,allow_nan=False)
            fp.write('\n')
    if args.verify:
        need(proof(result)==proof(parse(args.verify.read_bytes())),'saved summary differs')
    print(result['processes'],'processes,',result['retained'],'retained calls')
    print('Native timing criteria',result['timing_criteria'],'safety',result['safety'])
    print('Untimed identical backends',result['untimed_backends'])
    print('arm, us p50/p95, MiB/s p05/p50/p95, cold ms p50/p95, warm peak bytes, file bytes')
    def fmt(d, fields=('p50','p95')):
        return '/'.join(f'{d[k]:.3f}' for k in fields)
    for name,a in result['arms'].items():
        values = a['source_medians']
        print(name, fmt(values['us']), fmt(values['MiB_s'],('p05','p50','p95')),
              fmt(a['cold']['wall_ms']), a['max_warm_peak_bytes'], result['artifact_bytes'][name])
    for key,row in result['ratios'].items():
        print(key,row['median'],'95% p50 interval',row['ci95']['p50'], 'right faster',row['right_faster'])
        if 'AB' in row['median']:
            print('B regressions',row['right_slower'])
