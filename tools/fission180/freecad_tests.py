#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD's own tests in the program that was built: tools/fission180/run_tests.sh --only freecad.

    freecad_tests.py --out DIR [--only MODULE[,MODULE...]] -- COMMAND...   (COMMAND: FreeCAD without a window)

Fission 180 changes FreeCAD's compiled part (docs/fission180/core-patches.md), and our own tests ask only
about what we know of. Each module runs in a program of its own (`-t MODULE`): one that ends the program,
hangs or cannot be loaded is a failure like a test that fails. Red is every failure that is not in KNOWN.
Writes DIR/freecad-tests/<module>.log and DIR/freecad-tests.json."""

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time

MODULES = (
    "BaseTests", "UnitTests", "Document", "TestPartApp", "TestPartDesignApp", "TestSketcherApp", "TestSpreadsheet",
    "MeshTestsApp", "TestSurfaceApp", "TestTechDrawApp", "TestAssemblyWorkbench", "TestCAMApp", "TestDraft",
    "TestFemApp",
)
# Tests that fail in FreeCAD 1.1.4 as it is downloaded as well: {(module, test): since when we know, and why}.
# Run them there before one is put here: two that were nearly noted had found a fault of ours (#81). None now.
KNOWN = {}
LIMIT = 900  # seconds for one module (the longest took 45 on a quiet machine, 183 on a busy one)


def judge(module, output, ended):
    """What a module's output says: {"module", "ran", "bad": what is red, "known": known failures,
    "better": known failures that pass now}. `ended` is the exit code, None when it was stopped."""
    ran = re.findall(r"^Ran (\d+) tests? in", output, re.M)
    failures = re.findall(r"^(FAIL|ERROR): (\S+)(.*)$", output, re.M)
    known = sorted({test for _kind, test, _where in failures if (module, test) in KNOWN})
    bad = ["%s: %s%s" % row for row in failures if (module, row[1]) not in KNOWN]
    count = int(ran[-1]) if ran else 0
    if ended is None:
        bad.append("still running after %d s" % LIMIT)
    elif not ran:
        bad.append("the program ended before the tests did (exit code %s)" % ended)
    elif not count:
        bad.append("no test was run")
    elif not failures and not re.search(r"^OK\b", output, re.M):
        bad.append("neither OK nor a failure was printed")
    better = sorted(test for name, test in KNOWN if name == module and ran and test not in known)
    return {"module": module, "ran": count, "bad": bad, "known": known, "better": better}


def run(module, command, folder):
    started = time.monotonic()
    path = os.path.join(folder, module + ".log")
    with open(path, "wb") as log:
        program = subprocess.Popen(
            command + ["-t", module], stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            ended = program.wait(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            os.killpg(program.pid, signal.SIGKILL)
            program.wait()
            ended = None
    with open(path, encoding="utf-8", errors="replace") as log:
        row = judge(module, log.read().replace("\r", "\n"), ended)
    row["seconds"] = round(time.monotonic() - started, 1)
    return row


def main(args):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--only", default="")
    parser.add_argument("command", nargs="+")
    given = parser.parse_args(args)
    folder = os.path.join(given.out, "freecad-tests")
    os.makedirs(folder, exist_ok=True)
    rows = []
    for module in [name for name in given.only.split(",") if name] or MODULES:
        row = run(module, given.command, folder)
        rows.append(row)
        said = "FAIL" if row["bad"] else "ok"
        notes = ["known: " + test for test in row["known"]] + ["passes now: " + test for test in row["better"]]
        print("[Fission 180] freecad %s %s: %d tests, %.0f s %s"
              % (said, module, row["ran"], row["seconds"], "; ".join(notes)), flush=True)
        for what in row["bad"]:
            print("    " + what, flush=True)
    bad = [row["module"] for row in rows if row["bad"]]
    report = {"passed": not bad, "modules": rows, "seconds": round(sum(row["seconds"] for row in rows))}
    with open(os.path.join(given.out, "freecad-tests.json"), "w", encoding="utf-8") as file:
        json.dump(report, file, indent=1)
    print("[Fission 180] freecad summary: %d modules, %d tests, %d s, failed: %s"
          % (len(rows), sum(row["ran"] for row in rows), report["seconds"], ", ".join(bad) or "none"), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
