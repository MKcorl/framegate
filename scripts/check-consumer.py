"""Package local FrameGate sources, then test the extracted library as a dependency.

Run from any directory with Python 3.12, MoonBit, Node and a native toolchain.
This uses a new offline workspace, with no registry install or publication.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "scripts" / "consumer"
MODULE = "MKcorl/framegate"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def run(cwd, *args):
    result = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding="utf-8", errors="replace", timeout=240)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed\n{result.stdout}")
    return result.stdout


def digest(raw):
    return sha256(raw).hexdigest()


def unpack(archive, dest):
    hashes = {}
    with ZipFile(archive) as bundle:
        for member in bundle.infolist():
            name = member.filename
            if member.is_dir():
                continue
            parts = name.split("/")
            require(not any(p in {"", ".", ".."} or ":" in p or "\\" in p for p in parts),
                    "unexpected archive path")
            source, local = ROOT / name, dest / name
            require(source.resolve().is_relative_to(ROOT) and not source.is_symlink()
                    and source.is_file(), "archive contains a nonlocal file")
            payload = bundle.read(member)
            require(payload == source.read_bytes(), f"source differs from package: {name}")
            local.parent.mkdir(exist_ok=True, parents=True)
            with local.open("xb") as f:
                f.write(payload)
            hashes[name] = digest(payload)
    sources = {f.name for f in ROOT.glob("*.mbt") if not f.name.endswith("test.mbt")}
    required = sources | {"moon.mod", "moon.pkg", "LICENSE", "README.mbt.md"}
    require(required <= hashes.keys(), "missing library, manifest, license or readme")
    return hashes


def verify(tmp):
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
    require(archive.name == f"MKcorl-framegate-{version}.zip", "archive version mismatch")
    consumer.mkdir()
    (consumer / "moon.mod").write_text(
        'name = "demo/qc"\n\nversion = "0.1.0"\n\n'
        f'import {{\n  "{MODULE}@{version}",\n}}\n', encoding="utf-8")
    for name in ("moon.pkg", "api_test.mbt"):
        (consumer / name).write_bytes((TEMPLATES / (name + ".in")).read_bytes())
    tests = (consumer / "api_test.mbt").read_text(encoding="utf-8")
    count = len(re.findall(r'^test "', tests, re.M))
    require(count >= 5, "missing consumer tests")
    run(ws, "moon", "work", "init", "consumer", "local")
    suites = {}
    for backend in ("native", "js", "wasm", "wasm-gc"):
        args = ("test", ".", "--frozen", "--target", backend, "--release", "--deny-warn")
        plan = run(consumer, "moon", "--dry-run", *args).replace("\\", "/")
        require(any("local/framegate.mbt" in line and f"-pkg {MODULE} " in line
                    for line in plan.splitlines()), "compiler did not resolve the extracted library")
        log = run(consumer, "moon", *args)
        results = re.findall(r"Total tests: (\d+), passed: (\d+), failed: (\d+)", log)
        require(results == [(str(count), str(count), "0")], f"{backend} consumer: {log}")
        suites[backend] = {"passed": count, "failed": 0}
    return {
        "module": MODULE, "version": version,
        "source": "moon package --frozen, extracted workspace dependency, no registry fetch",
        "moonc": run(ROOT, "moonc", "-v").strip().splitlines()[0],
        "archive_sha256": digest(archive.read_bytes()),
        "members_verified": len(hashes),
        "member_map_sha256": digest(json.dumps(hashes, sort_keys=True).encode()),
        "tests_sha256": digest(tests.encode()),
        "release_deny_warn": suites,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write the same receipt to a new JSON file")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fg-") as directory:
        receipt = verify(Path(directory).resolve())
    text = json.dumps(receipt, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(text + "\n")
    print(text)
