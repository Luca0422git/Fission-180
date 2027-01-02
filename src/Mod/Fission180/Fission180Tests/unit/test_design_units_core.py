# SPDX-License-Identifier: LGPL-2.1-or-later
"""An inch design is inch everywhere: its grid, its drag steps, the notes of a value box
(design_units_core, value_limits.fmt). Runs without FreeCAD. The book parity report, Fire
Piston: "the sketch grid / snap is still metric (points jumped to 10 mm / 100 mm steps)"."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import design_units_core as core  # noqa: E402
from fission180 import i18n  # noqa: E402
from fission180 import nav_core  # noqa: E402
from fission180 import value_limits  # noqa: E402


class Grid(unittest.TestCase):
    def test_default_spacing_follows_the_units(self):
        self.assertEqual(core.grid_spacing(10.0, "mm"), 10.0)
        self.assertEqual(core.grid_spacing(10.0, "cm"), 10.0)  # 1 cm
        self.assertEqual(core.grid_spacing(10.0, "in"), 25.4)  # 1 in
        self.assertEqual(core.grid_spacing(10.0, "ft"), 304.8)  # 1 ft

    def test_a_spacing_the_person_set_is_kept(self):
        self.assertEqual(core.grid_spacing(5.0, "in"), 5.0)
        self.assertEqual(core.grid_spacing(12.7, "in"), 12.7)
        self.assertEqual(core.grid_spacing(5.0, "mm"), 5.0)

    def test_adaptive_grid_in_round_inches(self):
        for height in (3.0, 20.0, 95.0, 400.0, 2500.0):
            step = core.adaptive_step(height, "in", nav_core.grid_step)
            inches = step / 25.4
            mantissa = inches / (10 ** __import__("math").floor(__import__("math").log10(inches)))
            self.assertTrue(
                any(abs(mantissa - m) < 1e-9 for m in (1.0, 2.0, 5.0, 10.0)), (height, inches)
            )
            # about the same number of lines as a metric design gets
            self.assertTrue(height / 12.0 <= step <= height / 1.5, (height, step))

    def test_adaptive_grid_metric_unchanged(self):
        for height in (3.0, 20.0, 95.0, 400.0):
            self.assertEqual(
                core.adaptive_step(height, "mm", nav_core.grid_step), nav_core.grid_step(height)
            )

    def test_increment(self):
        self.assertEqual(core.increment(1.0, "mm"), 1.0)
        self.assertEqual(core.increment(1.0, "in"), 2.54)  # 0.1 in
        self.assertEqual(core.increment(5.0, "in"), 5.0)  # set by the person


class Notes(unittest.TestCase):
    def test_limit_notes_in_the_designs_units(self):
        self.assertEqual(value_limits.fmt(3.47, "mm", design="mm"), "3.47 mm")
        self.assertEqual(value_limits.fmt(25.4, "mm", design="in"), "1.000 in")
        self.assertEqual(value_limits.fmt(12.3, "deg", design="in"), "12.3°")
        self.assertEqual(value_limits.fmt_typed(6.35, "mm", design="in"), "0.25 in")
        self.assertEqual(value_limits.fmt_typed(5, "mm", design="mm"), "5 mm")
        self.assertEqual(value_limits.fmt_typed(30, "deg", design="in"), "30°")

    def test_without_freecad_a_note_is_in_mm(self):
        self.assertEqual(value_limits.fmt(3.47), "3.47 mm")
        self.assertEqual(value_limits.fmt_typed(0.25), "0.25 mm")


if __name__ == "__main__":
    unittest.main()


class MessageLengths(unittest.TestCase):
    """The PLASTIC dialogs' messages give lengths in mm; an inch design's dialog shows them in
    inches, as its value boxes (bug hunt 2026-12-18: the Boss said "25.40 mm" for 1 in)."""

    def test_inch_design(self):
        text = "Side 1: the hole (25.40 mm) must be smaller than the outer diameter (10.00 mm)."
        self.assertEqual(
            core.mm_texts_in(text, "in"),
            "Side 1: the hole (1 in) must be smaller than the outer diameter (0.394 in).",
        )

    def test_a_millimetre_design_is_unchanged(self):
        text = "Wall at the edges: 2.00 mm; shoulder beside the lip: 1.00 mm"
        self.assertIs(core.mm_texts_in(text, "mm"), text)

    def test_other_units_and_texts(self):
        self.assertEqual(core.mm_texts_in("Too thin: 0.80 mm", "cm"), "Too thin: 0.08 cm")
        self.assertEqual(core.mm_texts_in("a -3 mm offset", "in"), "a -0.118 in offset")
        flat = "Flat: 50.80 mm x 25.40 mm, 1 bend(s), thickness 1.00 mm."
        self.assertEqual(
            core.mm_texts_in(flat, "in"), "Flat: 2 in x 1 in, 1 bend(s), thickness 0.039 in."
        )
        for plain in ("Draft 0.50 deg", "M3 screws", "M3x10mm", "Body2 (12mm)", "1e-3 mm", ""):
            self.assertEqual(core.mm_texts_in(plain, "in"), plain)

    def test_a_translated_message(self):
        """Its translation gets the same lengths; one it cannot follow stays in millimetres."""
        for english, shown, inches in (
            ("a 25.4 mm hole", "Bohrung von 25.4 mm", "Bohrung von 1 in"),
            ("0.5 to 2 mm wide", "0.5 bis 2 mm breit", "0.02 bis 0.079 in breit"),
            ("0.5 to 2 mm wide", "2 mm breit", "2 mm breit"),
        ):
            text = core.mm_texts_in(i18n.pair(english, shown), "in")
            self.assertEqual(str(text), core.mm_texts_in(english, "in"))
            self.assertEqual(text.shown, inches)

    def test_a_size(self):
        self.assertEqual(core.size_in(130.79, 20, "mm"), "130.79 x 20.00 mm")
        self.assertEqual(core.size_in(12, 5, "mm", 1), "12.0 x 5.0 mm")
        self.assertEqual(core.size_in(50.8, 25.4, "in"), "2 x 1 in")

    def test_pairs_areas_and_small_numbers(self):
        for text, inches in (
            # (MANUFACTURE's dialogs said mm in every design: the inch walk, 2026-12-22)
            ("0.51 mm deep at (12.7, 0, 25.4) mm.", "0.02 in deep at (0.5, 0, 1) in."),
            ("feed per tooth 0.0212 mm", "feed per tooth 0.0008 in"),
            ("6000 rpm, 1016 mm/min", "6000 rpm, 40 in/min"),
            (
                "Clearance 7.1 mm, counterbore 12.7 x 6.35 mm",
                "Clearance 0.28 in, counterbore 0.5 x 0.25 in",
            ),
            ("0.5 to 2 mm wide", "0.02 to 0.079 in wide"),
            ("645.16 mm\u00b2 and 16387.064 mm3", "1 in\u00b2 and 1 in3"),
            ("more than 0.01 mm", "more than 0.0004 in"),
        ):
            self.assertEqual(core.mm_texts_in(text, "in"), inches)


class StartValues(unittest.TestCase):
    """What a new step starts with, and what a drag stops at, in round numbers of the design's
    units (the inch walk, 2026-12-22: a hole started 0.19685 in wide and 0.3937 deep)."""

    def test_round_inches(self):
        for mm, inches in ((0.1, 0.004), (1, 0.04), (2, 0.08), (5, 0.25), (10, 0.5), (20, 0.75)):
            self.assertAlmostEqual(core.start_length(mm, "in"), inches * 25.4, 6)
            self.assertEqual(core.start_length(mm, "mm"), mm)
        self.assertEqual(core.start_length(0.0, "in"), 0.0)
        self.assertAlmostEqual(core.start_length(-5, "ft"), -0.25 * 25.4, 6)

    def test_only_the_lengths_change(self):
        start = {"depth": 10.0, "angle": 90.0, "count": 2, "flip": False, "to": None}
        found = core.start_values(start, ("depth", "to"), "in")
        self.assertEqual(found, dict(start, depth=12.7))
        self.assertEqual(start["depth"], 10.0)

    def test_the_last_step_in_other_units(self):
        """5 mm typed in a metric design is no start in an inch one; what is no length stays."""
        start = {"depth": 10.0, "kind": "simple"}
        kept = {"depth": 5.0, "kind": "counterbore", "units": "mm"}
        self.assertEqual(
            core.start_values(start, ("depth",), "in", kept), {"depth": 12.7, "kind": "counterbore"}
        )
        self.assertEqual(
            core.start_values(start, ("depth",), "mm", kept), {"depth": 5.0, "kind": "counterbore"}
        )

    def test_a_dragged_length_is_what_the_box_shows(self):
        self.assertAlmostEqual(core.drag_round(12.71, "in") / 25.4, 0.5, 6)
        self.assertAlmostEqual(core.drag_round(3.175, "in") / 25.4, 0.125, 6)
        self.assertEqual(core.drag_round(3.177, "mm"), 3.18)


class _Doc:
    """Stands in for a FreeCAD document: setting its UnitSystem records what
    store_target reads off the statement that set it."""

    def __init__(self, name, seen):
        object.__setattr__(self, "Name", name)
        object.__setattr__(self, "seen", seen)

    def __setattr__(self, key, value):
        if key == "UnitSystem":
            self.seen.append(core.store_target(sys._getframe(1)))
        object.__setattr__(self, key, value)


class StoreTarget(unittest.TestCase):
    """Whose units a running statement sets (fix-2: a statement that set a throw-away
    document's units was taken for the inch design's own, and the design stayed in mm)."""

    def test_a_name(self):
        seen = []
        scratch = _Doc("Scratch", seen)
        scratch.UnitSystem = 0
        self.assertEqual(seen, [(True, scratch)])

    def test_an_attribute_chain(self):
        seen = []

        class Holder:
            pass

        holder = Holder()
        holder.doc = _Doc("Design", seen)
        holder.doc.UnitSystem = 3
        self.assertEqual(seen, [(True, holder.doc)])

    def test_another_statement_is_no_store(self):
        self.assertEqual(core.store_target(sys._getframe(0)), (False, None))
        self.assertEqual(core.store_target(None), (False, None))
