"""Separate Linux memory diagnostic. No timings from this run enter the speed study."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import kernel as k


def saveobj(obj):
    return hashlib.sha256(k.encode(obj).encode()).hexdigest()


def peak(command, work):
    # time itself may inherit Python's high water mark. %M measures its new child.
    out = work / "peak-kib"
    data = subprocess.check_output(
        ["/usr/bin/time", "-f", "%M", "-o", str(out), "--", *command], timeout=180)
    return int(out.read_text("ascii").strip()) * 1024, [json.loads(x) for x in data.splitlines()]


def run(folder, work):
    k.need(sys.platform == "linux", "Linux only")
    index = json.loads((folder / "inputs.json").read_bytes())
    k.verify_input(index)
    versions = k.fingerprint()
    commands, builds, cc, opt = k.compile_all(work)
    refs = {key: k.oracle(k.planes(folder, key, item)) for key, item in sorted(index.items())}
    # Make Python's resident footprint unambiguously larger than the sentinel.
    pad = bytearray(b"x") * (96 * 1024 * 1024)
    tiny = [sys.executable, "-I", "-B", "-c", "print(1)"]
    large = [*tiny[:-1], "x=bytearray(b'x')*(64*1024*1024);print(1)"]
    direct = [k.measure(cmd, work)[1] for cmd in (tiny, large)]
    nested = [peak(cmd, work)[0] for cmd in (tiny, large)]
    k.need(len(pad) == 96 * 1024 * 1024, "padding")
    del pad
    print("Linux control peaks in bytes", direct, nested, flush=True)
    header = dict(inputs=index, sources=versions, builds=builds, cc=cc,
                  optimization=opt, environment=k.host(), script=k.sha(Path(__file__).read_bytes()),
                  direct=direct, nested=nested, command="/usr/bin/time -f %M",
                  gnu_time=subprocess.check_output(["/usr/bin/time", "--version"], text=True).splitlines()[0])
    rows = []
    for _, key, name in k.schedule(index, 1):
        if key.startswith("cold"):
            continue
        value, results = peak([*commands[name], "fused", folder/"raw"/(key+".gray")], work)
        k.inspect(results, refs[key])
        rows.append(dict(key=key, target=name, peak_bytes=value,
                         result=saveobj(k.reference(results[:2]))))
    k.need(versions == k.fingerprint(), "source drift")
    return dict(header=header, rows=rows)


def check(data, archive):
    h, rows = data["header"], data["rows"]
    k.need(h["script"] == k.sha(Path(__file__).read_bytes()) and
           h["sources"] == k.fingerprint(), "source")
    k.need(h["nested"][1] - h["nested"][0] > 48 * 1024 * 1024 and
           h["nested"][0] < 32 * 1024 * 1024, "control failed")
    h0 = None
    if archive:
        head, *old = map(json.loads, archive.read_bytes().splitlines())
        h0 = head["host"]
        k.need(head["inputs"] == h["inputs"] and head["sources"] == h["sources"]
               and head["native_optimization"] == h["optimization"] and h["cc"] == head["cc"],
               "different experiment")
        for field in ("moonc", "node", "compiler"):
            k.need(h["environment"][field] == h0[field], field)
        hashes = {(x["key"], x["target"]): x["result"] for x in old if x["block"] == 0}
    expected = [(key, name) for _, key, name in k.schedule(h["inputs"], 1)
                if not key.startswith("cold")]
    k.need(len(rows) == 170 and [(r["key"], r["target"]) for r in rows] == expected, "coverage")
    for r in rows:
        k.need(type(r["peak_bytes"]) is int and r["peak_bytes"] > 0, "peak")
        if archive:
            k.need(r["result"] == hashes[r["key"], r["target"]], "output drift")
    for name in k.NAMES:
        values = sorted(r["peak_bytes"]/2**20 for r in rows if r["target"] == name)
        print(name, "peak MiB p50 / p95", statistics.median(values), values[-1])
    if h0:
        print("170 results matched the Linux speed archive")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--run", type=Path, metavar="PREPARED")
    ap.add_argument("--archive", type=Path, metavar="LINUX_TIMING")
    args = ap.parse_args()
    if args.run:
        k.need(not args.output.exists(), "use a fresh path")
        with tempfile.TemporaryDirectory(prefix="fg-rss-") as tmp:
            data = run(args.run.resolve(), Path(tmp))
        with args.output.open("x", encoding="utf8", newline="\n") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write("\n")
    check(json.loads(args.output.read_bytes()), args.archive)
