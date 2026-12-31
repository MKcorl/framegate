"""Regress the Native handoff on all 29 CC0 originals. The three-second
profiles are post-hoc routing checks, not new validation or customer data."""
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from holdout_cli import expected


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    media, field, output = map(Path, sys.argv[1:])
    exe = ROOT / 'dist' / ('framegate.exe' if os.name == 'nt' else 'framegate')
    sha = digest(exe)
    specs = ROOT / 'bench/paired/results/profile.json'
    oracle = read(ROOT / 'bench/loops/results/oracle.json')
    locked = read(field)
    check(len(oracle) == 29 and locked['binary'] == sha, 'missing or different base')
    groups = defaultdict(list)
    for name, ref in sorted(oracle.items()):
        check(digest(media / name) == ref['sha256'], name)
        groups[ref['metadata']['fps'] or 30].append(name)

    def run(path, names):
        cmd = [exe, '--guard-motion', path, *(media / n for n in names)]
        p = sp.run(cmd, timeout=360, stdin=sp.DEVNULL, capture_output=True)
        data = [json.loads(row) for row in p.stdout.splitlines()]
        check(p.returncode == (0 if all(r['passed'] for r in data) else 2), 'exit')
        check([r['file'] for r in data] == names, 'order')
        for r in data:
            check(r['schema'] == 'framegate.motion.v1' and 'error' not in r and
                  r['strict'] and not r['replayable'] and r['passed'] == (r['action'] == 'allow'),
                  'invalid or incomplete result')
        return data

    original = run(specs, sorted(oracle))
    for r in original:
        check({**r, 'schema': 'framegate.guard.v1'} == locked['rows'][r['file']],
              'evidence or other contract failure changed')
    rows = []
    with TemporaryDirectory() as tmp:
        for fps, names in sorted(groups.items()):
            spec = dict(read(specs), name='native-entry-3s', fps=fps, duration_min=2.95, duration_max=3.05)
            path = Path(tmp) / 'test.json'
            path.write_text(json.dumps(spec), encoding='utf8')
            for r in run(path, names):
                name = r['file']
                ref = oracle[name]
                label = expected(ref, spec)[0]
                a = r['audit']
                check(a['passed'] == label['passed'] and a['file'] == name, 'base verdict')
                check(sorted(f['code'] for f in a['findings'] if f['level'] == 'error')
                      == label['errors'], 'findings')
                check(r['review'] == locked['rows'][name]['review'], 'seam drift')
                fine = r.get('motion')
                action = ('review' if ref['reference320']['seam'] > spec['seam_max'] else 'allow'
                          ) if label['passed'] else 'reject'
                # All previously rejected rows in this exercise still fail either
                # a non-motion rule or the independently derived 320 motion test.
                check(r['action'] == action and not (fine and fine['confirmed']), name)
                rows.append(dict(file=name, action=action, profile=spec, motion=fine))
    check(sha == digest(exe) and all(digest(media / n) == v['sha256'] for n, v in oracle.items()), 'drift')
    counts = dict(Counter(r['action'] for r in rows))
    check(counts == dict(allow=3, reject=25, review=1), 'unexpected profile results')
    with output.open('x', encoding='utf8') as f:
        json.dump(dict(binary=sha, matched_full=len(original), post_hoc=True, counts=counts, rows=rows), f, indent=2)
    print('FRAMEGATE_ROUTING', json.dumps(counts))


if __name__ == '__main__':
    main()
