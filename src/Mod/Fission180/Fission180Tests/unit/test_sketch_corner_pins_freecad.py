# SPDX-License-Identifier: LGPL-2.1-or-later
"""A corner tied to another point or curve (Coincident with the origin, PointOnObject on another
line, level with a point, mirrored about one) keeps that tie through the sketch Fillet and
Chamfer, in real FreeCAD (2026-12-16: a D pinned at its corner came loose, 2 more degrees of
freedom); a corner joined only through the origin is no longer refused; a Distance and angle
chamfer keeps its angle when the line's other end is cut. Runs
Fission180Tests/headless/sketch_corner_pins_check.py without a window. Skipped when FreeCAD is not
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
class SketchCornerPins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_corner_pins_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"corner pins done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 500, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"corner pins BAD (.*)", self.output), [], self.output[-3000:])


if __name__ == "__main__":
    unittest.main()
