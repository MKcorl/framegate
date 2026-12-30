"""Prepare independent observations before running a FrameGate command."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import subprocess
import time

from holdout_oracle import observe
from real_media import digest, download

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'examples/holdout.json'
SOURCES = json.loads(MANIFEST.read_bytes())['sources']


def write(p, data):
    with p.open('x', encoding='utf8', newline='\n') as out:
        json.dump(data, out, indent=2, sort_keys=True, allow_nan=False)
        out.write('\n')


def gray(p):
    return subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-threads:v', '1', '-filter_threads', '1',
        '-protocol_whitelist', 'file,pipe', '-format_whitelist', 'matroska', '-noautorotate',
        '-i', p, '-map', '0:v:0', '-vf', 'scale=160:90:flags=area,format=gray',
        '-fps_mode', 'passthrough', '-frames:v', '2331', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'
    ], timeout=180)


def sheet(src, count, dst):
    # Nine uniformly spaced source frame indices, including both endpoints.
    picks = sorted({k * (count - 1) // 8 for k in range(9)})
    if len(picks) != 9:
        raise ValueError('Too few frames for sheet')
    keep = '+'.join(f'eq(n,{i})' for i in picks)
    graph = (f"select='{keep}',scale=320:240:force_original_aspect_ratio=decrease,"
             'pad=320:240:(ow-iw)/2:(oh-ih)/2,setsar=1,tile=3x3:padding=2:color=gray')
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-n', '-i', src, '-map', '0:v:0',
                    '-vf', graph, '-frames:v', '1', '-update', '1', dst], timeout=180, check=True)
    if not dst.is_file():
        raise ValueError('Sheet export failed')


def prepare(media, out, fetch, sheets):
    if len(SOURCES) != 17 or len({m['sha256'] for m in SOURCES.values()}) != 17:
        raise ValueError('Expected 17 distinct original files')
    media.mkdir(exist_ok=True)
    for name, spec in SOURCES.items():
        if Path(name).name != name or not name.endswith('.webm'):
            raise ValueError('Unexpected cache name')
        src = media / name
        if fetch and not src.exists():
            buf = download(spec)
            with src.open('xb') as f:
                f.write(buf)
            time.sleep(1)
        if (src.is_symlink() or not src.is_file() or src.stat().st_size != spec['bytes']
                or digest(src) != spec['sha256']):
            raise ValueError('Missing or changed file ' + name)
    if set(p.name for p in media.iterdir()) != set(SOURCES):
        raise ValueError('Use a dedicated media directory')
    out.mkdir()
    (out / 'raw').mkdir()
    if sheets:
        (out / 'sheets').mkdir()
    order = sorted(SOURCES)
    random.Random(31719).shuffle(order)
    data, index = {}, {}
    for i, name in enumerate(order, 1):
        key = f'v{i:02}'
        src = media / name
        case = observe(src)
        if case['sha256'] != SOURCES[name]['sha256']:
            raise ValueError('Recording changed')
        raw = gray(src)
        if len(raw) != case['frame_count'] * 14400:
            raise ValueError('Frame count differs')
        (out / 'raw' / (key + '.gray')).write_bytes(raw)
        if sheets:
            sheet(src, case['frame_count'], out / 'sheets' / (key + '.png'))
        data[name] = case
        index[key] = dict(file=name, frames=case['frame_count'], sha256=hashlib.sha256(raw).hexdigest())
        print(key, 'prepared', flush=True)
    write(out / 'oracle.json', data)
    write(out / 'inputs.json', index)
    print('oracle SHA256', digest(out / 'oracle.json'))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('media', type=Path)
    cli.add_argument('out', type=Path)
    cli.add_argument('--fetch', action='store_true', help='fetch missing CC0 files, about 41 MB')
    cli.add_argument('--sheets', action='store_true', help='also produce blinded visual panels')
    args = cli.parse_args()
    prepare(args.media.resolve(), args.out.resolve(), args.fetch, args.sheets)
