# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs the programs of Code steps in a command-line FreeCAD of its own (code_run.py started it as
`freecadcmd code_worker.py`, the folder they talk through in FISSION180_CODE_JOBS).

It waits for job-N.json, runs the newest one, writes result-N.bin and then answer-N.json, and waits again. It goes
when nothing was asked for FISSION180_CODE_IDLE seconds, or when the folder is gone.
"""

import faulthandler
import json
import os
import shutil
import sys
import time

MOST, LEAST, SHARE = 8 * 1024 ** 3, 2 * 1024 ** 3, 0.6  # memory
OVER_S = 15.0  # so long past its time a run ends this process, also when the window is gone and nobody ends it


def _memory():
    """At most 8 GB, and at most 60 % of what the computer has (Linux and Windows hold it to that, a Mac does not): a
    program out of hand ends itself, not the computer."""
    try:
        if os.name == "nt":
            _windows_memory()
            return
        import resource

        most = min(MOST, max(LEAST, int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") * SHARE)))
        resource.setrlimit(resource.RLIMIT_AS, (most, resource.getrlimit(resource.RLIMIT_AS)[1]))
    except Exception as exc:
        print("[Fission 180] code: no limit for the memory (%s)" % exc, flush=True)


def _windows_memory():
    """The same on Windows: this process in a job object of its own that has a limit."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t),
                    ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("i", ctypes.c_size_t), ("j", ctypes.c_size_t), ("k", ctypes.c_size_t)]

    class Memory(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD), ("total", ctypes.c_uint64),
                    ("rest", ctypes.c_uint64 * 6)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    there = Memory(length=ctypes.sizeof(Memory))
    kernel.GlobalMemoryStatusEx(ctypes.byref(there))
    limit = Extended()
    limit.Basic.LimitFlags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    limit.ProcessMemoryLimit = min(MOST, max(LEAST, int(there.total * SHARE)))
    job = kernel.CreateJobObjectW(None, None)  # (never closed: it lives as long as this process)
    if not (kernel.SetInformationJobObject(job, 9, ctypes.byref(limit), ctypes.sizeof(limit))
            and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())):
        raise OSError(ctypes.get_last_error())


def _newest(folder, done):
    found = 0
    for name in os.listdir(folder):
        if name.startswith("job-") and name.endswith(".json"):
            found = max(found, int(name[4:-5]))
    return found if found > done else 0


def _asker(path, stop, seconds):
    """How the program asks the window for a body or sketch of the design: one name, one shape back."""
    count = [0]
    until = time.monotonic() + seconds

    def ask(kind, name):
        from fission180 import code_run
        from fission180.code_lang import Stopped
        from fission180.i18n import tr

        count[0] += 1
        files = "%s-%%d-" + "%d." % count[0]
        code_run.write(path(files % "ask" + "json"), json.dumps({"kind": kind, "name": name}))
        answer = path(files % "give" + "json")
        while not os.path.isfile(answer):
            if stop():
                raise Stopped(tr("Stopped."))
            if time.monotonic() > until or not os.path.isdir(os.path.dirname(answer)):
                return tr("The design did not answer in time.")
            time.sleep(0.002)  # on purpose: the pace of looking
        shape = path(files % "give" + "bin")
        try:
            with open(answer, "r", encoding="utf-8") as handle:
                return code_run.given(json.load(handle), shape)
        except Exception as exc:
            error = str(exc)[:120]
            if kind == "body":
                return tr("The body {name} could not be read ({error}). Is the disk full?", name=name[:60], error=error)
            return tr("The sketch {name} could not be read ({error}). Is the disk full?", name=name[:60], error=error)
        finally:
            for one in (answer, shape):
                try:
                    os.remove(one)
                except OSError:
                    pass

    return ask


def work(folder, number):
    import Part
    from fission180 import code_run

    def path(name):
        return os.path.join(folder, name % number)

    with open(path("job-%d.json"), "r", encoding="utf-8") as handle:
        job = json.load(handle)
    line = open(path("line-%d"), "w")

    def told(at):
        line.seek(0)
        line.write("%-8d\n" % at)
        line.flush()

    stop = path("stop-%d")

    def stopped():
        return os.path.exists(stop)

    design = _asker(path, stopped, job["seconds"]) if job.get("design") else None
    # (a clock outside Python: it also ends one calculation of the kernel that never comes back)
    faulthandler.dump_traceback_later(job["seconds"] + OVER_S, exit=True, file=sys.__stderr__)
    result = code_run.run_here(
        job["text"], job["values"], job["seconds"], stopped, told, design, job.get("learn") or ())
    line.close()
    mark = ""
    if result.shape is not None:
        result.shape.exportBinary(path("result-%d.bin"))
        try:
            whole = Part.Shape()
            whole.importBinary(path("result-%d.bin"))  # (the kernel writes half a file to a full disk without a word)
            if len(whole.Faces) != len(result.shape.Faces) or whole.ShapeType != result.shape.ShapeType:
                raise ValueError()
        except Exception:
            _full()
        mark = code_run.mark_of(path("result-%d.bin"))
    faulthandler.cancel_dump_traceback_later()
    answer = (path("answer-%d.json"), json.dumps({
        "mark": mark, "error": code_run.with_shown(result.error, "text") if result.error else None,
        "params": result.params, "printed": result.printed, "unit": result.unit, "seconds": result.seconds, "line": result.line}))
    try:
        code_run.write(*answer)
    except OSError:
        time.sleep(0.05)  # on purpose: a virus scanner may hold it a moment
        try:
            code_run.write(*answer)
        except OSError:
            _full()


def _full():
    """(no word to the log: it is on the same full disk)"""
    from fission180 import code_run

    os._exit(code_run.FULL)


def main():
    folder = os.environ.get("FISSION180_CODE_JOBS", "")
    if not os.path.isdir(folder):
        return 1
    _memory()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    sys.setrecursionlimit(6000)
    from fission180 import code_shapes  # noqa: F401  (ready for the first job)
    import Part  # noqa: F401

    idle = float(os.environ.get("FISSION180_CODE_IDLE", "180"))
    done, last, failed = 0, time.monotonic(), 0
    while os.path.isdir(folder):
        try:
            number = _newest(folder, done)
            if number:
                work(folder, number)
                done, last, failed = number, time.monotonic(), 0
                continue
        except OSError:  # (the folder went, the job was taken back, or a virus scanner holds the file a moment)
            failed += 1
            if failed > 50:
                return 1
            time.sleep(0.02)  # on purpose: a moment later it is free
            continue
        waited = time.monotonic() - last
        if waited > idle:
            shutil.rmtree(folder, ignore_errors=True)
            break
        time.sleep(0.004 if waited < 10.0 else 0.03)  # on purpose: the pace of looking for the next job
    return 0


if os.environ.get("FISSION180_CODE_JOBS"):
    _code = 1
    try:
        _code = main()
    finally:
        sys.stdout.flush()
        os._exit(_code)  # (no command line after the script, and nothing written to the settings)
