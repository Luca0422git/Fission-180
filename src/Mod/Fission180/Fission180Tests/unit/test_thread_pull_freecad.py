# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull / Offset Face on the faces of a modeled thread, in real FreeCAD: runs
Fission180Tests/headless/thread_pull_check.py without a window. Before 2026-12-22 the pull of
the thread in a jar's lid ran for more than a quarter of an hour. Skipped when FreeCAD is not
found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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
class ThreadPull(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import thread_pull_check as c; c.main()" % MODULE
        )
        try:
            run = subprocess.run(
                _command() + ["-c", code], capture_output=True, text=True, timeout=1500
            )
            out = run.stdout + run.stderr
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or b"").decode("utf-8", "replace") + "\n(stopped after 25 minutes)"
        cls.output = out.replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"thread pull done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 400, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"thread pull BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
