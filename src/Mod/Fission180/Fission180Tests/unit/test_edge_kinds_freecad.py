# SPDX-License-Identifier: LGPL-2.1-or-later
"""Edges FreeCAD has no curve type for (a degenerated pole, an edge with no 3D curve) never
stop query_geometry, a selector, a fillet, Measure or the fillet's Tangent Chain (fission180/
edge_kind.py; Luca's Body1, 2026-12-15: "undefined curve type"), in real FreeCAD: runs
Fission180Tests/headless/edge_kinds_check.py without a window. Skipped when FreeCAD is not
found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = 51  # (every "edge kinds ok|BAD" line edge_kinds_check.py prints when nothing breaks)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class EdgesWithoutCurveType(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import edge_kinds_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_ran(self):
        done = re.search(r"edge kinds done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertEqual(int(done.group(1)), CHECKS, self.output[-3000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"edge kinds BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
