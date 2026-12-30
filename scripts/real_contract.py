"""External completeness checks for the field suite, independent of CLI output."""
import json


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Duplicate JSON field')
    return obj


def exact(left, right):
    # Python considers True == 1. Our JSON interfaces distinguish them.
    return (json.dumps(left, sort_keys=True, allow_nan=False) ==
            json.dumps(right, sort_keys=True, allow_nan=False))


def lines(data):
    result = [json.loads(line, object_pairs_hook=unique) for line in data.splitlines()]
    json.dumps(result, allow_nan=False)
    return result


def corpus(data):
    spec = json.loads(data, object_pairs_hook=unique)
    expected = {'fish.webm', 'insect.webm', 'leaves.webm', 'mill.webm'}
    edits = {
        'cut.mp4': ('leaves.webm', 'cut'),
        'freeze.mp4': ('fish.webm', 'freeze'),
        'loop-a.mp4': ('mill.webm', 'loop'),
        'loop-b.mp4': ('insect.webm', 'loop'),
        'masked.mp4': ('mill.webm', 'masked'),
    }
    actual = {k: (v['input'], v['edit']) for k, v in spec['deliveries'].items()}
    if set(spec['originals']) != expected or actual != edits:
        raise ValueError('Field sources or control recipes changed')
    return spec


def totals(originals, deliveries):
    for batch, expected in ((originals, (4, 1, 3, 16)), (deliveries, (5, 2, 3, 20))):
        if not exact([batch[k] for k in ('count', 'passed', 'rejected', 'replayed')], expected):
            raise ValueError('Unexpected field coverage or decision counts')
