"""Opt-in serial worker schedule. Decode, compilation and oracle checks are separate."""
from contextlib import chdir
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import random
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build import ARMS,commands,setup,snapshot
from prepare import HERE,P,need,save,sha

SEED=2932018
COLD=['cold'+str(i) for i in range(6)]


def schedule(keys):
    rng=random.Random(SEED)
    jobs=sorted(keys)+COLD
    orders={k:rng.sample(ARMS,len(ARMS)) for k in jobs}
    for block in range(2):
        for k in rng.sample(jobs,len(jobs)):
            for t in orders[k][::-1] if block else orders[k]:
                yield block,k,t


def scripts(root):
    files={name:HERE/name for name in ('PROTOCOL.md','prepare.py','build.py','check.py','time_motion.py')}
    files.update({k:root/k for k in ('bench/run.py','bench/grid/trial.py','bench/grid/analysis.py',
                                    'bench/loops/manifest.json','bench/loops/results/oracle.json')})
    return {k:sha(f.read_bytes().replace(b'\r\n',b'\n')) for k,f in files.items()}


def verify(row,clips):
    k=row['key']
    wall=row['wall_ms']
    peak=row['peak_bytes']
    us=row['us']
    need(type(wall) in (float,int) and math.isfinite(wall) and wall>0,'wall')
    need(type(peak) is int and peak>0,'memory')
    need(len(us)==(0 if k in COLD else 18) and
         all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in us)
         and sum(us)<1000*wall,'duration '+k)
    expected=[0]*5 if k in COLD else clips[k]['result']
    need(row['result']==expected and all(type(v) is int for v in row['result']),'output '+k)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def trial(root,work,cache,out):
    setup()
    sys.path.insert(0,str(root/'bench'))
    sys.path.insert(0,str(root/'bench/grid'))
    from run import measure
    from trial import host
    data=json.loads((work/'checked.json').read_bytes())
    clips=data['inputs']['clips']
    need(len(clips)==29 and len(data['synthetic'])==7 and data['exact_outputs']==360,'preflight')
    data.update(host=host(),seed=SEED,scripts=scripts(root))
    def authenticate():
        need(data['scripts']==scripts(root),'scripts changed')
        need({k:sha(d) for k,d in snapshot(root).items()}==data['build']['sources'],'sources changed')
        for key,item in clips.items():
            raw=(cache/(key+'.gray')).read_bytes()
            need(sha(raw)==item['gray'] and len(raw)==P*item['frames'],key+' input changed')
        return commands(work,data['build'])
    cmds=authenticate()
    out.mkdir()
    rows=out/'timing.jsonl'
    checks=out/'checks.json'
    data['started']=timestamp()
    save(checks,data)
    with chdir(cache),rows.open('x',encoding='utf8',newline='\n') as stream:
        for i,(block,k,t) in enumerate(schedule(clips),1):
            mode='cold' if k in COLD else 'hot'
            wall,peak,lines=measure([*cmds[t],mode,k+'.gray'],work)
            need(len(lines)==(1 if k in COLD else 2),'worker stdout')
            row=dict(block=block,key=k,target=t,wall_ms=wall,peak_bytes=peak,
                     result=lines[0],us=[] if k in COLD else lines[1])
            verify(row,clips)
            print(json.dumps(row,separators=(',',':')),file=stream,flush=True)
            if i%10==0:
                print(timestamp(),i,k,flush=True)
    ended=timestamp()
    authenticate()
    need(i==700,'schedule length')
    save(out/'complete.json',dict(ended=ended,count=i,sha256={p.name:sha(p.read_bytes()) for p in (checks,rows)}))


if __name__=='__main__':
    need(len(sys.argv)==6 and sys.argv[-1]=='--time','ROOT BUILD CACHE OUTPUT --time')
    trial(*(Path(x).resolve() for x in sys.argv[1:5]))

