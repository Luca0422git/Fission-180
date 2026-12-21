# SPDX-License-Identifier: LGPL-2.1-or-later
"""A tool key still held opens its tool once, even where Qt cannot tell the keyboard's repeats
from new presses (shortcuts.held_again; hunt_undo on CI, 2026-12-21)."""

import unittest

from fission180 import shortcuts


class HeldAgain(unittest.TestCase):
    def test_a_held_key_runs_once(self):
        last = {}
        runs = [not shortcuts.held_again("Fission180_Extrude", 0.5 + 0.03 * k, last) for k in range(60)]
        self.assertEqual(runs.count(True), 1)  # (the repeats every 30 ms keep the hold going)

    def test_pressed_again_after_a_pause_runs(self):
        last = {}
        self.assertFalse(shortcuts.held_again("Fission180_Extrude", 1.0, last))
        self.assertFalse(shortcuts.held_again("Fission180_Extrude", 1.0 + shortcuts.HELD_S + 0.1, last))

    def test_another_key_runs(self):
        last = {}
        shortcuts.held_again("Fission180_Extrude", 1.0, last)
        self.assertFalse(shortcuts.held_again("Fission180_Fillet", 1.1, last))

    def test_again_after_the_dialog_closed_runs(self):
        last = {}
        shortcuts.held_again("Fission180_Extrude", 1.0, last)
        self.assertFalse(shortcuts.held_again("Fission180_Extrude", 1.2, last, dialog_open=False))

    def test_undo_goes_on_while_held(self):
        last = {}
        shortcuts.held_again("Std_Undo", 1.0, last)
        self.assertFalse(shortcuts.held_again("Std_Undo", 1.05, last))


if __name__ == "__main__":
    unittest.main()
