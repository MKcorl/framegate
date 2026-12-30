"""Offline, stdlib-only replication of the preregistered integer experiment.

python -I -B -X utf8 crosscheck.py HOSTDIR

The input directory must contain complete kernel, CLI, and safety archives.
Exit 0 verifies archived statistics, not adoption. Exit 1 indicates inconsistent
or missing records. No project module, decoder, benchmark, or network is used.
"""
import argparse
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import random
import re
import sys


BASE = "78d58289475cc5a4ae2da446fa4d2cf7419cf7de"
# Independent pins for the baseline, native source set and public file -> SHA map.
TEMPORAL = "f143b9eef83b77f34bd490bc722de284f0d4c4b6f2439efb090c67990fab2e82"
NATIVE = "d5d74cfdf494acacb5b768a425c543bcf55e340352e7b42bfea5d7efaba482d8"
ROSTER = "e011a5c7d5f92d02985ec6946a3576412a889571ae2fd50a1e0e20ca4e3817b7"
BACKENDS = ("native", "js", "wasm", "wasm-gc")
VERSIONS = ("abs", "mask")
TARGETS = [b + "-" + v for b in BACKENDS for v in VERSIONS] + ["node", "c"]
CLIPS = ["v%02d" % i for i in range(1, 18)]
PIXELS = 14400
FULL = PIXELS * 255


def require(ok, what):
    if not ok:
        raise ValueError(what)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def parse(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    json.dumps(obj, allow_nan=False)
    return obj


def digest(buf):
    return sha256(buf).hexdigest()


def valid_hash(s):
    return isinstance(s, str) and re.fullmatch("[0-9a-f]{64}", s)


def standardized(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False).encode()


def same(actual, expected, where):
    if isinstance(expected, dict) and isinstance(actual, dict):
        require(actual.keys() == expected.keys(), where + " fields")
        for k, v in expected.items():
            same(actual[k], v, where + "." + k)
    else:
        require(standardized(actual) == standardized(expected), where + " mismatch")


def med(xs):
    x = sorted(xs)
    n = len(x)
    require(n > 0, "empty series")
    return x[n // 2] if n % 2 else (x[n // 2 - 1] + x[n // 2]) / 2


def percentiles(values):
    # p50 is the ordinary median, p95 is nearest rank.
    x = sorted(values)
    return [round(med(x), 6), round(x[(95 * len(x) - 1) // 100], 6)]


def draws():
    # Reproduce equal-weight replacement draws directly from uniform numbers.
    rng = random.Random(91471)
    return [tuple(int(17 * rng.random()) for _ in CLIPS) for _ in range(10000)]


def contrast(by_clip, last_six, samples):
    vals = list(by_clip.values())
    boot = sorted(sorted(vals[i] for i in draw)[8] for draw in samples)
    lo, hi = boot[249], boot[9749]
    point = med(vals)
    published = {
        "median": round(point, 6), "ci95": [round(lo, 5), round(hi, 5)],
        "tail6": round(med(last_six), 6), "wins": sum(v > 1 for v in vals),
        "by_source": {k: round(x, 6) for k, x in by_clip.items()},
    }
    return published, point, lo


def possible_hashes(ref):
    # The independent oracle divides the integer numerator once. The kernels
    # divide it twice for second_delta. A JSON whole value can be int or float.
    stat = ref["stats"]
    choices = {}
    for name in ("step_p90", "peak_tile", "second_delta"):
        value = stat[name]
        require(type(value) in (int, float) and 0 <= value <= 1, name)
        variants = [value]
        if name == "second_delta":
            variants.append(round(value * FULL) / PIXELS / 255)
        if value == int(value):
            variants.extend([int(value), float(value)])
        choices[name] = variants
    result = set()
    for values in product(*choices.values()):
        obj = dict(ref, stats={**stat, **dict(zip(choices, values))})
        result.add(digest(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()))
    return result


def kernel(root):
    lines = (root / "timing.jsonl").read_bytes().splitlines()
    require(len(lines) == 1051, "incomplete kernel archive")
    h = parse(lines[0])
    require((h["base"], h["seed"], h["blocks"]) == (BASE, 920933, 5), "kernel design")
    require(set(h["builds"]) == set(TARGETS), "ten kernel targets")
    require(h["native_optimization"] in ("/O2", "-O2", "-O3")
            and h["native_optimization"] in h["cc"], "optimization match")
    require(sorted(h["inputs"]) == sorted(h["verified"]) == CLIPS, "17 clips")
    require(h["sources"]["variants"]["abs"] == TEMPORAL and
            h["sources"]["variants"]["mask"] != TEMPORAL, "kernel variants")
    candidates = {}
    for k in CLIPS:
        spec = h["inputs"][k]
        n = spec["frames"]
        ref = h["verified"][k]
        w, s = ref["witness"], ref["stats"]
        require(type(n) is int and 3 <= n <= 2330 and valid_hash(spec["sha256"]), k)
        require(n == w["count"] == s["steps"] + 1 and 0 < w["interior_index"] < n - 1
                and 1 <= w["longest_hold"] <= n and 0 <= w["hold_start"] <= n - w["longest_hold"]
                and 0 <= s["active_steps"] < n, k + " witness bounds")
        require(len(ref["planes"]) == 3 and all(map(valid_hash, ref["planes"])), k + " planes")
        candidates[k] = possible_hashes(ref)
    order = []
    rng = random.Random(920933)
    for b in range(5):
        tags = CLIPS + ["cold%d" % (4 * b + j) for j in range(4)]
        group = [(b, k, t) for k in tags for t in TARGETS]
        rng.shuffle(group)
        order.extend(group)
    rows, by_backend, unmatched = {}, {}, set()
    for data, (block, key, name) in zip(lines[1:], order, strict=True):
        row = parse(data)
        ident = row["block"], row["key"], row["target"]
        require(ident == (block, key, name) and ident not in rows, f"order {ident}")
        rows[ident] = row
        us = row["us"]
        require(type(row["peak_bytes"]) is int and row["peak_bytes"] > 0 and
                all(type(x) in (int, float) and x > 0 for x in [row["wall_ms"], *us]),
                f"metrics {ident}")
        if key.startswith("cold"):
            require(us == [] and row["result"] == "cold", f"cold {ident}")
            continue
        require(len(us) == 18 and valid_hash(row["result"]) and
                sum(us) <= row["wall_ms"] * 1000 + 1, f"kernel timing {ident}")
        backend = name.rpartition("-")[0] or name
        token = by_backend.setdefault((key, backend), row["result"])
        require(token == row["result"], f"output changed {ident}")
        if token not in candidates[key]:
            unmatched.add(key + "/" + backend)
    estimates, groups, all_contrasts = {}, {}, {}
    for target in TARGETS:
        binary = h["builds"][target]
        require(valid_hash(binary["sha256"]) and binary["bytes"] > 0, "kernel artifact")
        elapsed, peaks = [], []
        cold = [rows[j // 4, "cold%d" % j, target]["wall_ms"] for j in range(20)]
        for k in CLIPS:
            size = PIXELS * h["inputs"][k]["frames"]
            for b in range(5):
                row = rows[b, k, target]
                warm = row["us"][6:]
                groups[target, k, b] = med(warm), med(warm[6:])
                elapsed.extend(v * 1000 / size for v in warm)
                peaks.append(row["peak_bytes"] / 1048576)
        require(len(elapsed) == 1020 and len(peaks) == 85, "kernel coverage")
        estimates[target] = dict(ms_Mpixel=percentiles(elapsed),
            MiB_s=percentiles(953.67431640625 / v for v in elapsed),
            process_peak_MiB=percentiles(peaks), max_peak_MiB=max(peaks),
            cold_ms=percentiles(cold), bytes=binary["bytes"])
    resamples = draws()
    details = {}
    for backend in BACKENDS:
        a, b = backend + "-abs", backend + "-mask"
        for x, y in [(a, b)] + list(product(("node", "c"), (a, b))):
            def ratio(k, col):
                return med(groups[x, k, j][col] / groups[y, k, j][col] for j in range(5))
            item, point, lower = contrast({k: ratio(k, 0) for k in CLIPS},
                                          [ratio(k, 1) for k in CLIPS], resamples)
            all_contrasts[x + "/" + y] = item
            if x == a:
                details[backend] = {k: v for k, v in item.items() if k != "by_source"}
                details[backend]["median_ge_0.97"] = point >= .97
                if backend == "native":
                    details[backend]["hosted_lower_gt_1.03"] = lower > 1.03
                    details[backend]["lower_unrounded"] = lower
    same(parse((root / "summary.json").read_bytes()),
         {"stats": estimates, "ratios": all_contrasts}, "kernel.summary")
    return h, details, sorted(unmatched)


def close(a, b):
    return type(a) in (int, float) and abs(a - b) <= 1e-12


def check_reports(folder, run, head):
    oracle_bytes = (folder / "oracle.json").read_bytes()
    originals = (folder / "originals.jsonl").read_bytes()
    edits = (folder / "controls.jsonl").read_bytes()
    inp = run["inputs"]
    require(inp["oracle_sha256"] == digest(oracle_bytes), "CLI oracle digest")
    oracle = parse(oracle_bytes)
    require(digest(standardized({n: v["sha256"] for n, v in oracle.items()})) == ROSTER,
            "public source identifiers")
    names = sorted(oracle)
    random.Random(31719).shuffle(names)
    require(sorted(inp["index"]) == CLIPS, "CLI index")
    differences = []
    for k, name in zip(CLIPS, names, strict=True):
        a, b = inp["index"][k], head["inputs"][k]
        require(a["file"] == b["file"] == name and a["frames"] == oracle[name]["frame_count"]
                and valid_hash(a["sha256"]), "input " + k)
        if a["sha256"] != b["sha256"]:
            differences.append(k)
    proof = run["proof"]["abs"]
    require(proof == run["proof"]["mask"] and proof["results.jsonl"] == digest(originals)
            and proof["controls"] == digest(edits) and all(map(valid_hash, proof.values())),
            "CLI proof hashes")
    records = [parse(line) for line in originals.splitlines()]
    require([v["file"] for v in records] == sorted(names), "CLI originals")
    for row in records:
        data = oracle[row["file"]]
        mad = data["control160"]["mad"]
        errors = {f["code"] for f in row["findings"] if f["level"] == "error"}
        require(row["passed"] is (not errors) and row["scan"]["count"] == len(mad)
                and len(mad) == data["frame_count"], "CLI original coverage")
        peak, second = sorted(mad)[-2:][::-1]
        require(close(row["motion_delta"], peak) and close(row["scan"]["second_delta"], second)
                and close(row["seam_delta"], mad[-1]), "CLI original deltas")
        wanted = {"frame.motion": peak < .05, "frame.seam": mad[-1] > .015,
                  "frame.isolated": len(mad) >= 4 and peak >= .05 and second < .05}
        require(all((k in errors) == v for k, v in wanted.items()), "CLI original frame labels")
    recipes = {"hold": "frame.motion", "flash": "frame.isolated", "brief": "",
               "long": "", "cut": "frame.seam", "local": "frame.motion", "two": ""}
    names = {f"{k}-{r}.mkv": r for k in CLIPS for r in recipes}
    controls = [parse(line) for line in edits.splitlines()]
    require([row["file"] for row in controls] == sorted(names) == sorted(inp["controls"])
            and all(map(valid_hash, inp["controls"].values())), "119 controls")
    for row in controls:
        kind = names[row["file"]]
        expected = recipes[kind]
        errors = [f["code"] for f in row["findings"] if f["level"] == "error"]
        delta = {"hold": 0, "local": 4 / 255}.get(kind, 20 / 255)
        require(row["passed"] is (not expected) and errors == ([expected] if expected else [])
                and row["scan"]["count"] == 60 and close(row["motion_delta"], delta)
                and close(row["seam_delta"], delta if kind == "cut" else 0)
                and close(row["scan"]["second_delta"], 0 if kind == "flash" else delta),
                "control " + kind)
    same(run["coverage"], dict(originals=17, originals_passed=sum(v["passed"] for v in records),
         controls=119, controls_passed=51), "CLI coverage")
    return digest(originals), differences


def cli(folder, head):
    report = parse((folder / "run.json").read_bytes())
    seal = report.pop("checksum")
    require(seal == digest(standardized(report)), "CLI checksum")
    require(report["seed"] == 315793 and report["flags"] ==
            ["--strict-decode", "--scan-motion", "--jsonl"], "CLI design")
    src = report["sources"]
    require(src["base"] == BASE and src["native_sha256"] == NATIVE and
            src["mask_sha256"] == head["sources"]["variants"]["mask"], "CLI source")
    require(set(report["binaries"]) == set(VERSIONS) == set(report["proof"]), "CLI variants")
    for item in report["binaries"].values():
        require(item["bytes"] > 0 and valid_hash(item["sha256"]), "CLI binary")
    output_hash, differences = check_reports(folder, report, head)
    rng = random.Random(315793)
    orders = ["AB"]
    for _ in range(5):
        orders += ["AB", "BA"] if rng.randrange(2) == 0 else ["BA", "AB"]
    rows = report["rows"]
    require(len(rows) == 22, "22 CLI launches")
    pairs = []
    for i, order in enumerate(orders):
        times = {}
        for tag, row in zip(order, rows[2*i:2*i+2], strict=True):
            t = row["ns"]
            require(type(t) is int and t > 0, "CLI time")
            mode = "abs" if tag == "A" else "mask"
            same(row, dict(pair=i, mode=mode, ns=t, count=17, exit=2,
                           sha256=output_hash), "CLI row %d" % i)
            times[tag] = t
        if i:
            pairs.append((order, times["A"], times["B"]))
    summary = {}
    for i, version in enumerate(VERSIONS, 1):
        ns = sorted(p[i] for p in pairs)
        summary[version] = dict(p50_ms=med(x / 1e6 for x in ns), p95_ms=ns[-1] / 1e6,
                                p50_files_s=med(17e9 / x for x in ns))
    summary["wins"] = dict(abs=sum(a < b for _, a, b in pairs),
                           mask=sum(a > b for _, a, b in pairs),
                           tied=sum(a == b for _, a, b in pairs))
    summary["median_abs_over_mask"] = med(a / b for _, a, b in pairs)
    same(report["summary"], summary, "CLI summary")
    strata = {}
    for key in ("all", "AB", "BA"):
        group = [(a, b) for order, a, b in pairs if key in ("all", order)]
        require(len(group) == (10 if key == "all" else 5), "CLI order balance")
        change = med(Fraction(b, a) for a, b in group) - 1
        strata[key] = dict(n=len(group), abs_over_mask=round(med(a/b for a,b in group), 8),
            mask_change_pct=round(float(change * 100), 6),
            mask_wins=sum(b < a for a, b in group),
            mask_minus_abs_ms=round(med((b-a)/1e6 for a, b in group), 4))
        if key == "all":
            strata[key]["regression_le_3pct"] = change <= Fraction(3, 100)
            strata[key]["inverse_summary_change_pct"] = round(
                (1 / summary["median_abs_over_mask"] - 1) * 100, 6)
    return strata, differences


def safety(doc, head):
    require(valid_hash(doc["test_source"]) and set(doc["variants"]) == set(VERSIONS), "safety")
    previous = None
    for mode in VERSIONS:
        item = doc["variants"][mode]
        same(item["suites"], {b: [54, 54, 0] for b in BACKENDS}, "release tests")
        require(item["source"] == head["sources"]["variants"][mode], "tested variant")
        s = item["threshold"]
        require(s["exe_sha256"] == item["binary"]["sha256"] and valid_hash(s["exe_sha256"])
                and s["scale"] == FULL and s["exact_limit"] == "3/200", "threshold identity")
        if previous is not None:
            same(s["cases"], previous["cases"], "seam parity")
            require(s["script_sha256"] == previous["script_sha256"], "threshold script")
        previous = s
        misses = []
        for n, case in zip(range(55079, 55082), s["cases"], strict=True):
            expected = 200 * n <= 3 * FULL
            passed = case["actual_pass"]
            require(type(passed) is bool and case["endpoint_sum"] == n
                    and case["expected_pass"] is expected and case["matches"] is (passed == expected)
                    and case["errors"] == ([] if passed else ["frame.seam"])
                    and case["qualifying_frames"] == [7, 14]
                    and Fraction(case["exact_seam"]) == Fraction(n, FULL)
                    and abs(case["actual_seam"] - n / FULL) <= 1e-15, "seam case")
            if passed != expected:
                misses.append(n)
        require(misses == s["mismatches"] and s["agrees"] is (not misses), "seam discrepancies")
    return misses


def audit(root):
    required = ("kernel/timing.jsonl", "kernel/summary.json", "cli/run.json",
                "cli/oracle.json", "cli/originals.jsonl", "cli/controls.jsonl", "safety.json")
    require(all((root / p).is_file() for p in required), "missing complete host archive")
    head, detail, unresolved = kernel(root / "kernel")
    strata, changed = cli(root / "cli", head)
    seam = safety(parse((root / "safety.json").read_bytes()), head)
    return {
        "host": head["host"]["os"],
        "summary_match": {"kernel": True, "cli": True},
        "design": "850 warm processes / 10200 measured calls / 200 cold / 20 contrasts",
        "kernel_input_id": digest(standardized(head["inputs"])),
        "cli_different_gray_inputs": changed,
        "kernel_abs_over_mask": detail,
        "cli_A_abs_B_mask": strata,
        "gates": {
            "native_lower_gt_1.03_if_hosted": detail["native"]["hosted_lower_gt_1.03"],
            "all_backend_medians_ge_0.97": all(v["median_ge_0.97"] for v in detail.values()),
            "paired_median_mask_over_abs_le_1.03": strata["all"]["regression_le_3pct"],
            "suites_and_variant_parity": True,
            "exact_seam_mismatches_per_variant": seam,
            "exact_seam_correct": not seam,
            "unreconstructed_kernel_hashes": unresolved,
        },
        "scope": "Single host only. No cross-host promotion decision. No media replay.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hostdir", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.hostdir), ensure_ascii=False, allow_nan=False, indent=2))
    except (ValueError, TypeError, OSError, KeyError, ArithmeticError, IndexError) as exc:
        print("Cross-check failed:", exc, file=sys.stderr)
        raise SystemExit(1)
