"""Windows x64 CPython. Measure job-wide peak commit, not RSS or elapsed time.

python -B bench/e2e_memory.py out.json --baseline ../baseline --native EXE --rounds 3
Optional --cc WEBM --kv FILE... --stock FILE... as in e2e.py. Each invocation
has a fresh job including probe, decoder and CLI children. The Python harness,
fixture generation and the independent latency benchmark are outside these jobs.
"""

import argparse
import ctypes as c
import json
import os
import platform
import random
import shutil
import statistics
import subprocess as sp
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

import e2e

if sys.platform != "win32" or sys.implementation.name != "cpython" or c.sizeof(c.c_void_p) != 8:
    raise SystemExit("Requires 64-bit Windows CPython")

import _winapi as win
import msvcrt

DWORD, SIZE, HANDLE = c.c_uint32, c.c_size_t, c.c_void_p
ACCOUNTING, EXTENDED = 1, 9  # JOBOBJECTINFOCLASS
CREATE_SUSPENDED, KILL_ON_JOB_CLOSE = 0x4, 0x2000


class Accounting(c.Structure):
    _fields_ = [("times", c.c_int64 * 4), ("page_faults", DWORD), ("total", DWORD),
                ("active", DWORD), ("terminated_by_limits", DWORD)]


class ExtendedLimits(c.Structure):
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, including the basic limits prefix.
    _fields_ = [("times", c.c_int64 * 2), ("flags", DWORD), ("working_set", SIZE * 2),
                ("active_limit", DWORD), ("affinity", SIZE), ("priority", DWORD),
                ("scheduling", DWORD), ("io", c.c_uint64 * 6), ("limits", SIZE * 2),
                ("PeakProcessMemoryUsed", SIZE), ("PeakJobMemoryUsed", SIZE)]


kernel = c.WinDLL("kernel32", use_last_error=True)


def bind(name, result, *args):
    func = getattr(kernel, name)
    func.restype, func.argtypes = result, args
    return func


create = bind("CreateJobObjectW", HANDLE, HANDLE, c.c_wchar_p)
configure = bind("SetInformationJobObject", c.c_int, HANDLE, DWORD, HANDLE, DWORD)
query = bind("QueryInformationJobObject", c.c_int, HANDLE, DWORD, HANDLE, DWORD, HANDLE)
assign = bind("AssignProcessToJobObject", c.c_int, HANDLE, HANDLE)
member = bind("IsProcessInJob", c.c_int, HANDLE, HANDLE, c.POINTER(c.c_int))
resume = bind("ResumeThread", DWORD, HANDLE)


def require(ok, msg):
    if not ok:
        raise e2e.InvalidTrial(msg)


def checked(ok, operation):
    require(ok, f"{operation} WinError {c.get_last_error()}")


def read_job(job, kind):
    info = Accounting() if kind == ACCOUNTING else ExtendedLimits()
    checked(query(job, kind, c.byref(info), c.sizeof(info), None), "query job")
    return info


def run_job(argv, row, timeout_ms):
    # Drain stdout in the parent. Only two explicitly listed handles are inherited.
    with ThreadPoolExecutor(1) as pool, ExitStack() as stack:
        r, w = os.pipe()
        output = stack.enter_context(os.fdopen(r, "rb"))
        with os.fdopen(w, "wb") as sink, open(os.devnull, "r+b") as null:
            job = create(None, None)
            checked(job, "create job")
            stack.callback(win.CloseHandle, job)
            limits = ExtendedLimits(flags=KILL_ON_JOB_CLOSE)
            checked(configure(job, EXTENDED, c.byref(limits), c.sizeof(limits)), "set job limits")
            handles = [msvcrt.get_osfhandle(f.fileno()) for f in (null, sink)]
            for handle in handles:
                os.set_handle_inheritable(handle, True)
            startup = sp.STARTUPINFO(dwFlags=win.STARTF_USESTDHANDLES, hStdInput=handles[0],
                                     hStdOutput=handles[1], hStdError=handles[0],
                                     lpAttributeList={"handle_list": handles})
            proc, thread, _, _ = win.CreateProcess(
                shutil.which(os.fspath(argv[0])), sp.list2cmdline(argv), None, None, True,
                CREATE_SUSPENDED | win.CREATE_NO_WINDOW, None, None, startup)
            stack.callback(win.CloseHandle, proc)
            stack.callback(win.CloseHandle, thread)
            if not assign(job, proc):
                code = c.get_last_error()
                win.TerminateProcess(proc, 1)  # job cleanup cannot reach this suspended child
                raise e2e.InvalidTrial(f"assign job WinError {code}")
        attached = c.c_int()
        checked(member(proc, job, c.byref(attached)), "job membership")
        before = read_job(job, ACCOUNTING)
        require(attached.value and before.active == before.total == 1, "unconfirmed membership")
        pending = pool.submit(output.read)
        require(resume(thread) == 1, "unexpected suspend count")
        require(win.WaitForSingleObject(proc, timeout_ms) == win.WAIT_OBJECT_0, "CLI timeout")
        row["exit"] = win.GetExitCodeProcess(proc)
        # Root exit may precede console-helper exit and final accounting.
        deadline = time.monotonic() + 5
        after = read_job(job, ACCOUNTING)
        while after.active and time.monotonic() < deadline:
            time.sleep(.005)
            after = read_job(job, ACCOUNTING)
        require(after.active == 0 and not after.terminated_by_limits, "incomplete job")
        limits = read_job(job, EXTENDED)
        require(limits.PeakJobMemoryUsed >= limits.PeakProcessMemoryUsed > 0, "no peak accounting")
        row.update(processes=after.total, peak_commit_bytes=limits.PeakJobMemoryUsed)
        return pending.result(timeout=5)


def trial(cmd, case, row, reference):
    flags, profile, files, expected = case
    raw = run_job([*cmd, "--jsonl", *flags, profile, *files], row, 300_000 * len(files))
    # At least one ffprobe per file, plus one FFmpeg per scan.
    require(row["processes"] >= 1 + len(files) * (2 if flags else 1), "missing children")
    reports = [json.loads(line, object_pairs_hook=e2e.unique_fields) for line in raw.splitlines()]
    json.dumps(reports, allow_nan=False)
    require(len(reports) == len(files), "record count")
    for report, path in zip(reports, files):
        require(report["file"] == path.name and type(report["passed"]) is bool, "bad report")
        require(not any(f["code"] == "collector.error" for f in report["findings"]), "collector")
        require(not flags or report["scan"]["count"] >= 3, "missing scan")
    passed = [r["passed"] for r in reports]
    require(expected is None or passed == expected, "verdict")
    require(row["exit"] == (0 if all(passed) else 2), "exit")
    require(reference is None or e2e.equivalent(reports, reference), "different JSONL")
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--native", type=Path)
    mode.add_argument("--js-only", action="store_true")
    parser.add_argument("--baseline", type=Path, default=e2e.ROOT)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--cc", type=Path)
    parser.add_argument("--kv", type=Path, nargs="+")
    parser.add_argument("--stock", type=Path, nargs="+")
    args = parser.parse_args()
    if args.rounds < 2:
        parser.error("use at least two independent rounds")
    names = ["tiny", "scan", *(k for k in ("cc", "kv", "stock") if getattr(args, k))]
    env = dict(os=platform.platform(), cpu=platform.processor(), python=platform.python_version())
    for tool in ("node", "ffmpeg", "ffprobe", "moonc"):
        if shutil.which(tool):
            option = "-version" if tool.startswith("ff") else "-v"
            env[tool] = sp.check_output([tool, option]).decode().splitlines()[0]
    result = dict(complete=False, seed=20261230, rounds=args.rounds, environment=env, cases={},
                  metric="PeakJobMemoryUsed (commit bytes including descendants, not RSS)")
    rng = random.Random(result["seed"])
    with tempfile.TemporaryDirectory(dir=args.output.resolve().parent) as directory:
        tmp = Path(directory)
        cmds = e2e.commands(tmp, args.native, result, args.baseline)
        args.output.touch(exist_ok=False)
        try:
            for name in names:
                case = e2e.inputs(tmp, name, args)
                flags, profile, files, _ = case
                info = dict(files=len(files), flags=flags, rows=[], median_commit_bytes={})
                result["cases"][name] = info
                if name not in ("kv", "stock"):
                    info.update(profile_sha256=e2e.digest(profile),
                                input_sha256=list(map(e2e.digest, files)))
                reference, order = None, list(cmds)
                for i in range(args.rounds):
                    if i % len(order) == 0:
                        rng.shuffle(order)
                    else:
                        order.append(order.pop(0))
                    for key in order:
                        row = dict(round=i, target=key)
                        info["rows"].append(row)
                        try:
                            reports = trial(cmds[key], case, row, reference)
                        except Exception as e:
                            row["failure"] = str(e) if isinstance(e, e2e.InvalidTrial) else type(e).__name__
                            raise SystemExit(f"{name} {key} round {i}: {row['failure']}") from None
                        if reference is None:
                            reference = reports
                            info["passed"] = [r["passed"] for r in reports]
                for key in cmds:
                    info["median_commit_bytes"][key] = statistics.median(
                        r["peak_commit_bytes"] for r in info["rows"] if r["target"] == key)
                print(name, info["median_commit_bytes"], flush=True)
            result["complete"] = True
        finally:
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
