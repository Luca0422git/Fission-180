# SPDX-License-Identifier: LGPL-2.1-or-later
"""The picture kept moving in VR while Fission computes (a second thread of the VR module): the
setting (on by default on the Quest, off on a PC) with its guard against a crash
(vr_settings.keep_moving_start), the turns vr_view._call takes with that thread, and the numbers
Python and the module (src/Mod/Fission180XR/xr_still_math.h) must agree on. No window, no headset."""

import os
import re
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_vr_passthrough_settings import GROUP, _FakeFreeCAD  # noqa: E402

from fission180 import vr_room_core, vr_scene_core, vr_settings_core as core  # noqa: E402

XR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "Fission180XR")


class DepthBands(unittest.TestCase):
    """What VR draws in front of everything (its panels, the handles) is kept apart from the design
    by its depth: the module's numbers are Python's."""

    def test_the_same_in_the_module(self):
        path = os.path.join(XR, "xr_still_math.h")
        if not os.path.exists(path):
            self.skipTest("the VR module's source is not here (an installed Fission)")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        value = lambda name: float(re.search(r"constexpr double %s = ([0-9.]+);" % name, text).group(1))  # noqa: E731
        self.assertEqual(value("UiEnd"), vr_room_core.UI_DEPTH[1])
        self.assertEqual((value("UiEnd"), value("OnTopEnd")), vr_scene_core.ON_TOP_RANGE)


class Guard(unittest.TestCase):
    def test_as_chosen_without_a_crash(self):
        self.assertEqual(core.keep_moving_start(True, "", "1.0", False), (True, "", False))
        self.assertEqual(core.keep_moving_start(False, "", "1.0", False), (False, "", False))

    def test_a_crash_switches_it_off_for_this_version_and_says_so_once(self):
        on, off_for, tell = core.keep_moving_start(True, "", "1.0", True)
        self.assertEqual((on, off_for, tell), (False, "1.0", True))
        self.assertEqual(core.keep_moving_start(True, off_for, "1.0", False), (False, "1.0", False))
        self.assertEqual(core.keep_moving_start(True, off_for, "1.1", False)[0], True, "the next version tries again")

    def test_a_marker_while_it_is_off_says_nothing(self):
        self.assertEqual(core.keep_moving_start(False, "", "1.0", True), (False, "", False))

    def test_no_version(self):
        on, off_for, tell = core.keep_moving_start(True, "", None, True)
        self.assertTrue(not on and tell)
        self.assertFalse(core.keep_moving_start(True, off_for, None, False)[0])


class Setting(unittest.TestCase):
    def _fake(self, folder, quest=False):
        fake = _FakeFreeCAD()
        enter = fake.__enter__

        def entered():
            enter()
            sys.modules["FreeCAD"].getUserAppDataDir = lambda: folder
            fake.saved = []
            sys.modules["FreeCAD"].saveParameter = lambda *a: fake.saved.append(a)
            from fission180 import quest_mode_core

            quest_mode_core.mode = lambda *a, **k: quest_mode_core.ANDROID if quest else None
            return fake

        return types.SimpleNamespace(enter=entered, leave=lambda: fake.__exit__(None, None, None))

    def test_the_default_is_the_quests(self):
        for quest in (True, False):
            with tempfile.TemporaryDirectory() as folder:
                fake = self._fake(folder, quest)
                fake.enter()
                try:
                    from fission180 import vr_settings

                    self.assertIs(vr_settings.keep_moving(), quest)
                    on, marker, tell = vr_settings.keep_moving_start()
                    self.assertEqual((on, tell), (quest, False))
                    self.assertTrue(marker.startswith(folder) and not os.path.exists(marker))
                    vr_settings.set_keep_moving(not quest)
                    self.assertIs(vr_settings.keep_moving(), not quest)
                finally:
                    fake.leave()

    def test_after_a_crash(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = self._fake(folder, True)
            params = fake.enter()
            try:
                from fission180 import vr_settings

                marker = vr_settings.keep_moving_start()[1]
                with open(marker, "w") as handle:  # (as the module does)
                    handle.write("x")
                on, _marker, tell = vr_settings.keep_moving_start()
                self.assertEqual((on, tell), (False, True))
                self.assertFalse(os.path.exists(marker), "taken away: said once")
                self.assertEqual(len(params.saved), 1, "remembered at once")
                self.assertIs(vr_settings.keep_moving(), False)
                self.assertEqual(vr_settings.keep_moving_start()[::2], (False, False))
                vr_settings.set_keep_moving(True)  # (by hand, on the VR page)
                self.assertEqual(vr_settings.keep_moving_start()[::2], (True, False))
                self.assertEqual(params.params[GROUP].GetString(vr_settings.KEEP_MOVING_OFF_KEY, ""), "")
            finally:
                fake.leave()

    def test_no_place_for_the_marker(self):
        fake = self._fake(os.path.join(__file__, "nowhere"), True)  # (no folder can be made inside a file, on any system)
        fake.enter()
        try:
            from fission180 import vr_settings

            self.assertEqual(vr_settings.keep_moving_start(), (False, "", False))
        finally:
            fake.leave()


if __name__ == "__main__":
    unittest.main()
