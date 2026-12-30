"""Post-hoc implementation probe. Never rewrites the product or primary timings."""
import argparse
import base64
import itertools
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_pair import HERE, ROOT, host, inspect, measure, need, oracle, setup, sha, sources
from verify_pair import interval

SEED = 135710
TARGETS = ('native', 'native-mask', 'js', 'js-mask', 'node', 'c')
OLD = """            total = total + (value - raw[base + x - pixels].to_int()).abs()
            tile_sum = tile_sum + (value - raw[x].to_int()).abs()"""
NEW = """            let step = value - raw[base + x - pixels].to_int()
            let step_mask = step >> 31
            let delta = value - raw[x].to_int()
            let delta_mask = delta >> 31
            total = total + ((step ^ step_mask) - step_mask)
            tile_sum = tile_sum + ((delta ^ delta_mask) - delta_mask)"""


def transform(raw):
    need(raw.count(OLD) == 1, 'expected one hot loop')
    return raw.replace(OLD, NEW)


def schedule(keys):
    rng = random.Random(SEED)
    for i in range(5):
        runs = list(itertools.product(sorted(keys),TARGETS))
        rng.shuffle(runs)
        for key,t in runs:
            yield i,key,t


def build(work):
    commands, original, cc = setup(work)
    paths = {t:commands[t] for t in TARGETS if t in commands}
    for t in ('native','js'):
        path = Path(commands[t][-1])
        saved = work / ('before'+path.suffix)
        saved.write_bytes(path.read_bytes())
        saved.chmod(path.stat().st_mode)
        paths[t] = [*commands[t][:-1],str(saved)]
    src = work/'temporal.mbt'
    src.write_bytes(transform(src.read_text(encoding='utf8')).encode())
    for t in ('native','js'):
        subprocess.run(['moon','build','--release','--target',t,'--deny-warn','-j','2'],cwd=work,check=True)
        paths[t+'-mask'] = commands[t]
        need(sha(Path(commands[t][-1]).read_bytes()) != original[t]['sha256'],'unchanged artifact')
    return paths, cc


def summary(index, runs):
    times = {}
    for key, row in zip(schedule(index),runs,strict=True):
        b,v,t,us = row
        need(key == (b,v,t) and len(us)==18 and
             all(type(n) in (float,int) and math.isfinite(n) and n>0 for n in us),'probe trial')
        times[key] = statistics.median(us[6:])
    result = {}
    for t in ('native','js'):
        for x in (t,'node','c'):
            ratios = [statistics.median(times[b,v,x]/times[b,v,t+'-mask'] for b in range(5))
                      for v in sorted(index)]
            result[x+'/'+t+'-mask'] = dict(median=round(statistics.median(ratios),5),
                wins=sum(x>1 for x in ratios),ci95=interval(ratios))
    return result


def fingerprint():
    return dict(sources=sources(), probe=sha(Path(__file__).read_bytes()),seed=SEED,
                modified=sha(transform((ROOT/'temporal.mbt').read_text(encoding='utf8')).encode()))


def run(folder,work):
    index=json.loads((folder/'inputs.json').read_bytes())
    need(index==json.loads((HERE/'results/inputs.json').read_bytes()),'expected locked inputs')
    meta=fingerprint()
    commands,cc=build(work)
    hashes={k:sha(Path(cmd[-1]).read_bytes()) for k,cmd in commands.items()}
    data, refs = {}, {}
    for key,case in index.items():
        path = data[key] = folder/'raw'/(key+'.gray')
        raw=path.read_bytes()
        need(sha(raw)==case['sha256'],key)
        refs[key]=oracle(raw)
        for cmd in commands.values():
            lines=subprocess.check_output([*cmd,'verify',path],timeout=90).splitlines()
            need(raw==b''.join(base64.b64decode(l,validate=True) for l in lines),'input mismatch')
    runs=[]
    for block,key,t in schedule(index):
        _,_,raw=measure([*commands[t],'fused',data[key]],work)
        runs.append([block,key,t,inspect(raw,refs[key])])
        if len(runs)%102==0:
            print(len(runs),'processes',flush=True)
    need(fingerprint()==meta,'source changed')
    return dict(meta=meta,host=host(),inputs=index,cc=cc,binaries=hashes,runs=runs,summary=summary(index,runs))


def verify(r):
    need(r['meta']==fingerprint() and r['inputs']==json.loads((HERE/'results/inputs.json').read_bytes()),
         'source or data protocol')
    need(set(r['binaries'])==set(TARGETS) and len(set(r['binaries'].values()))==6,'runner identities')
    need(summary(r['inputs'],r['runs'])==r['summary'],'summary')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('report',type=Path)
    ap.add_argument('--run',type=Path,help='prepared inputs. Omit to verify only')
    args=ap.parse_args()
    if args.run:
        with tempfile.TemporaryDirectory() as tmp, args.report.open('x',encoding='utf8',newline='\n') as f:
            r=run(args.run.resolve(),Path(tmp))
            json.dump(r,f,separators=(',',':'),allow_nan=False)
            f.write('\n')
    r=json.loads(args.report.read_bytes())
    verify(r)
    print(r['summary'])
