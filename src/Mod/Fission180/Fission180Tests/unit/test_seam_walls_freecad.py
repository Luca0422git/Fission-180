# SPDX-License-Identifier: LGPL-2.1-or-later
"""A loft, a sweep or a tapered oval that a cut has opened across its seam comes out of Refine right, in real FreeCAD (core
patch #81): runs Fission180Tests/headless/seam_walls_check.py without a window. A program without that part of the patch,
the plain FreeCAD 1.1.4 too, is skipped and says so. Skipped too when FreeCAD is not found (run_tests.sh gives its
command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 76


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SeamWalls(unittest.TestCase):
    def test_seam_walls(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import seam_walls_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"seam walls done (\d+), (\d+) failed", output)
        self.assertIsNotNone(done, "ended before its last line: " + output[-2000:])
        self.assertEqual(re.findall(r"seam walls BAD (.*)", output), [])
        if "seam walls SKIP" in output:
            self.skipTest("skipped: a program without this part of core patch #81")
        self.assertEqual(int(done.group(1)), CHECKS, output[-2000:])


if __name__ == "__main__":
    unittest.main()
