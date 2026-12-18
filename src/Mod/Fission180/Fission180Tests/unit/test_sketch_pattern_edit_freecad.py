# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch pattern can be edited after OK, and copies of splines and ellipses follow their
original, in real FreeCAD (the known issue of 0.1.0-beta.4.5.0 and before: "A sketch pattern
cannot be edited after OK ... Copies of splines and ellipses are placed but not tied"): runs
Fission180Tests/headless/sketch_pattern_edit_check.py without a window. Skipped when FreeCAD
is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class PatternEdit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_pattern_edit_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"pattern edit check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 106, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"pattern edit check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
