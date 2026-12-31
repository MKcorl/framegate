"""Exact cross-study outputs and block drift, independent of both timing harnesses."""
import json
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parent
SOURCES = [f"v{i:02}" for i in range(1, 18)]
ARMS = ["nativeA", "heap", "static", "jsA", "node"]
GRID = ["c", "node"] + [t + variant for t in ("native", "js", "wasm", "wasm-gc")
                        for variant in ("A", "B")]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_warm(folder, arms, count, reference):
    raw = (ROOT / folder / "timing.jsonl").read_bytes().splitlines()
    require(len(raw) == count, "incomplete process list")
    times = {}
    for line in raw:
        row = json.loads(line)
        values = row.get("us")
        if not values:  # Fresh-process trials have no hot observations.
            continue
        require(len(values) == 18 and min(values) > 0, "invalid warm timing")
        clip = row["key"]
        key = clip, row["block"], row["target"]
        require(key not in times, "duplicate observation")
        times[key] = median(values[6:])
        require(reference.setdefault(clip, row["result"]) == row["result"],
                f"output mismatch for {key}")
    expected = {(p, b, t) for p in SOURCES for b in range(6) for t in arms}
    require(times.keys() == expected, "missing or unexpected warm trial")
    return times


def main():
    outputs = {}
    grid = read_warm("grid/full01", GRID, 1260, outputs)
    sizes = read_warm("paired-alloc/first", ARMS, 510, outputs)
    print(f"Grid and allocation: {len(grid) + len(sizes)} warm workers matched exactly.")
    print("Milliseconds per block, median of 17 worker medians")
    for arm in ARMS:
        blocks = [median(sizes[p, b, arm] for p in SOURCES) / 1000 for b in range(6)]
        print(arm, *(f"{ms:.3f}" for ms in blocks))
    for a, b in [("nativeA", "heap"), ("jsA", "node"), ("heap", "static")]:
        effects = [median(sizes[p, i, a] / sizes[p, i, b] for i in range(6))
                   for p in SOURCES]
        print(f"{a}/{b}", f"{median(effects):.5f}", "above one", sum(x > 1 for x in effects))


if __name__ == "__main__":
    main()
