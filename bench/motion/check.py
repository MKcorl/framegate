"""Untimed preflight: compare every result with independently sorted and grouped SAD values."""
from pathlib import Path
import json
import sys
import subprocess as sp
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import HERE,P,need,oracle,original,sha,save
from build import setup,commands,snapshot


def controls():
    z=bytes(P)
    def level(x):
        a,b=divmod(x,255)
        return bytes([255])*a + (bytes([b])+bytes(P-a-1) if a<P else b'')
    full=14688000
    cases={'still':[0,0],'tie_start':[367200,367201,367199,367200,367200],
           'below':[367199,367199,0],'single_last':[0,0,367200],
           'whole':[full,full,full],'later':[367201,0,full,full,367200,0]}
    for key,levels in cases.items():
        yield key,z+b''.join(map(level,levels))
    yield 'last_byte',z*2+z[:-1]+b'\xff'


def check_one(cmds,path,expected):
    for name,cmd in cmds.items():
        got=json.loads(sp.check_output([*cmd,'check',path.name],cwd=path.parent,timeout=120))
        need(got==expected and all(type(x) is int for x in got),name+' '+path.name)


def check(root,work,cache):
    setup()
    meta=json.loads((work/'build.json').read_bytes())
    need(meta['sources']=={f:sha(d) for f,d in snapshot(root).items()},'rebuild required')
    cmds=commands(work,meta)
    info=json.loads((cache/'inputs.json').read_bytes())
    clips=info['clips']
    sources=original(root)
    need(set(k+'.webm' for k in clips)==set(sources),'missing media')
    ref=json.loads((root/'bench/loops/results/oracle.json').read_bytes())
    cases={}
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        for key,raw in controls():
            file=Path(tmp)/(key+'.gray')
            file.write_bytes(raw)
            expected=oracle(raw)
            check_one(cmds,file,expected)
            cases[key]=expected
    print('synthetic controls',cases,flush=True)
    for key,item in sorted(clips.items()):
        f=cache/(key+'.gray')
        raw=f.read_bytes()
        need(len(raw)==item['frames']*P and sha(raw)==item['gray'] and
             sources[key+'.webm']['sha256']==item['source'],key+' digest')
        need(oracle(raw)==item['result'],'oracle')
        old=ref[key+'.webm']
        need(old['frame_count']==item['frames'] and old['sha256']==item['source'],'historical input')
        series=[round(x*P*255) for x in old['reference320']['mad']][1:]
        # A second reference reconstructs historical SADs from stored 320x180 labels.
        ranked=sorted(series,reverse=True)
        best=first=run=0
        for i,n in enumerate(series,1):
            run=run+1 if n*40>=14688000 else 0
            if run>best:
                first,best=i-run+1,run
        need([*ranked[:2],series[-1],best,first]==item['result'],'historical scores '+key)
        check_one(cmds,f,item['result'])
        print(key,'exact',len(cmds),flush=True)
    commands(work,meta)
    save(work/'checked.json',dict(build=meta,inputs=info,synthetic=cases,
         exact_outputs=len(cmds)*(len(cases)+len(clips))))


if __name__=='__main__':
    check(*(Path(x).resolve() for x in sys.argv[1:4]))
