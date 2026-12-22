# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI app building assemblies and drawings, in real FreeCAD without a window: runs
Fission180Tests/headless/ai_assembly_check.py (nuts in moving parts, joint limits, mirrored
fingers, picks on turned parts, part sheets with their sizes). Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 52  # every check of the cases (a raised case prints one BAD instead)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class AiAssembly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import ai_assembly_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"ai assembly done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"ai assembly BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
