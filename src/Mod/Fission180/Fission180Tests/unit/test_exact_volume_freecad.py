# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exact volumes, areas, middles and moments (volume_exact, mass_exact, boolean_guard) in real FreeCAD: runs
Fission180Tests/headless/exact_volume_check.py and long_volume_check.py (springs and hoses) without a window. Skipped when FreeCAD is not found (run_tests.sh
gives its command in FISSION180_FC_CMD)."""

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
class ExactVolume(unittest.TestCase):
    check, words, least = "exact_volume_check", "exact volume", 52

    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, cls.check)
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(self.words + r" done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), self.least, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(self.words + r" BAD (.*)", self.output), [])


class LongVolume(ExactVolume):
    check, words, least = "long_volume_check", "long volume", 159


if __name__ == "__main__":
    unittest.main()
