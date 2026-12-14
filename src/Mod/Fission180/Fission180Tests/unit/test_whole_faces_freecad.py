# SPDX-License-Identifier: LGPL-2.1-or-later
"""A whole sketch's faces are kept per sketch shape and handed out as copies (fission180/
extrude.py _whole_sketch_faces, E6-07): the same faces as made fresh, new ones when the
sketch changes, in real FreeCAD: runs Fission180Tests/headless/whole_faces_check.py without
a window. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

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
class WholeFaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import whole_faces_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"whole faces done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 10, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"whole faces BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
