# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step goes on using another part where that stood, in real FreeCAD without a window: runs
Fission180Tests/headless/stood_check.py and expects every check to pass. Skipped when FreeCAD is not found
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
class StoodChecks(unittest.TestCase):
    def _run(self, parts, least):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import stood_check as c; c.main(*%r)" % (MODULE, parts.split())
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=1800)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"stood done (\d+)", output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), least, output[-3000:])
        self.assertNotIn("stood BAD", output)

    def test_steps_stay_when_parts_move(self):
        self._run("stays", 1256)

    def test_they_follow_what_stands_before_them(self):
        self._run("follows marker undo", 333)

    def test_the_dialog(self):
        self._run("button again edited went_off meanwhile", 603)

    def test_saved_and_copied(self):
        self._run("saved copies of_7_1_1 other_design deleted", 541)

    def test_copied_into_another_design(self):
        self._run("pasted_over", 156)

    def test_a_body_is_added_to_a_step(self):
        self._run("added", 708)


if __name__ == "__main__":
    unittest.main()
