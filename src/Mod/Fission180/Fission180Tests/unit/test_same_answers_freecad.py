# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work Fission 180 now skips or does once gives the answers it gave before, on real FreeCAD
shapes: runs Fission180Tests/headless/same_answers_check.py without a window (face looks found
with a box check first, the face count of a heavy part, the Derive list, isoparametric
lengths, snap indexes let go when a design closes). Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 40  # at least (one face count per object of the test design too)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SameAnswersInFreeCAD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import same_answers_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"same answers done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), CHECKS, self.output[-3000:])

    def test_every_check_passed(self):
        bad = re.findall(r"same answers BAD (.*)", self.output)
        self.assertEqual(bad, [])
        done = re.search(r"same answers done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertEqual(len(re.findall(r"same answers OK ", self.output)), int(done.group(1)))


if __name__ == "__main__":
    unittest.main()
