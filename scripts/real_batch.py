"""Run the shipped CLIs on pinned camera originals and controlled 1080p exports."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

from real_media import CORPUS, MANIFEST, deliveries, digest, originals
from real_reference import check, reference


ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'Duplicate JSON field')
    return obj


def lines(data):
    result = [json.loads(line, object_pairs_hook=unique) for line in data.splitlines()]
    json.dumps(result, allow_nan=False)
    return result


def command(args, expected=0):
    p = subprocess.run(args, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=240)
    if p.returncode != expected:
        raise RuntimeError(f'{Path(args[0]).name}: exit {p.returncode}, expected {expected}, '
                           f'stderr {p.stderr[:240]!r}')
    return p.stdout


def emit(label, receipt):
    print('FRAMEGATE_' + label, json.dumps(receipt, sort_keys=True, separators=(',', ':'),
                                           allow_nan=False), flush=True)


def write(path, obj):
    path.write_bytes((json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + '\n').encode())


def verify(ref, label, index, spec, row, record):
    require(record['index'] == index and record['strictDecode'] is True, 'Wrong order or mode')
    require(record['data']['profile'] == spec, 'Wrong contract')
    check(ref, row, record)
    errors = sorted(f['code'] for f in row['findings'] if f['level'] == 'error')
    require(errors == sorted(label['errors']), f"{ref['file']}: unexpected errors {errors}")
    require(row['passed'] is (not label['errors']), 'Verdict mismatch')
    require(row['scan']['count'] == label['frames'], 'Unexpected number of decoded frames')
    if label.get('edit') == 'masked':
        m = ref['metadata']
        require(9.95 <= m['format_duration'] <= 10.05 and abs(m['video_duration']-5) < .01
                and len(m['audio']) == 1, 'Lost the short-picture/long-audio control')
    return errors


def batch(exe, folder, output, contract):
    group = folder.name
    labels = CORPUS[group]
    files = sorted(folder.iterdir())
    require([p.name for p in files] == sorted(labels), 'Unexpected input set')
    spec = CORPUS['original_profile'] if group == 'originals' else 'kv-loop-1080p'
    expected = 2 if any(case['errors'] for case in labels.values()) else 0
    # Keep any absolute paths in temporary storage, outside the artifact.
    dest = output / group
    proof = dest / 'evidence.jsonl'
    start = time.perf_counter_ns()
    text = command([exe, '--strict-decode', '--scan-motion', '--manifest', '--out', dest,
                    '--evidence', proof, contract, folder], expected)
    elapsed = time.perf_counter_ns() - start
    require(text == (dest/'report.txt').read_bytes(), 'Summary differs from saved report')
    manifest = output / (group + '.inputs.local.jsonl')
    manifest_rows = lines(manifest.read_bytes())
    manifest.unlink()
    require(manifest_rows == [dict(index=i, file=str(path)) for i, path in enumerate(files,1)],
            'Input mapping changed')
    js_proof = dest / 'js-evidence.jsonl'
    js = command(['node', 'scripts/preflight.mjs', '--strict-decode', '--scan-motion', '--jsonl',
                  '--evidence', js_proof, contract, *files], expected)
    (dest/'js-results.jsonl').write_bytes(js)
    rows = lines((dest/'results.jsonl').read_bytes())
    records, other = lines(proof.read_bytes()), lines(js_proof.read_bytes())
    count = len(files)
    require(len(rows) == len(records) == len(other) == count, 'Incomplete reports or evidence')
    require(rows == lines(js), 'JS and Native reports disagree')
    cases, replay = [], []
    for i, (path, row, record, js_record) in enumerate(zip(files, rows, records, other), 1):
        label = labels[path.name]
        ref = reference(path)
        errors = verify(ref, label, i, spec, row, record)
        verify(ref, label, i, spec, row, js_record)
        # JSON key order can change the digest. Validate each via both readers.
        replay.append(dict(index=i, verified=True, passed=row['passed']))
        item = dict(group=group, index=i, file=path.name, sha256=digest(path),
                    passed=row['passed'], errors=errors, expected_errors=sorted(label['errors']),
                    frames=row['scan']['count'], interior_index=row['scan']['interior_index'],
                    peak=row['motion_delta'], second=row['scan']['second_delta'], seam=row['seam_delta'],
                    video_seconds=ref['metadata']['video_duration'],
                    container_seconds=ref['metadata']['format_duration'],
                    digest=record['digest'], js_digest=js_record['digest'])
        if group == 'originals':
            require(item['sha256'] == label['sha256'], 'Source changed during inspection')
        emit('CASE', item)
        cases.append(dict(item, metadata=ref['metadata'], scan=ref['scan']))
    for source, evidence in [('native', proof), ('js', js_proof)]:
        for reader, prefix in [('native', [exe, '--replay']), ('js', ['node', 'scripts/replay.mjs'])]:
            raw = command([*prefix, evidence])
            require(lines(raw) == replay, 'Replay omitted or changed a decision')
            (dest/f'{source}-to-{reader}.jsonl').write_bytes(raw)
    receipt = dict(group=group, count=count, passed=sum(r['passed'] for r in rows),
                   rejected=sum(not r['passed'] for r in rows), unavailable=0,
                   strict=True, scan=True, native_elapsed_ns=elapsed, exit=expected,
                   replayed=count*4, results_sha256=digest(dest/'results.jsonl'),
                   evidence_sha256=digest(proof), js_evidence_sha256=digest(js_proof))
    emit('BATCH', receipt)
    return dict(receipt, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=Path)
    parser.add_argument('output', type=Path, help='new report directory')
    parser.add_argument('--cache', type=Path, required=True, help='only reads pinned filenames')
    parser.add_argument('--fetch', action='store_true', help='fetch missing CC0 originals, no overwrites')
    args = parser.parse_args()
    exe = args.exe.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir()
    info = dict(system=platform.system(), release=platform.release(), arch=platform.machine(),
                python=platform.python_version(), sha=os.environ.get('GITHUB_SHA'),
                run_id=os.environ.get('GITHUB_RUN_ID'), binary_sha256=digest(exe),
                manifest_sha256=digest(MANIFEST))
    for tool in ('ffmpeg', 'ffprobe', 'node', 'moonc'):
        info[tool] = command([tool, '-version' if tool.startswith('ff') else '-v']).decode().splitlines()[0]
    emit('HOST', info)
    with tempfile.TemporaryDirectory(prefix='framegate-field-') as tmp:
        temp = Path(tmp).resolve()
        media, exports = temp/'originals', temp/'deliveries'
        originals(media, args.cache, args.fetch)
        contract = temp/'field.json'
        write(contract, CORPUS['original_profile'])
        a = batch(exe, media, output, contract)
        deliveries(media, exports)
        b = batch(exe, exports, output, 'kv-loop-1080p')
    require(not list(output.rglob('*.local.jsonl')), 'Unexpected local manifest')
    files = {p.relative_to(output).as_posix(): digest(p) for p in output.rglob('*') if p.is_file()}
    write(output/'receipt.json', dict(host=info, batches=[a,b], artifacts=files))
    emit('DONE', dict(sha=info['sha'], receipt_sha256=digest(output/'receipt.json'),
                       records=a['count']+b['count'], replays=a['replayed']+b['replayed']))


if __name__ == '__main__':
    main()
