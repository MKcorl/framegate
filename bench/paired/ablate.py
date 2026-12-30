"""Score the 17 locked originals, separately from controlled edits.

python -I -B -X utf8 bench/paired/ablate.py PATH_TO_CHECK_JSON NEW_OUTPUT_JSON
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics


HERE = Path(__file__).resolve().parent
LOCKED = {
    'inputs': 'fa33a080f07ab68f06d8127e120e7e09ef144f053705959a98cbc03c5bb7407e',
    'oracle': '47d3ddaccedbaa5c925703219db8769c30776d79506128cf59b2ed6a491683b2',
    'visual': '0d8cea67fa42b8f8312db4e8e035c00b1c3eb083a9e62c73ad58b2f1b1af79a2',
}
MOTION, SEAM, TOL = .05, .015, 1e-12
RULES = ('motion', 'seam', 'combined')
METHODS = ('five320', 'full320_peak', 'five160', 'full160_peak', 'full160_two', 'cli160')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'Duplicate JSON field')
    return result


def read(path, lock=None):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    require(lock is None or digest == lock, f'Changed frozen input {path.name}')
    data = json.loads(raw, object_pairs_hook=unique)
    json.dumps(data, allow_nan=False)
    return data, digest


def indexed(items, field, keys):
    result = {item[field]: item for item in items}
    require(len(result) == len(items) and set(result) == set(keys), f'Invalid {field} roster')
    return result


def verdict(motion, seam):
    both = None if motion is None or seam is None else motion and seam
    return dict(motion=motion, seam=seam, combined=both)


def consensus(a, b):
    def agreed(field, positive):
        x, y = a[field], b[field]
        require({x, y} <= {'yes', 'no', 'uncertain'}, 'Invalid visual vote')
        return x == positive if x == y and x != 'uncertain' else None
    return verdict(agreed('motion', 'yes'), agreed('jump', 'no'))


def scores(record, indices):
    mad = record['mad']
    peak = max(mad)
    second = sorted(mad)[-2]  # Count tied peaks once for each qualifying frame.
    require((peak, mad.index(peak), second, mad[-1]) ==
            (record['peak'], record['peak_frame'], record['second_delta'], record['seam']),
            'Invalid frozen MAD summary')
    return dict(five_peak=max(mad[i] for i in indices), peak=peak, second_delta=second,
                seam=mad[-1], qualifying_frames=sum(d >= MOTION for d in mad))


def verify_cli(name, case, ref, control):
    """Compute expected frame errors from the control curve, not check.json's expected block."""
    actual = case['actual']
    require(case['sha256'] == ref['sha256'] and case['labels320'] == ref['labels'],
            f'{name} source or label mismatch')
    require(not case['missing'] and not case['unexpected'] and not case['score_diffs'],
            f'{name} reported CLI mismatch')
    require(type(actual['frame_count']) is int and actual['frame_count'] == ref['frame_count'],
            f'{name} wrong frame count')
    for key, measure in [('motion_delta', 'peak'), ('seam_delta', 'seam'),
                         ('second_delta', 'second_delta')]:
        value = actual[key]
        require(type(value) in (float, int) and
                math.isclose(value, control[measure], rel_tol=0, abs_tol=TOL),
                f'{name} {key} differs from control160')
    errors = actual['errors']
    require('collector.error' not in errors and actual['passed'] is (not errors),
            f'{name} failed collection or inconsistent CLI verdict')
    found = sorted(code for code in errors if code.startswith('frame.'))
    expected = []
    if control['peak'] < MOTION:
        expected.append('frame.motion')
    elif control['second_delta'] < MOTION:
        expected.append('frame.isolated')
    if control['seam'] > SEAM:
        expected.append('frame.seam')
    require(found == expected, f'{name} expected {expected}, got {found}')
    # Derive the product prediction from emitted error codes, ignoring metadata failures.
    return verdict(not {'frame.motion', 'frame.isolated'}.intersection(found),
                   'frame.seam' not in found), found


def evaluate(key, entry, ref, reviews, case):
    name, count = entry['file'], entry['frames']
    require(count == ref['frame_count'] and count >= 5, f'{name} invalid length')
    picks = [k * (count - 1) // 4 for k in range(5)]
    predictions, values = {}, {}
    for width, field in [(320, 'reference320'), (160, 'control160')]:
        curve = ref[field]
        require((curve['width'], curve['height'], len(curve['mad'])) ==
                (width, width * 9 // 16, count), f'{name} wrong MAD geometry')
        m = values[field] = scores(curve, picks)
        closed = m['seam'] <= SEAM
        predictions[f'five{width}'] = verdict(m['five_peak'] >= MOTION, closed)
        predictions[f'full{width}_peak'] = verdict(m['peak'] >= MOTION, closed)
    require(predictions['full320_peak'] == ref['labels'], f'{name} physical labels changed')
    c = values['control160']
    predictions['full160_two'] = verdict(c['qualifying_frames'] >= 2, c['seam'] <= SEAM)
    predictions['cli160'], errors = verify_cli(name, case, ref, c)
    require(predictions['cli160'] == predictions['full160_two'], f'{name} CLI decision mismatch')
    votes = {r: table[key] for r, table in reviews.items()}
    labels = dict(physical320=ref['labels'], visual_consensus=consensus(**votes))
    return dict(id=key, file=name, sha256=ref['sha256'], frames=count, five_indices=picks,
                scores=values, votes=votes, labels=labels, predictions=predictions,
                cli_frame_errors=errors, cli_actual=case['actual'])


def confusion(rows, source, method, rule):
    fp, fn, excluded = [], [], []
    positives = negatives = 0
    for row in rows:
        truth = row['labels'][source][rule]
        predicted = row['predictions'][method][rule]
        if truth is None:
            excluded.append(row['file'])
        elif truth:
            positives += 1
            if not predicted:
                fn.append(row['file'])
        else:
            negatives += 1
            if predicted:
                fp.append(row['file'])
    return dict(n=positives + negatives, excluded=excluded,
                tp=positives-len(fn), tn=negatives-len(fp),
                fp=len(fp), fp_denominator=negatives, fp_files=fp,
                fp_rate=len(fp) / negatives if negatives else None,
                fn=len(fn), fn_denominator=positives, fn_files=fn,
                fn_rate=len(fn) / positives if positives else None)


def paired(rows, start, end):
    # Same-file decision changes separate sampling, resolution and policy effects.
    changes = {}
    for rule in RULES:
        flips = [r for r in rows if r['predictions'][start][rule] != r['predictions'][end][rule]]
        changes[rule] = dict(n=len(rows),
                             gained=[r['file'] for r in flips if r['predictions'][end][rule]],
                             lost=[r['file'] for r in flips if not r['predictions'][end][rule]])
    return changes


def peak_loss(rows, resolution):
    # Even when decisions agree, sparse sampling can understate the peak.
    losses = {r['file']: r['scores'][resolution]['peak'] - r['scores'][resolution]['five_peak']
              for r in rows}
    worst = max(losses.values())
    return dict(n=len(losses), understated=sum(loss > 0 for loss in losses.values()),
                mean=statistics.mean(losses.values()), maximum=worst,
                worst_files=[name for name, loss in losses.items() if loss == worst])


def analyze(check_path):
    inputs, oracle, visual = [read(HERE / 'results' / (k + '.json'), h)[0]
                              for k, h in LOCKED.items()]
    check, check_hash = read(check_path)
    require(set(inputs) == {f'v{i:02}' for i in range(1, 18)} and
            sorted(i['file'] for i in inputs.values()) == sorted(oracle), 'Incomplete roster')
    require(check['oracle_sha256'] == LOCKED['oracle'] and check['count'] == check['replayed'] == 17
            and not check['mismatches'] and check['tolerance'] == TOL, 'Expected complete CLI check')
    require((check['profile']['motion_min'], check['profile']['seam_max']) == (MOTION, SEAM),
            'Unexpected CLI thresholds')
    reviews = {k: indexed(visual[k], 'id', inputs) for k in ('a', 'b')}
    actual = indexed(check['cases'], 'file', oracle)
    rows = [evaluate(key, item, oracle[item['file']], reviews, actual[item['file']])
            for key, item in sorted(inputs.items())]
    require(check['native_exit'] == (0 if all(r['cli_actual']['passed'] for r in rows) else 2),
            'Unexpected native exit status')
    counts = Counter(code for row in rows for code in row['cli_frame_errors'])
    for code in ('frame.motion', 'frame.isolated', 'frame.seam'):
        require(counts[code] == check['by_rule'][code]['actual'], f'{code} count mismatch')
    aggregate = {source: {method: {rule: confusion(rows, source, method, rule) for rule in RULES}
                          for method in METHODS} for source in ('physical320', 'visual_consensus')}
    contrasts = [('five320', 'full320_peak'), ('five160', 'full160_peak'),
                 ('five160', 'five320'), ('full160_peak', 'full320_peak'),
                 ('full160_peak', 'full160_two'), ('full160_two', 'cli160')]
    transitions = {a + '_to_' + b: paired(rows, a, b) for a, b in contrasts}
    no_jump = [dict(id=r['id'], file=r['file'], physical_seam=r['scores']['reference320']['seam'],
                    cli_seam=r['cli_actual']['seam_delta'], cli_accepts_seam=r['predictions']['cli160']['seam'])
               for r in rows if r['labels']['visual_consensus']['seam'] is True]
    return dict(count=len(rows), frames=sum(r['frames'] for r in rows),
                input_sha256={**LOCKED, 'check': check_hash},
                exe_sha256=check['exe_sha256'], motion_min=MOTION, seam_max=SEAM,
                interpretation=[
                    'Positive means accepted. Combined requires motion and matching endpoints only.',
                    'physical320 and full320_peak use the same definition. Their agreement is by construction.',
                    'Five samples use floor(k*(count-1)/4) on each locked MAD curve, not the 32x18 CLI mode.',
                    'full160_two requires two qualifying frames. cli160 uses emitted frame errors only.',
                    visual['method'],
                    'Visual seam positive means no obvious jump. Disagreement or uncertainty excludes that rule.',
                    'Missing classes have null rates. Gained and lost refer to acceptances, not accuracy.'],
                aggregate=aggregate, transitions=transitions, visual_no_jump=no_jump,
                isolated160=[r['file'] for r in rows if r['scores']['control160']['qualifying_frames'] == 1],
                five_sample_peak_loss={k: peak_loss(rows, k) for k in ('reference320', 'control160')},
                cases=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('check', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = analyze(args.check)
    with args.output.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write('\n')
    for source, methods in report['aggregate'].items():
        for rule, m in methods['cli160'].items():
            rates = []
            for key in ('fp', 'fn'):
                denominator = m[key + '_denominator']
                fraction = f'{m[key]}/{denominator}' if denominator else 'N/A (denominator 0)'
                rates.append(f'{key.upper()} {fraction}')
            print(source, rule, *rates)
