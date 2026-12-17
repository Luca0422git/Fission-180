# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft's second try where OpenCASCADE's draft of the whole part cannot move a corner off
another face's edge (drafting._sliced: the part drafted slab by slab, Luca's XY plane under a
prism on a base, 2026-12-17): where the part is cut, the words of a refusal, the kept trials let
go. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import drafting  # noqa: E402


class SliceLevelTests(unittest.TestCase):
    def test_each_corner_height_once_in_order(self):
        self.assertEqual(drafting.slice_levels([63, 3, 3, 33, 63], -1, 70), [3, 33, 63])

    def test_heights_closer_than_the_tolerance_are_one(self):
        self.assertEqual(drafting.slice_levels([3.0, 3.0 + 1e-9, 5.0], 0, 10), [3.0, 5.0])

    def test_the_part_s_bottom_and_top_are_not_cuts(self):
        """A cut at the very bottom or top of the part cuts nothing (Luca's prism: its corners
        at 3 and 63, the part from 0 to 63: one cut, at 3)."""
        self.assertEqual(drafting.slice_levels([3, 63], 0, 63), [3])
        self.assertEqual(drafting.slice_levels([0, 63], 0, 63), [])

    def test_a_large_part_s_tolerance_grows_with_it(self):
        self.assertEqual(
            drafting.slice_levels([1000.0, 1000.00001, 2000.0], 0, 3000), [1000.0, 2000.0]
        )

    def test_negative_heights(self):
        self.assertEqual(drafting.slice_levels([-5, -20, 4], -30, 10), [-20, -5, 4])


class MessageTests(unittest.TestCase):
    def test_kernel_exception_names_become_words(self):
        for text in (
            "NCollection_Sequence::Value",
            "Standard_OutOfRange",
            "StdFail_NotDone",
            "BRepOffsetAPI_DraftAngle",
            "Standard_ConstructionError",
        ):
            self.assertIn("cannot be tilted this far", drafting.friendly(text), text)

    def test_sentences_stay(self):
        text = "The fixed plane must be flat: pick a flat face or a plane."
        self.assertEqual(drafting.friendly(text), text)
        self.assertFalse(drafting._kernel_words("Standard words in a sentence, not a name."))

    def test_known_refusals_keep_their_words(self):
        self.assertIn("pieces", drafting.friendly("Result has multiple solids"))
        self.assertIn("cannot be tilted", drafting.friendly(""))


class ForgetTests(unittest.TestCase):
    def test_the_kept_trials_are_let_go(self):
        drafting._DIRECT.append(("k", object(), object()))
        drafting._RISKY.append(("k", object(), True))
        drafting._CORNERS.append(("k", object(), {}))
        kept = (drafting._DIRECT, drafting._RISKY, drafting._CORNERS)
        drafting.forget()
        self.assertEqual(drafting._DIRECT, [])
        self.assertEqual(drafting._RISKY, [])
        self.assertEqual(drafting._CORNERS, [])
        self.assertIs(drafting._DIRECT, kept[0])
        self.assertIs(drafting._RISKY, kept[1])
        self.assertIs(drafting._CORNERS, kept[2])


class NeedsOwnTests(unittest.TestCase):
    def test_no_shape_no_trial(self):
        """Without the part, plane and faces there is nothing to try: FreeCAD's Draft."""
        self.assertFalse(drafting.needs_own_feature(drafting.default_options()))
        self.assertFalse(drafting._native_breaks(None, None, [], drafting.default_options()))

    def test_parting_and_two_side_are_always_own(self):
        options = drafting.default_options()
        options["sides"] = "two"
        self.assertTrue(drafting.needs_own_feature(options))
        options = drafting.default_options()
        options["draft_type"] = "parting"
        self.assertTrue(drafting.needs_own_feature(options))


if __name__ == "__main__":
    unittest.main()
