# SPDX-License-Identifier: LGPL-2.1-or-later
"""When a big design's recovery copy is written (fission180/recovery_core.py)."""

import unittest

from fission180 import recovery_core as core


class WhenTest(unittest.TestCase):
    def test_a_small_design_as_soon_as_it_is_due(self):
        self.assertTrue(core.now(False, 1.0, 0.0, held=True, headset=True))
        self.assertFalse(core.now(False, 0.9, None, moment=True, away=True))

    def test_a_pause_of_three_seconds_is_no_pause(self):
        self.assertFalse(core.now(True, 1.0, 0.0))
        self.assertFalse(core.now(True, 1.0, 5.0, still=3.0))
        self.assertTrue(core.now(True, 1.0, 15.0, still=core.STILL))

    def test_good_moments_before_it_is_due(self):
        for moment in ({"moment": True}, {"away": True}):
            self.assertFalse(core.now(True, 0.49, None, **moment))
            self.assertTrue(core.now(True, 0.5, None, **moment))
            self.assertTrue(core.now(True, 1.0, 0.0, **moment))
        self.assertFalse(core.now(True, 0.9, None, still=1000.0))

    def test_in_the_headset_only_after_work_or_at_the_latest(self):
        for due in (0.0, core.LATEST - 1):
            self.assertFalse(core.now(True, 1.0, due, away=True, headset=True, still=1000.0))
        self.assertFalse(core.now(True, 0.9, None, away=True, headset=True))
        self.assertTrue(core.now(True, 0.9, None, moment=True, headset=True))
        self.assertTrue(core.now(True, 1.0, core.LATEST, headset=True))

    def test_the_most_that_can_be_lost(self):
        """Whatever a person does, never later than LATEST + HELD after it was due: 7 minutes with the interval of 5."""
        self.assertFalse(core.now(True, 1.0, core.LATEST + core.HELD - 1, moment=True, held=True))
        for headset in (False, True):
            self.assertTrue(core.now(True, 1.0, core.LATEST + core.HELD, headset=headset, held=True))
        self.assertLessEqual(core.LATEST + core.HELD, 120.0)


if __name__ == "__main__":
    unittest.main()
