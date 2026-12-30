"""Independent measurements for pinned, single-video full-scan fixtures.

Only decoding and container inspection use the same external tools as FrameGate.
This is an arithmetic oracle, not an independent decoder or a perceptual label.
"""
from fractions import Fraction
from itertools import groupby, pairwise
import json
import math
from operator import sub
from pathlib import Path
import re
import subprocess


W, H = 160, 90
PIXELS = W * H
SCALE = PIXELS * 255


def _run(*args):
    return subprocess.check_output(args, stdin=subprocess.DEVNULL, timeout=180)


def _probe(path, count):
    fields = ('stream=index,time_base,duration,nb_frames,codec_type,codec_name,'
              'width,height,pix_fmt,sample_aspect_ratio,avg_frame_rate,r_frame_rate,'
              'channels,sample_rate:stream_disposition=attached_pic:stream_tags=rotate:'
              'stream_side_data=rotation:format=duration,size:packet=stream_index,pts,duration,flags')
    info = json.loads(_run('ffprobe', '-v', 'error', '-show_entries', fields, '-of', 'json', path))
    tracks, fmt = info['streams'], info['format']
    video, = [s for s in tracks if s['codec_type'] == 'video']
    packets = [p for p in info['packets'] if p['stream_index'] == video['index']]
    missing = sum(p.get('duration', 0) <= 0 for p in packets)
    span = None
    if packets and not missing and all('pts' in p for p in packets):
        start = min(p['pts'] for p in packets)
        end = max(p['pts'] + p['duration'] for p in packets)
        span = float((end - start) * Fraction(video['time_base']))

    # Preserve measured strings in the projected evidence. The numeric
    # summary also exposes the packet span even when the track declares one.
    duration = video.get('duration')
    if duration == 'N/A':
        duration = None
    declared = video.get('nb_frames')
    streams = []
    for track in tracks:
        out = {k: v for k, v in track.items()
               if k not in ('index', 'time_base', 'duration', 'nb_frames', 'tags')}
        out.setdefault('disposition', {})
        if track.get('tags', {}).get('rotate'):
            out['tags'] = {'rotate': track['tags']['rotate']}
        if track is video:
            out['duration'] = duration if duration is not None else span
            if declared not in (None, 'N/A'):
                counts = dict(declared=declared, decoded=count)
                if int(declared) > count:
                    counts.update(packets=len(packets),
                                  discarded=sum('D' in p['flags'] for p in packets))
                out['frame_count'] = counts
            elif duration is not None:
                out['packet_duration'] = span
        streams.append(out)
    metadata = {k: video.get(k) for k in ('width', 'height', 'codec_name', 'pix_fmt',
                                         'avg_frame_rate', 'r_frame_rate', 'sample_aspect_ratio')}
    metadata.update(video_duration=float(duration) if duration is not None else span,
                    packet_duration=span, packets=len(packets), missing_packet_durations=missing,
                    format_duration=float(fmt['duration']), size=path.stat().st_size,
                    audio=[dict(codec_name=s['codec_name'], channels=int(s['channels']),
                                sample_rate=int(s['sample_rate']))
                           for s in tracks if s['codec_type'] == 'audio'])
    if metadata['size'] != int(fmt['size']):
        raise ValueError('ffprobe and filesystem size disagree')
    return metadata, dict(format=fmt, streams=streams)


def _tiles(diff):
    # 8 columns by 5 rows. Sum each 20 x 18 tile of the difference image.
    for y in range(0, H, 18):
        for x in range(0, W, 20):
            yield sum(sum(diff[i:i+20]) for i in range(y*W+x, (y+18)*W+x, W))


def reference(path) -> dict:
    """Decode all frames. Missing packet timing stays unknown, never inferred from fps."""
    path = Path(path).absolute()
    raw = _run('ffmpeg', '-v', 'error', '-xerror', '-i', path, '-map', '0:v:0',
               '-vf', 'scale=160:90:flags=area,format=gray', '-fps_mode', 'passthrough',
               '-f', 'rawvideo', '-pix_fmt', 'gray', '-')
    n, remainder = divmod(len(raw), PIXELS)
    if remainder or n < 3:
        raise ValueError('Expected at least three complete grayscale frames')
    frames = [raw[i:i+PIXELS] for i in range(0, len(raw), PIXELS)]
    runs = [sum(1 for _ in g) for _, g in groupby(frames)]
    hold = max(runs)
    changes = [sum(map(abs, map(sub, a, b))) for a, b in pairwise(frames)]
    distances = []
    tile_peak = 0
    for frame in frames:
        diff = bytes(map(abs, map(sub, frame, frames[0])))
        distances.append(sum(diff))
        tile_peak = max(tile_peak, max(_tiles(diff)))
    middle = max(range(1, n-1), key=distances.__getitem__)
    steps = len(changes)
    scan = dict(count=n, width=W, height=H, interior_index=middle, longest_hold=hold,
                hold_start=sum(runs[:runs.index(hold)]), steps=steps,
                active_steps=sum(d * 1000 > SCALE for d in changes),
                step_p90=sorted(changes)[math.ceil(.9 * steps)-1] / SCALE,
                peak_tile=tile_peak / (20 * 18 * 255), second_delta=sorted(distances)[-2] / SCALE)
    metadata, probe = _probe(path, n)
    if n >= 4:
        probe['second_delta'] = scan['second_delta']
    return dict(file=path.name, metadata=metadata, probe=probe, scan=scan,
                motion_delta=max(distances) / SCALE, seam_delta=distances[-1] / SCALE,
                frames=[list(frames[i]) for i in (0, middle, -1)])


def _same(expected, actual, key):
    if type(expected) is float and type(actual) in (int, float):
        if math.isclose(expected, actual, rel_tol=0, abs_tol=1e-12):
            return
    elif type(expected) is type(actual):
        if isinstance(expected, dict) and expected.keys() == actual.keys():
            for field in expected:
                _same(expected[field], actual[field], f'{key}.{field}')
            return
        if isinstance(expected, list) and len(expected) == len(actual):
            for i, (a, b) in enumerate(zip(expected, actual)):
                _same(a, b, f'{key}[{i}]')
            return
        if not isinstance(expected, (list, dict)) and expected == actual:
            return
    raise ValueError(f'Reference mismatch at {key}')


def check(ref, row, record) -> None:
    """Check one full-scan result and v2 record. Batch code binds order, profile,
    expected labels and strict mode. Use the actual replay readers for digests.
    """
    try:
        if (set(record) != {'version', 'index', 'data', 'report', 'strictDecode', 'digest'}
                or type(record['version']) is not int or record['version'] != 2
                or type(record['index']) is not int or record['index'] < 1
                or type(record['strictDecode']) is not bool
                or not re.fullmatch('[0-9a-f]{64}', record['digest'])):
            raise ValueError('Invalid v2 envelope')
        data = record['data']
        spec = data['profile']
        name = spec['name'] if isinstance(spec, dict) else spec
        _same(dict(profile=spec, frames=ref['frames'], scan=ref['scan'], probe=ref['probe']),
              data, 'evidence.data')
        findings = row['findings']
        if type(findings) is not list or any(
                f['level'] not in ('warning', 'error') or f['code'] == 'collector.error'
                or not isinstance(f['detail'], str) for f in findings):
            raise ValueError('Invalid findings or collector failure')
        report = dict(profile=name, findings=findings,
                      passed=not any(f['level'] == 'error' for f in findings),
                      motion_delta=ref['motion_delta'], seam_delta=ref['seam_delta'])
        _same(report, record['report'], 'evidence.report')
        _same(dict(report, scan=ref['scan'], file=ref['file']), row, 'result')
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError('Malformed result or evidence') from error
