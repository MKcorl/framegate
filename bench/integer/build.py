"""Compile independent local modules with the same runner, flags and sources."""
import json
import os
import re
import shutil
import subprocess as sp
from pathlib import Path

from variant import HERE, PAIR, ROOT, alternatives, need, sha
from run_pair import LIB, sources

BACKENDS = ("native", "js", "wasm", "wasm-gc")
MODES = ("abs", "mask")
NAMES = [t + "-" + m for t in BACKENDS for m in MODES] + ["node", "c"]
WIN = os.name == "nt"
EXE = ".exe" if WIN else ""


def fingerprint():
    files = [HERE / name for name in ("build.py", "variant.py", "kernel.py")]
    files += [PAIR / name for name in ("verify_pair.py", "sign_probe.py")]
    return dict(shared=sources(), variants={k: sha(v) for k, v in alternatives().items()},
                study={f.name: sha(f.read_bytes()) for f in files})


def stage(work, mode):
    work.mkdir()
    for name in LIB:
        shutil.copyfile(ROOT / name, work / name)
    (work / "temporal.mbt").write_bytes(alternatives()[mode])
    for name in LIB:
        ref = alternatives()[mode] if name == "temporal.mbt" else (ROOT / name).read_bytes()
        need((work / name).read_bytes() == ref, "staging " + name)


def compile_all(work):
    commands = {}
    opt = None
    for mode in MODES:
        mod = work / mode
        stage(mod, mode)
        runner = mod / "cmd/runner"
        runner.mkdir(parents=True)
        for template, dst in (("runner.mbt.in", "main.mbt"), ("moon.pkg.in", "moon.pkg")):
            shutil.copyfile(PAIR / template, runner / dst)
            need((runner / dst).read_bytes() == (PAIR / template).read_bytes(), template)
        for t in BACKENDS:
            args = ["moon", "build", "--release", "--target", t, "--deny-warn", "-j", "2"]
            if t == "native":
                plan = sp.check_output([*args, "--dry-run"], cwd=mod, text=True)
                flags = {flag for line in plan.splitlines() if "runner.c " in line+" "
                         or "runner.c'" in line or "runner.c\"" in line
                         for flag in re.findall(r"(?<!\S)[-/]O[123s](?!\S)", line)}
                need(len(flags) == 1, "cannot match release optimization flags " + repr(flags))
                flag = flags.pop()
                need(opt is None or flag == opt, "compiler flags differ")
                opt = flag
            found = []
            result = sp.run([*args, "--output-json"], cwd=mod, stdout=sp.PIPE, check=True)
            for line in result.stdout.splitlines():
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if (isinstance(item, dict) and item.get("$message_type") == "artifact"
                        and item.get("package") == "MKcorl/framegate/cmd/runner"
                        and item.get("target_backend") == t):
                    found.append(Path(item["path"]).resolve(strict=True))
            need(len(found) == 1 and mod.resolve() in found[0].parents, "missing artifact " + t)
            key = t + "-" + mode
            prefix = [] if t == "native" else ["node" if t == "js" else "moonrun"]
            commands[key] = [*prefix, str(found[0])]
    for name in ("reference.c", "reference.mjs"):
        shutil.copyfile(PAIR / name, work / name)
        need((work / name).read_bytes() == (PAIR / name).read_bytes(), name)
    cc = (["cl", "/nologo", "/std:c11", opt, "/MT", "/Fe:reference.exe", "reference.c"] if WIN
          else ["cc", "-std=c11", opt, "-o", "reference", "reference.c"])
    sp.run(cc, cwd=work, check=True)
    commands["c"] = [str(work / ("reference" + EXE))]
    commands["node"] = ["node", str(work / "reference.mjs")]
    builds = {k: dict(bytes=Path(v[-1]).stat().st_size, sha256=sha(Path(v[-1]).read_bytes()))
              for k, v in commands.items()}
    return commands, builds, cc, opt
