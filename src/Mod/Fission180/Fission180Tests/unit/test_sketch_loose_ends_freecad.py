# SPDX-License-Identifier: LGPL-2.1-or-later
"""The loose ends of the twin-line fixes (Luca, 2026-12-15), in real FreeCAD through the AI
tools' executor: the AI's sketch_trim trims as a click of Trim does (no redundant tie to a
twin, both twins cut), a new line along a line already there does not lie on top of it
(add_to_sketch, sketch_draw; sketch_used_up.merge), and the AI chamfer's angle is in degrees
(sketch and 3D). Runs Fission180Tests/headless/sketch_loose_ends_check.py without a window.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class SketchLooseEnds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_loose_ends_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"loose ends done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 100, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"loose ends BAD (.*)", self.output), [], self.output[-3000:])


if __name__ == "__main__":
    unittest.main()
