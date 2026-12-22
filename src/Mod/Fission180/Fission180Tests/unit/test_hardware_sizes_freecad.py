# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every size of the hardware library against its table: runs
Fission180Tests/headless/hardware_sizes_check.py in real FreeCAD without a window.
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
class HardwareSizes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import hardware_sizes_check as c; "
            "c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_size_was_built(self):
        done = re.search(r"hardware sizes done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreater(int(done.group(1)), 500)

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"hardware sizes BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
