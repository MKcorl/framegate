"""Recheck stored decisions from both interfaces. No browser or external program needed."""
from pathlib import Path
from hashlib import sha256
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from review import check, read, require, same
from compare_browser import compare


def verify():
    dest = HERE/"observed"
    results = dest/"native.jsonl"
    stats = check(HERE/"results", results)
    refs = read(HERE/"results/oracle.json")
    record = read(dest/"receipt.json")
    require(record["results_sha256"] == sha256(results.read_bytes()).hexdigest(), "native digest")
    require(record["rules"] == 2 and record["sources"] == len(refs)
            and record["frames"] == stats["frames"] and record["exact_scores"] == 3*len(refs)
            and record["complete_pass"] == stats["complete_contract_pass"]
            and same(record["scale"], stats["scale_comparison"]), "receipt mismatch")
    require(same(record["replayed"], {f"{a}/{b}": len(refs) for a in ("native", "node")
                                    for b in ("native", "node")}), "replay counts")
    for line in results.read_bytes().splitlines():
        row = json.loads(line)
        x = refs[row["file"]]["control160"]
        require([row["motion_delta"], row["scan"]["second_delta"], row["seam_delta"]] ==
                [x["peak"], x["second_delta"], x["seam"]], "non-exact score")
    browser = read(dest/"edge.json")
    require(browser["remoteRequestsObserved"] == 0 and browser["invalidCleared"] is True and
            browser["failedInputs"] == 0 and [r["passed"] for r in browser["cases"]] ==
            [True, True, False], "browser control")
    study = compare(browser, refs)
    require(same(study, read(dest/"edge-comparison.json")), "browser metrics")
    print("Verified", len(refs), "native and browser records.", study["comparison"]["reference320"]["visual"])


if __name__ == "__main__":
    verify()
