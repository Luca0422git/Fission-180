# SPDX-License-Identifier: LGPL-2.1-or-later
"""Later steps keep their faces and edges when an earlier edit numbers them anew
(picks._renumbered), and Undo leaves a sketch alone it has nothing to do with (undo_fast): runs
Fission180Tests/headless/picks_renumbered_check.py, picks_by_number_check.py, copy_picks_reopened_check.py and
undo_sketch_check.py (undo_joint_check.py too) without a window.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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


def _run(check):
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, check)
    )
    run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
    return (run.stdout + run.stderr).replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Renumbered(unittest.TestCase):
    def check(self, module, word, at_least):
        output = _run(module)
        done = re.search(r"%s check done (\d+)" % word, output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertEqual(re.findall(r"%s check BAD (.*)" % word, output), [])
        self.assertGreaterEqual(int(done.group(1)), at_least, output[-2000:])

    def test_picks_stay_on_their_faces_and_edges(self):
        self.check("picks_renumbered_check", "picks", 1130)

    def test_no_step_goes_by_the_number_of_a_lost_pick(self):
        self.check("picks_by_number_check", "by number", 135)

    def test_a_step_on_a_copy_of_a_pattern_stays_there(self):
        self.check("copy_picks_reopened_check", "copy picks", 80)

    def test_undo_leaves_other_sketches_alone(self):
        self.check("undo_sketch_check", "undo", 8)

    def test_undo_with_a_joint_builds_nothing_again(self):
        self.check("undo_joint_check", "undo joint", 180)


if __name__ == "__main__":
    unittest.main()
