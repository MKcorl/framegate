"""Supply CC0 Commons original as argv[1]. No downloads, paths or media exported."""
from pathlib import Path
import hashlib, json, platform, statistics, subprocess, sys, time
import numpy as np

root = Path(__file__).resolve().parents[1]
clip = Path(sys.argv[1]).resolve()
sha = hashlib.sha256(clip.read_bytes()).hexdigest()
if sha != 'a69f514d6adf9e2ffb5e170c7fe1325a3cb48b48826e8e2d3a81030bbff6f0fb':
    raise SystemExit('Expected original CC Logo Loop animation.webm')

def output(*args):
    return subprocess.check_output(args, timeout=180)

probe = json.loads(output('ffprobe','-v','error','-show_entries',
    'stream=codec_type,width,height,pix_fmt,codec_name,avg_frame_rate:format=duration,size',
    '-of','json',clip))
stream, = probe['streams']
assert stream == dict(codec_type='video',width=1920,height=1080,pix_fmt='yuv420p',
                      codec_name='vp9',avg_frame_rate='30/1')
assert 9.95 <= float(probe['format']['duration']) <= 10.05
assert int(probe['format']['size']) <= 10000000
refs = {}
for w,h in [(160,90),(256,144)]:
    raw = output('ffmpeg','-v','error','-xerror','-i',clip,'-vf',
        f'scale={w}:{h}:flags=area,format=gray','-fps_mode','passthrough','-f','rawvideo','-')
    a = np.frombuffer(raw,np.uint8).reshape(-1,w*h).astype(np.int16)
    d = np.abs(a-a[0]).mean(axis=1)/255
    refs[w] = dict(count=len(a),peak=float(d.max()),seam=float(d[-1]),
                   peak_index=int(d.argmax()),five=float(d[np.linspace(0,len(d)-1,5,dtype=int)].max()))
    assert d.max() >= .05 and d[-1] > .015

times = {'quick':[], 'scan':[]}
reports = {}
for k in range(11):
    for mode in (['scan','quick'] if k%2 else ['quick','scan']):
        args = ['node',root/'scripts/preflight.mjs','--jsonl']
        if mode=='scan':
            args.append('--scan-motion')
        # Repeat one file twice to hold work constant. This is still one label.
        start = time.perf_counter_ns()
        r = subprocess.run([*args,root/'examples/cc-loop.json',clip,clip],capture_output=True,timeout=180)
        ms = (time.perf_counter_ns()-start)/1e6
        rows = list(map(json.loads,r.stdout.splitlines()))
        assert r.returncode==2 and len(rows)==2 and rows[0]==rows[1],r.stderr
        row = rows[0]
        assert [f['code'] for f in row['findings'] if f['level']=='error']==['frame.seam'],row
        if mode=='scan':
            assert row['scan']['count']==len(a)
            assert abs(row['motion_delta']-refs[160]['peak']) < 1e-12
            assert abs(row['seam_delta']-refs[160]['seam']) < 1e-12
        if k:
            times[mode].append(ms)
        reports[mode] = {key:row[key] for key in ['passed','motion_delta','seam_delta']}
stats = {}
for mode,t in times.items():
    stats[mode] = dict(ms=t,p50_ms=statistics.median(t),
        p95_ms=float(np.percentile(t,95,method='inverted_cdf')),files_per_sec=2000/statistics.median(t))
print(json.dumps(dict(sha256=sha,probe=probe,reference=refs,reports=reports,
    two_file_batches=stats,node=output('node','-v').decode().strip(),
    ffmpeg=output('ffmpeg','-version').decode().splitlines()[0],
    os=platform.platform(),numpy=np.__version__,python=platform.python_version()),indent=2))
