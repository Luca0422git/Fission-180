# SPDX-License-Identifier: LGPL-2.1-or-later
"""The mesh import report counts the same open and non-manifold edges when FreeCAD's own
checks (isSolid, hasNonManifolds) let it skip the Python count (efficiency sweep S05-07):
runs Fission180Tests/headless/mesh_open_edges_check.py in real FreeCAD without a window.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CASES = 19


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class MeshOpenEdges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import mesh_open_edges_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"open edges done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CASES, self.output[-2000:])

    def test_same_counts(self):
        self.assertEqual(re.findall(r"open edges BAD (.*)", self.output), [])

    def test_both_ways_were_taken(self):
        """Closed meshes skip the count, open and non-manifold ones still count."""
        quick = re.findall(r"open edges ok (.*): .* quick (True|False)", self.output)
        self.assertIn("True", [q for _name, q in quick], self.output[-2000:])
        self.assertIn("False", [q for _name, q in quick], self.output[-2000:])


if __name__ == "__main__":
    unittest.main()
