# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH > Combine on big bodies (fission180/mesh_boolean_core.py through mesh.py _boolean), in
real FreeCAD: runs Fission180Tests/headless/mesh_big_combine_check.py in a FreeCAD process of
its own. Two crossing spheres of 10,224 faces each: Join / Cut / Intersect one watertight
body each, volume within 0.5 % of the spheres' (before: Join refused, Cut refused, Intersect
the whole sphere); two 20 mm boxes of 24,576 faces in all sharing a face: Join one
watertight body of 16,000 mm3 (before: refused); progress and Cancel; one body made of two
crossing spheres (before 2026-12-18's second round: both spheres kept whole) and a cube with a
facet of no area (before: the exact way stepped aside). Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 34


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class MeshBigCombine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import mesh_big_combine_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.code = run.returncode
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        started = re.findall(r"mesh big start (.*)", self.output)
        done = re.search(r"mesh big done (\d+)", self.output)
        self.assertIsNotNone(
            done,
            "FreeCAD stopped (exit %s) during: %s\n%s"
            % (self.code, started[-1] if started else "?", self.output[-2000:]),
        )
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"mesh big BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
