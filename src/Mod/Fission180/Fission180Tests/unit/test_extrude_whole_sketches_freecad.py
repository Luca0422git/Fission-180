# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whole sketches whose loops share a side, extruded together, in real FreeCAD without a
window (Fission180Tests/headless/extrude_whole_sketches_check.py): two sketches side by side
and an L of three, each loop its own sketch or all in one sketch, taken whole (as a design
step's more_profiles takes them): New Body, Join, Cut, Intersect, Symmetric, Two Sides, a
taper, a thin wall. Each builds exactly what the same areas of one sketch build (volume,
faces, nothing left between the two solids) and passes OpenCASCADE's full check. Several
sketches stay FreeCAD's Pad / Pocket (their binder keeps each sketch's lines: the input is
fixed, not the kind of extrude); only one sketch whose own loops share a side is built by
Fission 180's own extrude feature.

Before 2026-12-17 the Pad of two such sketches had 10 faces and was self-intersecting, the
Pocket cut nothing, Symmetric / Two Sides were invalid, and a taper or a thin wall failed.

A design saved before the fix (fixtures/extrude_whole_sketches_v1.FCStd, made at 1d2b2360e0)
opens and recomputes without an error and as it was saved (its Pad and Pocket keep their
old binder until the extrude is built again; its failed taper builds), and once each extrude
is built again it is right, also after saving and opening it again.

Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
LINE = re.compile(
    r"whole sketches (.+?) \[(.+?)\]: built (yes|no) kind (\S+) volume ([0-9.e+-]+) ref "
    r"([0-9.e+-]+) faces (\d+) ref (\d+) apart ([0-9.e+-]+) check (ok|fails)"
)
FILE = re.compile(
    r"whole sketches file (\S+) (\S+): volume ([0-9.e+-]+) faces (\d+) solids (\d+) "
    r"check (ok|fails) makeface (\S+)"
)
RIGHT = {"PadTwo": (2500.0, 6), "PocketTwo": (15000.0, 11), "TaperTwo": (2816.416010668, 6)}


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class WholeSketchesExtrudeAsTheirAreas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import extrude_whole_sketches_check as c; c.main()"
            % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")
        cls.found = LINE.findall(cls.output)
        cls.file = {(body, stage): rest for body, stage, *rest in FILE.findall(cls.output)}

    def test_every_case_ran(self):
        self.assertNotIn("whole sketches ERROR", self.output)
        done = re.search(r"whole sketches done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        self.assertEqual(int(done.group(1)), 2 * 8 * 2)
        self.assertEqual(len(self.found), int(done.group(1)), self.output[-2000:])

    def test_each_builds_what_the_areas_of_one_sketch_build(self):
        bad = []
        for label, pick, built, kind, volume, ref, faces, faces1, apart, check in self.found:
            ref = float(ref)
            if (
                built != "yes"
                or abs(float(volume) - ref) > 1e-6 * ref
                or faces != faces1
                or float(apart) > 1e-6 * ref
                or check != "ok"
            ):
                bad.append((label, pick, built, kind, volume, ref, faces, faces1, apart, check))
        self.assertEqual(bad, [])

    def test_several_sketches_stay_freecads_pad_and_pocket(self):
        """The input is fixed, not the kind of extrude: several sketches without a taper or
        a thin wall are FreeCAD's Pad / Pocket; only one sketch whose own loops share a side
        is Fission 180's own feature (PartDesign::FeaturePython)."""
        plain = {"new body", "join", "cut", "symmetric", "two sides"}
        kinds = {}
        for label, pick, _built, kind, *_rest in self.found:
            case = label.split(" ", 1)[1]
            if case in plain:
                kinds[(label, pick)] = kind
        self.assertEqual(len(kinds), 2 * 5 * 2, kinds)

        def want(label, pick):
            if pick == "one sketch":
                return "FeaturePython"
            return "Pocket" if label.endswith("cut") else "Pad"

        wrong = {key: kind for key, kind in kinds.items() if kind != want(*key)}
        self.assertEqual(wrong, {})

    def test_a_design_saved_before_opens_and_recomputes_as_it_was(self):
        for stage in ("opened", "recomputed", "rebuilt", "reopened"):
            for body in RIGHT:
                self.assertIn((body, stage), self.file, self.output[-3000:])
        for body in ("PadTwo", "PocketTwo"):
            # (its old binder until the extrude is built again: nothing changes on opening)
            self.assertEqual(
                self.file[(body, "recomputed")][:3], self.file[(body, "opened")][:3], body
            )
            self.assertEqual(self.file[(body, "recomputed")][-1], "yes", body)
        volume, faces, solids, check, _mf = self.file[("TaperTwo", "recomputed")]
        self.assertAlmostEqual(float(volume), RIGHT["TaperTwo"][0], delta=1e-6)
        self.assertEqual((int(faces), check), (RIGHT["TaperTwo"][1], "ok"))

    def test_built_again_it_is_right_and_stays_right(self):
        for stage in ("rebuilt", "reopened"):
            for body, (want, want_faces) in RIGHT.items():
                volume, faces, solids, check, makeface = self.file[(body, stage)]
                msg = (body, stage, self.file[(body, stage)])
                self.assertAlmostEqual(float(volume), want, delta=1e-6 * want, msg=msg)
                self.assertEqual((int(faces), int(solids), check), (want_faces, 1, "ok"), msg)
                self.assertEqual(makeface, "no", msg)

    def test_a_whole_sketch_beside_an_area_counts(self):
        """A whole sketch and another sketch's area in one extrude (a script): both are
        extruded (FreeCAD's Pad used only the area: 1500 mm3 for 2500)."""
        found = re.findall(
            r"whole sketches mixed (.+?): volume ([0-9.e+-]+) want ([0-9.e+-]+)", self.output
        )
        self.assertEqual(len(found), 2, self.output[-2000:])
        for label, got, want in found:
            self.assertAlmostEqual(float(got), float(want), delta=1e-6 * float(want), msg=label)

    def test_no_red_error_for_areas_fission_makes(self):
        """An L of three rectangles drawn in one sketch: FreeCAD's area maker gave up on it
        with an error ("Condition failed", "Failed to make face for sketch") on every
        compute, for areas Fission 180 then made right. Fission 180 makes them itself before
        FreeCAD tries: no such line anywhere in the run (the L in one sketch is built many
        times here)."""
        found = re.search(r"whole sketches L areas (\d+) fission (yes|no)", self.output)
        self.assertIsNotNone(found, self.output[-2000:])
        self.assertEqual(found.groups(), ("3", "yes"))
        self.assertNotIn("Failed to make face for sketch", self.output)
        self.assertNotIn("Condition failed", self.output)


if __name__ == "__main__":
    unittest.main()
