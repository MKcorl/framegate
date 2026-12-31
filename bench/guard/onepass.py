"""Offline differential for Native strict + full scan. Python 3.10+, FFmpeg and FFprobe.

python onepass.py BASELINE_EXE CANDIDATE_EXE
stdout is a JSON record. Exit 1 on any unmet control or report difference.
This checks behavior only. It does not measure timing or count child processes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

FLAGS = ['--jsonl', '--strict-decode', '--scan-motion']
PROFILE = dict(name='onepass-gray', width=160, height=90, fps=10,
               video_codec='ffv1', pixel_format='gray', audio_policy='allow',
               duration_min=0.29, duration_max=1.60, max_bytes=2_000_000,
               motion_min=0.05, seam_max=0.015)
FF = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror']
LEVELS = [100, 120, 170, 140, 110, 180, 120, 150, 160, 100]


def run(cmd, raw=None, checked=True):
    p = sp.run(cmd, capture_output=True, timeout=90, input=raw,
               stdin=sp.DEVNULL if raw is None else None)
    if checked and p.returncode:
        raise RuntimeError(f'{Path(cmd[0]).name} exit {p.returncode}: '
                           f'{p.stderr[:400].decode("utf8", errors="replace")}')
    return p


def encode(path, levels, layout='video'):
    data = b''.join(bytes([v]) * (160 * 90) for v in levels)
    cmd = [*FF, '-n', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '160x90',
           '-framerate', '10', '-i', 'pipe:0']
    if layout == 'audio-first':
        # Stream 0 is silent PCM. Video is stream 1. The second silent
        # audio stream is AAC, so corrupting its payload is detectable.
        cmd += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=mono:d=1.45',
                '-map', '1:a:0', '-map', '0:v:0', '-map', '1:a:0',
                '-c:a:0', 'pcm_s16le', '-c:a:1', 'aac']
    else:
        cmd += ['-map', '0:v:0', '-an']
        if layout == 'two-video':
            cmd += ['-map', '0:v:0']
    run([*cmd, '-filter:v', 'setsar=1', '-c:v', 'ffv1', '-threads:v', '1', '-pix_fmt', 'gray',
         '-write_crc32', '0', '-f', 'matroska', path], data)


def break_second_audio(clean, damaged):
    # Matroska packet.pos can point at a block header. Locate the actual
    # compressed payload by FFprobe's digest before replacing that packet.
    packets = json.loads(run(['ffprobe', '-v', 'error', '-select_streams', 'a:1',
                              '-show_packets', '-show_data_hash', 'sha256',
                              '-of', 'json', clean]).stdout)['packets']
    # A consumer stopping after the last video frame would miss this.
    packet = next(p for p in packets if float(p['pts_time']) >= 1.25)
    start, size = int(packet['pos']), int(packet['size'])
    source = clean.read_bytes()
    target = packet['data_hash'].split(':')[-1].lower()
    if packet['stream_index'] != 2 or start < 0 or size < 1:
        raise ValueError('Expected a locatable second audio track')
    offsets = [i for i in range(start, min(start + 32, len(source) - size + 1))
               if hashlib.sha256(source[i:i + size]).hexdigest() == target]
    if not offsets:
        raise ValueError('Could not locate the exact AAC packet')
    i = offsets[0]
    damaged.write_bytes(source[:i] + bytes(size) + source[i + size:])
    # Do not count a malformed fixture as a successful test. The video
    # and primary audio must still decode, while the bad track alone fails.
    status = {}
    for test, path, maps in [('clean', clean, ['0:v', '0:a']),
                             ('healthy_tracks', damaged, ['0:v', '0:a:0']),
                             ('second_audio', damaged, ['0:a:1']),
                             ('all_tracks', damaged, ['0:v', '0:a'])]:
        options = [value for stream in maps for value in ('-map', stream)]
        status[test] = run([*FF, '-i', path, *options, '-f', 'null', '-'],
                           checked=False).returncode
    if (status['clean'] or status['healthy_tracks'] or
            not status['second_audio'] or not status['all_tracks']):
        raise ValueError(f'No isolated secondary AAC failure on this FFmpeg build: {status}')
    return dict(track_status=status, damaged_pts=packet['pts_time'])


def inspect(exe, profile, paths):
    p = run([exe, *FLAGS, profile, *paths], checked=False)
    return dict(exit=p.returncode, rows=[json.loads(line) for line in p.stdout.splitlines()])


def exercise(old, new, folder):
    profile = folder / 'profile.json'
    profile.write_text(json.dumps(PROFILE), encoding='utf8')
    # Each tuple specifies required error codes and expected scan length.
    expected = {
        'silent': (set(), 10), 'audio-first': (set(), 10), 'three': (set(), 3),
        'bad-secondary': ({'collector.error'}, None),
        'short': ({'frame.evidence'}, None),
        'dual': ({'video.count'}, None),
        'seam': ({'frame.seam'}, 10),
    }
    files = {k: folder / (k + '.mkv') for k in expected}
    encode(files['silent'], LEVELS)
    encode(files['audio-first'], LEVELS, 'audio-first')
    encode(files['three'], [100, 180, 100])
    encode(files['short'], [100, 180])
    encode(files['dual'], LEVELS, 'two-video')
    encode(files['seam'], LEVELS[:-1] + [110])
    checked = break_second_audio(files['audio-first'], files['bad-secondary'])
    result = dict(flags=FLAGS, profile=PROFILE, secondary_decode_exits=checked,
                  tools={t: run([t, '-version']).stdout.decode().splitlines()[0]
                         for t in ('ffmpeg', 'ffprobe')},
                  binaries={k: hashlib.sha256(p.read_bytes()).hexdigest()
                            for k, p in [('baseline', old), ('candidate', new)]},
                  batches=[], failures=[])
    for keys in [['silent', 'audio-first', 'three'],
                 ['bad-secondary'], ['short', 'dual', 'seam', 'silent']]:
        paths = [files[k] for k in keys]
        a, b = (inspect(exe, profile, paths) for exe in (old, new))
        want = 2 if any(expected[k][0] for k in keys) else 0
        batch = dict(files=keys, expected_exit=want, baseline=a, candidate=b, identical=a == b)
        result['batches'].append(batch)
        if a != b:
            result['failures'].append(['different_reports_or_exit', keys])
        for side, observed in [('baseline', a), ('candidate', b)]:
            if observed['exit'] != want or len(observed['rows']) != len(keys):
                result['failures'].append([side, 'exit_or_count', keys])
            for key, row in zip(keys, observed['rows']):
                errors, count = expected[key]
                found = {f['code'] for f in row['findings'] if f['level'] == 'error'}
                should_pass = not errors
                if (row['file'] != files[key].name or row['passed'] is not should_pass
                        or not errors.issubset(found) or bool(found) != bool(errors)
                        or row.get('scan', {}).get('count') != count):
                    result['failures'].append([side, 'unexpected_control', key])
                if count and (row.get('motion_delta') != 80 / 255
                              or row.get('seam_delta') != (10 / 255 if key == 'seam' else 0)):
                    result['failures'].append([side, 'wrong_decoded_values', key])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='framegate onepass ', dir=Path(__file__).resolve().parent) as tmp:
        report = exercise(args.baseline.resolve(), args.candidate.resolve(), Path(tmp))
    print(json.dumps(report, indent=2))
    raise SystemExit(int(bool(report['failures'])))
