# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert STEP's timeline (no imported shape as a step of its own) and a canvas on a face of a
body in a moved component (on the face as it stands in the design) (insert / export hunt,
2026-12-18). Runs Fission180Tests/headless/insert_export_check.py in real FreeCAD without a
window. Skipped when FreeCAD is not found (run_tests.sh gives its command in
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
class InsertedThingsStandWhereTheyBelong(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import insert_export_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_check_passes(self):
        done = re.search(r"insert check done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        bad = re.findall(r"insert check BAD (.+)", self.output)
        self.assertEqual(bad, [])
        self.assertGreaterEqual(int(done.group(1)), 16)


if __name__ == "__main__":
    unittest.main()
