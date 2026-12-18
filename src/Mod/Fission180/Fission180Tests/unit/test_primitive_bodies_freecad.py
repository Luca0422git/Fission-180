# SPDX-License-Identifier: LGPL-2.1-or-later
"""Box, Cylinder, Sphere, Torus, Coil, Pipe and Gear act on every body in their way, like
Extrude's Objects To Cut (primitive_bodies.py), in real FreeCAD without a window: runs
Fission180Tests/headless/primitive_bodies_check.py. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CASES = 17  # every case of the check


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class PrimitiveBodies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import primitive_bodies_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran_and_passed(self):
        done = re.search(r"primitive bodies done (\d+) (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), CASES, self.output[-3000:])
        self.assertEqual(int(done.group(2)), 0, self.output[-3000:])
        self.assertEqual(re.findall(r"primitive bodies (.+): FAIL (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
