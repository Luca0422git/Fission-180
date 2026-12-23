# SPDX-License-Identifier: LGPL-2.1-or-later
"""A revolve's Join and Cut against answers from outside, in real FreeCAD: runs
Fission180Tests/headless/revolve_guard_check.py without a window. Skipped when FreeCAD is not found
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
class RevolveGuard(unittest.TestCase):
    def test_every_revolve_is_right(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import revolve_guard_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"revolve-guard done (\d+)", output)
        self.assertIsNotNone(done, output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 24, output[-2000:])
        self.assertEqual(re.findall(r"revolve-guard BAD (.*)", output), [])


if __name__ == "__main__":
    unittest.main()
