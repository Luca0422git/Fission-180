# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch Chamfer of a line and an arc joined at both ends (a "D") cuts the corner asked for,
in real FreeCAD: by the AI (2026-12-15: it cut the other one) and by the Chamfer tool's clicks
(2026-12-16: a click on the bottom corner cut the top one, a click on the second corner dropped
the first; both corners in either order, each type, exactly, one undo step each), and both in one
AI call. Runs Fission180Tests/headless/sketch_chamfer_d_check.py without a window. Skipped when
FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class SketchChamferD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_chamfer_d_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"chamfer d done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 360, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"chamfer d BAD (.*)", self.output), [], self.output[-3000:])


if __name__ == "__main__":
    unittest.main()
