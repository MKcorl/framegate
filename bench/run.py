"""Reproducible, serial scan_gray differential microbenchmark (stdlib only)."""
import argparse
import base64
import ctypes
from datetime import datetime, timezone
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import shutil
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
SOURCES = ("framegate.mbt", "scan.mbt", "moon.mod", "moon.pkg")
INPUTS = ("still", "local", "noise")
PIXELS = 160 * 90
LENGTH = 300 * PIXELS
SEED = 20261
WARMUP = 6
COLD = {"count": 3, "interior_index": 1, "longest_hold": 1,
        "hold_start": 0, "frames": [[65], [66], [65]]}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def version(cmd):
    out = sp.check_output(cmd, stderr=sp.STDOUT).decode("utf-8", "replace")
    return re.split(r" [A-Za-z]:[\\/]| /", out.splitlines()[0])[0]


def reference(kind):
    """Independent reconstruction, group runs, then exhaustive max by distance."""
    if kind == "noise":
        state = SEED
        chunk = bytearray()
        for _ in range(65536):
            state = (state * 25173 + 13849) & 65535
            chunk.append(state >> 8)
        assert state == SEED
        data = bytes((chunk * math.ceil(LENGTH / len(chunk)))[:LENGTH])
    else:
        original = bytes((i * 17) & 255 for i in range(PIXELS))
        pair = [bytearray(original), bytearray(original)]
        if kind == "local":
            for n, level in enumerate((30, 220)):
                for y in range(41, 49):
                    pair[n][160*y + 76:160*y + 84] = bytes([level]) * 8
        data = b"".join(pair[(i // 4) % 2] for i in range(300))
    frames = [data[i:i+PIXELS] for i in range(0, LENGTH, PIXELS)]
    runs = [len(list(g)) for _, g in itertools.groupby(frames)]
    hold = max(runs)
    index = max(range(1, len(frames) - 1), key=lambda i:
                sum(abs(a-b) for a, b in zip(frames[0], frames[i])))
    witness = dict(count=len(frames), interior_index=index, longest_hold=hold,
                   hold_start=sum(runs[:runs.index(hold)]),
                   frames=[list(frames[i]) for i in (0, index, -1)])
    signature = 0
    for value in data:
        signature = (signature * 31 + value) % 16777213
    return data, signature, witness


def build(work, report, mingw):
    exe = "runner.exe" if os.name == "nt" else "runner"
    runner = work / "cmd" / "runner"
    runner.mkdir(parents=True)
    for source in SOURCES:
        shutil.copyfile(HERE.parent / source, work / source)
    shutil.copyfile(HERE / "runner.mbt.in", runner / "main.mbt")
    shutil.copyfile(HERE / "moon.pkg.in", runner / "moon.pkg")
    commands = {"node": ["node", str(HERE / "reference.mjs")]}
    for target in ("js", "wasm", "wasm-gc", "native"):
        print("Building", target, flush=True)
        args = ["moon", "build", "--target", target, "--release", "-j", "2"]
        result = sp.run(args, cwd=work, stdout=sp.PIPE, stderr=sp.STDOUT)
        directory = work / "_build" / target / "release" / "build"
        binary = directory / "cmd" / "runner"
        info = report["build"][target] = {"command": args, "exit": result.returncode}
        if result.returncode:
            log = result.stdout.decode("utf-8", "replace")
            print(log[-1500:], file=sys.stderr)
            marker = "Currently only MSVC is supported on Windows"
            # Old MinGW cannot compile unused asynchronous runtime objects.
            # Opt-in only. Link the release object and unmodified sync runtime.
            if not (target == "native" and mingw and os.name == "nt" and marker in log):
                raise RuntimeError("release build failed for " + target)
            objects = ["runtime-" + name + ".obj" for name in
                       ("runtime", "env", "backtrace", "utf")]
            link = ["gcc", "-o", "cmd/runner/runner.exe", "-O2",
                    "cmd/runner/__moonbit_link_core__/runner.obj", *objects, "-lm"]
            info.update(error=marker, fallback=link, compiler=version(["gcc", "--version"]))
            sp.run(link, cwd=directory, check=True)
        if target == "native":
            commands[target] = [str(binary / exe)]
        elif target == "js":
            commands[target] = ["node", str(binary / "runner.js")]
        else:
            commands[target] = ["moonrun", str(binary / "runner.wasm")]
    return commands


def measure(command, work):
    """Read the child OS high-water mark (no polling), including runtime."""
    with tempfile.TemporaryFile(dir=work) as output:
        start = time.perf_counter_ns()
        with sp.Popen(command, stdout=output) as p:
            if os.name == "nt":
                status = p.wait()
                elapsed = time.perf_counter_ns() - start
                # PROCESS_MEMORY_COUNTERS: DWORD cb, PageFaultCount, 8 SIZE_Ts.
                class Memory(ctypes.Structure):
                    _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                                ("peak", ctypes.c_size_t), ("other", ctypes.c_size_t * 7)]
                mem = Memory()
                mem.cb = ctypes.sizeof(mem)
                ok = ctypes.windll.psapi.GetProcessMemoryInfo(
                    ctypes.c_void_p(int(p._handle)), ctypes.byref(mem), mem.cb)
                if not ok or not mem.peak:
                    raise OSError("GetProcessMemoryInfo failed")
                peak = mem.peak
            else:
                _, state, usage = os.wait4(p.pid, 0)
                elapsed = time.perf_counter_ns() - start
                p.returncode = status = os.waitstatus_to_exitcode(state)
                peak = usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)
            if status:
                raise RuntimeError(f"child failed with exit status {status}")
        output.seek(0)
        lines = output.read().splitlines()
        return elapsed / 1e6, peak, [json.loads(line) for line in lines]


def percentiles(data):
    xs = sorted(data)
    return {f"p{p}": round(xs[math.ceil(len(xs)*p/100)-1], 5) for p in (50, 95)}


def summarize(rows, names):
    summary = {}
    for name in names:
        by_name = [r for r in rows if r["target"] == name]
        cold = [r["wall_ms"] for r in by_name if r["input"] == "cold"]
        dest = summary[name] = {"cold_ms": percentiles(cold)}
        for kind in INPUTS:
            runs = [r for r in by_name if r["input"] == kind]
            times = [us/1000 for r in runs for us in r["us"][WARMUP:]]
            peaks = [r["peak_bytes"] for r in runs]
            dest[kind] = {"n": len(times), "ms": percentiles(times),
                          "MiB_per_s": percentiles([LENGTH * 1000 / 2**20 / ms for ms in times]),
                          "peak_MiB_max": round(max(peaks) / 2**20, 4)}
    return summary


def run(args, work, report):
    commands = build(work, report, args.mingw_sync)
    report["artifact_bytes"] = {k: Path(v[-1]).stat().st_size for k, v in commands.items()}
    refs = {}
    for kind in INPUTS:
        data, signature, witness = reference(kind)
        for name, command in commands.items():
            text = sp.check_output([*command, "verify", kind])
            actual = base64.b64decode(b"".join(text.splitlines()), validate=True)
            if data != actual:
                raise ValueError(f"input mismatch for {name}/{kind}")
        refs[kind] = signature, witness
        report["validated"][kind] = {
            "input_sha256": sha(data), "signature": signature,
            "witness": {k: v for k, v in witness.items() if k != "frames"},
            "frames_sha256": [sha(bytes(frame)) for frame in witness["frames"]]}
        print("Verified bytes", kind, flush=True)
    rng = random.Random(SEED)
    for block in range(args.blocks):
        order = list(itertools.product(commands, ("cold", *INPUTS)))
        rng.shuffle(order)
        for name, kind in order:
            wall, peak, values = measure([*commands[name], kind], work)
            row = {"block": block, "target": name, "input": kind,
                   "wall_ms": wall, "peak_bytes": peak}
            if kind == "cold":
                if values != [COLD]:
                    raise ValueError(f"cold mismatch for {name}")
            else:
                sig, times, witness = values
                if (sig, witness) != refs[kind]:
                    raise ValueError(f"output mismatch for {name}/{kind}")
                if len(times) != 18 or any(t <= 0 or not math.isfinite(t) for t in times):
                    raise ValueError("bad timing")
                row["us"] = [round(t, 4) for t in times]
            report["rows"].append(row)
        print("Completed block", block + 1, flush=True)
    report["summary"] = summarize(report["rows"], commands)
    report["complete"] = True


def power_scheme():
    if os.name == "nt":
        try:
            out = sp.check_output(["powercfg", "/getactivescheme"])
            match = re.search(rb"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", out)
            return match.group().decode("ascii") if match else None
        except (OSError, sp.CalledProcessError):
            pass
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--blocks", type=int, default=20)
    parser.add_argument("--mingw-sync", action="store_true",
                        help="allow synchronous runtime link after MinGW/MSVC conflict")
    args = parser.parse_args()
    if args.blocks < 1:
        parser.error("--blocks must be positive")
    if args.output.exists():
        parser.error("choose a new output file")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cpu = json.loads(sp.check_output(["node", "-p",
        "JSON.stringify([require('os').cpus()[0].model,require('os').cpus().length,require('os').totalmem()])"]))
    report = dict(complete=False, utc=datetime.now(timezone.utc).isoformat(),
                  system=platform.platform(), machine=platform.machine(), cpu=cpu[0],
                  logical_cpus=cpu[1], ram_bytes=cpu[2], python=platform.python_version(),
                  moon=version(["moon", "version"]), moonc=version(["moonc", "-v"]),
                  moonrun=version(["moonrun", "--version"]), node=version(["node", "-v"]),
                  v8=version(["node", "-p", "process.versions.v8"]),
                  power_scheme=power_scheme(), seed=SEED, length=LENGTH, warmup_after_first=WARMUP, blocks=args.blocks,
                  sources={p.name: sha(p.read_bytes()) for p in
                           [*(HERE.parent / s for s in SOURCES), HERE / "reference.mjs",
                            HERE / "runner.mbt.in", HERE / "moon.pkg.in", Path(__file__)]},
                  build={}, validated={}, rows=[])
    try:
        with tempfile.TemporaryDirectory(dir=args.output.resolve().parent) as temp:
            run(args, Path(temp), report)
    finally:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
