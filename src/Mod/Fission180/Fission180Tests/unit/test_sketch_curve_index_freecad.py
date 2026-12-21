# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools that take a sketch curve take get_sketch's index (curve: i, from 0) or the
sketch's n-th edge (edge: n, from 1) and refuse a number out of range with why; get_design
says what a split-off body follows (AI report 2026-12-20, issue 7), in real FreeCAD: runs
Fission180Tests/headless/sketch_curve_index_check.py without a window. Skipped when FreeCAD
is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 9  # every check (a raised run prints one BAD instead)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SketchCurveIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_curve_index_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"curve index done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"curve index BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
