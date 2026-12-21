# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's unit tests (plain Python, no FreeCAD window) on Windows, run by
windows_golden.sh with the Python that comes with FreeCAD for Windows:

    python.exe tools/fission180/windows_unit.py OUT

Every test file is a program of its own, four at a time, so one that hangs or ends Python says
which it was. Writes OUT/unit-windows.log; exit 1 when a file fails that is not in KNOWN.
Why: nearly all tests ran on Linux only, and Luca's PC runs Windows (the 2026-12-21 hunt)."""

import concurrent.futures
import glob
import os
import re
import subprocess
import sys
import time

TIMEOUT_S = 240
# test files that cannot pass on Windows, with the reason (not for a real bug: fix that)
KNOWN = {}


def run(module, name):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    command = [sys.executable, "-m", "unittest", "Fission180Tests/unit/" + name]
    started = time.time()
    try:
        done = subprocess.run(
            command, cwd=module, env=env, stdin=subprocess.DEVNULL, timeout=TIMEOUT_S,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )  # fmt: skip
        code, text = done.returncode, done.stdout
    except subprocess.TimeoutExpired as exc:
        code, text = "no end after %d s" % TIMEOUT_S, exc.stdout or b""
    return name, code, text.decode("utf-8", "replace"), time.time() - started


def main():
    out = os.path.abspath(sys.argv[1])
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    module = os.path.join(repo, "src", "Mod", "Fission180")
    files = glob.glob(os.path.join(module, "Fission180Tests", "unit", "test_*.py"))
    names = sorted(os.path.basename(p) for p in files)
    failed, tests = [], 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda name: run(module, name), names))
    with open(os.path.join(out, "unit-windows.log"), "w", encoding="utf-8") as log:
        for name, code, text, seconds in results:
            log.write("==== %s: %s (%.1f s)\n%s\n" % (name, code, seconds, text))
            ran = re.search(r"^Ran (\d+) test", text, re.M)
            tests += int(ran.group(1)) if ran else 0
            if code != 0:
                failed.append((name, code, text))
    stop = False
    for name, code, text in failed:
        known = KNOWN.get(name)
        stop = stop or not known
        print("[Fission 180] unit %s: %s%s" % (name, code, " (known: %s)" % known if known else ""))
        if not known:
            start = text.find("======")
            print(text[start if start >= 0 else 0 :][:6000])
    print("[Fission 180] Windows unit tests: %d files, %d tests, %d files failed"
          % (len(names), tests, len(failed)))  # fmt: skip
    sys.exit(1 if stop else 0)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
