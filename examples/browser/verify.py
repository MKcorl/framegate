"""Offline verification of the three synthetic browser fixtures. Python 3.10+."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

NAMES = ("loop.mp4", "still.mp4", "cut.mp4")
PIXELS = 160 * 90
FRAME_BYTES = 640 * 360 * 3 // 2
SAMPLES = [i * 3999 * 30 // (29 * 1000) for i in range(30)]


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def hashes_and_dimensions(path):
    meta = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,codec_type,width,height,pix_fmt,nb_frames,avg_frame_rate,duration,sample_aspect_ratio",
        "-of", "json", path,
    ], timeout=30))
    check(meta["streams"] == [dict(codec_type="video", codec_name="h264", width=640, height=360,
          pix_fmt="yuv420p", avg_frame_rate="30/1", duration="4.000000", nb_frames="120",
          sample_aspect_ratio="1:1")], f"{path.name}: wrong stream metadata or extra track")
    raw = decode(path, "null", "yuv420p")
    check(len(raw) == 120 * FRAME_BYTES, f"{path.name}: expected 120 frames")
    return [sha256(raw[i:i+FRAME_BYTES]).hexdigest() for i in range(0, len(raw), FRAME_BYTES)]


def decode(path, vf, pix_fmt):
    return subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads:v", "1", "-i", path,
        "-map", "0:v:0", "-vf", vf, "-fps_mode", "passthrough",
        "-pix_fmt", pix_fmt, "-f", "rawvideo", "pipe:1",
    ], timeout=40)


def errors(distances):
    # Integer comparisons against 1/20 and 3/200. No FrameGate imports.
    peak, second = sorted(distances, reverse=True)[:2]
    full = 255 * PIXELS
    result = []
    if peak * 20 < full:
        result.append("frame.motion")
    elif second * 20 < full:
        result.append("frame.isolated")
    if distances[-1] * 200 > 3 * full:
        result.append("frame.seam")
    return result


def verify(folder):
    reference = []
    first = None
    total = 0
    for name, unique, expected in zip(NAMES, [119, 1, 120], [[], ["frame.motion"], ["frame.seam"]]):
        path = folder / name
        size = path.stat().st_size
        check(not path.is_symlink() and 0 < size <= 180000, name)
        total += size
        digest = sha256(path.read_bytes()).hexdigest()
        reference.append(f"{digest}  {name}")
        frames = hashes_and_dimensions(path)
        if first is None:
            first = frames[0]
        check(first == frames[0] and len(set(frames)) == unique, f"{name}: unexpected frame content")
        check((first == frames[-1]) == (name != "cut.mp4"), f"{name}: incorrect endpoint")
        raw = decode(path, "scale=160:90:flags=area,format=gray", "gray")
        check(len(raw) == 120 * PIXELS, f"{name}: gray frame count")
        base = raw[:PIXELS]
        distances = [sum(abs(a-b) for a, b in zip(base, raw[i:i+PIXELS]))
                     for i in range(0, len(raw), PIXELS)]
        sampled = [distances[i] for i in SAMPLES]
        check(errors(distances) == errors(sampled) == expected, f"{name}: unexpected rule result")
        print(name, size, unique, "unique frames", expected or "pass")
    check(total <= 300 * 1024, "sample set exceeds 300 KiB")
    checked = (folder / "SHA256SUMS").read_text("ascii").splitlines()
    check(checked == reference, "SHA-256 manifest mismatch")
    print("All 120 frames and 30 nominal samples verified.", total, "bytes")


if __name__ == "__main__":
    if len(sys.argv) > 2:
        raise SystemExit("Usage: python verify.py [folder]")
    verify(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent)
