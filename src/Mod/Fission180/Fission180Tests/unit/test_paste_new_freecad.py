# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paste New makes a component that shares nothing with the first one, in real FreeCAD without a window:
runs Fission180Tests/headless/paste_new_check.py and expects every check to pass. Skipped when FreeCAD is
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


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class PasteNewChecks(unittest.TestCase):
    def test_every_check_passes(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import paste_new_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"paste new done (\d+)", output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), 19, output[-3000:])
        self.assertNotIn("paste new BAD", output)
