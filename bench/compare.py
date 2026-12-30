"""Descriptive comparison of separate runs. Usage: python compare.py before.json after.json"""
from pathlib import Path
import json
import sys

before, after = [json.loads(Path(p).read_text(encoding='utf-8')) for p in sys.argv[1:]]
for key in ("complete", "system", "machine", "cpu", "python", "moon", "moonc", "moonrun",
            "node", "v8", "seed", "length", "warmup_after_first", "blocks",
            "power_scheme", "build", "validated"):
    if before[key] != after[key]:
        raise ValueError("changed " + key)
for name, digest in before["sources"].items():
    if (after["sources"][name] != digest) != (name == "scan.mbt"):
        raise ValueError("unexpected source change: " + name)
if not before["complete"]:
    raise ValueError("incomplete")
print("# Cached-pixel and branch-free absolute distance experiment")
print()
print("Two separate 20-block runs on the same host, in baseline then candidate order.")
print("Node is unchanged. Its drift helps contextualize the differences.")
print("Negative change means lower median time. This measures both code edits together.")
print("No claim of statistical independence or end-to-end acceleration is intended.")
print()
print("| Target | Input | Before p50 / p95 (ms) | After p50 / p95 (ms) | p50 change |")
print("| --- | --- | ---: | ---: | ---: |")
for name in ("node","js","wasm","wasm-gc","native"):
    for kind in ("still","local","noise"):
        b = before["summary"][name][kind]["ms"]
        a = after["summary"][name][kind]["ms"]
        delta = (a["p50"] / b["p50"] - 1) * 100
        print(f'| {name} | {kind} | {b["p50"]:.3f} / {b["p95"]:.3f} | '
              f'{a["p50"]:.3f} / {a["p95"]:.3f} | {delta:+.1f}% |')
