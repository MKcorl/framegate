"""Host-local paired full CLI test. Requires Python 3.10+, NumPy and the native build tools.

python -I -B -X utf8 bench/integer/cli.py run MEDIA PREPARED OUTDIR
python -I -B -X utf8 bench/integer/cli.py verify OUTDIR

Use a fresh holdout_prepare.py directory on each host. Only OUTDIR is publishable.
Pair zero warms both executables. Timings include process startup, probe, decoding
and JSONL capture. Nearest-rank p95 over ten observations is the observed maximum.
"""

import argparse
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import statistics
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PAIR = HERE.parent / "paired"
sys.path[:0] = [str(HERE), str(PAIR), str(ROOT / "scripts")]
import edits
import holdout_cli as field
import variant
from cli_pair import manifest, sources, sha, need
from holdout_cli import digest, parse, same, write

MODES = ("abs", "mask")
FLAGS = ["--strict-decode", "--scan-motion", "--jsonl"]
SEED = 315793
OUTPUTS = {"run.json", "oracle.json", "originals.jsonl", "controls.jsonl"}
# Native build inputs at 78d5828. Hash the sorted path -> LF-normalized SHA256 map.
BASELINE = "d5d74cfdf494acacb5b768a425c543bcf55e340352e7b42bfea5d7efaba482d8"


def snapshot():
    original = sources()[0]["fused"]
    versions = variant.alternatives()
    ids = {k: sha(v.replace(b"\r\n", b"\n")) for k, v in original.items()}
    need(sha(json.dumps(ids, sort_keys=True).encode()) == BASELINE and
         versions["abs"] == original["temporal.mbt"], "expected unchanged fused baseline")
    builds = {m: {**original, "temporal.mbt": versions[m]} for m in MODES}
    helpers = [Path(__file__), HERE / "variant.py", PAIR / "sign_probe.py", PAIR / "cli_pair.py",
               PAIR / "edits.py", ROOT / "scripts/holdout_cli.py", ROOT / "scripts/holdout_prepare.py",
               ROOT / "scripts/holdout_oracle.py", ROOT / "examples/field-batch.json"]
    return builds, dict(base=variant.BASE, native_sha256=BASELINE, mask_sha256=sha(versions["mask"]),
                        helpers={p.name: sha(p.read_bytes().replace(b"\r\n", b"\n")) for p in helpers})


def build(folder, files):
    for key, data in files.items():
        path = folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    sp.run([sys.executable, "-I", "-B", "-X", "utf8", "scripts/build-native.py"],
           cwd=folder, stdout=sp.DEVNULL, check=True)
    exe = folder / "dist" / ("framegate.exe" if os.name == "nt" else "framegate")
    return exe, dict(bytes=exe.stat().st_size, sha256=digest(exe))


def environment():
    # No environment dump, usernames, hostnames, command lines or executable paths.
    env = dict(system=platform.system(), release=platform.release(), arch=platform.machine(),
               logical_cpus=os.cpu_count(), python=platform.python_version(), numpy=edits.np.__version__)
    compiler = ["cl.exe"] if os.name == "nt" else ["cc", "--version"]
    for key, cmd in {"moonc": ["moonc", "-v"], "ffmpeg": ["ffmpeg", "-version"],
                     "ffprobe": ["ffprobe", "-version"], "system_cc": compiler}.items():
        line = sp.run(cmd, stdout=sp.PIPE, stderr=sp.STDOUT).stdout.splitlines()[0]
        match = re.search(rb"\d+(?:\.\d+)+(?:[-+._a-zA-Z0-9]*)", line)
        env[key] = match[0].decode("ascii") if match else "unknown"
    return env


def check_media(media, roster):
    need({p.name for p in media.iterdir()} == set(roster), "dedicated holdout directory required")
    for name, spec in roster.items():
        p = media / name
        need(not p.is_symlink() and p.is_file() and p.stat().st_size == spec["bytes"]
             and digest(p) == spec["sha256"], "wrong original")


def prepare(media, prepared, work):
    from holdout_prepare import gray
    from holdout_oracle import observe
    roster = manifest()
    check_media(media, roster)
    # Lock original files and anonymized identities across hosts, never another
    # host's decoded grayscale hashes. Re-decode before accepting the local cache.
    aliases = parse((PAIR / "results/inputs.json").read_bytes())
    index = parse((prepared / "inputs.json").read_bytes())
    need(set(index) == set(aliases) == {f"v{i:02}" for i in range(1, 18)} and
         sorted(v["file"] for v in aliases.values()) == sorted(roster), "source roster")
    oracle, controls, hashes = {}, work / "controls", {}
    controls.mkdir()
    for key in sorted(index):
        name = aliases[key]["file"]
        ref = oracle[name] = observe(media / name)
        raw = gray(media / name)
        need(same(index[key], dict(file=name, sha256=sha(raw), frames=ref["frame_count"]))
             and len(raw) == 14400 * ref["frame_count"]
             and digest(prepared / "raw" / (key + ".gray")) == sha(raw), "local gray mismatch")
        # Encode each control once. export() round-trips every byte through FFV1.
        for kind, (marks, width, _, _) in edits.RECIPES.items():
            filename = f"{key}-{kind}.mkv"
            video = edits.render(raw[:14400], marks, width)
            edits.export(video, controls / filename)
            hashes[filename] = sha(video)
    need(same(oracle, parse((prepared / "oracle.json").read_bytes())), "local oracle mismatch")
    write(work / "oracle.json", oracle)
    write(work / "profile.json", dict(parse(field.PROFILE.read_bytes())["original_profile"],
                                      motion_min=.05, seam_max=.015))
    write(work / "controls.json", edits.PROFILE)
    return dict(index=index, controls=hashes, oracle_sha256=digest(work / "oracle.json"))


def schedule():
    yield 0, "abs"
    yield 0, "mask"
    rng = random.Random(SEED)
    for block in range(5):
        first = rng.randrange(2)
        for offset in range(2):
            for mode in (MODES if offset == first else MODES[::-1]):
                yield 2 * block + offset + 1, mode


def execute(exe, profile, media):
    cmd = [exe, *FLAGS, profile, media]
    start = time.perf_counter_ns()
    result = sp.run(cmd, stdin=sp.DEVNULL, capture_output=True, timeout=600)
    ns = time.perf_counter_ns() - start
    need(result.returncode == 2 and ns > 0, "unexpected exit or invalid time")
    return result.stdout, dict(ns=ns, exit=result.returncode, sha256=sha(result.stdout),
                               count=len(result.stdout.splitlines()))


def validate(exe, media, work, mode, originals):
    dst = work / (mode + "-checks")
    need(field.run(exe, media, work / "oracle.json", dst) == 0, "physical differences")
    check = parse((dst / "check.json").read_bytes())
    need(check.pop("exe_sha256") == digest(exe) and check["native_exit"] == 2
         and check["count"] == check["replayed"] == 17 and not check["mismatches"]
         and (dst / "results.jsonl").read_bytes() == originals, "evidence or verdict mismatch")
    proof = {p: digest(dst / p) for p in ("evidence.jsonl", "replay.jsonl", "report.txt",
                                         "profile.json", "results.jsonl")}
    proof["check"] = sha(json.dumps(check, sort_keys=True).encode())
    controls, _ = execute(exe, work / "controls.json", work / "controls")
    proof["controls"] = sha(controls)
    return proof, controls


def measurements(runs, expected):
    times = {m: [] for m in MODES}
    for (pair, mode), row in zip(schedule(), runs, strict=True):
        ns = row["ns"]
        need(type(ns) is int and ns > 0 and same(row, dict(pair=pair, mode=mode, ns=ns,
             exit=2, count=17, sha256=expected)), "order, output or timing mismatch")
        if pair:
            times[mode].append(ns)
    summary = {}
    for mode, ns in times.items():
        ms = [n / 1e6 for n in ns]
        summary[mode] = dict(p50_ms=statistics.median(ms), p95_ms=max(ms),
                             p50_files_s=statistics.median(17e9 / n for n in ns))
    pairs = list(zip(times["abs"], times["mask"]))
    summary["wins"] = dict(abs=sum(a < b for a, b in pairs), mask=sum(a > b for a, b in pairs),
                           tied=sum(a == b for a, b in pairs))
    summary["median_abs_over_mask"] = statistics.median(a / b for a, b in pairs)
    return summary


def check_reports(report, oracle, originals, controls):
    roster = manifest()
    spec = dict(parse(field.PROFILE.read_bytes())["original_profile"], motion_min=.05, seam_max=.015)
    rows = [parse(line) for line in originals.splitlines()]
    need([r["file"] for r in rows] == list(roster) and set(oracle) == set(roster), "original roster")
    passed = sum(r["passed"] is True for r in rows)
    need(passed < len(roster), "expected rejected originals")
    for row in rows:
        name = row["file"]
        ref = oracle[name]
        need(ref["sha256"] == roster[name]["sha256"] and row["profile"] == spec["name"], "source")
        comparison = field.compare(name, ref, field.expected(ref, spec)[0], row)
        need(not any(comparison[k] for k in ("missing", "unexpected", "score_diffs")), "physical rule")
    aliases = parse((PAIR / "results/inputs.json").read_bytes())
    index = report["inputs"]["index"]
    need(set(index) == set(aliases), "missing prepared clips")
    for key, entry in index.items():
        need(entry["file"] == aliases[key]["file"] and entry["frames"] == oracle[entry["file"]]["frame_count"]
             and re.fullmatch("[0-9a-f]{64}", entry["sha256"]), "prepared identity")
    expected = {f"{key}-{kind}.mkv": recipe for key in aliases for kind, recipe in edits.RECIPES.items()}
    rows = [parse(line) for line in controls.splitlines()]
    hashes = report["inputs"]["controls"]
    need(len(expected) == 119 and set(hashes) == set(expected)
         and [r["file"] for r in rows] == sorted(expected), "control roster")
    for r in rows:
        marks, width, label, code = expected[r["file"]]
        errors = [f["code"] for f in r["findings"] if f["level"] == "error"]
        need(re.fullmatch("[0-9a-f]{64}", hashes[r["file"]]) and r["passed"] is label
             and errors == ([code] if code else []) and r["scan"]["count"] == 60
             and r["profile"] == edits.PROFILE["name"], "control verdict")
        peak = 80 * width / 160 / 255
        for actual, present in ((r["motion_delta"], marks), (r["seam_delta"], 59 in marks),
                                (r["scan"]["second_delta"], len(marks) >= 2)):
            need(type(actual) in (float, int) and math.isclose(actual, peak if present else 0,
                 abs_tol=1e-12, rel_tol=0), "control measurement")
    return dict(originals=len(roster), originals_passed=passed, controls=len(rows),
                controls_passed=sum(r["passed"] for r in rows))


def checksum(report):
    # Detect accidental changes even to non-median rows. This is not a signature.
    return sha(json.dumps(report, sort_keys=True, allow_nan=False).encode())


def verify(folder):
    need({p.name for p in folder.iterdir()} == OUTPUTS and
         all(not p.is_symlink() and p.is_file() for p in folder.iterdir()), "unexpected artifacts")
    r = parse((folder / "run.json").read_bytes())
    recorded = r.pop("checksum")
    need(recorded == checksum(r), "report checksum")
    need(r["sources"] == snapshot()[1] and r["seed"] == SEED and r["flags"] == FLAGS, "protocol")
    need(r["inputs"]["oracle_sha256"] == digest(folder / "oracle.json"), "oracle digest")
    originals, controls = [(folder / p).read_bytes() for p in ("originals.jsonl", "controls.jsonl")]
    coverage = check_reports(r, parse((folder / "oracle.json").read_bytes()), originals, controls)
    need(same(coverage, r["coverage"]), "coverage")
    need(set(r["binaries"]) == set(r["proof"]) == set(MODES), "missing binary")
    for info in r["binaries"].values():
        need(info["bytes"] > 0 and re.fullmatch("[0-9a-f]{64}", info["sha256"]), "binary")
    proof = r["proof"]["abs"]
    need(proof == r["proof"]["mask"] and proof["results.jsonl"] == sha(originals)
         and proof["controls"] == sha(controls) and set(proof) == {
             "controls", "evidence.jsonl", "replay.jsonl", "report.txt", "profile.json",
             "results.jsonl", "check"}
         and all(re.fullmatch("[0-9a-f]{64}", h) for h in proof.values()), "proof mismatch")
    need(same(r["summary"], measurements(r["rows"], sha(originals))), "statistics")
    print(json.dumps(r["summary"], indent=2))


def run(media, prepared, output):
    need(not output.exists(), "use a new output directory")
    need(not output.resolve().is_relative_to(media), "keep the output outside the media directory")
    builds, ids = snapshot()
    report = dict(sources=ids, seed=SEED, flags=FLAGS, environment=environment(),
                  binaries={}, rows=[], proof={})
    with tempfile.TemporaryDirectory(prefix="fg-integer-") as tmp:
        work = Path(tmp).resolve()
        report["inputs"] = prepare(media, prepared, work)
        exes = {}
        for mode in MODES:
            exes[mode], report["binaries"][mode] = build(work / mode, builds[mode])
        originals = None
        for pair, mode in schedule():
            raw, metrics = execute(exes[mode], work / "profile.json", media)
            if originals is None:
                originals = raw
            need(metrics["count"] == 17 and raw == originals, f"original JSONL {pair} {mode}")
            report["rows"].append(dict(pair=pair, mode=mode, **metrics))
        report["summary"] = measurements(report["rows"], sha(originals))
        controls = None
        for mode in MODES:
            report["proof"][mode], raw = validate(exes[mode], media, work, mode, originals)
            if controls is None:
                controls = raw
            need(raw == controls and report["proof"][mode] == report["proof"]["abs"], "CLI parity")
        check_media(media, manifest())
        report["coverage"] = check_reports(report, parse((work / "oracle.json").read_bytes()),
                                           originals, controls)
        need(snapshot()[1] == ids, "sources changed during run")
        output.mkdir(parents=True)
        # Allowlist only. No binaries, media, frame arrays, manifests or local paths.
        (output / "oracle.json").write_bytes((work / "oracle.json").read_bytes())
        (output / "originals.jsonl").write_bytes(originals)
        (output / "controls.jsonl").write_bytes(controls)
        report["checksum"] = checksum(report)
        write(output / "run.json", report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = cli.add_subparsers(dest="command", required=True)
    task = sub.add_parser("run")
    task.add_argument("media", type=Path)
    task.add_argument("prepared", type=Path)
    task.add_argument("output", type=Path)
    sub.add_parser("verify").add_argument("output", type=Path)
    args = cli.parse_args()
    if args.command == "run":
        run(args.media.resolve(), args.prepared.resolve(), args.output)
    verify(args.output)
