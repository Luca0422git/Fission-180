# SPDX-License-Identifier: LGPL-2.1-or-later
"""Machining Boundary, Rest Machining and paths beside sketch curves in real FreeCAD: runs
Fission180Tests/headless/manufacture_limits_check.py without a window. Skipped when FreeCAD is
not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class LimitsInFreeCAD(unittest.TestCase):
    groups, least = "rest,curves", 120  # (test_manufacture_boundary_freecad: the boundary)

    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import manufacture_limits_check as c; "
            "c.main()" % MODULE
        )
        run = subprocess.run(
            _command() + ["-c", code],
            capture_output=True,
            text=True,
            timeout=1700,
            env=dict(os.environ, FISSION180_LIMITS_FILTER=cls.groups),
        )
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"limits check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), self.least, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"limits check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
