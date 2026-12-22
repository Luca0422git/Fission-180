# SPDX-License-Identifier: LGPL-2.1-or-later
"""What misled the readers of the blind rounds, in real FreeCAD without a window: runs
Fission180Tests/headless/ai_blind_check.py. Skipped when FreeCAD is not found (run_tests.sh gives
its command in FISSION180_FC_CMD)."""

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
class AiBlind(unittest.TestCase):
    def test_every_check_passed(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import ai_blind_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        self.assertEqual(re.findall(r"ai blind check BAD (.*)", output), [])
        self.assertIsNotNone(re.search(r"ai blind check done \d+", output), output[-2000:])


if __name__ == "__main__":
    unittest.main()
