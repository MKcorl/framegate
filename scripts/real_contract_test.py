"""Negative controls for the field harness. No media, network or build required."""
import json
import unittest

from real_contract import corpus, exact, lines, totals
from real_media import MANIFEST


class FieldContract(unittest.TestCase):
    def test_duplicate_keys(self):
        for read in (lines, corpus):
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                read(b'{"outer":{"index":1,"index":1}}')

    def test_replay_types(self):
        row = dict(index=1, verified=True, passed=False)
        self.assertTrue(exact([row], [dict(reversed(list(row.items())))]))
        for change in [dict(index=True), dict(verified=1), dict(passed=0)]:
            self.assertFalse(exact([row], [dict(row, **change)]))

    def test_deleted_input(self):
        for group in ('originals', 'deliveries'):
            for name in corpus(MANIFEST.read_bytes())[group]:
                data = json.loads(MANIFEST.read_bytes())
                del data[group][name]
                with self.assertRaises(ValueError):
                    corpus(json.dumps(data))

    def test_substitute_control(self):
        data = json.loads(MANIFEST.read_bytes())
        data['deliveries']['masked.mp4'] = data['deliveries']['loop-a.mp4']
        with self.assertRaises(ValueError):
            corpus(json.dumps(data))

    def test_lost_replay_or_case(self):
        a = dict(count=4, passed=1, rejected=3, replayed=16)
        b = dict(count=5, passed=2, rejected=3, replayed=20)
        totals(a, b)
        for change in [dict(replayed=19), dict(count=4, rejected=2, replayed=16)]:
            with self.assertRaises(ValueError):
                totals(a, dict(b, **change))


if __name__ == '__main__':
    unittest.main()
