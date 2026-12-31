"""Offline replay of both captured runs. Python 3.12 standard library only."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import HERE,need,sha
from report import calculate,read
import assembly

FILES=['PROTOCOL.md','prepare.py','build.py','check.py','time_motion.py','report.py',
       'planes.py','runner.mbt.in','moon.pkg.in','reference.c','reference.mjs','verify.py',
       'assembly.py','assembly.json']
TRIALS=('result01','result02')
FILES+=[d+'/'+n for d in TRIALS for n in
        ('checks.json','timing.jsonl','complete.json','summary.json','progress.txt')]


def verify(root,strict):
    expected=''.join(sha((HERE/f).read_bytes())+'  '+f+'\n' for f in sorted(FILES))
    need((HERE/'SHA256SUMS').read_bytes()==expected.encode('utf8'),'archive changed, keep LF endings')
    first=None
    for trial in TRIALS:
        data=HERE/trial
        meta,rows,seconds=read(root,data,strict)
        assembly.check(json.loads((HERE/'assembly.json').read_bytes()),meta['build']['arms'])
        times=(data/'progress.txt').read_text(encoding='ascii').splitlines()
        jobs=list(rows)
        previous=datetime.fromisoformat(meta['started'])
        if first is None:
            first={k:v for k,v in meta.items() if k!='started'}
        else:
            need(first=={k:v for k,v in meta.items() if k!='started'},'changed setup')
            need(previous>ended,'overlap')
        need(len(times)==70,'group log')
        for i,line in enumerate(times,1):
            clock,n,key=line.split()
            stamp=datetime.fromisoformat(clock)
            need(stamp>=previous and int(n)==10*i and key==jobs[10*i-1][1],'group log order')
            previous=stamp
        ended=datetime.fromisoformat(json.loads((data/'complete.json').read_bytes())['ended'])
        need(ended>=previous,'end timestamp')
        summary=calculate(meta,rows,seconds)
        need(summary==json.loads((data/'summary.json').read_bytes()),'summary mismatch')
        print(trial,len(rows),'workers,',summary['retained'],'retained observations,',
              len(summary['pairs']),'pairs verified')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=HERE.parents[1])
    p.add_argument('--strict-source',action='store_true')
    a=p.parse_args()
    verify(a.root,a.strict_source)

