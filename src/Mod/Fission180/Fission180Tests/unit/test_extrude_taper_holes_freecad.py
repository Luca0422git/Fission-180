# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a taper moves an extruded profile's holes, in real FreeCAD without a window
(Fission180Tests/headless/extrude_taper_holes_check.py): Fusion's rule, every wall leaning away
from the material (a widening taper narrows the holes, a narrowing one widens them), for a
ring both ways, a square hole, Symmetric, Two Sides, a thin wall (its wall along the hole
leans into the hole), a cut into a block, To Object, a cut through All; a hole that closes
refused (also on the way to an object, or inside a block cut through), one that would close
only past the object or the block built; and an extrude made before
2026-12-17 (FreeCAD's Pad, Fission 180's own thin feature) that opens and edits unchanged,
a new one that keeps Fusion's rule after a save. Every number is worked out by the check
(frustums, prismatoids), not read from what was built. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
TOL = 1e-6  # relative


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class TaperedHoles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import extrude_taper_holes_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")
        cls.numbers = re.findall(
            r"taper holes (.+?): (.+?) got ([0-9.e+-]+) want ([0-9.e+-]+)", cls.output
        )
        cls.lines = re.findall(
            r"taper holes (.+?): (rule|edited rule|kind|refused|built)(.*)", cls.output
        )

    def _said(self, case, what):
        found = [rest.strip() for c, w, rest in self.lines if c == case and w == what]
        self.assertTrue(found, "%s: nothing said about %s\n%s" % (case, what, self.output[-3000:]))
        return found

    def test_every_case_ran(self):
        self.assertNotIn("taper holes ERROR", self.output)
        done = re.search(r"taper holes done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertEqual(int(done.group(1)), 16)
        self.assertEqual(len(self.numbers), 25, self.output[-3000:])

    def test_every_number_is_the_one_worked_out(self):
        bad = [
            (case, what, got, want)
            for case, what, got, want in self.numbers
            if abs(float(got) - float(want)) > TOL * max(1.0, abs(float(want)))
        ]
        self.assertEqual(bad, [])

    def test_a_widening_taper_narrows_the_hole(self):
        holes = {c: float(g) for c, w, g, _want in self.numbers if w == "the hole's far radius"}
        self.assertLess(holes["ring +10"], 4.0)
        self.assertGreater(holes["ring -10"], 4.0)

    def test_new_extrudes_with_holes_are_fission180s_own(self):
        # (FreeCAD's Pad tapers a hole with the outline)
        self.assertEqual(self._said("ring +10", "kind"), ["own feature"])
        self.assertEqual(self._said("ring -10", "kind"), ["own feature"])

    def test_a_hole_that_closes_is_refused_in_words_a_limit_search_takes(self):
        import sys

        sys.path.insert(0, MODULE)
        from fission180 import value_limits

        for case in (
            "ring +25 over 10: the hole closes",
            "ring +10 to a block 30 above: the hole closes",
            "ring +10 cut through All of a 30 mm block: the hole closes",
        ):
            said = self._said(case, "refused")[0]
            self.assertIn("closes a hole", said)
            self.assertTrue(value_limits.is_limit_error(said), said)

    def test_old_designs_keep_their_rule(self):
        self.assertEqual(self._said("old Pad, ring +10", "kind"), ["PartDesign::Pad"])
        self.assertEqual(self._said("old thin ring +7", "kind"), ["own feature"])
        for case in ("old Pad, ring +10", "old thin ring +7"):
            self.assertEqual(self._said(case, "rule"), ["legacy"])
            self.assertEqual(self._said(case, "edited rule"), ["legacy"])
        self.assertEqual(self._said("new ring +10", "rule"), ["fusion"])
        self.assertEqual(self._said("new ring +10", "edited rule"), ["fusion"])


if __name__ == "__main__":
    unittest.main()
