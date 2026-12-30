"""After moon build --target js, run python scripts/native-parity.py PATH_TO_EXE."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def run(args, status=0, raw=None):
    p = subprocess.run(args, input=raw, capture_output=True, timeout=90)
    if p.returncode != status or (status == 1 and (p.stdout or not p.stderr)):
        raise AssertionError((args, p.returncode, p.stderr[:500], p.stdout[:500]))
    return [json.loads(line) for line in p.stdout.splitlines()]


def fixtures(d):
    def encode(*args, raw=None):
        run(['ffmpeg', '-v', 'error', *args], raw=raw)

    # The pulse falls between samples 0 and 7. Intra frames allow a clean early EOF.
    pulse, short = d / "片 100% & '$(echo test)'.mp4", d / '11-of-30.mp4'
    gray = b''.join(bytes([200 if 1 <= i <= 6 else 20]) * 14400 for i in range(30))
    encode('-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '160x90', '-r', '30', '-i', '-',
           '-c:v', 'libx264', '-crf', '0', '-g', '1', '-pix_fmt', 'yuv420p',
           '-movflags', '+faststart', pulse, raw=gray)
    packets = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_entries', 'packet=pos', '-of', 'json', pulse
    ], timeout=30))['packets']
    short.write_bytes(pulse.read_bytes()[:int(packets[11]['pos'])])
    rotated, cover, art = d / 'rotate.mp4', d / 'cover.mp4', d / 'art.jpg'
    opts = subprocess.check_output(['ffmpeg', '-hide_banner', '-h', 'full'], timeout=30)
    if b'-display_rotation' in opts:
        encode('-display_rotation', '90', '-i', pulse, '-c', 'copy', rotated)
    else:
        encode('-i', pulse, '-c', 'copy', '-metadata:s:v:0', 'rotate=90', rotated)
    encode('-i', pulse, '-frames:v', '1', '-c:v', 'mjpeg', art)
    encode('-i', pulse, '-i', art, '-map', '0:v', '-map', '1:v', '-c', 'copy',
           '-disposition:v:1', 'attached_pic', cover)
    source, cut = d / 'source.mp4', d / 'edit.mp4'
    encode('-f', 'lavfi', '-i', 'testsrc2=s=160x90:r=30:d=3', '-c:v', 'libx264',
           '-g', '90', '-bf', '0', source)
    encode('-ss', '0.5', '-i', source, '-t', '1', '-c', 'copy', cut)
    # Audio first. Some versions of ffprobe omit MKV stream.duration.
    for ext in ['mp4', 'mkv']:
        encode('-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo:d=1', '-t', '0.2',
               '-i', pulse, '-map', '0:a', '-map', '1:v', '-c:a', 'aac',
               '-c:v', 'copy', d / ('masked.' + ext))
    return pulse, short, rotated, cover, cut


def check(d, exe):
    pulse, short, rotated, cover, cut = fixtures(d)
    profile, loop, bad = d / '交付 specs.json', d / 'loop.json', d / 'bad.json'
    spec = dict(name='parity', width=160, height=90, fps=30, duration_min=.99,
                duration_max=1.1, max_bytes=1000000, video_codec='h264',
                pixel_format='yuv420p', audio_policy='allow', motion_min=0, seam_max=0)
    profile.write_text(json.dumps(spec))
    loop.write_text(json.dumps(dict(spec, motion_min=.05, seam_max=.015)))
    bad.write_text('{"name":"duplicate",' + json.dumps(spec)[1:])
    commands = [['node', 'scripts/preflight.mjs', '--jsonl'], [exe, '--jsonl']]
    readers = [['node', 'scripts/replay.mjs'], [exe, '--replay']]
    for cmd in commands:
        for args in [[], ['--unknown', profile, pulse], [bad, pulse], ['unknown', pulse]]:
            run(cmd + args, 1)

    def batch(name, options, cases):
        files = [f for f, _ in cases]
        expected = [code is None for _, code in cases]
        results = []
        for i, cmd in enumerate(commands):
            proof = d / f'{name}-{i}.jsonl'
            args = [*cmd, '--evidence', proof, *options, *files]
            rows = run(args, 0 if all(expected) else 2)
            if [r['file'] for r in rows] != [f.name for f in files]:
                raise AssertionError((name, 'file order', rows))
            replay = []
            for k, (r, (_, code)) in enumerate(zip(rows, cases), 1):
                codes = {f['code'] for f in r['findings'] if f['level'] == 'error'}
                if r['passed'] is not expected[k-1] or (code and codes.isdisjoint(code.split('|'))):
                    raise AssertionError((name, k, code, r))
                if 'collector.error' in codes:
                    for f in r['findings']:
                        if f['code'] == 'collector.error':
                            del f['detail']  # OS/tool error wording
                else:
                    replay.append(dict(index=k, verified=True, passed=r['passed']))
            data = proof.read_bytes()
            if any(f.name.encode('utf-8') in data for f in files):
                raise AssertionError('filename leaked to evidence')
            records = [json.loads(line) for line in data.splitlines()]
            for record in records:
                del record['digest']  # JSON key order may differ. Both readers verify it.
            for reader in readers:
                if run(reader + [proof]) != replay:
                    raise AssertionError((name, reader, 'offline replay'))
            run(args, 1)
            if proof.read_bytes() != data:
                raise AssertionError('evidence overwritten')
            proof.write_text(json.dumps(dict(records[0], digest='0' * 64)) + '\n')
            run(readers[1-i] + [proof], 2)
            results.append(json.dumps([rows, records], sort_keys=True, allow_nan=False))
        if results[0] != results[1]:
            a, b = results
            pos = next((j for j, pair in enumerate(zip(a, b)) if pair[0] != pair[1]), min(len(a), len(b)))
            raise AssertionError((name, 'JS vs native', [s[max(0, pos-80):pos+80] for s in results]))
        print(f'{name}: {len(files)} reports and cross-replay matched')

    batch('metadata', [profile], [(pulse, None), (cover, None), (cut, None)])
    batch('strict', ['--strict-decode', profile], [
        (cut, None), (d / 'missing.mp4', 'collector.error'), (rotated, 'video.rotation'),
        (d / 'masked.mp4', 'video.duration'), (d / 'masked.mkv', 'video.duration|video.packet_duration'),
        (short, 'video.frame_count|collector.error')])
    batch('sample', [loop], [(pulse, 'frame.motion')])
    batch('scan', ['--scan-motion', '--strict-decode', loop], [(pulse, None)])
    batch('preset', ['kv-loop-1080p'], [(pulse, 'format.duration')])


if __name__ == '__main__':
    with TemporaryDirectory(prefix='framegate-parity-') as directory:
        check(Path(directory), Path(sys.argv[1]).resolve())
