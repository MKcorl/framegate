"""Known temporal edits of 17 first frames, with a separate lossless CLI round trip."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess as sp
import tempfile

import numpy as np

PIXELS = 14400
SCALE = PIXELS * 255
# Frame numbers are zero-based. Each mark shifts a vertical region by exactly
# 80 levels, choosing the sign per pixel to avoid clipping. 1/4 gives 7.84%.
# Passing controls require motion on at least two frames and matching endpoints.
RECIPES = {
    'hold': ([], 40, False, 'frame.motion'),
    'flash': ([29], 40, False, 'frame.isolated'),
    'brief': ([7,8,9], 40, True, None),
    'long': (list(range(15,42)), 40, True, None),
    'cut': (list(range(30,60)), 40, False, 'frame.seam'),
    'local': (list(range(15,42)), 8, False, 'frame.motion'),
    'two': ([7,8], 40, True, None),
}
PROFILE = dict(name='lossless-controls',width=160,height=90,fps=30,duration_min=1.98,
               duration_max=2.02,max_bytes=10_000_000,video_codec='ffv1',pixel_format='gray',
               audio_policy='forbid',motion_min=.05,seam_max=.015)
FIVE = [0,14,29,44,59]


def need(ok, message):
    if not ok:
        raise ValueError(message)


def render(first, marks, width):
    x = np.frombuffer(first, dtype=np.uint8).reshape(90,160)
    y = np.repeat(x[None, :, :], 60, axis=0)
    patch = x[:, :width].astype(np.int16)
    y[marks, :, :width] = np.where(patch < 128, patch + 80, patch - 80)
    return y.tobytes()


def export(raw, path):
    sp.run(['ffmpeg','-nostdin','-n','-v','error','-f','rawvideo','-pix_fmt','gray',
            '-s','160x90','-r','30','-i','pipe:0','-c:v','ffv1','-level','3','-threads','1',
            '-pix_fmt','gray',path],input=raw,timeout=60,check=True)
    decoded = sp.check_output(['ffmpeg','-v','error','-xerror','-threads','1','-i',path,'-map','0:v:0',
                               '-vf','scale=160:90:flags=area,format=gray','-fps_mode','passthrough',
                               '-f','rawvideo','-pix_fmt','gray','pipe:1'],timeout=60)
    need(raw == decoded, 'Lossless round trip failed')


def matrix(rows, key):
    pos = [c for c in rows if c['expected']]
    neg = [c for c in rows if not c['expected']]
    return dict(expected_pass=len(pos),expected_reject=len(neg),
                false_accept=sum(c[key] for c in neg),false_reject=sum(not c[key] for c in pos))


def run(exe, source, folder, smoke):
    ids = json.loads((source/'inputs.json').read_bytes())
    need(len(ids)==17, 'Incomplete input set')
    media = folder/'media'
    media.mkdir()
    profile = folder/'edits.json'
    profile.write_text(json.dumps(PROFILE),encoding='utf8')
    expect = {}
    for key, meta in sorted(ids.items()):
        data = (source/'raw'/(key+'.gray')).read_bytes()
        need(hashlib.sha256(data).hexdigest()==meta['sha256'],key)
        for kind,(marks,width,label,code) in RECIPES.items():
            name = key+'-'+kind+'.mkv'
            raw = render(data[:PIXELS], marks, width)
            export(raw,media/name)
            peaks = [80*90*width if i in marks else 0 for i in range(60)]
            counts = sum(v*100>=5*SCALE for v in peaks)
            closed = peaks[-1]*1000<=15*SCALE
            expect[name] = dict(id=key,recipe=kind,expected=label,error=code,
                                five=closed and any(peaks[i]*100>=5*SCALE for i in FIVE),
                                peak=closed and counts>=1,two=closed and counts>=2,
                                raw_sha256=hashlib.sha256(raw).hexdigest())
        if smoke:
            break
    out = sp.run([exe,'--strict-decode','--scan-motion','--jsonl',profile,media],
                 capture_output=True, timeout=600)
    need(out.returncode==2, f'Unexpected exit {out.returncode}')
    reports = [json.loads(line) for line in out.stdout.splitlines()]
    need([r['file'] for r in reports]==sorted(expect), 'Missing output or order')
    for report in reports:
        entry = expect[report['file']]
        errors = [f['code'] for f in report['findings'] if f['level']=='error']
        need(errors == ([entry['error']] if entry['error'] else []), (report['file'],errors))
        need(report['passed'] is entry['expected'] is entry['two'] and
             report['scan']['count']==60,report['file'])
        entry.update(cli=report['passed'],motion=report['motion_delta'],
                     seam=report['seam_delta'],second=report['scan']['second_delta'])
    return dict(profile=PROFILE, cases=expect, summary={
        k:matrix(expect.values(),k) for k in ('five','peak','two','cli')})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('exe',type=Path)
    p.add_argument('prepared',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--smoke',action='store_true')
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as d:
        result=run(args.exe.resolve(),args.prepared,Path(d),args.smoke)
    print(result['summary'])
    with args.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write('\n')
