# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat faces that OpenCASCADE made B-spline surfaces (a tapered extrude's walls, a loft's)
taken as flat by Create Sketch, Full Round, Press Pull, Draft, Mirror, Offset Plane / Plane at
Angle, Hole, Joint, Measure, Split and Emboss (fission180/flat_faces.py; Luca's tapered prism,
2026-12-18), in real FreeCAD: runs Fission180Tests/headless/flat_bspline_walls_check.py without
a window. Skipped when FreeCAD is not found (run_tests.sh gives its command in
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
class FlatBsplineWalls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import flat_bspline_walls_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"flat walls done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 24, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"flat walls BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
