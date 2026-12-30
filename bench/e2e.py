"""Time built CLIs, including fresh processes, ffprobe, FFmpeg and JSONL output.

moon build --target js
moon build --target js --release
python bench/e2e.py result.json --native PATH_TO_RELEASE_BINARY --rounds 9

Optional --cc ORIGINAL_WEBM (see VALIDATION.md), --kv LOCAL_VIDEO [LOCAL_VIDEO ...].
--js-only is a harness check. First observations are separate, OS caches stay live.
This measures the complete CLI architecture, not a language or decoder speedup.
"""

import argparse
import hashlib
import json
import math
import platform
import random
import re
import shutil
import statistics
import subprocess as sp
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = "a69f514d6adf9e2ffb5e170c7fe1325a3cb48b48826e8e2d3a81030bbff6f0fb"
CASES = ("tiny", "batch", "scan", "strict", "cc", "kv", "stock")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def commands(tmp, native, result, baseline):
    # preflight.mjs resolves its bundle relative to itself at a fixed debug path.
    # Stage byte-identical collectors with only the compiled bundle changed.
    collector = baseline / "scripts/preflight.mjs"
    result["collector_sha256"] = digest(collector)
    cmds = {}
    for mode in ("debug", "release"):
        stage = tmp / mode
        core = baseline / f"_build/js/{mode}/build/cmd/main/main.js"
        for source, target in [(collector, stage / "scripts/preflight.mjs"),
                               (core, stage / "_build/js/debug/build/cmd/main/main.js")]:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        cmds[f"js_{mode}"] = ["node", stage / "scripts/preflight.mjs"]
        result[f"js_{mode}"] = dict(sha256=digest(core), bundle_bytes=core.stat().st_size)
    if native:
        cmds["native_release"] = [native.resolve(strict=True)]
        result["native_release"] = dict(sha256=digest(native), binary_bytes=native.stat().st_size)
    return cmds


def inputs(tmp, name, args):
    if name == "cc":
        if not args.cc or digest(args.cc) != PUBLIC:
            raise SystemExit("Expected the original CC0 WebM pinned in VALIDATION.md")
        return ["--scan-motion"], ROOT / "examples/cc-loop.json", [args.cc], [False]
    if name in ("kv", "stock"):
        preset, files = ("kv-loop-1080p", args.kv) if name == "kv" else ("stock-loop-4k", args.stock)
        if not files or not all(p.is_file() for p in files):
            raise SystemExit("Expected regular local video files")
        return ["--scan-motion"], preset, files, None

    def encode(key, source, frames):
        dest = tmp / f"{key}.mp4"
        if not dest.exists():
            sp.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source,
                    "-frames:v", str(frames), "-threads", "1", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-preset", "ultrafast", dest], check=True)
        return dest

    profile = dict(name=name, width=320, height=180, fps=30, video_codec="h264",
                   pixel_format="yuv420p", audio_policy="forbid", max_bytes=2000000)
    if name in ("tiny", "batch"):
        profile.update(duration_min=.39, duration_max=.51, motion_min=0, seam_max=0)
        counts = range(12, 13 if name == "tiny" else 18)
        files = [encode(n, "testsrc2=s=320x180:r=30", n) for n in counts]
        flags, expected = [], [n <= 15 for n in counts]
    else:
        profile.update(duration_min=1.95, duration_max=2.05, motion_min=.05, seam_max=.015)
        still = "color=black:s=320x180:r=30"
        loop = still + ",drawbox=color=white:t=fill:enable='between(n,12,42)'"
        files = [encode("loop", loop, 60), encode("still", still, 60)]
        flags = ["--scan-motion" if name == "scan" else "--strict-decode"]
        expected = [True, False]
    spec = tmp / f"{name}.json"
    spec.write_text(json.dumps(profile), encoding="utf-8")
    return flags, spec, files, expected


def equivalent(a, b, key=""):
    if type(a) in (int, float) and type(b) in (int, float):
        if type(a) is type(b) is int:
            return a == b
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(equivalent(v, b[k], k) for k, v in a.items())
    if isinstance(a, list):
        return len(a) == len(b) and all(equivalent(x, y) for x, y in zip(a, b))
    if key == "detail" and isinstance(a, str) and a != b:
        # MoonBit may spell numbers in finding text as 1 or 1.0.
        def parts(s):
            xs = re.split(r"(?<!\w)(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?!\w)", s)
            return [float(x) if i % 2 else x for i, x in enumerate(xs)]
        return equivalent(parts(a), parts(b))
    return a == b


class InvalidTrial(Exception):
    """Only fixed, non-identifying messages may be persisted."""


def unique_fields(items):
    obj = dict(items)
    if len(items) != len(obj):
        raise InvalidTrial("duplicate field")
    return obj


def measure(cmd, case, row, reference):
    flags, profile, files, expected = case
    argv = [*cmd, "--jsonl", *flags, profile, *files]
    start = time.perf_counter_ns()
    p = sp.run(argv, stdin=sp.DEVNULL, capture_output=True, timeout=300 * len(files))
    row.update(ns=time.perf_counter_ns() - start, exit=p.returncode)
    if p.stderr:
        row["stderr_bytes"] = len(p.stderr)
    reports = [json.loads(line, object_pairs_hook=unique_fields) for line in p.stdout.splitlines()]
    json.dumps(reports, allow_nan=False)
    if len(reports) != len(files):
        raise InvalidTrial("record count")
    for i, (report, path) in enumerate(zip(reports, files)):
        if report["file"] != path.name or type(report["passed"]) is not bool:
            raise InvalidTrial(f"bad record at index {i}")
        if any(f["code"] == "collector.error" for f in report["findings"]):
            raise InvalidTrial(f"collector error at index {i}")
        if "--scan-motion" in flags and report["scan"]["count"] < 3:
            raise InvalidTrial(f"missing scan at index {i}")
        if reference is not None and not equivalent(report, reference[i]):
            raise InvalidTrial(f"different JSONL at index {i}")
    passed = [r["passed"] for r in reports]
    if expected is not None and passed != expected:
        raise InvalidTrial("unexpected verdict")
    if p.returncode != (0 if all(passed) else 2):
        raise InvalidTrial("unexpected exit")
    return reports


def summary(rows, target, count):
    first, *ns = [r["ns"] for r in rows if r["target"] == target]
    def stats(values):
        return [round(statistics.median(values), 3),
                round(sorted(values)[math.ceil(.95 * len(values)) - 1], 3)]
    return dict(first_ms=first / 1e6, p50_p95_ms=stats([n / 1e6 for n in ns]),
                p50_p95_files_s=stats([count * 1e9 / n for n in ns]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--native", type=Path)
    mode.add_argument("--js-only", action="store_true")
    parser.add_argument("--rounds", type=int, default=9)
    parser.add_argument("--baseline", type=Path, default=ROOT,
                        help="Checkout with preflight.mjs and both JS builds (default: this tree)")
    parser.add_argument("--cc", type=Path)
    parser.add_argument("--kv", type=Path, nargs="+")
    parser.add_argument("--stock", type=Path, nargs="+")
    parser.add_argument("--only", choices=CASES, nargs="+")
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    cases = args.only or [*CASES[:4], *(k for k in CASES[4:] if getattr(args, k))]
    if len(set(cases)) != len(cases):
        parser.error("duplicate case")
    seed = 20261230
    rng = random.Random(seed)
    env = dict(os=platform.platform(), cpu=platform.processor(), python=platform.python_version())
    for tool in ("ffmpeg", "ffprobe", "node", "moonc"):
        if shutil.which(tool):
            option = "-version" if tool.startswith("ff") else "-v"
            env[tool] = sp.check_output([tool, option]).decode().splitlines()[0]
    result = dict(complete=False, seed=seed, rounds=args.rounds, environment=env, cases={})
    with tempfile.TemporaryDirectory(dir=args.output.resolve().parent) as directory:
        tmp = Path(directory)
        cmds = commands(tmp, args.native, result, args.baseline)
        args.output.touch(exist_ok=False)
        try:
            for name in cases:
                case = inputs(tmp, name, args)
                flags, profile, files, _ = case
                rows = []
                info = dict(files=len(files), flags=flags, rows=rows)
                result["cases"][name] = info
                if name not in ("kv", "stock"):
                    info.update(profile_sha256=digest(profile), input_sha256=list(map(digest, files)))
                order = list(cmds)
                reference = None
                for i in range(args.rounds + 1):
                    # Round zero is the first observation. Randomized cyclic blocks
                    # then put each target in each position once every len(cmds) rounds.
                    if i == 0 or (i - 1) % len(order) == 0:
                        rng.shuffle(order)
                    else:
                        order = order[1:] + order[:1]
                    for key in order:
                        row = dict(round=i, target=key)
                        rows.append(row)
                        try:
                            reports = measure(cmds[key], case, row, reference)
                        except Exception as e:
                            # No raw output, argv, input names or subprocess exceptions in logs.
                            row["failure"] = str(e) if isinstance(e, InvalidTrial) else type(e).__name__
                            raise SystemExit(f"{name} {key} round {i}: {row['failure']}") from None
                        if reference is None:
                            reference = reports
                            info["passed"] = [r["passed"] for r in reports]
                info["summary"] = {k: summary(rows, k, len(files)) for k in cmds}
                print(name, info["summary"], flush=True)
            result["complete"] = True
        finally:
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
