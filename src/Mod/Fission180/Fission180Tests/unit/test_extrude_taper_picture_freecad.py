# SPDX-License-Identifier: LGPL-2.1-or-later
"""The live picture of a tapered Extrude against the extrusion Extrude builds, in real FreeCAD
without a window (Fission180Tests/headless/extrude_taper_picture_check.py): Luca's circle at
+15.7, +27.1 and -15.7 degrees, up and down, a rectangle, Symmetric, Two Sides (a kink at
the profile's plane, or straight through), a start offset, a round and a square hole (their
loops widen with the outline), a corner that turns inward, a slot, two touching areas
tapered as one, thin walls (a circle's too: Fission 180's own taper shrank a hole's circle
until 2026-12-17), cuts into a box; and no picture where it cannot be exact (a half disc's
sharp corners at its arc, a taper past where the sides meet).

For every case the picture shows: its points on the solid's faces, its outline on the solid's
edges, its corner lines on the side faces, and the far end's rim on its far outline (within
the outline's chord). Before the fix the picture's far end was 10.9 mm off at Luca's +15.7.

Two rectangles that share a side, drawn in two sketches and picked together (whole, as a
design step's more_profiles does, or by their areas, as the dialog does), with a taper of
+5 or -5 degrees, One Side / Symmetric / Two Sides, Join, Cut, thin walls: built exactly
as the same two areas drawn in one sketch (volume, faces, nothing left over between the two
solids), and pictured the same. Picked whole, every one failed with "taper angle too steep"
until 2026-12-17. And every corner of a picture has its line along the side, once (one of an
area of one sketch had none, another two). A thin extrude whose taper leans two touching
areas' walls into each other has no picture (it drew lines inside the joined solid).

Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
TOL = 1e-4  # mm
LINE = re.compile(
    r"taper picture (.+?): fits (yes|no) want (yes|no) faces ([0-9.e+-]+) edges ([0-9.e+-]+) "
    r"rulings ([0-9.e+-]+) far ([0-9.e+-]+) sag ([0-9.e+-]+) over (\d+) points"
)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class TaperPictureOnTheExtrusion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import extrude_taper_picture_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")
        cls.found = LINE.findall(cls.output)

    def test_every_case_ran(self):
        self.assertNotIn("taper picture ERROR", self.output)
        done = re.search(r"taper picture done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 36 + 3 * 16)
        self.assertEqual(len(self.found), int(done.group(1)), self.output[-2000:])

    def test_two_sketches_build_as_one_sketch(self):
        """Two touching rectangles from two sketches, picked whole and by their areas, build
        what the same areas of one sketch build, and the picture is the one-sketch picture."""
        found = re.findall(
            r"taper picture two sketches (.+?): built (yes|no) volume ([0-9.e+-]+) one "
            r"([0-9.e+-]+) faces (\d+) one (\d+) apart ([0-9.e+-]+) picture ([0-9.e+-]+)",
            self.output,
        )
        self.assertEqual(len(found), 2 * 16, self.output[-2000:])
        bad = []
        for label, built, volume, one, faces, faces1, apart, picture in found:
            volume, one = float(volume), float(one)
            if (
                built != "yes"
                or abs(volume - one) > 1e-6 * one
                or faces != faces1
                or float(apart) > 1e-6 * one
                or float(picture) > TOL
            ):
                bad.append((label, built, volume, one, faces, faces1, apart, picture))
        self.assertEqual(bad, [])

    def test_every_corner_has_its_side_line_once(self):
        found = re.findall(
            r"taper picture corners (.+?): drawn (\d+) want (\d+) twice (\d+)", self.output
        )
        wanted = sum(1 for case in self.found if case[2] == "yes")
        self.assertEqual(len(found), wanted, self.output[-2000:])
        bad = [f for f in found if f[1] != f[2] or f[3] != "0"]
        self.assertEqual(bad, [])

    def test_a_picture_exactly_where_it_can_be_exact(self):
        wrong = [(label, fits, want) for label, fits, want, *_rest in self.found if fits != want]
        self.assertEqual(wrong, [])

    def test_the_picture_lies_on_the_extrusion(self):
        bad = []
        for label, fits, _want, faces, edges, rulings, far, sag, count in self.found:
            if fits != "yes":
                continue
            worst = {"faces": float(faces), "edges": float(edges), "rulings": float(rulings)}
            off = {k: v for k, v in worst.items() if v > TOL}
            # the rim against the outline's chords: as far as their sag (the far outline is
            # the profile's polyline moved, up to twice as long here)
            if float(far) > 2.5 * float(sag) + 1e-6:
                off["far"] = float(far)
            if off or int(count) == 0:
                bad.append((label, off, count))
        self.assertEqual(bad, [])

    def test_lucas_circle_widens_with_a_positive_taper(self):
        """Luca's circle (radius 10) over 19.41 mm: at +15.7 and +27.1 degrees the far end
        is 10 + 19.41 tan(taper) wide (his second picture), at -15.7 narrower; the picture
        and the extrusion both, against that number worked out by the check (not read from
        either)."""
        found = re.findall(
            r"taper picture radius (.+?): picture ([0-9.e+-]+) built ([0-9.e+-]+) "
            r"want ([0-9.e+-]+)",
            self.output,
        )
        self.assertEqual(len(found), 5, self.output[-2000:])
        for label, drawn, built, want in found:
            self.assertAlmostEqual(float(drawn), float(want), delta=TOL, msg=label)
            self.assertAlmostEqual(float(built), float(want), delta=TOL, msg=label)
        radii = {label: float(want) for label, _d, _b, want in found}
        self.assertGreater(radii["circle +15.7"], 15.4)
        self.assertLess(radii["circle -15.7"], 4.6)


if __name__ == "__main__":
    unittest.main()
