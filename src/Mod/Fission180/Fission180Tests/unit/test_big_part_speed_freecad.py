# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work on parts of 1,000 faces and more, in real FreeCAD (Fission180Tests/headless/
big_part_speed_check.py without a window): Unstitch and Shell froze Fission 180 for minutes on a
plate of 1,700 faces, the Extrude dialog took 3 s for a sketch with 130 areas. The quick
answers are compared with the plain, slow way of finding them.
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
class BigParts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import big_part_speed_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"big part check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 1000, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"big part check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
