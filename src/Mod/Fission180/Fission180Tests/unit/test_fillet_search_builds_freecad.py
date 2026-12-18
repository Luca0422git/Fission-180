# SPDX-License-Identifier: LGPL-2.1-or-later
"""How many OpenCASCADE builds the Fillet dialog's previews and its searches for the largest
size that fits take on the Tesla Turbine's housing (the round where its inlet tube leaves it),
counted, in real FreeCAD: runs Fission180Tests/headless/fillet_search_builds_check.py without a
window. The search past a known limit (a number typed past the size refused then) refused nine
sizes there, at up to 5 s each: the preview took twice as long, and CI's 30 s wait ran out
(replay_13_tesla_turbine, run 49790461439); since the round there is built
(fission180/fillet_runout.py), the sizes the replay takes build in two runs each, and a search
from a size too big is counted instead. Skipped when FreeCAD is not found (run_tests.sh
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
class FilletSearchBuilds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import fillet_search_builds_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"fillet search builds done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 14, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"fillet search builds BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
