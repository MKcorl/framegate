"""Only change two bounded byte distances inside a temporary source copy."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PAIR = HERE.parent / "paired"
sys.path.insert(0, str(PAIR))
from sign_probe import transform  # identical replacement to the exploratory trial
from run_pair import ROOT, sha, need

BASE = "78d58289475cc5a4ae2da446fa4d2cf7419cf7de"


def alternatives():
    src = (ROOT / "temporal.mbt").read_bytes()
    old = (PAIR / "results/compiler.json").read_bytes()
    import json
    need(sha(src) == json.loads(old)["build_copy"]["temporal.mbt"], "requires unmodified baseline")
    return {"abs": src, "mask": transform(src.decode("utf8")).encode("utf8")}
