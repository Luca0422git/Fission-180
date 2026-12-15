# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets and chamfers that run off the face next to their edge, cut flush by the face they
run into (fission180/fillet_robust._overhang, fillet_section.extension / overhang), in real
FreeCAD: runs Fission180Tests/headless/fillet_overhang_check.py without a window. Luca,
2026-12-15 (bug 5): rounds on the foot of a prism standing on a cylinder's top, wider than the
2 mm ledge, are built by Fusion cut flush by the cylinder's wall; Fission 180 refused anything
above 1.97 mm. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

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
class FilletOverhang(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import fillet_overhang_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"fillet overhang done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 120, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"fillet overhang BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
