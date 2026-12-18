# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which edges are seams Fusion draws no line for (fission180/seam_edges.py; known issue
"Seam lines"): round solids, the Saturn V's two half cones, real edges kept (fillets, a
Fillet on a cylinder's top circle), Split Face lines kept, Project of a round face without
its seam, Coin's picking of the shrunk lines, in real FreeCAD: runs
Fission180Tests/headless/seam_edges_check.py without a window. Skipped when FreeCAD is not
found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 27  # (every "seam edges ok|BAD" line seam_edges_check.py prints when nothing breaks)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SeamEdges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import seam_edges_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"seam edges done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"seam edges BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
