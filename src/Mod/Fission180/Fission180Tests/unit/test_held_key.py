# SPDX-License-Identifier: LGPL-2.1-or-later
"""held_key.Hold: a repeat is a press with its release's own time (plain Python)."""

import unittest

from fission180.held_key import Hold

E, O = 69, 79


class Holding(unittest.TestCase):
    def test_a_repeat_has_the_time_of_its_release(self):
        hold = Hold()
        self.assertFalse(hold.pressed(E, 1000))
        for at in (1660, 1700, 1740):
            hold.released(E, at)
            self.assertTrue(hold.pressed(E, at))

    def test_pressed_again_however_soon_is_a_new_press(self):
        hold = Hold()
        hold.pressed(O, 1000)
        hold.released(O, 1010)
        self.assertFalse(hold.pressed(O, 1011))

    def test_another_key_at_the_same_moment_is_a_new_press(self):
        hold = Hold()
        hold.released(E, 1000)
        self.assertFalse(hold.pressed(O, 1000))

    def test_an_event_without_a_time_is_never_a_repeat(self):
        hold = Hold()
        hold.released(E, 0)
        self.assertFalse(hold.pressed(E, 0))

    def test_let_go_ends_the_hold(self):
        hold = Hold()
        hold.released(E, 1000)
        hold.pressed(E, 1000)
        hold.released(E, 1040)
        self.assertFalse(hold.repeats)

    def test_qt_saying_so_is_enough(self):
        self.assertTrue(Hold().pressed(E, 5, marked=True))


if __name__ == "__main__":
    unittest.main()
