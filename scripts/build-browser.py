"""Compatibility entry for the native MoonBit offline viewer builder."""
import os
from pathlib import Path
import subprocess


def build():
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("MOON_CC", "cl.exe")
    result = subprocess.run(
        ["moon", "run", "tools/browser/cli", "--target", "native", "--release", "--deny-warn"],
        cwd=Path(__file__).resolve().parents[1], env=env)
    if result.returncode:
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    build()
