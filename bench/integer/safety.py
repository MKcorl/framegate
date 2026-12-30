"""Run the original suite + boundary tests for both expression variants."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli
from variant import HERE, ROOT, alternatives, sha, need
from build import stage, BACKENDS, MODES
import threshold


def run(out):
    results = dict(test_source=sha((HERE / "boundary.mbt.in").read_bytes()), variants={})
    inputs, _ = cli.snapshot()
    for mode in MODES:
        with tempfile.TemporaryDirectory(prefix="fg-endpoint-") as d:
            folder = Path(d).resolve()
            mod = folder / "library"
            stage(mod, mode)
            for test in ROOT.glob("*test.mbt"):
                shutil.copyfile(test, mod / test.name)
            shutil.copyfile(HERE / "boundary.mbt.in", mod / "integer_wbtest.mbt")
            record = dict(source=sha(alternatives()[mode]), suites={})
            for t in BACKENDS:
                result = subprocess.run(["moon", "test", ".", "--target", t, "--release"],
                                        cwd=mod, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                log = result.stdout.decode("utf8", "replace")
                matches = re.findall(r"Total tests: (\d+), passed: (\d+), failed: (\d+)", log)
                if result.returncode or matches != [("54", "54", "0")]:
                    print(log[-2200:])
                    raise ValueError(f"unexpected suite {mode}/{t}: {matches}")
                record["suites"][t] = list(map(int, matches[0]))
                print(mode, t, matches[0], flush=True)
            binary, info = cli.build(folder / "executable", inputs[mode])
            record["binary"] = info
            record["threshold"] = threshold.run(binary)
            results["variants"][mode] = record
            print(mode, "baseline seam discrepancies", record["threshold"]["mismatches"], flush=True)
    with out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(results, f, indent=2, allow_nan=False)
        f.write("\n")


def check(out):
    doc = json.loads(out.read_bytes())
    need(doc["test_source"] == sha((HERE / "boundary.mbt.in").read_bytes()), "boundary source")
    for mode in MODES:
        item = doc["variants"][mode]
        need(item["suites"] == {t: [54,54,0] for t in BACKENDS}, "test coverage")
        need(item["source"] == sha(alternatives()[mode]), "wrong expression")
        s = item["threshold"]
        need(s["exe_sha256"] == item["binary"]["sha256"] and
             s["script_sha256"] == sha((HERE / "threshold.py").read_bytes()), "binary or test")
        need([x["endpoint_sum"] for x in s["cases"]] == [55079,55080,55081], "neighbors")
        need([x["expected_pass"] for x in s["cases"]] == [True,True,False], "rational oracle")
        discrepancies = [c["endpoint_sum"] for c in s["cases"]
                         if c["expected_pass"] != c["actual_pass"]]
        need(discrepancies == s["mismatches"] and discrepancies in [[], [55080]], "threshold")
    before, after = (doc["variants"][m]["threshold"] for m in MODES)
    need(before["cases"] == after["cases"], "mask changed boundary behavior")
    print("Equality verified. Absolute seam errors per variant:", before["mismatches"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    if args.run:
        run(args.output)
    check(args.output)
