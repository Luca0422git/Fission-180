# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tools' steps on the Front plane (step rules 6) build what the matching dialog
builds: Extrude, sketch and plane offsets, Box, Cylinder, Coil, Gear, Rib, the plastic
tools' sketch; without rules they build as before (fission180/ai/ops/step_rules.py). Runs
Fission180Tests/headless/ai_front_plane_check.py in real FreeCAD without a window. Skipped
when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class AiFrontPlaneMatchesDialogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import ai_front_plane_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"front ai done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 30, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"front ai BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
