# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy (bodies, copies, captured moves of components) and patterns of components follow
a parameter, in real FreeCAD (fission180/move.py FORMULA_PROPS, component_pattern.follow_counts,
component_move.follow_formulas): runs Fission180Tests/headless/follow_parameters_check.py
without a window. Skipped when FreeCAD is not found (run_tests.sh gives its command in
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
class FollowParameters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import follow_parameters_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"follow params check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 30, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"follow params check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
