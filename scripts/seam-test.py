"""Real FFV1 endpoint tests and strict replay of frozen v1 and live v2 records.

Run from a build with both the JS and native CLIs. Only Python stdlib is used.
"""
from fractions import Fraction
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "scripts/seam-fixtures"
PIXELS = 160 * 90
SCALE = PIXELS * 255
PROFILE = dict(name="exact-distances", width=160, height=90, fps=30,
               duration_min=.98, duration_max=1.02, max_bytes=1_000_000,
               video_codec="ffv1", pixel_format="gray", audio_policy="forbid",
               motion_min=.02, seam_max=.015)
FLAGS = ["--jsonl", "--strict-decode", "--scan-motion"]


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def execute(command, status=0, data=None, label=None, cwd=None):
    r = sp.run(command, input=data, cwd=cwd, capture_output=True, timeout=180)
    require(r.returncode == status,
            (label, Path(command[0]).name, "expected", status, "got", r.returncode, r.stderr[-500:]))
    return r.stdout


def endpoints(root):
    exe = root / "dist" / ("framegate.exe" if os.name == "nt" else "framegate")
    return ({"native": [exe], "node": ["node", root / "scripts/preflight.mjs"]},
            {"native": [exe, "--replay"], "node": ["node", root / "scripts/replay.mjs"]})


def plane(total):
    full, residual = divmod(total, 255)
    return (b"\xff" * full + bytes([residual])).ljust(PIXELS, b"\0")


def lossless(path, raw):
    execute(["ffmpeg", "-nostdin", "-n", "-v", "error", "-f", "rawvideo",
             "-pix_fmt", "gray", "-s", "160x90", "-r", "30", "-i", "pipe:0",
             "-c:v", "ffv1", "-level", "3", "-threads:v", "1", "-pix_fmt",
             "gray", "-fflags", "+bitexact", "-flags:v", "+bitexact", path], data=raw)
    decoded = execute(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path,
                       "-map", "0:v:0", "-fps_mode", "passthrough", "-f", "rawvideo",
                       "-pix_fmt", "gray", "pipe:1"])
    require(decoded == raw, f"Lossless decode changed {path.name}")
    return decoded


def samples(work):
    # Black frame 0. Vary either the last frame, two equal interior peaks,
    # or the runner-up only. Each step is a single gray unit in the sum.
    cases = []
    for kind in ("seam", "motion", "second"):
        for offset in (-1, 0, 1):
            frames = [bytes(PIXELS)] * 30
            frames[7] = plane(73440 + offset) if kind == "motion" else bytes([128]) * PIXELS
            frames[14] = bytes([64]) * PIXELS if kind == "seam" else plane(73440 + offset)
            if kind == "seam":
                frames[-1] = plane(55080 + offset)
            path = work / f"{kind}-{offset + 1}.mkv"
            decoded = lossless(path, b"".join(frames))
            sums = [sum(decoded[i:i + PIXELS]) for i in range(0, len(decoded), PIXELS)]
            peak, second = sorted(sums, reverse=True)[:2]
            cases.append((path, (peak, second, sums[-1])))
    return cases


def oracle(sums, profile, v1=False):
    # Independent rational reference, rounded once to the binary64 API.
    # Only historical fixtures reproduce the two roundings of v1.
    peak, second, seam = [n / PIXELS / 255 if v1 else float(Fraction(n, SCALE)) for n in sums]
    low, high = profile["motion_min"], profile["seam_max"]
    errors = []
    if low and peak < low:
        errors.append("frame.motion")
    if high and seam > high:
        errors.append("frame.seam")
    if low and peak >= low > second:
        errors.append("frame.isolated")
    return (peak, second, seam), errors


def validate(records, cases, profile, version):
    for i, (r, (_, sums)) in enumerate(zip(records, cases, strict=True), 1):
        require(type(r["version"]) is int and r["version"] == version and r["index"] == i
                and r["strictDecode"] is True, f"wrong envelope #{i}")
        data, report = r["data"], r["report"]
        require(data["profile"] == profile and report["profile"] == profile["name"], "profile")
        scan = data["scan"]
        require((scan["count"], scan["width"], scan["height"]) == (30, 160, 90), "scan")
        scores = report["motion_delta"], scan["second_delta"], report["seam_delta"]
        errors = [f["code"] for f in report["findings"] if f["level"] == "error"]
        expected = oracle(sums, profile, v1=version == 1)
        require((scores, errors) == expected and report["passed"] is (not errors),
                (version, i, scores, errors, expected))
        require(data["probe"]["second_delta"] == scores[1], "probe and scan disagree")


def inspect(cmd, work, label, cases, profile, version):
    spec, evidence = work / "profile.json", work / (label + ".jsonl")
    spec.write_text(json.dumps(profile), encoding="utf8")
    reject = any(oracle(sums, profile, version == 1)[1] for _, sums in cases)
    raw = execute([*cmd, *FLAGS, "--evidence", evidence, spec, *(p for p, _ in cases)],
                  status=2 if reject else 0, label=label)
    payload = evidence.read_bytes()
    records = list(map(json.loads, payload.splitlines()))
    validate(records, cases, profile, version)
    for row, r, (path, _) in zip(map(json.loads, raw.splitlines()), records, cases, strict=True):
        require(row == dict(r["report"], file=path.name, scan=r["data"]["scan"]),
                "stdout and evidence differ")
    return payload


def resign(r):
    # These negative controls must get past the digest check. Use exactly
    # the JSON number spelling used by the Node writer.
    body = {k: v for k, v in r.items() if k != "digest"}
    packed = execute(["node", "-e",
                      "process.stdout.write(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8'))))"],
                     data=json.dumps(body, allow_nan=False).encode())
    return packed[:-1] + b',"digest":"' + sha256(packed).hexdigest().encode() + b'"}'


def history(writer):
    payload = gzip.decompress((FIXTURES / f"{writer}-v1.jsonl.gz").read_bytes())
    require(sha256(payload).hexdigest() == V1_DIGESTS[writer], "historical fixture changed")
    return payload


def invalid(old, new):
    old_line, new_line = old[1], new[1]
    for line, version in ((old_line, 2), (new_line, 1), (new_line, 3),
                          (new_line, "2"), (new_line, True), (new_line, None)):
        yield "version-" + repr(version), resign(dict(json.loads(line), version=version))
    record = json.loads(new_line)
    record.pop("version")
    yield "missing-version", resign(record)
    yield "unexpected-field", resign(dict(json.loads(new_line), extra=False))
    yield "wrong-strict-type", resign(dict(json.loads(new_line), strictDecode="true"))
    yield "wrong-index", resign(dict(json.loads(new_line), index=0))
    record = json.loads(new_line)
    record["report"]["passed"] = not record["report"]["passed"]
    yield "changed-verdict", resign(record)
    record = json.loads(new_line)
    record["report"]["seam_delta"] = math.nextafter(.015, 1.)
    yield "one-ulp-report", resign(record)
    yield "stale-digest", new_line.replace(b'"version":2', b'"version":1', 1)
    yield "duplicate-version", b'{"version":1,' + new_line[1:]
    yield "non-increasing", new_line + b"\n" + old_line

    # Exact peak, then exact runner-up. The runner-up is measured during
    # scanning and cannot be recomputed from the three retained frames.
    for i in (4, 7):
        for lines, version in ((old, 2), (new, 1)):
            yield f"line-{i+1}-as-v{version}", resign(dict(json.loads(lines[i]), version=version))
    for lines, version in ((old, 1), (new, 2)):
        # Line 9 has a passing runner-up one unit above the threshold. Move
        # just one copy to another valid grid value without changing the verdict.
        next_score = 73442 / PIXELS / 255 if version == 1 else 73442 / SCALE
        for field in ("probe", "scan"):
            r = json.loads(lines[8])
            r["data"][field]["second_delta"] = next_score
            yield f"v{version}-{field}-only", resign(r)
        # Both copies agree and the verdict is still correct, but no 8-bit
        # pixel sum produces this value under the specified version.
        r = json.loads(lines[8])
        changed = math.nextafter(r["data"]["scan"]["second_delta"], 1.)
        for field in ("probe", "scan"):
            r["data"][field]["second_delta"] = changed
        yield f"v{version}-off-grid", resign(r)
    r = json.loads(new[7])
    r["data"].pop("scan")
    yield "v2-missing-scan", resign(r)
    r = json.loads(new[7])
    r["data"]["probe"].pop("second_delta")
    yield "v2-missing-runner-up", resign(r)
    r = json.loads(new[7])
    # All three witness frames are uniform here. Removing their last
    # pixels preserves the report while contradicting the scan dimensions.
    for frame in r["data"]["frames"]:
        frame.pop()
    yield "v2-wrong-frame-size", resign(r)
    for field, value in (("count", 31), ("width", 159)):
        r = json.loads(new[7])
        r["data"]["scan"][field] = value
        yield f"v2-scan-{field}", resign(r)


def three_frames(cmd, writer, path, full):
    # All frames are retained in both modes, with different plane sizes.
    spec = path.with_name("short-profile.json")
    spec.write_text(json.dumps(dict(PROFILE, duration_min=.095, duration_max=.11)), "utf8")
    proof = path.with_name(f"{writer}-short-{full}.jsonl")
    flags = FLAGS if full else ["--strict-decode", "--jsonl"]
    raw = execute([*cmd, *flags, "--evidence", proof, spec, path])
    r = json.loads(proof.read_bytes())
    row, data = json.loads(raw), r["data"]
    pixels = PIXELS if full else 32 * 18
    # FFmpeg may dither on the 32 x 18 resize. Measure the actual planes.
    a, b, c = data["frames"]
    require(len(a) == len(b) == len(c) == pixels and a == c, "three-frame planes")
    score = sum(abs(x - y) for x, y in zip(a, b, strict=True)) / (pixels * 255)
    require(r["version"] == 2 and r["report"]["passed"] is True and
            r["report"]["motion_delta"] == score and r["report"]["seam_delta"] == 0
            and "second_delta" not in data["probe"], "three-frame decision")
    if full:
        scan = data["scan"]
        require(scan["count"] == 3 and scan["second_delta"] == 0 and row.pop("scan") == scan,
                "three-frame scan")
    else:
        require("scan" not in data and "scan" not in row, "unexpected sample scan")
    require(row == dict(r["report"], file=path.name), "three-frame stdout")
    return r


def trace_invalid(line, three):
    # The two retained noninitial distances sum to 1,843,200 and 55,079.
    # A claimed runner-up below both is impossible even on a valid grid.
    r = json.loads(line)
    for field in ("probe", "scan"):
        r["data"][field]["second_delta"] = 45900 / SCALE
    yield "runner-up-below-both", resign(r)
    r = json.loads(three)
    r["data"]["scan"]["second_delta"] = 1 / SCALE
    yield "three-frame-runner-up", resign(r)
    r = json.loads(line)
    r["data"].pop("scan")
    r["data"]["probe"].pop("second_delta")
    yield "unmarked-full-planes", resign(r)
    for field, value in (("interior_index", 100), ("active_steps", 31), ("longest_hold", 31),
                         ("hold_start", 42), ("step_p90", -1), ("peak_tile", 2)):
        r = json.loads(line)
        r["data"]["scan"][field] = value
        yield "invalid-" + field, resign(r)
    for label, delta in (("fractional", .5), ("negative", -1), ("overflow", 128)):
        r = json.loads(line)
        # Shift the same pixel in every frame. All differences stay equal.
        for frame in r["data"]["frames"]:
            frame[-1] += delta
        yield label + "-gray", resign(r)


def extended_profile():
    # Both separators are valid inside JSON strings. A numeric metadata
    # key is written last by Native and first by JSON.stringify.
    return {**PROFILE, "name": "新品 🐰\u2028片段\u2029样例", "1": "note"}


def run(work):
    writers, readers = endpoints(ROOT)
    cases = samples(work)
    short = work / "three.mkv"
    lossless(short, bytes(PIXELS) + bytes([128]) * PIXELS + bytes(PIXELS))
    counters = dict(generated=len(cases) + 1, inspected=0, replayed=0, rejected_invalid=0)
    proof = work / "replay.jsonl"

    def replay(lines):
        proof.write_bytes(b"\n".join(lines))
        expected = [dict(index=r["index"], verified=True, passed=r["report"]["passed"])
                    for r in map(json.loads, lines)]
        for name, cmd in readers.items():
            output = execute([*cmd, proof])
            rows = list(map(json.loads, output.splitlines()))
            require(rows == expected, ("replay", name))
            counters["replayed"] += len(rows)

    def reject(writer, variants):
        for label, bad in variants:
            proof.write_bytes(bad + b"\n")
            for name, reader in readers.items():
                execute([*reader, proof], status=2, label=(writer, name, label))
                counters["rejected_invalid"] += 1

    for writer, cmd in writers.items():
        old = history(writer).splitlines()
        validate(list(map(json.loads, old)), cases, PROFILE, 1)
        fresh = inspect(cmd, work, writer, cases, PROFILE, 2).splitlines()
        counters["inspected"] += len(fresh)
        mixed = [a if i % 2 == 0 else b for i, (a, b) in enumerate(zip(old, fresh, strict=True))]
        for lines in (old, fresh, mixed):
            replay(lines)
        # Positive controls prove the payload serializer itself is acceptable
        # to both readers before testing deliberately changed fields.
        replay([resign(json.loads(old[1])), resign(json.loads(fresh[4]))])
        reject(writer, invalid(old, fresh))
        extended = inspect(cmd, work, writer + "-unicode", cases[:1], extended_profile(), 2)
        replay([extended.rstrip(b"\n") + b"\r\n"])
        counters["inspected"] += 1
        reject(writer, [("metadata-digest", extended.replace(b'"note"', b'"edit"'))])
        full, sample = [three_frames(cmd, writer, short, mode) for mode in (True, False)]
        counters["inspected"] += 2
        for version, source in ((1, old), (2, fresh)):
            # Synthetic re-digested positive controls, separate from the
            # unchanged frozen v1 records. Both formulas agree on 128/255.
            record = json.loads(source[0])
            record["data"]["profile"]["motion_min"] = .01
            line = resign(record)
            three = resign(dict(full, version=version, index=2))
            sample_case = dict(sample, version=version, index=3)
            if version == 1:
                a, b, _ = sample["data"]["frames"]
                total = sum(abs(x - y) for x, y in zip(a, b, strict=True))
                sample_case["report"] = dict(sample["report"], motion_delta=total / len(a) / 255)
            replay([line, three, resign(sample_case)])
            reject((writer, version), trace_invalid(line, three))
        # One binary64 step beyond equality distinguishes strict comparison
        # from an epsilon. A zero threshold disables that rule.
        for label, patch, subset in (
            ("tight-seam", dict(seam_max=math.nextafter(.015, 0.)), cases[1:2]),
            ("tight-motion", dict(motion_min=math.nextafter(.02, 1.)), [cases[4], cases[7]]),
            ("off-seam", dict(seam_max=0), cases[2:3]),
            ("off-motion", dict(motion_min=0), [cases[3], cases[6]]),
        ):
            payload = inspect(cmd, work, writer + label, subset, dict(PROFILE, **patch), 2)
            lines = payload.splitlines()
            counters["inspected"] += len(lines)
            replay(lines)
        for version, seq in ((1, old), (2, fresh)):
            print(writer, "v" + str(version), "seam/peak/runner-up (-1, =, +1)",
                  [json.loads(x)["report"]["passed"] for x in seq], flush=True)
    print("Migration checks", json.dumps(counters, sort_keys=True))


V1_DIGESTS = {
    "native": "56f772a89ebb83ccc097d57482bcef74453e739537b79afe6445d491b99fa1f6",
    "node": "f2ab63b3eed6ef7e0788be18d38a46b5710458e4cabe5a42c38153f4fc589422",
}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="framegate-seam-") as directory:
        run(Path(directory).resolve())
