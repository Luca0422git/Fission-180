# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI app building sheet metal and plastic parts, in real FreeCAD without a window: runs
Fission180Tests/headless/ai_sheet_plastic_check.py (webs and ribs up to drafted walls, countersinks
and recesses in flat patterns and their DXF, bend radius edits, hems, lips by rim, snap fits
clear of the wall, plastic rules per component, what the answers say). Skipped when FreeCAD
is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 56  # every check of the cases (a raised case prints one BAD instead)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class AiSheetPlastic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import ai_sheet_plastic_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"ai sheet plastic check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"ai sheet plastic check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
