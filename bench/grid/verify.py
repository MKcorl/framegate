"""Offline integrity and statistics replay. No old Git objects or external modules."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
RUN = HERE / 'full01'
FROZEN = {'PROTOCOL.md', 'analysis.py', 'trial.py', 'specialize.mbt.in'}
FILES = FROZEN | {'README.md', 'verify.py', 'report.py', 'crosscheck.py',
                  'full01-mechanism.json'} | {
    'full01/' + name for name in ('checks.json', 'complete.json', 'inputs.json',
                                  'timing.jsonl', 'summary.json', 'FINDINGS.md', 'crosscheck.json')}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def contents(name):
    p = HERE / name
    require(p.is_file() and not p.is_symlink() and p.resolve() == p, 'bad file ' + name)
    raw = p.read_bytes()
    require(b'\r' not in raw and b'\0' not in raw and raw.endswith(b'\n')
            and not raw.startswith(b'\xef\xbb\xbf'), 'expected UTF-8 LF in ' + name)
    raw.decode('utf8')
    return raw


def verify(root):
    manifest = contents('SHA256SUMS')
    expected = ''.join(sha256(contents(f)).hexdigest() + '  ' + f + '\n' for f in sorted(FILES))
    require(manifest == expected.encode(), 'grid SHA256SUMS differ')
    sys.path.insert(0, str(HERE))
    import analysis
    import crosscheck
    import report
    import trial
    pre = json.loads((RUN / 'checks.json').read_bytes())
    require(pre['revision'] == trial.BASE == crosscheck.BASE, 'baseline revision')
    require(pre['scripts_lf'] == {f:sha256(contents(f)).hexdigest() for f in FROZEN},
            'protocol or measurement driver changed')
    pinned = json.dumps(pre['source_lf'], sort_keys=True).encode()
    require(sha256(pinned).hexdigest() == trial.PIN, 'source manifest changed')
    require(pre['targets'] == ['native', 'js', 'wasm', 'wasm-gc'], 'missing backend')
    require(set(pre['builds']) == {'node','c'} | {t+s for t in pre['targets'] for s in 'AB'},
            'missing build')
    require(set(pre['tests'].values()) == {'Total tests: 5, passed: 5, failed: 0.'},
            'fused test records differ')
    saved = json.loads((RUN / 'summary.json').read_bytes())
    replay = analysis.read(RUN)
    require(replay == saved, 'summary differs from measured rows')
    require((replay['processes'], replay['warm_calls'], replay['gate']) == (1260, 12240, False),
            'unexpected historical decision or coverage')
    independent = crosscheck.audit(root, RUN)
    require(independent == json.loads((RUN / 'crosscheck.json').read_bytes()),
            'paired medians or historical output checks differ')
    with redirect_stdout(StringIO()) as rendered:
        report.report(RUN)
    require(rendered.getvalue().encode() == contents('full01/FINDINGS.md'), 'report differs')
    print('Grid evidence verified for 17 clips, 10 builds, 1260 processes and 12240 retained calls.')
    print('Original implementation retained. Specialization did not pass the decision rule.')


if __name__ == '__main__':
    require(len(sys.argv) <= 2, 'usage: verify.py [repository-root]')
    verify(Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else HERE.parents[1])
