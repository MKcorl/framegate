"""Offline HD30 controls using one already-cached public CC0 input, Python 3.10+.

Run from a built FrameGate checkout: python public_controls.py <source file>
Keep check_mp4.py and profile.json next to this script. No downloads or uploads.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from fractions import Fraction

HERE = Path(__file__).resolve().parent
SOURCE = "864666c85351409cd0121f22adbac3785d46f40e7c6d11c252d2f545f244800f"
# name, exact frame count, frame rate, muxer, extension, added silent seconds
CASES = [
    ("D1801", 1801, "30", "mp4", "mp4", 0),
    ("D25", 150, "25", "mp4", "mp4", 0),
    ("D2997", 150, "30000/1001", "mp4", "mp4", 0),
    ("D149", 149, "30", "mp4", "mp4", 0),
    ("D150", 150, "30", "mp4", "mp4", 0),
    ("D1800", 1800, "30", "mp4", "mp4", 0),
    ("Dmov", 150, "30", "mov", "mov", 0),
    ("Dmasked", 150, "30", "mov", "mp4", 0),
    ("Dmkv", 150, "30", "matroska", "mkv", 0),
    ("Dsilent", 150, "30", "mp4", "mp4", 5),
    ("Dtail", 149, "30", "mp4", "mp4", 6),
]


def run(command, expected=0):
    p = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    if p.returncode != expected:
        raise ValueError(f"Unexpected {Path(command[0]).name} exit {p.returncode}")
    return p.stdout


def create(source, folder):
    files = {k: folder / f"{k}.{ext}" for k, _, _, _, ext, _ in CASES}
    for key, count, fps, mux, _, seconds in CASES:
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-xerror"]
        if key in ("D1801", "D25", "D2997"):
            clock = 1 / Fraction(fps)
            filters = (
                f"settb=expr={clock},setpts=N,"
                "scale=1920:1080:force_original_aspect_ratio=decrease:"
                "force_divisible_by=2:flags=bicubic,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p"
            )
            cmd += ["-stream_loop", "-1", "-an", "-i", source, "-map", "0:v:0", "-an",
                    "-vf", filters, "-r", fps, "-frames:v", str(count), "-c:v", "libx264",
                    "-threads", "4", "-preset", "veryfast", "-crf", "20", "-g", "30",
                    "-bf", "0", "-video_track_timescale", "30000"]
        elif seconds:
            cmd += ["-i", files["D149" if key == "Dtail" else "D150"],
                    "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=mono:d={seconds}",
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                    "-video_track_timescale", "30000"]
        else:
            cmd += ["-i", files["D1801"], "-map", "0:v:0", "-an", "-frames:v", str(count),
                    "-c:v", "copy"]
            if mux != "matroska":
                cmd += ["-video_track_timescale", "30000"]
        run(cmd + ["-map_metadata", "-1", "-map_chapters", "-1", "-f", mux, files[key]])
    return files


def verify_input(files):
    expected = {}
    for key, count, fps, mux, _, audio in CASES:
        probe = json.loads(run(["ffprobe", "-v", "error", "-count_frames", "-show_streams",
                                "-show_format", "-of", "json", files[key]]))
        streams = probe["streams"]
        video, = (s for s in streams if s["codec_type"] == "video")
        if (int(video["nb_read_frames"]) != count
                or Fraction(video["avg_frame_rate"]) != Fraction(fps)
                or (video["codec_name"], video["pix_fmt"], video["width"], video["height"])
                   != ("h264", "yuv420p", 1920, 1080)
                or sum(s["codec_type"] == "audio" for s in streams) != bool(audio)):
            raise ValueError(f"{key} does not match design")
        # These generated controls have known constant presentation cadence.
        duration = count / Fraction(fps)
        container = Fraction(probe["format"]["duration"])
        if abs(container - max(duration, audio)) > Fraction(1, 1000):
            raise ValueError(f"Unexpected {key} container duration")
        if "duration_ts" in video:
            measured = video["duration_ts"] * Fraction(video["time_base"])
            if measured != duration:
                raise ValueError(f"Unexpected {key} track duration")
        errors = set()
        if not 5 <= container <= 60:
            errors.add("format.duration")
        if not 5 <= duration <= 60:
            errors.add("video.duration")
        if fps != "30":
            errors.add("video.fps")
        if audio:
            errors.add("audio.forbidden")
        expected[key] = (errors, mux == "mp4")
    return expected


def check(source, repo, folder):
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE:
        raise ValueError("Use the pinned c43188451.webm from bench/loops/manifest.json")
    files = create(source, folder)
    expected = verify_input(files)
    guard = run([sys.executable, HERE / "check_mp4.py", *files.values()], 2)
    guard_rows = list(map(json.loads, guard.splitlines()))
    for i, (key, row) in enumerate(zip(files, guard_rows, strict=True), 1):
        if row["index"] != i or row["accepted"] != expected[key][1] or row["reason"] == "measurement_failed":
            raise ValueError(f"External MP4 check failed for {key}")
    native = repo / "dist" / ("framegate.exe" if sys.platform == "win32" else "framegate")
    writers = {"native": [native], "node": ["node", repo / "scripts/preflight.mjs"]}
    readers = [[native, "--replay"], ["node", repo / "scripts/replay.mjs"]]
    baseline = None
    replays = 0
    for mode, writer in writers.items():
        proof = folder / f"{mode}.jsonl"
        data = run([*writer, "--strict-decode", "--jsonl", "--evidence", proof,
                    HERE / "profile.json", *files.values()], 2)
        rows = list(map(json.loads, data.splitlines()))
        if baseline is not None and rows != baseline:
            raise ValueError("Collector reports differ")
        baseline = rows
        for key, row in zip(files, rows, strict=True):
            codes = {x["code"] for x in row["findings"] if x["level"] == "error"}
            if row["file"] != files[key].name or codes != expected[key][0] or row["passed"] != (not codes):
                raise ValueError(f"Unexpected {mode} decision for {key}")
        target = [{"index": i, "verified": True, "passed": row["passed"]}
                  for i, row in enumerate(rows, 1)]
        for reader in readers:
            replay = list(map(json.loads, run([*reader, proof]).splitlines()))
            if replay != target:
                raise ValueError(f"Invalid replay for {mode}")
            replays += len(replay)
    cases = [{"id": k, "cli_pass": r["passed"], "with_external_mp4": r["passed"] and g["accepted"],
              "errors": sorted(expected[k][0])}
             for k, r, g in zip(files, baseline, guard_rows, strict=True)]
    print(json.dumps({"controlled_only": True, "cases": cases, "replayed": replays}, indent=2))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: python public_controls.py <cached CC0 file> [built repo]")
    repo = Path(sys.argv[2]).resolve() if len(sys.argv) == 3 else Path.cwd()
    with tempfile.TemporaryDirectory(prefix="controls-", dir=HERE) as temp:
        check(Path(sys.argv[1]).resolve(), repo, Path(temp))
