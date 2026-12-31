"""Run a standalone binary outside the repository, including offline tests with an isolated PATH."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check(exe, root):
    tools = root / 'tools'
    tools.mkdir()
    # Only the containing directories are needed for dynamic libraries.
    paths = set()
    for tool in ('ffmpeg', 'ffprobe'):
        paths.add(str(Path(shutil.which(tool)).resolve().parent))
    env = dict(os.environ, PATH=os.pathsep.join(sorted(paths)))
    binary = tools / exe.name
    shutil.copy2(exe, binary)

    def run(*args, code=0, offline=False):
        opts = dict(env, PATH=str(tools)) if offline else env
        p = subprocess.run([binary, *args], cwd=root, stdin=subprocess.DEVNULL,
                           capture_output=True, env=opts, timeout=100)
        if p.returncode != code:
            raise AssertionError((p.returncode, code, p.stderr[:300], p.stdout[:300]))
        return p.stdout

    def read(file):
        return [json.loads(row) for row in file.read_bytes().splitlines()]

    run('--help', offline=True)
    run('--demo')
    demo, = root.glob('FrameGate-demo-*')
    result = demo / 'output'
    proof = result / 'evidence.jsonl'
    assert not list(demo.rglob('*inputs.local.jsonl'))
    assert [r['passed'] for r in read(result/'results.jsonl')] == [True, False, False]
    assert len(run('--replay', proof, offline=True).splitlines()) == 3
    # Always read the CLI's actual bytes. The summary must also work off PATH.
    summary = root / 'guard.jsonl'
    for mode in ('--guard-seam', '--guard-motion'):
        # The library's disabled seam direction cannot be written in guard mode.
        assert not run(mode, 'vertical-ad-1080p', demo/'loop.mp4', code=1)
        raw = run(mode, demo/'demo.json', demo/'loop.mp4', demo/'still.mp4', code=2)
        passed, failed = raw.splitlines()
        summary.write_bytes(passed)
        assert json.loads(run('--summarize-guard', summary, offline=True))['allow'] == 1
        summary.write_bytes(passed + b'\r\n' + failed)
        assert json.loads(run('--summarize-guard', summary, code=2, offline=True)) == dict(
            total=2, allow=1, review=0, reject=1, restored=0, errors=0, unassessed=0)
        for bad in (b'', raw+b'\n', raw+b'{', raw+b'\xff', b'{"strict":true,'+passed[1:],
                    proof.read_bytes(), b' '*12000001):
            summary.write_bytes(bad)
            assert not run('--summarize-guard', summary, code=1, offline=True)
    run('kv-loop-1080p', demo / 'loop.mp4', code=2, offline=True)
    src = root / 'files'
    src.mkdir()
    for name in ['z.mp4', 'a & 100%.mp4']:
        shutil.copyfile(demo / 'loop.mp4', src / name)
    other = root / 'more'
    other.mkdir()
    shutil.copyfile(demo / 'still.mp4', other / 'z.mp4')
    empty = root / 'empty'
    empty.mkdir()
    run('kv-loop-1080p', empty, code=1)
    try:
        (src / 'link.mp4').symlink_to(other / 'z.mp4')
    except OSError:
        if os.name != 'nt':
            raise
        print('Symlink check skipped (Windows account lacks permission).')
    # A rejected setup must leave the existing file intact and no report tree.
    existing = proof.read_bytes()
    dest = root / 'new'
    run('--out', dest, '--manifest', '--evidence', proof, demo/'demo.json', src, code=1)
    assert not dest.exists() and proof.read_bytes() == existing
    run('--out', dest, '--evidence', empty/'missing'/'proof', demo/'demo.json', src, code=1)
    assert not dest.exists()
    run('--out', dest, '--evidence', dest/'report.txt', demo/'demo.json', src, code=1)
    assert not dest.exists()
    run('--manifest', demo/'demo.json', src, code=1)
    # A legal contract can be too large for an evidence record. It still
    # works in direct typed mode without exporting the sampled pixels.
    large = root / 'large.JSON'
    large.write_text(json.dumps(dict(json.loads((demo/'demo.json').read_bytes()),
                                     comment='q'*1989990)))
    args = ['--jsonl', '--scan-motion', large, demo/'loop.mp4']
    assert json.loads(run(*args))['passed']
    failed = run('--evidence', root/'large-proof', *args, code=2)
    assert json.loads(failed)['findings'][0]['code'] == 'collector.error'
    # Exercise real directory expansion. Shorter names sort later here.
    output = root / '中文 report'
    params = ['--out', output, '--manifest', '--evidence', output/'proof.jsonl', demo/'demo.json', src, other]
    text = run(*params, code=2)
    assert text == (output/'report.txt').read_bytes()
    rows = read(output/'results.jsonl')
    assert [r['file'] for r in rows] == ['a & 100%.mp4', 'z.mp4', 'z.mp4']
    assert [r['passed'] for r in rows] == [True, True, False]
    assert not (output/'inputs.local.jsonl').exists()
    assert not list(root.rglob('*.partial-*'))
    manifest = read(Path(str(output)+'.inputs.local.jsonl'))
    assert [r['index'] for r in manifest] == [1, 2, 3]
    assert Path(manifest[1]['file']).samefile(src/'z.mp4')
    assert Path(manifest[2]['file']).samefile(other/'z.mp4')
    run(*params, code=1)
    assert (output/'report.txt').read_bytes() == text
    run('--quick', '--scan-motion', demo/'demo.json', src, code=1)
    run('--out', root/'empty', '--jsonl', demo/'demo.json', src, code=1)
    # Scan a single-frame flash and a 40 s loop, then overflow the raw limit.
    flash = root / 'flash.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                    "color=black:s=160x90:r=30:d=1,drawbox=color=white:t=fill:enable='eq(n,1)'",
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', flash], check=True, timeout=30)
    profile = root / 'wide.json'
    spec = json.loads((demo/'demo.json').read_bytes())
    profile.write_text(json.dumps(dict(spec, duration_max=100, max_bytes=20000000)))
    clips = []
    for count in [40, 80]:
        clip = root / f'{count}.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-stream_loop', str(count-1), '-i',
                        demo/'loop.mp4', '-c', 'copy', clip], check=True, timeout=30)
        clips.append(clip)
    raw = run('--jsonl', '--scan-motion', profile, flash, *clips, src/'z.mp4', code=2)
    a, b, c, d = map(json.loads, raw.splitlines())
    assert not a['passed'] and any(f['code']=='frame.isolated' for f in a['findings'])
    assert b['passed'] and b['scan']['count'] == 1200
    assert not c['passed'] and c['findings'][0]['code'] == 'collector.error'
    assert '33554432' in c['findings'][0]['detail'] and d['passed']

    # Corruption, order, line boundaries, and stale decisions with a new digest.
    one, two, three = proof.read_bytes().splitlines()
    probe = root / 'offline.jsonl'
    probe.write_bytes(one + b'\r\n' + two + b'\r\n' + three)
    assert len(run('--replay', probe, offline=True).splitlines()) == 3
    record = one.rsplit(b',"digest":', 1)[0].replace(b'"passed":true', b'"passed":false')
    digest = hashlib.sha256(record + b'}').hexdigest().encode()
    stale = record + b',"digest":"' + digest + b'"}'
    assert json.loads(stale)['report']['passed'] is False
    for invalid in [b'', one+b'\n'+one, two+b'\n'+one, three[:-2], b'\xff',
                    b' '*12000001, stale, b'{"version":1,'+one[1:]]:
        probe.write_bytes(invalid)
        run('--replay', probe, code=2, offline=True)
    print('Demo, setup cleanup, private manifest, large contract, directory order, frame limits, offline replay and negative controls passed.')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='framegate-native-') as tmp:
        check(Path(sys.argv[1]).resolve(), Path(tmp))
