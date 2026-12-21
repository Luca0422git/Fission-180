# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch MODIFY bug hunt (2026-12-21) in real FreeCAD: Trim, Extend, Break, Fillet,
Chamfer, Mirror, patterns, Move/Copy, Scale, Project, Construction and Delete on awkward
geometry (the cases: Fission180Tests/headless/sketch_modify_hunt_check.py), without a window.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
MINIMUM = 100  # checks that must have run (raise it as cases are added)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SketchModifyHunt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sketch_modify_hunt_check as c; c.main()"
            % MODULE
        )
        env = dict(os.environ, FISSION180_AI_NAMES="off")
        run = subprocess.run(
            _command() + ["-c", code], capture_output=True, text=True, timeout=900, env=env
        )
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"sketch modify hunt done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), MINIMUM, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"sketch modify hunt BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
