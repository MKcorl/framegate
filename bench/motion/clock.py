"""Three VFR pulses straddling the exact one-frame activity interval.

python bench/motion/clock.py --baseline OLD [--candidate NEW]
--baseline records the observed verdict without assuming whether equality passes.
--candidate checks the inclusive boundary. --measure-only uses FFmpeg/FFprobe only.
Keep challenge.py next to this script. No downloads or external media.
"""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import challenge as c

FPS = 10
PROFILE = dict(c.PROFILE, fps=FPS, duration_min=0.99, duration_max=1.01)
END_MS = (499, 500, 501)


def encode(path, raw, end):
    graph = ("setsar=1,settb=expr=1/1000,"
             f"setpts='if(eq(N,3),400,if(eq(N,4),450,if(eq(N,5),{end},PTS)))'")
    c.command([*c.FF, '-n', '-f', 'rawvideo', '-pixel_format', 'gray',
               '-video_size', '640x360', '-framerate', str(FPS), '-i', 'pipe:0',
               '-an', '-vf', graph, '-fps_mode', 'passthrough', '-enc_time_base', '1:1000',
               '-c:v', 'ffv1', '-pix_fmt', 'gray', '-threads', '1', '-f', 'matroska', path], raw)


def probe(path, end):
    data = json.loads(c.command([
        'ffprobe', '-v', 'error', '-show_frames', '-show_streams', '-show_format',
        '-show_entries', 'frame=pts,duration,pkt_duration:stream=codec_name,width,height,'
        'pix_fmt,time_base,avg_frame_rate,r_frame_rate:format=duration', '-of', 'json', path]))
    track, = data['streams']
    c.need((track['codec_name'], track['width'], track['height'], track['pix_fmt'])
           == ('ffv1', 640, 360, 'gray'), f'{path.name} unexpected stream')
    time_base = Fraction(track['time_base'])
    pts = [row['pts'] for row in data['frames']]
    durations = [int(row.get('duration', row.get('pkt_duration', 0))) for row in data['frames']]
    c.need(len(pts) == 10 and all(type(t) is int for t in pts) and all(d > 0 for d in durations),
           f'{path.name} incomplete presentation timeline')
    expected = [0, 100, 200, 400, 450, end, 600, 700, 800, 900]
    c.need([t * time_base * 1000 for t in pts] == expected, f'{path.name} wrong PTS {pts}')
    span = (max(t + d for t, d in zip(pts, durations, strict=True)) - pts[0]) * time_base
    c.need(span == Fraction(data['format']['duration']) == 1, f'{path.name} wrong duration')
    c.need(Fraction(track['avg_frame_rate']) == len(pts) / span == FPS, f'{path.name} wrong FPS')
    # Subtract integer timestamps first. Never derive the reference from
    # FFprobe's rounded pts_time or two separately converted binary64 seconds.
    elapsed = (pts[5] - pts[3]) * time_base
    ratio = elapsed * FPS
    return dict(time_base=str(time_base), pts=pts, durations=durations,
                avg_frame_rate=track['avg_frame_rate'], nominal_frame_rate=track['r_frame_rate'],
                span_seconds=str(span), elapsed_seconds=str(elapsed),
                elapsed_ms=int(elapsed * 1000), exact_span_times_fps=str(ratio),
                expected='allow' if ratio >= 1 else 'reject')


def controls(directory):
    profile = directory / 'pulse.json'
    profile.write_text(json.dumps(PROFILE), encoding='utf8')
    planes = [c.GRAY] * 10
    planes[3:6] = [c.stripe(x) for x in (0, 8, 16)]
    raw = b''.join(planes)
    digest = sha256(raw).hexdigest()
    files, reference = {}, {}
    for end in END_MS:
        name = f'pulse-{end - 400}ms'
        path = files[name] = directory / (name + '.mkv')
        encode(path, raw, end)
        # c.measure checks all ten first-frame distances and verifies
        # lossless round-trip bytes at the source resolution.
        reference[name] = dict(clock=probe(path, end), gray_sha256=digest,
                               levels={w: c.measure('pulse-cfr', path, w, digest)
                                       for w in (160, 320, 640)})
    return profile, files, reference


def verify(key, observation, expected, role):
    row = observation['report']
    c.need(row['file'] == key + '.mkv' and row['schema'] == 'framegate.motion.v1'
           and row['strict'] is True and row['replayable'] is False and 'error' not in row,
           f'{key} incomplete guard report')
    audit = row['audit']
    codes = [f['code'] for f in audit['findings'] if f['level'] == 'error']
    c.need(codes == ['frame.motion'] and audit['passed'] is False
           and audit['scan']['count'] == audit['scan']['longest_hold'] == 10
           and audit['seam_delta'] == audit['motion_delta'] == 0, f'{key} baseline changed')
    proof = row['motion']
    c.need(proof['frames'] == 10 and proof['joint_start'] == proof['joint_longest'] == 3,
           f'{key} unexpected run')
    for w in (320, 640):
        measured = proof[f'at{w}']
        for field in ('peak', 'second', 'seam'):
            c.need(measured[field] == expected['levels'][w][field], f'{key} {w} {field}')
    c.need(row['action'] in ('allow', 'reject'), f'{key} unexpected action')
    passed = row['action'] == 'allow'
    c.need(observation['exit'] == (0 if passed else 2) and row['passed'] is passed
           and proof['confirmed'] is passed and row['activity']['supported'] is passed,
           f'{key} inconsistent decision')
    if role == 'candidate':
        c.need(row['action'] == expected['clock']['expected'], f'{key} wrong boundary decision')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--measure-only', action='store_true')
    opts = parser.parse_args()
    if opts.measure_only and (opts.baseline or opts.candidate):
        parser.error('--measure-only does not accept a binary')
    if not (opts.baseline or opts.candidate or opts.measure_only):
        opts.candidate = c.DEFAULT
    result = dict(controlled=True, profile=PROFILE, actual={}, binaries={}, differences={}, failures=[],
                  tools={name: c.command([name, '-version']).decode().splitlines()[0]
                         for name in ('ffmpeg', 'ffprobe')})
    with TemporaryDirectory(prefix='pulse clock ', dir=HERE) as tmp:
        profile, files, reference = controls(Path(tmp))
        result['reference'] = reference
        for role, binary in [('baseline', opts.baseline), ('candidate', opts.candidate)]:
            if not binary:
                continue
            exe = binary.resolve(strict=True)
            result['binaries'][role] = sha256(exe.read_bytes()).hexdigest()
            rows = result['actual'][role] = {}
            different = result['differences'][role] = []
            for key, path in files.items():
                observed = rows[key] = c.get_row(exe, profile, path)
                row = observed['report']
                if row.get('action') != reference[key]['clock']['expected']:
                    different.append(key)
                try:
                    verify(key, observed, reference[key], role)
                    if role == 'candidate' and opts.baseline:
                        old = result['actual']['baseline'][key]['report']
                        c.need(old['audit'] == row['audit'], f'{key} original audit changed')
                        c.need(old['review'] == row['review'], f'{key} seam comparison changed')
                except (AssertionError, KeyError, TypeError) as error:
                    result['failures'].append(dict(role=role, case=key, detail=str(error)))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result['failures'])))


if __name__ == '__main__':
    main()
