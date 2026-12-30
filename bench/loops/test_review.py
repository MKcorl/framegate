"""Offline archive and drift tests. All mutations use disposable copies."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review


ARCHIVE = review.HERE / "results"


class FieldReviewTest(unittest.TestCase):
    def setUp(self):
        self.observations = review.read(ARCHIVE / "oracle.json")
        self.name = "c144638471.webm"

    def test_original_denominators_and_disagreements(self):
        audit = review.check(ARCHIVE)
        self.assertEqual((audit["source_count"], audit["frames"], audit["complete_contract_pass"]),
                         (29, 2690, 0))
        self.assertEqual(audit["scale_comparison"]["guarded"],
                         dict(positive=4, negative=25, false_accept=1, false_reject=0))
        self.assertEqual(audit["scale_comparison"]["closed"]["false_accept"], 3)
        case = audit["cases"][self.name]
        self.assertFalse(case["reference320"]["guarded"])
        self.assertTrue(case["control160"]["guarded"])

    def test_missing_recording(self):
        self.observations.pop(self.name)
        with self.assertRaisesRegex(ValueError, "Missing or unexpected"):
            review.reconstruct(self.observations)

    def test_replaced_original(self):
        self.observations[self.name]["sha256"] = "b"*64
        with self.assertRaisesRegex(ValueError, self.name):
            review.reconstruct(self.observations)

    def test_altered_endpoint(self):
        self.observations[self.name]["reference320"]["mad"][-1] = 0
        with self.assertRaisesRegex(ValueError, "Bad summary"):
            review.reconstruct(self.observations)

    def test_tampered_reference_label(self):
        self.observations[self.name]["labels"]["seam"] = True
        with self.assertRaisesRegex(ValueError, "Label mismatch"):
            review.reconstruct(self.observations)

    def test_ffprobe_metadata_drift(self):
        # Simulated version differences. No FFmpeg process or media is required.
        self.observations[self.name]["metadata"]["fps"] = 30.0
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            meta = review.read(ARCHIVE / "environment.json")
            for key, value in [("oracle.json", self.observations),
                               ("summary.json", review.reconstruct(self.observations))]:
                raw = json.dumps(value, sort_keys=True).encode()
                (folder / key).write_bytes(raw)
                meta["sha256"][key] = sha256(raw).hexdigest()
            (folder / "environment.json").write_bytes(json.dumps(meta).encode())
            changed = review.drift(ARCHIVE, folder)
            self.assertEqual(changed, {self.name: dict(metadata={"fps": [29.75, 30.]},
                                                      curves=[], labels=[], field_changed=True)})

    def test_both_threshold_endpoints(self):
        for width in (160, 320):
            scale = width * (width * 9 // 16) * 255
            self.assertEqual(scale % 200, 0)
            motion, seam = scale // 20, scale * 3 // 200
            for d in (-1, 0, 1):
                c = dict(width=width, height=width * 9 // 16, peak=motion/scale,
                         peak_frame=1, second_delta=motion/scale, seam=(seam+d)/scale,
                         mad=[0., motion/scale, motion/scale, (seam+d)/scale])
                self.assertEqual(review.endpoint(c, width, 4)["closed"], d <= 0)
                c.update(peak=(motion+d)/scale, second_delta=(motion+d)/scale,
                         mad=[0., (motion+d)/scale, (motion+d)/scale, (seam+d)/scale])
                self.assertEqual(review.endpoint(c, width, 4)["sustained"], d >= 0)


if __name__ == "__main__":
    unittest.main()
