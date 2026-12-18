# SPDX-License-Identifier: LGPL-2.1-or-later
"""A plastic rule in inches drives every PLASTIC tool in millimetres (Shell, thin Extrude,
Rib / Web, Boss, Rest, Snap Fit, Lip, Rule Fillet): runs
Fission180Tests/headless/plastic_inch_rules_check.py in real FreeCAD without a window. Skipped
when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 19


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class InchRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import plastic_inch_rules_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"inch rules done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"inch rules BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
