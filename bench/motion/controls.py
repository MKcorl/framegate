"""Motion recovery controls. Python 3.10+, FFmpeg, FFprobe and a built Native CLI.

Run python bench/motion/controls.py [--binary dist/framegate].
Use --measure-only to check the synthesized planes without invoking any product CLI.
Silent FFV1 controls measure physical thresholds, not perceived motion.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / 'dist' / ('framegate.exe' if os.name == 'nt' else 'framegate')
BASE = ['--jsonl', '--strict-decode', '--scan-motion']
SEAM = ['--guard-seam']
MOTION = ['--guard-motion']
FF = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror']
PROFILE = dict(name='motion-gray', width=640, height=360, fps=10,
               duration_min=0.99, duration_max=1.01, max_bytes=4_000_000,
               video_codec='ffv1', pixel_format='gray', audio_policy='forbid',
               motion_min=0.05, seam_max=0.015)
SIZES = (160, 320, 640)
ABS = bytes(abs(v - 128) for v in range(256))
# Each string is a complete ten-frame timeline, including both endpoints.
# v is a visible uniform change. t is a moving 320x180 patch with paired
# +/- textures. x is a finer moving patch which cancels at 320 as well.
# e is exactly at the motion floor, b just below it, c and d test seam limits.
# Expected actions are fixed independently of the product output.
CASES = {
    'recover-motion': ('.tttttttt.', 'allow'),
    'recover-three': ('...ttt....', 'allow'),
    'recover-isolated': ('...tvt....', 'allow'),
    'motion-equal': ('...eee....', 'allow'),
    'motion-below': ('...ebe....', 'reject'),
    'one-flash': ('....t.....', 'reject'),
    'two-flashes': ('...tt.....', 'reject'),
    'one-visible': ('....v.....', 'reject'),
    'intermittent': ('.t.t.t.t..', 'reject'),
    'broken-run': ('..tt.tt...', 'reject'),
    'fine-only': ('...xxx....', 'reject'),
    'fine-run-only': ('...txt....', 'reject'),
    'disjoint-runs': ('.bbb.xxx..', 'reject'),
    'overlap-two': ('..ttbxtt..', 'reject'),
    'late-run': ('.t....ttt.', 'allow'),
    'bad-height': ('...ttt....', 'reject'),
    'bad-seam': ('...ttt...s', 'reject'),
    'bad-seam-320': ('...ttt...t', 'reject'),
    'bad-seam-640': ('...ttt...x', 'reject'),
    'seam-equal': ('...ttt...c', 'allow'),
    'seam-over-640': ('...ttt...d', 'reject'),
    'static': ('..........', 'reject'),
    'old-review': ('...vvv...t', 'review'),
    'old-reject': ('...vvv...s', 'reject'),
    'old-allow': ('...vvv....', 'allow'),
}


def need(value, message):
    if not value:
        raise AssertionError(message)


def run(args, status=0, raw=None):
    p = sp.run(args, input=raw, stdin=sp.DEVNULL if raw is None else None,
               capture_output=True, timeout=120)
    need(p.returncode == status,
         f'{Path(args[0]).name} {args[1]} exit {p.returncode} expected {status}: '
         f'{p.stderr[:500].decode("utf8", errors="replace")}')
    return p.stdout


def plane(symbol, frame):
    if symbol in '.vs':
        return bytes([{'.': 128, 'v': 168, 's': 136}[symbol]]) * (640 * 360)
    if symbol in 'cd':
        # 297 rows at magnitude 4 and 63 at 3 would split a 2x2 cell.
        # Instead assign 11,880 of 14,400 aligned 4x4 cells magnitude 4.
        data = bytearray()
        for y in range(90):
            row = bytearray()
            for x in range(160):
                mag = 4 if y * 160 + x < 11880 else 3
                row.extend([128 + mag, 128 + mag, 128 - mag, 128 - mag])
            data.extend(row * 4)
        if symbol == 'd':
            data[0] += 1
        return bytes(data)
    # Every patch covers exactly 1/4 of the frame. Its two-pixel-wide
    # vertical stripes cancel over each 4x4 cell, but survive a 2x2 area
    # filter. The one-pixel stripes survive only at source resolution.
    amplitude = 51 if symbol in 'eb' else 72
    period = 1 if symbol == 'x' else 2
    pair = bytes([128 + amplitude] * period + [128 - amplitude] * period)
    left = 32 * frame
    row = b'\x80' * left + pair * (160 // period) + b'\x80' * (320 - left)
    data = bytearray(b'\x80' * (88 * 640) + row * 180 + b'\x80' * (92 * 640))
    if symbol == 'b':
        # Subtract one unit of absolute difference at 640 in a positive cell.
        data[88 * 640 + left] -= 1
    return bytes(data)


def longest_run(flags):
    # Enumerate candidate intervals rather than using the product's running counter.
    for length in range(len(flags), 0, -1):
        for start in range(len(flags) - length + 1):
            if all(flags[start:start + length]):
                return length, start
    return 0, 0


def measure(path, width, original):
    height = width * 9 // 16
    size = width * height
    raw = run([*FF, '-i', path, '-map', '0:v:0', '-vf',
               f'scale={width}:{height}:flags=area,format=gray',
               '-fps_mode', 'passthrough', '-pix_fmt', 'gray', '-f', 'rawvideo', 'pipe:1'])
    need(len(raw) == 10 * size and raw[:size] == b'\x80' * size, f'{path.name} decode {width}')
    if width == 640 and len(original) == len(raw):
        need(raw == original, f'{path.name} FFV1 round trip')
    # Relative to the known uniform first frame, never adjacent-frame motion.
    sad = [sum(raw[i:i + size].translate(ABS)) for i in range(0, len(raw), size)]
    denominator = 255 * size
    peak, second = sorted(sad, reverse=True)[:2]
    longest, start = longest_run([20 * value >= denominator for value in sad])
    return dict(sad=sad, denominator=denominator, peak=peak, second=second, seam=sad[-1],
                longest=longest, start=start, active=20 * peak >= denominator, repeated=20 * second >= denominator,
                seam_ok=200 * sad[-1] <= 3 * denominator)


def generate(path, key, timeline):
    height = 352 if key == 'bad-height' else 360
    need(len(timeline) == 10 and timeline[0] == '.', f'{key} timeline')
    original = b''.join(plane(symbol, i)[:640 * height] for i, symbol in enumerate(timeline))
    run([*FF, '-n', '-f', 'rawvideo', '-pixel_format', 'gray', '-video_size', f'640x{height}',
         '-framerate', '10', '-i', 'pipe:0', '-an', '-vf', 'setsar=1', '-c:v', 'ffv1',
         '-threads', '1', '-pix_fmt', 'gray', '-f', 'matroska', path], raw=original)
    data = {w: measure(path, w, original) for w in SIZES}
    small, middle, large = (data[w] for w in SIZES)
    if key in ('motion-equal', 'motion-below'):
        need(large['sad'][4] == 2937600 - int(key == 'motion-below'), key)
        need(middle['peak'] == 734400, key)
    if key in ('seam-equal', 'seam-over-640'):
        need(large['seam'] == 881280 + int(key == 'seam-over-640'), key)
        need(middle['seam'] == 220320, key)
    errors = []
    if height != PROFILE['height']:
        errors.append('video.height')
    if not small['active']:
        errors.append('frame.motion')
    elif not small['repeated']:
        errors.append('frame.isolated')
    if not small['seam_ok']:
        errors.append('frame.seam')
    previous = 'reject' if errors else 'allow' if middle['seam_ok'] else 'review'
    eligible = (errors in (['frame.motion'], ['frame.isolated'])
                and small['seam_ok'] and middle['seam_ok'])
    joint, start = longest_run([20 * a >= middle['denominator'] and 20 * b >= large['denominator']
                                for a, b in zip(middle['sad'], large['sad'], strict=True)])
    if key in ('disjoint-runs', 'overlap-two'):
        need(middle['longest'] >= 3 and large['longest'] >= 3, f'{key} separate runs')
        need(joint == (0 if key == 'disjoint-runs' else 2), f'{key} joint run')
    recovery = (eligible and joint >= 3 and large['seam_ok']
                and all(d['active'] and d['repeated'] for d in (middle, large)))
    action = 'allow' if recovery else previous
    need(action == CASES[key][1], f'{key} independent reference disagrees with design: {data}')
    return dict(errors=errors, previous=previous, action=action, recovery=recovery, levels=data,
                eligible=eligible, joint_longest=joint, joint_start=start)


def fixtures(folder):
    files, expected = {}, {}
    for key, (timeline, _) in CASES.items():
        path = files[key] = folder / (key + '.mkv')
        expected[key] = generate(path, key, timeline)
    for key in ('truncated', 'missing'):
        files[key] = folder / (key + '.mkv')
        expected[key] = dict(previous='unassessed', action='unassessed', recovery=False)
    files['truncated'].write_bytes(files['recover-motion'].read_bytes()[:32])
    return files, expected


def check_rows(key, expected, name, audit, old, new):
    for row, schema, action in ((old, 'framegate.guard.v1', expected['previous']),
                                (new, 'framegate.motion.v1', expected['action'])):
        need(row['schema'] == schema and row['file'] == name, f'{key} schema/order')
        need(row['strict'] is True and row['replayable'] is False, f'{key} flags')
        need(row['action'] == action and row['passed'] is (action == 'allow'),
             f'{key} {schema} expected {action}, got {row}')
    need(audit['file'] == name, f'{key} audit name')
    errors = sorted(f['code'] for f in audit['findings'] if f['level'] == 'error')
    need('motion' not in old, f'{key} old guard contract changed')
    if expected['action'] == 'unassessed':
        need(audit['passed'] is False and 'collector.error' in errors, key)
        for row in (old, new):
            need(row.get('error') and not any(k in row for k in ('audit', 'review', 'motion')),
                 f'{key} missing diagnostic or invented measurements')
        return
    need(errors == sorted(expected['errors']), f'{key} base errors {errors}')
    need(audit['passed'] is (not errors) and audit['profile'] == PROFILE['name'], key)
    need(audit == old['audit'] == new['audit'], f'{key} original audit changed')
    small, middle, large = (expected['levels'][w] for w in SIZES)
    need(audit['scan']['count'] == 10 and audit['scan']['steps'] == 9, f'{key} scan')
    for actual, field in [(audit['motion_delta'], 'peak'), (audit['scan']['second_delta'], 'second'),
                          (audit['seam_delta'], 'seam')]:
        need(actual == small[field] / small['denominator'], f'{key} base {field}')
    need(old['review'] == new['review'], f'{key} seam comparison changed')
    for scale, d in [('at160', small), ('at320', middle)]:
        view = new['review'][scale]
        need(view['sad'] == d['seam'] and view['denominator'] == d['denominator']
             and view['delta'] == d['seam'] / d['denominator'], f'{key} seam {scale}')
    if not expected['eligible']:
        need('motion' not in new, f'{key} unexpected motion confirmation')
        return
    proof = new.get('motion')
    need(isinstance(proof, dict), f'{key} missing motion proof: {new.get("error")}')
    need(proof['frames'] == 10 and proof['motion_min'] == PROFILE['motion_min'], key)
    for scale, d in [('at320', middle), ('at640', large)]:
        for field in ('peak', 'second', 'seam', 'longest', 'start'):
            need(proof[scale][field] == d[field],
                 f'{key} {scale} {field}: {proof[scale][field]} != {d[field]}')
    for field in ('joint_longest', 'joint_start'):
        need(proof[field] == expected[field], f'{key} {field}')
    need(proof['confirmed'] is expected['recovery'], f'{key} confirmation')


def compare(exe, folder, files, expected):
    active = folder / 'active.json'
    active.write_text(json.dumps(PROFILE), encoding='utf8')
    runs = []

    def batch(flags, keys, status):
        raw = run([exe, *flags, active, *(files[k] for k in keys)], status)
        rows = list(map(json.loads, raw.splitlines()))
        need(len(rows) == len(keys), f'{flags[0]} skipped or duplicated rows')
        runs.append(dict(mode=flags[0], count=len(rows), exit=status))
        return dict(zip(keys, rows, strict=True))

    # Put a passing row last to verify batch continuation and sticky exit 2.
    keys = ['truncated', *CASES, 'missing']
    keys.remove('old-allow')
    keys.append('old-allow')
    base, old, new = (batch(flags, keys, 2) for flags in (BASE, SEAM, MOTION))
    for key in keys:
        check_rows(key, expected[key], files[key].name, base[key], old[key], new[key])
    restored = [k for k in keys if not base[k]['passed'] and new[k]['passed']]
    need(restored == [k for k in keys if expected[k]['recovery']], 'unexpected recoveries')
    for subset, status in [(restored, 0), (['old-allow'], 0), (['old-review'], 2),
                           (['two-flashes'], 2), (['missing'], 2)]:
        rows = batch(MOTION, subset, status)
        for k in subset:
            need(rows[k] == new[k], f'{k} decisions changed across batches')
    errors = [[], [active], [active, '--quick', files['old-allow']]]
    for field in ('motion_min', 'seam_max'):
        inactive = folder / (field + '.json')
        inactive.write_text(json.dumps({**PROFILE, field: 0}), encoding='utf8')
        errors.append([inactive, files['old-allow']])
    for args in errors:
        need(not run([exe, *MOTION, *args], 1).strip(), 'invalid arguments returned a decision')
    return dict(guard_seam=dict(Counter(r['action'] for r in old.values())),
                guard_motion=dict(Counter(r['action'] for r in new.values())),
                recovered=restored, batches=runs, usage_errors=len(errors),
                rows={k: dict(action=v['action'], base=base[k]['passed'], motion=v.get('motion'))
                      for k, v in new.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measure-only', action='store_true')
    parser.add_argument('--binary', type=Path, default=DEFAULT)
    options = parser.parse_args()
    with TemporaryDirectory(prefix='motion controls ', dir=Path(__file__).resolve().parent) as temp:
        folder = Path(temp)
        files, expected = fixtures(folder)
        output = dict(controlled=True, measured=len(CASES), expected=expected)
        if not options.measure_only:
            output['observed'] = compare(options.binary.resolve(), folder, files, expected)
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
