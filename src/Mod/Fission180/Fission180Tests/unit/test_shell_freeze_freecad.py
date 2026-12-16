# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Shell wall exactly as thick as the part's rounds is refused at once: never a frozen
FreeCAD (Fission180Tests/headless/shell_freeze_check.py, run here in a FreeCAD process of its
own under a time limit, its output read whole and its exit code kept).

On the code before the fix (2026-12-16) the check's first case never returned (OpenCASCADE's
MakeThickSolid looping in IntWalk_PWalking) and a millionth of a mm off it FreeCAD crashed:
the time limit ends the run (its whole process group: run_tests.sh's FreeCAD command is a
script that starts FreeCAD) and the test fails, naming the build that was running, instead of
hanging the suite.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD).
FISSION180_SHELL_FREEZE_LIMIT: other seconds for the limit (the check takes about 15)."""

import os
import re
import shlex
import signal
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
LIMIT = float(os.environ.get("FISSION180_SHELL_FREEZE_LIMIT", "300"))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run():
    """(exit code or None when the time ran out, everything FreeCAD wrote)."""
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import shell_freeze_check as c; c.main()" % MODULE
    )
    process = subprocess.Popen(
        _command() + ["-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        env=dict(os.environ, FISSION180_AI_NAMES="off"),
        start_new_session=True,  # its own process group: the time limit ends FreeCAD too
    )
    try:
        out, _ = process.communicate(timeout=LIMIT)
        returncode = process.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        out, _ = process.communicate()
        returncode = None
    # FreeCAD's progress ends its lines with a carriage return: lines are looked for anywhere
    return returncode, out.decode("utf-8", "replace").replace("\r", "\n")


def problems(code, output):
    """What says a shell build froze, crashed or failed its check: [] when none did."""
    found = []
    started = re.findall(r"shell freeze start (.*)", output)
    done = re.search(r"shell freeze done (\d+) checks, (\d+) bad", output)
    if code is None:
        found.append(
            "no answer in %g s: a shell build froze (it was building: %s)"
            % (LIMIT, started[-1] if started else "nothing yet")
        )
    elif done is None:
        found.append(
            "FreeCAD ended without the check's last line (exit code %s) while building: %s"
            % (code, started[-1] if started else "nothing yet")
        )
    elif code != 0:
        found.append("exit code %s" % code)
    found += ["BAD " + line for line in re.findall(r"shell freeze BAD (.*)", output)]
    return found


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ShellFreeze(unittest.TestCase):
    def test_walls_as_thick_as_the_rounds_answered_at_once(self):
        code, output = _run()
        self.assertEqual(problems(code, output), [], output[-3000:])


class Problems(unittest.TestCase):
    """problems() itself: a run cut off by the time limit, or ended by a crash, is a failure
    that names the build that was running."""

    def test_a_frozen_run_names_its_build(self):
        out = "shell freeze start top rounds 3 open inside 3.0 mm\n"
        self.assertEqual(
            problems(None, out),
            [
                "no answer in %g s: a shell build froze (it was building: top rounds 3 open "
                "inside 3.0 mm)" % LIMIT
            ],
        )

    def test_a_crash_names_its_build(self):
        out = "x\rshell freeze OK a\nshell freeze start top rounds 3 open inside 2.999999 mm\n"
        self.assertEqual(
            problems(-11, out.replace("\r", "\n")),
            [
                "FreeCAD ended without the check's last line (exit code -11) while building: "
                "top rounds 3 open inside 2.999999 mm"
            ],
        )

    def test_a_clean_run(self):
        self.assertEqual(problems(0, "shell freeze OK a\nshell freeze done 1 checks, 0 bad\n"), [])

    def test_a_bad_check(self):
        out = "shell freeze BAD a: answered\nshell freeze done 1 checks, 1 bad\n"
        self.assertEqual(problems(0, out), ["BAD a: answered"])


if __name__ == "__main__":
    unittest.main()
