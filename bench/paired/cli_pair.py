"""Matched Windows x64 native release builds. Use a VS x64 developer prompt.

python -B bench/paired/cli_pair.py run MEDIA_DIR PROFILE.json RESULTS.jsonl NEW.json
python -B bench/paired/cli_pair.py verify NEW.json
python -B bench/paired/cli_pair.py verify NEW.json --sources --inputs MEDIA_DIR PROFILE.json RESULTS.jsonl

Use the 17 holdout originals and the pre-fusion holdout_cli.py profile and JSONL.
Each time covers a fresh process through stdout capture, including FFmpeg. Pair 0
is warm-up. With ten measured pairs nearest-rank p95 is the observed maximum.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess as sp
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
MEASURE = "cmd/native/measure.mbt"
FUSED = b"    guard @lib.analyze_gray(raw, 160, 90) is Some((w, stats)) else {"
SPLIT = (b"    guard @lib.scan_gray(raw, 14400) is Some(w) &&",
         b"      @lib.temporal_stats(raw, 160, 90) is Some(stats) else {")
MODES = ("split", "fused")
FLAGS = ["--jsonl", "--scan-motion", "--strict-decode"]
PAIRS = 10


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse(raw):
    def unique(items):
        obj = dict(items)
        need(len(items) == len(obj), "duplicate JSON field")
        return obj
    obj = json.loads(raw, object_pairs_hook=unique)
    json.dumps(obj, allow_nan=False)
    return obj


def sources():
    paths = ["moon.mod", "moon.pkg", "cmd/native/moon.pkg", "scripts/build-native.py"]
    for folder in (ROOT, ROOT / "cmd/native"):
        paths.extend(p.relative_to(ROOT).as_posix() for p in sorted(folder.glob("*.mbt"))
                     if not p.name.endswith(("_test.mbt", "_wbtest.mbt")))
    original = {p: (ROOT / p).read_bytes() for p in paths}
    raw = original[MEASURE]
    lines = raw.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line in (FUSED + b"\n", FUSED + b"\r\n")]
    need(len(matches) == 1 and raw.count(b"@lib.analyze_gray(") == 1,
         "expected exactly one fused guard in cmd/native/measure.mbt")
    i = matches[0]
    newline = lines[i][len(FUSED):]
    lines[i] = newline.join(SPLIT) + newline
    split = {**original, MEASURE: b"".join(lines)}
    ids = dict(fused={p: sha(data) for p, data in original.items()},
               split_measure=sha(split[MEASURE]), runner=sha(Path(__file__).read_bytes()))
    return {"split": split, "fused": original}, ids


def build(folder, files):
    for relative, data in files.items():
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    sp.run([sys.executable, "-B", "-X", "utf8", "scripts/build-native.py"], check=True,
           cwd=folder, env=dict(os.environ, MOON_CC="cl.exe", CC="cl.exe"), stdout=sp.DEVNULL)
    exe = folder / "dist/framegate.exe"
    data = exe.read_bytes()
    offset = int.from_bytes(data[60:64], "little")
    need(data[offset:offset + 6] == b"PE\0\0\x64\x86", "expected an x64 PE executable")
    return exe, dict(bytes=len(data), sha256=sha(data))


def manifest():
    files = parse((ROOT / "examples/holdout.json").read_bytes())["sources"]
    need(len(files) == len({f["sha256"] for f in files.values()}) == 17, "holdout roster")
    return {k: files[k] for k in sorted(files, key=lambda s: s.encode("utf-16-be"))}


def inputs(media, profile, results):
    roster = manifest()
    need({p.name for p in media.iterdir()} == set(roster), "expected dedicated holdout directory")
    for name, entry in roster.items():
        p = media / name
        need(p.is_file() and not p.is_symlink() and p.stat().st_size == entry["bytes"] and
             sha(p.read_bytes()) == entry["sha256"], "holdout file mismatch")
    spec = profile.read_bytes()
    title = parse(spec)["name"]
    expected = results.read_bytes().replace(b"\r\n", b"\n")
    records = [parse(line) for line in expected.splitlines()]
    need([r["file"] for r in records] == list(roster), "expected 17 ordered reports")
    for r in records:
        need(r["profile"] == title and type(r["passed"]) is bool and r["scan"]["count"] >= 3
             and all(f["code"] != "collector.error" for f in r["findings"]), "invalid baseline")
    need(any(not r["passed"] for r in records), "baseline must include a rejection")
    return expected, dict(media_sha256=[f["sha256"] for f in roster.values()],
                          profile_sha256=sha(spec), jsonl_lf_sha256=sha(expected))


def schedule():
    for pair in range(PAIRS + 1):
        for mode in (MODES[::-1] if pair % 2 else MODES):
            yield pair, mode


def summarize(rows, expected_hash):
    need(len(rows) == 2 * (PAIRS + 1), "incomplete pair count")
    times = {m: [] for m in MODES}
    for (pair, mode), r in zip(schedule(), rows):
        need(type(r["pair"]) is int and r["pair"] == pair and r["mode"] == mode, "order")
        need(type(r["ns"]) is int and r["ns"] > 0 and r["exit"] == 2 and r["records"] == 17
             and r["jsonl_lf_sha256"] == expected_hash, f"invalid pair {pair} {mode}")
        if pair:
            times[mode].append(r["ns"])
    result = {}
    for mode in MODES:
        t = times[mode]
        result[mode] = dict(p50_ms=statistics.median(t) / 1e6,
                            p95_ms=sorted(t)[(95 * len(t) - 1) // 100] / 1e6)
    pairs = list(zip(times["split"], times["fused"]))
    result["wins"] = dict(split=sum(a < b for a, b in pairs), fused=sum(a > b for a, b in pairs),
                          tied=sum(a == b for a, b in pairs))
    return result


def run(args):
    need(os.name == "nt", "run from a Windows x64 MSVC developer prompt")
    variants, ids = sources()
    expected, fingerprints = inputs(*args.inputs)
    media, profile, _ = args.inputs
    need(args.report.resolve().parent != media.resolve(), "keep output outside the inputs")
    env = dict(os=platform.platform(), cpu=platform.processor(), python=platform.python_version())
    for tool in ("moonc", "ffmpeg", "ffprobe"):
        flag = "-v" if tool == "moonc" else "-version"
        env[tool] = sp.check_output([tool, flag]).decode().splitlines()[0]
    banner = sp.run(["cl.exe"], stdout=sp.PIPE, stderr=sp.STDOUT).stdout
    # Localized MSVC banners can put the architecture before the version.
    version = re.search(rb"(\d+\.\d+\.\d+(?:\.\d+)?)", banner)
    need(version and b"x64" in banner.lower(), "expected x64 cl.exe on PATH")
    env["cl_x64"] = version.group(1).decode()
    report = dict(complete=False, inputs=fingerprints, sources=ids, flags=FLAGS,
                  environment=env, binaries={}, rows=[])
    with args.report.open("x", encoding="utf-8") as dest:
        try:
            with tempfile.TemporaryDirectory(dir=args.report.resolve().parent) as tmp:
                commands = {}
                for mode in MODES:
                    exe, report["binaries"][mode] = build(Path(tmp) / mode, variants[mode])
                    commands[mode] = [exe, *FLAGS, profile, media]
                for pair, mode in schedule():
                    start = time.perf_counter_ns()
                    p = sp.run(commands[mode], capture_output=True, stdin=sp.DEVNULL, timeout=600)
                    elapsed = time.perf_counter_ns() - start
                    raw = p.stdout.replace(b"\r\n", b"\n")
                    report["rows"].append(dict(pair=pair, mode=mode, ns=elapsed, exit=p.returncode,
                                               records=len(raw.splitlines()), jsonl_lf_sha256=sha(raw)))
                    # Byte equality inherits all 17 prechecked rows, including the collector check.
                    need(p.returncode == 2 and raw == expected, f"output or exit mismatch {pair} {mode}")
            need(inputs(*args.inputs)[1] == fingerprints, "inputs changed during run")
            report["summary"] = summarize(report["rows"], fingerprints["jsonl_lf_sha256"])
            report["complete"] = True
        finally:
            json.dump(report, dest, indent=2)
            dest.write("\n")
    return report["summary"]


def verify(args):
    report = parse(args.report.read_bytes())
    need(report["complete"] is True and report["flags"] == FLAGS, "incomplete or wrong protocol")
    ids = report["inputs"]
    need(ids["media_sha256"] == [f["sha256"] for f in manifest().values()], "wrong roster")
    source = report["sources"]
    need(source["split_measure"] != source["fused"][MEASURE] and
         all(re.fullmatch("[a-f0-9]{64}", h) for h in (
             ids["profile_sha256"], ids["jsonl_lf_sha256"], source["runner"],
             source["split_measure"], *source["fused"].values())), "source or input digest")
    for mode in MODES:
        binary = report["binaries"][mode]
        need(binary["bytes"] > 0 and re.fullmatch("[a-f0-9]{64}", binary["sha256"]), "artifact")
    if args.inputs:
        need(inputs(*args.inputs)[1] == ids, "input mismatch")
    if args.sources:
        need(sources()[1] == report["sources"], "source mismatch")
    summary = summarize(report["rows"], ids["jsonl_lf_sha256"])
    need(json.dumps(summary, sort_keys=True) == json.dumps(report["summary"], sort_keys=True),
         "summary mismatch")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    run_cli = sub.add_parser("run")
    run_cli.add_argument("inputs", type=Path, nargs=3)
    run_cli.add_argument("report", type=Path)
    verify_cli = sub.add_parser("verify")
    verify_cli.add_argument("report", type=Path)
    verify_cli.add_argument("--inputs", type=Path, nargs=3)
    verify_cli.add_argument("--sources", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args) if args.action == "run" else verify(args), indent=2))
