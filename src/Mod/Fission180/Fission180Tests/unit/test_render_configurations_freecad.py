# SPDX-License-Identifier: LGPL-2.1-or-later
"""A picture of every configuration, measured in real FreeCAD with the real renderer (the scale, the
rows' own pictures, rows that fail, Stop, the design untouched, the AI tool): runs
Fission180Tests/headless/render_configurations_check.py without a window (some minutes). Skipped, in
words, when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD) or has no
renderer (FISSION180_RENDERER names a folder with one)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
LEAST = 100


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class RenderedConfigurations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import render_configurations_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=3600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")
        cls.skipped = re.search(r"render rows skipped: (.*)", cls.output)

    def setUp(self):  # (not in setUpClass: a class skipped there counts as "ran no test")
        if self.skipped:
            self.skipTest("the pictures were skipped: %s" % self.skipped.group(1))

    def test_every_check_ran(self):
        done = re.search(r"render rows done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), LEAST, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"(?:render rows|configurations matrix) BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
