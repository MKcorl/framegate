"""Paired scan kernel trial. Use Python 3.12, NumPy, a full Git checkout, MoonBit, C and Node."""
import argparse
from contextlib import chdir
import json
import os
from pathlib import Path
import random
import re
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'grid'))
import trial as grid

BASE = '5bb68d0c72c39c2ddc86f497a3f2344765175ed6'
SEED = 261231
WIN = os.name == 'nt'
TARGETS = ('native', 'js', 'wasm', 'wasm-gc')
need, sha, save = grid.need, grid.sha, grid.save


def git(path):
    return sp.check_output(['git', '--no-lazy-fetch', 'show', BASE + ':' + path], cwd=ROOT)


def build(tmp):
    # Reuse the historical input adapter and the v2-normalized C/Node baselines.
    # Overwrite BOTH generated library trees, including the earlier specialization.
    pair, _, _, roster = grid.stage(ROOT, tmp)
    commands, builds = {}, {}
    for side in ('A', 'B'):
        dest = tmp / side
        for path in ('moon.mod', 'moon.pkg', 'framegate.mbt', 'replay.mbt', 'scan.mbt',
                     'temporal.mbt', 'summary.mbt'):
            original = git(path).replace(b'\r\n', b'\n')
            current = grid.lf(ROOT / path)
            need(path in ('moon.pkg', 'temporal.mbt') or current == original, path)
            (dest / path).write_bytes(original if side == 'A' else current)
        if side == 'B':
            (dest / 'sad160.mbt').write_bytes(grid.lf(ROOT / 'sad160.mbt'))
        for target in TARGETS:
            key = target + side
            cmd = ['moon', 'build', 'cmd/runner', '--target', target, '--release',
                   '--deny-warn', '--output-json', '-j', '1']
            flags = []
            if target == 'native':
                plan = grid.execute(cmd + ['--dry-run'], dest)
                line, = [s for s in plan.splitlines() if 'runner.c' in s and
                         re.search(r'runner\.o(?:bj)?\b', s)]
                flags = re.findall(r'(?<!\S)(?:/O\w+|/M[DT]d?|-O\S+|/std:\w+|-std=\S+)', line)
                need('/O2' in flags and '/MT' in flags if WIN else '-O2' in flags, flags)
            logs = [json.loads(s) for s in grid.execute(cmd, dest).splitlines() if s.strip()]
            exe, = [Path(r['path']).resolve() for r in logs if r.get('$message_type') == 'artifact'
                    and r.get('package') == 'MKcorl/framegate/cmd/runner']
            need(exe.is_relative_to(dest) and exe.is_file(), 'runner location')
            commands[key] = ([] if target == 'native' else
                             ['node'] if target == 'js' else ['moonrun']) + [str(exe)]
            builds[key] = dict(command=cmd, flags=flags)
    need(builds['nativeA']['flags'] == builds['nativeB']['flags'], 'different flags')
    cc = (['cl', '/nologo', '/std:c11', '/O2', '/MT', '/Fe:reference.exe', 'reference.c']
          if WIN else ['cc', '-std=c11', '-O2', '-o', 'reference', 'reference.c'])
    grid.execute(cc, tmp)
    commands['c'] = [str(tmp / ('reference.exe' if WIN else 'reference'))]
    commands['node'] = ['node', str(tmp / 'reference.mjs')]
    builds.update(c=dict(command=cc), node=dict(command=['node', 'reference.mjs']))
    for k, cmd in commands.items():
        b = Path(cmd[-1]).read_bytes()
        builds[k].update(sha256=sha(b), size=len(b))
    sources = {str(p.relative_to(tmp).as_posix()): sha(p.read_bytes())
               for side in ['A', 'B'] for p in (tmp / side).iterdir()
               if p.suffix in ('.mbt', '.mod', '.pkg')}
    for k in ('reference.c', 'reference.mjs', 'A/cmd/runner/main.mbt', 'B/cmd/runner/main.mbt'):
        sources[k] = sha((tmp / k).read_bytes())
    return pair, commands, builds, sources, roster


def run(dst, raw, tmp):
    pair, commands, builds, sources, roster = build(tmp)
    nonnative = {k: builds[k+'A']['sha256'] == builds[k+'B']['sha256'] for k in TARGETS[1:]}
    pre = dict(host=grid.host(), baseline=BASE, seed=SEED, builds=builds, sources=sources,
               identical_artifacts=nonnative, inputs=roster, probes={}, measured={}, start=grid.stamp(),
               protocol=sha(grid.lf(HERE / 'PROTOCOL.md')), harness=sha(grid.lf(Path(__file__))))
    save(dst / 'build.json', pre)
    print('Non-native artifact equality', nonnative, flush=True)
    for key, data in grid.probes().items():
        ref = grid.verify(pair, tmp, commands, key, data, True)
        pre['probes'][key] = grid.snapshot(ref)
    print('Exact synthetic outputs', len(pre['probes']), flush=True)
    refs = {}
    for key, spec in roster.items():
        data = (raw / (key+'.gray')).read_bytes()
        need(sha(data) == spec['sha256'] and len(data) == spec['frames']*14400, key)
        (tmp / (key+'.gray')).write_bytes(data)
        refs[key] = pair.oracle(data)
        pre['measured'][key] = grid.snapshot(refs[key])
        print('Exact preflight', key, flush=True)
        # Every input is compared on all backends, including unchanged builds.
        for label, cmd in commands.items():
            result = list(map(json.loads, grid.execute([*cmd, 'check', key+'.gray']).splitlines()))
            if label == 'c':
                need(result.pop() == [0]*18, label)
            grid.match(result, refs[key])
    pre['ready'] = grid.stamp()
    save(dst / 'checks.json', pre)
    print('All exact witnesses and statistics verified', flush=True)
    return pair, commands, pre, refs


def schedule(keys, other):
    rng = random.Random(SEED)
    clips = sorted(keys) + [f'cold{i}' for i in range(4)]
    sides = {(t, k): rng.sample(range(6), 3) for t in ['native', *other] for k in clips}
    for b in range(6):
        trials = [(key, t) for key in clips for t in ['native', 'c', 'node', *other]]
        rng.shuffle(trials)
        for key, target in trials:
            if target in ('c', 'node'):
                yield b, key, target
            else:
                for v in ('AB' if b in sides[target, key] else 'BA'):
                    yield b, key, target+v


def measure(dst, tmp, pair, commands, pre, refs):
    other = [k for k, same in pre['identical_artifacts'].items() if not same]
    with (dst/'timing.jsonl').open('x', encoding='utf8') as log:
        for i, (b, key, target) in enumerate(schedule(refs, other), 1):
            cold = key.startswith('cold')
            wall, peak, out = pair.measure(
                [*commands[target], 'cold' if cold else 'fused', key+'.gray'], tmp)
            if cold:
                need(out == [3], 'cold')
                times, proof = [], None
            else:
                times = pair.inspect(out, refs[key])
                grid.match(out[:2], refs[key])
                proof = sha(json.dumps(grid.snapshot(out[:2]), sort_keys=True).encode())
            row = dict(block=b, key=key, target=target, us=times, wall_ms=wall,
                       peak_bytes=peak, output=proof)
            log.write(json.dumps(row, separators=(',', ':'), allow_nan=False)+'\n')
            log.flush()
            if i % 42 == 0:
                print(i, 'processes', flush=True)
    for name, cmd in commands.items():
        need(sha(Path(cmd[-1]).read_bytes()) == pre['builds'][name]['sha256'], name)
    for key, info in pre['inputs'].items():
        need(sha((tmp/(key+'.gray')).read_bytes()) == info['sha256'], key)
    save(dst/'complete.json', dict(end=grid.stamp(), processes=i, hashes={
        k: sha((dst/k).read_bytes()) for k in ('checks.json', 'timing.jsonl')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path, help='prepared/raw from bench/paired/REPRODUCE.md')
    parser.add_argument('output', type=Path)
    parser.add_argument('--time', action='store_true')
    args = parser.parse_args()
    for var in ['CL', '_CL_', 'NODE_OPTIONS', 'CFLAGS', 'CPPFLAGS', 'LDFLAGS', 'MOONFLAGS']:
        need(not os.environ.get(var), 'unset '+var)
    os.environ.update(MOON_CC='cl.exe' if WIN else 'cc', CC='cl' if WIN else 'cc',
                      OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    dst = args.output.resolve()
    raw = args.raw.resolve(strict=True)
    dst.mkdir()
    with TemporaryDirectory(prefix='framegate-native-') as temp, chdir(temp):
        tmp = Path(temp).resolve()
        stuff = run(dst, raw, tmp)
        if args.time:
            measure(dst, tmp, *stuff)
