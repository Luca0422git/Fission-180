# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs the programs of Code steps in a command-line FreeCAD of its own (code_run.py started it as
`freecadcmd code_worker.py`, the folder they talk through in FISSION180_CODE_JOBS).

It waits for job-N.json, runs the newest one, writes result-N.bin and then answer-N.json, and waits again. It goes
when nothing was asked for FISSION180_CODE_IDLE seconds, or when the folder is gone.
"""

import json
import os
import shutil
import sys
import time


def _memory():
    """At most 8 GB (where the system can hold it to that): a program out of hand ends itself, not the computer."""
    try:
        import resource

        most = 8 * 1024 ** 3
        resource.setrlimit(resource.RLIMIT_AS, (most, resource.getrlimit(resource.RLIMIT_AS)[1]))
    except Exception:
        pass


def _newest(folder, done):
    found = 0
    for name in os.listdir(folder):
        if name.startswith("job-") and name.endswith(".json"):
            found = max(found, int(name[4:-5]))
    return found if found > done else 0


def work(folder, number):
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
    result = code_run.run_here(job["text"], job["values"], job["seconds"], lambda: os.path.exists(stop), told)
    line.close()
    if result.shape is not None:
        result.shape.exportBinary(path("result-%d.bin"))
    code_run.write(path("answer-%d.json"), json.dumps({
        "error": result.error, "params": result.params, "printed": result.printed, "unit": result.unit,
        "seconds": result.seconds, "line": result.line}))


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
    done, last = 0, time.monotonic()
    while os.path.isdir(folder):
        try:
            number = _newest(folder, done)
            if number:
                done = number
                work(folder, number)
                last = time.monotonic()
                continue
        except FileNotFoundError:
            continue  # (the folder went, or the job was taken back)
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
