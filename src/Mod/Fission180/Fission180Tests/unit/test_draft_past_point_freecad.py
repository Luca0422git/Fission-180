# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft angles past what the faces can take, in real FreeCAD: runs
Fission180Tests/headless/draft_past_point_check.py without a window (its docstring lists the
cases). A round boss drafted in past its point is refused (OpenCASCADE built an hourglass and
called it valid), the dialog's limit search stops where the live picture stops, a cylinder
drafted Symmetric about its middle no longer freezes, a prism's foot drafted out past the rim
of its base builds (Fission 180's own draft where FreeCAD's refuses), a step of FreeCAD's
Draft that an earlier change breaks mends itself (same name, label, undo, save and reopen),
and a fixed plane the faces do not cross is refused with why. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import signal
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 100  # at least this many checks run (108 on 2026-12-18)
LIMIT = 900  # seconds (about 60 here; the Symmetric drafts of a cylinder froze before)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class DraftPastPoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import draft_past_point_check as c; c.main()" % MODULE
        )
        process = subprocess.Popen(
            _command() + ["-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,  # its own process group: the time limit ends FreeCAD too
        )
        try:
            out, _ = process.communicate(timeout=LIMIT)
            cls.froze = False
        except subprocess.TimeoutExpired:  # (OpenCASCADE froze: the Symmetric drafts did)
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                pass
            out, _ = process.communicate()
            cls.froze = True
        cls.output = out.decode("utf-8", "replace").replace("\r", "\n")

    def test_no_freeze(self):
        self.assertFalse(self.froze, self.output[-2000:])

    def test_every_case_ran(self):
        done = re.search(r"draft point check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), CHECKS, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"draft point check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
