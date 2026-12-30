"""Matched 2 x 6 benchmark. Read only the gray inputs produced by holdout_prepare.py."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import platform
import random
import shutil
import subprocess as sp
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from run import measure, version

TARGETS = ('native', 'js', 'wasm', 'wasm-gc', 'node', 'c')
PATHS = ('split', 'fused')
SEED = 674821
LIB = ['moon.mod', 'moon.pkg', 'framegate.mbt', 'summary.mbt', 'scan.mbt', 'temporal.mbt']
FILES = ['runner.mbt.in', 'moon.pkg.in', 'reference.c', 'reference.mjs', 'run_pair.py']


def need(test, msg):
    if not test:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    return {str(f.relative_to(ROOT).as_posix()): sha(f.read_bytes()) for f in (
        *[ROOT / x for x in LIB], *[HERE / x for x in FILES], HERE.parent / 'run.py')}


def setup(work):
    dest = work / 'cmd' / 'runner'
    dest.mkdir(parents=True)
    for file in LIB:
        shutil.copyfile(ROOT / file, work / file)
    for src, name in [('runner.mbt.in', 'main.mbt'), ('moon.pkg.in', 'moon.pkg')]:
        shutil.copyfile(HERE / src, dest / name)
    for src in ('reference.c', 'reference.mjs'):
        shutil.copyfile(HERE / src, work / src)
    win = os.name == 'nt'
    exe = '.exe' if win else ''
    cc = (['cl', '/nologo', '/std:c11', '/O2', '/Fe:reference.exe', 'reference.c'] if win
          else ['cc', '-std=c11', '-O3', '-o', 'reference', 'reference.c'])
    sp.run(cc, cwd=work, check=True)
    commands = {'c': [str(work / ('reference' + exe))], 'node': ['node', str(work / 'reference.mjs')]}
    for t in TARGETS[:4]:
        sp.run(['moon', 'build', '--target', t, '--release', '--deny-warn', '-j', '2'], cwd=work, check=True)
        out = work / '_build' / t / 'release' / 'build' / 'cmd' / 'runner'
        if t == 'native':
            commands[t] = [str(out / ('runner' + exe))]
        elif t == 'js':
            commands[t] = ['node', str(out / 'runner.js')]
        else:
            commands[t] = ['moonrun', str(out / 'runner.wasm')]
    info = {k: dict(bytes=Path(cmd[-1]).stat().st_size, sha256=sha(Path(cmd[-1]).read_bytes()))
            for k, cmd in commands.items()}
    return commands, info, cc


def oracle(data):
    # Separate, vectorized reference. Widen bytes before taking differences.
    n = len(data) // 14400
    frames = np.frombuffer(data, np.uint8).reshape(n, 90, 160).astype(np.int16)
    steps = np.abs(np.diff(frames, axis=0)).sum(axis=(1, 2), dtype=np.int64)
    d = np.abs(frames - frames[:1])
    total = d.sum(axis=(1, 2), dtype=np.int64)
    peak = int(total[1:-1].argmax()) + 1
    tile = int(d.reshape(n, 5, 18, 8, 20).sum(axis=(2, 4), dtype=np.int64).max())
    starts = np.r_[0, np.flatnonzero(steps) + 1, n]
    runs = np.diff(starts)
    w = dict(count=n, interior_index=peak, longest_hold=int(runs.max()),
             hold_start=int(starts[runs.argmax()]), frames=frames[[0, peak, -1]].reshape(3, -1).tolist())
    denom = 14400 * 255
    s = dict(steps=n-1, active_steps=int((steps * 1000 > denom).sum()),
             step_p90=int(np.sort(steps)[math.ceil(0.9 * (n-1))-1]) / denom,
             peak_tile=tile / (360 * 255), second_delta=int(np.sort(total)[-2]) / denom)
    return w, s


def schedule(keys, blocks):
    rng = random.Random(SEED)
    for b in range(blocks):
        runs = list(itertools.product(sorted(keys), PATHS, TARGETS))
        for j in range(20*b//blocks, 20*(b+1)//blocks):
            runs.extend([(f'start{j:02}', 'cold', t) for t in TARGETS])
        rng.shuffle(runs)
        yield from ((b, *r) for r in runs)


def inspect(raw, expected):
    w, s, us = raw
    ref, stats = expected
    need(w == ref and list(sorted(s)) == list(sorted(stats)), 'witness or schema mismatch')
    need(all(type(w[f]) is int for f in w if f != 'frames') and
         all(type(px) is int for plane in w['frames'] for px in plane), 'non-integer witness')
    need(all(type(s[k]) in (float, int) and math.isclose(s[k], value, rel_tol=0, abs_tol=1e-12)
             for k, value in stats.items()), 'temporal mismatch')
    need(len(us) == 18 and all(math.isfinite(x) and x > 0 for x in us), 'timing mismatch')
    return us


def host():
    cpu = platform.processor()
    if os.name == 'nt':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
            cpu = winreg.QueryValueEx(k, 'ProcessorNameString')[0]
    compiler = sp.run(['cl'] if os.name == 'nt' else ['cc', '--version'],
                      stdout=sp.PIPE, stderr=sp.STDOUT).stdout.decode('utf8', 'replace')
    return dict(os=platform.platform(), cpu=cpu, logical=os.cpu_count(), python=platform.python_version(),
                numpy=np.__version__, compiler=compiler.splitlines()[0], node=version(['node', '-v']),
                moon=version(['moon', 'version']), moonc=version(['moonc', '-v']),
                moonrun=version(['moonrun', '--version']), ffmpeg=version(['ffmpeg', '-version']))


def execute(folder, work, fp, blocks, smoke):
    index = json.loads((folder / 'inputs.json').read_bytes())
    need(set(index) == {f'v{i:02}' for i in range(1, 18)}, 'missing input')
    spec = json.loads((ROOT / 'examples/holdout.json').read_bytes())['sources']
    need(sorted(x['file'] for x in index.values()) == sorted(spec), 'source roster')
    if smoke:
        index = {k:index[k] for k in ('v05','v01')}
    commands, builds, cc = setup(work)
    refs = {}
    for key, entry in index.items():
        path = folder / 'raw' / (key+'.gray')
        data = path.read_bytes()
        need(len(data) == entry['frames']*14400 and sha(data) == entry['sha256'], 'raw input hash')
        refs[key] = oracle(data)
        for name in TARGETS:
            dumped = sp.check_output([*commands[name], 'verify', path], timeout=120).splitlines()
            need(len(dumped) == entry['frames'] and
                 b''.join(base64.b64decode(x, validate=True) for x in dumped) == data, name+' input')
        print(key, 'six byte matches', flush=True)
    def save(obj):
        fp.write(json.dumps(obj, separators=(',', ':'), allow_nan=False)+'\n')
        fp.flush()
    summary = {}
    for k, (w, s) in refs.items():
        fields = {key:v for key,v in w.items() if key != 'frames'}
        fields['planes'] = [sha(bytes(plane)) for plane in w['frames']]
        summary[k] = dict(witness=fields, stats=s)
    save(dict(start=datetime.now(timezone.utc).isoformat(), host=host(), seed=SEED, blocks=blocks,
              inputs=index, verified=summary, targets=TARGETS, builds=builds, cc=cc, sources=sources()))
    for i, (block, key, mode, target) in enumerate(schedule(index, blocks), 1):
        cmd = [*commands[target], mode, folder / 'raw' / (key+'.gray')]
        wall, peak, raw = measure(cmd, work)
        if mode == 'cold':
            need(raw == [3], 'cold output')
            times = []
        else:
            times = inspect(raw, refs[key])
        save(dict(block=block, key=key, mode=mode, target=target, wall_ms=wall, peak_bytes=peak, us=times))
        if i % 50 == 0:
            print(i, 'processes', flush=True)
    print('Completed', i, 'processes', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--smoke', action='store_true', help='two clips, one block, still includes cold starts')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='fg-pair-') as temp, args.output.open('x', encoding='utf8', newline='\n') as fp:
        execute(args.folder.resolve(), Path(temp).resolve(), fp, 1 if args.smoke else 5, args.smoke)
