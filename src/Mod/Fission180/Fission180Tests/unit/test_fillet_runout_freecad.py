# SPDX-License-Identifier: LGPL-2.1-or-later
"""The book's round where the Tesla Turbine's inlet tube leaves its housing (0.25 in, on an
edge that ends on the tube's end face), built every time, in real FreeCAD: runs
Fission180Tests/headless/fillet_runout_check.py without a window, twice (two fresh runs of
FreeCAD must build the same solid). OpenCASCADE's one run gave up on it, and Fission 180
refused it (known issue "A few of the book's rounds cannot be built"). Skipped when FreeCAD is
not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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


def _run():
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import fillet_runout_check as c; c.main()" % MODULE
    )
    run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
    return (run.stdout + run.stderr).replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class FilletRunOut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outputs = [_run(), _run()]
        cls.output = cls.outputs[0]

    def test_every_case_ran(self):
        for output in self.outputs:
            done = re.search(r"fillet runout done (\d+)", output)
            self.assertIsNotNone(done, output[-2000:])
            self.assertGreaterEqual(int(done.group(1)), 26, output[-2000:])

    def test_every_check_passed(self):
        for output in self.outputs:
            self.assertEqual(re.findall(r"fillet runout BAD (.*)", output), [], output[-3000:])

    def test_two_runs_build_the_same_solid(self):
        numbers = [
            dict(re.findall(r"fillet runout volume (\w+) ([-\d.]+)", output))
            for output in self.outputs
        ]
        self.assertEqual(sorted(numbers[0]), ["fresh", "reopened"], self.output[-2000:])
        self.assertEqual(numbers[0], numbers[1])


if __name__ == "__main__":
    unittest.main()
