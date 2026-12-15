# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line's own horizontal / vertical dimension (DistanceX / DistanceY of the line itself)
through the sketch Fillet and Chamfer, in real FreeCAD through the AI tools' executor: FreeCAD's
fillet rewrote it the other way round when the cut corner was the line's start, and the solver
turned the shape over (2026-12-15: a rectangle's right side went to y = -20). Rectangles drawn
both ways round, every corner, fillet and chamfer, used-up sides, a line and an arc, and Trim's
cut back, Offset and Extend. Runs Fission180Tests/headless/sketch_dimension_flip_check.py without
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
class SketchDimensionFlip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_dimension_flip_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"dimension flip done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 400, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(
            re.findall(r"dimension flip BAD (.*)", self.output), [], self.output[-3000:]
        )


if __name__ == "__main__":
    unittest.main()
