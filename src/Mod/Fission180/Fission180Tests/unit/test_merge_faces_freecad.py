# SPDX-License-Identifier: LGPL-2.1-or-later
"""Faces merged after a boolean (fission180/merge_faces.py), in real FreeCAD: runs
Fission180Tests/headless/merge_faces_check.py without a window. FreeCAD's removeSplitter made a
sliver edge on the Tesla housing's inlet round (an edge off its face for OpenCASCADE's check of
booleans) and changed the part it was run on; every Fission merge goes through refined() now.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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


def _run():
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import merge_faces_check as c; c.main()" % MODULE
    )
    run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
    return (run.stdout + run.stderr).replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class MergeFaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outputs = [_run()]
        cls.output = cls.outputs[0]

    def test_every_case_ran(self):
        for output in self.outputs:
            done = re.search(r"merge faces done (\d+)", output)
            self.assertIsNotNone(done, output[-2000:])
            self.assertGreaterEqual(int(done.group(1)), 21, output[-2000:])

    def test_every_check_passed(self):
        for output in self.outputs:
            self.assertEqual(re.findall(r"merge faces BAD (.*)", output), [], output[-3000:])


if __name__ == "__main__":
    unittest.main()
