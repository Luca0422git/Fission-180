# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch Fillet of a line and an arc, in real FreeCAD through the AI tools' executor and the
Fillet tool's own build (2026-12-15): the line's own dimension and the dimensions to the corner
are kept, measured from the old corner point (FreeCAD's fillet of a line and an arc dropped
them), and the corner is where the curves are joined, not the line's other crossing with the
arc's circle (the AI's fillet sized it there and refused it). Curves joined at both ends (a D,
a crescent, a lens) are rounded at either corner, and a clockwise arc is filleted
(2026-12-16). Runs
Fission180Tests/headless/sketch_arc_fillet_check.py without a window. Skipped when FreeCAD is not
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
class SketchArcFillet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_arc_fillet_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"arc fillet done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 700, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"arc fillet BAD (.*)", self.output), [], self.output[-3000:])


if __name__ == "__main__":
    unittest.main()
