# SPDX-License-Identifier: LGPL-2.1-or-later
"""The safety copies before an AI's call: runs Fission180Tests/headless/window_safe_check.py in
real FreeCAD without a window. Skipped when FreeCAD is not found (run_tests.sh gives its command
in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 16


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class WindowSafe(unittest.TestCase):
    def test_every_check_ran_and_passed(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import window_safe_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=300)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        self.assertEqual(re.findall(r"window safe BAD.*", output), [], output[-3000:])
        done = re.search(r"window safe done (\d+)", output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertEqual(int(done.group(1)), CHECKS, output[-3000:])
