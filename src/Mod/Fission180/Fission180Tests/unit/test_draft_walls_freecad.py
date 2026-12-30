# SPDX-License-Identifier: LGPL-2.1-or-later
"""The draft of free-form walls gives the drafted part or refuses, never a part with a wall left standing, and what
stands on such a draft in a design saved earlier keeps its place: runs Fission180Tests/headless/draft_walls_check.py
and draft_opened_check.py in real FreeCAD without a window. Skipped when FreeCAD is not found (run_tests.sh gives its
command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

MODULE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class DraftWalls(unittest.TestCase):
    def _runs(self, check, says, least):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, check)
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        self.assertEqual(re.findall(r"%s BAD (.*)" % says, output), [], output[-3000:])
        done = re.search(r"%s done (\d+)" % says, output)
        self.assertIsNotNone(done, output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), least)

    def test_every_check_passes(self):
        self._runs("draft_walls_check", "draft walls", 30)

    def test_what_stands_on_it_in_a_design_saved_earlier(self):
        self._runs("draft_opened_check", "draft opened", 184)


if __name__ == "__main__":
    unittest.main()
