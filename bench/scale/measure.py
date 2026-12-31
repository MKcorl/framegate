"""Frozen precision study. Run both phases on local, immutable, licensed inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys


HERE = Path(__file__).resolve().parent
LIMIT = 0.015


def require(condition, label):
    if not condition:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(obj, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def run(*argv, payload=None):
    return sp.run(argv, input=payload, capture_output=True, check=True, timeout=180)


def tools():
    return {cmd: run(cmd, "-version").stdout.decode().splitlines()[0]
            for cmd in ("ffmpeg", "ffprobe")}


def input_args(p):
    fmt = "gif" if p.suffix.lower() == ".gif" else "matroska"
    options = ["-ignore_loop", "1"] if fmt == "gif" else []
    return ["-protocol_whitelist", "file,pipe", "-format_whitelist", fmt, *options, "-i", p]


def probe(path):
    result = run("ffprobe", "-v", "error", *input_args(path), "-select_streams", "v", "-show_entries",
                 "stream=codec_type,index,width,height,time_base:frame=best_effort_timestamp",
                 "-of", "json")
    response = json.loads(result.stdout)
    track, = response["streams"]
    require(track["codec_type"] == "video", "not video")
    require(0 < min(track["width"], track["height"])
            and max(track["width"], track["height"]) <= 4096, "geometry")
    pts = [int(frame["best_effort_timestamp"]) for frame in response["frames"]]
    require(3 <= len(pts) <= 2330, "frame count")
    return dict(track=track, frames=len(pts), first=pts[0], last=pts[-1])


def endpoints(path, identity, width):
    height = width * 9 // 16
    last = identity["frames"] - 1
    filters = (f"showinfo=checksum=0,select=eq(n\\,0)+eq(n\\,{last}),"
               f"scale={width}:{height}:flags=area,format=gray")
    out = run("ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-v", "info",
              "-xerror", "-copyts", "-threads:v", "1", "-filter_threads", "1",
              "-noautorotate", *input_args(path), "-map", "0:v:0", "-vf", filters,
              "-fps_mode", "passthrough", "-enc_time_base:v", "demux",
              "-f", "rawvideo", "-pix_fmt", "gray", "-")
    timeline = [(int(i), int(t)) for i, t in re.findall(
        rb"\[Parsed_showinfo_\d+ @ [^]]+\]\s+n:\s*(\d+)\s+pts:\s*(-?\d+)", out.stderr)]
    require([x[0] for x in timeline] == list(range(last + 1)), "decoder frame order")
    require(timeline[0][1] == identity["first"] and timeline[-1][1] == identity["last"],
            "decoder timestamp mismatch")
    size = width * height
    require(len(out.stdout) == size * 2, "raw length")
    return out.stdout[:size], out.stdout[size:]


def exact(pair):
    first, last = pair
    total = sum(abs(a - b) for a, b in zip(first, last, strict=True))
    scale = 255 * len(first)
    return dict(sad=total, denominator=scale, delta=total / scale, closed=200 * total <= 3 * scale)


def sources(folder):
    items = sorted(f for f in folder.iterdir() if f.suffix.lower() in {".webm", ".gif"})
    require(items and all(p.is_file() and not p.is_symlink() and p.resolve().parent == folder
                          for p in items), "local files only")
    return {p.name: digest(p) for p in items}


def freeze(args):
    files = sources(args.media)
    if args.group == "D29":
        roster = read(HERE.parent / "loops/manifest.json")["sources"]
        require(files == {n: v["sha256"] for n, v in roster.items()}, "unexpected D29 roster")
    else:
        require(all(name.lower().endswith(".gif") for name in files), "GIF originals only")
        for n in files:
            with (args.media / n).open("rb") as handle:
                require(handle.read(6) in (b"GIF87a", b"GIF89a"), "unexpected container")
    rows = {}
    for name in files:
        p = args.media / name
        try:
            track = probe(p)
            ref = exact(endpoints(p, track, 640))
            rows[name] = dict(identity=track, comparator=ref)
        except (ValueError, KeyError, sp.SubprocessError) as e:
            rows[name] = {"unavailable": type(e).__name__}
            print("Unavailable reference", name, type(e).__name__, file=sys.stderr)
    require(sources(args.media) == files, "source changed")
    save(args.reference, dict(group=args.group, sources=files, rows=rows, tools=tools(),
                              protocol=digest(HERE / "PROTOCOL.md"), implementation=digest(Path(__file__))))
    print("Frozen", len(rows), "files", digest(args.reference))


def evaluate(rows):
    tests = [row for row in rows.values() if "same_decision" in row]
    def count(key, truth):
        return sum(r[key]["closed"] == truth for r in tests)
    def err(key, truth, unflagged):
        return sum(r["comparator"]["closed"] == truth and r[key]["closed"] != truth
                   and (not unflagged or r["same_decision"]) for r in tests)
    def metric(key, unflagged=False):
        return dict(false_accept=err(key, False, unflagged), false_reject=err(key, True, unflagged))
    return dict(total=len(rows), assessed=len(tests), unavailable=len(rows) - len(tests),
                positive=count("comparator", True), negative=count("comparator", False),
                upscaled=sum(r["upscaled"] for r in tests),
                at160=metric("at160"), at320=metric("at320"),
                flagged=sum(not r["same_decision"] for r in tests),
                not_flagged_errors=metric("at160", True))


def compare(args):
    frozen = read(args.reference)
    require(frozen["protocol"] == digest(HERE / "PROTOCOL.md")
            and frozen["implementation"] == digest(Path(__file__)), "protocol or program changed")
    require(frozen["sources"] == sources(args.media) and frozen["tools"] == tools(), "input mismatch")
    rows = {}
    oracle = read(args.oracle or HERE.parent / "loops/results/oracle.json") if frozen["group"] == "D29" else {}
    if frozen["group"] == "D29":
        require(set(oracle) == set(frozen["sources"]), "D29 oracle file list")
    for name, entry in frozen["rows"].items():
        if "unavailable" in entry:
            rows[name] = entry
            continue
        p = args.media / name
        try:
            identity = probe(p)
            require(identity == entry["identity"], "probe changed")
            low = endpoints(p, identity, 160)
            high = endpoints(p, identity, 320)
        except (ValueError, KeyError, sp.SubprocessError) as e:
            rows[name] = {"unavailable": type(e).__name__}
            continue
        measurement = json.loads(run("node", args.program, str(LIMIT),
                                      payload=b"".join((*low, *high))).stdout)
        a, b = exact(low), exact(high)
        for key, values in (("at160", a), ("at320", b)):
            require(measurement[key] == {k: values[k] for k in ("sad", "denominator", "delta")},
                    "MoonBit arithmetic mismatch")
        direction = { (True, True): "both_within", (False, False): "both_above",
                      (False, True): "above160_only", (True, False): "above320_only" }
        diff = a["closed"] != b["closed"]
        require(measurement["direction"] == direction[a["closed"], b["closed"]]
                and measurement["disagree"] is diff and measurement["seam_max"] == LIMIT,
                "MoonBit label mismatch")
        if oracle:
            require(oracle[name]["sha256"] == frozen["sources"][name]
                    and oracle[name]["frame_count"] == identity["frames"]
                    and oracle[name]["control160"]["seam"] == a["delta"]
                    and oracle[name]["reference320"]["seam"] == b["delta"], "D29 full scan changed")
        info = identity["track"]
        rows[name] = dict(at160=a, at320=b, comparator=entry["comparator"],
                          upscaled=info["width"] < 640 or info["height"] < 360,
                          direction=measurement["direction"], same_decision=not diff)
    require(sources(args.media) == frozen["sources"], "source changed")
    stats = evaluate(rows)
    save(args.output, dict(reference_sha256=digest(args.reference), program_sha256=digest(args.program),
                           group=frozen["group"], results=rows, summary=stats))
    print(frozen["group"], stats)
    if frozen["group"] == "D29":
        require(stats["assessed"] == 29, "incomplete D29")
    require(stats["assessed"] > 0, "no assessments")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("media", type=Path)
    cli.add_argument("reference", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--group", choices=("D29", "H", "X"))
    mode.add_argument("--program", type=Path)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--oracle", type=Path, help="Fresh D29 full scan from this host")
    args = cli.parse_args()
    args.media = args.media.resolve()
    if args.group:
        require(args.output is None, "freeze writes only the reference")
        freeze(args)
    else:
        require(args.output is not None, "provide --output")
        compare(args)


if __name__ == "__main__":
    main()
