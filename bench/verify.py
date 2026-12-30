"""Audit row coverage, independent expected values and summary statistics."""
import argparse
import itertools
import json
import math
from pathlib import Path
import random
import statistics

import run


def check(ok, name):
    if not ok:
        raise ValueError(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--sources", action="store_true",
                        help="also require all source files to match byte-for-byte")
    args = parser.parse_args()
    data = json.loads(args.report.read_text(encoding="utf-8"))
    check(data["complete"], "incomplete run")
    check(data["seed"] == run.SEED and data["length"] == run.LENGTH and
          data["warmup_after_first"] == run.WARMUP, "incompatible design")
    if args.sources:
        for name in (*run.SOURCES, "run.py", "reference.mjs", "runner.mbt.in", "moon.pkg.in"):
            path = (run.HERE.parent if name in run.SOURCES else run.HERE) / name
            check(run.sha(path.read_bytes()) == data["sources"][name], "changed: " + name)
    for kind in run.INPUTS:
        raw, sig, w = run.reference(kind)
        expected = {"input_sha256": run.sha(raw), "signature": sig,
                    "frames_sha256": [run.sha(bytes(f)) for f in w.pop("frames")],
                    "witness": w}
        check(data["validated"][kind] == expected, "oracle " + kind)
    rows = data["rows"]
    names = ("node", "js", "wasm", "wasm-gc", "native")
    blocks = data["blocks"]
    check(blocks >= 1 and len(rows) == 20 * blocks, "coverage")
    rng = random.Random(run.SEED)
    for block in range(blocks):
        order = list(itertools.product(names, ("cold", *run.INPUTS)))
        rng.shuffle(order)
        sample = rows[block*20:(block+1)*20]
        check([(r["target"], r["input"]) for r in sample] == order,
              "process order " + str(block))
        for row in sample:
            check(row["block"] == block, "block")
            check(row["wall_ms"] > 0 and row["peak_bytes"] > 0, "process metrics")
            if row["input"] != "cold":
                check(len(row["us"]) == 18 and all(math.isfinite(t) and t > 0
                                                  for t in row["us"]), "timings")
    check(run.summarize(rows, names) == data["summary"], "summary mismatch")
    print(len(rows), "processes verified")
    for name in names:
        result = data["summary"][name]
        print(name, "cold ms", result["cold_ms"], "bytes", data["artifact_bytes"][name])
        for kind in run.INPUTS:
            item = result[kind]
            medians = {(r["block"], r["target"]): statistics.median(r["us"][run.WARMUP:])
                       for r in rows if r["input"] == kind}
            wins = sum(medians[b, name] < medians[b, "node"] for b in range(blocks))
            print(" ", kind, "ms", item["ms"], "MiB/s", item["MiB_per_s"],
                  "peak MiB", item["peak_MiB_max"], "faster blocks vs node", wins)


if __name__ == "__main__":
    main()
