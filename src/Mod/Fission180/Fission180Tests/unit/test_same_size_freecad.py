# SPDX-License-Identifier: LGPL-2.1-or-later
"""Study results, toolpaths, linked parts and drawings see a change that keeps a part's size: runs
Fission180Tests/headless/same_size_check.py in real FreeCAD without a window. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

MODULE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SameSize(unittest.TestCase):
    def test_every_check_passes(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import same_size_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        self.assertEqual(re.findall(r"same size BAD (.*)", output), [])
        done = re.search(r"same size done (\d+)", output)
        self.assertIsNotNone(done, output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 140)


if __name__ == "__main__":
    unittest.main()
