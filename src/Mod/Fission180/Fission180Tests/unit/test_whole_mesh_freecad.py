# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exports and Tessellate have triangles on every face, also where OpenCASCADE's mesher leaves one out: runs
Fission180Tests/headless/whole_mesh_check.py in real FreeCAD without a window. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

MODULE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class WholeMesh(unittest.TestCase):
    def test_every_check_passes(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import whole_mesh_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        self.assertEqual(re.findall(r"whole mesh BAD (.*)", output), [], output[-3000:])
        done = re.search(r"whole mesh done (\d+)", output)
        self.assertIsNotNone(done, output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 49)


if __name__ == "__main__":
    unittest.main()
