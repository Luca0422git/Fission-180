# SPDX-License-Identifier: LGPL-2.1-or-later
"""Later steps keep their edges and faces after sixty big edits of an early step: runs
Fission180Tests/headless/edits_kept_check.py without a window, in three parts side by side.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
PARTS = 3
CASES = 63


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class EditsKept(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import edits_kept_check as c; c.main()" % MODULE
        )
        runs = [
            subprocess.Popen(
                _command() + ["-c", code],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                env=dict(os.environ, FISSION180_EDITS_PART="%d/%d" % (part, PARTS)),
            )
            for part in range(1, PARTS + 1)
        ]
        cls.output = "\n".join(run.communicate(timeout=900)[0].replace("\r", "\n") for run in runs)

    def test_every_case_ran(self):
        done = [int(n) for n in re.findall(r"edits kept done (\d+)", self.output)]
        self.assertEqual((len(done), sum(done)), (PARTS, CASES), self.output[-3000:])

    def test_nothing_was_lost(self):
        self.assertEqual(re.findall(r"edits kept BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
