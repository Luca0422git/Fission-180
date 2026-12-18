# SPDX-License-Identifier: LGPL-2.1-or-later
"""Revolve, Sweep, Loft, Coil, Pipe, Box, Cylinder, Sphere, Torus and Gear pushed into
ANOTHER body propose Cut and act on that body (extrude_bodies.auto_into, coil.auto_into,
primitives.work_body), a new Gear on the Front plane grows to +Y (gear.thickness_sign), and
the AI's steps stay in the component they work in (step rules 4), in real FreeCAD: runs
Fission180Tests/headless/auto_operation_check.py without a window.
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
class AutoOperationIntoOtherBodies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import auto_operation_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"auto check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 82, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"auto check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
