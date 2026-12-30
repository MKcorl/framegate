"""Fused gray scan only. Each row represents one new process."""
import argparse
import base64
from datetime import datetime, timezone
import itertools
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from variant import BASE, PAIR, need, sha
from build import BACKENDS, MODES, NAMES, WIN, compile_all, fingerprint
from run_pair import host, inspect, measure, oracle
from verify_pair import interval

SEED = 920933
BLOCKS = 5
ORIGINAL = json.loads((PAIR / "results/inputs.json").read_bytes())


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def schedule(keys, blocks):
    rng = random.Random(SEED)
    for b in range(blocks):
        inputs = sorted(keys) + ["cold" + str(n) for n in range(b*4, b*4+4)]
        runs = list(itertools.product(inputs, NAMES))
        rng.shuffle(runs)
        for k, target in runs:
            yield b, k, target


def verify_input(index, short=False):
    keys = {"v01", "v13"} if short else set(ORIGINAL)
    need(set(index) == keys, "roster")
    for k, spec in index.items():
        ref = ORIGINAL[k]
        need(spec["file"] == ref["file"] and spec["frames"] == ref["frames"], "frame count")
        need(len(bytes.fromhex(spec["sha256"])) == 32, "digest")


def planes(folder, key, spec):
    raw = (folder / "raw" / (key + ".gray")).read_bytes()
    need(len(raw) == spec["frames"] * 14400 and sha(raw) == spec["sha256"], key)
    return raw


def reference(ref):
    w, s = ref
    return dict(witness={k: v for k, v in w.items() if k != "frames"},
                planes=[sha(bytes(f)) for f in w["frames"]], stats=s)


def save(stream, obj):
    stream.write(encode(obj) + "\n")
    stream.flush()


def run(folder, work, stream, short):
    index = json.loads((folder / "inputs.json").read_bytes())
    verify_input(index)
    if short:
        index = {k: index[k] for k in ("v01", "v13")}
    versions = fingerprint()
    commands, builds, cc, opt = compile_all(work)
    environment = host()
    need(fingerprint() == versions, "source changed during build")
    refs = {}
    for k, spec in sorted(index.items()):
        data = planes(folder, k, spec)
        refs[k] = oracle(data)
        for name in NAMES:
            output = subprocess.check_output([*commands[name], "verify", folder/"raw"/(k+".gray")],
                                             timeout=120).splitlines()
            need(len(output) == spec["frames"] and
                 b"".join(base64.b64decode(x, validate=True) for x in output) == data,
                 "different input " + k + name)
        print(k, "10 identical inputs", flush=True)
    blocks = 1 if short else BLOCKS
    save(stream, dict(start=datetime.now(timezone.utc).isoformat(), host=environment,
                      seed=SEED, blocks=blocks, base=BASE, sources=versions, inputs=index,
                      verified={k: reference(r) for k, r in refs.items()}, builds=builds,
                      cc=cc, native_optimization=opt))
    for i, (b, k, target) in enumerate(schedule(index, blocks), 1):
        cold = k.startswith("cold")
        cmd = [*commands[target], "cold" if cold else "fused", folder/"raw"/(k+".gray")]
        wall, rss, raw = measure(cmd, work)
        if cold:
            need(raw == [3], "cold output")
            us, result = [], "cold"
        else:
            us = inspect(raw, refs[k])
            need(type(raw[1]["steps"]) is int and type(raw[1]["active_steps"]) is int, "count")
            result = sha(encode(reference(raw[:2])).encode())
        save(stream, dict(block=b, key=k, target=target, us=us,
                          wall_ms=wall, peak_bytes=rss, result=result))
        if i % 50 == 0:
            print(i, "processes", flush=True)
    need(fingerprint() == versions, "source changed")
    for name, cmd in commands.items():
        need(sha(Path(cmd[-1]).read_bytes()) == builds[name]["sha256"], name)
    for key in index:
        planes(folder, key, index[key])


def pair(series):
    xs = sorted(series)
    return [round(statistics.median(xs), 6), round(xs[math.ceil(.95*len(xs))-1], 6)]


def summary(head, rows):
    index = head["inputs"]
    blocks = head["blocks"]
    result, times, tail, contrasts = {}, {}, {}, {}
    for t in NAMES:
        warm, rss, cold = [], [], []
        for r in rows:
            if r["target"] != t:
                continue
            key = r["key"]
            if key.startswith("cold"):
                cold.append(r["wall_ms"])
                continue
            pixels = index[key]["frames"] * 14400
            calls = r["us"][6:]
            warm.extend(us*1000/pixels for us in calls)
            times[r["block"], key, t] = statistics.median(calls)
            tail[r["block"], key, t] = statistics.median(calls[-6:])
            rss.append(r["peak_bytes"]/2**20)
        result[t] = dict(ms_Mpixel=pair(warm), MiB_s=pair(1e9/2**20/x for x in warm),
                         process_peak_MiB=pair(rss), max_peak_MiB=max(rss),
                         cold_ms=pair(cold), bytes=head["builds"][t]["bytes"])
    # Take a median of paired ratios inside each recording before pooling.
    def by_source(table, a, b):
        return {k: statistics.median(table[j,k,a]/table[j,k,b] for j in range(blocks))
                for k in sorted(index)}
    for t in BACKENDS:
        before, after = (t + "-" + m for m in MODES)
        for a, b in [(before, after), ("node", before), ("c", before),
                     ("node", after), ("c", after)]:
            each = by_source(times, a, b)
            ratio = list(each.values())
            contrasts[a+"/"+b] = dict(median=round(statistics.median(ratio), 6),
                ci95=interval(ratio), wins=sum(v>1 for v in ratio),
                tail6=round(statistics.median(by_source(tail, a, b).values()), 6),
                by_source={k: round(v, 6) for k, v in each.items()})
    return dict(stats=result, ratios=contrasts)


def check(file, folder=None, short=False):
    head, *rows = [json.loads(line) for line in file.read_bytes().splitlines()]
    need(head["sources"] == fingerprint() and head["base"] == BASE, "source")
    count = 1 if short else BLOCKS
    need(head["blocks"] == count and head["seed"] == SEED, "design")
    index = head["inputs"]
    verify_input(index, short)
    need(set(head["builds"]) == set(NAMES) and set(head["verified"]) == set(index), "coverage")
    need(head["native_optimization"] in head["cc"] and
         head["native_optimization"] in ("/O2", "-O2", "-O3"), "optimization")
    for k in index:
        ref = head["verified"][k]
        need(ref["witness"]["count"] == index[k]["frames"] == ref["stats"]["steps"]+1, k)
        need(len(ref["planes"]) == 3 and all(len(s) == 64 for s in ref["planes"]), k)
        if folder:
            need(reference(oracle(planes(folder, k, index[k]))) == ref, "recomputed " + k)
    seen = {}
    for r, expected in zip(rows, schedule(index, count), strict=True):
        k, t = r["key"], r["target"]
        need((r["block"], k, t) == expected, "coverage, ordering or duplicate trial")
        need(all(type(v) in (int, float) and math.isfinite(v) and v>0
                 for v in [*r["us"], r["peak_bytes"], r["wall_ms"]]), "measurement")
        if k.startswith("cold"):
            need(r["result"] == "cold" and r["us"] == [], "cold")
        else:
            need(len(r["us"]) == 18 and len(r["result"]) == 64, "warm")
            # Each output was independently checked against NumPy during timing.
            # abs vs mask must also agree exactly, including normalized floats.
            target = t.rsplit("-",1)[0] if t not in ("node", "c") else t
            need(seen.setdefault((k, target), r["result"]) == r["result"], "unstable result")
    print(len(rows), "trials", len(index)*count*len(NAMES)*12, "timed calls", flush=True)
    return summary(head, rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("report", type=Path, help="new directory for run or existing directory for check")
    ap.add_argument("--run", type=Path, help="folder containing raw/ and inputs.json")
    ap.add_argument("--folder", type=Path, help="also recompute references from these pixels")
    ap.add_argument("--smoke", action="store_true", help="wiring check, never accepted by normal verify")
    args = ap.parse_args()
    stream = args.report / "timing.jsonl"
    sums = args.report / "summary.json"
    if args.run:
        args.report.mkdir()
        os.environ["MOON_CC"] = "cl.exe" if WIN else "cc"
        with tempfile.TemporaryDirectory() as tmp, stream.open("x", encoding="utf8", newline="\n") as f:
            run(args.run.resolve(), Path(tmp).resolve(), f, args.smoke)
    computed = check(stream, args.run or args.folder, args.smoke)
    if args.run:
        with sums.open("x", encoding="utf8", newline="\n") as f:
            json.dump(computed, f, allow_nan=False, indent=2)
            f.write("\n")
    need(computed == json.loads(sums.read_bytes()), "wrong summary")
    print("all input, schedule and summary checks passed" if args.run or args.folder else
          "archived source, schedule and summary checks passed")


if __name__ == "__main__":
    main()
