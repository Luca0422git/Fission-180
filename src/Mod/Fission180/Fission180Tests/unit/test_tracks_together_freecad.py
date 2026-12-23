# SPDX-License-Identifier: LGPL-2.1-or-later
"""What one track makes, taken up by another, in real FreeCAD: runs
Fission180Tests/headless/tracks_together_check.py without a window. Skipped when FreeCAD is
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
class TracksTogether(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import tracks_together_check as c; c.main()" % MODULE
        )
        env = dict(os.environ, LANG="C.UTF-8", LC_ALL="C.UTF-8")  # (texts)
        run = subprocess.run(
            _command() + ["-c", code], capture_output=True, text=True, timeout=1800, env=env
        )
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"together done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 22, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"together BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
