# SPDX-License-Identifier: LGPL-2.1-or-later
"""Trim on curves lying along each other (a twin pair), and the constraints a trim leaves, in
real FreeCAD (fission180/sketch_modify_tools.trim_piece): runs
Fission180Tests/headless/trim_twins_check.py without a window. Luca, 2026-12-15: Trim tied a
line's new end to its twin (a redundant constraint), re-added its Horizontal and left the twin
whole. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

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
class TrimTwins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import trim_twins_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"trim twins done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 60, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"trim twins BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
