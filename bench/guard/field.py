"""Reconcile native measurements with frozen FFmpeg endpoints and scalar integer sums."""
import argparse
import json
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "scale"))
import measure as scale
from measure import digest, read, require, save, LIMIT


def matrix(rows):
    """Each tuple contains reference, original pass and fine seam pass."""
    return dict(positive=sum(y for y, _, _ in rows), negative=sum(not y for y, _, _ in rows),
                base_false_accept=sum(not y and p for y, p, _ in rows),
                base_false_reject=sum(y and not p for y, p, _ in rows),
                auto_false_accept=sum(not y and p and q for y, p, q in rows),
                lost_good_auto=sum(y and p and not q for y, p, q in rows),
                held=sum(p and not q for _, p, q in rows),
                nonaccepted_good=sum(y and not (p and q) for y, p, q in rows))


def native_batch(exe, paths, profile, guard):
    flags = ["--guard-seam"] if guard else ["--jsonl", "--strict-decode", "--scan-motion"]
    process = sp.run([exe, *flags, profile, *paths], capture_output=True, timeout=480)
    rows = [json.loads(line) for line in process.stdout.splitlines()]
    require([r["file"] for r in rows] == [p.name for p in paths], "batch ordering")
    require(process.returncode == (0 if all(r["passed"] for r in rows) else 2), "batch exit")
    return rows


def recordings(exe, media, frozen, oracle_path):
    refs = read(oracle_path)
    require({name: r["sha256"] for name, r in refs.items()} == frozen["sources"] ==
            {n: r["sha256"] for n, r in read(HERE.parent / "loops/manifest.json")["sources"].items()},
            "recording identities")
    paths = [media / name for name in sorted(refs)]
    profile = HERE.parent / "paired/results/profile.json"
    require(read(profile)["seam_max"] == LIMIT and read(profile)["motion_min"] == 0.05, "contract")
    base = native_batch(exe, paths, profile, False)
    guard = native_batch(exe, paths, profile, True)
    rows, combined = {}, []
    for a, g in zip(base, guard, strict=True):
        name = a["file"]
        ref = refs[name]
        count = ref["frame_count"]
        require(g["schema"] == "framegate.guard.v1" and g["audit"] == a and
                g["strict"] is True and g["replayable"] is False, "changed audit")
        low, high = ref["control160"], ref["reference320"]
        require((count, low["peak"], low["second_delta"], low["seam"], high["seam"]) ==
                (a["scan"]["count"], a["motion_delta"], a["scan"]["second_delta"],
                 a["seam_delta"], g["review"]["at320"]["delta"]), "full-scan mismatch")
        def passes(x):
            return (x["peak"] >= 0.05 and (count < 4 or x["second_delta"] >= 0.05)
                    and x["seam"] <= LIMIT)
        expected = "reject" if not a["passed"] else "allow" if high["seam"] <= LIMIT else "review"
        require(g["action"] == expected and g["passed"] is (expected == "allow"), "action")
        combined.append((passes(high), passes(low), high["seam"] <= LIMIT))
        rows[name] = g
    return rows, dict(motion_and_seam_vs320=matrix(combined),
                      base_profile_pass=sum(a["passed"] for a in base),
                      auto_profile_pass=sum(g["passed"] for g in guard))


def original_gifs(exe, media, frozen):
    chosen = read(HERE / "holdout/sources.json")["entries"]
    require(len(chosen) == 10 and {r["id"] + ".gif": r["sha256"] for r in chosen}
            == frozen["sources"], "holdout membership")
    result = {}
    for name, record in frozen["rows"].items():
        path = media / name
        identity = scale.probe(path)
        require(record["identity"] == identity, "changed GIF timeline")
        payload = b"".join(frame for w in (160, 320) for frame in scale.endpoints(path, identity, w))
        data = scale.run(exe, str(LIMIT), payload=payload).stdout
        result[name] = dict(review=json.loads(data))
    test_probe(exe)
    return result, {}


def test_probe(exe):
    raw = bytes(86400) + bytes([255]) * 57600
    actual = json.loads(scale.run(exe,"0.015",payload=raw).stdout)
    require(actual["at160"]["sad"] == 0 and actual["at320"]["sad"] == 14688000
            and actual["direction"] == "above320_only", "native probe payload")
    for arg, size in (("0.015", 143999), ("0.015", 144001), ("NaN", 144000), ("-1", 144000)):
        bad = sp.run([exe, arg], input=bytes(size), capture_output=True, timeout=10)
        require(bad.returncode == 2 and json.loads(bad.stdout) is None, "malformed input")


def build_probe():
    # The target filename can have an .exe suffix even on POSIX.
    lines = sp.check_output(["moon", "build", "review/probe", "--target", "native",
                             "--release", "--deny-warn", "--output-json"], cwd=ROOT, timeout=180)
    messages = [json.loads(line) for line in lines.splitlines() if line.strip()]
    binary, = [Path(r["path"]) for r in messages if r.get("$message_type") == "artifact"
               and r.get("target_backend") == "native" and r.get("package") == "MKcorl/framegate/review/probe"]
    exe = (ROOT / binary).resolve(strict=True)
    require(exe.is_file() and exe.is_relative_to(ROOT / "_build"), "unexpected native probe artifact")
    return exe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("media", "reference", "measured", "exe", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--oracle", type=Path, default=HERE.parent / "loops/results/oracle.json")
    parser.add_argument("--check-probe", action="store_true")
    args = parser.parse_args()
    if args.check_probe:
        test_probe(build_probe())
    media = args.media.resolve()
    frozen, measured = read(args.reference), read(args.measured)
    require(measured["reference_sha256"] == digest(args.reference)
            and frozen["sources"] == scale.sources(media) and frozen["tools"] == scale.tools()
            and set(measured["results"]) == set(frozen["rows"]) == set(frozen["sources"])
            and measured["group"] == frozen["group"] and frozen["group"] in ("H", "D29"),
            "reference mismatch")
    if frozen["group"] == "D29":
        rows, summary = recordings(args.exe.resolve(), media, frozen, args.oracle)
    else:
        if args.exe == Path("auto"):
            args.exe = build_probe()
        rows, summary = original_gifs(args.exe.resolve(), media, frozen)
    seam = []
    for name, row in rows.items():
        ref = measured["results"][name]
        review = row["review"]
        for key in ("at160", "at320"):
            require(review[key] == {k: ref[key][k] for k in ("sad", "denominator", "delta")},
                    "native endpoint mismatch " + name)
        lo, hi, target = (ref[key]["closed"] for key in ("at160", "at320", "comparator"))
        seam.append((target, lo, hi))
        require(review["direction"] == ref["direction"] and review["disagree"] == (lo != hi)
                and review["seam_max"] == LIMIT and ref["comparator"] == frozen["rows"][name]["comparator"],
                "native classification")
    summary["seam_vs640"] = matrix(seam)
    require(frozen["sources"] == scale.sources(media), "source changed")
    save(args.output, dict(binary=digest(args.exe), reference=digest(args.reference),
                          comparison=digest(args.measured), summary=summary, rows=rows))
    print("FRAMEGATE_GUARD", json.dumps(summary))


if __name__ == "__main__":
    main()
