"""Optional history check, requiring both original Git objects and a built candidate.

Does not replace any fixture. On the capture toolchain use --exact to require
bit-for-bit reproduction of the original JSONL including the encoded file size.
"""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import zipfile

test = runpy.run_path(str(Path(__file__).resolve().parents[1] / "seam-test.py"))
ROOT = test["ROOT"]
run, require, endpoints = test["execute"], test["require"], test["endpoints"]
REFS = {
    "main": "dcf84ef5e1640e76082928e7515c35a7ce22c50d",
    "preview": "78d58289475cc5a4ae2da446fa4d2cf7419cf7de",
}


def build(work, name, ref):
    target = work / name
    raw = run(["git", "-C", ROOT, "archive", "--format=zip", ref])
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        require(archive.comment.decode() == ref, "wrong commit")
        for path in archive.namelist():
            require((target / path).resolve().is_relative_to(target), "archive path")
        archive.extractall(target)
    run(["moon", "build", "--target", "js"], cwd=target)
    writers, readers = endpoints(target)
    if name == "preview":
        run([sys.executable, "-I", "-B", "-X", "utf8", "scripts/build-native.py"], cwd=target)
    else:
        del writers["native"], readers["native"]
    return writers, readers


def verify(work, exact):
    cases = test["samples"](work)
    report = {"refs": REFS, "versions": {}, "v1": {}, "v2_refusals": []}
    for cmd in (["ffmpeg", "-version"], ["ffprobe", "-version"], ["node", "-v"], ["moonc", "-v"]):
        report["versions"][cmd[0]] = run(cmd).decode("utf8").splitlines()[0]
    old_readers = {}
    report["extended_profile"] = {}
    for name, ref in REFS.items():
        writers, readers = build(work, name, ref)
        for kind, cmd in writers.items():
            key = name + "-" + kind
            payload = test["inspect"](cmd, work, key, cases, test["PROFILE"], 1)
            same = payload == test["history"](kind)
            require(same or not exact, f"{key} differs from capture")
            output = run([*readers[kind], work / (key + ".jsonl")], label=key)
            verified = list(map(json.loads, output.splitlines()))
            require(verified == [dict(index=r["index"], verified=True, passed=r["report"]["passed"])
                                 for r in map(json.loads, payload.splitlines())], "v1 replay")
            report["v1"][key] = dict(sha256=sha256(payload).hexdigest(),
                                     exact=same, replayed=len(verified))
            old_readers[key] = readers[kind]
            # Rebuild the actual historical writers instead of editing the
            # current reader's input to look like an earlier version.
            plus = key + "-unicode"
            payload = test["inspect"](cmd, work, plus, cases[:1], test["extended_profile"](), 1)
            current = {}
            for reader, argv in endpoints(ROOT)[1].items():
                line = run([*argv, work / (plus + ".jsonl")], label=(plus, reader))
                current[reader] = json.loads(line)
                require(current[reader] == dict(index=1, verified=True, passed=True), "extended v1")
            report["extended_profile"][key] = dict(sha256=sha256(payload).hexdigest(), readers=current)
    for kind, cmd in endpoints(ROOT)[0].items():
        name = "candidate-" + kind
        test["inspect"](cmd, work, name, cases, test["PROFILE"], 2)
        for old, reader in old_readers.items():
            output = run([*reader, work / (name + ".jsonl")], status=2, label=(name, old))
            require(not output, "old reader unexpectedly produced verification rows")
            report["v2_refusals"].append([kind, old])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact", action="store_true")
    with tempfile.TemporaryDirectory(prefix="fg-origin-") as folder:
        print(json.dumps(verify(Path(folder).resolve(), parser.parse_args().exact), indent=2))
