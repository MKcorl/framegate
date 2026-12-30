"""Deliberately damage copies of real records. Never edit the sealed data."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crosscheck import kernel, cli, safety, parse

ARCHIVE = Path(__file__).resolve().parents[1] / "results/laptop"


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "copy"
        shutil.copytree(ARCHIVE, self.path)
        self.timing = self.path / "kernel/timing.jsonl"
        self.lines = self.timing.read_bytes().splitlines()

    def test_missing_process(self):
        self.timing.write_bytes(b"\n".join(self.lines[:-1]))
        with self.assertRaisesRegex(ValueError, "incomplete kernel"):
            kernel(self.path / "kernel")

    def test_reordered_processes(self):
        self.lines[1], self.lines[2] = self.lines[2], self.lines[1]
        self.timing.write_bytes(b"\n".join(self.lines))
        with self.assertRaisesRegex(ValueError, "order"):
            kernel(self.path / "kernel")

    def test_wrong_ratio(self):
        path = self.path / "kernel/summary.json"
        result = parse(path.read_bytes())
        result["ratios"]["js-abs/js-mask"]["median"] *= 2
        path.write_text(json.dumps(result), encoding="utf8")
        with self.assertRaisesRegex(ValueError, r"kernel\.summary"):
            kernel(self.path / "kernel")

    def test_incomplete_cli(self):
        path = self.path / "cli/run.json"
        data = parse(path.read_bytes())
        data["rows"].pop()
        path.write_text(json.dumps(data), encoding="utf8")
        with self.assertRaises(ValueError):
            cli(self.path / "cli", parse(self.lines[0]))

    def test_missing_boundary_disagreement(self):
        path = self.path / "safety.json"
        data = parse(path.read_bytes())
        for value in data["variants"].values():
            value["threshold"]["mismatches"] = []
        path.write_text(json.dumps(data), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "seam discrepancies"):
            safety(parse(path.read_bytes()), parse(self.lines[0]))


if __name__ == "__main__":
    unittest.main()
