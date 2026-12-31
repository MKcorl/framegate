"""Local end-to-end seam guard controls. Python 3.10+, FFmpeg, FFprobe and a built Native CLI.

Run python bench/guard/controls.py [--binary path/to/framegate]. No downloads.
All media are generated gray8 data with known frame positions, never perceptual labels.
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
PROFILE = dict(name='guard-gray', width=320, height=180, fps=10,
               duration_min=0.99, duration_max=1.01, max_bytes=2_000_000,
               video_codec='ffv1', pixel_format='gray', audio_policy='forbid',
               motion_min=0.05, seam_max=0.015)
BASE = ['--jsonl', '--strict-decode', '--scan-motion']
GUARD = ['--guard-seam']
PIXELS = 320 * 180
FIRST = bytes([100]) * PIXELS
FF = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror']


def need(condition, reason):
    if not condition:
        raise AssertionError(reason)


def command(args, status=0, raw=None):
    p = sp.run(args, input=raw, capture_output=True, timeout=90,
               stdin=sp.DEVNULL if raw is None else None)
    need(p.returncode == status,
         f'{Path(args[0]).name} {args[1]} expected exit {status}, got {p.returncode}. '
         f'{p.stderr[:600].decode("utf8", errors="replace")}')
    return p.stdout


def cases():
    yield 'allow loop', FIRST
    yield 'detail', bytes([110, 90]) * (PIXELS // 2)
    yield 'both-above', bytes([110]) * PIXELS
    # Within each 2x2 block, change all four samples equally. This gives
    # exact coarse sums 55,079 / 55,080 / 55,081, with no fractional pixels.
    for n in (-1, 0, 1):
        q, extra = divmod(55080 + n, PIXELS // 4)
        offsets = [q + (i < extra) for i in range(PIXELS // 4)]
        plane = bytes(100 + offsets[y // 2 * 160 + x // 2]
                      for y in range(180) for x in range(320))
        yield f'coarse{n:+d}', plane
        if n == 0:
            # Opposite signs inside each pair cancel at 160. Perturb a
            # single source byte for true 320-resolution SAD neighbours.
            fine = bytearray(v if i % 2 == 0 else 200 - v for i, v in enumerate(plane))
            for step in (-1, 0, 1):
                fine[0] = plane[0] + step
                yield f'fine{step:+d}', bytes(fine)
    # At 320 the mean absolute difference is 3.75 gray levels (< 3.825).
    # At 160 integer rounding can turn it into 4 (> 3.825). Keep BOTH
    # signs and measure the actual scaler output before calling FrameGate.
    for sign in (-1, 1):
        yield f'round{sign:+d}', bytes(100 + sign * (3 if y % 2 and x % 2 else 4)
                                       for y in range(180) for x in range(320))
    # Neither a clean seam nor a disagreement overrides a failed motion gate.
    yield 'static', FIRST
    yield 'static-detail', bytes([110, 90]) * (PIXELS // 2)


def measurement(raw, pixels):
    need(len(raw) == 10 * pixels, f'incomplete independent decode at {pixels} pixels')
    sad = sum(abs(a - b) for a, b in zip(raw[:pixels], raw[-pixels:], strict=True))
    return dict(sad=sad, denominator=pixels * 255, delta=sad / (pixels * 255))


def encode(file, key, end):
    middle = FIRST * 8 if key.startswith('static') else (bytes([150]) * PIXELS + bytes([180]) * PIXELS) * 4
    source = FIRST + middle + end
    command([*FF, '-n', '-f', 'rawvideo', '-pixel_format', 'gray', '-video_size', '320x180',
             '-framerate', '10', '-i', 'pipe:0', '-an', '-vf', 'setsar=1', '-c:v', 'ffv1',
             '-threads', '1', '-pix_fmt', 'gray', '-f', 'matroska', file], raw=source)
    # Independent raw decoder plus integer reference, no FrameGate-derived labels.
    decode = [*FF, '-i', file, '-map', '0:v:0']
    output = ['-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1']
    need(command([*decode, *output]) == source, f'{key} FFV1 round trip')
    small = command([*decode, '-vf', 'scale=160:90:flags=area,format=gray', *output])
    a, b = measurement(small, PIXELS // 4), measurement(source, PIXELS)
    if key.startswith('coarse'):
        need(a['sad'] == 55080 + int(key[-2:]) and b['sad'] == 4 * a['sad'], key)
    if key.startswith('fine'):
        need(b['sad'] == 220320 + int(key[-2:]) and a['sad'] <= 1, key)
    if key in ('detail', 'static-detail'):
        need((a['sad'], b['sad']) == (0, 10 * PIXELS), key)
    low, high = (200 * x['sad'] > 3 * x['denominator'] for x in (a, b))
    direction = {(False, False): 'both_within', (False, True): 'above320_only',
                 (True, False): 'above160_only', (True, True): 'both_above'}[low, high]
    errors = ['frame.motion'] if key.startswith('static') else ['frame.seam'] if low else []
    action = 'reject' if errors else 'review' if high else 'allow'
    return dict(at160=a, at320=b, direction=direction, disagree=low != high,
                errors=errors, action=action)


def codes(row):
    return [f['code'] for f in row['findings'] if f['level'] == 'error']


def verify(key, filename, baseline, guarded, expected):
    need(baseline['file'] == guarded['file'] == filename, f'{key} basename/order')
    need(guarded['schema'] == 'framegate.guard.v1', f'{key} schema')
    need(guarded['strict'] is True and guarded['replayable'] is False, f'{key} guard flags')
    need(guarded['action'] == expected['action'], f'{key} action: {guarded["action"]}')
    need(guarded['passed'] is (expected['action'] == 'allow'), f'{key} unsafe handoff')
    audit = guarded.get('audit')
    review = guarded.get('review')
    if expected['action'] == 'unassessed':
        need(baseline['passed'] is False and 'collector.error' in codes(baseline), key)
        need(review is None, f'{key} invented measurement')
        need(audit is None and isinstance(guarded.get('error'), str) and guarded['error'].strip(),
             f'{key} absent diagnostic or invented audit')
        return
    need(baseline['profile'] == PROFILE['name'], f'{key} profile')
    need(baseline['passed'] is (not expected['errors']), f'{key} baseline verdict')
    need(codes(baseline) == expected['errors'], f'{key} baseline errors: {codes(baseline)}')
    need(baseline['scan']['count'] == 10 and baseline['scan']['steps'] == 9, f'{key} scan')
    need(baseline['motion_delta'] == (0 if key.startswith('static') else 80 / 255), f'{key} motion')
    need(baseline['seam_delta'] == expected['at160']['delta'], f'{key} baseline seam')
    need(audit == baseline, f'{key} original audit changed')
    need(isinstance(review, dict), f'{key} missing review')
    for field in ('at160', 'at320', 'direction'):
        need(review[field] == expected[field], f'{key} {field}: {review[field]} != {expected[field]}')
    need(review['seam_max'] == PROFILE['seam_max'], f'{key} profile limit')
    need(review['disagree'] is expected['disagree'], f'{key} disagreement flag')


def suite(exe, folder):
    def profile(name, values):
        path = folder / (name + '.json')
        path.write_text(json.dumps(values), encoding='utf8')
        return path

    active = profile('active', PROFILE)
    disabled = profile('disabled', dict(PROFILE, seam_max=0))
    invalid = profile('invalid', dict(PROFILE, seam_max=-1))
    files, expected = {}, {}
    for key, end in cases():
        file = files[key] = folder / (key + '.mkv')
        expected[key] = encode(file, key, end)
    directions = Counter(r['direction'] for r in expected.values())
    need(set(directions) == {'both_within', 'both_above', 'above160_only', 'above320_only'},
         f'expected both directions, check local area rounding: {directions}')
    for key in ('missing', 'truncated'):
        files[key] = folder / (key + '.mkv')
        expected[key] = dict(action='unassessed')
    # A header-only cut is deterministic. Some decoders accept a missing MKV tail.
    files['truncated'].write_bytes(files['detail'].read_bytes()[:32])
    runs = []

    def batch(flags, keys, status):
        raw = command([exe, *flags, active, *(files[k] for k in keys)], status)
        rows = [json.loads(line) for line in raw.splitlines()]
        need(len(rows) == len(keys), f'{flags[0]} dropped or duplicated input')
        runs.append(dict(mode=flags[0], count=len(rows), exit=status))
        return dict(zip(keys, rows, strict=True))

    # The valid final row proves that batch processing continues after a failure.
    keys = ['missing', *(k for k in files if k not in ('missing', 'truncated', 'allow loop')),
            'truncated', 'allow loop']
    baseline = batch(BASE, keys, 2)
    guarded = batch(GUARD, keys, 2)
    for key in keys:
        verify(key, files[key].name, baseline[key], guarded[key], expected[key])
    allow = ['allow loop', 'coarse-1', 'coarse+0', 'fine+0']
    old = batch(BASE, [*allow, 'detail'], 0)
    need(all(old[k] == baseline[k] for k in old), 'original successful batch changed')
    for subset, status in [(allow, 0), (['detail'], 2), (['both-above'], 2),
                           (['missing'], 2), (['truncated'], 2)]:
        rows = batch(GUARD, subset, status)
        for key in subset:
            verify(key, files[key].name, baseline[key], rows[key], expected[key])
    bad_args = [[], [active], ['--invalid', files['detail']], ['unknown-profile', files['detail']],
                [active, '--quick', files['detail']], [active, files['detail'], '--jsonl'],
                [disabled, files['detail']], [invalid, files['detail']]]
    for args in bad_args:
        need(not command([exe, *GUARD, *args], 1).strip(), 'usage error emitted a decision')
    # Missing endpoint measurements must preserve otherwise valid base refusals.
    for key, options in [('one-frame', ['-frames:v', '1']),
                         ('two-tracks', ['-map', '0:v:0', '-map', '0:v:0'])]:
        path = files[key] = folder / (key + '.mkv')
        command([*FF, '-n', '-i', files['allow loop'], *options, '-c', 'copy', path])
        prior = batch(BASE, [key], 2)[key]
        current = batch(GUARD, [key], 2)[key]
        need(current['action'] == 'reject' and not current['passed'] and current.get('error')
             and current.get('audit') == prior and 'review' not in current and
             'collector.error' not in codes(prior) and not prior['passed'], key)
    return dict(controlled=True, actions=dict(Counter(r['action'] for r in guarded.values())),
                preserved_refusals=['one-frame','two-tracks'],
                directions=dict(directions), rows=len(guarded), usage_errors=len(bad_args),
                batches=runs, cases=expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, default=DEFAULT)
    options = parser.parse_args()
    with TemporaryDirectory(prefix='guard controls ') as temp:
        result = suite(options.binary.resolve(), Path(temp))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
