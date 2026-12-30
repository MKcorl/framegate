"""Prepare a fixed CC0 corpus. Only the explicit download mode needs network."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import time
import urllib.error
import urllib.request

from real_contract import corpus

MANIFEST = Path(__file__).resolve().parents[1] / 'examples/field-batch.json'
CORPUS = corpus(MANIFEST.read_bytes())


def digest(path):
    with path.open('rb') as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
        return h.hexdigest()


def download(spec):
    url = spec['source']
    if not url.startswith('https://upload.wikimedia.org/wikipedia/commons/'):
        raise ValueError('Expected Wikimedia Commons original')
    request = urllib.request.Request(url, headers={
        'User-Agent': 'FrameGateQC/0.3 (https://github.com/MKcorl/framegate; CC0 regression samples)'
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                data = response.read(spec['bytes'] + 1)
            if len(data) != spec['bytes'] or hashlib.sha256(data).hexdigest() != spec['sha256']:
                raise ValueError('Unexpected media bytes or digest')
            return data
        except urllib.error.HTTPError as exc:
            if exc.code not in (502, 503, 504) or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(2 ** (attempt + 1))


def originals(folder, cache, fetch):
    folder.mkdir()
    if fetch:
        cache.mkdir(parents=True, exist_ok=True)
    for name, spec in CORPUS['originals'].items():
        path = cache / name
        if fetch and not path.exists():
            data = download(spec)
            with path.open('xb') as f:
                f.write(data)
            time.sleep(1)
        if not path.is_file() or path.stat().st_size != spec['bytes'] or digest(path) != spec['sha256']:
            raise ValueError('Missing or mismatched original: ' + name)
        shutil.copyfile(path, folder / name)


def deliveries(source, folder):
    # These are controlled derivatives, not additional independent recordings.
    # Reverse at source resolution so the buffer holds at most 150 small frames.
    folder.mkdir()
    for name, spec in CORPUS['deliveries'].items():
        edit = spec['edit']
        args = ['ffmpeg', '-nostdin', '-n', '-v', 'error', '-xerror', '-i', source/spec['input']]
        if edit == 'masked':
            args += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo:d=10']
        if edit in ('loop', 'masked'):
            half = 75 if edit == 'masked' else 150
            graph = (f'[0:v:0]trim=end_frame={half},setpts=PTS-STARTPTS,split[a][b];'
                     '[b]reverse[rev];[a][rev]concat=n=2:v=1:a=0,')
        elif edit in ('freeze', 'cut'):
            length = 1 if edit == 'freeze' else 60
            graph = f'[0:v:0]trim=end_frame={length},tpad=stop_mode=clone:stop={300-length},'
        else:
            raise ValueError('Unknown edit')
        graph += ('settb=1/30,setpts=N,scale=1920:1080:force_original_aspect_ratio=decrease,'
                  'pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1[out]')
        args += ['-filter_complex_threads', '2', '-filter_complex', graph, '-map', '[out]']
        if edit == 'masked':
            args += ['-map', '1:a:0', '-c:a', 'aac']
        else:
            # CFR can duplicate the final frame to cover a long source packet.
            # Do not use this output-wide stop for the audio overhang control.
            args += ['-frames:v', '300']
        args += ['-map_metadata', '-1', '-r', '30', '-fps_mode', 'cfr',
                 '-threads:v', '2', '-c:v', 'libx264', '-preset', 'ultrafast',
                 '-crf', '18', '-pix_fmt', 'yuv420p', folder/name]
        subprocess.run(args, timeout=120, check=True)
