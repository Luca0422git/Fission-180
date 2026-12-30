# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which bodies a new solid reaches into, told from triangles, is what OpenCASCADE says, with hardly a boolean
(reach_look.py, extrude_bodies.Way), in real FreeCAD: runs Fission180Tests/headless/reach_look_check.py without a
window. Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class ReachLook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import reach_look_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output, cls.code = (run.stdout + run.stderr).replace("\r", "\n"), run.returncode

    def test_every_case_ran(self):
        done = re.search(r"reach check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 340, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"reach check BAD (.*)", self.output), [])
        self.assertIn(", 0 failed", self.output)
        self.assertEqual(self.code, 0)


if __name__ == "__main__":
    unittest.main()
