# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole and Thread Notes without FreeCAD (fission180/drawing_holenote_core.py): what a note
says for each kind of hole and thread, and how it is drawn (known issue fixed 2026-12-18:
drawings had no Hole and Thread Note)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import drawing_holenote_core as hc  # noqa: E402


def text(info, standard="ISO"):
    return hc.plain(hc.note_lines(info, standard=standard))


SIMPLE = {"count": 1, "diameter": 6.6, "through": True, "depth": None, "hole_type": "simple"}


class NoteText(unittest.TestCase):
    def test_simple_through_and_blind(self):
        self.assertEqual(text(SIMPLE), ["\u23006.60 THRU"])
        blind = dict(SIMPLE, through=False, depth=10.0, diameter=5.0)
        self.assertEqual(text(blind), ["\u23005.00 \u21a7 10.00"])

    def test_count_of_one_step(self):
        four = dict(SIMPLE, count=4)
        self.assertEqual(text(four), ["4x \u23006.60 THRU"])
        self.assertEqual(text(four, "ASME"), ["4X \u23006.60 THRU"])

    def test_counterbore_and_countersink(self):
        cbore = dict(SIMPLE, hole_type="counterbore", cbore_diameter=11.0, cbore_depth=6.5)
        self.assertEqual(text(cbore), ["\u23006.60 THRU", "\u2334 \u230011.00 \u21a7 6.50"])
        csink = dict(SIMPLE, hole_type="countersink", csink_diameter=12.0, csink_angle=90.0)
        self.assertEqual(text(csink), ["\u23006.60 THRU", "\u2335 \u230012.00 X 90\u00b0"])

    def test_tapped_hole(self):
        thread = {"designation": "M6x1", "class": "6H", "depth": 8.0, "internal": True}
        tapped = dict(SIMPLE, count=2, diameter=5.0, through=False, depth=12.0, thread=thread)
        self.assertEqual(text(tapped), ["2x M6x1 - 6H \u21a7 8.00", "\u23005.00 \u21a7 12.00"])
        through = dict(tapped, through=True, depth=None, thread=dict(thread, depth=None))
        self.assertEqual(text(through), ["2x M6x1 - 6H THRU", "\u23005.00 THRU"])
        left = dict(through, thread=dict(through["thread"], left=True))
        self.assertTrue(text(left)[0].startswith("2x M6x1 - 6H LH"))

    def test_thread_on_a_shaft(self):
        thread = {"designation": "M8x1.25", "class": "6g", "depth": None, "internal": False}
        shaft = {"count": 1, "diameter": 0.0, "thread": thread}
        self.assertEqual(text(shaft), ["M8x1.25 - 6g"])
        part = dict(shaft, thread=dict(thread, depth=12.0))
        self.assertEqual(text(part), ["M8x1.25 - 6g \u21a7 12.00"])

    def test_units_through_the_format(self):
        lines = hc.note_lines(SIMPLE, fmt=lambda v: "%.3f" % (v / 25.4))
        self.assertEqual(hc.plain(lines), ["\u23000.260 THRU"])


class NoteDrawing(unittest.TestCase):
    def test_arrow_on_the_hole_and_text_beside_the_landing(self):
        lines = hc.note_lines(dict(SIMPLE, count=4))
        prims = hc.note((10.0, 10.0), (30.0, 25.0), lines)
        self.assertEqual(prims[0][:5], ("line", 10.0, 10.0, 30.0, 25.0))
        polys = [p for p in prims if p[0] == "poly"]
        self.assertEqual(polys[0][1][0], (10.0, 10.0))  # the arrow's point on the hole
        texts = [p for p in prims if p[0] == "text"]
        self.assertTrue(all(t[1] >= 33.0 for t in texts))  # right of the landing
        # the diameter sign is drawn (a circle and a stroke), not a character of a font
        self.assertTrue(any(p[0] == "circle" for p in prims))
        self.assertNotIn("\u2300", "".join(t[4] for t in texts))

    def test_placed_left_the_note_ends_at_the_landing(self):
        lines = hc.note_lines(SIMPLE)
        prims = hc.note((50.0, 10.0), (30.0, 25.0), lines)
        width = hc.runs_width(lines[0])
        # the symbol starts the line: its circle's middle is half a symbol in from the left
        circle = [p for p in prims if p[0] == "circle"][0]
        self.assertAlmostEqual(circle[1], 27.0 - 1.0 - width + 3.5 * 0.5)

    def test_spoken_text_carries_the_symbols(self):
        info = dict(SIMPLE, hole_type="counterbore", cbore_diameter=11.0, cbore_depth=6.5)
        prims = hc.note((0.0, 0.0), (20.0, 20.0), hc.note_lines(info), spoken=True)
        words = [p[4] for p in prims if p[0] == "text"]
        self.assertEqual(words, ["\u23006.60 THRU", "\u2334 ", "\u230011.00 ", "\u21a7 6.50"])

    def test_texts_side_by_side_are_one(self):
        # (one text in the DXF: "6.60 THRU", not "6.60" and " THRU")
        runs = hc.note_lines(SIMPLE)[0]
        self.assertEqual(runs, [("dia",), ("t", "6.60 THRU")])


if __name__ == "__main__":
    unittest.main()
