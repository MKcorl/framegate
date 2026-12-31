"""Hash all D29 originals and prepare 320x180 gray inputs and independent integer labels."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess as sp

HERE=Path(__file__).resolve().parent
P=320*180
LIMIT=2330
OPTIONS=['-v','error','-nostdin','-xerror','-threads:v','1','-filter_threads','1',
         '-protocol_whitelist','file,pipe','-format_whitelist','matroska','-noautorotate','-i']
SCALE=['-map','0:v:0','-vf','scale=320:180:flags=area,format=gray','-fps_mode','passthrough',
       '-frames:v',str(LIMIT+1),'-f','rawvideo','-pix_fmt','gray','-']


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def sha(raw):
    return sha256(raw).hexdigest()


def save(p,obj):
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(obj,f,indent=2,sort_keys=True,allow_nan=False)
        f.write('\n')


def oracle(data):
    import numpy as np
    n,rest=divmod(len(data),P)
    need(not rest and 3<=n<=LIMIT,'frame count')
    frames=np.frombuffer(data,np.uint8).reshape(n,P)
    first=frames[0].astype(np.int16)
    curve=np.concatenate([np.abs(frames[i:i+min(16,n-i)]-first).sum(axis=1,dtype=np.int64)
                          for i in range(1,n,16)])
    levels=np.sort(curve)
    # Zero-based frames. The first comparison is at index 1.
    edges=np.flatnonzero(np.diff(np.r_[False,curve>=367200,False].astype(np.int8)))
    starts=edges[::2]+1
    lengths=edges[1::2]-edges[::2]
    pick=int(lengths.argmax()) if len(lengths) else None
    return [int(levels[-1]),int(levels[-2]),int(curve[-1]),
            0 if pick is None else int(lengths[pick]),0 if pick is None else int(starts[pick])]


def original(root):
    meta=json.loads((root/'bench/loops/manifest.json').read_bytes())
    need(len(meta['sources'])==29 and meta['license'].endswith('/zero/1.0/'),'expected D29')
    return meta['sources']


def run(root,media,out):
    import numpy as np
    sources=original(root)
    out.mkdir()
    info={}
    for name,s in sorted(sources.items()):
        clip=media/name
        need(clip.is_file() and not clip.is_symlink() and clip.stat().st_size==s['bytes']
             and sha(clip.read_bytes())==s['sha256'],'recording digest '+name)
        raw=sp.check_output(['ffmpeg',*OPTIONS,clip,*SCALE],timeout=120)
        fields=oracle(raw)
        key=clip.stem
        (out/(key+'.gray')).write_bytes(raw)
        info[key]=dict(source=s['sha256'],gray=sha(raw),frames=len(raw)//P,result=fields)
        print(key,len(raw)//P,flush=True)
    save(out/'inputs.json',dict(ffmpeg=sp.check_output(['ffmpeg','-version']).decode(
        'utf8','replace').splitlines()[0],numpy=np.__version__,options=OPTIONS+['INPUT']+SCALE,clips=info))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('media',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--root',type=Path,default=HERE.parents[1])
    a=p.parse_args()
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    run(a.root,a.media,a.out)
