# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design Advice's thickness and knife-edge readings on a real moulded part, against values
worked out by hand, with the rule in mm and in inches (fission180/plastic_advice.py
measure_shape): runs Fission180Tests/headless/advice_readings_check.py in real FreeCAD without
a window. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 32  # 13 for each unit, 3 for each of two parts with even walls


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class AdviceReadings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import advice_readings_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"advice readings done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"advice readings BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
