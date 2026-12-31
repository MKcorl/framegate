"""Reconstruct the serial schedule, check the archive and summarize all arm pairs."""
import argparse
from datetime import datetime
from itertools import combinations
import json
import math
from pathlib import Path
import random
import re
from statistics import median
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build import ARMS,MB,SOURCES,snapshot
from prepare import HERE,P,OPTIONS,SCALE,original,need,sha,save
from time_motion import COLD,SEED,schedule,scripts,verify

CONTROLS={
    'still':[0,0,0,0,0], 'below':[367199,367199,0,0,0],
    'tie_start':[367201,367200,367200,2,1], 'last_byte':[255,0,255,0,0],
    'single_last':[367200,0,367200,1,3], 'whole':[14688000]*3+[3,1],
    'later':[14688000,14688000,0,3,3]
}


def historical(series):
    need(series[0]==0,'anchor')
    values=[round(x*P*255) for x in series[1:]]
    need(all(0<=x<=P*255 for x in values),'SAD range')
    first=best=run=0
    for index,value in enumerate(values,1):
        run=run+1 if value*40>=14688000 else 0
        if run>best:
            best,first=run,index-run+1
    return sorted(values,reverse=True)[:2]+[values[-1],best,first]


def check_data(root,meta,strict):
    need(meta['seed']==SEED and meta['synthetic']==CONTROLS and meta['exact_outputs']==360,
         'unexpected preflight')
    need(meta['scripts']==scripts(root),'runner, manifest or oracle changed')
    archived=meta['build']['sources']
    here={k:sha(d) for k,d in snapshot(root).items()}
    delta=[k for k in here if archived.get(k)!=here[k]]
    need(set(archived)==set(here) and set(delta)<=set(SOURCES),'worker source mismatch')
    if delta:
        need(not strict,'library drift '+str(delta))
        print('Library changed since capture. Use the measured revision to rebuild:',*delta)
    arms=meta['build']['arms']
    need(set(ARMS)==set(arms),'backends')
    for t,a in arms.items():
        need(a['bytes']>0 and re.fullmatch('[a-f0-9]{64}',a['sha256']),'artifact')
        if t in MB:
            need('--release' in a['build'] and t in a['build'],'MoonBit target')
            if t=='native':
                need({'/O2','/MT'}<=set(a['flags']),'native flags')
        elif t.startswith('node-'):
            need(a['build']==['node','reference.mjs',t.split('-')[1]] and
                 a['sha256']==archived['reference.mjs'],'Node invocation')
        else:
            simd=t.startswith('sse2-')
            flags={'/O2','/MT','/DSIMD='+str(int(simd)),'/DTRACE='+str(int(t.endswith('-trace')))}
            need(flags<=set(a['build']) and (not simd or a['psadbw']>0),'C flags')
    inputs=meta['inputs']
    need(inputs['options']==OPTIONS+['INPUT']+SCALE,'decode plan')
    originals=original(root)
    oracle=json.loads((root/'bench/loops/results/oracle.json').read_bytes())
    need({k+'.webm' for k in inputs['clips']}==set(originals),'coverage')
    for k,c in inputs['clips'].items():
        source=k+'.webm'
        series=oracle[source]['reference320']['mad']
        need(originals[source]['sha256']==c['source']==oracle[source]['sha256'] and
             re.fullmatch('[a-f0-9]{64}',c['gray']) and
             3<=len(series)==c['frames']==oracle[source]['frame_count']<=2330 and
             historical(series)==c['result'],'independent historical comparison '+k)


def read(root,out,strict):
    files=[out/f for f in ('checks.json','timing.jsonl')]
    end=json.loads((out/'complete.json').read_bytes())
    need(end['sha256']=={f.name:sha(f.read_bytes()) for f in files},'receipt digest')
    meta=json.loads(files[0].read_bytes())
    check_data(root,meta,strict)
    clips=meta['inputs']['clips']
    rows={}
    for n,(line,job) in enumerate(zip(files[1].read_bytes().splitlines(),schedule(clips),strict=True)):
        r=json.loads(line)
        need((r['block'],r['key'],r['target'])==job and job not in rows,'schedule')
        verify(r,clips)
        r['index']=n
        rows[job]=r
    need(end['count']==len(rows)==700,'process count')
    seconds=(datetime.fromisoformat(end['ended'])-datetime.fromisoformat(meta['started'])).total_seconds()
    need(seconds>0 and sum(r['wall_ms'] for r in rows.values())<=1000*seconds,'wall budget')
    return meta,rows,seconds


def rank(xs,p):
    return sorted(xs)[math.ceil(len(xs)*p)-1]


def quant(xs):
    return dict(p05=rank(xs,.05),p50=median(xs),p95=rank(xs,.95))


def typical(clips):
    return {unit:{q:median([row[unit][q] for row in clips.values()]) for q in ('p05','p50','p95')}
            for unit in ('us','MiB_s')}


def by_target(meta,rows,t):
    clips={}
    rss=[]
    walls=[]
    cold=[r for (_,k,name),r in rows.items() if k in COLD and t==name]
    for k,item in sorted(meta['inputs']['clips'].items()):
        workers=[rows[b,k,t] for b in range(2)]
        rss.extend(r['peak_bytes'] for r in workers)
        walls.extend(r['wall_ms'] for r in workers)
        us=[v for r in workers for v in r['us'][6:]]
        size=item['frames']*P/1048576
        clips[k]=dict(us=quant(us),MiB_s=quant([size*1e6/v for v in us]))
    return dict(artifact_bytes=meta['build']['arms'][t]['bytes'],cold_ms=quant([r['wall_ms'] for r in cold]),
                cold_bytes=quant([r['peak_bytes'] for r in cold]),worker_ms=quant(walls),
                hot_bytes=quant(rss),max_hot_bytes=max(rss),typical=typical(clips),clips=clips)


def paired(rows,keys,a,b,q,draws):
    by_order={'AB':[],'BA':[]}
    effects={}
    for k in keys:
        ratios=[]
        for block in range(2):
            x,y=rows[block,k,a],rows[block,k,b]
            ratio=x['quant'][q]/y['quant'][q]
            ratios.append(ratio)
            by_order['AB' if x['index']<y['index'] else 'BA'].append(ratio)
        effects[k]=median(ratios)
    need(all(len(v)==29 for v in by_order.values()),'unbalanced')
    point=list(effects.values())
    boot=sorted(median([point[i] for i in draw]) for draw in draws)
    return dict(ratio=median(point),interval=[boot[249],boot[9749]],
                AB=median(by_order['AB']),BA=median(by_order['BA']),
                slower=[k for k,v in effects.items() if v>1],ties=point.count(1.0))


def calculate(meta,rows,seconds):
    keys=sorted(meta['inputs']['clips'])
    rng=random.Random(SEED)
    draws=[rng.choices(range(29),k=29) for _ in range(10000)]
    for r in rows.values():
        if r['us']:
            r['quant']=quant(r['us'][6:])
    arms={t:by_target(meta,rows,t) for t in ARMS}
    pairs={a+'/'+b:{q:paired(rows,keys,a,b,q,draws) for q in ('p50','p95')}
           for a,b in combinations(ARMS,2)}
    return dict(seconds=seconds,retained=sum(len(r['us'][6:]) for r in rows.values()),
                frames=sum(c['frames'] for c in meta['inputs']['clips'].values()),
                arms=arms,pairs=pairs)


def display(result):
    print('frames',result['frames'],'retained',result['retained'],'elapsed_s',result['seconds'])
    print('target p50_us p95_us p50_MiB/s cold_p50_ms peak_MiB artifact_B')
    for t,m in result['arms'].items():
        us=m['typical']['us']
        print(t,*(round(x,3) for x in [us['p50'],us['p95'],m['typical']['MiB_s']['p50'],
              m['cold_ms']['p50'],m['max_hot_bytes']/1048576,m['artifact_bytes']]))
    print('pair median_time_ratio low high losses_of_29')
    for pair,m in result['pairs'].items():
        v=m['p50']
        print(pair,*(round(x,4) for x in [v['ratio'],*v['interval']]),len(v['slower']))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path,nargs='?',default=HERE/'results')
    p.add_argument('--root',type=Path,default=HERE.parents[1])
    p.add_argument('--strict-source',action='store_true')
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    result=calculate(*read(a.root,a.data,a.strict_source))
    summary=a.data/'summary.json'
    if a.write:
        save(summary,result)
    need(result==json.loads(summary.read_bytes()),'different summary')
    display(result)

