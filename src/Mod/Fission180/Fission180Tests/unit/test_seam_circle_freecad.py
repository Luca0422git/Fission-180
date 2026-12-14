# SPDX-License-Identifier: LGPL-2.1-or-later
"""move.seam_circle from the shape's map of what touches what (S08-06) gives the same answer
as before on every vertex of plates with holes and fillets, seams, poles and apexes, in real
FreeCAD: runs Fission180Tests/headless/seam_circle_check.py without a window. Skipped when
FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class SeamCircle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import seam_circle_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_vertex_was_tried(self):
        done = re.search(r"seam circle done (\d+) (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 120, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(2)), 60, self.output[-2000:])  # lone circle vertices

    def test_same_answers_as_before(self):
        self.assertEqual(re.findall(r"seam circle BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
