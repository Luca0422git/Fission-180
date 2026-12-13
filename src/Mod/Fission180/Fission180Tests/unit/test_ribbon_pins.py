# SPDX-License-Identifier: LGPL-2.1-or-later
"""ribbon_pins: Fusion's Pin to Toolbar as data."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import ribbon_pins as pins  # noqa: E402


class Pins(unittest.TestCase):
    def test_pin_appends_once(self):
        s = pins.pin({}, "solid", "create", "Coil")
        s = pins.pin(s, "solid", "create", "Coil")
        s = pins.pin(s, "solid", "create", "Pipe")
        self.assertEqual(pins.pinned(s, "solid", "create"), ["Coil", "Pipe"])
        self.assertTrue(pins.is_pinned(s, "solid", "create", "Pipe"))

    def test_groups_and_tabs_are_separate(self):
        s = pins.pin({}, "solid", "create", "Coil")
        self.assertEqual(pins.pinned(s, "surface", "create"), [])
        self.assertEqual(pins.pinned(s, "solid", "modify"), [])

    def test_a_built_in_big_icon_is_not_pinned_twice(self):
        s = pins.pin({}, "solid", "create", "Extrude", built_in=("Extrude", "Revolve"))
        self.assertEqual(s, {})

    def test_unpin(self):
        s = pins.pin({}, "solid", "create", "Coil")
        s = pins.pin(s, "solid", "create", "Pipe")
        s = pins.unpin(s, "solid", "create", "Coil")
        self.assertEqual(pins.pinned(s, "solid", "create"), ["Pipe"])
        s = pins.unpin(s, "solid", "create", "Pipe")
        self.assertEqual(s, {})

    def test_a_groups_own_icon_can_be_taken_off_and_back(self):
        # Luca, 2026-11-06: "there is no way of unpinning already pinned tools"
        own = ("Fillet", "Trim", "Offset", "Extend")
        s = pins.unpin({}, "sketch", "modify", "Trim", built_in=own)
        self.assertEqual(pins.shown(s, "sketch", "modify", own), ["Fillet", "Offset", "Extend"])
        self.assertFalse(pins.is_pinned(s, "sketch", "modify", "Trim", own))
        s = pins.pin(s, "sketch", "modify", "Trim", built_in=own)
        self.assertEqual(pins.shown(s, "sketch", "modify", own), list(own))
        self.assertEqual(s, {})

    def test_as_many_or_as_few_as_wanted(self):
        own = ("Extrude", "Revolve")
        s = pins.unpin({}, "solid", "create", "Extrude", built_in=own)
        s = pins.unpin(s, "solid", "create", "Revolve", built_in=own)
        self.assertEqual(pins.shown(s, "solid", "create", own), [])
        for label in ("Coil", "Pipe", "Rib", "Web", "Emboss"):
            s = pins.pin(s, "solid", "create", label, built_in=own)
        self.assertEqual(pins.shown(s, "solid", "create", own), ["Coil", "Pipe", "Rib", "Web", "Emboss"])

    def test_pins_saved_before_keep_working(self):
        # the store of 0.1.0-beta.3.3.4 and before: only pinned extras
        s = {"solid/create": ["Coil"]}
        self.assertEqual(pins.shown(s, "solid", "create", ("Extrude",)), ["Extrude", "Coil"])

    def test_the_option_a_command_offers(self):
        # what the desktop's options menu and VR's Y palette both offer (one rule, one wording)
        own = ("Extrude", "Revolve")
        self.assertEqual((pins.PIN, pins.UNPIN), ("Pin to Toolbar", "Unpin from Toolbar"))
        self.assertEqual(pins.option({}, "solid", "create", "Coil", own), (pins.PIN, True))
        self.assertEqual(pins.option({}, "solid", "create", "Extrude", own), (pins.UNPIN, False))
        s = pins.pin({}, "solid", "create", "Coil", own)
        self.assertEqual(pins.option(s, "solid", "create", "Coil", own), (pins.UNPIN, False))
        s = pins.unpin({}, "solid", "create", "Extrude", own)
        self.assertEqual(pins.option(s, "solid", "create", "Extrude", own), (pins.PIN, True))
        self.assertEqual(pins.option(s, "surface", "create", "Extrude", own), (pins.UNPIN, False))

    def test_inputs_not_changed(self):
        s = pins.pin({}, "solid", "create", "Coil")
        before = {k: list(v) for k, v in s.items()}
        pins.pin(s, "solid", "create", "Pipe")
        pins.unpin(s, "solid", "create", "Coil")
        self.assertEqual(s, before)


if __name__ == "__main__":
    unittest.main()
