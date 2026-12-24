# SPDX-License-Identifier: LGPL-2.1-or-later
"""The second version of the RENDER workspace measured in real FreeCAD with the real renderer (the picture
that gets finer, relief, lamps, surroundings, focus, turntable): runs
Fission180Tests/headless/render2_check.py without a window (some minutes). Skipped, in words, when
FreeCAD is not found or has no renderer, as test_render_freecad.py."""

import os
import re
import subprocess
import unittest

from Fission180Tests.unit import test_render_freecad as first

ALONE = True  # the time said before a turntable is compared with the time it took: 46 s and 125 s beside others
CHECKS = {"live": 16, "relief": 8, "lamps": 10, "around": 12, "focus": 10, "turntable": 14, "cut": 7, "rough_use": 5}


@unittest.skipUnless(first._command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SecondVersion(unittest.TestCase):
    def test_every_check(self):
        """Each part in a FreeCAD of its own: what fails says which."""
        for part, count in CHECKS.items():
            with self.subTest(part=part):
                code = (
                    "import sys; sys.path.insert(0, %r); "
                    "from Fission180Tests.headless import render2_check as c; c.main([%r])" % (first.MODULE, part)
                )
                run = subprocess.run(
                    first._command() + ["-c", code], capture_output=True, text=True, timeout=1800,
                    env=dict(os.environ, FISSION180_RENDER_CHECKS=""),
                )  # fmt: skip
                output = (run.stdout + run.stderr).replace("\r", "\n")
                skipped = re.search(r"render check skipped: (.*)", output)
                if skipped:
                    self.skipTest("the pictures were skipped: %s" % skipped.group(1))
                done = re.search(r"render check done (\d+)", output)
                self.assertIsNotNone(done, output[-2000:])
                self.assertEqual(re.findall(r"render check BAD (.*)", output), [])
                self.assertGreaterEqual(int(done.group(1)), count - 1)  # (one needs ffmpeg)


if __name__ == "__main__":
    unittest.main()
