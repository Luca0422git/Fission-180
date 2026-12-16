# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch Fillet of corners whose radius uses sides up, in real FreeCAD through the AI tools'
executor and the Fillet tool's own way (2026-12-16, the independent verifier): R2 on Luca's 4 mm
tab drives and the dimensions it makes redundant become references (the AI refused it as
"conflicting", the tool left the radius redundant); a used-up side with no Horizontal / Vertical
(an AI polyline or polygon) goes instead of staying as a construction leg, and one that must stay
says why. Runs Fission180Tests/headless/sketch_fillet_tab_check.py without a window. Skipped when
FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class SketchFilletTab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_fillet_tab_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"fillet tab done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 340, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"fillet tab BAD (.*)", self.output), [], self.output[-3000:])


if __name__ == "__main__":
    unittest.main()
