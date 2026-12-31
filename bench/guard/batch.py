"""Fresh CLI processes on all 29 local CC0 originals. Wall includes FFmpeg."""
import argparse
import ctypes
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess as sp
import sys
from tempfile import TemporaryFile
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "5bb68d0c72c39c2ddc86f497a3f2344765175ed6"


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def measure(argv):
    with TemporaryFile() as out:
        start = perf_counter_ns()
        with sp.Popen(argv, stdout=out) as child:
            if os.name == "nt":
                status = child.wait()
                elapsed = perf_counter_ns() - start
                class Usage(ctypes.Structure):
                    _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                                ("peak", ctypes.c_size_t), ("other", ctypes.c_size_t * 7)]
                usage = Usage()
                usage.cb = ctypes.sizeof(usage)
                need(ctypes.windll.psapi.GetProcessMemoryInfo(
                    ctypes.c_void_p(int(child._handle)), ctypes.byref(usage), usage.cb), "memory")
                peak = usage.peak
            else:
                _, state, usage = os.wait4(child.pid, 0)
                elapsed = perf_counter_ns() - start
                child.returncode = status = os.waitstatus_to_exitcode(state)
                peak = usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)
        need(status == 2 and peak > 0, "expected mixed or rejected batch")
        out.seek(0)
        return elapsed / 1e6, peak, [json.loads(line) for line in out]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "media", "output"):
        cli.add_argument(name, type=Path)
    a = cli.parse_args()
    def git(path, *args):
        return sp.check_output(["git", "-C", path, *args]).decode().strip()
    need(git(a.baseline, "rev-parse", "HEAD") == BASE and
         not git(a.baseline, "status", "--porcelain", "--untracked-files=no"), "wrong baseline")
    exe = "framegate.exe" if os.name == "nt" else "framegate"
    paths = {"A": a.baseline.resolve() / "dist" / exe, "B": ROOT / "dist" / exe}
    builds = {k: dict(size=p.stat().st_size, sha256=digest(p)) for k, p in paths.items()}
    need(builds["A"]["sha256"] != builds["B"]["sha256"], "identical CLI executables")
    need(not git(ROOT,"diff","HEAD","--name-only","--","*.mbt","moon.pkg","moon.mod",
                 "cmd/native/moon.pkg","scripts/build-native.py"), "uncommitted CLI changes")
    roster = json.loads((HERE.parent / "loops/manifest.json").read_bytes())["sources"]
    files = [a.media.resolve() / name for name in sorted(roster)]
    def verify():
        need(len(files) == 29 and all(not p.is_symlink() and digest(p) == roster[p.name]["sha256"]
                                      for p in files), "recordings")
        need(all(digest(p) == builds[k]["sha256"] for k, p in paths.items()), "binary changed")
    verify()
    profile = HERE.parent / "paired/results/profile.json"
    reference, hold, rows = None, None, []
    for block, order in enumerate([tuple("ABG"), *permutations("ABG")]):
        for mode in order:
            flags = ["--guard-seam"] if mode == "G" else ["--jsonl", "--strict-decode", "--scan-motion"]
            ms, peak, results = measure([paths.get(mode, paths["B"]), *flags, profile, *files])
            if mode == "G":
                need(all(r["action"] == "reject" and not r["passed"] for r in results),
                     "expected D29 full profile rejection")
                hold = hold or results
                need(results == hold, "unstable guard")
                results = [r["audit"] for r in results]
            reference = reference or results
            need(results == reference and [r["file"] for r in results] == [p.name for p in files]
                 and all(r["scan"]["count"] >= 3 and not r["passed"] for r in results), "audit drift")
            rows.append(dict(block=block, mode=mode, ms=ms, peak_bytes=peak))
        print(block, "".join(order), flush=True)
    verify()
    summary = {}
    for mode in "ABG":
        active = [r for r in rows if r["mode"] == mode and r["block"]]
        times = [r["ms"] for r in active]
        summary[mode] = dict(p50_ms=median(times), p95_ms=max(times),
                             median_files_s=median(29000 / x for x in times),
                             peak_bytes=max(r["peak_bytes"] for r in active))
    def fingerprint(obj):
        return sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()
    def version(cmd):
        return sp.check_output(cmd).decode().splitlines()[0]
    data = dict(os=platform.platform(), arch=platform.machine(), machine=platform.processor(),
                moon=version(["moon", "version"]), moonc=version(["moonc", "-v"]),
                ffmpeg=version(["ffmpeg", "-version"]), ffprobe=version(["ffprobe", "-version"]),
                profile=digest(profile), baseline=BASE, candidate=git(ROOT,"rev-parse","HEAD"),
                build_recipe="python scripts/build-native.py in each checkout",
                memory_method=("PeakWorkingSetSize of the CLI" if os.name == "nt" else
                               "wait4 ru_maxrss in bytes, may include descendant high-water marks"),
                builds=builds, count=len(files),
                input_manifest=fingerprint(roster), audit=fingerprint(reference), guard=fingerprint(hold),
                rows=rows, summary=summary)
    with a.output.open("x", newline="\n", encoding="utf8") as out:
        json.dump(data, out, allow_nan=False, indent=2)
        out.write("\n")
    print("FRAMEGATE_BATCH", json.dumps(summary))


if __name__ == "__main__":
    main()
