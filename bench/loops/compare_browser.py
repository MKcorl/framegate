"""Compare raw browser observations with independently generated FFmpeg all-frame labels."""
import argparse
import json
import math
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def grid(value, denominator):
    scaled = value * denominator
    n = round(scaled)
    assert 0 <= n <= denominator and abs(n - scaled) < 1e-6
    return n


def flags(peak, second, seam, denom):
    motion = min(peak, second) * 20 >= denom
    steady = seam * 200 <= 3 * denom
    return dict(peak=peak * 20 >= denom, motion=motion, seam=steady, visual=motion and steady)


def compare(observations, oracle):
    rows = []
    assert len({r["file"] for r in observations["inputs"]}) == len(oracle)
    assert set(oracle) == {r["file"] for r in observations["inputs"]}
    for data in observations["inputs"]:
        ref = oracle[data["file"]]
        item = dict(file=data["file"])
        rows.append(item)
        if "error" in data:
            item["error"] = data["error"]
            continue
        assert data["sha256"] == ref["sha256"]
        assert data["samples"] == 30
        denom = 160 * 90 * 255
        peak, second, seam = [grid(data[k], denom) for k in ("motion", "second", "seam")]
        assert peak >= max(second, seam)
        item["browser"] = flags(peak, second, seam, denom)
        assert item["browser"]["visual"] is data["visualPass"]
        for size in ("reference320", "control160"):
            r = ref[size]
            denom = r["width"] * r["height"] * 255
            sums = [grid(x, denom) for x in r["mad"]]
            assert sums[0] == 0 and len(sums) == ref["frame_count"] >= 4
            first, runner = sorted(sums, reverse=True)[:2]
            last = sums[-1]
            assert [first, runner, last] == [grid(r[k], denom) for k in ("peak", "second_delta", "seam")]
            item[size] = flags(first, runner, last, denom)
    groups = {}
    valid = [r for r in rows if "error" not in r]
    for size in ("reference320", "control160"):
        groups[size] = {}
        for rule in ("peak", "motion", "seam", "visual"):
            pos = sum(r[size][rule] for r in valid)
            passed = sum(r["browser"][rule] for r in valid)
            fp = [r["file"] for r in valid if r["browser"][rule] and not r[size][rule]]
            fn = [r["file"] for r in valid if not r["browser"][rule] and r[size][rule]]
            groups[size][rule] = dict(positive=pos, negative=len(valid)-pos, browser_pass=passed,
                                     browser_only=fp, reference_only=fn)
    return dict(inputs=len(rows), decoded=len(valid), comparison=groups, rows=rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("results", type=Path)
    ap.add_argument("labels", type=Path, help="Oracle JSON, or directory with one JSON per WebM")
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    labels = {f.stem + ".webm": read(f) for f in args.labels.glob("*.json")} if args.labels.is_dir() else read(args.labels)
    report = compare(read(args.results), labels)
    with args.output.open("x", encoding="utf8", newline="\n") as dst:
        json.dump(report, dst, indent=2)
        dst.write("\n")
    print("Decoded", report["decoded"], "/", report["inputs"])
    print(json.dumps(report["comparison"], indent=2))
