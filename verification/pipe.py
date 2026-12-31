"""Controlled POSIX experiment on a real v2 evidence file and two compiled readers.

First exercise the actual parent CLI repeatedly with no instrumentation.
Then isolate --verify-report with a blocking or nonblocking pipe. The latter
models an input that can return EAGAIN. It does not prove that any historical
job had this flag set, nor that EAGAIN was the historical errno.
"""
import json
import os
from pathlib import Path
import selectors
import subprocess as sp
import sys
import time

SYNC = Path(__file__).with_name("ready.cjs").resolve()
PROOF = Path(sys.argv[1]).resolve()
ROWS = [json.loads(line) for line in PROOF.read_bytes().splitlines()]
assert len(ROWS) == 29 and all(v['version'] == 2 for v in ROWS)
WANT = [dict(index=v['index'], verified=True, passed=v['report']['passed']) for v in ROWS]
RAW = max(PROOF.read_bytes().splitlines(), key=len)
REPORT = json.loads(RAW)['report']


def entry(root):
    p = sp.run(['node', 'scripts/replay.mjs', PROOF], cwd=root, capture_output=True, timeout=120)
    if p.returncode:
        if p.returncode == 2 and b'Replay rejected: Core replay failed' in p.stderr:
            return 'child-failure'
        raise RuntimeError('unexpected failure at CLI')
    assert not p.stderr and [json.loads(line) for line in p.stdout.splitlines()] == WANT
    return 'pass'


def window(root, nonblocking, truncated):
    js = root / '_build/js/debug/build/cmd/main/main.js'
    assert js.is_file()
    rd, wr = os.pipe()
    key, trigger = os.pipe()
    proc = sp.Popen(['node', '--require', SYNC, js, '--verify-report'], cwd=root,
                    env={**os.environ, 'START_FD': str(key)}, pass_fds=(key,),
                    stdin=rd, stdout=sp.PIPE, stderr=sp.PIPE)
    os.close(key)
    with os.fdopen(rd, 'rb', 0), os.fdopen(trigger, 'wb', 0), os.fdopen(wr, 'wb', 0) as sink:
        with selectors.DefaultSelector() as s:
            s.register(proc.stdout, selectors.EVENT_READ)
            assert s.select(10) and proc.stdout.readline() == b'ready\n'
        # Both modes have the same initial byte, writer gap and EOF.
        os.set_blocking(rd, not nonblocking)
        assert os.get_blocking(rd) != nonblocking
        assert sink.write(RAW[:1]) == 1 and os.write(trigger, b'x') == 1
        time.sleep(0.20)
        # Avoid a blocked producer if a child has already exited. The
        # first byte is still the only data the old reader could see.
        if proc.poll() is None:
            os.set_blocking(wr, False)
            rest = memoryview(RAW)[1:-1 if truncated else None]
            end = time.monotonic() + 10
            while rest and proc.poll() is None:
                assert time.monotonic() < end
                try:
                    rest = rest[sink.write(rest) or 0:]
                except BlockingIOError:
                    pass
                time.sleep(0.001)
    out, err = proc.communicate(timeout=15)
    if proc.returncode != 0 and b'EAGAIN' in err and not out:
        return 'EAGAIN'
    assert proc.returncode == 0 and not err
    result = json.loads(out)
    if truncated:
        assert result is None
        return 'invalid'
    assert result['verified'] is True and result['report'] == REPORT
    return 'pass'


def main():
    roots = [Path(arg).resolve() for arg in sys.argv[2:]]
    assert len(roots) == 2
    for label, root in zip(('prior', 'candidate'), roots):
        result = {'reader': label, 'records': len(ROWS), 'bytes': len(RAW)}
        result['ordinary'] = [entry(root) for _ in range(3)]
        for nonblocking in [False, True]:
            for truncated in [False, True]:
                name = ('nonblocking' if nonblocking else 'blocking') + ('_cut' if truncated else '_valid')
                result[name] = [window(root, nonblocking, truncated) for _ in range(3)]
                if label == 'candidate' or not nonblocking:
                    assert result[name] == [('invalid' if truncated else 'pass')] * 3, result
        print('PIPE_PROBE', json.dumps(result), flush=True)
        if label == 'candidate':
            assert result['ordinary'] == ['pass'] * 3


if __name__ == '__main__':
    main()
