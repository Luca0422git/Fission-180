# SPDX-License-Identifier: LGPL-2.1-or-later
"""Asymmetric fillets where picked edges meet at corners (the verifier, 2026-12-16: 2 / 2 on a
box's 12 edges refused where Constant 2 builds, three picked edges at a corner refused, an
Asymmetric set meeting a Constant set refused, the AI guessing a missing distance2), in real
FreeCAD: runs Fission180Tests/headless/fillet_asymmetric_corners_check.py without a window
(distances read off the solids at every edge, tangency, volumes between the Constant rounds',
nothing outside the reach of the rounds, the corners' meeting points). Skipped when FreeCAD is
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
class FilletAsymmetricCorners(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import fillet_asymmetric_corners_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"fillet asymcorners done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 129, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"fillet asymcorners BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
