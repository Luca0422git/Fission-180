# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bodies a Combine used up are gone from the design, as in Fusion, in real FreeCAD
(fission180/bodies.py unlisted, present_bodies, solid_bodies, keep_hidden, named; show_all.py;
known issue "Combine leaves the bodies it used up in the browser, hidden"): runs
Fission180Tests/headless/combine_used_up_check.py without a window. Skipped when FreeCAD is
not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 77  # every check of the six cases (a raised case prints one BAD instead)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class CombineUsedUp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import combine_used_up_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"used up check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"used up check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
