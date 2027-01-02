# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a dialog dragged by its title may stand (dialog_place_core.place)."""

import unittest

from fission180 import dialog_place_core as core

HOME = (984, 289, 382, 396)  # (1366 x 768: under the ViewCube, down to the view's end)
AREA = (262, 147, 1104, 572)


class PlaceTests(unittest.TestCase):
    def test_never_dragged(self):
        self.assertEqual(core.place(HOME, AREA, None), HOME)

    def test_one_wider_than_its_place_stays_in_the_view(self):
        """A longer language: the dialog asked for 460 px where FreeCAD gave 382; its right side was past the edge."""
        self.assertEqual(core.wide_enough(HOME, AREA, 460), (906, 289, 460, 396))
        self.assertEqual(core.wide_enough(HOME, AREA, 300), HOME)

    def test_dragged_up_it_is_higher(self):
        self.assertEqual(core.place(HOME, AREA, (384, 189)), (384, 189, 382, 496))

    def test_stays_in_the_view(self):
        self.assertEqual(core.place(HOME, AREA, (-5000, -5000)), (262, 147, 382, 538))
        self.assertEqual(core.place(HOME, AREA, (5000, 5000)), (984, 525, 382, 160))

    def test_near_home_is_home(self):
        self.assertEqual(core.place(HOME, AREA, (970, 300)), HOME)

    def test_a_window_too_narrow(self):
        x, _y, w, _h = core.place((100, 100, 382, 300), (0, 0, 300, 400), (50, 0))
        self.assertEqual((x, w), (0, 382))


if __name__ == "__main__":
    unittest.main()
