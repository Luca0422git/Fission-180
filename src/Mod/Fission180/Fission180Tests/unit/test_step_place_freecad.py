# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step's solid is where it was made, in a part that was moved and turned, in real FreeCAD.
Runs Fission180Tests/headless/step_place_check.py (what it checks is written there)
without a window. Skipped when FreeCAD is not found (FISSION180_FC_CMD)."""

import glob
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


class EveryStep(unittest.TestCase):
    def test_no_step_drops_a_place(self):
        """A step gives its result by bodies.set_shape (or to_local, baked), and takes the shape before it by
        bodies.shape_before (or baked)."""
        bare = re.compile(
            r"obj\.Shape = result\.Solids\[0\]"
            r"|base\.Shape\.copy\(\)\n\s+\w+\.Placement = App\.Placement\(\)"
        )
        found = []
        for path in sorted(glob.glob(os.path.join(MODULE, "fission180", "*.py"))):
            with open(path, encoding="utf-8") as f:
                found += ["%s: %s" % (os.path.basename(path), one) for one in bare.findall(f.read())]
        self.assertEqual(found, [])


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class StepPlace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import step_place_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"step place done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 113, self.output[-2000:])

    def test_all_good(self):
        bad = re.findall(r"step place BAD .*", self.output)
        self.assertEqual(bad, [], "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
