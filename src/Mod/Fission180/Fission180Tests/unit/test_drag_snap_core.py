# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of a dragged arrow's snap (drag_snap_core)."""

import unittest

from fission180 import drag_snap_core as core


class Rules(unittest.TestCase):
    def test_a_face_only_on_the_side_the_arrow_is_pulled_to(self):
        self.assertTrue(core.reachable("face", 30.0, 4.0))
        self.assertFalse(core.reachable("face", -10.0, 4.0))  # the plate under a boss
        self.assertTrue(core.reachable("face", -10.0, -4.0))

    def test_what_is_aimed_at_counts_both_ways(self):
        for what in ("point", "edge", "middle", "sketch point", "sketch line"):
            self.assertTrue(core.reachable(what, -10.0, 4.0), what)

    def test_never_back_to_the_start(self):
        for what in ("face", "point", "edge"):
            self.assertFalse(core.reachable(what, 0.00005, 1.0), what)

    def test_one_height(self):
        self.assertEqual(core.one_height([5.0, 5.0]), 5.0)
        self.assertIsNone(core.one_height([5.0, 5.01]))
        self.assertIsNone(core.one_height([]))

    def test_clean_takes_only_dust(self):
        self.assertEqual(core.clean(7.999999999997), 8.0)
        self.assertEqual(core.clean(8.12345678912), 8.12345678912)

    def test_words(self):
        self.assertEqual(core.words("sketch point", 12.5), "Up to the sketch point: 12.5 mm")


if __name__ == "__main__":
    unittest.main()
