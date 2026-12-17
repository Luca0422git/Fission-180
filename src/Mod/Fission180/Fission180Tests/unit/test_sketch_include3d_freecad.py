# SPDX-License-Identifier: LGPL-2.1-or-later
"""Include 3D Geometry keeps edges, corners and faces at their place in space (Fusion), not
flattened onto the sketch plane, in real FreeCAD: the included curves sit exactly where their
source edges are (in a moved and turned component too), follow when the part changes, a 3D
line tied to two included points follows them, what lies in the sketch plane still comes in
as the sketch's own reference curves, the AI tool (include_3d) does the same, and the file
saves and opens again (an older design opens as it was). Runs
Fission180Tests/headless/sketch_include3d_check.py without a window. Skipped when FreeCAD is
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
class SketchInclude3D(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_include3d_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"include3d done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 50, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"include3d BAD (.*)", self.output), [], self.output[-3000:])


if __name__ == "__main__":
    unittest.main()
