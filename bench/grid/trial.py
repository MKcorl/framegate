"""FrameGate 0.4.0 gray geometry experiment. See PROTOCOL.md before running."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import subprocess as sp
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analysis

PIN = 'be9ec8a3175f1c513054930d36895f7bff583c8f8e784c07656721ec920f67d5'
BASE = '2d3c4f3200f1cb77e1e2b222cd3269e4bfaea702'
PAIR = 'bench/paired/'
WIN = os.name == 'nt'
P = 160 * 90


def need(ok, detail):
    if not ok:
        raise ValueError(detail)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lf(file):
    return file.read_bytes().replace(b'\r\n', b'\n')


def put(file, text):
    file.parent.mkdir(exist_ok=True, parents=True)
    file.write_text(text, encoding='utf-8', newline='\n')


def save(file, obj):
    put(file, json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def stamp():
    return datetime.now(timezone.utc).isoformat()


def stage(src, tmp):
    lib = ['framegate.mbt', 'moon.mod', 'moon.pkg', 'replay.mbt', 'scan.mbt',
           'summary.mbt', 'temporal.mbt']
    aux = ['fused_test.mbt', 'bench/run.py'] + [PAIR + p for p in (
        'runner.mbt.in', 'moon.pkg.in', 'reference.c', 'reference.mjs', 'run_pair.py',
        'results/inputs.json')]
    # Read immutable local Git blobs when possible, even if the checkout moves.
    # Never trigger a lazy fetch in a partial clone. Also support source archives.
    if (src / '.git').exists():
        git = ['git', '--no-lazy-fetch', '--no-optional-locks', 'cat-file', 'blob']
        data = {f: sp.check_output([*git, BASE + ':' + f], cwd=src).replace(b'\r\n', b'\n')
                for f in lib + aux}
    else:
        data = {f: lf(src / f) for f in lib + aux}
    digests = {f: sha(d) for f, d in data.items()}
    need(sha(json.dumps(digests, sort_keys=True).encode()) == PIN,
         'source manifest differs from the preregistered 0.4.0 snapshot')
    for f in ['bench/run.py', PAIR + 'run_pair.py']:
        put(tmp / f, data[f].decode())
    sys.path.insert(0, str(tmp / PAIR))
    import run_pair
    for a in ('A', 'B'):
        work = tmp / a
        for f in lib + ['fused_test.mbt']:
            put(work / f, data[f].decode())
        put(work / 'cmd/runner/moon.pkg', data[PAIR + 'moon.pkg.in'].decode())
        put(work / 'cmd/runner/main.mbt', data[PAIR + 'runner.mbt.in'].decode())
        # Check mode invokes the same algorithm once, with no performance timer.
        substitute(work / 'cmd/runner/main.mbt', '  let fused = match mode {', """  if mode == "check" {
    let (w, s) = evaluate(raw, true)
    println(Json(w).stringify())
    println(Json(s).stringify())
    return
  }
  let fused = match mode {""")
    anchor = '  let tile_width = width / 8'
    specialize = lf(HERE / 'specialize.mbt.in').decode().rstrip()
    need(specialize.endswith(anchor), 'specialization anchor')
    substitute(tmp / 'B/temporal.mbt', anchor, specialize)
    c, js = tmp / 'reference.c', tmp / 'reference.mjs'
    for target in (c, js):
        put(target, data[PAIR + target.name].decode())
    substitute(c, '(double)second / PIXELS / 255.0', '(double)second / denominator')
    substitute(js, 'second / PIXELS / 255,', 'second / DENOM,')
    substitute(c, 'if (!MODE("verify") &&', 'if (!MODE("check") && !MODE("verify") &&')
    substitute(c, '        else benchmark(raw, n, MODE("fused"));', """        else if (MODE("check")) {
            static Result checked;
            static double no_timing[TRIALS];
            invoke(raw, n, 1, &checked);
            emit(&checked, no_timing);
        } else benchmark(raw, n, MODE("fused"));""")
    substitute(js, "['verify', 'split', 'fused']", "['check', 'verify', 'split', 'fused']")
    substitute(js, "  const fused = mode === 'fused';", """  if (mode === 'check') {
    const {motion, stats} = measure(raw, true);
    console.log(JSON.stringify({...motion, frames: motion.frames.map(f => Array.from(f))}));
    console.log(JSON.stringify(stats));
    return;
  }
  const fused = mode === 'fused';""")
    generated = {f: sha((tmp / f).read_bytes()) for f in (
        'A/cmd/runner/main.mbt', 'B/cmd/runner/main.mbt', 'B/temporal.mbt',
        'reference.c', 'reference.mjs')}
    return run_pair, digests, generated, json.loads(data[PAIR + 'results/inputs.json'])


def substitute(path, anchor, insertion):
    text = path.read_text(encoding='utf8')
    need(text.count(anchor) == 1, 'ambiguous source anchor in ' + path.name)
    put(path, text.replace(anchor, insertion))


def execute(cmd, cwd=None):
    return sp.check_output(cmd, cwd=cwd, timeout=150).decode('utf8', 'replace')


def host():
    if WIN:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            cpu = winreg.QueryValueEx(key, 'ProcessorNameString')[0]
    else:
        cpu = platform.processor()
        if sys.platform.startswith('linux'):
            for line in Path('/proc/cpuinfo').read_text().splitlines():
                if line.startswith('model name'):
                    cpu = line.split(':', 1)[1].strip()
                    break
    cc = sp.run(['cl'] if WIN else ['cc', '--version'], stdout=sp.PIPE,
                stderr=sp.STDOUT).stdout.decode('utf8', 'replace').splitlines()[0]
    import numpy
    return dict(os=platform.platform(), cpu=cpu, arch=platform.machine(),
                logical=os.cpu_count(), python=platform.python_version(), numpy=numpy.__version__,
                compiler=cc, node=execute(['node', '-v']).strip(),
                v8=execute(['node', '-p', 'process.versions.v8']).strip(),
                moon=execute(['moon', 'version']).splitlines()[0],
                moonc=execute(['moonc', '-v']).splitlines()[0],
                moonrun=execute(['moonrun', '--version']).splitlines()[0],
                clocks=['@bench.monotonic_clock_start/end', 'Node hrtime.bigint',
                        'C QueryPerformanceCounter' if WIN else 'C CLOCK_MONOTONIC'],
                memory='PeakWorkingSetSize' if WIN else 'wait4.ru_maxrss converted to bytes',
                cc_driver=os.environ['MOON_CC'], scheduling='serial, default affinity')


def compile_all(tmp, targets):
    commands, plans, reports = {}, {}, {}
    for a in ('A', 'B'):
        work = tmp / a
        for target in targets:
            key = target + a
            cmd = ['moon', 'build', '--target', target, '--release',
                   '--deny-warn', '--output-json', '-j', '1']
            plan = dict(command=cmd)
            if target == 'native':
                dry = execute([*cmd, '--dry-run'], work)
                line, = [v for v in dry.splitlines()
                         if 'runner.c' in v and re.search(r'runner\.o(?:bj)?\b', v)]
                flags = re.findall(r'(?<!\S)(?:/O\w+|/M[DT]d?|-O\S+|/std:\w+|-std=\S+)', line)
                need(('/O2' in flags and '/MT' in flags) if WIN else '-O2' in flags,
                     'unmatched native compiler options: ' + str(flags))
                if WIN:
                    need('cl.exe' in line.lower(), 'expected MSVC')
                plan['runner_flags'] = flags
            results = [json.loads(v) for v in execute(cmd, work).splitlines() if v.strip()]
            artifact, = [Path(m['path']).resolve() for m in results
                         if m.get('$message_type') == 'artifact' and m['target_backend'] == target
                         and m['package'] == 'MKcorl/framegate/cmd/runner']
            need(artifact.is_relative_to(work) and artifact.is_file(), 'runner build path')
            if target == 'js':
                text = artifact.read_text(encoding='utf8')
                plan['literal_160x90'] = len(re.findall(
                    r'const width = 160;\s+const height = 90;', text))
                need(a != 'B' or plan['literal_160x90'] >= 2,
                     'specialized paths missing from emitted JS')
            commands[key] = ([] if target == 'native' else
                             ['node'] if target == 'js' else ['moonrun']) + [str(artifact)]
            plans[key] = plan
        # Only the pinned suite, including all 504 binary clips, is present.
        tests = execute(['moon', 'test', '--target', 'js', '--release', '--deny-warn',
                         '-j', '1'], work)
        reports[a] = tests.strip().splitlines()[-1]
        need(reports[a] == 'Total tests: 5, passed: 5, failed: 0.', 'fused suite incomplete')
    cc = (['cl', '/nologo', '/std:c11', '/O2', '/MT', '/Fe:reference.exe', 'reference.c']
          if WIN else ['cc', '-std=c11', '-O2', '-o', 'reference', 'reference.c'])
    execute(cc, tmp)
    commands['c'] = [str(tmp / ('reference.exe' if WIN else 'reference'))]
    plans['c'] = dict(command=cc)
    commands['node'] = ['node', str(tmp / 'reference.mjs')]
    plans['node'] = dict(command=['node', 'reference.mjs'])
    for key, cmd in commands.items():
        data = Path(cmd[-1]).read_bytes()
        plans[key].update(sha256=sha(data), bytes=len(data))
    return commands, plans, reports


def probes():
    rng = random.Random(analysis.SEED)
    z, high = bytes(P), bytes([255]) * P
    changes = [bytes([255]) * 14 + bytes([x]) + bytes(P - 15) for x in (101, 102, 103)]
    spot = bytearray(P)
    for y in range(18, 36):
        spot[y * 160 + 140:(y + 1) * 160] = bytes([73]) * 20
    one = z[:-1] + b'\x01'
    row = rng.randbytes(P)
    return {
        'still': z * 3, 'return': z + high + z, 'late': (z + one) * 4,
        'held_peak': z + high * 3 + z * 3 + high,
        'near_threshold': b''.join(z + d for d in changes) + z * 5,
        'local': z + bytes(spot) * 2 + z,
        'noise': rng.randbytes(8 * P),
        'endpoint': row + z * 2 + row * 2 + high,
    }


def snapshot(result):
    w, s = result
    return dict(witness={k: v for k, v in w.items() if k != 'frames'},
                planes=[sha(bytes(plane)) for plane in w['frames']], stats=s)


def match(actual, expected):
    w, s = actual
    need(w == expected[0] and s == expected[1], 'exact witness or temporal mismatch')
    need(all(type(v) is int for k, v in w.items() if k != 'frames')
         and all(type(p) is int for plane in w['frames'] for p in plane)
         and all(type(v) in (float, int) for v in s.values()), 'invalid scalar types')


def verify(pair, tmp, commands, key, data, check_once):
    path = tmp / (key + '.gray')
    path.write_bytes(data)
    ref = pair.oracle(data)
    for target, cmd in commands.items():
        try:
            lines = sp.check_output([*cmd, 'verify', path.name], timeout=120).splitlines()
            need(len(lines) == len(data) // P and all(
                base64.b64decode(line, validate=True) == data[i*P:(i+1)*P]
                for i, line in enumerate(lines)), 'input roundtrip')
            if check_once:
                out = list(map(json.loads, execute([*cmd, 'check', path.name]).splitlines()))
                if target == 'c':
                    need(out.pop() == [0] * 18, 'invalid C untimed check')
                match(out, ref)
        except Exception as exc:
            raise ValueError(f'{target} {key}: {exc}') from exc
    return ref


def study(args, dst, tmp):
    pair, pinned, generated, roster = stage(args.source, tmp)
    scripts = {f: sha(lf(HERE / f)) for f in ('trial.py', 'analysis.py', 'PROTOCOL.md',
                                               'specialize.mbt.in')}
    targets = ['native', 'js'] + (['wasm', 'wasm-gc'] if args.wasm else [])
    commands, plans, tests = compile_all(tmp, targets)
    report = dict(start=stamp(), host=host(), revision=BASE, source_lf=pinned, generated=generated,
                  scripts_lf=scripts, builds=plans, tests=tests, targets=targets,
                  seed=analysis.SEED, checks={})
    for key, data in probes().items():
        ref = verify(pair, tmp, commands, key, data, True)
        report['checks'][key] = dict(input_sha256=sha(data), **snapshot(ref))
        print(key, len(commands), 'exact matches', flush=True)
    report['check_complete'] = stamp()
    save(dst / 'checks.json', report)
    if args.mode == 'check':
        print('Untimed self-check complete.')
        return
    folder = args.prepared
    need(json.loads((folder / 'inputs.json').read_bytes()) == roster, 'wrong input manifest')
    refs = {}
    for key, meta in roster.items():
        data = (folder / 'raw' / (key + '.gray')).read_bytes()
        need(len(data) == P * meta['frames'] and sha(data) == meta['sha256'], key + ' hash')
        refs[key] = verify(pair, tmp, commands, key, data, False)
    header = dict(start=stamp(), roster=roster, verified={k: snapshot(v) for k, v in refs.items()},
                  checks_sha256=sha((dst / 'checks.json').read_bytes()), blocks=analysis.BLOCKS,
                  seed=analysis.SEED, targets=targets)
    save(dst / 'inputs.json', header)
    with (dst / 'timing.jsonl').open('x', encoding='utf8', newline='\n') as log:
        for i, (block, key, target) in enumerate(analysis.schedule(targets), 1):
            cold = key.startswith('cold')
            mode = 'cold' if cold else 'fused'
            cmd = [*commands[target], mode, key + '.gray']
            wall, peak, out = pair.measure(cmd, tmp)
            if cold:
                need(out == [3], 'cold failed')
                times, proof = [], None
            else:
                times = pair.inspect(out, refs[key])
                match(out[:2], refs[key])
                proof = snapshot(out[:2])
            row = dict(block=block, key=key, target=target, us=times, wall_ms=wall,
                       peak_bytes=peak, result=proof)
            log.write(json.dumps(row, separators=(',', ':'), allow_nan=False) + '\n')
            log.flush()
            if i % 60 == 0:
                print(i, 'processes', flush=True)
    for key, meta in roster.items():
        need(sha((tmp / (key + '.gray')).read_bytes()) == meta['sha256'], 'changed input')
    for target, cmd in commands.items():
        need(sha(Path(cmd[-1]).read_bytes()) == plans[target]['sha256'], 'changed binary')
    save(dst / 'complete.json', dict(end=stamp(), processes=i, hashes={
        f: sha((dst / f).read_bytes()) for f in ('checks.json', 'inputs.json', 'timing.jsonl')}))
    summary = analysis.read(dst)
    save(dst / 'summary.json', summary)
    print('Candidate passes gate:', summary['gate'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('check', 'timed'))
    parser.add_argument('source', type=Path)
    parser.add_argument('output_name')
    parser.add_argument('--prepared', type=Path)
    parser.add_argument('--wasm', action='store_true')
    args = parser.parse_args()
    need((args.mode == 'timed') == (args.prepared is not None), 'timed requires --prepared only')
    args.source = args.source.resolve(strict=True)
    if args.prepared:
        args.prepared = args.prepared.resolve(strict=True)
    need(re.fullmatch('[a-zA-Z0-9_-]+', args.output_name), 'expected fresh output name')
    dst = HERE / args.output_name
    dst.mkdir()
    for var in ['CL', '_CL_', 'NODE_OPTIONS', 'CFLAGS', 'CPPFLAGS', 'LDFLAGS', 'MOONFLAGS']:
        need(not os.environ.get(var), 'unset ' + var + ' before launching')
    os.environ.update(MOON_CC='cl.exe' if WIN else 'cc', CC='cl' if WIN else 'cc',
                      OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    with tempfile.TemporaryDirectory(prefix='staged-', dir=HERE) as work:
        tmp = Path(work).resolve()
        os.environ.update(TMP=str(tmp), TEMP=str(tmp), TMPDIR=str(tmp))
        os.chdir(tmp)
        try:
            study(args, dst, tmp)
        except Exception as exc:
            print(type(exc).__name__, str(exc), file=sys.stderr)
            save(dst / 'incomplete.json', dict(end=stamp(), reason=type(exc).__name__))
            raise
        finally:
            os.chdir(HERE)


if __name__ == '__main__':
    main()
