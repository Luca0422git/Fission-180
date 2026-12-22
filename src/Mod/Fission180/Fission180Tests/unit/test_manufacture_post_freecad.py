# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs headless/manufacture_post_check.py in FreeCAD (FISSION180_FC_CMD): the programs of Grbl,
LinuxCNC, Mach3 / Mach4 and Marlin read line by line."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))


def _command():
    return shlex.split(os.environ.get("FISSION180_FC_CMD", ""))


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class PostedInFreeCAD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import manufacture_post_check as c; "
            "c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"post check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 145, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"post check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
