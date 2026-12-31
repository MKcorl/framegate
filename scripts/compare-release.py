"""BASELINE CANDIDATE D29_DIR or --verify RECEIPT.json. Wall time includes FFmpeg.
Use .pinned/dist/framegate as baseline. Its checkout supplies both benchmark inputs.
Pair 0 warms both binaries. P95 uses nearest rank (the maximum of six trials).
"""
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess as sp
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter_ns

PLAN = [(i, arm) for i in range(7) for arm in ('BA' if i % 2 else 'AB')]
BASE = '6517a5feee1d19ae74f0c0eced2df6831df0f4b3'
MANIFEST = 'b427a8a69d101a35cdefb19d1a5c83ffb0a43f41a529fbd83a6b1276746b4fed'
PROFILE = '5933c3e1322d04083e3bef07ed2c304106efae0d46ae919336a36c9f2007a30e'
CLIPS = {
    'c121176867.webm': 'd46f8346187ae9c06d14665b1190f7e5796be745ea978c3fd5d5c753f07ce7b2',
    'c122305394.webm': 'f4856b3b3ef7e4b36d9a112e92160b9fb584ad6d9ca8eef160599399619b19db',
    'c122305395.webm': '9d2e7967af3bd231077cd2e50feadc1ed51322523a3cbb9a74e651cd193bdf43',
}


def need(ok, message):
    if not ok:
        raise SystemExit('Comparison rejected: ' + message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def worker(cmd):
    with TemporaryFile() as out, TemporaryFile() as err:
        start = perf_counter_ns()
        with sp.Popen(cmd, stdin=sp.DEVNULL, stdout=out, stderr=err) as p:
            if os.name == 'nt':
                p.wait()
                ns = perf_counter_ns() - start
                class Usage(ctypes.Structure):
                    _fields_ = [('cb', ctypes.c_uint32), ('faults', ctypes.c_uint32),
                                ('peak', ctypes.c_size_t), ('rest', ctypes.c_size_t * 7)]
                mem = Usage()
                mem.cb = ctypes.sizeof(mem)
                need(ctypes.windll.psapi.GetProcessMemoryInfo(
                    ctypes.c_void_p(int(p._handle)), ctypes.byref(mem), mem.cb), 'memory')
                peak = mem.peak
            else:
                _, status, usage = os.wait4(p.pid, 0)
                ns = perf_counter_ns() - start
                p.returncode = os.waitstatus_to_exitcode(status)
                peak = usage.ru_maxrss * (1 if sys.platform == 'darwin' else 1024)
        need(p.returncode == 2 and err.tell() == 0, 'expected clean decision exit 2')
        out.seek(0)
        return out.read(), dict(ns=ns, peak_bytes=peak, exit=p.returncode)


def summarize(rows):
    need(all(type(r['pair']) is int and type(r['exit']) is int and
             len(r['stdout_sha256']) == 64 and
             bytes.fromhex(r['stdout_sha256']).hex() == r['stdout_sha256'] for r in rows), 'values')
    need([(r['pair'], r['arm']) for r in rows] == PLAN, 'schedule')
    need(all(r['exit'] == 2 and r['stdout_sha256'] == rows[0]['stdout_sha256'] and
             all(type(r[k]) is int and r[k] > 0 for k in ('ns', 'peak_bytes')) for r in rows), 'row')
    summary = {}
    for arm in 'AB':
        active = [r for r in rows if r['arm'] == arm and r['pair']]
        ns = [r['ns'] for r in active]
        summary[arm] = dict(p50_ms=median(ns)/1e6, p95_ms=max(ns)/1e6,
                            peak_bytes=max(r['peak_bytes'] for r in active))
    return summary


def compare(a, b, media):
    builds = {k: (p.with_suffix('.exe') if os.name == 'nt' and not p.exists() else p).resolve()
              for k, p in zip('AB', (a, b))}
    need(not builds['A'].samefile(builds['B']), 'same executable')
    revisions = {}
    for arm, binary in builds.items():
        root = binary.parents[1]
        version = '0.5.0' if arm == 'A' else '0.5.1'
        need(f'version = "{version}"' in (root/'moon.mod').read_text('utf8').splitlines(), 'version')
        if (root/'.git').exists():
            revisions[arm] = sp.check_output(['git', '-C', root, 'rev-parse', 'HEAD']).decode().strip()
        else:
            revisions[arm] = None  # Extracted sources have no repository identity.
    need(revisions['A'] in (None, BASE) and revisions['B'] != BASE, 'wrong checkout')
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        need(revisions == {'A': BASE, 'B': os.environ['GITHUB_SHA']}, 'CI checkout')
    for arm, binary in builds.items():
        help_text = sp.check_output([binary, '--help'], timeout=20)
        need((b'--summarize-guard' in help_text) == (arm == 'B'), 'wrong CLI generation')
    bench = builds['A'].parents[1] / 'bench'
    manifest, profile = bench/'loops/manifest.json', bench/'paired/results/profile.json'
    need(digest(manifest) == MANIFEST and digest(profile) == PROFILE, 'baseline fixtures')
    roster = json.loads(manifest.read_bytes())['sources']
    clips = [media.resolve()/name for name in sorted(roster)[:3]]
    hashes = {k: digest(p) for k, p in builds.items()}
    need(hashes['A'] != hashes['B'], 'identical binaries')
    need({p.name: roster[p.name]['sha256'] for p in clips} == CLIPS, 'clip selection')
    def verify_inputs():
        need(all(not p.is_symlink() and digest(p) == roster[p.name]['sha256'] for p in clips), 'D29')
        need(digest(profile) == PROFILE and all(digest(p) == hashes[k] for k, p in builds.items()), 'change')
    verify_inputs()
    rows, reference = [], None
    for pair, arm in PLAN:
        raw, row = worker([builds[arm], '--guard-motion', profile, *clips])
        if reference is None:
            reference = raw
            records = [json.loads(line) for line in raw.splitlines()]
            need([r['file'] for r in records] == [p.name for p in clips] and
                 all(r['schema'] == 'framegate.motion.v1' and 'error' not in r and
                     r['action'] == 'reject' and r['passed'] is False and r['audit']['passed'] is False
                     and r['audit']['scan']['count'] >= 3 for r in records), 'D29 verdict')
        need(raw == reference, 'different stdout bytes')
        rows.append(dict(pair=pair, arm=arm, stdout_sha256=sha256(raw).hexdigest(), **row))
    verify_inputs()
    with TemporaryDirectory() as folder:
        report = Path(folder)/'guard.jsonl'
        report.write_bytes(reference)
        result = sp.run([builds['B'], '--summarize-guard', report], capture_output=True, timeout=20)
        need(result.returncode == 2 and not result.stderr and json.loads(result.stdout) == dict(
            total=3, allow=0, reject=3, review=0, restored=0, unassessed=0, errors=0), 'offline summary')
    return dict(os=platform.system(), arch=platform.machine(), builds=hashes, profile=PROFILE, revisions=revisions,
                clips={p.name: roster[p.name]['sha256'] for p in clips},
                memory='CLI PeakWorkingSetSize' if os.name == 'nt' else 'wait4 max RSS, may include descendants',
                rows=rows, summary=summarize(rows))


if __name__ == '__main__':
    try:
        if len(sys.argv) == 3 and sys.argv[1] == '--verify':
            data = json.loads(Path(sys.argv[2]).read_bytes())
            hashes = data['builds']
            need(data['revisions']['A'] in (None, BASE) and data['revisions']['B'] != BASE, 'revisions')
            need(data['clips'] == CLIPS and data['profile'] == PROFILE and
                 hashes['A'] != hashes['B'] and set(hashes) == {'A', 'B'} and
                 all(len(h) == 64 and bytes.fromhex(h).hex() == h for h in hashes.values()), 'identity')
            need(summarize(data['rows']) == data['summary'], 'summary')
            data = data['summary']
        else:
            need(len(sys.argv) == 4, __doc__)
            data = compare(*map(Path, sys.argv[1:]))
        print(json.dumps(data, allow_nan=False, indent=2))
    except Exception as error:
        raise SystemExit('Comparison failed: ' + type(error).__name__) from None
