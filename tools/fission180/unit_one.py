#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""One file of unit tests, with patience (unit_parallel.py starts it).

    python3 tools/fission180/unit_one.py unittest|pytest ARGUMENTS...

Many tests start FreeCAD and give it 600 or 900 seconds. The limit is there for a program that hangs, but it is a fixed
number, and how long the same check takes is not: next to three others on Luca's server, or on a machine of GitHub's that
is slow that day, it can take several times as long as where the number was chosen. A build of three hours was thrown away
for one of them (2026-12-30, on_a_beam). So a limit of a minute or more is PATIENCE times as long here. A shorter one is
part of what a test says and stays.
"""

import functools
import os
import runpy
import subprocess
import sys

PATIENCE = float(os.environ.get("FISSION180_PATIENCE") or 3)
FROM_S = 60.0


def patient(run, times=PATIENCE):
    """subprocess.run with longer limits."""

    @functools.wraps(run)
    def patiently(*args, timeout=None, **kwargs):
        if timeout is not None and timeout >= FROM_S:
            timeout = timeout * times
        return run(*args, timeout=timeout, **kwargs)

    return patiently


def main(argv):
    if argv[:1] not in (["unittest"], ["pytest"]):
        print(__doc__, file=sys.stderr)
        return 2
    subprocess.run = patient(subprocess.run)
    # (as `python -m unittest` has it: the folder it is started in, not this one)
    sys.path[0] = os.getcwd()
    sys.argv = argv
    runpy.run_module(argv[0], run_name="__main__", alter_sys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
