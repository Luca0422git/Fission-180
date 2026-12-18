# SPDX-License-Identifier: LGPL-2.1-or-later
"""The slow steps of known-issues.md, in real FreeCAD (Fission180Tests/headless/
slow_steps_check.py without a window): a decal on a face with 400 holes (five minutes before:
the face's surface read for each of 54,000 corners) and the book's 25 times knurl (the same
solid with the kernel's oriented boxes; what FreeCAD's Mirror removed worked out once).
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class SlowSteps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import slow_steps_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"slow steps check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 30, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"slow steps check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
