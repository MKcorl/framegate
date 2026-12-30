"""Offline verification of the 29-record field archive. No codec, CLI or NumPy import."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from holdout_cli import compare, expected, parse, require, same


def read(path):
    return parse(path.read_bytes())


def roster():
    manifest = read(HERE / "manifest.json")
    sources = manifest["sources"]
    canonical = (HERE / "manifest.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(canonical).hexdigest() ==
            "b427a8a69d101a35cdefb19d1a5c83ffb0a43f41a529fbd83a6b1276746b4fed",
            "Changed provenance or source list")
    require(manifest["license"] == "https://creativecommons.org/publicdomain/zero/1.0/"
            and len(sources) == 29 and sum(s["bytes"] for s in sources.values()) == 29645461,
            "Unexpected manifest")
    seen = set()
    for path, key in [("holdout.json", "sources"), ("field-batch.json", "originals")]:
        seen.update(s["sha256"] for s in read(ROOT / "examples" / path)[key].values())
    for name, item in sources.items():
        require(re.fullmatch(r"c[0-9]+\.webm", name) and
                item["source"].startswith("https://upload.wikimedia.org/wikipedia/commons/")
                and item["page"].startswith("https://commons.wikimedia.org/wiki/File:")
                and re.fullmatch(r"https://commons\.wikimedia\.org/w/index\.php\?oldid=\d+",
                                 item["revision"]), "Source provenance")
        require(re.fullmatch("[a-f0-9]{64}", item["sha256"]) and item["sha256"] not in seen,
                "Duplicate or malformed source")
        seen.add(item["sha256"])
    return sources


def profile():
    spec = read(HERE.parent / "paired/results/profile.json")
    previous = read(ROOT / "examples/field-batch.json")["original_profile"]
    require(same(spec, dict(previous, motion_min=.05, seam_max=.015))
            and sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest() ==
            "183964e7eebed3e8b42ab7694ecc1eb3d2eaf891119aab7e0d15b5e88cf99482",
            "Changed primary contract")
    return spec


def endpoint(c, width, n):
    height = width * 9 // 16
    scale = width * height * 255
    require((c["width"], c["height"]) == (width, height) and len(c["mad"]) == n,
            "Wrong resolution or count")
    # Reconstruct the exact integer numerator from every stored fraction, then
    # require a round trip. The largest denominator is only 14,688,000.
    totals = [round(v * scale) for v in c["mad"]]
    require(totals[0] == 0 and all(0 <= a <= scale and a / scale == b
            for a, b in zip(totals, c["mad"], strict=True)), "Nonintegral or out of range")
    peak, second = sorted(totals, reverse=True)[:2]
    seam = totals[-1]
    require((peak / scale, second / scale, seam / scale, totals.index(peak)) ==
            (c["peak"], c["second_delta"], c["seam"], c["peak_frame"]), "Bad summary")
    moving = peak * 20 >= scale
    closing = seam * 200 <= 3 * scale
    enough = moving and (n < 4 or second * 20 >= scale)
    return dict(scale=scale, peak=peak, second=second, seam=seam,
                motion=moving, closed=closing, sustained=enough,
                combined=moving and closing, guarded=enough and closing)


def rates(cases, key):
    pairs = [(case["reference320"][key], case["control160"][key]) for case in cases.values()]
    return dict(positive=sum(a for a, _ in pairs), negative=sum(not a for a, _ in pairs),
                false_accept=sum(not a and b for a, b in pairs),
                false_reject=sum(a and not b for a, b in pairs))


def reconstruct(oracle):
    sources = roster()
    require(oracle.keys() == sources.keys(), "Missing or unexpected file")
    spec = profile()
    cases = {}
    for name, item in sources.items():
        ref = oracle[name]
        n = ref["frame_count"]
        require(ref["sha256"] == item["sha256"] and ref["metadata"]["size"] == item["bytes"]
                and type(n) is int and 3 <= n <= 2330, name)
        high = endpoint(ref["reference320"], 320, n)
        low = endpoint(ref["control160"], 160, n)
        require(same(ref["labels"], dict(motion=high["motion"], seam=high["closed"],
                                         combined=high["combined"])), "Label mismatch")
        pred, _ = expected(ref, spec)
        errors = pred["errors"]
        require(low["guarded"] == (not any(x.startswith("frame.") for x in errors)),
                "Unexpected frame rule")
        cases[name] = dict(frames=n, reference320=high, control160=low, field_errors=errors)
    stats = {key: rates(cases, key)
             for key in ("motion", "closed", "sustained", "combined", "guarded")}
    return dict(contract=spec, source_count=len(sources), frames=sum(c["frames"] for c in cases.values()),
                complete_contract_pass=sum(not c["field_errors"] for c in cases.values()),
                by_rule=dict(Counter(e for c in cases.values() for e in c["field_errors"])),
                scale_comparison=stats, cases=cases)


def check(folder, results=None):
    oracle = read(folder / "oracle.json")
    truth = reconstruct(oracle)
    require(same(truth, read(folder / "summary.json")), "Stored summary differs")
    meta = read(folder / "environment.json")
    for key in ("oracle.json", "summary.json"):
        # Treat CRLF from a Windows checkout identically to LF.
        require(sha256((folder / key).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                == meta["sha256"][key], "Observation hash mismatch")
    if results:
        raw = [parse(x) for x in results.read_bytes().splitlines()]
        require(len(raw) == len(oracle) and {x["file"] for x in raw} == set(oracle),
                "Wrong CLI coverage")
        for result in raw:
            name = result["file"]
            require(result["profile"] == truth["contract"]["name"], "Profile mismatch")
            pred, _ = expected(oracle[name], truth["contract"])
            delta = compare(name, oracle[name], pred, result)
            require(not any(delta[k] for k in ("missing", "unexpected", "score_diffs")),
                    "Observed rule or score disagreement: " + name)
        print("CLI reports matched", len(raw))
    return truth


def drift(original, current):
    a, b = check(original), check(current)
    raw1, raw2 = (read(folder / "oracle.json") for folder in (original, current))
    diff = {}
    for name, previous in raw1.items():
        now = raw2[name]
        before, after = previous["metadata"], now["metadata"]
        fields = {k: [before.get(k, "(absent)"), after.get(k, "(absent)")]
                  for k in sorted(set(before) | set(after)) if k not in before or k not in after
                  or not same(before[k], after[k])}
        scores = [k for k in ("reference320", "control160") if not same(previous[k], now[k])]
        labels = [k for k in ("reference320", "control160") if any(
            a["cases"][name][k][x] != b["cases"][name][k][x] for x in a["scale_comparison"])]
        errors = a["cases"][name]["field_errors"] != b["cases"][name]["field_errors"]
        if fields or scores or labels or errors:
            diff[name] = dict(metadata=fields, curves=scores, labels=labels, field_changed=errors)
    return diff


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path, nargs="?", default=HERE / "results")
    parser.add_argument("--results", type=Path, help="Complete strict full-scan CLI results.jsonl")
    parser.add_argument("--compare-to", type=Path, help="Report version drift against another archive")
    args = parser.parse_args()
    result = check(args.observations, args.results)
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))
    if args.compare_to:
        changes = drift(args.compare_to, args.observations)
        tools = [read(f / "environment.json") for f in (args.compare_to, args.observations)]
        print(json.dumps({"before_after": tools, "changed_files": changes}, indent=2))
        if any(row["labels"] or row["field_changed"] for row in changes.values()):
            raise SystemExit(2)
