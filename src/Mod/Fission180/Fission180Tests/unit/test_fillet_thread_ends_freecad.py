# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets and chamfers at both ends of a modeled thread (the steps between the thread and the
blend built again on the part under the thread: fission180/fillet_robust._blank_with_blends),
and refusals that say when no size fits, in real FreeCAD: runs
Fission180Tests/headless/fillet_thread_ends_check.py without a window. The independent
verifier, 2026-12-16: a 10 mm thread chamfered at its top could not be rounded at its bottom at
any size, and the refusal said "use a smaller size". Skipped when FreeCAD is not found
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
class FilletThreadEnds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import fillet_thread_ends_check as c; c.main()" % MODULE
        )
        run = subprocess.run(
            _command() + ["-c", code], capture_output=True, text=True, timeout=1200
        )
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"fillet thread ends done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 30, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"fillet thread ends BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
