# SPDX-License-Identifier: LGPL-2.1-or-later
"""The live pictures dragged past what the part can take (fission180/live_stop.py), against
FreeCAD's exact solids: runs Fission180Tests/headless/live_stop_check.py in real FreeCAD without
a window. Luca, 2026-12-17: "When trying to fillet past its maximum, the live preview overshoots
and has strange geometry ... this happens to everything that goes past its limit." For every
case (his square prism's four top edges, a bar's two top edges, a cylinder's rim, Chamfer, Press
Pull, Shell, Extrude's taper, Draft) the picture shown past the limit now lies on the exact result
at the limit, stops within a hundredth of it, and never before a value the step builds; the
picture drawn before lay millimetres off it. Skipped when FreeCAD is not found (run_tests.sh
gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CASES = 16
NEAR = 0.02  # the stop's distance from the limit (mm or degrees: bisection to 0.01)
ON = 0.02  # mm: the picture shown past the limit off the exact result at the limit
# the pictures drawn before that lay inside the part, only turned inside out (the hole's wall
# and the cylinder's inner wall through their axes), or a value that is no limit (rounds at
# two bosses' feet overlap and build)
NOT_OUTSIDE = ("a hole's wall pulled in", "a cylinder's wall thicker", "two bosses' feet")


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class LivePicturesStopAtTheLimit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import live_stop_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")
        cls.cases = re.findall(
            r"live stop (.+?): limit (\S+) stop (\S+) raw (\S+) shown (\S+) short ([^\n(]+)",
            cls.output,
        )

    def test_every_case_ran(self):
        self.assertNotIn("live stop ERROR", self.output, self.output[-3000:])
        done = re.search(r"live stop done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), CASES)
        self.assertEqual(len(self.cases), CASES, self.output[-2000:])

    def test_the_picture_shown_lies_on_the_result_at_the_limit(self):
        bad = [(c[0], float(c[4])) for c in self.cases if float(c[4]) > ON]
        self.assertEqual(bad, [])

    def test_it_stops_at_the_limit(self):
        bad = []
        for label, limit, stop, _raw, _shown, _short in self.cases:
            limit, stop = abs(float(limit)), abs(float(stop))
            if not (limit - NEAR <= stop <= limit + NEAR):
                bad.append((label, limit, stop))
        self.assertEqual(bad, [])

    def test_never_before_a_value_the_step_builds(self):
        bad = [(c[0], c[5].strip()) for c in self.cases if c[5].strip() != "-"]
        self.assertEqual(bad, [])

    def test_the_picture_drawn_before_went_far_past_it(self):
        """The bug itself: the picture the dialogs drew past the limit lay millimetres
        outside the exact result (Luca's prism: 4.5 mm)."""
        bad = []
        for label, _limit, _stop, raw, _shown, _short in self.cases:
            if any(word in label for word in NOT_OUTSIDE):
                continue
            if float(raw) < 1.0:
                bad.append((label, float(raw)))
        self.assertEqual(bad, [])
        prism = [c for c in self.cases if "Luca's" in c[0]]
        self.assertEqual(len(prism), 1)
        self.assertGreater(float(prism[0][3]), 4.0)

    def test_the_draft_of_a_cylinder_stops_at_its_point(self):
        """Drafted past its point, a cylinder's exact draft was an hourglass of two cones
        meeting at a point (OpenCASCADE calls it valid); the picture stops at the point, and
        the step now builds only up to it (drafting.past_point: the step, the dialog's limit
        search and the picture agree)."""
        line = re.search(
            r"cylinder drawn in to a point[^:]*: limit (\S+) .*\(step builds to (\S+)\)",
            self.output,
        )
        self.assertIsNotNone(line, self.output[-2000:])
        point, step = float(line.group(1)), float(line.group(2))
        self.assertLess(abs(step - point), NEAR, (point, step))


if __name__ == "__main__":
    unittest.main()
