"""Offline audit of raw timings. No compiler, FFmpeg or third-party package required."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crosscheck import audit, require

RESULTS = Path(__file__).resolve().parents[1] / "results"
HOSTS = ("windows", "linux", "macos", "laptop")


def read(path):
    return json.loads(path.read_bytes())


def verify():
    controls = {}
    identity = None
    shared_oracle = None
    for name in HOSTS:
        root = RESULTS/name
        result = audit(root)
        with (root/"kernel/timing.jsonl").open(encoding="utf8") as f:
            first = json.loads(next(f))
        if name != "laptop":
            if identity is None:
                identity = result["kernel_input_id"]
                shared_oracle = first["verified"]
            require(identity == result["kernel_input_id"] and shared_oracle == first["verified"],
                    "three hosted runs require identical inputs and reference witnesses")
        gates = result["gates"]
        require(not gates["unreconstructed_kernel_hashes"], "unresolved numerical hash")
        controls[name] = result
        native = result["kernel_abs_over_mask"]["native"]
        print(name, "Native abs/mask", native["median"], "CLI mask change (%)",
              result["cli_A_abs_B_mask"]["all"]["mask_change_pct"],
              "shared seam errors", gates["exact_seam_mismatches_per_variant"])
    return controls


if __name__ == "__main__":
    checked = verify()
    require(read(RESULTS/"independent.json") == checked, "stored independent checks changed")
    print("Complete field trials and paired statistics checked. See each gate for eligibility.")
