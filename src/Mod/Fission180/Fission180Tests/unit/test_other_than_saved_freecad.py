# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step that comes out other than it was saved says so, in real FreeCAD without a window: runs
Fission180Tests/headless/other_than_saved_check.py and expects every check to pass. Skipped when FreeCAD is not found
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
class OtherThanSavedChecks(unittest.TestCase):
    def test_every_kind_of_step(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import other_than_saved_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=1800)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done, said = re.search(r"other done (\d+)", output), re.search(r"other said (\d+)", output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), 574, output[-3000:])
        self.assertGreaterEqual(int(said.group(1)), 39, output[-3000:])  # (kinds of steps that had something to say)
        self.assertNotIn("other BAD", output)


if __name__ == "__main__":
    unittest.main()
