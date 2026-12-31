"""Optional second oracle check on local cached planes. No measurement."""
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import P,need,sha


def audit(root,cache,receipt):
    import numpy as np
    historic=json.loads((root/'bench/loops/results/oracle.json').read_bytes())
    info=json.loads((cache/'inputs.json').read_bytes())
    need(info==json.loads((receipt/'checks.json').read_bytes())['inputs'],'cache provenance')
    clips=info['clips']
    need(len(clips)==29,'incomplete cache')
    total=0
    digit=hashlib.sha256()
    for key,clip in sorted(clips.items()):
        raw=(cache/(key+'.gray')).read_bytes()
        need(sha(raw)==clip['gray'],'gray digest')
        frames=np.frombuffer(raw,dtype=np.uint8).reshape(clip['frames'],P)
        anchor=frames[0].astype(np.int16)
        labels=historic[key+'.webm']['reference320']['mad']
        for frame,label in zip(frames,labels,strict=True):
            value=int(np.abs(frame-anchor).sum(dtype=np.int64))
            need(value==round(label*14688000),'historical plane mismatch '+key)
            digit.update(value.to_bytes(4,'little'))
            total+=1
    print('clips',len(clips),'planes',total,'SAD series SHA-256',digit.hexdigest())


if __name__=='__main__':
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    audit(*(Path(s) for s in sys.argv[1:4]))

