"""Recalculate controlled decisions using integer sums. No decoder or CLI needed."""
from pathlib import Path
import json
import sys


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def ablate(document):
    expected, actual = document["expected"], document["observed"]
    need(document["controlled"] and document["measured"] == 25 and len(expected) == 27
         and set(expected) == set(actual["rows"]),
         "incomplete fixture list")
    modes = ["current", "floor_minus_10pct", "peak", "second", "separate", "joint"]
    results = {m: dict(restored=[], false_allow=[], missed=[]) for m in modes}
    for k, v in expected.items():
        row = actual["rows"][k]
        need(v["action"] == row["action"], k)
        if "levels" not in v:
            need(v["action"] == "unassessed" and not v["recovery"], k)
            continue
        planes = v["levels"]
        if v["errors"] not in (["frame.motion"], ["frame.isolated"]):
            continue
        if not all(z["seam_ok"] for z in planes.values()):
            continue
        a, b, c = (planes[str(w)] for w in [160, 320, 640])
        def hits(level):
            return [value * 20 >= level["denominator"] for value in level["sad"][1:]]
        x, y = hits(b), hits(c)
        need(len(x) == len(y) == 9, k)
        common = [u and z for u, z in zip(x, y)]
        def persists(values):
            return any(all(values[i:i + 3]) for i in range(len(values) - 2))
        choices = [False, a["second"] * 200 >= 9 * a["denominator"],
                   min(sum(x), sum(y)) >= 1, min(sum(x), sum(y)) >= 2,
                   persists(x) and persists(y), persists(common)]
        need(choices[-1] == (row["action"] == "allow"), k)
        for name, pred in zip(modes, choices):
            if pred:
                results[name]["restored" if v["recovery"] else "false_allow"].append(k)
            elif v["recovery"]:
                results[name]["missed"].append(k)
    need(len(results["joint"]["restored"]) == 6 and not results["joint"]["false_allow"]
         and not results["joint"]["missed"], "unexpected motion verdicts")
    return results


if __name__ == "__main__":
    print("FRAMEGATE_MOTION", json.dumps(ablate(json.loads(Path(sys.argv[1]).read_bytes()))))
