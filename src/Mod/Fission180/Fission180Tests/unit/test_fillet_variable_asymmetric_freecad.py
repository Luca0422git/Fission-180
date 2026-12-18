# SPDX-License-Identifier: LGPL-2.1-or-later
"""Variable radius on several edges of one set (Luca's bug 6: the three top edges of a triangular
prism, start 1, end 1, refused) and the Asymmetric fillet (bug 7: "Fusion just has 2
distances"), in real FreeCAD: runs Fission180Tests/headless/fillet_variable_asymmetric_check.py
without a window (radii and distances read off the solids, volumes against hand-worked values
and against OpenCASCADE's own constant fillet). Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class FilletVariableAsymmetric(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import fillet_variable_asymmetric_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"fillet varasym done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 75, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"fillet varasym BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
