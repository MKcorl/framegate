"""Common checks for an extracted MoonBit workspace and a Mooncakes install."""
from hashlib import sha256
import json
from pathlib import Path
import re

MODULE = "MKcorl/framegate"
TARGETS = ("native", "js", "wasm", "wasm-gc")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def map_digest(members):
    return digest(json.dumps(members, sort_keys=True).encode())


def check_destinations(args):
    paths = [p.resolve() for p in (args.archive, args.output) if p is not None]
    require(len(paths) == len(set(paths)) and all(not p.exists() and p.parent.is_dir()
            for p in paths), "use distinct new output paths in existing directories")


def keep_archive(archive, destination, checksum):
    if destination:
        raw = archive.read_bytes()
        require(digest(raw) == checksum, "package archive changed")
        with destination.open("xb") as file:
            file.write(raw)


def write_receipt(summary, members, output, prefix=""):
    """Keep the console concise. Save the complete member table on request."""
    summary.update(members_verified=len(members), member_map_sha256=map_digest(members))
    if output:
        with output.open("x", encoding="utf-8", newline="\n") as file:
            json.dump({**summary, "member_sha256": members}, file, sort_keys=True, indent=2)
            file.write("\n")
    print(prefix + json.dumps(summary, sort_keys=True, indent=None if prefix else 2))


def check_installed(dep, expected):
    require(dep.is_dir() and dep.resolve() == dep, "expected local dependency directory")
    installed = {}
    for entry in dep.rglob("*"):
        require(not entry.is_symlink() and not entry.is_junction()
                and entry.resolve().is_relative_to(dep), "linked dependency entry")
        if entry.is_file():
            installed[entry.relative_to(dep).as_posix()] = digest(entry.read_bytes())
    require(installed == expected, "installed files differ from module ZIP")


def check_plan(plan, members, path, backend, review):
    packages = ["", "review"] if review else [""]
    for subdir in packages:
        name = MODULE + ("/" + subdir if subdir else "")
        expected = {f"{path}/{n}" for n in members if Path(n).parent == Path(subdir)
                    and n.endswith(".mbt") and not n.endswith("test.mbt")}
        lines = [s for s in plan.replace("\\", "/").splitlines()
                 if f" -pkg {name} " in s and "build-package " in s]
        require(expected and len(lines) == 1 and f" -target {backend} " in lines[0] + " "
                and {p for p in lines[0].split() if p.endswith(".mbt")} == expected,
                f"{backend} compiler did not resolve the extracted {name} sources")


def exercise(project, dep, members, version, prefix, moon, *, review):
    """Use only the installed module's own examples, templates and sources."""
    check_installed(dep, members)
    for name in ("moon.pkg", "api_test.mbt"):
        (project / name).write_bytes((dep / "scripts/consumer" / (name + ".in")).read_bytes())
    readme = (dep / "README.mbt.md").read_text("utf-8")
    require(members["README.md"] == members["README.mbt.md"], "README files differ")
    require(f"moon add {MODULE}@{version}" in readme, "wrong README install command")
    examples = [("motion witness", "@fg.scan_gray")]
    if review:
        examples.append(("motion confirmation", "@review.motion320"))
    tests = []
    for label, call in examples:
        pattern = r'^```moonbit(?: nocheck)?\n(///\|\ntest "' + label + r'" \{.*?^\})\n```$'
        matches = re.findall(pattern, readme, re.S | re.M)
        require(len(matches) == 1 and call in matches[0], f"missing README example {label}")
        tests.append(matches[0])
    (project / "readme_test.mbt").write_bytes(("\n\n".join(tests) + "\n").encode())
    api_count = 7 if review else 5
    suites = {}
    for backend in TARGETS:
        flags = ("--target", backend, "--release", "--deny-warn", "--frozen")
        check_plan(moon("--dry-run", "test", ".", *flags), members, prefix, backend, review)
        for case, count in (("api_test.mbt", api_count), ("readme_test.mbt", len(tests))):
            log = moon("test", case, *flags)
            totals = re.findall(r"Total tests: (\d+), passed: (\d+), failed: (\d+)", log)
            require(totals == [(str(count), str(count), "0")], f"{backend} {case} test totals")
        suites[backend] = dict(consumer_passed=api_count, readme_passed=len(tests), failed=0)
    check_installed(dep, members)
    return suites
