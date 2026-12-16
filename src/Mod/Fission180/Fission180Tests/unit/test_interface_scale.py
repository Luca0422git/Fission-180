# SPDX-License-Identifier: LGPL-2.1-or-later
"""interface_scale: Preferences > General > Appearance > Interface size (Luca, 2026-11-06:
"GUI scale. in the settings ... smaller GUI, bigger build area")."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))

from fission180 import interface_scale as scale  # noqa: E402
from fission180 import prefs_core  # noqa: E402


class InterfaceSize(unittest.TestCase):
    def test_factor(self):
        self.assertEqual(scale.factor("85"), 0.85)
        self.assertEqual(scale.factor("150"), 1.5)
        self.assertEqual(scale.factor("100"), 1.0)
        self.assertEqual(scale.factor("85 %"), 0.85)

    def test_nonsense_is_the_systems_size(self):
        for value in ("", "abc", None, "5", "900"):
            self.assertEqual(scale.factor(value), 1.0, value)

    def test_environment(self):
        self.assertEqual(scale.environment("75", {}), {"QT_SCALE_FACTOR": "0.75", scale.MINE: "1"})
        self.assertEqual(scale.environment("100", {}), {})
        self.assertEqual(scale.environment("125", {}), {"QT_SCALE_FACTOR": "1.25", scale.MINE: "1"})

    def test_a_scale_fission_180_set_before_is_set_again(self):
        # a Fission 180 restarted by itself (after an update) inherits the old run's variables
        mine = {"QT_SCALE_FACTOR": "0.75", scale.MINE: "1"}
        self.assertEqual(scale.environment("125", mine), {"QT_SCALE_FACTOR": "1.25", scale.MINE: "1"})
        self.assertEqual(scale.environment("100", mine), {"QT_SCALE_FACTOR": None, scale.MINE: None})

    def test_a_scale_set_by_the_person_is_kept(self):
        self.assertEqual(scale.environment("75", {"QT_SCALE_FACTOR": "2"}), {})

    def test_in_preferences(self):
        opt = prefs_core.option("interface_size")
        self.assertEqual(opt["page"], "general")
        self.assertTrue(opt["restart"])
        self.assertEqual(opt["store"], (prefs_core.FISSION180, "String", "InterfaceSize"))
        self.assertIn("100", [c[0] for c in opt["choices"]])
        self.assertEqual(opt["default"], scale.DEFAULT)


class PhoneSize(unittest.TestCase):
    """A phone's own interface size when the person never chose one (2026-12-14, Luca's Moto G:
    at 100 % Fission had 411 Qt pixels of height and the sketch's Finish button was off the
    screen; at 60 % it has 686 and everything fits). The activity gives the screen's shorter side
    in Android's dp (Qt's pixels at 100 %): F180_SCREEN_DP."""

    PHONE = {"F180_VR_HEADSET": "0", "F180_SCREEN_DP": "411"}

    def test_lucas_phone_gets_60(self):
        self.assertEqual(scale.phone_size(411), "60")

    def test_sizes(self):
        self.assertEqual(scale.phone_size(360), "50")  # a small phone (density 2)
        self.assertEqual(scale.phone_size(600), "85")  # a 7-inch tablet
        self.assertEqual(scale.phone_size(800), "100")  # a 10-inch tablet: the system's own size
        self.assertEqual(scale.phone_size(250), "50")  # never below the smallest choice
        for nonsense in (None, "", "abc", 0, -5):
            self.assertIsNone(scale.phone_size(nonsense), nonsense)

    def test_only_a_phone_or_tablet(self):
        self.assertEqual(scale.phone_default(self.PHONE), "60")
        self.assertIsNone(scale.phone_default({}))  # a PC
        self.assertIsNone(scale.phone_default({"F180_VR_HEADSET": "1", "F180_SCREEN_DP": "411"}))  # the Quest
        self.assertIsNone(scale.phone_default({"F180_VR_HEADSET": "0"}))  # size not known

    def _at_start(self, environ, saved=None):
        import types
        from unittest import mock

        from test_smoke_fake_freecad import FakeParams

        group = FakeParams()
        if saved is not None:
            group.SetString(scale.KEY, saved)
        fc = types.ModuleType("FreeCAD")
        fc.ParamGet = lambda path: group
        fc.Console = types.SimpleNamespace(PrintLog=lambda m: None, PrintMessage=lambda m: None)
        env = dict(environ)
        with mock.patch.dict(sys.modules, {"FreeCAD": fc}), mock.patch.dict(os.environ, env, clear=True):
            scale.at_start()
            return group.GetString(scale.KEY, ""), os.environ.get("QT_SCALE_FACTOR")

    def test_first_start_on_a_phone_keeps_its_size(self):
        # kept in the settings: Preferences shows it, the person can change it
        self.assertEqual(self._at_start(self.PHONE), ("60", "0.6"))

    def test_a_size_the_person_chose_wins(self):
        self.assertEqual(self._at_start(self.PHONE, saved="100"), ("100", None))
        self.assertEqual(self._at_start(self.PHONE, saved="75"), ("75", "0.75"))

    def test_a_pc_is_unchanged(self):
        self.assertEqual(self._at_start({}), ("", None))


if __name__ == "__main__":
    unittest.main()
