# SPDX-License-Identifier: LGPL-2.1-or-later
"""Many AI searches for the largest value that fits in ONE FreeCAD without a window: every
search answers, and the process runs on to its last line (Fission180Tests/headless/
limit_searches_check.py, run here in a FreeCAD process of its own, its output read unfiltered
and its exit code kept).

A report of 2026-12-16 said a second such search for fillet_sets ended the process at once,
silently, with exit code 0. It came from reading FreeCAD's output through a grep that drops
lines (lessons.md, "Tests"); this test reads all of it and also checks that it would have seen
that fault: the same check told to end silently after its second search (os._exit(0)) fails
it. Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
SEARCHES = 18  # limit_searches_check.SEARCHES (the check imports FreeCAD: not imported here)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run(**env):
    """(exit code, everything FreeCAD wrote) of one run of the check."""
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import limit_searches_check as c; c.main()" % MODULE
    )
    run = subprocess.run(
        _command() + ["-c", code],
        capture_output=True,
        text=True,
        timeout=900,
        env=dict(os.environ, FISSION180_AI_NAMES="off", **env),
    )
    # FreeCAD's progress ends its lines with a carriage return: a line printed after it is
    # glued on, so the lines are looked for anywhere, never at a line's start
    return run.returncode, (run.stdout + run.stderr).replace("\r", "\n")


def problems(code, output):
    """What says the process did not run every search to the end: [] when it did."""
    found = []
    answered = sorted({int(n) for n in re.findall(r"limit searches \w+ search (\d+), ", output)})
    done = re.search(r"limit searches done (\d+) of (\d+) searches", output)
    if done is None:
        found.append(
            "the process ended without its last line, after %d of %d searches (exit code %s)"
            % (len(answered), SEARCHES, code)
        )
    elif (int(done.group(1)), int(done.group(2))) != (SEARCHES, SEARCHES):
        found.append("%s searches made, %d expected" % (done.group(0), SEARCHES))
    if answered != list(range(1, SEARCHES + 1)) and done is not None:
        found.append("searches answered: %s" % answered)
    if code != 0:
        found.append("exit code %s" % code)
    return found


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class LimitSearches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code, cls.output = _run()

    def test_every_search_answered_and_the_process_ran_to_its_end(self):
        self.assertEqual(problems(self.code, self.output), [], self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"limit searches BAD (.*)", self.output), [])


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class LimitSearchesSeeASilentExit(unittest.TestCase):
    """The reported fault, played on purpose: the check ends with os._exit(0) right after its
    second search. The test above must fail on such a run, exit code 0 and all."""

    def test_a_silent_exit_after_the_second_search_is_seen(self):
        code, output = _run(FISSION180_LIMIT_CHECK_EXIT_AFTER="2")
        self.assertEqual(code, 0, output[-2000:])  # (silent and "successful", as reported)
        self.assertEqual(
            problems(code, output),
            [
                "the process ended without its last line, after 2 of %d searches (exit code 0)"
                % SEARCHES
            ],
            output[-2000:],
        )


if __name__ == "__main__":
    unittest.main()
