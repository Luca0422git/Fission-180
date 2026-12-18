# SPDX-License-Identifier: LGPL-2.1-or-later
"""Include 3D Geometry, second round, in real FreeCAD: a sketch edited from the timeline
includes (and the AI projects) only what exists at its place; one included curve deleted, ties
of 3D points kept or freed; Break Link turns included curves into the sketch's own 3D curves
(lines, exact circles and arcs, splines, a point); construction points and axes included and
following; 3D curves deleted one by one; saved and opened again. Runs
Fission180Tests/headless/sketch_include3d_edit_check.py without a window. Skipped when FreeCAD
is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class SketchInclude3DEdit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_include3d_edit_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"include3d-edit done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 40, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(
            re.findall(r"include3d-edit BAD (.*)", self.output), [], self.output[-3000:]
        )


if __name__ == "__main__":
    unittest.main()
