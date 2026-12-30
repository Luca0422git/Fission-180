# SPDX-License-Identifier: LGPL-2.1-or-later
"""Later steps keep the faces and edges they were built on when an early step changes, in
real FreeCAD without a window (Fission180Tests/headless/lost_references_check.py): a fillet
on a box's upright edges (the first sketch made wider, given a hole; the pad made taller), a
chamfer on that fillet's top edges, a sketch on a side face, a shell open at the top, a Press
Pull of a side, a sketch's projected edge (before 2026-12-18 it stayed frozen where the edge
was, silently; one not found for sure stays frozen and the timeline warns now); a hole taken
away under a fillet, or replaced by two either side of it, leaves the fillet red ("pick it
again") instead of moving it onto another hole; a memory saved before 2026-12-18 still works;
a joint's face is taken only when it is clearly the most alike, a moved hole's rim followed.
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


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class LostReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import lost_references_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        self.assertNotIn("lost refs ERROR", self.output)
        done = re.search(r"lost refs done (\d+) (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertEqual(int(done.group(1)), 17, self.output[-3000:])

    def test_every_case_passed(self):
        self.assertEqual(re.findall(r"lost refs (.*): FAIL", self.output), [], self.output[-4000:])

    def test_found_again_is_said(self):
        if "lost refs names last" in self.output:  # (core patch #54: nothing to find again)
            self.assertNotRegex(self.output, r": Edge\d+ of \w+ found again")
            return
        self.assertRegex(self.output, r"\[Fission 180\] Fillet: Edge\d+ of Pad found again")
        self.assertRegex(self.output, r"\[Fission 180\] OnFront: Edge\d+ of Pad found again")

    def test_not_found_for_sure_says_pick_it_again(self):
        self.assertRegex(
            self.output,
            r"Fillet: Edge\d+ of Pad not found again for sure \(gone: [^)]*\): pick it again",
        )
        self.assertRegex(
            self.output,
            r"Fillet: Edge\d+ of Pad not found again for sure \(not sure: [^)]*\): pick it again",
        )


if __name__ == "__main__":
    unittest.main()
