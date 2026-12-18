# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSERT > Hardware on a screw (a nut or a washer onto it) and on a sketch point, and
Duplicate With Joints of a screw put in by Hardware, in real FreeCAD without a window: runs
Fission180Tests/headless/hardware_stack_check.py and expects every check to pass. Skipped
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
class HardwareStackChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import hardware_stack_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        path = os.path.join(MODULE, "Fission180Tests", "headless", "hardware_stack_check.py")
        with open(path, encoding="utf-8") as handle:
            wanted = len(re.findall(r"^def check_", handle.read(), re.M))
        done = re.search(r"hwstack done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertEqual(int(done.group(1)), wanted, self.output[-3000:])

    def test_every_check_passes(self):
        failed = re.findall(r"hwstack FAIL (.*)", self.output)
        self.assertEqual(failed, [])


if __name__ == "__main__":
    unittest.main()
