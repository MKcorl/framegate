"""Measure local, single-video, unrotated WebM recordings without product output.

Physical labels describe 320 x 180 grayscale differences, not perceived quality.
Only the 320 x 180 pass can assign them. The smaller pass is a scale control.
"""
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import numpy as np


MAX_FRAMES = (32 * 1024 * 1024) // (160 * 90)
LOCAL = ('-protocol_whitelist', 'file,pipe', '-format_whitelist', 'matroska')


def _read(tool, *args):
    try:
        return subprocess.check_output([tool, '-v', 'error', *args], timeout=180,
                                       stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        raise ValueError(f'{tool} failed or timed out') from None


def _number(value):
    if value in (None, 'N/A', '0/0'):
        return None
    number = float(Fraction(value))
    if not math.isfinite(number):
        raise ValueError('Non-finite measurement')
    return number


def _metadata(path):
    fields = ('format=format_name,duration,size:stream=index,codec_type,codec_name,width,'
              'height,pix_fmt,avg_frame_rate,r_frame_rate,sample_aspect_ratio,time_base,'
              'duration,sample_rate,channels:stream_disposition=attached_pic:'
              'stream_tags=rotate:stream_side_data=rotation')
    info = json.loads(_read('ffprobe', *LOCAL, '-show_entries', fields, '-of', 'json', path))
    streams, fmt = info['streams'], info['format']
    videos = [s for s in streams if s['codec_type'] == 'video']
    if ('webm' not in fmt['format_name'].split(',') or len(videos) != 1
            or videos[0].get('disposition', {}).get('attached_pic')):
        raise ValueError('Expected one playable WebM video track and no cover image')
    video = videos[0]
    angles = [video.get('tags', {}).get('rotate', 0)]
    angles.extend(s['rotation'] for s in video.get('side_data_list', []) if 'rotation' in s)
    if any(_number(angle) != 0 for angle in angles):
        raise ValueError('Rotated recordings are outside this reference set')
    meta = {k: video.get(k) for k in ('width', 'height', 'codec_name', 'pix_fmt',
                                     'avg_frame_rate', 'r_frame_rate', 'sample_aspect_ratio')}
    meta.update(size=int(fmt['size']), format_duration=_number(fmt.get('duration')),
                video_duration=_number(video.get('duration')), time_base=video['time_base'],
                fps=_number(video.get('avg_frame_rate')),
                audio=[dict(codec_name=s['codec_name'], channels=int(s['channels']),
                            sample_rate=int(s['sample_rate']))
                       for s in streams if s['codec_type'] == 'audio'])
    return meta


def _timing(path, time_base):
    info = json.loads(_read('ffprobe', *LOCAL, '-select_streams', 'v:0',
                            '-show_entries', 'packet=pts,duration', '-of', 'json', path))
    packets = info.get('packets', [])
    missing = sum(p.get('duration', 0) <= 0 for p in packets)
    span = None
    if packets and not missing and all('pts' in p for p in packets):
        first = min(p['pts'] for p in packets)
        end = max(p['pts'] + p['duration'] for p in packets)
        span = float((end - first) * Fraction(time_base))
    return dict(packets=len(packets), missing_packet_durations=missing, packet_duration=span)


def _measure(path, width, height):
    # Decode one extra frame to distinguish a valid maximum from a longer clip.
    raw = _read('ffmpeg', '-nostdin', '-xerror', '-threads:v', '1', '-filter_threads', '1',
                *LOCAL, '-noautorotate', '-i', path, '-map', '0:v:0',
                '-vf', f'scale={width}:{height}:flags=area,format=gray',
                '-fps_mode', 'passthrough', '-frames:v', str(MAX_FRAMES + 1),
                '-f', 'rawvideo', '-pix_fmt', 'gray', '-')
    pixels = width * height
    count, remainder = divmod(len(raw), pixels)
    if remainder or not 3 <= count <= MAX_FRAMES:
        raise ValueError(f'Expected 3 to {MAX_FRAMES} complete decoded frames')
    planes = np.frombuffer(raw, dtype=np.uint8).reshape(count, pixels)
    totals = np.empty(count, dtype=np.int64)
    # Promote before subtraction. Work on small blocks to limit scratch memory.
    for i in range(0, count, 16):
        delta = np.subtract(planes[i:i+16], planes[0], dtype=np.int16)
        totals[i:i+16] = np.abs(delta).sum(axis=1, dtype=np.int64)
    denominator = pixels * 255
    mad = (totals / denominator).tolist()
    peak = int(totals.argmax())  # zero-based, earliest tie, endpoints included
    return dict(width=width, height=height, mad=mad, peak=mad[peak], peak_frame=peak,
                second_delta=sorted(mad)[-2], seam=mad[-1]), int(totals[peak]), int(totals[-1])


def observe(path: Path) -> dict:
    """Return JSON-safe source measurements without input names or paths."""
    path = Path(path).absolute()
    if not path.is_file():
        raise ValueError('Expected a local recording')
    before = path.stat()
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    metadata = _metadata(path)
    reference, peak, seam = _measure(path, 320, 180)
    # Inclusive 0.05 and 0.015 thresholds in exact integer arithmetic.
    scale = 320 * 180 * 255
    moving = peak * 100 >= 5 * scale
    closed = seam * 1000 <= 15 * scale
    labels = dict(motion=moving, seam=closed, combined=moving and closed)
    control, _, _ = _measure(path, 160, 90)
    count = len(reference['mad'])
    if len(control['mad']) != count:
        raise ValueError('Resolution passes disagree on frame count')
    metadata.update(_timing(path, metadata['time_base']))
    after = path.stat()
    if (before.st_size != metadata['size'] or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns or not os.path.samestat(before, after)):
        raise ValueError('Recording changed during observation')
    return dict(sha256=digest.hexdigest(), frame_count=count, metadata=metadata,
                reference320=reference, control160=control, labels=labels)


if __name__ == '__main__':
    print(json.dumps([observe(Path(p)) for p in sys.argv[1:]], allow_nan=False))
