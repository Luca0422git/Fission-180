# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own settings (fission180/vr_settings_core.py): the green-screen colour Virtual Desktop
keys out (any red, green and blue 0-255, Luca's "sliders ... to match the values"), keying on or
off (off: a plain dark void, no colour to key), the old VRBackground names migrated, the skybox,
the smoothing and the resolution scale. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_settings_core as core  # noqa: E402


class Presets(unittest.TestCase):
    def test_the_five_colours_in_order(self):
        self.assertEqual([b[0] for b in core.BACKGROUNDS], ["black", "green", "blue", "magenta", "white"])
        self.assertEqual(core.rgb("black"), (0, 0, 0))
        self.assertEqual(core.rgb("green"), (0, 255, 0))
        self.assertEqual(core.rgb("blue"), (0, 0, 255))
        self.assertEqual(core.rgb("magenta"), (255, 0, 255))
        self.assertEqual(core.rgb("white"), (255, 255, 255))

    def test_every_colour_has_a_label(self):
        for key, label, colour in core.BACKGROUNDS:
            self.assertTrue(label and label[0].isupper(), key)
            self.assertEqual(len(colour), 3)

    def test_preset_of_a_colour(self):
        self.assertEqual(core.preset_of((0, 255, 0)), "green")
        self.assertEqual(core.preset_of((0, 0, 0)), "black")
        self.assertIsNone(core.preset_of((0, 177, 64)))
        self.assertIsNone(core.preset_of(None))


class KeyColour(unittest.TestCase):
    def test_default_is_green_and_keying_off(self):
        self.assertEqual(core.DEFAULT_KEY_RGB, (0, 255, 0))
        self.assertIs(core.DEFAULT_KEYING, False)

    def test_any_rgb_0_to_255(self):
        self.assertEqual(core.clean_rgb((0, 177, 64)), (0, 177, 64))
        self.assertEqual(core.clean_rgb([12, 200, 3]), (12, 200, 3))
        self.assertEqual(core.clean_rgb((300, -5, 0)), (255, 0, 0))  # clamped
        self.assertEqual(core.clean_rgb((10.4, 10.6, 0)), (10, 11, 0))  # whole numbers
        # (0, 1, 0) in whole numbers is 0..255 (almost black), never pure green
        self.assertEqual(core.clean_rgb((0, 1, 0)), (0, 1, 0))

    def test_older_callers_0_to_1(self):
        # the ≡ menu before round 2 gives (r, g, b) as floats 0..1
        self.assertEqual(core.clean_rgb((0.0, 1.0, 0.0)), (0, 255, 0))
        self.assertEqual(core.clean_rgb((1.0, 1.0, 1.0)), (255, 255, 255))
        self.assertEqual(core.clean_rgb((0.5, 0.25, 0.0)), (128, 64, 0))
        self.assertEqual(core.clean_rgb((128.0, 0.0, 0.0)), (128, 0, 0))  # over 1: 0..255

    def test_names_web_colours_and_text(self):
        self.assertEqual(core.clean_rgb("magenta"), (255, 0, 255))
        self.assertEqual(core.clean_rgb(" Green "), (0, 255, 0))
        self.assertEqual(core.clean_rgb("#00b140"), (0, 177, 64))
        self.assertEqual(core.clean_rgb("0, 177, 64"), (0, 177, 64))

    def test_junk_gives_the_fallback(self):
        for junk in (None, "", "purple", "#12345", (1, 2), ("a", 1, 2), (float("nan"), 0, 0), object()):
            self.assertEqual(core.clean_rgb(junk), core.DEFAULT_KEY_RGB, junk)
        self.assertEqual(core.clean_rgb(None, fallback=(1, 2, 3)), (1, 2, 3))

    def test_stored_as_text_and_back(self):
        self.assertEqual(core.rgb_text((0, 177, 64)), "0,177,64")
        self.assertEqual(core.parse_rgb_text("0,177,64"), (0, 177, 64))
        self.assertEqual(core.parse_rgb_text(" 255 , 0 ,  255 "), (255, 0, 255))
        for junk in ("", None, "1,2", "a,b,c", "1,2,3,4", "300,0,0"):
            self.assertIsNone(core.parse_rgb_text(junk), junk)


class Void(unittest.TestCase):
    def test_keying_on_shows_the_key_colour(self):
        self.assertEqual(core.void(True, (0, 177, 64), "opaque"), ((0, 177, 64), 1.0))

    def test_keying_off_is_a_plain_dark_void(self):
        rgb, alpha = core.void(False, (0, 255, 0), "opaque")
        self.assertEqual(rgb, core.VOID_RGB)
        self.assertEqual(alpha, 1.0)
        self.assertLess(max(core.VOID_RGB), 24, "dark")
        self.assertNotEqual(core.VOID_RGB, (0, 0, 0), "not black: no colour meant to be keyed out")

    def test_see_through_only_while_passthrough_shows(self):
        # passthrough has its own switch (2026-12-15): the void is see-through only then
        self.assertEqual(core.void(False, (0, 255, 0), "alpha", passthrough=True), (core.VOID_RGB, 0.0))
        # a black key is a colour like any other now: opaque, also on a runtime that blends
        self.assertEqual(core.void(True, (0, 0, 0), "alpha"), ((0, 0, 0), 1.0))
        self.assertEqual(core.void(True, (0, 0, 0), "opaque")[1], 1.0)
        self.assertEqual(core.void(True, (0, 255, 0), "alpha")[1], 1.0)
        self.assertEqual(core.void(False, (0, 0, 0), "alpha")[1], 1.0)
        self.assertEqual(core.void(True, (0, 0, 0), None)[1], 1.0)

    def test_rgb01(self):
        self.assertEqual(core.rgb01((0, 255, 0)), (0.0, 1.0, 0.0))
        self.assertEqual(core.rgb01((0, 0, 0)), (0.0, 0.0, 0.0))


class Passthrough(unittest.TestCase):
    """Luca, 2026-12-15 (Fission on the Quest itself): "make sure that pass-through on the Quest is
    working ... being able to see your surroundings while also modeling". Offered only where the
    headset can show the real room; on by default there; keying wins over it."""

    def test_on_by_default(self):
        self.assertIs(core.DEFAULT_PASSTHROUGH, True)

    def test_available_from_what_the_module_says(self):
        self.assertTrue(core.passthrough_available({"passthrough": True, "blend": "alpha"}))
        self.assertFalse(core.passthrough_available({"passthrough": False, "blend": "opaque"}))
        # the module's own word wins over the blend (the Quest after its cameras were refused)
        self.assertFalse(core.passthrough_available({"passthrough": False, "blend": "alpha"}))
        # a module from before the key: a runtime that blends with the real world
        self.assertTrue(core.passthrough_available({"blend": "alpha"}))
        self.assertFalse(core.passthrough_available({"blend": "opaque"}))
        self.assertFalse(core.passthrough_available({"blend": "additive"}))

    def test_not_available_without_a_session(self):
        for info in ({}, None, "junk", 3):
            self.assertFalse(core.passthrough_available(info), info)

    def test_shown_only_where_available_chosen_and_not_keyed(self):
        self.assertTrue(core.passthrough_shown(True, True, False))
        self.assertFalse(core.passthrough_shown(False, True, False), "the headset cannot show the room")
        self.assertFalse(core.passthrough_shown(True, False, False), "switched off")
        self.assertFalse(core.passthrough_shown(True, True, True), "a green-screen colour keyed out wins")

    def test_the_void_follows(self):
        shown = core.passthrough_shown(True, True, False)
        self.assertEqual(core.void(False, (0, 255, 0), "alpha", shown)[1], 0.0)
        keyed = core.passthrough_shown(True, True, True)
        self.assertEqual(core.void(True, (0, 255, 0), "alpha", keyed), ((0, 255, 0), 1.0))

    def test_plain_words_when_lost(self):
        self.assertIn("Passthrough", core.PASSTHROUGH_LOST)
        self.assertLess(len(core.PASSTHROUGH_LOST), 80, "one line on the right controller")


class Migration(unittest.TestCase):
    """Before round 2 VRBackground held a name; VR stored "black" at every start, so black was
    never a choice: it becomes keying off. Any other name was chosen: that colour, keying on."""

    def test_black_becomes_keying_off(self):
        self.assertEqual(core.migrate("black"), (core.DEFAULT_KEY_RGB, False))

    def test_a_chosen_colour_becomes_the_key_colour_keying_on(self):
        self.assertEqual(core.migrate("green"), ((0, 255, 0), True))
        self.assertEqual(core.migrate("Magenta"), ((255, 0, 255), True))
        self.assertEqual(core.migrate("white"), ((255, 255, 255), True))
        self.assertEqual(core.migrate("blue"), ((0, 0, 255), True))

    def test_nothing_to_migrate(self):
        for old in ("", None, "purple"):
            self.assertIsNone(core.migrate(old), old)


class Skyboxes(unittest.TestCase):
    def test_all_of_them_off_first(self):
        self.assertEqual([k for k, _label in core.SKYBOXES], ["off", "gradient", "vaporwave", "matrix", "city"])
        for key, label in core.SKYBOXES:
            self.assertTrue(label and label[0].isupper(), key)
        self.assertEqual(core.DEFAULT_SKYBOX, "off")

    def test_clean_skybox(self):
        self.assertEqual(core.clean_skybox("Matrix"), "matrix")
        self.assertEqual(core.clean_skybox(" city "), "city")
        for junk in (None, "", "stars", 3):
            self.assertEqual(core.clean_skybox(junk), "off", junk)

    def test_hidden_while_keying(self):
        self.assertEqual(core.skybox_shown("vaporwave", False), "vaporwave")
        self.assertIsNone(core.skybox_shown("vaporwave", True), "a green-screen colour in use")
        self.assertIsNone(core.skybox_shown("off", False))
        self.assertIsNone(core.skybox_shown("nonsense", False))

    def test_hidden_while_passthrough(self):
        self.assertIsNone(core.skybox_shown("matrix", False, True), "the real room shows")
        self.assertEqual(core.skybox_shown("matrix", False, False), "matrix")


class Smoothing(unittest.TestCase):
    def test_levels(self):
        self.assertEqual([k for k, _label in core.SMOOTHING_LEVELS], ["off", "normal", "strong"])
        self.assertEqual(core.clean_smoothing("Strong"), "strong")
        self.assertEqual(core.clean_smoothing("off"), "off")

    def test_strong_is_the_default(self):
        """Luca (2026-12-13): "the strong setting of the smoothing should probably be the default"."""
        self.assertEqual(core.DEFAULT_SMOOTHING, "strong")
        for junk in (None, "", "max", 2):
            self.assertEqual(core.clean_smoothing(junk), "strong", junk)

    def test_the_weights(self):
        """A level is the weight (seconds) of the workspace and of the laser at rest: Off none,
        Strong clearly heavy, Normal half of it. The laser's weight falls as the hand turns
        faster (vr_math.SteadyDirection), so at rest it is heavier than the workspace's."""
        self.assertEqual(core.smoothing_weights("off"), (0.0, 0.0))
        world, laser = core.smoothing_weights("strong")
        self.assertEqual((world, laser), (0.14, 0.3))
        self.assertEqual(core.smoothing_weights("normal"), (world / 2.0, laser / 2.0))
        self.assertEqual(core.smoothing_weights("nonsense"), core.smoothing_weights(core.DEFAULT_SMOOTHING))


class ResolutionScale(unittest.TestCase):
    def test_default_and_limits(self):
        self.assertEqual(core.DEFAULT_RESOLUTION_SCALE, 1.0)
        self.assertEqual(core.clean_scale(None), 1.0)
        self.assertEqual(core.clean_scale("x"), 1.0)
        self.assertEqual(core.clean_scale(0.75), 0.75)
        self.assertEqual(core.clean_scale("0.6"), 0.6)
        self.assertEqual(core.clean_scale(0.1), 0.5)
        self.assertEqual(core.clean_scale(3.0), 1.0)
        self.assertEqual(core.clean_scale(float("nan")), 1.0)


if __name__ == "__main__":
    unittest.main()


class ControllerFit(unittest.TestCase):
    """Luca (2026-12-13, pictures of the real controllers behind the drawn ones): "the size is
    perfect, but their location in real space is definitely off": drawn about 2 cm down the
    handle from the real ones through Virtual Desktop. vr_input.FIT moves them; the VR page
    nudges them on top of the runtime's own fix."""

    def test_virtual_desktop_fix(self):
        # 2 cm up the handle: -Z of the grip space (+X right, +Y back, -Z up the handle)
        self.assertEqual(core.controller_fit_m("VirtualDesktopXR 1.0.10", (0.0, 0.0)), (0.0, 0.0, -0.02))
        for other in ("Oculus 1.0.3", "SteamVR/OpenXR 2.7.4", "Monado(XRT) 21.0.0", "", None):
            self.assertEqual(core.controller_fit_m(other, (0.0, 0.0)), (0.0, 0.0, 0.0), other)

    def test_nudged_on_the_vr_page(self):
        # (up the handle cm, forward cm): up is -Z, forward is -Y
        x, y, z = core.controller_fit_m("VirtualDesktopXR 1.0.10", (1.0, 0.5))
        self.assertAlmostEqual(x, 0.0)
        self.assertAlmostEqual(y, -0.005)
        self.assertAlmostEqual(z, -0.03)
        x, y, z = core.controller_fit_m(None, (-1.5, -2.0))
        self.assertAlmostEqual(y, 0.02)
        self.assertAlmostEqual(z, 0.015)

    def test_clean(self):
        self.assertEqual(core.clean_controller_fit(None), (0.0, 0.0))
        self.assertEqual(core.clean_controller_fit("junk"), (0.0, 0.0))
        self.assertEqual(core.clean_controller_fit((float("nan"), 1.0)), (0.0, 1.0))
        self.assertEqual(core.clean_controller_fit((1.2, -0.4)), (1.0, -0.5))  # (FIT_STEP_CM steps)
        self.assertEqual(core.clean_controller_fit((99, -99)), (core.FIT_LIMIT_CM, -core.FIT_LIMIT_CM))
        self.assertEqual(core.clean_controller_fit("1.5,-0.5"), (1.5, -0.5))  # (as stored)
        self.assertEqual(core.fit_text((1.5, -0.5)), "1.5,-0.5")
        self.assertEqual(core.clean_controller_fit(core.fit_text((2.0, 0.0))), (2.0, 0.0))

    def test_nudge(self):
        self.assertEqual(core.nudge_fit((0.0, 0.0), "up", 1), (0.5, 0.0))
        self.assertEqual(core.nudge_fit((0.5, 0.0), "up", -1), (0.0, 0.0))
        self.assertEqual(core.nudge_fit((0.0, 0.0), "forward", -1), (0.0, -0.5))
        self.assertEqual(core.nudge_fit((core.FIT_LIMIT_CM, 0.0), "up", 1), (core.FIT_LIMIT_CM, 0.0))
        self.assertEqual(core.nudge_fit((1.0, 1.0), "up", 0), (0.0, 1.0))  # (0: back to the fix)
        self.assertEqual(core.nudge_fit((1.0, 1.0), "junk", 1), (1.0, 1.0))


class ControllerSize(unittest.TestCase):
    """Luca (2026-12-13): the drawn controllers are "just a tad bit small". Measured on his
    picture (the real ones behind them in passthrough): about 15 % (Virtual Desktop's grip pose,
    calibrated on the older controllers, sits a little off on the Quest 3's). A choice on the VR
    page, 115 % unless changed."""

    def test_default_is_what_his_pictures_show(self):
        self.assertAlmostEqual(core.DEFAULT_CONTROLLER_SIZE, 1.15)
        self.assertIn(core.DEFAULT_CONTROLLER_SIZE, [size for size, _label in core.CONTROLLER_SIZES])

    def test_choices_from_true_size_up(self):
        sizes = [size for size, _label in core.CONTROLLER_SIZES]
        self.assertEqual(sizes, sorted(sizes))
        self.assertEqual(sizes[0], 1.0)
        self.assertEqual(dict(core.CONTROLLER_SIZES)[1.15], "115 %")

    def test_clean(self):
        self.assertEqual(core.clean_controller_size(None), core.DEFAULT_CONTROLLER_SIZE)
        self.assertEqual(core.clean_controller_size("junk"), core.DEFAULT_CONTROLLER_SIZE)
        self.assertEqual(core.clean_controller_size(float("nan")), core.DEFAULT_CONTROLLER_SIZE)
        self.assertEqual(core.clean_controller_size(1.2), 1.2)
        self.assertEqual(core.clean_controller_size("1.1"), 1.1)
        self.assertEqual(core.clean_controller_size(1.12), 1.1)  # (the nearest choice)
        self.assertEqual(core.clean_controller_size(9.0), core.CONTROLLER_SIZES[-1][0])
        self.assertEqual(core.clean_controller_size(0.1), 1.0)
