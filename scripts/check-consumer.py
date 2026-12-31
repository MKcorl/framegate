"""Package local FrameGate sources, then test the extracted library as a dependency.

Run from any directory with Python 3.12, MoonBit, Node and a native toolchain.
This uses a new offline workspace, with no registry install or publication.
"""
import argparse
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "consumer"))
from verify import (CANDIDATE, MODULE, check_destinations, digest, exercise,
                    keep_archive, require, write_receipt)


def run(cwd, *args):
    result = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding="utf-8", errors="replace", timeout=240)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed\n{result.stdout}")
    return result.stdout


def unpack(archive, dest):
    hashes = {}
    seen = set()
    with ZipFile(archive) as bundle:
        for member in bundle.infolist():
            name = member.filename
            if member.is_dir():
                continue
            parts = name.split("/")
            require(name.casefold() not in seen and not stat.S_ISLNK(member.external_attr >> 16)
                    and not any(p in {"", ".", ".."} or ":" in p or "\\" in p for p in parts),
                    "unexpected archive path")
            seen.add(name.casefold())
            source, local = ROOT / name, dest / name
            require(source.resolve().is_relative_to(ROOT) and not source.is_symlink()
                    and source.is_file(), "archive contains a nonlocal file")
            payload = bundle.read(member)
            require(payload == source.read_bytes(), f"source differs from package: {name}")
            local.parent.mkdir(exist_ok=True, parents=True)
            with local.open("xb") as f:
                f.write(payload)
            hashes[name] = digest(payload)
    sources = {f.relative_to(ROOT).as_posix() for pkg in (ROOT, ROOT / "review", ROOT / "delivery")
               for f in pkg.glob("*.mbt") if not f.name.endswith("test.mbt")}
    required = sources | {"moon.mod", "moon.pkg", "LICENSE", "README.mbt.md", "README.md",
                          "review/moon.pkg", "review/motion.mbt", "review/confirm.mbt",
                          "delivery/moon.pkg", "delivery/summary.mbt",
                          "scripts/consumer/moon.pkg.in",
                          "scripts/consumer/api_test.mbt.in", "scripts/consumer/verify.py"}
    require(required <= hashes.keys(), "missing library, manifest, license or readme")
    return hashes


def verify(tmp, archive_out):
    require(not (ROOT / "bench").exists() and not any((ROOT / "scripts").glob("holdout_*.py")),
            "use a clean product checkout before restoring historical validation files")
    package = tmp / "package"
    run(ROOT, "moon", "package", "--frozen", "--target-dir", str(package))
    archive, = (package / "publish").glob("*.zip")
    # Keep MSVC generated object paths short even with a long user TEMP.
    ws = tmp / "w"
    local, consumer = ws / "local", ws / "consumer"
    hashes = unpack(archive, local)
    mod = (local / "moon.mod").read_text(encoding="utf-8")
    fields = dict(re.findall(r'^(\w+)\s*=\s*"([^"]+)"', mod, re.M))
    require(fields["name"] == MODULE, "wrong module")
    version = fields["version"]
    require(version == CANDIDATE, "update the candidate version and exact consumer test counts")
    require(archive.name == f"MKcorl-framegate-{version}.zip", "archive version mismatch")
    consumer.mkdir()
    (consumer / "moon.mod").write_text(
        'name = "demo/qc"\n\nversion = "0.1.0"\n\n'
        f'import {{\n  "{MODULE}@{version}",\n}}\n', encoding="utf-8")
    run(ws, "moon", "work", "init", "consumer", "local")
    suites = exercise(consumer, local, hashes, version, "./local",
                      lambda *args: run(consumer, "moon", *args))
    checksum = digest(archive.read_bytes())
    keep_archive(archive, archive_out, checksum)
    return {
        "module": MODULE, "version": version,
        "mode": "local-package",
        "source": "moon package --frozen, extracted workspace dependency, no registry fetch",
        "moonc": run(ROOT, "moonc", "-v").strip().splitlines()[0],
        "archive_sha256": checksum,
        "tests_sha256": hashes["scripts/consumer/api_test.mbt.in"],
        "release_deny_warn": suites,
    }, hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="retain the verified local ZIP at a new path")
    parser.add_argument("--output", type=Path, help="write a new JSON receipt with every file hash")
    args = parser.parse_args()
    require(sys.version_info >= (3, 12), "Python 3.12 or newer required")
    check_destinations(args)
    with tempfile.TemporaryDirectory(prefix="fg-") as directory:
        receipt, members = verify(Path(directory).resolve(), args.archive)
    write_receipt(receipt, members, args.output)
