"""Independent field measurements. No product, browser, or model output is read."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from review import check, reconstruct, require, roster
from holdout_oracle import observe, np
from real_media import digest, download


def write(path, data):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, allow_nan=False, indent=2, sort_keys=True)
        f.write("\n")


def prepare(media, output, fetch):
    require(not output.exists() and not output.is_relative_to(media), "Use a separate, new output")
    sources = roster()
    if fetch:
        media.mkdir(exist_ok=True)
    for name, item in sources.items():
        path = media / name
        require(not path.is_symlink(), "Unexpected link")
        if fetch and not path.exists():
            raw = download(item)
            with path.open("xb") as f:
                f.write(raw)
            time.sleep(1.5)
        require(path.is_file() and path.stat().st_size == item["bytes"]
                and digest(path) == item["sha256"] and
                hashlib.sha1(path.read_bytes(), usedforsecurity=False).hexdigest() ==
                item["commons_sha1"], "Missing or changed recording " + name)
    require({p.name for p in media.iterdir()} == set(sources), "Use a dedicated media directory")
    oracle = {name: observe(media / name) for name in sources}
    summary = reconstruct(oracle)
    output.mkdir()
    write(output / "oracle.json", oracle)
    write(output / "summary.json", summary)
    versions = {tool: subprocess.check_output([tool, "-version"], timeout=15)
                .decode("utf8", "replace").splitlines()[0] for tool in ("ffprobe", "ffmpeg")}
    hashes = {filename: digest(output / filename) for filename in ("oracle.json", "summary.json")}
    write(output / "environment.json", dict(system=platform.system(), machine=platform.machine(),
          python=platform.python_version(), numpy=np.__version__, sha256=hashes, **versions))
    check(output)
    print(summary["source_count"], "recordings", summary["frames"], "frames",
          "guarded", summary["scale_comparison"]["guarded"],
          "complete contract", summary["complete_contract_pass"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Download missing CC0 files, 29,645,461 bytes")
    args = parser.parse_args()
    prepare(args.media.resolve(), args.output.resolve(), args.fetch)
