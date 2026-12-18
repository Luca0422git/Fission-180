# SPDX-License-Identifier: LGPL-2.1-or-later
"""Splines in the sketch, round 3 of the sketch bug hunt (2026-12-18), in real FreeCAD: Extend
and Fillet of a spline (both refused it), its tangent handles kept through Trim, Extend, Break
and Fillet, a closed fit point spline smooth all round, the curvature comb. Runs
Fission180Tests/headless/sketch_spline_check.py without a window. Skipped when FreeCAD is not
found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class SketchSpline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_spline_check as c; c.main()" % MODULE
        )
        env = dict(os.environ, FISSION180_AI_NAMES="off")
        run = subprocess.run(
            _command() + ["-c", code], capture_output=True, text=True, timeout=900, env=env
        )
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"sketch spline check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 85, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"sketch spline check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
