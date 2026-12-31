"""Check one conservative MP4 subset locally. stdout is anonymous JSON Lines.

Usage: python check_mp4.py first.mp4 second.mp4
Exit codes: 0 all accepted, 2 some rejected, 1 usage or measurement failure.
This is an external precheck. It does not modify or certify FrameGate evidence.
"""
import json
from pathlib import Path
import struct
import subprocess
import sys

BRANDS = {b"isom", b"avc1", b"mp41", b"mp42"}
BRANDS.update(("iso" + digit).encode("ascii") for digit in "23456789")


def inspect(file):
    if not file.is_file():
        raise ValueError("input")
    if file.suffix.casefold() != ".mp4":
        return "suffix"
    with file.open("rb") as stream:
        header = stream.read(16)
    if len(header) != 16:
        return "short"
    length, kind, brand, _ = struct.unpack(">I4s4sI", header)
    if kind != b"ftyp" or not 16 <= length <= file.stat().st_size:
        return "ftyp"
    if brand not in BRANDS:
        return "brand"
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
         "-format_whitelist", "mov", "-show_entries",
         "format=format_name:format_tags=major_brand", "-of", "json", file.absolute()],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=True,
    )
    fmt = json.loads(result.stdout)["format"]
    if "mp4" not in fmt["format_name"].split(","):
        return "family"
    if fmt.get("tags", {}).get("major_brand") != brand.decode("ascii"):
        return "metadata"
    return "accepted"


def main(args):
    if not args:
        print("Usage: python check_mp4.py first.mp4 second.mp4", file=sys.stderr)
        return 1
    status = 0
    for index, name in enumerate(args, start=1):
        try:
            reason = inspect(Path(name))
        except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError):
            reason = "measurement_failed"
        if reason == "measurement_failed":
            status = 1
        elif reason != "accepted" and status == 0:
            status = 2
        print(json.dumps({"index": index, "accepted": reason == "accepted", "reason": reason}))
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
