# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI selectors' "on_faces" / "not_on_faces" (fission180/ai/ops/selectors.py) pick the same
edges as comparing every edge with every face edge (isSame), in real FreeCAD without a window:
runs Fission180Tests/headless/selectors_check.py. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD). Without FreeCAD: the edge-number look-up
itself, with stand-in shapes."""

import os
import re
import shlex
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, MODULE)

from fission180.ai.ops import selectors  # noqa: E402


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


class _Edge:
    def __init__(self, key):
        self.key = key


class _Shape:
    """Edges 1..n; findSubShape answers like FreeCAD's: ("Edge", number) or (None, 0)."""

    def __init__(self, keys):
        self.Edges = [_Edge(k) for k in keys]

    def findSubShape(self, edge):
        for i, e in enumerate(self.Edges, start=1):
            if e.key == edge.key:
                return ("Edge", i)
        return (None, 0)


class EdgeNumbers(unittest.TestCase):
    def test_found_missing_and_repeated_edges(self):
        shape = _Shape("abcde")
        edges = [_Edge("b"), _Edge("e"), _Edge("b"), _Edge("zz")]
        self.assertEqual(selectors._edge_numbers(shape, edges), {2, 5})
        self.assertEqual(selectors._edge_numbers(shape, []), set())


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SameEdgesAsIsSame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import selectors_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"selectors check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), 9, self.output[-2000:])
        self.assertEqual(len(re.findall(r"selectors check OK ", self.output)), 9, self.output[-2000:])

    def test_no_case_differs(self):
        self.assertEqual(re.findall(r"selectors check BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
