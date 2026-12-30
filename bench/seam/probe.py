"""Reproduce only the three endpoint cases and the reader matrix, without external media."""
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rehearse import build, inspect, need, replay, sha, threshold


def probe(work):
    stored = json.loads((HERE / "result.json").read_bytes())
    for key, path in [("study", "rehearse.py"), ("patch", "endpoint.patch")]:
        need(sha((HERE / path).read_bytes()) == stored[key], path)
    cases = [threshold.sample(work, step) for step in (-1, 0, 1)]
    clips = [work / case["file"] for case in cases]
    exact = [case["expected_pass"] for case in cases]
    need(exact == stored["exact"] == [True, True, False], "oracle changed")
    profile = work / "limit.json"
    profile.write_text(json.dumps(threshold.PROFILE), encoding="utf8")
    versions = {v: build(work / str(v), v == 2) for v in (1, 2)}
    observed = []
    for v, (writers, _) in versions.items():
        for name, cmd in writers.items():
            proof = work / f"test-{v}-{name}.jsonl"
            rows = inspect(cmd, proof, profile, clips, v)
            need([r["file"] for r in rows] == [c.name for c in clips], "clip order")
            expected = [True, False, False] if v == 1 else exact
            need([r["passed"] for r in rows] == expected, "threshold decisions")
            for row, passed in zip(rows, expected, strict=True):
                errors = [f["code"] for f in row["findings"] if f["level"] == "error"]
                need(errors == ([] if passed else ["frame.seam"]), "unexpected rejection")
            scores = [r["seam_delta"] for r in rows]
            target = [x for x in stored["endpoints"] if (x["writer"], x["version"]) == (name, v)]
            need(len(target) == 1 and target[0]["scores"] == scores and
                 target[0]["passed"] == expected, "recorded scores or decisions")
            print("writer", name, "version", v, "seams", scores, "passed", expected, flush=True)
            for other, (_, readers) in versions.items():
                for reader, command in readers.items():
                    expected_code = 2 if other < v else 0
                    code = replay(command, proof, expected_code, rows)
                    observed.append([v, name, other, reader, code])
    need(len(observed) == 16 and observed == stored["interoperability"], "reader matrix")
    print("16 reader pairs verified, including 4 expected refusals by old readers")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="seam-endpoints-") as folder:
        probe(Path(folder).resolve())
