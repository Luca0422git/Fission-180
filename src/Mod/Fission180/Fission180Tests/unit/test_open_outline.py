# SPDX-License-Identifier: LGPL-2.1-or-later
"""open_outline_core: why a sketch has no closed area, in words (no FreeCAD)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import open_outline_core as core  # noqa: E402


def mm(value):
    return "%g mm" % value


A, B, C, D = (0, 0, 0), (80, 0, 0), (80, 10, 0), (0, 10, 0)


class OpenOutline(unittest.TestCase):
    def test_a_gap_is_measured(self):
        ends = core.open_ends([(A, B), (B, C), (C, D)])
        self.assertEqual(ends, [A, D])
        text = core.words("Sketch 2", 3, 0, ends, mm)
        self.assertIn("The shape in Sketch 2 is not closed: its two ends are 10 mm apart.", text)
        self.assertIn("Double-click Sketch 2 in the timeline", text)

    def test_a_closed_shape_and_a_circle_have_no_ends(self):
        self.assertEqual(core.open_ends([(A, B), (B, C), (C, D), (D, A)]), [])
        self.assertEqual(core.open_ends([(A, A)]), [])

    def test_two_loose_lines(self):
        ends = core.open_ends([(A, B), (C, D)])
        self.assertIn("4 line ends touch nothing", core.words("Sketch 1", 2, 0, ends, mm))

    def test_empty_and_dashed(self):
        self.assertIn("is empty", core.words("Sketch 1", 0, 0, [], mm))
        self.assertIn("press X", core.words("Sketch 1", 0, 4, [], mm))


if __name__ == "__main__":
    unittest.main()
