"""Measure inclusive seam decisions at the exact boundary and one gray unit either side.

python -I -B -X utf8 bench/integer/threshold.py EXE OUT.json
Exit 0 for agreement, 2 for measured disagreement, 1 for an invalid experiment.
Compare raw_sha256 values before comparing reports from different executables.
"""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from operator import sub
from pathlib import Path
import subprocess as sp
import tempfile


PIXELS = 160 * 90
SCALE = PIXELS * 255
LIMIT = Fraction(15, 1000)
PROFILE = dict(name='seam-boundary', width=160, height=90, fps=30,
               duration_min=.98, duration_max=1.02, max_bytes=1_000_000,
               video_codec='ffv1', pixel_format='gray', audio_policy='forbid',
               motion_min=.05, seam_max=float(LIMIT))
FLAGS = ['--jsonl', '--strict-decode', '--scan-motion']


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sample(folder, offset):
    # The entire sequence is fixed except pixel 216 (zero-based) in frame 29.
    # 215*255 + 127 + 128 = 55,080, exactly 3/200 of 14,400*255.
    frames = [bytes(PIXELS)] * 30
    frames[7] = bytes([128]) * PIXELS
    frames[14] = bytes([64]) * PIXELS
    frames[29] = (b'\xff' * 215 + bytes([127, 128 + offset])).ljust(PIXELS, b'\0')
    raw = b''.join(frames)
    target = SCALE * LIMIT
    need(target.denominator == 1, 'Seam threshold is off the integer grid')
    path = folder / f'seam-{int(target) + offset}.mkv'
    sp.run(['ffmpeg', '-nostdin', '-n', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'gray',
            '-s', '160x90', '-r', '30', '-i', 'pipe:0', '-c:v', 'ffv1', '-level', '3',
            '-threads:v', '1', '-pix_fmt', 'gray', '-fflags', '+bitexact', '-flags:v', '+bitexact',
            path], input=raw, check=True, timeout=60)
    decoded = sp.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-threads:v', '1',
                               '-i', path, '-map', '0:v:0', '-vf', 'scale=160:90:flags=area,format=gray',
                               '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1'],
                              timeout=60)
    need(decoded == raw, 'FFV1 round trip changed pixels')
    first = decoded[:PIXELS]
    sums = [sum(map(abs, map(sub, first, decoded[i:i+PIXELS])))
            for i in range(0, len(decoded), PIXELS)]
    need(sums[-1] == target + offset, 'Wrong endpoint distance')
    qualifying = [i for i, value in enumerate(sums) if Fraction(value, SCALE) >= Fraction(1, 20)]
    need(qualifying == [7, 14], 'Expected exactly two clear motion frames')
    exact = Fraction(sums[-1], SCALE)
    return dict(file=path.name, raw_sha256=sha(decoded), offset=offset,
                endpoint_sum=sums[-1], exact_seam=str(exact), expected_pass=exact <= LIMIT,
                qualifying_frames=qualifying)


def run(exe: Path) -> dict:
    exe = Path(exe).resolve(strict=True)
    binary = sha(exe.read_bytes())
    with tempfile.TemporaryDirectory(prefix='framegate-seam-') as tmp:
        folder = Path(tmp)
        profile = folder / 'profile.json'
        profile.write_text(json.dumps(PROFILE), encoding='utf-8')
        cases = [sample(folder, offset) for offset in (-1, 0, 1)]
        result = sp.run([exe, *FLAGS, profile, *(folder / c['file'] for c in cases)],
                        capture_output=True, stdin=sp.DEVNULL, timeout=120)
    need(sha(exe.read_bytes()) == binary, 'Executable changed')
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    need(result.returncode in (0, 2) and len(rows) == len(cases), 'Incomplete native inspection')
    for case, row in zip(cases, rows):
        errors = [f['code'] for f in row['findings'] if f['level'] == 'error']
        need(row['file'] == case['file'] and row['profile'] == PROFILE['name'] and
             errors in ([], ['frame.seam']) and row['passed'] is (not errors),
             'Unexpected order, profile or unrelated error')
        scan = row['scan']
        need((scan['count'], scan['width'], scan['height'], scan['interior_index']) ==
             (30, 160, 90, 7), 'Wrong native scan')
        actual = row['seam_delta']
        for measured, expected in [(row['motion_delta'], 128 / 255),
                                   (scan['second_delta'], 64 / 255),
                                   (actual, float(Fraction(case['exact_seam'])))]:
            need(type(measured) in (float, int) and math.isclose(
                measured, expected, rel_tol=0, abs_tol=1e-15), 'Unexpected measured distance')
        # No tolerance applies to the decision. Keep both binary64 values visible.
        case.update(actual_pass=row['passed'], matches=row['passed'] is case['expected_pass'],
                    actual_seam=actual, actual_hex=float(actual).hex(), errors=errors,
                    nested_division=case['endpoint_sum'] / PIXELS / 255,
                    single_division=case['endpoint_sum'] / SCALE)
    need(result.returncode == (0 if all(c['actual_pass'] for c in cases) else 2), 'Wrong batch exit')
    differences = [c['endpoint_sum'] for c in cases if not c['matches']]
    return dict(exe_sha256=binary, script_sha256=sha(Path(__file__).read_bytes()),
                profile=PROFILE, flags=FLAGS, native_exit=result.returncode,
                scale=SCALE, exact_limit=str(LIMIT), limit_hex=float(LIMIT).hex(),
                cases=cases, mismatches=differences, agrees=not differences)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('exe', type=Path)
    cli.add_argument('output', type=Path)
    args = cli.parse_args()
    if args.output.exists():
        raise SystemExit('Use a new output file')
    report = run(args.exe)
    with args.output.open('x', encoding='utf-8', newline='\n') as output:
        json.dump(report, output, indent=2, allow_nan=False)
        output.write('\n')
    print(json.dumps(dict(agrees=report['agrees'], mismatches=report['mismatches'])))
    raise SystemExit(0 if report['agrees'] else 2)
