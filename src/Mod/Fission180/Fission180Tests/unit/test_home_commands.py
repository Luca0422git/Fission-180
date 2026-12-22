# SPDX-License-Identifier: LGPL-2.1-or-later
"""home_commands: which commands do nothing on the Home tab, and the keys of Fusion's list."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import config, home_commands, shortcuts_core  # noqa: E402


class NeedsDesign(unittest.TestCase):
    def test_what_works_on_a_design(self):
        for name in (
            "Fission180_Extrude",
            "Fission180_SketchLine",
            "Fission180_Joint",
            "Std_Undo",
            "Fission180_Delete",
            "Fission180_ZoomIn",
            "Fission180_ToggleVisibility",
        ):
            self.assertTrue(home_commands.needs_design(name), name)

    def test_what_works_on_home(self):
        for name in (
            "Std_New",
            "Std_Open",
            "Std_Quit",
            "Fission180_NextTab",
            "Fission180_PreviousTab",
            "Fission180_FullScreen",
            "Fission180_Preferences",
            "Fission180_SomethingElse",
        ):
            self.assertFalse(home_commands.needs_design(name), name)


class Keys(unittest.TestCase):
    def test_one_command_a_key(self):
        """Two commands on one key: Qt runs neither."""
        seen = {}
        keys = dict(config.SHORTCUTS)
        for name, key in keys.items():
            for one in filter(None, (key, config.ALSO_KEYS.get(key))):
                one = shortcuts_core.normalise(one)
                self.assertNotIn(one, seen, "%s and %s" % (name, seen.get(one)))
                seen[one] = name

    def test_the_keys_that_did_nothing(self):
        for name, key in {
            "Fission180_ToggleVisibility": "V",
            "Fission180_AsBuiltJoint": "Shift+J",
            "Fission180_NextTab": "Ctrl+Tab",
            "Fission180_PreviousTab": "Ctrl+Shift+Tab",
            "Fission180_PreviousWorkspace": "Ctrl+[",
            "Fission180_NextWorkspace": "Ctrl+]",
            "Fission180_ZoomIn": "Ctrl++",
            "Fission180_ZoomOut": "Ctrl+-",
        }.items():
            self.assertEqual(config.SHORTCUTS.get(name), key, name)


if __name__ == "__main__":
    unittest.main()
