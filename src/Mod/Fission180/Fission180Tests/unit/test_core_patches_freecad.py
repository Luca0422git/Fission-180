# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's changes in FreeCAD's compiled part (core patches #29 to #50): runs
Fission180Tests/headless/core_patches_check.py in a FreeCAD process of its own under a time limit
(without them two cases froze FreeCAD or ended it). On the plain FreeCAD 1.1.4, which has none of
them, the test is skipped and says so. Skipped too when FreeCAD is not found (run_tests.sh gives
its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import signal
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
LIMIT = 300
CHECKS = (121, 138)  # in a program without #53, and with it


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class CorePatches(unittest.TestCase):
    def test_core_patches(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import core_patches_check as c; c.main()" % MODULE
        )
        run = subprocess.Popen(
            _command() + ["-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,  # (the time limit ends the program the script starts too)
        )
        try:
            out, _ = run.communicate(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            out, _ = run.communicate()
        output = out.decode("utf-8", "replace").replace("\r", "\n")
        done = re.search(r"core patches done (\d+)", output)
        self.assertIsNotNone(done, "frozen or ended: " + output[-2000:])
        if "stock program" in output:
            self.skipTest("skipped: stock program")
        self.assertEqual(re.findall(r"core patches BAD (.*)", output), [])
        self.assertIn(int(done.group(1)), CHECKS, output[-2000:])


if __name__ == "__main__":
    unittest.main()
