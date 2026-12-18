# SPDX-License-Identifier: LGPL-2.1-or-later
"""What fillet_robust remembers about a part stays that part's (keyed by
fillet_robust._shape_token, not hashCode() alone), in real FreeCAD: runs
Fission180Tests/headless/fillet_robust_keys_check.py without a window. Skipped when FreeCAD is
not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
        "from Fission180Tests.headless import fillet_robust_keys_check as c; c.main()" % MODULE
    )
    run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
    return (run.stdout + run.stderr).replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class FilletRobustKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outputs = [_run()]
        cls.output = cls.outputs[0]

    def test_every_case_ran(self):
        for output in self.outputs:
            done = re.search(r"fillet keys done (\d+)", output)
            self.assertIsNotNone(done, output[-2000:])
            self.assertGreaterEqual(int(done.group(1)), 11, output[-2000:])

    def test_every_check_passed(self):
        for output in self.outputs:
            self.assertEqual(re.findall(r"fillet keys BAD (.*)", output), [], output[-3000:])


if __name__ == "__main__":
    unittest.main()
