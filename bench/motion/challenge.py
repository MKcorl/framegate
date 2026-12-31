"""Paired FFV1 counterexamples for the optional motion guard. Python 3.10+.

python bench/motion/challenge.py --baseline OLD_EXECUTABLE --candidate NEW_EXECUTABLE
Use --baseline alone for the historical behavior, or --measure-only for FFmpeg
and FFprobe only. With no arguments, check the current dist/framegate build.
No downloads, original footage, sound or human labels. All inputs are temporary.
"""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / 'dist' / ('framegate.exe' if os.name == 'nt' else 'framegate')
FF = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror']
# (source frames, nominal FPS, first active frame, count, candidate action)
CASES = {
    'frozen': (300, 30, 1, 298, 'reject'),
    'moving': (300, 30, 1, 298, 'allow'),
    'pulse-cfr': (10, 10, 3, 3, 'allow'),
    'pulse-vfr': (10, 10, 3, 3, 'reject'),
}
PROFILE = dict(name='stripe-clock', width=640, height=360, video_codec='ffv1',
               pixel_format='gray', audio_policy='forbid', max_bytes=20_000_000,
               motion_min=0.05, seam_max=0.015)
GRAY = b'\x80' * (640 * 360)
ABS = bytes(abs(value - 128) for value in range(256))


def need(condition, reason):
    if not condition:
        raise AssertionError(reason)


def command(args, raw=None):
    proc = sp.run(args, input=raw, capture_output=True, timeout=180,
                  stdin=sp.DEVNULL if raw is None else None)
    need(proc.returncode == 0, f'{Path(args[0]).name} exit {proc.returncode}: '
         f'{proc.stderr[:600].decode("utf8", errors="replace")}')
    return proc.stdout


def stripe(left):
    # Quarter-frame patch. Two bright and two dark columns cancel in each
    # aligned four-pixel cell, but survive both finer area filters.
    pair = bytes([179, 179, 77, 77])
    row = b'\x80' * left + pair * 80 + b'\x80' * (320 - left)
    return b'\x80' * (88 * 640) + row * 180 + b'\x80' * (92 * 640)


def encode(key, path):
    count, fps, start, length, _ = CASES[key]
    frames = [GRAY] * count
    patches = {}
    for i in range(length):
        # A 320-pixel-wide patch traverses the frame, then changes direction.
        # The pulse pair uses byte-identical frames at different PTS.
        left = 0 if key == 'frozen' else 8 * (40 - abs(40 - i % 80))
        if left not in patches:
            patches[left] = stripe(left)
        frames[start + i] = patches[left]
    raw = b''.join(frames)
    graph = 'setsar=1,settb=expr=1/1000'
    if key == 'pulse-vfr':
        # Frames 3..5 at 597,598,599 ms. Frame 6 stays at 600 ms.
        graph += ",setpts='if(between(N,3,5),N+594,PTS)'"
    command([*FF, '-n', '-f', 'rawvideo', '-pixel_format', 'gray', '-video_size', '640x360',
             '-framerate', str(fps), '-i', 'pipe:0', '-an', '-vf', graph,
             '-fps_mode', 'passthrough', '-enc_time_base', '1:1000',
             '-c:v', 'ffv1', '-pix_fmt', 'gray', '-threads', '1', '-f', 'matroska', path], raw)
    return sha256(raw).hexdigest()


def clock(key, path):
    count, fps, first, length, _ = CASES[key]
    data = json.loads(command([
        'ffprobe', '-v', 'error', '-show_frames', '-show_streams', '-show_format',
        '-show_entries', 'frame=pts,duration,pkt_duration:stream=codec_name,pix_fmt,width,'
        'height,time_base,avg_frame_rate,r_frame_rate:format=duration', '-of', 'json', path]))
    track, = data['streams']
    frames = data['frames']
    need((track['codec_name'], track['pix_fmt'], track['width'], track['height'])
         == ('ffv1', 'gray', 640, 360), f'{key} unexpected stream')
    tb = Fraction(track['time_base'])
    pts = [int(row['pts']) for row in frames]
    durations = [int(row.get('duration', row.get('pkt_duration', 0))) for row in frames]
    need(len(pts) == count and all(d > 0 for d in durations), f'{key} incomplete frame clock')
    regular = [round(Fraction(i * 1000, fps)) for i in range(count)]
    expected = regular.copy()
    if key == 'pulse-vfr':
        expected[3:6] = [597, 598, 599]
    need([tick * tb * 1000 for tick in pts] == expected, f'{key} PTS mismatch: {pts}')
    span = (max(t + d for t, d in zip(pts, durations, strict=True)) - pts[0]) * tb
    need(span == Fraction(count, fps) == Fraction(data['format']['duration']),
         f'{key} span {span} vs {data["format"]["duration"]}')
    need(Fraction(track['avg_frame_rate']) == count / span == fps,
         f'{key} average rate {track["avg_frame_rate"]}')
    # Nominal frame durations can overlap. Use actual presentation timestamps
    # through the first inactive frame to describe the active interval.
    return dict(frames=count, source_time_base=str(Fraction(1, fps)),
                source_span_seconds=str(Fraction(count, fps)),
                time_base=str(tb), pts=pts, durations=durations, span_seconds=str(span),
                changed_pts_indices=[i for i, tick in enumerate(regular) if tick != expected[i]],
                average_rate=track['avg_frame_rate'], nominal_rate=track['r_frame_rate'],
                step_ticks=dict(Counter(b - a for a, b in zip(pts, pts[1:]))),
                first_to_last_active_ms=str((pts[first + length - 1] - pts[first]) * tb * 1000),
                until_next_inactive_ms=str((pts[first + length] - pts[first]) * tb * 1000))


def measure(key, path, width, source_hash):
    count, _, first, length, _ = CASES[key]
    height = width * 9 // 16
    size = width * height
    raw = command([*FF, '-i', path, '-map', '0:v:0', '-vf',
                   f'scale={width}:{height}:flags=area,format=gray',
                   '-fps_mode', 'passthrough', '-pix_fmt', 'gray', '-f', 'rawvideo', 'pipe:1'])
    need(len(raw) == count * size and raw[:size] == b'\x80' * size, f'{key} decode {width}')
    if width == 640:
        need(sha256(raw).hexdigest() == source_hash, f'{key} FFV1 round trip')
    scores = []
    previous = None
    changes = within = repeated = longest = 0
    for i in range(count):
        plane = raw[i * size:(i + 1) * size]
        if plane != previous:
            changes += int(i > 0)
            within += int(first < i < first + length)
            repeated = 0
        repeated += 1
        longest = max(longest, repeated)
        # Absolute distances from the known first gray plane.
        scores.append(sum(plane.translate(ABS)))
        previous = plane
    target = 0 if width == 160 else size * 255 // 20
    expected = [target if first <= i < first + length else 0 for i in range(count)]
    need(scores == expected, f'{key} unexpected SADs at {width}')
    need(within == (0 if width == 160 or key == 'frozen' else length - 1),
         f'{key} within-run changes at {width}')
    peak, second = sorted(scores, reverse=True)[:2]
    return dict(peak=peak, second=second, seam=scores[-1], denominator=size * 255,
                qualifying=sum(20 * n >= size * 255 for n in scores),
                changed_steps=changes, changed_inside_run=within, longest_hold=longest)


def prepare(folder):
    files, profiles, reference = {}, {}, {}
    for key, (count, fps, _, _, action) in CASES.items():
        path = files[key] = folder / (key + '.mkv')
        profile = profiles[key] = folder / (key + '.json')
        seconds = count / fps
        profile.write_text(json.dumps(dict(PROFILE, fps=fps, duration_min=seconds - 0.01,
                                           duration_max=seconds + 0.01)), encoding='utf8')
        source_hash = encode(key, path)
        reference[key] = dict(gray_sha256=source_hash, clock=clock(key, path),
                              expected_candidate=action, levels={
                                  w: measure(key, path, w, source_hash)
                                  for w in (160, 320, 640)})
    need(reference['pulse-cfr']['gray_sha256'] == reference['pulse-vfr']['gray_sha256'],
         'timing pair has different pixels')
    return files, profiles, reference


def get_row(exe, profile, media):
    p = sp.run([exe, '--guard-motion', profile, media], stdin=sp.DEVNULL,
               capture_output=True, timeout=180)
    need(len(p.stdout.splitlines()) == 1, f'{media.name} expected one report, exit {p.returncode}')
    return dict(exit=p.returncode, report=json.loads(p.stdout))


def validate(key, value, role, reference):
    row = value['report']
    expected = 'allow' if role == 'baseline' else CASES[key][-1]
    need(value['exit'] == (0 if expected == 'allow' else 2), f'{key} exit {value["exit"]}')
    need(row['schema'] == 'framegate.motion.v1' and row['file'] == key + '.mkv'
         and row['strict'] is True and row['replayable'] is False and 'error' not in row,
         f'{key} guard flags')
    need(row['action'] == expected and row['passed'] is (expected == 'allow'),
         f'{key} expected {expected}, got {row["action"]}')
    audit = row['audit']
    errors = [f['code'] for f in audit['findings'] if f['level'] == 'error']
    need(audit['passed'] is False and errors == ['frame.motion'], f'{key} base errors {errors}')
    need(audit['scan']['count'] == CASES[key][0] and audit['scan']['longest_hold'] == CASES[key][0]
         and audit['seam_delta'] == audit['motion_delta'] == 0, f'{key} coarse audit')
    motion = row['motion']
    if role == 'candidate':
        need(row['activity']['supported'] is (expected == 'allow'), f'{key} activity')
    need(motion['confirmed'] is (expected == 'allow'), f'{key} confirmation')
    need(motion['frames'] == CASES[key][0], f'{key} confirmation length')
    for scale in (320, 640):
        observed = motion[f'at{scale}']
        for field in ('peak', 'second', 'seam'):
            need(observed[field] == reference['levels'][scale][field], f'{key} {scale} {field}')
    need(motion['joint_start'] == CASES[key][2] and motion['joint_longest'] == CASES[key][3],
         f'{key} joint run')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--measure-only', action='store_true')
    args = parser.parse_args()
    if args.measure_only and (args.baseline or args.candidate):
        parser.error('--measure-only cannot be combined with a binary')
    if not (args.measure_only or args.baseline or args.candidate):
        args.candidate = DEFAULT
    output = dict(controlled=True, tools={tool: command([tool, '-version']).decode().splitlines()[0]
                                         for tool in ('ffmpeg', 'ffprobe')},
                  binaries={}, actual={}, failures=[])
    with TemporaryDirectory(prefix='stripe clock ', dir=Path(__file__).resolve().parent) as tmp:
        files, profiles, reference = prepare(Path(tmp))
        output['reference'] = reference
        for role, binary in [('baseline', args.baseline), ('candidate', args.candidate)]:
            if not binary:
                continue
            exe = binary.resolve(strict=True)
            output['binaries'][role] = sha256(exe.read_bytes()).hexdigest()
            actual = output['actual'][role] = {}
            for key in CASES:
                value = actual[key] = get_row(exe, profiles[key], files[key])
                try:
                    validate(key, value, role, reference[key])
                    if role == 'candidate' and args.baseline:
                        old = output['actual']['baseline'][key]['report']
                        need(old['audit'] == value['report']['audit'], f'{key} original audit changed')
                        need(old['review'] == value['report']['review'], f'{key} seam review changed')
                except (AssertionError, KeyError, TypeError) as error:
                    output['failures'].append(dict(role=role, case=key, detail=str(error)))
    print(json.dumps(output, indent=2))
    raise SystemExit(int(bool(output['failures'])))


if __name__ == '__main__':
    main()
