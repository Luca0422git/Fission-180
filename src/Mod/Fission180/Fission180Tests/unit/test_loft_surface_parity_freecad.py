# SPDX-License-Identifier: LGPL-2.1-or-later
"""The loft and surface options of 2026-12-22 (rails, closed lofts, start points, Patch's
Tangency Weight, tapers from slanted and curved starts, All): runs
Fission180Tests/headless/loft_surface_parity_check.py in real FreeCAD without a window. Skipped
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
class LoftSurfaceParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import loft_surface_parity_check as c; "
            "c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"loft surface parity done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        ran = len(re.findall(r"loft surface parity (?:OK|BAD) ", self.output))
        self.assertEqual(int(done.group(1)), ran)
        self.assertGreater(ran, 130)

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"loft surface parity BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
