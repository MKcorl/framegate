"""Install an official release into a fresh MOON_HOME. Requires network access.

No arguments: verify the pinned 0.4.0 release independently of this checkout.
After a new release, pass --expected with its trusted check-consumer.py JSON.
Compare uncompressed members. The registry ZIP checksum comes from its index.
Use Python 3.12, MoonBit, Node and a native compiler.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import BadZipFile, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent / "consumer"))
from verify import (MODULE, TARGETS, check_destinations, digest, exercise,
                    keep_archive, map_digest, require, write_receipt)


BASELINE = {
    "version": "0.4.0", "members_verified": 152,
    "archive_sha256": "8ed8577e292153f908a869a4d64e1c09687102bd746904c3310f16ceb035cb9f",
    "member_map_sha256": "6cb72d94fc5b872129f1ba926dc8d99be21331ec572014c2192e1ac2db017358",
}


def expected_package(receipt):
    if receipt is None:
        return BASELINE
    data = json.loads(receipt.read_bytes())
    require(data["mode"] == "local-package" and data["module"] == MODULE
            and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", data["version"])
            and data["version"] != BASELINE["version"], "expected a stable local candidate")
    members = data["member_sha256"]
    require(len(members) == data["members_verified"]
            and map_digest(members) == data["member_map_sha256"]
            and "review/motion.mbt" in members, "invalid local member map")
    require(data["release_deny_warn"] == {
        b: dict(consumer_passed=7, readme_passed=2, failed=0) for b in TARGETS
    }, "local consumer tests incomplete")
    return data


def check_registry(home, expected):
    version = expected["version"]
    index = home / "registry/index/user" / (MODULE + ".index")
    rows = [json.loads(line) for line in index.read_bytes().splitlines() if line.strip()]
    require(all(isinstance(r, dict) for r in rows), "malformed registry record")
    matches = [r for r in rows if r.get("name") == MODULE and r.get("version") == version]
    require(len(matches) == 1, "expected one registry record")
    entry = matches[0]
    archive = home / "registry/cache" / MODULE / (version + ".zip")
    checksum = digest(archive.read_bytes())
    require(entry.get("yanked") is False and entry.get("checksum") == checksum
            and entry.get("license") == "Apache-2.0"
            and entry.get("repository") == "https://github.com/MKcorl/framegate",
            "unexpected registry metadata or ZIP checksum")
    if version == BASELINE["version"]:
        require(checksum == BASELINE["archive_sha256"], "downloaded ZIP differs from pinned release")
    with ZipFile(archive) as bundle:
        members = {e.filename: digest(bundle.read(e)) for e in bundle.infolist()}
        require(len(members) == len(bundle.infolist()) == expected["members_verified"],
                "unexpected ZIP members")
    require(map_digest(members) == expected["member_map_sha256"], "release member hashes differ")
    if "member_sha256" in expected:
        require(members == expected["member_sha256"], "release differs from local package")
    return members, checksum, archive


def verify(tmp, expected, archive_out):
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

    version = expected["version"]
    pin = f"{MODULE}@{version}"
    manifest = project / "moon.mod"
    manifest.write_text('name = "external/consumer"\nversion = "0.0.1"\n', encoding="utf-8")
    require(not any(home.iterdir()), "expected empty MOON_HOME")
    require("using cached" not in moon("add", pin).lower(), "unexpected registry cache hit")
    require(f'"{pin}"' in manifest.read_text("utf-8"), "dependency pin missing")
    members, checksum, archive = check_registry(home, expected)
    suites = exercise(project, project / ".mooncakes" / MODULE, members,
                      version, f"./.mooncakes/{MODULE}", moon,
                      review=version != BASELINE["version"])
    keep_archive(archive, archive_out, checksum)
    return dict(module=MODULE, version=version, fresh_moon_home=True, mode="registry",
                no_index_or_archive_at_add=True, public_install_verified=True,
                archive_sha256=checksum, release_deny_warn=suites), members


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", type=Path, help="trusted local receipt for the new release")
    parser.add_argument("--archive", type=Path, help="retain the official ZIP at a new path")
    parser.add_argument("--output", type=Path, help="write a new JSON receipt with every file hash")
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        raise SystemExit("Python 3.12 or newer required")
    try:
        check_destinations(args)
        expected = expected_package(args.expected)
        with tempfile.TemporaryDirectory(prefix="fg-") as directory:
            receipt, members = verify(Path(directory).resolve(), expected, args.archive)
        write_receipt(receipt, members, args.output, "FRAMEGATE_PUBLISHED ")
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, BadZipFile,
            subprocess.TimeoutExpired) as error:
        # Keep local filesystem paths and raw compiler logs out of CI receipts.
        reason = str(error) if type(error) is ValueError else type(error).__name__
        raise SystemExit("Published package check failed: " + reason) from None
