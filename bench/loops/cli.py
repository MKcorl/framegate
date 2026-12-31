"""Check full media reports and compare both CLI writers and readers. No media in output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from review import check, drift, read, require, same
from holdout_cli import run as inspect


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def call(cmd, expected):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=360)
    require(p.returncode == expected, f"exit {p.returncode}: {p.stderr[-400:]}")
    return [json.loads(row) for row in p.stdout.splitlines()]


def run(media, observations, output):
    require(not output.exists(), "Use a fresh output directory")
    exe = ROOT / "dist" / ("framegate.exe" if os.name == "nt" else "framegate")
    summary = check(observations)
    require(inspect(exe, media, observations/"oracle.json", output) == 0, "native disagreement")
    check(observations, output/"results.jsonl")
    refs = read(observations/"oracle.json")
    names = sorted(refs)
    rows = [json.loads(r) for r in (output/"results.jsonl").read_bytes().splitlines()]
    require([r["file"] for r in rows] == names, "order")
    require(read(output/"profile.json") == summary["contract"], "profile changed")
    expected = []
    for i, r in enumerate(rows, 1):
        x = refs[r["file"]]["control160"]
        require((r["motion_delta"], r["seam_delta"], r["scan"]["second_delta"]) ==
                (x["peak"], x["seam"], x["second_delta"]), "v2 score differs: " + r["file"])
        expected.append(dict(index=i, verified=True, passed=r["passed"]))
    with tempfile.TemporaryDirectory(prefix="fg-29-") as folder:
        other = Path(folder) / "node.jsonl"
        js = call(["node", "scripts/preflight.mjs", "--strict-decode", "--scan-motion",
                   "--jsonl", "--evidence", other, output/"profile.json",
                   *(media/n for n in names)], 2 if not all(r["passed"] for r in rows) else 0)
        require(same(rows, js), "Node and native reports differ")
        counts = {}
        hashes = {}
        for writer, proof in [("native", output/"evidence.jsonl"), ("node", other)]:
            hashes[writer] = sha(proof)
            records = list(map(json.loads, proof.read_bytes().splitlines()))
            require(len(records) == len(names) and
                    all(r["version"] == 2 and r["strictDecode"] is True for r in records), "evidence")
            for reader, command in [("native", [exe, "--replay"]), ("node", ["node", "scripts/replay.mjs"])]:
                try:
                    require(same(call([*command, proof], 0), expected), "replay differs")
                except ValueError as error:
                    raise ValueError(f"{writer} writer / {reader} reader: {error}") from error
                counts[writer + "/" + reader] = len(expected)
    difference = drift(HERE/"results", observations)
    changed = [name for name, entry in difference.items() if entry["labels"] or entry["field_changed"]]
    receipt = dict(sources=len(names), frames=summary["frames"], rules=2, proof_sha256=hashes,
                   replayed=counts, complete_pass=summary["complete_contract_pass"],
                   scale=summary["scale_comparison"], results_sha256=sha(output/"results.jsonl"),
                   exact_scores=len(rows)*3, drift=difference, changed_labels=changed)
    with (output/"receipt.json").open("x", encoding="utf8", newline="\n") as dest:
        json.dump(receipt, dest, indent=2, allow_nan=False)
        dest.write("\n")
    print("FRAMEGATE_LOOPS", json.dumps({k: v for k, v in receipt.items() if k != "drift"}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ["media", "observations", "output"]:
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    run(a.media.resolve(), a.observations.resolve(), a.output.resolve())
