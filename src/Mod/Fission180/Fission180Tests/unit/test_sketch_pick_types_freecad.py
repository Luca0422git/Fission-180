# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch pick tools find the same curves with the curve types and polylines kept in
their snapping lists (efficiency sweep S13-01, S13-05: every mouse move copied the whole
sketch once per curve): runs Fission180Tests/headless/sketch_pick_types_check.py in real
FreeCAD without a window. Skipped when FreeCAD is not found (run_tests.sh gives its command
in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 14  # 7 per sketch, two sketches


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SketchPickTypes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_pick_types_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"pick types done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-2000:])

    def test_same_answers(self):
        self.assertEqual(re.findall(r"pick types BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
