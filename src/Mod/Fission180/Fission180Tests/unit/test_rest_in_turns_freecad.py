# SPDX-License-Identifier: LGPL-2.1-or-later
"""What hangs on a dialog's step, computed a few steps at a time, comes out as in one recompute, in real FreeCAD: runs
Fission180Tests/headless/rest_in_turns_check.py without a window. Skipped when FreeCAD is not found (run_tests.sh gives
its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 108


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class RestInTurns(unittest.TestCase):
    def test_as_in_one_recompute(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import rest_in_turns_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"rest check done (\d+), (\d+) failed", output)
        self.assertIsNotNone(done, "ended before its last line: " + output[-2000:])
        self.assertEqual(re.findall(r"rest check BAD (.*)", output), [])
        self.assertEqual(int(done.group(1)), CHECKS, output[-2000:])


if __name__ == "__main__":
    unittest.main()
