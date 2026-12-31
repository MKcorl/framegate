"""Install the published 0.4.0 release from Mooncakes in a fresh MOON_HOME.

Run with Python 3.12, MoonBit, Node and a native toolchain. The compiler
inputs, consumer tests and README all come from the downloaded package.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import BadZipFile, ZipFile


MODULE = "MKcorl/framegate"
VERSION = "0.4.0"
PIN = f"{MODULE}@{VERSION}"
ARCHIVE = "8ed8577e292153f908a869a4d64e1c09687102bd746904c3310f16ceb035cb9f"
MEMBER_MAP = "6cb72d94fc5b872129f1ba926dc8d99be21331ec572014c2192e1ac2db017358"


def require(ok, message):
    if not ok:
        raise SystemExit("Published package check failed: " + message)


def digest(data):
    return sha256(data).hexdigest()


def check_registry(home):
    index = home / "registry/index/user" / (MODULE + ".index")
    rows = [json.loads(line) for line in index.read_bytes().splitlines() if line.strip()]
    require(all(isinstance(r, dict) for r in rows), "malformed registry record")
    matches = [r for r in rows if r.get("name") == MODULE and r.get("version") == VERSION]
    require(len(matches) == 1, "expected one registry record")
    entry = matches[0]
    require(entry.get("yanked") is False and entry.get("checksum") == ARCHIVE
            and entry.get("license") == "Apache-2.0"
            and entry.get("repository") == "https://github.com/MKcorl/framegate",
            "unexpected registry metadata")
    archive = home / "registry/cache" / MODULE / (VERSION + ".zip")
    require(digest(archive.read_bytes()) == ARCHIVE, "downloaded ZIP differs from release")
    with ZipFile(archive) as bundle:
        members = {e.filename: digest(bundle.read(e)) for e in bundle.infolist()}
        require(len(members) == len(bundle.infolist()) == 152, "unexpected ZIP members")
    require(digest(json.dumps(members, sort_keys=True).encode()) == MEMBER_MAP,
            "release member hashes differ")
    return members


def check_installed(dep, expected):
    require(dep.is_dir() and dep.resolve() == dep, "expected local dependency directory")
    installed = {}
    for entry in dep.rglob("*"):
        require(not entry.is_symlink() and not entry.is_junction()
                and entry.resolve().is_relative_to(dep), "linked dependency entry")
        if entry.is_file():
            installed[entry.relative_to(dep).as_posix()] = digest(entry.read_bytes())
    require(installed == expected, "installed files differ from release ZIP")


def verify(tmp):
    home, project = tmp / "h", tmp / "c"
    home.mkdir()
    project.mkdir()
    require(not any((p / "moon.work").exists() for p in project.parents),
            "temporary directory is inside a MoonBit workspace")
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("MOON") or k.upper() == "MOON_CC"}
    env.update(MOON_HOME=str(home), NO_COLOR="1")

    def moon(*args):
        proc = subprocess.run(["moon", *args], cwd=project, env=env, timeout=240,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding="utf-8", errors="replace")
        require(proc.returncode == 0, f"moon {' '.join(args)} exited {proc.returncode}")
        return proc.stdout

    manifest = project / "moon.mod"
    manifest.write_text('name = "external/consumer"\nversion = "0.0.1"\n', encoding="utf-8")
    require(not any(home.iterdir()), "expected empty MOON_HOME")
    require("using cached" not in moon("add", PIN).lower(), "unexpected registry cache hit")
    require(f'"{PIN}"' in manifest.read_text("utf-8"), "dependency pin missing")
    members, suites = consume(home, project, moon)
    return dict(module=MODULE, version=VERSION, fresh_moon_home=True,
                archive_sha256=ARCHIVE, members_verified=len(members),
                member_map_sha256=MEMBER_MAP, release_deny_warn=suites)


def consume(home, project, moon):
    members = check_registry(home)
    dep = project / ".mooncakes" / MODULE
    check_installed(dep, members)
    for name in ("moon.pkg", "api_test.mbt"):
        (project / name).write_bytes((dep / "scripts/consumer" / (name + ".in")).read_bytes())
    readme = (dep / "README.mbt.md").read_text("utf-8")
    examples = re.findall(r'```moonbit nocheck\n(///\|\ntest "motion witness" \{.*?\n\})\n```', readme, re.S)
    require(len(examples) == 1, "expected the published README test")
    (project / "readme_test.mbt").write_bytes((examples[0] + "\n").encode())

    sources = {f"./.mooncakes/{MODULE}/{n}" for n in members
               if "/" not in n and n.endswith(".mbt") and not n.endswith("test.mbt")}
    suites = {}
    for backend in ("native", "js", "wasm", "wasm-gc"):
        flags = ("--target", backend, "--release", "--deny-warn", "--frozen")
        plan = moon("--dry-run", "test", ".", *flags).replace("\\", "/")
        lines = [s for s in plan.splitlines() if f" -pkg {MODULE} " in s and "build-package " in s]
        require(len(lines) == 1 and f" -target {backend} " in lines[0] + " "
                and {p for p in lines[0].split() if p.endswith(".mbt")} == sources,
                f"{backend} compiler did not resolve the installed package")
        for case, count in (("api_test.mbt", 5), ("readme_test.mbt", 1)):
            log = moon("test", case, *flags)
            totals = re.findall(r"Total tests: (\d+), passed: (\d+), failed: (\d+)", log)
            require(totals == [(str(count), str(count), "0")], f"{backend} {case} test totals")
        suites[backend] = dict(consumer_passed=5, readme_passed=1, failed=0)
    check_installed(dep, members)
    return members, suites


if __name__ == "__main__":
    require(len(sys.argv) == 1, "this online check takes no arguments")
    require(sys.version_info >= (3, 12), "Python 3.12 or newer required")
    try:
        with tempfile.TemporaryDirectory(prefix="fg-") as directory:
            receipt = verify(Path(directory).resolve())
    except (OSError, RuntimeError, ValueError, BadZipFile, subprocess.TimeoutExpired) as error:
        # Never write local filesystem paths or raw toolchain output into CI logs.
        raise SystemExit(f"Published package check failed: {type(error).__name__}") from None
    print("FRAMEGATE_PUBLISHED", json.dumps(receipt, sort_keys=True))
