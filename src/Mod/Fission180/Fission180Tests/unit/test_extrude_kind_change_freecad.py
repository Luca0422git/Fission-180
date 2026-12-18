# SPDX-License-Identifier: LGPL-2.1-or-later
"""An extrude edited into another kind while later steps use its faces (a taper on a profile
with a hole, a Join made a Cut), in real FreeCAD without a window
(Fission180Tests/headless/extrude_kind_change_check.py): the edit is made, a sketch on its top,
a fillet on its edge and a hole on its face follow onto the new extrude, a face that is gone
leaves its step red, all in one undo step. Until 2026-12-18 the edit was refused ("Make a new
extrude instead"). Skipped when FreeCAD is not found (run_tests.sh gives its command in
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
class ExtrudeKindChange(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import extrude_kind_change_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"kind change done (\d+) (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), 16, self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"kind change (\w+: FAIL .*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
