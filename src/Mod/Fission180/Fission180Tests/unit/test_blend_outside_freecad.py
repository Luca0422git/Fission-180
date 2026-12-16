# SPDX-License-Identifier: LGPL-2.1-or-later
"""A fillet / chamfer result that leaves the room a blend of its edges has is refused
(fission180/fillet_robust.strays), in real FreeCAD: runs Fission180Tests/headless/
blend_outside_check.py without a window. The independent check of 2026-12-16: a plate 5 mm
thick, its front top edge rounded Variable from 10 down to 1 mm, was built (the round ran off
the front face and cut into the plate's bottom) and the search for the largest size that fits
offered 10; now it is refused and the search finds 5.00, as for the constant radius. Skipped
when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class BlendOutside(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import blend_outside_check as c; c.main()" % MODULE
        )
        env = dict(os.environ, FISSION180_AI_NAMES="off")
        run = subprocess.run(
            _command() + ["-c", code], capture_output=True, text=True, timeout=900, env=env
        )
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"blend outside done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 49, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"blend outside BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
