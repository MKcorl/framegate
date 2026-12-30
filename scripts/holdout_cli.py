"""Compare native directory inspection with an existing, filename-keyed observe() JSON.

Usage: python scripts/holdout_cli.py EXE WEBM_DIR ORACLE.json NEW_OUTPUT
Exit 0 means agreement, 2 means recorded differences, 1 means a broken experiment.
"""
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


PROFILE = Path(__file__).resolve().parents[1] / 'examples/field-batch.json'
TOLERANCE = 1e-12


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def parse(raw):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), 'Duplicate JSON key')
        return obj
    obj = json.loads(raw, object_pairs_hook=unique)
    json.dumps(obj, allow_nan=False)
    return obj


def write(path, obj):
    path.write_bytes((json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode())


def same(a, b):
    # Python's equality treats true as 1, which can mask a malformed index or verdict.
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def expected(ref, spec):
    """Single-video WebM recordings. Stream duration takes precedence over packet span.
    WebM has no declared frame count here, so a declared duration also needs the packet check.
    """
    m, c, n = ref['metadata'], ref['control160'], ref['frame_count']
    require((c['width'], c['height']) == (160, 90) and len(c['mad']) == n >= 3, 'Bad control')
    scores = dict(motion_delta=c['peak'], second_delta=c['second_delta'], seam_delta=c['seam'])
    lo, hi = spec['duration_min'], spec['duration_max']
    declared, packets = m['video_duration'], m['packet_duration']
    duration = declared if declared is not None else packets
    fps, sar = m['fps'], m['sample_aspect_ratio']
    square = sar in (None, '', 'N/A', '0:1')
    if not square:
        x, _, y = sar.partition(':')
        square = x.isdigit() and y.isdigit() and int(x) == int(y) > 0
    motion = c['peak'] >= spec['motion_min']
    rules = {
        'format.duration': m['format_duration'] is not None and lo <= m['format_duration'] <= hi,
        'format.size': 1 <= m['size'] <= spec['max_bytes'],
        'video.duration': duration is not None and lo <= duration <= hi,
        'video.packet_duration': declared is None or (packets is not None and lo <= packets <= hi),
        'video.height': m['height'] == spec['height'],
        'video.width': m['width'] == spec['width'],
        'video.codec': m['codec_name'] == spec['video_codec'],
        'video.pix_fmt': m['pix_fmt'] == spec['pixel_format'],
        'video.fps': fps is not None and spec['fps'] - .001 <= fps <= spec['fps'] + .001,
        'video.sar': square,
        'audio.required': bool(m['audio']),
        'frame.motion': motion,
        'frame.isolated': n < 4 or not motion or c['second_delta'] >= spec['motion_min'],
        'frame.seam': c['seam'] <= spec['seam_max'],
    }
    errors = [code for code, ok in rules.items() if not ok]
    for audio in m['audio']:
        if audio['codec_name'] in ('', 'unknown', None):
            errors.append('audio.codec')
        for field in ('channels', 'sample_rate'):
            if type(audio[field]) is not int or audio[field] <= 0:
                errors.append('audio.' + field)
    return dict(frame_count=n, **scores, errors=sorted(errors), passed=not errors), set(rules)


def compare(name, ref, prediction, row):
    require(all(f['level'] in ('warning', 'error') and
                (f['code'] != 'collector.error' or f['level'] == 'error')
                for f in row['findings']), 'Malformed finding')
    errors = sorted(f['code'] for f in row['findings'] if f['level'] == 'error')
    require(row['passed'] is (not errors), 'Inconsistent verdict')
    scan = row.get('scan', {})
    actual = dict(frame_count=scan.get('count'), motion_delta=row.get('motion_delta'),
                  second_delta=scan.get('second_delta'), seam_delta=row.get('seam_delta'),
                  errors=errors, passed=row['passed'])
    differences = []
    for key in ('motion_delta', 'second_delta', 'seam_delta'):
        value = actual[key]
        if type(value) not in (int, float) or not math.isclose(
                prediction[key], value, abs_tol=TOLERANCE, rel_tol=0):
            differences.append(key)
    if type(actual['frame_count']) is not int or actual['frame_count'] != prediction['frame_count']:
        differences.append('frame_count')
    wanted, found = Counter(prediction['errors']), Counter(errors)
    return dict(file=name, sha256=ref['sha256'], labels320=ref['labels'], expected=prediction,
                actual=actual, missing=sorted((wanted-found).elements()),
                unexpected=sorted((found-wanted).elements()), score_diffs=differences)


def run(exe, media, oracle, output):
    raw = oracle.read_bytes()
    refs = parse(raw)
    files = sorted(media.iterdir(), key=lambda p: p.name.encode('utf-16-be'))
    require(files and all(p.is_file() and not p.is_symlink() and p.suffix.lower() == '.webm'
                          for p in files), 'Expected only regular WebM files')
    names = [p.name for p in files]
    require(set(names) == set(refs), 'Directory does not match independent observations')
    spec = dict(parse(PROFILE.read_bytes())['original_profile'], motion_min=.05, seam_max=.015)
    require(spec['audio_policy'] == 'require', 'Unexpected audio policy')
    predictions, rules = {}, {'audio.codec', 'audio.channels', 'audio.sample_rate', 'collector.error'}
    for p in files:
        predictions[p.name], checked = expected(refs[p.name], spec)
        rules.update(checked)
        require(digest(p) == refs[p.name]['sha256'], 'Oracle source hash mismatch')
    output.mkdir()
    profile = output / 'profile.json'
    write(profile, spec)
    with tempfile.TemporaryDirectory(prefix='framegate-holdout-') as tmp:
        dest = Path(tmp) / 'results'
        proof = dest / 'evidence.jsonl'
        result = subprocess.run([exe, '--strict-decode', '--scan-motion', '--manifest',
                                 '--out', dest, '--evidence', proof, profile, media],
                                capture_output=True, stdin=subprocess.DEVNULL, timeout=600)
        require(result.returncode in (0, 2), 'Native batch setup failed')
        require(result.stdout and result.stdout == (dest/'report.txt').read_bytes(), 'Bad summary')
        manifest = dest.with_suffix('.inputs.local.jsonl').read_bytes()
        require(same([parse(s) for s in manifest.splitlines()],
                     [dict(index=i, file=str(p)) for i, p in enumerate(files, 1)]), 'Unexpected manifest')
        rows = [parse(s) for s in (dest/'results.jsonl').read_bytes().splitlines()]
        require([r['file'] for r in rows] == names, 'Incomplete or unordered batch')
        require(result.returncode == (0 if all(r['passed'] for r in rows) else 2), 'Wrong batch exit')
        cases = [compare(k, refs[k], predictions[k], row) for k, row in zip(names, rows)]
        replay = []
        with proof.open('rb') as stream:
            for i, row in enumerate(rows, 1):
                if 'collector.error' in cases[i-1]['actual']['errors']:
                    continue
                record = parse(stream.readline())
                report = {k: v for k, v in row.items() if k not in ('file', 'scan')}
                require(same(record['index'], i) and record['strictDecode'] is True and
                        same(record['data']['profile'], spec) and same(record['data']['scan'], row['scan'])
                        and same(record['report'], report),
                        'Evidence does not match the inspected file')
                replay.append(dict(index=i, verified=True, passed=row['passed']))
            require(not stream.read(1), 'Extra evidence')
        if replay:
            verified = subprocess.check_output([exe, '--replay', proof], stdin=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL, timeout=600)
            require(same([parse(s) for s in verified.splitlines()], replay), 'Replay mismatch')
            (output/'replay.jsonl').write_bytes(verified)
        for p in files:
            require(digest(p) == refs[p.name]['sha256'], 'Input changed during inspection')
        # The absolute-path input map stays in the temporary directory.
        for name in ('results.jsonl', 'report.txt', 'evidence.jsonl'):
            shutil.copyfile(dest/name, output/name)
    rules.update(code for c in cases for code in c['actual']['errors'])
    by_rule = {code: dict(expected=sum(c['expected']['errors'].count(code) for c in cases),
                          actual=sum(c['actual']['errors'].count(code) for c in cases),
                          missing=[c['file'] for c in cases if code in c['missing']],
                          unexpected=[c['file'] for c in cases if code in c['unexpected']])
               for code in sorted(rules)}
    mismatches = [c['file'] for c in cases if c['missing'] or c['unexpected'] or c['score_diffs']]
    report = dict(profile=spec, exe_sha256=digest(exe), oracle_sha256=hashlib.sha256(raw).hexdigest(),
                  native_exit=result.returncode, tolerance=TOLERANCE, count=len(files), replayed=len(replay),
                  mismatches=mismatches, by_rule=by_rule, cases=cases)
    write(output/'check.json', report)
    print(json.dumps(dict(count=len(files), native_exit=result.returncode, mismatches=len(mismatches))))
    return 2 if mismatches else 0


if __name__ == '__main__':
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    sys.exit(run(*(Path(arg).resolve() for arg in sys.argv[1:])))
