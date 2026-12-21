# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Combine uses its tool bodies as they stand at its place in the timeline (a tool step
deleted: the step before; a body picked again replaces its frozen copy) and its booleans are
checked (a cut never adds material, a join keeps every body; tried again, else refused), in
real FreeCAD (AI report 2026-12-20, issues 3b, 8, 10, 11): runs
Fission180Tests/headless/combine_follow_check.py without a window. Skipped when FreeCAD is
not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 20  # every check of the three cases (a raised case prints one BAD instead)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class CombineFollow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import combine_follow_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"combine follow done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"combine follow BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
