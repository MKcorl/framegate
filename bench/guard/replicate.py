"""Independent native replication on all D29 recordings or the frozen raw17 inputs.

This follow-up adds a hand-written C SSE2 reference on x86-64. It is not
part of the original decision gate. No CPU or FFmpeg time outside the scan
is credited to the kernel. Six blocks per clip and target, 3 AB and 3 BA.
"""
from contextlib import chdir
import argparse
import importlib.util
import json
import os
from pathlib import Path
import platform
from random import Random
import re
from statistics import median
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_sse

# run_pair also imports bench/run.py under its short name.
spec = importlib.util.spec_from_file_location("guard_trial", HERE / "run.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)
need, sha, grid = trial.need, trial.sha, trial.grid


def control(work, builds, commands):
    if platform.machine().lower() not in {"amd64", "x86_64"}:
        return
    c = make_sse.create(work)
    cmd = [s.replace("reference", "sse2") for s in builds["c"]["command"]]
    grid.execute(cmd, work)
    exe = work / ("sse2.exe" if trial.WIN else "sse2")
    builds["sse2"] = dict(command=cmd, source=sha(c.read_bytes()),
                           sha256=sha(exe.read_bytes()), size=exe.stat().st_size)
    commands["sse2"] = [str(exe)]


def js_change(commands):
    a, b = [Path(commands["js" + s][-1]).read_bytes() for s in "AB"]
    if a == b:
        return {"identical": True}
    x = a.splitlines()
    y = b.splitlines()
    norm = lambda data: re.sub(rb"(_[a-zA-Z]+_)[0-9]+", rb"\1#", data)
    return dict(identical=False, differing_lines=sum(i != j for i, j in zip(x,y)),
                same_line_count=len(x) == len(y), same_after_renumbering=norm(a) == norm(b))


def inputs(folder, raw17, roster):
    if raw17:
        for key, meta in roster.items():
            data = (folder / (key + ".gray")).read_bytes()
            need(len(data) == 14400 * meta["frames"] and sha(data) == meta["sha256"], key)
            yield key, data
    else:
        manifest = json.loads((HERE.parent / "loops/manifest.json").read_bytes())["sources"]
        need(len(manifest) == 29, "D29")
        for name, meta in sorted(manifest.items()):
            p = folder / name
            need(not p.is_symlink() and sha(p.read_bytes()) == meta["sha256"], name)
            data = sp.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-threads:v","1",
                "-filter_threads","1","-protocol_whitelist","file,pipe","-format_whitelist","matroska",
                "-noautorotate","-i",p,"-map","0:v:0","-vf","scale=160:90:flags=area,format=gray",
                "-fps_mode","passthrough","-frames:v","2331","-f","rawvideo","-pix_fmt","gray","-"],
                timeout=180)
            count, rem = divmod(len(data),14400)
            need(not rem and 3 <= count <= 2330, name)
            yield p.stem, data


def results(times):
    reports = {}
    for target in times:
        if target == "nativeB":
            continue
        # Compare within block, then equally weight clips regardless of length.
        rows = {}
        for key, trials in times[target].items():
            ab = times["nativeB"][key]
            need(len(ab) == len(trials) == 6, "blocks")
            rows[key] = {q: median(f(x[6:]) / f(y[6:]) for x,y in zip(trials,ab,strict=True))
                         for q,f in (("p50",median),("p95",max))}
        reports[target] = dict(p50=median(x["p50"] for x in rows.values()),
                               p95=median(x["p95"] for x in rows.values()),
                               slower_B=[k for k,v in rows.items() if v["p50"] < 1])
    return reports


def run(tmp, folder, dst, raw17):
    pair, commands, builds, sources, roster = trial.build(tmp)
    control(tmp, builds, commands)
    others = [name for name in ("c", "sse2") if name in commands]
    targets = ["nativeA", "nativeB", *others]
    refs, clips = {}, {}
    host = grid.host()
    for k, data in inputs(folder, raw17, roster):
        path = tmp / (k + ".gray")
        path.write_bytes(data)
        ref = refs[k] = pair.oracle(data)
        clips[k] = dict(frames=len(data)//14400, sha256=sha(data), proof=grid.snapshot(ref))
        for t in targets:
            out = list(map(json.loads, grid.execute([*commands[t],"check",path.name]).splitlines()))
            if t in others:
                need(out.pop() == [0]*18, "check mode")
            grid.match(out,ref)
    need(len(refs) == (17 if raw17 else 29), "roster size")
    print("Verified all native and C witnesses", len(refs), flush=True)
    rng, rows = Random(trial.SEED), []
    first = {k:rng.sample(range(6),3) for k in refs}
    times = {t:{k:[] for k in refs} for t in targets}
    for b in range(6):
        jobs = [(k,t) for k in refs for t in ["pair",*others]]
        rng.shuffle(jobs)
        for k,t in jobs:
            order = targets[:2] if b in first[k] else targets[1::-1]
            for target in (order if t == "pair" else [t]):
                wall, peak, out = pair.measure([*commands[target],"fused",k+".gray"],tmp)
                us = pair.inspect(out,refs[k])
                grid.match(out[:2],refs[k])
                times[target][k].append(us)
                rows.append([b,k,target,us,wall,peak])
        print("block",b,flush=True)
    for k,r in clips.items():
        need(sha((tmp/(k+".gray")).read_bytes()) == r["sha256"], k)
    for t in targets:
        need(sha(Path(commands[t][-1]).read_bytes()) == builds[t]["sha256"], t)
    summary = results(times)
    receipt = dict(group="raw17" if raw17 else "D29", host=host, builds=builds, sources=sources,
                   js=js_change(commands), clips=clips, columns=["block","key","target","us","wall_ms","peak_bytes"],
                   rows=rows, ratios_to_nativeB=summary)
    with dst.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(receipt, allow_nan=False, separators=(",",":"))+"\n")
    print("FRAMEGATE_REPLICATION",json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--raw17",action="store_true")
    args = parser.parse_args()
    for var in ["CL","_CL_","NODE_OPTIONS","CFLAGS","CPPFLAGS","LDFLAGS","MOONFLAGS"]:
        need(not os.environ.get(var), "unset "+var)
    os.environ.update(MOON_CC="cl.exe" if trial.WIN else "cc", CC="cl" if trial.WIN else "cc",
                      OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
    folder, dst = args.folder.resolve(), args.output.resolve()
    with TemporaryDirectory(prefix="guard-replicate-") as temp, chdir(temp):
        run(Path(temp).resolve(),folder,dst,args.raw17)
