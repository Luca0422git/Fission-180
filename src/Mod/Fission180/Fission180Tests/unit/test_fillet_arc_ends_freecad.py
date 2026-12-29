# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rounds and bevels that end at a corner are built along their whole edge, and the one size that ended FreeCAD on Linux
is not given to OpenCASCADE: runs Fission180Tests/headless/fillet_arc_ends_check.py in real FreeCAD without a window.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class FilletArcEnds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import fillet_arc_ends_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        """(No last line: FreeCAD ended half way.)"""
        done = re.search(r"arc ends done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 33, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"arc ends BAD (.*)", self.output), [], self.output[-3000:])


if __name__ == "__main__":
    unittest.main()
