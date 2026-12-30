"""Offline consistency check for e2e.py. Does not re-run media or prove provenance.

Default: both JS builds and native, four synthetic cases plus any optional cases.
Use --only to require an exact ordered list, including for a subset benchmark.
"""

import argparse
import hashlib
import json
import random
import re
import statistics
from pathlib import Path

CASES = ("tiny", "batch", "scan", "strict", "cc", "kv", "stock")
EXPECTED = {"tiny": [True], "batch": [True] * 4 + [False] * 2,
            "scan": [True, False], "strict": [True, False], "cc": [False]}
PUBLIC = "a69f514d6adf9e2ffb5e170c7fe1325a3cb48b48826e8e2d3a81030bbff6f0fb"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def unique(items):
    obj = dict(items)
    check(len(items) == len(obj), "duplicate key")
    return obj


def positive(x):
    return type(x) is int and x > 0


def profiles(name):
    if name == "cc":
        text = (Path(__file__).resolve().parents[1] / "examples/cc-loop.json").read_text("utf-8")
        values = [text, text.replace("\n", "\r\n")]
    else:
        loop = name in ("scan", "strict")
        spec = dict(name=name, width=320, height=180, fps=30, video_codec="h264",
                    pixel_format="yuv420p", audio_policy="forbid", max_bytes=2000000,
                    duration_min=1.95 if loop else .39, duration_max=2.05 if loop else .51,
                    motion_min=.05 if loop else 0, seam_max=.015 if loop else 0)
        values = [json.dumps(spec)]
    return {hashlib.sha256(v.encode()).hexdigest() for v in values}


def inputs(name, case):
    count, passed = case["files"], case["passed"]
    flags = [] if name in ("tiny", "batch") else [
        "--strict-decode" if name == "strict" else "--scan-motion"]
    check(positive(count) and type(passed) is list and len(passed) == count and
          all(type(v) is bool for v in passed) and case["flags"] == flags, name + " inputs")
    fields = {"files", "flags", "passed", "rows", "summary"}
    if name in EXPECTED:
        fields.update(("profile_sha256", "input_sha256"))
        hashes = case["input_sha256"]
        check(passed == EXPECTED[name] and case["profile_sha256"] in profiles(name),
              name + " profile or verdict")
        check(type(hashes) is list and len(hashes) == len(set(hashes)) == count and
              all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes), name + " hashes")
        if name == "cc":
            check(hashes == [PUBLIC], "wrong CC0 input")
    check(set(case) == fields, name + " fields")


def recompute(times, count):
    def stats(seq):
        values = sorted(seq)
        # Nearest-rank p95, independent of the runner's floating point ceil.
        return [round(statistics.median(values), 3), round(values[(95 * len(values) - 1) // 100], 3)]
    return dict(first_ms=times[0] / 1e6, p50_p95_ms=stats(n / 1e6 for n in times[1:]),
                p50_p95_files_s=stats(count * 1e9 / n for n in times[1:]))


def verify_memory(latency, memory, targets):
    """Cross-check a separate Windows Job experiment with the timed inputs."""
    for key in ("seed", "environment", "collector_sha256", *targets):
        check(latency[key] == memory[key], "memory setup mismatch: " + key)
    check(memory["complete"] is True and memory["metric"] ==
          "PeakJobMemoryUsed (commit bytes including descendants, not RSS)", "memory metric")
    rounds = memory["rounds"]
    check(positive(rounds) and rounds >= 2, "memory rounds")
    rng = random.Random(memory["seed"])
    names = [k for k in latency["cases"] if k not in ("batch", "strict")]
    check(list(memory["cases"]) == names, "memory case order")
    for name in names:
        case = memory["cases"][name]
        reference = latency["cases"][name]
        for field in ("files", "flags", "passed", "profile_sha256", "input_sha256"):
            check(case.get(field) == reference.get(field), name + " memory inputs")
        peaks, order = {k: [] for k in targets}, targets.copy()
        rows = case["rows"]
        check(len(rows) == rounds * len(targets), name + " memory row count")
        minimum = 1 + case["files"] * (2 if case["flags"] else 1)
        for i in range(rounds):
            if i % len(order) == 0:
                rng.shuffle(order)
            else:
                order.append(order.pop(0))
            for pos, target in enumerate(order):
                row = rows[i * len(order) + pos]
                check(set(row) == {"round", "target", "exit", "processes", "peak_commit_bytes"}
                      and row["target"] == target and type(row["round"]) is int and row["round"] == i
                      and type(row["exit"]) is int and row["exit"] == (0 if all(case["passed"]) else 2)
                      and positive(row["processes"]) and row["processes"] >= minimum
                      and positive(row["peak_commit_bytes"]), name + " memory observation")
                peaks[target].append(row["peak_commit_bytes"])
        check({k: statistics.median(v) for k, v in peaks.items()} == case["median_commit_bytes"],
              name + " memory median")
    print(f"{len(names)} memory cases, {rounds * len(names) * len(targets)} jobs verified")


def verify(data, args):
    rounds, cases = data["rounds"], data["cases"]
    check(data["complete"] is True, "incomplete run")
    check(positive(data["seed"]) and data["seed"] == 20261230 and positive(rounds) and
          (args.rounds is None or rounds == args.rounds), "seed or rounds")
    names = args.only or [*CASES[:4], *(k for k in CASES[4:] if k in cases)]
    check(list(cases) == names, "missing, extra or reordered cases")
    for name, count in (("kv", args.kv_count), ("stock", args.stock_count)):
        if count is not None:
            check(name in cases and cases[name]["files"] == count, name + " file count")
    targets = ["js_debug", "js_release"]
    if not args.js_only:
        targets.append("native_release")
    if getattr(args, "memory", None):
        memory = json.loads(args.memory.read_bytes(), object_pairs_hook=unique)
        json.dumps(memory, allow_nan=False)
        verify_memory(data, memory, targets)
    check(set(data) == {"complete", "seed", "rounds", "cases", "environment",
                        "collector_sha256", *targets}, "run fields or targets")
    check(re.fullmatch("[0-9a-f]{64}", data["collector_sha256"]), "collector hash")
    env = data["environment"]
    check({"os", "cpu", "python", "node", "ffmpeg", "ffprobe"} <= env.keys() and
          all(type(v) is str and (v or k == "cpu") for k, v in env.items()),
          "missing environment")
    for key in targets:
        size = "binary_bytes" if key == "native_release" else "bundle_bytes"
        check(positive(data[key][size]) and re.fullmatch("[0-9a-f]{64}", data[key]["sha256"]),
              key + " artifact")
    rng = random.Random(20261230)
    for name, case in cases.items():
        inputs(name, case)
        rows = case["rows"]
        check(len(rows) == (rounds + 1) * len(targets), name + " row count")
        order, times = targets.copy(), {k: [] for k in targets}
        for i in range(rounds + 1):
            if i == 0 or i % len(order) == 1:
                rng.shuffle(order)
            else:
                order.append(order.pop(0))
            for pos, key in enumerate(order):
                row = rows[i * len(order) + pos]
                where = f"{name} round {i} {key}"
                check(set(row) <= {"round", "target", "ns", "exit", "stderr_bytes"} and
                      positive(row.get("stderr_bytes", 1)), where + " failed or invalid row")
                check(type(row["round"]) is int and row["round"] == i and row["target"] == key,
                      where + " order")
                check(positive(row["ns"]) and type(row["exit"]) is int and
                      row["exit"] == (0 if all(case["passed"]) else 2), where + " time or exit")
                times[key].append(row["ns"])
        expected = {k: recompute(t, case["files"]) for k, t in times.items()}
        check(json.dumps(expected, sort_keys=True) == json.dumps(case["summary"], sort_keys=True),
              name + " summary mismatch")
    if "tiny" in cases and "batch" in cases:
        check(cases["tiny"]["input_sha256"] == cases["batch"]["input_sha256"][:1], "tiny vs batch")
    if "scan" in cases and "strict" in cases:
        check(cases["scan"]["input_sha256"] == cases["strict"]["input_sha256"], "scan vs strict")
    print(len(cases), "cases,", len(cases) * len(targets) * (rounds + 1), "processes verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--only", choices=CASES, nargs="+")
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--kv-count", type=int)
    parser.add_argument("--stock-count", type=int)
    parser.add_argument("--memory", type=Path, help="Matching e2e_memory.py experiment")
    parser.add_argument("--js-only", action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.report.read_bytes(), object_pairs_hook=unique)
        json.dumps(data, allow_nan=False)
        verify(data, args)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, OSError) as error:
        raise SystemExit(f"E2E rejected: {error}") from None
