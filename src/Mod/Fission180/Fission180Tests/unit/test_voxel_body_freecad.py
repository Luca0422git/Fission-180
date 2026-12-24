# SPDX-License-Identifier: LGPL-2.1-or-later
"""From cubes back to a smooth body, a solid and a form, in real FreeCAD: runs
Fission180Tests/headless/voxel_body_check.py without a window. Skipped when FreeCAD is
not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))


LONG = os.environ.get("FISSION180_LONG") == "1"  # every body (over 20 minutes on GitHub), not the three that stand for the rest


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class VoxelBodies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import voxel_body_check as c; c.main()" % MODULE
        )
        env = dict(os.environ, LANG="C.UTF-8", LC_ALL="C.UTF-8")  # (texts)
        run = subprocess.run(
            _command() + ["-c", code], capture_output=True, text=True, timeout=3000, env=env
        )
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")
        for line in re.findall(r"^voxel (?:took|skipped|done) .*", cls.output, re.M):
            print(line, flush=True)  # (how long each took, and what was not run)

    def test_every_case_ran(self):
        done = re.search(r"voxel done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(len(re.findall(r"^voxel took ", self.output, re.M)), 12 if LONG else 3)
        self.assertGreaterEqual(int(done.group(1)), 120 if LONG else 40, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"voxel BAD (.*)", self.output), [])

    @unittest.skipUnless(LONG, "nine more bodies: FISSION180_LONG=1")
    def test_every_body_ran(self):
        self.assertNotIn("voxel skipped", self.output)


if __name__ == "__main__":
    unittest.main()
